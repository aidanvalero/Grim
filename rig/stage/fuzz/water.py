# Ghost blocks from a bucket or a lily pad on a client before 1.19 (11-30).
# These are "use item": the client runs its own ray and changes the block itself. A client before 1.20.5 runs that ray
# 5 blocks, a 1.20.5+ server stops at the block interaction range (4.5), and before 1.17 the server also runs it from a
# rotation a tick old. The server only updates the block its own ray hit, and a client before 1.19 never takes a
# predicted block back. Grim replays the client's ray, so its world has the client's block too. The block is then there
# for the client and for Grim and never on the server.
# One client (the actor) plays one of --modes with real key presses:
#   flick      water bucket: looks up at the sky, then on one tick looks down at its feet and right-clicks, holds jump
#   steady     water bucket: looks at its feet for ten ticks first, then right-clicks and holds jump. The server puts
#              the water there too: the ordinary case
#   far        water bucket: turns on the click tick to the floor 4.6 blocks away (past the crosshair's 4.5, so no
#              block click goes out, inside the old bucket ray's 5), then walks through that block
#   farsteady  far without the turn: it looks there for ten ticks first
#   scoop      empty bucket at a water source in a pit 4.6 blocks away, then walks into the pit
#   lily       lily pad onto that water source, then walks across the pit
#   mlg        water bucket: falls 6 blocks looking straight down and right-clicks 2 blocks above the floor, the way a
#              player breaks a fall. The server places it too
# Its KeyDriver writes, every client tick, where it is and whether the client has it in water (HIT_TRACE, water=). The
# server is asked twice whether the block the client's ray chose is what the client made it, and says so in its log, and
# Grim's debug branch logs where its own copy landed (rt.log, W). Nothing here expects a flag.
# With HOLD_LAG_FILE set (the 1.14.4 client's relay) the actor's ping changes every len(modes) rounds through LAGS.
#   python3 -I fuzz/water.py <label> --actor 1 [--rounds 27] [--modes flick,far,steady]
#   traces, rt-<label>.log and water-<label>.json go to /out/water when /out exists (the CI container), else fuzz/out/water
import argparse, json, os, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, JAVA, HERE as COBWEB, SERVER_LOG

OUT = '/out/water' if os.path.isdir('/out') else os.path.join(fuzz.OUT, 'water')
LAGS = [(0, 0), (15, 25), (60, 90)]
LAG_FILE = os.environ.get('HOLD_LAG_FILE')
USE = 18                                # the tick it right-clicks on
HOLD = USE + 4                          # holds a key from here
END = HOLD + 40
LANES = (-6, -4, -2, 0, 2, 4, 6)        # a fresh strip of floor every round, the actor starts at its -z end
FEET, FAR, PIT = 80, 20.5, 22.1         # pitch onto its own floor block, onto the floor 4.6 away, onto water in a pit there
# item in hand, pitch it clicks at, ticks before the click it starts looking there, key held afterwards,
# the block the client's ray changes (blocks ahead, blocks up from its feet) and what the client makes it,
# water source in a pit 4 blocks ahead, blocks above the floor it starts
STYLE = {
    'flick':     dict(item='water_bucket', pitch=FEET, early=0, key='jump', ahead=0, up=0, makes='water'),
    'steady':    dict(item='water_bucket', pitch=FEET, early=10, key='jump', ahead=0, up=0, makes='water'),
    'far':       dict(item='water_bucket', pitch=FAR, early=0, key='forward', ahead=4, up=0, makes='water'),
    'farsteady': dict(item='water_bucket', pitch=FAR, early=10, key='forward', ahead=4, up=0, makes='water'),
    'scoop':     dict(item='bucket', pitch=PIT, early=10, key='forward', ahead=4, up=-1, makes='air', pit=True),
    'lily':      dict(item='lily_pad 16', pitch=PIT, early=10, key='forward', ahead=4, up=0, makes='lily_pad', pit=True),
    'mlg':       dict(item='water_bucket', pitch=90, early=0, key=None, ahead=0, up=0, makes='water', drop=6, use=12),
}
MODES = list(STYLE)


def schedule(a, marker, x, y, z, mode):
    p = f'AidanFuzz{a}'
    st = STYLE[mode]
    use = st.get('use', USE)
    block = f'{int(x - 0.5)} {y + st["up"]} {int(z - 0.5) + st["ahead"]}'    # the block the client's ray changes

    def ask(tag):
        say = f'say FUZZ c{a} s{marker} block'
        return [f'rcon execute if block {block} minecraft:{st["makes"]} run {say} same {tag}',
                f'rcon execute unless block {block} minecraft:{st["makes"]} run {say} differs {tag}']

    drop = st.get('drop', 0)
    look0 = 90 if drop else -60
    ev = [(0, f'rcon tp {p} {x} {y + drop} {z} 0 {look0}'), (1, f'sync {x} {y + drop}.0 {z}'), (2, 'press hotbar 0'),
          (3, f'rcon say FUZZ c{a} s{marker} start')]
    if not drop:
        # the rotation the server uses is whatever went out before the click
        ev.append((use - st['early'], f'look 0 {st["pitch"]}'))
    ev += [(use, 'down use'), (use + 1, 'up use')]
    ev += [(use + 3, c) for c in ask('early')]
    if st['key']:
        ev += [(HOLD, f'down {st["key"]}'), (END, f'up {st["key"]}')]
    ev += [(END - 4, c) for c in ask('late')]
    ev += [(END + 3, f'rcon say FUZZ c{a} s{marker} end'), (END + 7, 'end')]
    order = {'look': 0, 'up': 1, 'down': 2}
    return ''.join(f'{t} {what}\n' for t, what in sorted(ev, key=lambda l: (l[0], order.get(l[1].split()[0], 3)))), block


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
    ap.add_argument('--rounds', type=int, default=27)
    ap.add_argument('--modes', default='flick,far,steady')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(fuzz.OUT, exist_ok=True)
    A = a.actor
    pa = f'AidanFuzz{A}'
    ox, oz = fuzz.origin(A)
    y = fuzz.FLOOR_Y + 1
    modes = [m for m in a.modes.split(',') if m in STYLE]
    tail = fuzz.Tail()
    tail.start()
    rc = Rcon()
    fuzz.play(rc, tail, fuzz.scenario(A * 1_000_000 - 1, ticks=20), A)                    # warm-up, like the suite
    for cmd in (f'clear {pa}', f'effect clear {pa}', f'gamemode survival {pa}',
                f'effect give {pa} minecraft:resistance 1000000 4 true', f'effect give {pa} minecraft:saturation 1000000 0 true'):
        rc(cmd)
    time.sleep(1)
    records, t0 = [], time.time()
    for r in range(a.rounds):
        mode = modes[r % len(modes)]
        st = STYLE[mode]
        lag = LAGS[(r // len(modes)) % len(LAGS)] if LAG_FILE else (0, 0)
        if LAG_FILE:
            with open(LAG_FILE, 'w') as f:
                f.write(f'{lag[0]} {lag[1]}\n')
        marker = 830_000_000 + r
        x, z = ox + LANES[r % len(LANES)] + 0.5, oz - 6 + 0.5
        # park the actor off the floor being reset, then turn the whole play area to stone and back: that sends every
        # block there again, so a block only the client had from an earlier round is gone on the client too
        rc(f'tp {pa} {ox + 8.5} {y} {oz + 8.5} 0 0')
        time.sleep(0.4)
        rc(f'fill {ox - 7} {y} {oz - 7} {ox + 7} {y + 2} {oz + 7} minecraft:stone')
        rc(f'fill {ox - 7} {y} {oz - 7} {ox + 7} {y + 2} {oz + 7} minecraft:air')
        rc(f'fill {ox - 9} {fuzz.FLOOR_Y} {oz - 9} {ox + 9} {fuzz.FLOOR_Y} {oz + 9} minecraft:dirt')
        rc(f'fill {ox - 9} {fuzz.FLOOR_Y} {oz - 9} {ox + 9} {fuzz.FLOOR_Y} {oz + 9} minecraft:stone')
        if st.get('pit'):
            rc(f'setblock {int(x - 0.5)} {fuzz.FLOOR_Y} {int(z - 0.5) + 4} minecraft:water')   # stone all round: it can't flow
        rc('kill @e[type=minecraft:item]')
        rc(f'clear {pa}')
        rc(f'item replace entity {pa} hotbar.0 with minecraft:{st["item"]}')
        time.sleep(0.6)
        sched = os.path.join(fuzz.OUT, f'water-a{A}.txt')
        text, block = schedule(A, marker, x, y, z, mode)
        with open(sched, 'w') as f:
            f.write(text)
        trace = f'{a.label}-r{r:02d}-{mode}.txt'
        rec = {'round': r, 'mode': mode, 'marker': marker, 'trace': trace, 'lag': list(lag), 'block': block, 'makes': st['makes']}
        cmd, env = driver(A, sched, os.path.join(OUT, trace))
        t1 = time.time()
        try:
            ra = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=END / 20 + 120)
            rec['driver'] = (ra.stdout + ra.stderr).strip().splitlines()[-2:]
            rec['flags'] = [['DriverError', '']] if ra.returncode else [list(f) for f in tail.result(A, marker)]
        except subprocess.TimeoutExpired:
            rec['flags'] = [['DriverTimeout', '']]
        rec['seconds'] = round(time.time() - t1, 1)
        records.append(rec)
        print(f"round {r} {mode} lag {lag}: {rec['flags']} {rec['seconds']}s", flush=True)
    if LAG_FILE:
        with open(LAG_FILE, 'w') as f:
            f.write('0 0\n')
    rt = os.path.join(os.path.dirname(SERVER_LOG), 'rt.log')
    if os.path.exists(rt):
        shutil.copy(rt, os.path.join(OUT, f'rt-{a.label}.log'))
    json.dump({'label': a.label, 'actor': A, 'minutes': round((time.time() - t0) / 60, 1), 'rounds': records},
              open(os.path.join(OUT, f'water-{a.label}.json'), 'w'), indent=1)
    errors = sum(1 for r in records if any(f[0] in ('DriverError', 'DriverTimeout') for f in r['flags']))
    flagged = sum(1 for r in records if fuzz.real([tuple(f) for f in r['flags']]))
    print(f'water {a.label}: {len(records)} rounds in {round((time.time() - t0) / 60, 1)} min, {flagged} with a Grim flag, '
          f'driver errors {errors}, rt.log {"copied" if os.path.exists(rt) else "MISSING"}')


if __name__ == '__main__':
    main()
