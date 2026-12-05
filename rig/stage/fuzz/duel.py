# Legit hits on a moving player, recorded on both sides (11-30, issue 2802: Grim's reach box on 1.9-1.21.1 clients).
# One client (the attacker) stands still and left-clicks, through the client's own attack key handling, at a second
# client (the target) that walks and sprints towards it and away along the attacker's line of sight, so the crosshair
# stays on it. The attacker's KeyDriver writes HIT_TRACE: where the target really is on the attacker's screen at the top
# of every client tick, how far its smoothing has got (1.14.4 names: lerpSteps), and when the attacker's client applied
# each of the target's position updates. The server runs Grim's debug/reach-timing branch, which writes rt.log: every
# transaction it sent and got back, every tick packet with its own "ticking reliably" verdict, when each of the target's
# updates started and was confirmed, and at every attack the box it accepts the target in. Lined up on one clock
# (System.nanoTime is shared by every process on the machine), the two say how wide that box is next to where the
# target really was, and what the server could have known. Nothing here expects a flag.
# Rounds cycle through the attackers in --modes: 'still' (no tick packets but the attacks), 'wiggle' (a quarter degree
# of yaw back and forth every tick, so a rotation packet every tick), 'freeze' (still, plus two frames of 70-260 ms where
# the attacker's client stops and then runs the ticks it owes back to back), 'move' (taps back and forward along the
# line to the target, the way a player trading hits does) and 'stop' (the same, but it stands still after each tap and
# clicks 1-3 ticks into the stop: the ticks a client can go without sending anything, right after it was sending
# every tick).
#   python3 -I fuzz/duel.py <label> --attacker 1 --target 2 [--rounds 30] [--seed 1]
#   traces, rt-<label>.log and duel-<label>.json go to /out/duel when /out exists (the CI container), else fuzz/out/duel
import argparse, json, os, random, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, JAVA, HERE as COBWEB, SERVER_LOG

OUT = '/out/duel' if os.path.isdir('/out') else os.path.join(fuzz.OUT, 'duel')
MODES = ['still', 'wiggle', 'freeze', 'move', 'stop', 'sprinthit', 'sprinthitslow', 'sprintslow']
# 12-04, issue 838 (Simulation/AntiKB/NoSlow after a sprint hit, open since 2022, labeled pharus-fixed). These start the
# attacker half a block further back and the target stands still, see sprint_hits
SPRINT_MODES = ('sprinthit', 'sprinthitslow', 'sprintslow')
ACT = 96                            # ticks of clicking and walking per round, after both clients are in place
GAP = 2.1                           # blocks between the two at the start of a round, the target facing the attacker


def sprint_hits(rng, p, mode):
    # Sprint is held the whole round. Three times a round: a sprinting run at the target with one click two ticks in,
    # then walking back. A 1.8 client that hits while sprinting slows itself and turns sprint off, and with the key held
    # turns it back on in the same tick, so it sends nothing; a 1.8 server turns its own copy of the sprint off on the
    # hit. The 'slow' modes have the server give the attacker one second of Slowness the tick after the click (the
    # issue's easy recipe): its start and its end are each a movement speed update, and the server's copy of the
    # modifiers is the one the client takes. sprintslow is the same without the click, the control
    hit, slow = mode != 'sprintslow', mode != 'sprinthit'
    ev, k = [(4, 'down sprint')], 8
    for _ in range(3):
        ev += [(k, 'down forward'), (k + 6, 'up forward'), (k + 7, 'down back'), (k + 14, 'up back')]
        if hit:
            ev.append((k + 2, 'lclick'))
        if slow:
            ev.append((k + 3, f'rcon effect give {p} minecraft:slowness 1 0 true'))
        k += 14 + rng.randint(4, 8)
    return ev + [(k, 'up sprint')]


def attacker_schedule(rng, a, mode, marker, ox, oz, y):
    p = f'AidanFuzz{a}'
    z = oz + 0.5 - (0.5 if mode in SPRINT_MODES else 0)
    ev = [(0, f'rcon tp {p} {ox + 0.5} {y} {z} 0 0'), (1, f'sync {ox + 0.5} {y}.0 {z}'),
          (2, f'rcon say FUZZ c{a} s{marker} start')]
    t = 6
    if mode in SPRINT_MODES:
        ev += sprint_hits(rng, p, mode)
    if mode in ('move', 'stop'):
        # away from the target first and back by the same amount, so the attacker is never closer than at the start
        k, stops = 6, []
        while k < 2 + ACT:
            n = rng.randint(3, 5)
            ev += [(k, 'down back'), (k + n, 'up back'), (k + n, 'down forward'), (k + 2 * n, 'up forward')]
            if mode == 'stop':
                stops.append(k + 2 * n)
                k += 2 * n + rng.randint(5, 8)
            else:
                k += 2 * n
        if mode == 'stop':
            ev += [(s0 + rng.randint(1, 3), 'lclick') for s0 in stops]
    if mode != 'stop' and mode not in SPRINT_MODES:
        while True:
            t += rng.randint(3, 9)
            if t >= 6 + ACT:
                break
            ev.append((t, 'lclick'))
    if mode == 'wiggle':
        ev += [(k, f'look {0.25 if k % 2 else -0.25} 0') for k in range(4, 6 + ACT)]
    if mode == 'freeze':
        for k in rng.sample(range(14, ACT), 2):
            ev.append((k, f'freeze {rng.randint(70, 260)}'))
    end = 8 + ACT
    if mode in SPRINT_MODES:
        ev.append((end - 1, f'rcon effect clear {p} minecraft:slowness'))
    ev += [(end, f'rcon say FUZZ c{a} s{marker} end'), (end + 4, 'end')]
    return ''.join(f'{t} {what}\n' for t, what in sorted(ev, key=lambda x: x[0]))


def target_schedule(rng, b, ox, oz, y, mode=''):
    p = f'AidanFuzz{b}'
    ev = [(0, f'rcon tp {p} {ox + 0.5} {y} {oz + 0.5 + GAP} 180 0'), (1, f'sync {ox + 0.5} {y}.0 {oz + 0.5 + GAP}')]
    if mode in SPRINT_MODES:
        # stands still, facing the attacker
        return ''.join(f'{t} {what}\n' for t, what in ev + [(16 + ACT, 'end')])
    t = 4
    # towards the attacker and back again by the same amount, so a round never drifts out of reach or into the attacker
    while t < 8 + ACT:
        kind = rng.choice(['walk', 'walk', 'sprint', 'pause'])
        if kind == 'pause':
            t += rng.randint(2, 6)
            continue
        n = rng.randint(3, 5) if kind == 'walk' else rng.randint(2, 4)
        if kind == 'sprint':
            ev += [(t, 'down sprint'), (t + n, 'up sprint')]
        ev += [(t, 'down forward'), (t + n, 'up forward')]
        back = n if kind == 'walk' else n + 1
        ev += [(t + n + 1, 'down back'), (t + n + 1 + back, 'up back')]
        t += n + back + 2
    ev.append((t + 8, 'end'))
    return ''.join(f'{t} {what}\n' for t, what in sorted(ev, key=lambda x: x[0]))


def driver(client, sched_path, trace=None, exact=None):
    env = dict(os.environ, JDWP_PORT=str(5005 + client))
    if trace:
        env['HIT_TRACE'] = trace
    if exact:
        # 12-04 (issue 838 modes): every tick's position, velocity, sprint flag, the sprint state last sent and the speed used
        env['EXACT_TRACE'], env['SPRINT_TRACE'] = exact, '1'
    nm = os.environ.get(f'NAMES_{client}') or os.environ.get('NAMES')
    names = [os.path.join(COBWEB, nm)] if nm else []
    return [JAVA, '-cp', COBWEB, 'KeyDriver', sched_path] + names, env


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('label')
    ap.add_argument('--attacker', type=int, default=1)
    ap.add_argument('--target', type=int, default=2)
    ap.add_argument('--rounds', type=int, default=30)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--modes', default='still,wiggle,freeze', help='comma-separated, cycled through round by round')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(fuzz.OUT, exist_ok=True)
    A, B = a.attacker, a.target
    pa, pb = f'AidanFuzz{A}', f'AidanFuzz{B}'
    ox, oz = fuzz.origin(A)
    y = fuzz.FLOOR_Y + 1
    tail = fuzz.Tail()
    tail.start()
    rc = Rcon()
    for c in (A, B):
        fuzz.play(rc, tail, fuzz.scenario(c * 1_000_000 - 1, ticks=20), c)                 # warm-up, like the suite
    # a flat stone floor and nothing else in the way; the target takes hits without damage or knockback, so its
    # movement is only its own
    rc(f'fill {ox - 4} {fuzz.FLOOR_Y} {oz - 4} {ox + 4} {fuzz.FLOOR_Y} {oz + 8} minecraft:stone')
    rc(f'fill {ox - 4} {y} {oz - 4} {ox + 4} {y + 5} {oz + 8} minecraft:air')
    for p in (pa, pb):
        for cmd in (f'clear {p}', f'effect clear {p}', f'gamemode survival {p}',
                    f'effect give {p} minecraft:resistance 1000000 4 true', f'effect give {p} minecraft:saturation 1000000 0 true'):
            rc(cmd)
    rc(f'attribute {pb} minecraft:knockback_resistance base set 1')
    rc(f'attribute {pa} minecraft:knockback_resistance base set 1')
    time.sleep(1)
    records, t0 = [], time.time()
    for r in range(a.rounds):
        rng = random.Random(a.seed * 100_003 + r)
        modes = [m for m in a.modes.split(',') if m in MODES]
        mode = modes[r % len(modes)]
        marker = 810_000_000 + a.seed * 1000 + r
        sa, sb = os.path.join(fuzz.OUT, f'duel-a{A}.txt'), os.path.join(fuzz.OUT, f'duel-t{B}.txt')
        with open(sa, 'w') as f:
            f.write(attacker_schedule(rng, A, mode, marker, ox, oz, y))
        with open(sb, 'w') as f:
            f.write(target_schedule(rng, B, ox, oz, y, mode))
        trace = f'{a.label}-r{r:02d}-{mode}.txt'
        rec = {'round': r, 'mode': mode, 'marker': marker, 'trace': trace}
        cmd_b, env_b = driver(B, sb)
        exact = os.path.join(OUT, f'{a.label}-r{r:02d}-{mode}-exact.txt') if mode in SPRINT_MODES else None
        cmd_a, env_a = driver(A, sa, os.path.join(OUT, trace), exact)
        tb = subprocess.Popen(cmd_b, env=env_b, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        t1 = time.time()
        try:
            ra = subprocess.run(cmd_a, env=env_a, capture_output=True, text=True, timeout=ACT / 20 + 120)
            rec['driver'] = (ra.stdout + ra.stderr).strip().splitlines()[-2:]
            rec['flags'] = [['DriverError', '']] if ra.returncode else [list(f) for f in tail.result(A, marker)]
        except subprocess.TimeoutExpired:
            rec['flags'] = [['DriverTimeout', '']]
        try:
            out_b, _ = tb.communicate(timeout=60)
            rec['target_driver'] = (out_b or '').strip().splitlines()[-1:]
        except subprocess.TimeoutExpired:
            tb.kill()
            rec['target_driver'] = ['timeout']
        rec['seconds'] = round(time.time() - t1, 1)
        records.append(rec)
        print(f"round {r} {mode}: {rec['flags']} {rec['seconds']}s", flush=True)
    rt = os.path.join(os.path.dirname(SERVER_LOG), 'rt.log')
    if os.path.exists(rt):
        shutil.copy(rt, os.path.join(OUT, f'rt-{a.label}.log'))
    json.dump({'label': a.label, 'attacker': A, 'target': B, 'minutes': round((time.time() - t0) / 60, 1), 'rounds': records},
              open(os.path.join(OUT, f'duel-{a.label}.json'), 'w'), indent=1)
    errors = sum(1 for r in records if any(f[0] in ('DriverError', 'DriverTimeout') for f in r['flags']))
    flagged = sum(1 for r in records if fuzz.real([tuple(f) for f in r['flags']]))
    print(f'duel {a.label}: {len(records)} rounds in {round((time.time() - t0) / 60, 1)} min, {flagged} with a Grim flag, '
          f'driver errors {errors}, rt.log {"copied" if os.path.exists(rt) else "MISSING"}')


if __name__ == '__main__':
    main()
