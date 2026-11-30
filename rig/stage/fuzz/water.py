# Ghost water from a bucket on a client before 1.19 (11-30).
# A bucket is a "use item": the client runs its own ray from where it is looking this tick and places the water itself.
# Before 1.17 the server only has the rotation from the client's last movement packet, a tick old, so when the player
# turns and right-clicks on the same tick the server's ray lands somewhere else, or nowhere, and it only updates the
# block its own ray hit. Grim replays the client's ray with the rotation that follows the click, so its world has the
# client's water too. Clients before 1.19 never take a predicted block back, so that water stays for the client and for
# Grim, and the server never had it.
# One client (the actor) holds a water bucket and plays one of --modes with real key presses:
#   flick    looks up at the sky, then on one tick looks down at its feet and right-clicks, then holds jump. The
#            server's ray, from the old rotation, hits nothing. In water the jump is a slow rise, in air ordinary jumps
#   far      the same turn, but down at the floor 4.6 blocks away: past the crosshair's 4.5 (so no block click packet
#            goes out, only the use item) and inside the bucket ray's 5. Then it walks forward through that block
#   steady   looks down at its feet for ten ticks first, then right-clicks and holds jump: the server puts the water
#            there too
#   farsteady  far without the turn: it looks at that spot for ten ticks first. Tells a stale rotation apart from the
#            two sides simply reaching different distances (a 1.20.5+ server's bucket ray is 4.5, an old client's is 5)
# Its KeyDriver writes, every client tick, where it is and whether the client has it in water (HIT_TRACE, water=). The
# server is asked twice whether the block the client's ray chose is water and says so in its log, and Grim's
# debug/ghost-water branch logs where its own copy of the bucket landed (rt.log, W). Nothing here expects a flag.
# With HOLD_LAG_FILE set (the 1.14.4 client's relay) the actor's ping changes every len(modes) rounds through LAGS.
#   python3 -I fuzz/water.py <label> --actor 1 [--rounds 27] [--modes flick,far,steady]
#   traces, rt-<label>.log and water-<label>.json go to /out/water when /out exists (the CI container), else fuzz/out/water
import argparse, json, os, shutil, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, JAVA, HERE as COBWEB, SERVER_LOG

OUT = '/out/water' if os.path.isdir('/out') else os.path.join(fuzz.OUT, 'water')
MODES = ['flick', 'far', 'steady', 'farsteady']
LAGS = [(0, 0), (15, 25), (60, 90)]
LAG_FILE = os.environ.get('HOLD_LAG_FILE')
USE = 18                                # the tick it right-clicks on
HOLD = USE + 4                          # holds jump (or forward) from here
END = HOLD + 40
LANES = (-6, -4, -2, 0, 2, 4, 6)        # a fresh strip of floor every round, the actor starts at its -z end
# name: (pitch it clicks at, blocks ahead of the actor the client's ray puts the water, key held afterwards)
STYLE = {'flick': (80, 0, 'jump'), 'far': (20.5, 4, 'forward'), 'steady': (80, 0, 'jump'), 'farsteady': (20.5, 4, 'forward')}


def schedule(a, marker, x, y, z, mode):
    p = f'AidanFuzz{a}'
    pitch, ahead, key = STYLE[mode]
    block = f'{int(x - 0.5)} {y} {int(z - 0.5) + ahead}'           # where the client's ray puts the water

    def ask(tag):
        say = f'say FUZZ c{a} s{marker} block'
        return [f'rcon execute if block {block} minecraft:water run {say} water {tag}',
                f'rcon execute unless block {block} minecraft:water run {say} dry {tag}']

    ev = [(0, f'rcon tp {p} {x} {y} {z} 0 -60'), (1, f'sync {x} {y}.0 {z}'), (2, 'press hotbar 0'),
          (3, f'rcon say FUZZ c{a} s{marker} start')]
    # the rotation the server uses for the bucket is whatever went out before the click
    ev.append((USE - 10 if mode in ('steady', 'farsteady') else USE, f'look 0 {pitch}'))
    ev += [(USE, 'down use'), (USE + 1, 'up use')]
    ev += [(USE + 3, c) for c in ask('early')]
    ev += [(HOLD, f'down {key}'), (END, f'up {key}')]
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
    modes = [m for m in a.modes.split(',') if m in MODES]
    tail = fuzz.Tail()
    tail.start()
    rc = Rcon()
    fuzz.play(rc, tail, fuzz.scenario(A * 1_000_000 - 1, ticks=20), A)                    # warm-up, like the suite
    for cmd in (f'clear {pa}', f'effect clear {pa}', f'gamemode survival {pa}',
                f'effect give {pa} minecraft:resistance 1000000 4 true', f'effect give {pa} minecraft:saturation 1000000 0 true'):
        rc(cmd)
    rc(f'fill {ox - 9} {fuzz.FLOOR_Y} {oz - 9} {ox + 9} {fuzz.FLOOR_Y} {oz + 9} minecraft:stone')
    time.sleep(1)
    records, t0 = [], time.time()
    for r in range(a.rounds):
        mode = modes[r % len(modes)]
        lag = LAGS[(r // len(modes)) % len(LAGS)] if LAG_FILE else (0, 0)
        if LAG_FILE:
            with open(LAG_FILE, 'w') as f:
                f.write(f'{lag[0]} {lag[1]}\n')
        marker = 830_000_000 + r
        x, z = ox + LANES[r % len(LANES)] + 0.5, oz - 6 + 0.5
        # park the actor off the floor being reset, then turn the whole play area to stone and back to air: that sends
        # every block there again, so water only the client had from an earlier round is gone on the client too
        rc(f'tp {pa} {ox + 8.5} {y} {oz + 8.5} 0 0')
        time.sleep(0.4)
        rc(f'fill {ox - 7} {y} {oz - 7} {ox + 7} {y + 2} {oz + 7} minecraft:stone')
        rc(f'fill {ox - 7} {y} {oz - 7} {ox + 7} {y + 2} {oz + 7} minecraft:air')
        rc('kill @e[type=minecraft:item]')
        rc(f'clear {pa}')
        rc(f'item replace entity {pa} hotbar.0 with minecraft:water_bucket')
        time.sleep(0.6)
        sched = os.path.join(fuzz.OUT, f'water-a{A}.txt')
        text, block = schedule(A, marker, x, y, z, mode)
        with open(sched, 'w') as f:
            f.write(text)
        trace = f'{a.label}-r{r:02d}-{mode}.txt'
        rec = {'round': r, 'mode': mode, 'marker': marker, 'trace': trace, 'lag': list(lag), 'block': block}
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
