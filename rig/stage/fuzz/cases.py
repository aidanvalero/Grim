# Known bugs as fixed suite cases (11-07). Each one is a bug the rig reproduced for a fix, kept as one scenario a client
# runs next to the random seeds: suite.py --cases runs them and files the results under case:<name>, so suite_diff.py
# lines them up between two builds the same way as seeds. A case flags on 2.0 until its fix merges and has to stay at 0
# after, and a PR that fixes one shows it as gone. A case with a 'version' needs that client (through ViaBackwards on
# the 26.3 server, rig/run_old.sh), the rest run on 26.3. The old client ones guard fixes that are in already: they
# flag on a 2.0 from before the fix and have to stay at 0 from it on.
#   build(name, client) -> (scenario, rcon commands to run before it, rcon commands to run after it)
#   pick('all' | 'old' | 'a,b' | 'shard:K/N') -> case names. shard:K/N is every Nth 26.3 case starting at K, old is
#   every case that needs an older client
import random

import fuzz

NETH5 = 'minecraft:netherite_pickaxe[minecraft:enchantments={"minecraft:efficiency":5}]'


def dig_down(client, height=60, y0=100):
    # fastbreak_sweep '1281 dig down 60, haste II': on a stone pillar, digging straight down with haste II and an eff V
    # netherite pick. 2.0 d8d7b37: 3/3 runs flag FastBreak, then GroundSpoof and Simulation as the cancelled blocks come back
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with {NETH5}') for h in range(9)]
    # bedrock under the pillar so a finished dig stops at y0; the tp puts the player on top looking straight down
    ev += [(4, 'rcon', f'setblock {ox} {y0 - 1} {oz} minecraft:bedrock'),
           (4, 'rcon', f'fill {ox} {y0} {oz} {ox} {y0 + height - 1} {oz} minecraft:stone'),
           (6, 'rcon', f'tp {p} {ox + 0.5} {y0 + height} {oz + 0.5} 0 90'),
           (20, 'down', 'attack'), (20 + 11 * height, 'up', 'attack'), (30 + 11 * height, 'grab', 'off')]
    sc = {'build': [], 'effects': [('haste', 1)], 'yaw': 0.0, 'ticks': 36 + 11 * height, 'events': ev}
    items = f'kill @e[type=minecraft:item,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 12},dx=24,dy=330,dz=24]'
    # back on the plot before the column goes, so nothing falls 160 blocks between runs
    after = [f'tp {p} {ox + 0.5} {fuzz.FLOOR_Y + 1} {oz + 0.5} 0 0',
             f'fill {ox} {y0 - 1} {oz} {ox} {y0 + height - 1} {oz} minecraft:air', f'clear {p}', items]
    return sc, [f'clear {p}', items], after


def dismount(client, vehicle):
    # dismount_sweep 'armor stand, off, no hit' and 'minecart, off, no hit': sprint north, /ride onto a seat the player
    # doesn't steer, and the server takes them off 20 ticks later with forward and sprint still held. 2.0 d8d7b37: 12/12
    # runs flag Simulation, sprint speed stays off after a server dismount. No vehicle is the control, 0 on every build
    ox, oz = fuzz.origin(client)
    p, tag = f'AidanFuzz{client}', f'dv{client}'
    start_z = oz + 0.5
    ev = [(0, 'flick', '180.0 20.0')]
    if vehicle:
        y, vz = fuzz.FLOOR_Y + 1, start_z - 2.5
        what = {'stand': f'armor_stand {ox + 0.5} {y} {vz} {{Marker:1b,Invisible:1b,NoGravity:1b,Tags:["{tag}"]}}',
                'minecart': f'minecart {ox + 0.5} {y} {vz} {{Rotation:[0f,0f],Tags:["{tag}"]}}'}[vehicle]
        ev += [(1, 'rcon', f'summon minecraft:{what}'), (4, 'down', 'forward'), (5, 'down', 'sprint'),
               (15, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'), (35, 'rcon', f'ride {p} dismount')]
    else:
        ev += [(5, 'down', 'sprint'), (35, 'down', 'forward')]
    ev += [(80, 'up', 'forward'), (80, 'up', 'sprint')]
    # the run leaves the 10 block plot build_world clears: a 5 wide lane north to 32 out
    lane = [('fill', (-2, 1, -32, 2, 6, -10), 'air'), ('fill', (-2, 0, -32, 2, 0, -10), 'grass_block')]
    sc = {'build': lane, 'effects': [], 'yaw': 180.0, 'ticks': 80, 'events': ev}
    before = [f'clear {p}', f'kill @e[type=!minecraft:player,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 34},dx=24,dy=24,dz=46]',
              f'kill @e[tag={tag}]']
    # a minecart left on the lane would be in the way of the next random scenario on this plot
    return sc, before, [f'kill @e[tag={tag}]']


def scaffold_refused(client, height=8, clicks=5, first=30):
    # scaffold_protect.py v2 with BreakGuard (#2961): an 8 high scaffolding column, the player on top looking straight
    # down, a click every 12 ticks, and every scaffolding break refused the way a protection plugin refuses it, so the
    # block comes back after the client already dropped into it. 2.0 d8d7b37 on the PC: 10/20 runs flag Simulation
    # (one client every run, the other none), PR #3004. BreakGuard only refuses scaffolding breaks and nothing else in
    # the suite breaks scaffolding, so it stays on once a run turns it on
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    top = fuzz.FLOOR_Y + 1 + height
    ev = [(2, 'rcon', f'tp {p} {ox + 0.5} {top} {oz + 0.5} 0 90'), (8, 'flick', '0 90')]
    for i in range(clicks):
        ev += [(first + 12 * i, 'down', 'attack'), (first + 12 * i + 2, 'up', 'attack')]
    sc = {'build': [('fill', (0, 1, 0, 0, height, 0), 'scaffolding')], 'effects': [], 'yaw': 0.0,
          'ticks': first + 12 * clicks + 20, 'events': ev}
    before = [f'clear {p}', f'kill @e[type=!minecraft:player,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 12},dx=24,dy=40,dz=24]',
              'breakguard on']
    return sc, before, []


def line(client, tool, block, hold, rounds=4):
    # fastbreak_sweep's line cases: 4 blocks in a line at eye height straight ahead (z +2..+5, yaw 0 pitch 0), so
    # breaking one puts the crosshair on the next. Each round refills the line and holds attack for `hold` ticks
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with {tool}') for h in range(9)]
    t = 10
    for _ in range(rounds):
        ev += [(t, 'rcon', f'fill {ox} {fuzz.FLOOR_Y + 2} {oz + 2} {ox} {fuzz.FLOOR_Y + 2} {oz + 5} minecraft:{block}'),
               (t + 2, 'down', 'attack'), (t + 2 + hold, 'up', 'attack')]
        t += hold + 12
    ev.append((t, 'grab', 'off'))
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': ev}
    items = f'kill @e[type=minecraft:item,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 12},dx=24,dy=30,dz=24]'
    return sc, [f'clear {p}', items], [f'clear {p}', items]


def hit_villager(client, dist):
    # 11-12: upstream 2f785fd (a vector allocation cleanup pushed straight to 2.0) made Reach compare the squared distance.
    # PC rig, 26.3: a villager whose near face is 2.5 blocks from the eyes flagged Reach 6.24650 on 6/6 hits (2.9:
    # 8.40594, 1.9: 3.60734), 0/24 on e457d55 and on the fix (#3017, merged as a10bbf8). Standing still, looking straight
    # ahead, three left clicks through Minecraft.startAttack. NoAI and Invulnerable so it stays put and takes every hit
    ox, oz = fuzz.origin(client)
    tag = f'rv{client}'
    z = oz + 0.5 + dist + 0.3          # a villager is 0.6 wide: its near face is 0.3 in front of its centre
    nbt = '{NoAI:1b,Silent:1b,Invulnerable:1b,Tags:["%s"]}' % tag
    ev = [(2, 'rcon', f'summon minecraft:villager {ox + 0.5} {fuzz.FLOOR_Y + 1} {z:.2f} {nbt}'),
          (14, 'startattack', ''), (24, 'startattack', ''), (34, 'startattack', '')]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 44, 'events': ev}
    return sc, [f'kill @e[tag={tag}]'], [f'kill @e[tag={tag}]']


def creative_land(client):
    # issue 2830 (26.2, Grim the only plugin, open since 2026-08-11 with no reply): "double press space to fly, and
    # then press shift until touch down", Simulation at the touchdown. Creative mode, two presses of jump 3 ticks
    # apart with the second held to climb, then sneak held to the floor and for a second after
    p = f'AidanFuzz{client}'
    ev = [(1, 'rcon', f'gamemode creative {p}'), (8, 'down', 'jump'), (9, 'up', 'jump'), (11, 'down', 'jump'),
          (26, 'up', 'jump'), (32, 'down', 'sneak'), (84, 'up', 'sneak')]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 90, 'events': ev}
    return sc, [f'gamemode survival {p}'], [f'gamemode survival {p}']


def bed_wake(client):
    # issue 2165 (1.21.5, open since 2025-06-21): "Sleeping through the night on a bed. When the morning comes, this will
    # happen": BadPacketsN and TickTimer on waking (a maintainer there: "a teleport is being missed"). A bed two blocks
    # ahead, night, one right click on it, and the night is skipped once this one player has slept its 100 ticks
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    bed = [f'setblock {ox} {y} {oz + 2} minecraft:red_bed[part=foot,facing=south]',
           f'setblock {ox} {y} {oz + 3} minecraft:red_bed[part=head,facing=south]']
    ev = [(0, 'flick', '0.0 35.0'), (2, 'rcon', 'time set 13000'), (12, 'down', 'use'), (14, 'up', 'use'),
          (150, 'down', 'forward'), (170, 'up', 'forward')]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 175, 'events': ev}
    before = ['gamerule minecraft:players_sleeping_percentage 1', 'difficulty peaceful', 'weather clear'] + bed
    after = [f'fill {ox} {y} {oz + 2} {ox} {y} {oz + 3} minecraft:air', 'time set 6000',
             'gamerule minecraft:players_sleeping_percentage 100', f'spawnpoint {p} {ox} {y} {oz}']
    return sc, before, after


def plain(sc):
    return lambda client: (dict(sc), [], [])


def tp_in_place(seed):
    # 12-01, a property instead of a known bug: a legit client the server teleports to where it already stands has to
    # stay clean. The suite's own random scenario for the seed (seeds 7000000+ were 0 flagged runs of 240 on stock 2.0
    # a21ff00 in four gates that night) plus one server teleport in place at a tick drawn from the seed. The second
    # command is only a marker: rcon output is not logged (broadcast-rcon-to-ops is off), so it says TPIN in the
    # console when the teleport command reported success, in order with Grim's alert lines
    def make(client):
        sc = fuzz.scenario(seed)
        t = random.Random(seed).randint(8, sc['ticks'] - 8)
        p = f'AidanFuzz{client}'
        sc['events'] = sc['events'] + [
            (t, 'rcon', f'execute as {p} at @s store success score {p} tpin run tp @s ~ ~ ~'),
            (t, 'rcon', f'execute if score {p} tpin matches 1 run say TPIN c{client} s{seed} t{t} ok')]
        return sc, ['scoreboard objectives add tpin dummy', f'scoreboard players set {p} tpin 0'], []
    return make


CASES = {
    'dig-down-60': {'make': dig_down, 'expect': 'FastBreak on 2.0 until #2987 merges (#1281)'},
    'dismount-stand': {'make': lambda c: dismount(c, 'stand'), 'expect': 'Simulation on 2.0 until #3006 merges'},
    'dismount-minecart': {'make': lambda c: dismount(c, 'minecart'), 'expect': 'Simulation on 2.0 until #3006 merges'},
    'dismount-control': {'make': lambda c: dismount(c, None), 'expect': '0 on every build'},
    'bed-wake': {'make': bed_wake, 'expect': 'issue 2165: BadPacketsN / TickTimer on waking reported on 1.21.5, not confirmed here yet'},
    'creative-land': {'make': creative_land, 'expect': 'issue 2830: Simulation at the touchdown reported on 26.2, not confirmed here yet'},
    # find s3000117, minimized: on slime, forward+right, let go of right and jump the next tick. 2.0 d8d7b37: 5/5 runs
    # flag Simulation (.001718 decaying), fixed on fix/slime-direction-change-2.0
    'slime-release-right': {'make': plain({
        'build': [('fill', (-4, 0, -5, 1, 0, -1), 'slime_block')], 'effects': [], 'yaw': -201.94885, 'ticks': 20,
        'events': [(7, 'down', 'forward'), (7, 'down', 'right'), (16, 'up', 'right'), (17, 'down', 'jump'),
                   (20, 'up', 'forward'), (20, 'up', 'jump')]}),
        'expect': 'Simulation on 2.0 until the slime direction fix merges'},
    # find s2022986, minimized: water and a white carpet next to a pit, strafing and sprinting. 2.0 d8d7b37: 5/5 runs flag
    # Simulation .040000. No fix yet
    'water-carpet': {'make': plain({
        'build': [('fill', (-1, -1, 1, 2, 0, 3), 'air'), ('set', (-3, 1, -1), 'water'), ('set', (2, 1, 2), 'white_carpet')],
        'effects': [], 'yaw': 308.76273, 'ticks': 57,
        'events': [(17, 'down', 'forward'), (17, 'down', 'left'), (17, 'down', 'sprint'), (25, 'up', 'left'),
                   (29, 'up', 'forward'), (29, 'up', 'sprint'), (29, 'down', 'right'), (54, 'up', 'right'),
                   (54, 'down', 'forward'), (54, 'down', 'sneak'), (54, 'down', 'sprint'), (57, 'up', 'forward'),
                   (57, 'up', 'sneak'), (57, 'up', 'sprint')]}),
        'expect': 'Simulation on 2.0, no fix yet'},
    'scaffold-refused': {'make': scaffold_refused, 'expect': 'Simulation on 2.0 some runs until #3004 merges (#2961)'},
    # combat, so a change to Reach shows up here: the random seeds and every case above are movement or digging only,
    # which is why a replay of them matched to the last digit on the commit that broke Reach (11-12)
    'reach-villager-2.5': {'make': lambda c: hit_villager(c, 2.5), 'expect': '0 on every build (Reach on 2f785fd only, #3017)'},
    'reach-villager-2.9': {'make': lambda c: hit_villager(c, 2.9), 'expect': '0 on every build (Reach on 2f785fd only, #3017)'},
    # old clients through ViaBackwards, all on the PC rig first (fastbreak_sweep.py). #2858: end stone bricks and the
    # wall 1.14 added were 0.8 hardness up to 1.14.4 and grim used 3, so every block flagged (1.14.4, iron pick: 41
    # FastBreak in 3/3 runs). Fixed by #3005
    'end-bricks-1.14.4': {'make': lambda c: line(c, 'minecraft:iron_pickaxe', 'end_stone_bricks', 40), 'version': '1.14.4',
                          'expect': 'FastBreak before #3005 (#2858), 0 after'},
    'end-brick-wall-1.14.4': {'make': lambda c: line(c, 'minecraft:iron_pickaxe', 'end_stone_brick_wall', 40),
                              'version': '1.14.4', 'expect': 'FastBreak before #3005 (#2858), 0 after'},
    # #2993: Via shows 1.21.8 and older a plain chest for copper chests, so a pickaxe mines chests at pickaxe speed there
    # and grim expected hand speed (1.21.8: 59 FastBreak, 1.18.1: 54, copper chests 15). Fixed by #3001
    'chest-pickaxe-1.21.8': {'make': lambda c: line(c, 'minecraft:iron_pickaxe', 'chest', 90), 'version': '1.21.8',
                             'expect': 'FastBreak before #3001 (#2993), 0 after'},
    'copper-chest-pickaxe-1.21.8': {'make': lambda c: line(c, 'minecraft:iron_pickaxe', 'copper_chest', 90),
                                    'version': '1.21.8', 'expect': 'FastBreak before #3001 (#2993), 0 after'},
    # 1.18.1's chest case is out with its client (rig/run_old.sh): 1.21.8 guards the same #3001 path
}

# flown by name only (rig-case): never part of 'all' or a shard, so the PR gate's case list stays what it was
BY_NAME = {f'tpin-{s}': {'make': tp_in_place(s), 'expect': '0 on every build: a legit client teleported in place stays clean'}
           for s in range(7_000_000, 7_000_040)}


def build(name, client):
    return (CASES.get(name) or BY_NAME[name])['make'](client)


def version(name):
    return (CASES.get(name) or BY_NAME.get(name) or {}).get('version', '26.3')


def pick(spec):
    names = list(CASES)
    if not spec:
        return []
    if spec == 'all':
        return names
    if spec == 'old':
        return [c for c in names if version(c) != '26.3']
    if spec.startswith('shard:'):
        k, n = (int(x) for x in spec[6:].split('/'))
        return [c for i, c in enumerate(c for c in names if version(c) == '26.3') if i % n == k]
    unknown = [c for c in spec.split(',') if c not in CASES and c not in BY_NAME]
    if unknown:
        raise SystemExit(f'unknown cases {unknown}, known: {names}')
    return spec.split(',')


# 12-21, honest players against the 25 checks 2.0 marked stable that night (e6dbfab00). They were off by default before, and the
# random seeds only move, so nothing here had flown them. Every key goes through the client's own handleKeybinds
EFF20 = 'minecraft:netherite_pickaxe[minecraft:enchantments={"minecraft:efficiency":20}]'


def mine_wall(client, sweep=0, strafe=False, hold=120):
    # issue 2042 (RotationBreak, open since 2025-03, confirmed twice): an efficiency 20 pickaxe breaks stone in a tick, attack stays
    # held and the mouse goes side to side. Here also with the player strafing along the wall
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    wall = f'fill {ox - 6} {y + 1} {oz + 3} {ox + 6} {y + 3} {oz + 4} minecraft:stone'
    ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with {EFF20}') for h in range(9)]
    ev += [(6, 'rcon', wall), (40, 'down', 'attack')]
    for i in range(hold):
        if sweep:
            k = (i * sweep) % 160
            ev.append((40 + i, 'flick', f'{(k - 40 if k <= 80 else 120 - k):.2f} 12'))
        if i % 12 == 11:
            ev.append((40 + i, 'rcon', wall))
    if strafe:
        for i in range(0, hold, 20):
            key = 'left' if (i // 20) % 2 else 'right'
            ev += [(40 + i, 'down', key), (59 + i, 'up', key)]
    ev += [(40 + hold, 'up', 'attack'), (44 + hold, 'grab', 'off')]
    items = f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=30,dz=24]'
    return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 50 + hold, 'events': ev}, [f'clear {p}', items], [f'clear {p}', items]


def key_mash(seed, hotbar=True):
    # a fight next to a wall: clicks, held attack and use, number keys, offhand swaps, drops, sneak, sprint and steps at random
    def make(client):
        rng = random.Random(seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'km{client}'
        kit = ['diamond_sword', NETH5.split(':', 1)[1], 'golden_apple 64', 'cobblestone 64', 'bow', 'shield', 'cobblestone 64',
               'diamond_axe', 'golden_apple 64']
        nbt = '{NoAI:1b,Silent:1b,Invulnerable:1b,Tags:["%s"]}' % tag
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:{i}') for h, i in enumerate(kit)]
        ev += [(2, 'rcon', f'item replace entity {p} inventory.0 with minecraft:arrow 64'),
               (4, 'rcon', f'fill {ox - 4} {y + 1} {oz + 3} {ox + 4} {y + 2} {oz + 3} minecraft:stone'),
               (5, 'rcon', f'summon minecraft:villager {ox + 0.5} {y + 1} {oz + 2.6} {nbt}'),
               (5, 'rcon', f'summon minecraft:cow {ox + 2.0} {y + 1} {oz + 2.6} {nbt}')]
        down, yaw = {}, 0.0
        for t in range(40, 240):
            for k in [k for k, until in down.items() if until <= t]:
                ev.append((t, 'up', k)); del down[k]
            for k, chance, lo, hi in (('attack', .05, 2, 20), ('use', .07, 1, 40), ('sneak', .04, 1, 12), ('sprint', .04, 1, 12),
                                      ('jump', .03, 1, 3), ('left', .03, 2, 8), ('right', .03, 2, 8), ('forward', .03, 2, 6), ('back', .03, 2, 6)):
                if k not in down and rng.random() < chance:
                    ev.append((t, 'down', k)); down[k] = t + rng.randint(lo, hi)
            if hotbar and rng.random() < .15:
                ev.append((t, 'press', f'hotbar {rng.randint(0, 8)}'))
            for what, chance in (('press swap', .05), ('press drop', .05), ('lclick ', .2)):
                if rng.random() < chance:
                    ev.append((t, *what.split(' ', 1)))
            yaw = max(-60.0, min(60.0, yaw + rng.uniform(-22, 22)))
            ev.append((t, 'flick', f'{yaw:.3f} {rng.uniform(0, 35):.3f}'))
        ev += [(240, 'up', k) for k in down] + [(244, 'grab', 'off')]
        clean = [f'clear {p}', f'kill @e[tag={tag}]', f'kill @e[type=!minecraft:player,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=30,dz=24]']
        return {'build': [], 'effects': [('resistance', 4)], 'yaw': 0.0, 'ticks': 250, 'events': ev}, clean, clean
    return make


def ride_keys(kind, seed):
    # in a boat, a minecart or on a saddled horse with the movement keys and jump at random, then off with sneak and a walk
    def make(client):
        rng = random.Random(seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rk{client}'
        nbt = {'horse': '{Tame:1b,Tags:["%s"],equipment:{saddle:{id:"minecraft:saddle",count:1}}}'}.get(kind, '{Tags:["%s"]}') % tag
        ev = [(4, 'rcon', f'summon minecraft:{kind} {ox + 0.5} {y + 1} {oz + 0.5} {nbt}'), (12, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        down = {}
        for t in range(24, 150):
            for k in [k for k, until in down.items() if until <= t]:
                ev.append((t, 'up', k)); del down[k]
            for k, chance, lo, hi in (('forward', .06, 1, 8), ('back', .06, 1, 8), ('left', .1, 1, 8), ('right', .1, 1, 8), ('jump', .06, 1, 15)):
                if k not in down and rng.random() < chance:
                    ev.append((t, 'down', k)); down[k] = t + rng.randint(lo, hi)
        ev += [(150, 'up', k) for k in down] + [(156, 'down', 'sneak'), (160, 'up', 'sneak'), (168, 'down', 'forward'), (180, 'up', 'forward')]
        clean = [f'kill @e[tag={tag}]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 190, 'events': ev}, clean, clean
    return make


# 12-22: in the automatic runs from here on. The random seeds and the cases above only move, dig or stab, so the night 25 checks went
# from experimental to on for everyone nothing here pressed the keys that set two of them off (Grim #3118). Left out on purpose:
# key-mash-1, -3 and -8, where NoSlow, MultiActions or RotationPlace flag an honest client some of the time on every build so far,
# which would read as a difference between two builds. They fly by name.
_HONEST = '0 on every build: an honest client, '
CASES.update({
    'mine-wall-sweep': {'make': lambda c: mine_wall(c, 15), 'expect': _HONEST + 'fast mining and turning. RotationBreak some runs until #3118 merges'},
    'mine-wall-sweep-fast': {'make': lambda c: mine_wall(c, 37), 'expect': _HONEST + 'the same, turning faster'},
    'mine-wall-strafe': {'make': lambda c: mine_wall(c, 0, True), 'expect': _HONEST + 'fast mining while strafing'},
    'mine-wall-both': {'make': lambda c: mine_wall(c, 15, True), 'expect': _HONEST + 'fast mining, strafing and turning'},
    'mine-wall-sweep-1.21.8': {'make': lambda c: mine_wall(c, 15), 'version': '1.21.8', 'expect': _HONEST + 'fast mining and turning'},
})
for _s in range(1, 9):
    (BY_NAME if _s in (1, 3, 8) else CASES)[f'key-mash-{_s}'] = {
        'make': key_mash(_s), 'expect': _HONEST + 'random keys in a fight' + ('. MultiInteractTarget until #3118 merges' if _s == 5 else '')}
for _k in ('oak_boat', 'minecart', 'horse'):
    CASES[f'ride-keys-{_k.replace("oak_", "")}'] = {'make': ride_keys(_k, 5), 'expect': _HONEST + f'random keys riding a {_k}'}


# 12-22: the item in use leaves the hand. A 26.3 client takes the dropped item out of its own hand on the key press, and sees the
# hands trade places once the server answers. Either way it stops using on its next tick and walks at full speed
def use_gone(item, press, off=None, hold=40, at=12, release=False, same_tick=False):
    # walk, start using what's in the main hand, press the key `at` ticks into it, keep walking
    def make(client):
        ox, oz = fuzz.origin(client)
        p = f'AidanFuzz{client}'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{item}')]
        if off:
            ev.append((2, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:{off}'))
        ev += [(10, 'down', 'forward'), (20, 'down', 'use')]
        if press:
            ev.append((20 + (0 if same_tick else at), 'press', press))
        if release:
            ev.append((20 + at + 1, 'up', 'use'))
        else:
            ev.append((20 + hold, 'up', 'use'))
        ev += [(20 + hold + 12, 'up', 'forward'), (20 + hold + 14, 'grab', 'off')]
        clean = [f'clear {p}', f'kill @e[type=minecraft:item,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 12},dx=24,dy=30,dz=40]']
        lane = [('fill', (-2, 1, 1, 2, 4, 24), 'air')]
        return {'build': lane, 'effects': [], 'yaw': 0.0, 'ticks': 20 + hold + 20, 'events': ev}, clean, clean
    return make


BY_NAME.update({
    'use-drop-bow': {'make': use_gone('bow', 'drop'), 'expect': _HONEST + 'the bow dropped while drawing'},
    'use-drop-shield': {'make': use_gone('shield', 'drop'), 'expect': _HONEST + 'the shield dropped while blocking'},
    'use-drop-last-apple': {'make': use_gone('golden_apple 1', 'drop'), 'expect': _HONEST + 'the last apple dropped while eating it'},
    'use-drop-one-apple': {'make': use_gone('golden_apple 8', 'drop'), 'expect': _HONEST + 'one of 8 apples dropped, still eating'},
    'use-swap-apple': {'make': use_gone('golden_apple 8', 'swap', hold=30, release=True), 'expect': _HONEST + 'hands swapped while eating, key let go'},
    'use-swap-apple-hold': {'make': use_gone('golden_apple 8', 'swap'), 'expect': _HONEST + 'hands swapped while eating, key held'},
    'use-swap-shield-sword': {'make': use_gone('shield', 'swap', off='diamond_sword', release=True), 'expect': _HONEST + 'shield to the off hand while blocking'},
    'use-swap-same-tick': {'make': use_gone('golden_apple 8', 'swap', off='diamond_sword', same_tick=True), 'expect': _HONEST + 'swap and use on one tick'},
    'use-plain-apple': {'make': use_gone('golden_apple 8', None), 'expect': _HONEST + 'just eating'},
})
