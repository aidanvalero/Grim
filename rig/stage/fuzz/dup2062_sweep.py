# 11-15: ManInMyVan's PR 2062 ("stricter duplicate handling", strict-duplicate-handling: queue a possible 1.17 duplicate
# movement packet until the next packet, only call it a duplicate when a USE_ITEM follows, and want the same position +
# rotation for all duplicates of one tick). His ask in #on-topic 2026-05-04: "it'd be nice if someone checked if [the PR]
# doesn't cause any issues". Only 1.17 - 1.20.6 clients send the duplicate (a position + rotation packet right before
# every USE_ITEM), so the client is 1.18.1 through ViaBackwards; 26.3 is the control that never sends one.
# One client, vanilla inputs only, so every flag is a false one. Each run also records whether the action still worked
# (items left, block there, height) and what the console said. A debug build prints "DUPQ ..." lines, counted per run.
#   python -I fuzz/dup2062_sweep.py <label> [runs] [all|lag|control|debug|<case name>;<case name>]
#   saves fuzz/out/dup2062-<label>.json                    (NAMES / RIG_VERSION / RIG_JOINPORT come from cobweb\run-2062.ps1)
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, SERVER_LOG, ANSI

label = sys.argv[1]
runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
which = sys.argv[3] if len(sys.argv) > 3 else 'all'
C = 1
P = f'AidanFuzz{C}'
ox, oz = fuzz.origin(C)
Y = fuzz.FLOOR_Y


def hold(a, b, key):
    return [(a, 'down', key), (b, 'up', key)]


def spin(a, b, step=12.0):
    return [(t, 'flick', f'{round((t - a + 1) * step, 3)} 0') for t in range(a, b)]


def give(*items):
    # RIG_18_CMDS: a 1.8.8 server, no offhand there
    if os.environ.get('RIG_18_CMDS'):
        return [(2, 'rcon', f'replaceitem entity {P} slot.{slot} minecraft:{item}') for slot, item in items if slot != 'weapon.offhand']
    # RIG_OLD_CMDS: a 1.16.5 server (the run-2062-1165 runner) only has replaceitem
    if os.environ.get('RIG_OLD_CMDS'):
        return [(2, 'rcon', f'replaceitem entity {P} {slot} minecraft:{item}') for slot, item in items]
    return [(2, 'rcon', f'item replace entity {P} {slot} with minecraft:{item}') for slot, item in items]


def tp_at(t):
    return [(t, 'rcon', f'tp {P} {ox + 0.5} {Y + 1} {oz + 3.5}')]      # no rotation given, so the client keeps its own


APPLE, BOW, SHIELD = give(('hotbar.0', 'golden_apple 1')), give(('hotbar.0', 'bow'), ('inventory.0', 'arrow 8')), give(('hotbar.0', 'diamond_sword'), ('weapon.offhand', 'shield'))
SNOW, PEARL, STONE = give(('hotbar.0', 'snowball 16')), give(('hotbar.0', 'ender_pearl 4')), give(('hotbar.0', 'stone 16'))
EAT, DRAW, BLOCK, THROW, TAP = hold(20, 62, 'use'), hold(20, 46, 'use'), hold(20, 55, 'use'), hold(20, 40, 'use'), hold(20, 21, 'use')
FWD, SPRINT, JUMP = hold(10, 70, 'forward'), hold(10, 70, 'sprint'), hold(10, 70, 'jump')
DOWN, FLOOR60 = [(8, 'flick', '0 90')], [(8, 'flick', '0 60')]

# name: (events, items to count afterwards)
CASES = {
    'stand, eat golden apple':            (APPLE + EAT, ['golden_apple']),
    'stand, bow':                         (BOW + DRAW, ['arrow']),
    'stand, sword + shield up':           (SHIELD + BLOCK, []),
    'stand, ender pearl down':            (PEARL + DOWN + TAP, ['ender_pearl']),
    'stand, snowballs':                   (SNOW + THROW, ['snowball']),
    'stand, water bucket on the floor':   (give(('hotbar.0', 'water_bucket')) + FLOOR60 + TAP, ['bucket', 'water_bucket']),
    'stand, empty hand':                  (THROW, []),
    'turn, no item':                      (spin(10, 75), []),
    'turn, eat golden apple':             (APPLE + spin(10, 75) + EAT, ['golden_apple']),
    'turn, snowballs':                    (SNOW + spin(10, 75) + THROW, ['snowball']),
    'turn, bow':                          (BOW + spin(10, 75) + DRAW, ['arrow']),
    'turn, sword + shield up':            (SHIELD + spin(10, 75) + BLOCK, []),
    'walk, eat golden apple':             (APPLE + FWD + EAT, ['golden_apple']),
    'walk, snowballs':                    (SNOW + FWD + THROW, ['snowball']),
    'walk, sword + shield up':            (SHIELD + FWD + BLOCK, []),
    'walk, bow':                          (BOW + FWD + DRAW, ['arrow']),
    'sprint, snowballs':                  (SNOW + FWD + SPRINT + THROW, ['snowball']),
    'sprint, eat golden apple':           (APPLE + FWD + SPRINT + EAT, ['golden_apple']),
    'sprint, ender pearl':                (PEARL + FWD + SPRINT + TAP, ['ender_pearl']),
    'sprint jump, snowballs':             (SNOW + FWD + SPRINT + JUMP + THROW, ['snowball']),
    'jump in place, eat golden apple':    (APPLE + JUMP + EAT, ['golden_apple']),
    'sprint jump + turn, snowballs':      (SNOW + FWD + SPRINT + JUMP + spin(10, 75, 6.0) + THROW, ['snowball']),
    'place one stone on the floor':       (STONE + FLOOR60 + TAP, ['stone']),
    'pillar up (jump + hold use)':        (STONE + DOWN + hold(20, 60, 'jump') + hold(20, 60, 'use'), ['stone']),
    'snowballs aimed at the floor':       (SNOW + DOWN + THROW, ['snowball']),
    'eat, server teleport mid':           (APPLE + hold(20, 70, 'use') + tp_at(35), ['golden_apple']),
    'snowballs, server teleport mid':     (SNOW + hold(20, 44, 'use') + tp_at(30), ['snowball']),
    'turn, server teleport mid':          (spin(10, 75) + tp_at(40), []),
}
# 12-22: in a vehicle every position + rotation packet counts as a duplicate, November didn't run any. The client gets in
# with its own use key, /ride is 1.19.4+. OLD = the 1.8 entity names
OLD18 = bool(os.environ.get('RIG_18_CMDS'))
CART = 'MinecartRideable' if OLD18 else 'minecraft:minecart'
BOAT = 'Boat' if OLD18 else 'minecraft:oak_boat' if os.environ.get('REPRO_SERVER') == 'repro263' else 'minecraft:boat'


def ride(kind, z, pitch):
    return [(4, 'rcon', f'summon {kind} {ox + 0.5} {Y + 1} {oz + z}'), (14, 'flick', f'0 {pitch}')] + hold(18, 19, 'use')


VEH = {
    'minecart, eat golden apple':         (APPLE + ride(CART, 2.5, 32) + hold(32, 74, 'use'), ['golden_apple']),
    'minecart, snowballs':                (SNOW + ride(CART, 2.5, 32) + hold(32, 52, 'use'), ['snowball']),
    'minecart, turn + snowballs':         (SNOW + ride(CART, 2.5, 32) + spin(30, 75) + hold(32, 52, 'use'), ['snowball']),
    'minecart, sword + shield up':        (SHIELD + ride(CART, 2.5, 32) + hold(32, 67, 'use'), []),
    'boat, snowballs':                    (SNOW + ride(BOAT, 3.0, 28) + hold(32, 52, 'use'), ['snowball']),
    'boat, steer + snowballs':            (SNOW + ride(BOAT, 3.0, 28) + hold(28, 70, 'forward') + hold(32, 52, 'use'), ['snowball']),
    'minecart, get out + eat':            (APPLE + ride(CART, 2.5, 32) + hold(30, 33, 'sneak') + hold(34, 76, 'use'), ['golden_apple']),
}
CASES.update(VEH)
# 26.3 only: 2.0's boat runs ended with the player on the ground, the option's still in the boat. When does it get out?
ASK = [(t, 'rcon', f'execute as {P} on vehicle run say RIDING {t}') for t in (24, 31, 40, 50, 60, 70, 79)]
PROBE = {'boat, sit still': (SNOW + ride(BOAT, 3.0, 28) + ASK, ['snowball']),
         'boat, snowballs': (SNOW + ride(BOAT, 3.0, 28) + hold(32, 52, 'use') + ASK, ['snowball']),
         'boat, one snowball': (SNOW + ride(BOAT, 3.0, 28) + hold(32, 33, 'use') + ASK, ['snowball']),
         'minecart, snowballs': (SNOW + ride(CART, 2.5, 32) + hold(32, 52, 'use') + ASK, ['snowball'])}
if which == 'probe':
    CASES.update(PROBE)
SHORT = ['stand, eat golden apple', 'stand, sword + shield up', 'stand, snowballs', 'turn, no item', 'turn, eat golden apple',
         'walk, snowballs', 'sprint jump, snowballs', 'pillar up (jump + hold use)', 'eat, server teleport mid']
names = list(PROBE) if which == 'probe' else list(VEH) if which == 'veh' else [n for n in CASES if n not in VEH] if which in ('all', 'debug') else SHORT if which in ('lag', 'control') else [n.strip() for n in which.split(';')]

tail = fuzz.Tail()
tail.start()
rc = Rcon()


def count(item):
    if os.environ.get('RIG_18_CMDS'):
        m = re.search(r'has (\d+) items', rc(f'clear {P} minecraft:{item} -1 0'))
        return int(m.group(1)) if m else 0
    m = re.search(r'Found (\d+)', rc(f'clear {P} minecraft:{item} 0'))
    return int(m.group(1)) if m else 0


def has(x, y, z, block):
    if os.environ.get('RIG_18_CMDS'):
        return any('Successfully found' in rc(f'testforblock {x} {y} {z} minecraft:{b}') for b in (block, 'flowing_' + block))
    return 'passed' in rc(f'execute if block {x} {y} {z} minecraft:{block}')


def online():
    try:
        return P in rc('list')
    except Exception:
        return False


def relaunch():
    # 12-22, cloud: rig/dup.sh's client.sh starts the client again and waits for it (about a minute on software GL). At
    # most RIG_RELAUNCHES times, after that the rest of the runs count as not online
    global relaunches
    relaunches += 1
    subprocess.run(['bash', '/rig/client.sh'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600)
    time.sleep(3)
    rc(f'gamemode survival {P}')


relaunches = 0
out = {}
for name in names:
    events, items = CASES[name]
    for k in range(runs):
        if not online():
            if relaunches >= int(os.environ.get('RIG_RELAUNCHES', '10')):
                out.setdefault(name, []).append({'run': k, 'flags': {'NotOnline': 1}, 'first': [], 'left': {}, 'blocks': {}, 'y': None,
                                                 'online_after': False, 'exceptions': 0, 'lost': [], 'dupq': {'queued': 0, 'as duplicate': 0, 'as movement': 0, 'stock duplicate': 0}, 'dupq_next': [], 'arrive': [0, 0]})
                continue
            relaunch()
        rc(f'clear {P}')
        start = os.path.getsize(SERVER_LOG)
        sc = fuzz.fresh({'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 80, 'events': events})
        raw = fuzz.play(rc, tail, sc, C)
        time.sleep(0.5)
        still = online()
        riding = 'n/a' if not still or name not in VEH or OLD18 else 'yes' if 'RootVehicle' in rc(f'data get entity {P}') else 'no'
        left = {i: count(i) for i in items} if still else {}
        pos = rc(f'data get entity {P} Pos') if still else ''
        m = re.search(r'\[(-?[\d.]+)d, (-?[\d.]+)d, (-?[\d.]+)d\]', pos)
        blocks = {}
        if still and name.startswith('place one stone'):
            blocks['stone ahead'] = has(ox, Y + 1, oz + 1, 'stone')
        if still and 'water bucket' in name:
            blocks['water ahead'] = has(ox, Y + 1, oz + 1, 'water')
        with open(SERVER_LOG, 'rb') as f:
            f.seek(start)
            text = ANSI.sub('', f.read().decode('utf-8', 'replace'))
        flags = {}
        for c, _ in raw:
            flags[c] = flags.get(c, 0) + 1
        rec = {'run': k, 'flags': flags, 'first': [list(x) for x in raw[:3]], 'left': left, 'blocks': blocks,
               'y': round(float(m.group(2)) - (Y + 1), 3) if m else None, 'online_after': still,
               'riding': riding, 'ride_at': sorted({int(x) for x in re.findall(r'RIDING (\d+)', text)}), 'exceptions': len(re.findall(r'Exception|An error has occurred', text)),
               'lost': re.findall(rf'{P} lost connection: ([^\n]*)', text)[:1],
               'dupq': {k2: len(re.findall(p2, text)) for k2, p2 in (('queued', r'DUPQ queue'), ('as duplicate', r'DUPQ flush dup=true'), ('as movement', r'DUPQ flush dup=false'), ('stock duplicate', r'DUPQ stock'))},
               'dupq_next': sorted(set(re.findall(r'DUPQ flush dup=false next=(\w+)', text))),
               'arrive': [len(re.findall(r'DUPQ arrive dup=true', text)), len(re.findall(r'DUPQ arrive dup=false', text))]}
        out.setdefault(name, []).append(rec)
        for cmd in (f'clear {P}', f'kill @e[type={CART}]', f'kill @e[type={BOAT}]', 'kill @e[type=minecraft:arrow]', 'kill @e[type=minecraft:snowball]', 'kill @e[type=minecraft:ender_pearl]',
                    f'fill {ox - 10} {Y + 1} {oz - 10} {ox + 10} {Y + 7} {oz + 10} minecraft:air'):
            rc(cmd)
        json.dump(out, open(os.path.join(fuzz.OUT, f'dup2062-{label}.json'), 'w'), indent=1)

QUIET = {'NoEndMarker', 'DriverError', 'DriverTimeout', 'Unpaced'}
for name in names:
    rs = out[name]
    checks = {}
    for r in rs:
        for c, n in r['flags'].items():
            checks[c] = checks.get(c, 0) + n
    bad = sum(1 for r in rs if any(c not in QUIET for c in r['flags']))
    dq = [sum(r['dupq'][k] for r in rs) for k in ('queued', 'as duplicate', 'as movement', 'stock duplicate')]
    print(f'{label} | {name:<34} | {bad}/{len(rs)} runs flag {checks or ""} | left {[r["left"] for r in rs]} {[r["blocks"] for r in rs if r["blocks"]] or ""}'
          f' y {[r["y"] for r in rs]} | exc {sum(r["exceptions"] for r in rs)} lost {sum(1 for r in rs if r["lost"] or not r["online_after"])}'
          + (f' | DUPQ queued {dq[0]} dup {dq[1]} move {dq[2]} stock {dq[3]} next {sorted({n for r in rs for n in r["dupq_next"]})}' if any(dq) else ''))

rs = [r for n in names for r in out[n]]
flew = [r for r in rs if 'NotOnline' not in r['flags']]
tot = {}
for r in flew:
    for c, n in r['flags'].items():
        tot[c] = tot.get(c, 0) + n
print(f"TOTAL {label}: flew {len(flew)} of {len(rs)}, flagged {sum(1 for r in flew if any(c not in QUIET for c in r['flags']))}, kicked "
      f"{sum(1 for r in flew if r['lost'] or not r['online_after'])}, exceptions {sum(r['exceptions'] for r in flew)}, checks {tot}, queued "
      f"{sum(r['dupq']['queued'] for r in flew)}, replayed as duplicate {sum(r['dupq']['as duplicate'] for r in flew)} / as movement "
      f"{sum(r['dupq']['as movement'] for r in flew)}, arrived dup {sum(r['arrive'][0] for r in flew)} / not dup {sum(r['arrive'][1] for r in flew)}, "
      f"reasons {sorted({x for r in flew for x in r['lost']})[:3]}")
