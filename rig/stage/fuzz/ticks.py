# What Grim's "ticking reliably" test says next to what the client really did (11-30).
# On 1.9-1.21.1 clients a tick can go by without a tick packet, so the checks that need two packets to be in the same
# client tick (Post, PacketOrder*, MultiInteract*, MultiPlace, MultiBreak, MultiActionsF, BadPacketsX, ElytraC) only
# flag when player.isTickingReliablyFor(3) says no tick can have been hidden lately, and drop what they collected
# otherwise. One client (the actor) plays ordinary styles here with real key presses while its KeyDriver writes, for
# every client tick, which tick packet the tick before it sent (HIT_TRACE, sent=). The server runs Grim's
# debug/tick-truth branch, which writes rt.log: the verdict at every tick, why the timer behind it was reset, and every
# flag one of those checks held at its gate with whether it was let through. Lined up on one clock the two say how often
# the test agrees with a client that was sending a packet every tick, and whether a check ever holds a flag against an
# honest client. A second client stands in front of the actor so its clicks are real hits. Nothing here expects a flag.
# Rounds cycle through --modes:
#   turn        stands, turns a quarter degree every tick, clicks
#   walk        taps back and forward, sneaks now and then, clicks
#   strafe      taps left and right, a jump now and then, clicks
#   sprintjump  sprint jumps up and down a lane, swinging
#   place       walks backwards placing dirt at its feet with the use key held
#   dig         walks into a row of blocks at head height and digs through it with the attack key held
#   eat         eats golden apples with the use key held while walking
#   swap        switches hotbar slots, swaps hands, taps use and clicks while walking
#   mix         all of the above keys at random
#   kb          taps back and forward and clicks while it takes a hit with knockback every second or so
#   tapkb       walks at the other client, then steps back with a left and a right click on the same tick, and takes a hit
#               around that tick (the step back moves under 0.03, so that tick sends no tick packet; when the knockback
#               lands on the very next tick Grim explains the move as knockback alone). Not in the default list
# Half the rounds also get one or two frames of 70-200 ms where the actor's client stops and then runs the ticks it owes.
# With HOLD_LAG_FILE set (the 1.14.4 client's relay, fuzz/hold_join.py) the actor's ping changes every len(modes)
# rounds through LAGS, so each style gets every ping.
#   python3 -I fuzz/ticks.py <label> --actor 1 --target 2 [--rounds 60] [--seed 1] [--modes ...]
#   traces, rt-<label>.log and ticks-<label>.json go to /out/ticks when /out exists (the CI container), else fuzz/out/ticks
import argparse, json, os, random, shutil, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, JAVA, HERE as COBWEB, SERVER_LOG

OUT = '/out/ticks' if os.path.isdir('/out') else os.path.join(fuzz.OUT, 'ticks')
MODES = ['turn', 'walk', 'strafe', 'sprintjump', 'place', 'dig', 'eat', 'swap', 'mix', 'kb', 'tapkb',
         'stand', 'nudge', 'eatnudge', 'walknudge', 'nudge2x', 'eatnudge2x', 'walknudge2x']
# stand: no keys at all. The nudge styles: while the round runs the server gives the actor a relative teleport that
# moves it nowhere and turns it 0.01 degrees, about once a server tick (a vanilla /tp, nothing else). nudge = standing,
# eatnudge and walknudge = the eat and walk styles under it. The question is what the client then sends each tick.
# the 2x styles nudge twice a server tick
NUDGED = {'nudge': (None, 1), 'eatnudge': ('eat', 1), 'walknudge': ('walk', 1),
          'nudge2x': (None, 2), 'eatnudge2x': ('eat', 2), 'walknudge2x': ('walk', 2)}
NUDGE_EVERY = float(os.environ.get('NUDGE_EVERY', '0.05'))
LAGS = [(0, 0), (15, 25), (60, 90)]     # one-way ms range per direction: round trips of about 0, 40 and 150 ms
LAG_FILE = os.environ.get('HOLD_LAG_FILE')
START = 12                              # first tick of the style itself, after the teleport has landed
ACT = 120                               # ticks of it
END = START + ACT
GAP = 2.1                               # blocks from the actor's spot to the client standing in front of it
KEYS = ['forward', 'back', 'left', 'right', 'jump', 'sprint', 'sneak', 'use', 'attack']


def clicks(rng, lo=3, hi=9):
    out, t = [], START
    while True:
        t += rng.randint(lo, hi)
        if t >= END:
            return out
        out.append((t, 'lclick'))


def taps(rng, a, b, lo, hi, pause=(0, 0)):
    """key a for n ticks, then key b for n ticks, so the actor ends each pair where it began"""
    out, t = [], START
    while t + 2 * hi < END:
        n = rng.randint(lo, hi)
        out += [(t, f'down {a}'), (t + n, f'up {a}'), (t + n, f'down {b}'), (t + 2 * n, f'up {b}')]
        t += 2 * n + rng.randint(*pause)
    return out


def style(rng, mode, a=1, b=2):
    """where the actor starts (dx, dz from the plot origin, yaw, pitch), what it holds, blocks to set, and its key events"""
    spot, items, blocks, ev = (0.5, 0.5, 0, 0), ['hotbar.0 with minecraft:iron_sword'], [], []
    if mode in NUDGED:
        mode = NUDGED[mode][0] or 'stand'
    if mode == 'stand':
        pass
    elif mode == 'turn':
        ev += [(t, f'look {0.25 if t % 2 else -0.25} 0') for t in range(START, END)] + clicks(rng)
    elif mode == 'walk':
        ev += taps(rng, 'back', 'forward', 3, 5) + clicks(rng)
        t = START + rng.randint(8, 20)
        while t + 6 < END:
            n = rng.randint(2, 4)
            ev += [(t, 'down sneak'), (t + n, 'up sneak')]
            t += n + rng.randint(14, 30)
    elif mode == 'strafe':
        ev += taps(rng, 'left', 'right', 4, 7) + clicks(rng)
        t = START + rng.randint(6, 16)
        while t + 4 < END:
            ev += [(t, 'down jump'), (t + 2, 'up jump')]
            t += rng.randint(12, 26)
    elif mode == 'sprintjump':
        spot = (-6.5, -8.5, 0, 0)
        t, yaw = START, 0
        while t + 30 < END:
            leg = rng.randint(24, 30)
            ev += [(t, f'look {yaw} 0')] + [(t + 1, f'down {k}') for k in ('forward', 'sprint', 'jump')]
            ev += [(t + 1 + leg, f'up {k}') for k in ('forward', 'sprint', 'jump')]
            t += leg + rng.randint(5, 8)
            yaw = 180 - yaw
        ev += clicks(rng, 5, 11)
    elif mode == 'place':
        spot, items = (5.5, 7.5, 0, 62), ['hotbar.0 with minecraft:dirt 64']
        ev += [(START, 'down use'), (END - 2, 'up use')]
        t, back = START + 2, 0
        while t + 20 < END and back < 56:               # 56 ticks backwards is 12 blocks, the lane has 16
            n = rng.randint(12, 18)
            ev += [(t, 'down back'), (t + n, 'up back')]
            t, back = t + n + rng.randint(4, 8), back + n
    elif mode == 'dig':
        soft = rng.random() < 0.5
        spot = (-3.5, -8.5, 0, 0)
        items = ['hotbar.0 with minecraft:' + ('diamond_shovel' if soft else 'iron_pickaxe')]
        blocks = [f'-4 1 -6 -4 1 6 minecraft:{"dirt" if soft else "stone"}']        # head height, along the way it walks
        ev += [(START - 2, 'grab on'), (START, 'down attack'), (START, 'down forward'),
               (END - 3, 'up attack'), (END - 3, 'up forward'), (END - 2, 'grab off')]
    elif mode == 'eat':
        spot, items = (7.5, -8.5, 0, 0), ['hotbar.0 with minecraft:golden_apple 64']
        ev += [(START, 'down use'), (END - 2, 'up use')]
        t = START + 4
        while t + 30 < END:
            n = rng.randint(10, 20)
            ev += [(t, 'down forward'), (t + n, 'up forward'), (t + n + 3, 'down back'), (t + 2 * n + 3, 'up back')]
            t += 2 * n + rng.randint(6, 12)
    elif mode == 'swap':
        items += ['hotbar.1 with minecraft:dirt 64', 'hotbar.2 with minecraft:golden_apple 64', 'hotbar.3 with minecraft:bow']
        ev += taps(rng, 'back', 'forward', 3, 5, (0, 4))
        t = START
        while True:
            t += rng.randint(3, 6)
            if t + 4 >= END:
                break
            what = rng.choice(['slot', 'slot', 'slot', 'swap', 'click', 'click', 'use'])
            if what == 'swap' and os.environ.get('NO_OFFHAND'):          # a client before 1.9 has no off hand
                what = 'slot'
            if what == 'slot':
                ev.append((t, f'press hotbar {rng.randint(0, 3)}'))
            elif what == 'swap':
                ev.append((t, 'press swap'))
            elif what == 'click':
                ev.append((t, 'lclick'))
            else:
                n = rng.randint(1, 3)
                ev += [(t, 'down use'), (t + n, 'up use')]
    elif mode == 'mix':
        items += ['hotbar.1 with minecraft:dirt 64', 'hotbar.2 with minecraft:golden_apple 64']
        held = set()
        for t in range(START, END - 4):
            if rng.random() < 0.25:
                k = rng.choice(KEYS[:8])                 # the attack key only as clicks
                ev.append((t, f'{"up" if k in held else "down"} {k}'))
                held ^= {k}
            if rng.random() < 0.15:
                ev.append((t, 'lclick'))
            if rng.random() < 0.12:
                ev.append((t, f'look {rng.uniform(-30, 30):.2f} {rng.uniform(-10, 40):.2f}'))
            if rng.random() < 0.05:
                ev.append((t, f'press hotbar {rng.randint(0, 2)}'))
            if rng.random() < 0.02 and not os.environ.get('NO_OFFHAND'):
                ev.append((t, 'press swap'))
    elif mode == 'kb':
        ev += taps(rng, 'back', 'forward', 3, 5, (0, 3)) + clicks(rng)
        t = START + rng.randint(4, 12)
        while t + 4 < END:
            # a hit from the client standing in front: knockback away from it, no damage (resistance)
            ev.append((t, f'rcon damage AidanFuzz{a} 1 minecraft:player_attack by AidanFuzz{b}'))
            t += rng.randint(14, 24)
    elif mode == 'tapkb':
        spot = (0.5, -1.5, 0, 0)
        t = START
        while t + 26 < END:
            walk = rng.randint(8, 10)
            r = t + walk                                  # the tick it steps back on
            # a slot switch would not do here: the client only sends it at the start of the next tick
            ev += [(t, 'down forward'), (r, 'up forward'), (r, 'down back'), (r, 'lclick'), (r, 'down use'), (r + 1, 'up use'), (r + 1, 'up back'),
                   (r + rng.randint(-3, 1), f'rcon damage AidanFuzz{a} 1 minecraft:player_attack by AidanFuzz{b}')]
            t = r + rng.randint(14, 18)
        return spot, items, blocks, ev                    # no frame stalls here
    if rng.random() < 0.5:
        ev += [(k, f'freeze {rng.randint(70, 200)}') for k in rng.sample(range(START + 6, END - 10), rng.randint(1, 2))]
    return spot, items, blocks, ev


def actor_schedule(a, marker, ox, oz, y, spot, ev):
    p = f'AidanFuzz{a}'
    x, z = ox + spot[0], oz + spot[1]
    lines = [(0, f'rcon tp {p} {x} {y} {z} {spot[2]} {spot[3]}'), (1, f'sync {x} {y}.0 {z}'), (2, 'press hotbar 0'),
             (3, f'rcon say FUZZ c{a} s{marker} start')] + ev
    lines += [(END, f'up {k}') for k in KEYS] + [(END + 2, f'rcon say FUZZ c{a} s{marker} end'), (END + 6, 'end')]
    order = {w: i for i, w in enumerate(('up', 'down'))}                              # on one tick, releases first
    return ''.join(f'{t} {what}\n' for t, what in sorted(lines, key=lambda l: (l[0], order.get(l[1].split()[0], 2))))


def target_schedule(b, ox, oz, y):
    p = f'AidanFuzz{b}'
    return (f'0 rcon tp {p} {ox + 0.5} {y} {oz + 0.5 + GAP} 180 0\n1 sync {ox + 0.5} {y}.0 {oz + 0.5 + GAP}\n'
            f'{END + 10} end\n')


def driver(client, sched_path, trace=None):
    env = dict(os.environ, JDWP_PORT=str(5005 + client))
    if trace:
        env['HIT_TRACE'] = trace
    nm = os.environ.get(f'NAMES_{client}') or os.environ.get('NAMES')
    names = [os.path.join(COBWEB, nm)] if nm else []
    return [JAVA, '-cp', COBWEB, 'KeyDriver', sched_path] + names, env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('label')
    ap.add_argument('--actor', type=int, default=1)
    ap.add_argument('--target', type=int, default=2)
    ap.add_argument('--rounds', type=int, default=60)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--modes', default=','.join(MODES), help='comma-separated, cycled through round by round')
    ap.add_argument('--floor', default='stone', help='block the arena floor is made of (ice, slime_block, ...)')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(fuzz.OUT, exist_ok=True)
    A, B = a.actor, a.target
    pa, pb = f'AidanFuzz{A}', f'AidanFuzz{B}'
    ox, oz = fuzz.origin(A)
    y = fuzz.FLOOR_Y + 1
    modes = [m for m in a.modes.split(',') if m in MODES]
    tail = fuzz.Tail()
    tail.start()
    rc = Rcon()
    for c in (A, B):
        fuzz.play(rc, tail, fuzz.scenario(c * 1_000_000 - 1, ticks=20), c)                 # warm-up, like the suite
    for p in (pa, pb):
        for cmd in (f'clear {p}', f'effect clear {p}', f'gamemode survival {p}',
                    f'effect give {p} minecraft:resistance 1000000 4 true', f'effect give {p} minecraft:saturation 1000000 0 true',
                    f'attribute {p} minecraft:knockback_resistance base set 1'):
            rc(cmd)
    time.sleep(1)
    records, t0 = [], time.time()
    for r in range(a.rounds):
        rng = random.Random(a.seed * 100_003 + r)
        mode = modes[r % len(modes)]
        lag = LAGS[(r // len(modes)) % len(LAGS)] if LAG_FILE else (0, 0)
        if LAG_FILE:
            with open(LAG_FILE, 'w') as f:
                f.write(f'{lag[0]} {lag[1]}\n')
        marker = 820_000_000 + a.seed * 1000 + r
        spot, items, blocks, ev = style(rng, mode, A, B)
        rc(f'attribute {pa} minecraft:knockback_resistance base set {0 if mode in ("kb", "tapkb") else 1}')
        # a flat stone floor with nothing on it but this round's blocks, and nothing left lying around from the last one
        rc(f'fill {ox - 9} {fuzz.FLOOR_Y} {oz - 9} {ox + 9} {fuzz.FLOOR_Y} {oz + 9} minecraft:{a.floor}')
        rc(f'fill {ox - 9} {y} {oz - 9} {ox + 9} {y + 5} {oz + 9} minecraft:air')
        rc('kill @e[type=minecraft:item]')
        for b in blocks:
            c = b.split()
            rc(f'fill {ox + int(c[0])} {fuzz.FLOOR_Y + 1 + int(c[1])} {oz + int(c[2])} {ox + int(c[3])} {fuzz.FLOOR_Y + 1 + int(c[4])} {oz + int(c[5])} {c[6]}')
        rc(f'clear {pa}')
        for it in items:
            rc(f'item replace entity {pa} {it}')
        time.sleep(0.5)                                                                   # the relay rereads its ping
        sa, sb = os.path.join(fuzz.OUT, f'ticks-a{A}.txt'), os.path.join(fuzz.OUT, f'ticks-t{B}.txt')
        with open(sa, 'w') as f:
            f.write(actor_schedule(A, marker, ox, oz, y, spot, ev))
        with open(sb, 'w') as f:
            f.write(target_schedule(B, ox, oz, y))
        trace = f'{a.label}-r{r:02d}-{mode}.txt'
        rec = {'round': r, 'mode': mode, 'marker': marker, 'trace': trace, 'lag': list(lag)}
        cmd_b, env_b = driver(B, sb)
        cmd_a, env_a = driver(A, sa, os.path.join(OUT, trace))
        tb = subprocess.Popen(cmd_b, env=env_b, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        t1 = time.time()
        stop, sent_n = threading.Event(), [0]
        if mode in NUDGED:
            def nudger():
                rn = Rcon()
                time.sleep(1.2)                                                       # the round's own teleport first
                nxt = time.time()
                while not stop.is_set() and time.time() - t1 < END / 20 + 4:
                    rn(f'execute as {pa} at @s run tp @s ~ ~ ~ ~0.01 ~')
                    sent_n[0] += 1
                    nxt += NUDGE_EVERY / NUDGED[mode][1]
                    time.sleep(max(0.0, nxt - time.time()))
            threading.Thread(target=nudger, daemon=True).start()
        try:
            ra = subprocess.run(cmd_a, env=env_a, capture_output=True, text=True, timeout=END / 20 + 120)
            rec['driver'] = (ra.stdout + ra.stderr).strip().splitlines()[-2:]
            rec['flags'] = [['DriverError', '']] if ra.returncode else [list(f) for f in tail.result(A, marker)]
        except subprocess.TimeoutExpired:
            rec['flags'] = [['DriverTimeout', '']]
        stop.set()
        if mode in NUDGED:
            rec['nudges'] = sent_n[0]
        try:
            out_b, _ = tb.communicate(timeout=60)
            rec['target_driver'] = (out_b or '').strip().splitlines()[-1:]
        except subprocess.TimeoutExpired:
            tb.kill()
            rec['target_driver'] = ['timeout']
        rec['seconds'] = round(time.time() - t1, 1)
        records.append(rec)
        print(f"round {r} {mode} lag {lag}: {rec['flags']} {rec['seconds']}s", flush=True)
    if LAG_FILE:
        with open(LAG_FILE, 'w') as f:
            f.write('0 0\n')
    rt = os.path.join(os.path.dirname(SERVER_LOG), 'rt.log')
    if os.path.exists(rt):
        shutil.copy(rt, os.path.join(OUT, f'rt-{a.label}.log'))
    json.dump({'label': a.label, 'actor': A, 'target': B, 'minutes': round((time.time() - t0) / 60, 1), 'rounds': records},
              open(os.path.join(OUT, f'ticks-{a.label}.json'), 'w'), indent=1)
    errors = sum(1 for r in records if any(f[0] in ('DriverError', 'DriverTimeout') for f in r['flags']))
    flagged = sum(1 for r in records if fuzz.real([tuple(f) for f in r['flags']]))
    print(f'ticks {a.label}: {len(records)} rounds in {round((time.time() - t0) / 60, 1)} min, {flagged} with a Grim flag, '
          f'driver errors {errors}, rt.log {"copied" if os.path.exists(rt) else "MISSING"}')


if __name__ == '__main__':
    main()
