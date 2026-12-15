# The sink cases of cases.py with 1.8 commands, for run_18.sh. One thread per client, every case `runs` times, then one
# line per run: client, case, whether the block under the player really went (testforblock)
import os, subprocess, sys, threading, time
import cases, fuzz

RUNS = int(sys.argv[1]); V = {1: '1.8.9', 2: '1.12.2', 3: '1.14.4'}
CASES = [('water', True, False), ('water', False, False), ('lava', False, False), (None, True, False), ('water', False, True), ('lava', False, True)]
B = lambda b: 'minecraft:grass' if b == 'grass_block' else f'minecraft:{b}'


def old(cmd):
    # the modern rcon commands of a scenario, as 1.8 ones; None for what 1.8 has no command for (only logging)
    if cmd.startswith('say '): return cmd
    if cmd.startswith('item replace'): return f'minecraft:replaceitem entity {cmd.split()[3]} slot.hotbar.0 minecraft:diamond_shovel 1'
    if cmd.startswith('setblock '): return 'minecraft:' + cmd
    return None


def one(rc, c, fluid, dig, walk, mark):
    ox, oz = fuzz.origin(c); y, p = fuzz.FLOOR_Y, f'AidanFuzz{c}'
    sc = cases.sink(c, fluid, dig, walk)[0]
    rc(f'minecraft:fill {ox - 10} {y + 1} {oz - 10} {ox + 10} {y + 7} {oz + 10} minecraft:air')
    rc(f'minecraft:fill {ox - 10} {y - 2} {oz - 10} {ox + 10} {y - 1} {oz + 10} minecraft:dirt')
    rc(f'minecraft:fill {ox - 10} {y} {oz - 10} {ox + 10} {y} {oz + 10} minecraft:grass')
    for _, a, b in sc['build']:
        rc(f'minecraft:fill {ox + a[0]} {y + a[1]} {oz + a[2]} {ox + a[3]} {y + a[4]} {oz + a[5]} {B(b)}')
    for e in ('clear', 'minecraft:resistance 600 9 true', 'minecraft:fire_resistance 600 0 true'): rc(f'minecraft:effect {p} {e}')
    sc['events'] = [(t, a, old(v)) if a == 'rcon' else (t, a, v) for t, a, v in sc['events'] if a != 'rcon' or old(v)]
    path = os.path.join(fuzz.OUT, f'sched-c{c}.txt')
    with open(path, 'w') as f: f.write(fuzz.schedule(dict(sc, seed=mark), c).replace(' rcon tp ', ' rcon minecraft:tp '))
    env = dict(os.environ, JDWP_PORT=str(5005 + c))
    r = subprocess.run([fuzz.JAVA, '-cp', fuzz.COBWEB, 'KeyDriver', path, os.path.join(fuzz.COBWEB, os.environ[f'NAMES_{c}'])], env=env, capture_output=True, text=True, timeout=120)
    below = rc(f'minecraft:testforblock {ox} {y} {oz} minecraft:grass').strip()[:90]
    rc(f'minecraft:clear {p}')
    return f'{"ok" if r.returncode == 0 else "DRIVER " + (r.stdout + r.stderr).strip()[-160:]} | {below}'


def client(c):
    time.sleep(2 * c)
    for _try in range(20):
        try: rc = fuzz.Rcon(); rc(f'minecraft:testfor AidanFuzz{c}'); break
        except Exception as e: print(c, 'rcon not ready', type(e).__name__, e, flush=True); time.sleep(3)
    ox, oz = fuzz.origin(c); p = f'AidanFuzz{c}'
    rc(f'minecraft:effect {p} minecraft:resistance 600 9 true'); print(c, rc(f'minecraft:tp {p} {ox + 0.5} 120 {oz + 0.5} 0 0').strip(), flush=True); time.sleep(6)
    for r in range(RUNS):
        for i, (f, d, w) in enumerate(CASES):
            mark = 900000000 + c * 100000 + r * 100 + i
            try: res = one(rc, c, f, d, w, mark)
            except Exception as e: res = f'ERROR {type(e).__name__} {str(e)[:140]}'
            print(f'{V[c]} {f or "dry"}-{"walk" if w else "dig" if d else "pop"} run {r} {res}', flush=True)


os.makedirs(fuzz.OUT, exist_ok=True)
for _try in range(20):      # 12-15: a fresh 1.8 server refused or dropped the first rcon connection once and the run ended empty
    try: boot = fuzz.Rcon(); boot('minecraft:testfor AidanFuzz1'); break
    except Exception as e: print('rcon not ready', type(e).__name__, e, flush=True); time.sleep(3)
boot('minecraft:setworldspawn 1048 100 1000'); boot('minecraft:gamerule doDaylightCycle false')
T = [threading.Thread(target=client, args=(c,)) for c in V]; [t.start() for t in T]; [t.join() for t in T]
