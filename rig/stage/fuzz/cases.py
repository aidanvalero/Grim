# Known bugs as fixed suite cases (11-07). Each one is a bug the rig reproduced for a fix, kept as one scenario a client
# runs next to the random seeds: suite.py --cases runs them and files the results under case:<name>, so suite_diff.py
# lines them up between two builds the same way as seeds. A case flags on 2.0 until its fix merges and has to stay at 0
# after, and a PR that fixes one shows it as gone. A case with a 'version' needs that client (through ViaBackwards on
# the 26.3 server, rig/run_old.sh), the rest run on 26.3. The old client ones guard fixes that are in already: they
# flag on a 2.0 from before the fix and have to stay at 0 from it on.
#   build(name, client) -> (scenario, rcon commands to run before it, rcon commands to run after it)
#   pick('all' | 'old' | 'a,b' | 'shard:K/N') -> case names. shard:K/N is every Nth 26.3 case starting at K, old is
#   every case that needs an older client
import math
import json, os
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


DIA5 = 'minecraft:diamond_pickaxe[minecraft:enchantments={"minecraft:efficiency":5}]'


def dig_column(client, tool, block, hold=100, height=4):
    # 12-27, lowercasebtw: "flag when mining top of piston". The player stands on a column of the block and digs down
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with {tool}') for h in range(9)]
    ev += [(3, 'rcon', f'fill {ox} {y} {oz} {ox} {y + height - 1} {oz} minecraft:{block}'), (5, 'rcon', f'tp {p} {ox + 0.5} {y + height} {oz + 0.5} 0 90'),
           (12, 'flick', '0 90'), (20, 'down', 'attack'), (20 + hold, 'up', 'attack'), (26 + hold, 'grab', 'off')]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 34 + hold, 'events': ev}
    items = f'kill @e[type=minecraft:item,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 12},dx=24,dy=30,dz=24]'
    return sc, [f'clear {p}', items], [f'fill {ox} {y} {oz} {ox} {y + height} {oz} minecraft:air', f'clear {p}', items]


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

# 12-27: what a tool is fast on for a client that has its own list (before 1.17). mine-stone is the control
CASES.update({f'{n}-{v}': {'make': m, 'version': v, 'expect': '0'} for v in ('1.8.9', '1.12.2', '1.14.4') for n, m in {
    'mine-piston': lambda c: line(c, DIA5, 'piston[facing=up]', 90, 3),
    'mine-piston-top': lambda c: dig_column(c, DIA5, 'piston[facing=up]'),
    'mine-silverfish': lambda c: line(c, DIA5, 'infested_stone', 110, 3),
    'mine-leaves-hoe': lambda c: line(c, 'minecraft:diamond_hoe', 'oak_leaves[persistent=true]', 60, 3),
    'mine-stone': lambda c: line(c, DIA5, 'stone', 40, 3),
}.items()})

def door_swim(seed, dry=False):
    # 12-23, vakore's forum thread "Door False Flag" (clip from 12-12): sprint swimming along the floor of a pond with
    # oak doors in hand and right click held. A click on the floor places a door, a click on a door opens or closes it.
    # The way there and the clicks come from the seed: the camera turns 12 degrees a tick at most, pitch from a little up
    # to nearly straight down, so the player is anywhere from on the floor to two blocks over it when a door goes in.
    # dry is the same run with nothing in hand, the control
    def make(client):
        r = random.Random(seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        pond = [('fill', (-7, 0, -7, 7, 0, 7), 'stone'), ('fill', (-7, 1, -7, 7, 5, 7), 'glass'),
                ('fill', (-6, 1, -6, 6, 5, 6), 'water')]
        ev = [] if dry else [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:oak_door 64') for h in range(9)]
        ev += [(4, 'down', 'forward'), (5, 'down', 'sprint'), (24, 'down', 'use')]
        yaw, pitch, want_yaw, want_pitch = 0.0, 0.0, 0.0, 40.0
        for t in range(6, 190):
            if r.random() < 0.06:
                want_yaw = yaw + r.uniform(-140, 140)
            if r.random() < 0.08:
                want_pitch = r.uniform(-25, 85)
            yaw += max(-12.0, min(12.0, want_yaw - yaw))
            pitch += max(-9.0, min(9.0, want_pitch - pitch))
            ev.append((t, 'flick', f'{yaw:.4f} {pitch:.4f}'))
        ev += [(190, 'up', 'use'), (190, 'up', 'forward'), (190, 'up', 'sprint')]
        sc = {'build': pond, 'effects': [], 'yaw': 0.0, 'ticks': 194, 'events': ev}
        items = f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=24]'
        return sc, [f'clear {p}', items], [f'clear {p}', items]
    return make


# flown by name only (rig-case): never part of 'all' or a shard, so the PR gate's case list stays what it was
BY_NAME = {f'tpin-{s}': {'make': tp_in_place(s), 'expect': '0 on every build: a legit client teleported in place stays clean'}
           for s in range(7_000_000, 7_000_040)}
BY_NAME.update({f'door-swim-{s}': {'make': door_swim(s), 'expect': 'Simulation while grim places the two halves on their own'}
                for s in range(40)})
BY_NAME.update({f'door-swim-dry-{s}': {'make': door_swim(s, True), 'expect': '0 on every build, nothing in hand'}
                for s in range(40)})


def break_support(kind):
    # 12-23, the flags in vakore's door clip come when a block breaks and something that needs it goes with it. A 1.13+
    # client drops that in the same tick, the other half of a door or bed and a door on top of the broken block.
    # door: walk into a closed door and break it (the top half, at eye level) with forward held
    # under: stand in the doorway, push against the door and dig up the block it stands on. pond: the same under water
    # bed: stand over the seam of a bed and break the head half
    # planks and dig: the same keys with two planks for the door, and with nothing on the block. The controls
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        axe = 'minecraft:netherite_axe[minecraft:enchantments={"minecraft:efficiency":5}]'
        give = lambda item: [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with {item}') for h in range(9)]
        floor = [('fill', (-2, 0, -2, 2, 0, 9), 'oak_planks'), ('fill', (-2, -1, -2, 2, -1, 9), 'stone')]
        door = lambda f: [('set', (0, 1, 3), f'oak_door[facing={f},half=lower]'), ('set', (0, 2, 3), f'oak_door[facing={f},half=upper]')]
        if kind in ('door', 'planks'):
            build = floor + (door('south') if kind == 'door' else [('fill', (0, 1, 3, 0, 2, 3), 'oak_planks')])
            ev = give(axe) + [(4, 'flick', '0 0'), (6, 'down', 'forward'), (30, 'down', 'attack')]
            if kind == 'planks':
                ev += [(36, 'flick', '0 45')]
            ev += [(50, 'up', 'attack'), (62, 'up', 'forward'), (64, 'grab', 'off')]
        elif kind in ('under', 'pond', 'dig'):
            build = floor + ([('fill', (-2, 1, -2, 2, 4, 9), 'glass'), ('fill', (-1, 1, -1, 1, 4, 8), 'water')] if kind == 'pond' else [])
            build += door('south') if kind != 'dig' else []
            # from the far side: the panel is on the door block's north side, so the player ends up over the block under it
            ev = give(axe) + [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 5.5} ~ ~'), (14, 'down', 'forward')]
            ev += [(6 + i, 'flick', f'{30 * (i + 1)} {10 * (i + 1)}') for i in range(6)]
            stop = 32 if kind != 'pond' else 66
            ev += [(stop, 'flick', '180 90'), (stop + 6, 'down', 'attack'), (stop + 26, 'up', 'attack'),
                   (stop + 34, 'up', 'forward'), (stop + 36, 'grab', 'off')]
            if kind == 'dig':
                ev += [(23, 'up', 'forward'), (stop + 6, 'down', 'forward')]
        else:
            build = floor + [('set', (0, 1, 3), 'white_bed[facing=south,part=foot]'), ('set', (0, 1, 4), 'white_bed[facing=south,part=head]')]
            ev = give('minecraft:air')[:1] + [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 1.5625} {oz + 4.05} 0 90'), (8, 'flick', '0 90'),
                                             (24, 'down', 'attack'), (44, 'up', 'attack'), (60, 'grab', 'off')]
        # the server says what is left, a run where nothing broke proves nothing
        end = max(e[0] for e in ev) + 1
        what = {'door': (0, 2, 3), 'planks': (0, 2, 3), 'under': (0, 0, 3), 'pond': (0, 0, 3), 'dig': (0, 0, 3), 'bed': (0, 1, 4)}[kind]
        at = f'{ox + what[0]} {y + what[1]} {oz + what[2]}'
        ev += [(end, 'rcon', f'execute if block {at} minecraft:air run say BROKE c{client} {kind}'),
               (end, 'rcon', f'execute unless block {at} minecraft:air run say KEPT c{client} {kind}')]
        sc = {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': max(e[0] for e in ev) + 4, 'events': sorted(ev, key=lambda e: e[0])}
        clean = [f'clear {p}', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        return sc, clean, clean
    return make


BY_NAME.update({f'break-{k}': {'make': break_support(k), 'expect': e} for k, e in {
    'door': 'Simulation while grim keeps the other half', 'under': 'Simulation while grim keeps the door', 'pond': 'the same, under water',
    'bed': 'Simulation or GroundSpoof while grim keeps the other half', 'planks': '0 on every build', 'dig': '0 on every build'}.items()})

def pond_dig(seed):
    # 12-23, vakore's clip again, this time without a theory: a pond with a gravel floor of two heights and seagrass on it,
    # oak doors in hand, digging, placing, sneaking and sprint swimming at random. Everything comes from the seed.
    # The dig speed is an attribute so gravel takes a few ticks with a door in hand, not twelve seconds
    def make(client):
        r = random.Random(seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        build = [('fill', (-6, -2, -6, 6, -2, 6), 'stone'), ('fill', (-6, -1, -6, 6, 0, 6), 'gravel'),
                 ('fill', (-7, 1, -7, 7, 6, 7), 'glass'), ('fill', (-6, 1, -6, 6, 6, 6), 'water')]
        for x in range(-6, 7):
            for z in range(-6, 7):
                if (x, z) == (0, 0):
                    continue
                up = r.random() < 0.35
                if up:
                    build.append(('set', (x, 1, z), 'gravel'))
                if r.random() < 0.3:
                    build.append(('set', (x, 2 if up else 1, z), 'seagrass'))
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:oak_door 64') for h in range(9)]
        ev += [(2, 'rcon', f'attribute {p} minecraft:block_break_speed base set 12'),
               (2, 'rcon', f'attribute {p} minecraft:submerged_mining_speed base set 1')]
        held, yaw, pitch, wy, wp, busy = set(), 0.0, 0.0, 0.0, 60.0, 8
        chance = {'forward': .55, 'back': .15, 'left': .2, 'right': .2, 'sprint': .5, 'sneak': .35, 'jump': .15}
        for t in range(6, 210):
            if r.random() < 0.07:
                want = {k for k, c in chance.items() if r.random() < c}
                ev += [(t, 'up', k) for k in sorted(held - want)] + [(t, 'down', k) for k in sorted(want - held)]
                held = want
            if r.random() < 0.06:
                wy = yaw + r.uniform(-120, 120)
            if r.random() < 0.08:
                wp = r.uniform(15, 90)
            yaw += max(-12.0, min(12.0, wy - yaw))
            pitch += max(-9.0, min(9.0, wp - pitch))
            ev.append((t, 'flick', f'{yaw:.4f} {pitch:.4f}'))
            if t >= busy and t < 190:
                key, n = ('use', r.randint(1, 3)) if r.random() < 0.4 else ('attack', r.randint(6, 26))
                ev += [(t, 'down', key), (t + n, 'up', key)]
                busy = t + n + r.randint(1, 8)
        ev += [(218, 'up', k) for k in sorted(held)] + [(220, 'grab', 'off')]
        sc = {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 222, 'events': sorted(ev, key=lambda e: e[0])}
        clean = [f'clear {p}', f'attribute {p} minecraft:block_break_speed base set 1',
                 f'attribute {p} minecraft:submerged_mining_speed base set 0.2',
                 f'kill @e[type=!minecraft:player,x={ox - 12},y={y - 4},z={oz - 12},dx=24,dy=16,dz=24]']
        return sc, clean, clean
    return make


BY_NAME.update({f'pond-dig-{k}': {'make': pond_dig(k), 'expect': 'whatever it finds'} for k in range(60)})

def door_torch(k, torch=True):
    # 12-23, the review bot on the door PR: a door clicked onto the floor next to a torch can't go in, but grim still put its
    # top half in. Walk through the torch with a door in hand and click every other tick, k moves the start so the clicks
    # land on other phases. Leaves everywhere else because doors don't go on those. Without the torch a real door goes in and
    # the clicks after it open and close it, the control
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        build = [('fill', (-2, 0, -2, 2, 0, 9), 'oak_leaves[persistent=true]'), ('set', (0, 0, 3), 'oak_planks')]
        if torch:
            build.append(('set', (0, 1, 3), 'torch'))
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:oak_door 64') for h in range(9)]
        ev += [(3, 'rcon', f'tp {p} {ox + 0.15} {y + 1} {oz + 0.5 + 0.035 * k:.3f} 0 55'), (8, 'flick', '0 55'), (14, 'down', 'forward')]
        for t in range(16, 46, 2):
            ev += [(t, 'down', 'use'), (t + 1, 'up', 'use')]
        ev += [(48, 'up', 'forward'), (52, 'grab', 'off'),
               (53, 'rcon', f'execute if block {ox} {y + 2} {oz + 3} minecraft:oak_door run say DOOR c{client} k{k} in'),
               (53, 'rcon', f'execute unless block {ox} {y + 2} {oz + 3} minecraft:oak_door run say DOOR c{client} k{k} not in')]
        sc = {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 56, 'events': sorted(ev, key=lambda e: e[0])}
        clean = [f'clear {p}', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        return sc, clean, clean
    return make


BY_NAME.update({f'door-torch-{k}': {'make': door_torch(k), 'expect': 'Simulation while grim puts in a lone top half'} for k in range(6)})
BY_NAME.update({f'door-walk-{k}': {'make': door_torch(k, False), 'expect': 'the same on every build'} for k in range(6)})
BY_NAME.update({f'door-torch-{v}-{k}': {'make': door_torch(k), 'version': v, 'expect': 'the same as on 26.3'}
                for v in ('1.18.1', '1.21.8') for k in range(6)})

def sink_edge(k, fluid):
    # 12-23: walk off a pillar in water or lava, sneak, and sink right past the edge of something lower. The client stops at the
    # edge from the first tick there is ground within .6 of it, and up to 26.3 water clears its fall distance before that check
    # (lava halves it). grim still used last tick's fall and expected it a tick later. k moves the start .01 at a time so some
    # land on that tick, the numbers come from a simulation of the vanilla physics (edgesim.py)
    top, sneak, first, target = (4, 14, 0.0, 'stone') if fluid == 'water' else (3, 29, 0.05, 'oak_fence')

    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        build = [('fill', (-4, 1, -4, 6, 7, 4), 'glass'), ('fill', (-3, 1, -3, 5, 6, 3), fluid),
                 ('fill', (0, 1, 2, 0, top, 2), 'stone'), ('set', (1, 1, 2), target)]
        ev = [(3, 'rcon', f'tp {p} {ox + 0.5 + first + 0.01 * k:.3f} {y + 1 + top} {oz + 2.5} 0 0'), (30, 'down', 'left'),
              (30 + sneak, 'down', 'sneak'), (100, 'up', 'left'), (110, 'up', 'sneak')]
        effects = [('fire_resistance', 0)] if fluid == 'lava' else []
        clean = [f'fill {ox - 4} {y + 1} {oz - 4} {ox + 6} {y + 7} {oz + 4} minecraft:air']
        return {'build': build, 'effects': effects, 'yaw': 0.0, 'ticks': 112, 'events': ev}, [], clean
    return make


# how far a sneaking player gets on stone in n ticks from standing, .0294 more each tick and .546 of it kept
LEDGE = [0.0]
for _n in range(8):
    LEDGE.append(.546 * LEDGE[-1] + .0294)


def wall_ledge(k):
    # 12-23: sneak along the edge of a ledge into a wall and turn back on the very next tick, like bridging next to a wall. At the
    # edge grim lets the start be anything down to 0, ends up right at the wall and keeps the speed, the client lost it there
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        into = (.01, .02, .03, .04, .05, .058)[k]                # how far from the wall the sixth tick starts
        build = [('fill', (-4, 1, 3, 1, 1, 3), 'stone'), ('fill', (2, 1, 3, 2, 4, 5), 'stone')]
        ev = [(3, 'rcon', f'tp {p} {ox + 1.7 - sum(LEDGE[:6]) - into:.4f} {y + 2} {oz + 3.5} 0 0'), (16, 'down', 'sneak'),
              (22, 'down', 'forward'), (52, 'up', 'forward'), (66, 'down', 'left'), (72, 'up', 'left'), (72, 'down', 'right'),
              (84, 'up', 'right'), (92, 'up', 'sneak')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 94, 'events': ev}, [], []
    return make


def wall_tap(k):
    # the same without an edge: stand a few cm from a wall, tap into it for one tick (k 0-5) or two (6-11) and back
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        n = 1 + k // 6
        far = (.07, .075, .08, .085, .09, .095)[k] if n == 1 else .098 + (.10, .11, .12, .13, .14, .148)[k - 6]
        build = [('fill', (-4, 0, -2, 2, 0, 2), 'stone'), ('fill', (2, 1, -2, 2, 3, 2), 'stone')]
        ev = [(3, 'rcon', f'tp {p} {ox + 1.7 - far:.4f} {y + 1} {oz + 0.5} 0 0'), (50, 'down', 'left'), (50 + n, 'up', 'left'),
              (50 + n, 'down', 'right'), (53 + n, 'up', 'right')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 70, 'events': ev}, [], []
    return make


EDGE = {f'sink-water-{k}': sink_edge(k, 'water') for k in range(12)}
EDGE.update({f'sink-lava-{k}': sink_edge(k, 'lava') for k in range(8)})
EDGE.update({f'wall-ledge-{k}': wall_ledge(k) for k in range(6)})
EDGE.update({f'wall-tap-{k}': wall_tap(k) for k in range(12)})
BY_NAME.update({n: {'make': m, 'expect': 'Simulation without the sneaking edge fixes, on some k'} for n, m in EDGE.items()})
BY_NAME.update({f'{n}-{v}': {'make': m, 'version': v, 'expect': 'the same as on 26.3, 1.18.1 never on wall-*'}
                for v in ('1.18.1', '1.21.8') for n, m in EDGE.items()})

def thin_flow(k):
    # 12-23, the review bot on the walls PR: the last bit of a water flow reaches a player who stands still sneaking at an edge.
    # The current there is under .0045, so a client that isn't moving raises it to that, and up to 1.21.4 anything under .003 on
    # one axis is dropped. Signs keep the water in while the drop next to the player stays open. k even: straight flow of
    # .0016, odd: around a corner, .0022 on both axes. k 2, 3, 6, 7 press into the edge, then the client keeps that speed and
    # doesn't raise the current. k 4-7 stand .02 further out
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        corner, push, s = k % 2 == 1, k // 2 % 2 == 1, 6 if k % 2 else 7
        build = [('fill', (1, 1, -9, 6, 3, 9), 'stone'), ('fill', (4, 2, -s, 4, 3, 0 if corner else 1), 'air'),
                 ('fill', (5, 1, -8, 5, 3, 8), 'air'), ('fill', (5, 2, -8, 5, 2, 8), 'oak_wall_sign[facing=west]')]
        if corner:
            build.append(('fill', (1, 2, 0, 3, 3, 0), 'air'))
        ev = [(3, 'rcon', f'tp {p} {ox + 5.26 + 0.02 * (k // 4):.3f} {y + 2} {oz + 0.5} 0 0'), (14, 'down', 'sneak'),
              (24, 'rcon', f'setblock {ox + 4} {y + 2} {oz - s} minecraft:water'), (100, 'up', 'sneak')]
        if push:
            ev += [(20, 'down', 'left'), (90, 'up', 'left')]
        clean = [f'fill {ox + 1} {y + 1} {oz - 9} {ox + 6} {y + 3} {oz + 9} minecraft:air']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 104, 'events': sorted(ev, key=lambda e: e[0])}, [], clean
    return make


def thin_tap(k):
    # thin-flow never flagged on 1.21.4 (run 51456026054): a player who stood still gets the 0.03 room on that tick. So let one
    # still slide: one tick of a key gives .0294, .0161, .0088, .0048 and then nothing, and if the water arrives on the tick after
    # those the last packet had a position in it. k is when the key goes down, the water takes about 36 ticks to arrive
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        build = [('fill', (1, 1, -9, 6, 3, 9), 'stone'), ('fill', (4, 2, -7, 4, 3, 1), 'air'),
                 ('fill', (5, 1, -8, 5, 3, 8), 'air'), ('fill', (5, 2, -8, 5, 2, 8), 'oak_wall_sign[facing=west]')]
        ev = [(3, 'rcon', f'tp {p} {ox + 5.21:.3f} {y + 2} {oz + 0.5} 0 0'), (12, 'down', 'sneak'),
              (20, 'rcon', f'setblock {ox + 4} {y + 2} {oz - 7} minecraft:water'), (42 + k, 'down', 'left'), (43 + k, 'up', 'left'),
              (92, 'up', 'sneak')]
        clean = [f'fill {ox + 1} {y + 1} {oz - 9} {ox + 6} {y + 3} {oz + 9} minecraft:air']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 96, 'events': sorted(ev, key=lambda e: e[0])}, [], clean
    return make


BY_NAME.update({f'thin-tap-{k}': {'make': thin_tap(k), 'expect': 'nothing'} for k in range(24)})
BY_NAME.update({f'thin-tap-{k}-{v}': {'make': thin_tap(k), 'version': v, 'expect': 'nothing, Simulation on 1.21.4 with 54406c5d7 when the tick fits'}
                for v in ('1.21.4', '1.21.8') for k in range(24)})
BY_NAME.update({f'thin-flow-{k}': {'make': thin_flow(k), 'expect': 'nothing'} for k in range(8)})
BY_NAME.update({f'thin-flow-{k}-{v}': {'make': thin_flow(k), 'version': v, 'expect': 'nothing, Simulation on 1.21.4 with 54406c5d7'}
                for v in ('1.21.4', '1.21.8') for k in range(8)})

def bridge(seed):
    # 12-24: sneak-bridging like people do it, the check for simulating the edge. Backwards off a platform with use held or
    # clicked, and at random strafing, turning a bit, letting go of the key, letting go of sneak for a tick or two. Some have a
    # wall along one side. Everything comes from the seed, nothing here should ever flag
    def make(client):
        r = random.Random(1_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        block = ('stone', 'stone', 'stone', 'packed_ice', 'soul_sand', 'oak_slab')[seed % 6]
        build = [('fill', (-1, 3, 4, 1, 3, 8), 'stone')]
        wall = seed % 4
        if wall:
            build.append(('fill', (1, 3, -8, 1, 6, 8), 'glass') if wall == 1 else ('fill', (-1, 3, -8, -1, 6, 8), 'glass') if wall == 2
                         else ('fill', (1, 3, -2, 1, 6, 1), 'glass'))
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:{block} 64') for h in range(9)]
        ev += [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz + 5.5} 0 0')]
        yaw, pitch = 0.0, 0.0
        for t in range(8, 17):
            pitch = min(80.0, pitch + 9.0)
            ev.append((t, 'flick', f'{yaw:.4f} {pitch:.4f}'))
        ev += [(18, 'down', 'sneak'), (24, 'down', 'back')]
        held = {'sneak', 'back'}
        clicks = r.random() < 0.4
        if not clicks:
            ev.append((30, 'down', 'use'))
            held.add('use')
        until = {}                                              # key -> tick it goes back to what it was
        click = 30
        for t in range(30, 230):
            for k, (at, back) in list(until.items()):
                if t >= at:
                    ev.append((t, back, k))
                    (held.add if back == 'down' else held.discard)(k)
                    del until[k]
            if clicks and t >= click:
                ev += [(t, 'down', 'use'), (t + 1, 'up', 'use')]
                click = t + r.randint(2, 9)
            for k, chance, most in (('left', .03, 6), ('right', .03, 6), ('forward', .008, 5)):
                if k not in until and k not in held and r.random() < chance:
                    ev.append((t, 'down', k))
                    held.add(k)
                    until[k] = (t + r.randint(1, most), 'up')
            for k, chance, most in (('back', .04, 12), ('sneak', .015, 2)):
                if k not in until and k in held and r.random() < chance:
                    ev.append((t, 'up', k))
                    held.discard(k)
                    until[k] = (t + r.randint(1, most), 'down')
            if r.random() < .25:
                yaw = max(-20.0, min(20.0, yaw + r.uniform(-4, 4)))
                pitch = max(76.0, min(84.0, pitch + r.uniform(-1.5, 1.5)))
                ev.append((t, 'flick', f'{yaw:.4f} {pitch:.4f}'))
        ev += [(232, 'up', k) for k in ('use', 'back', 'left', 'right', 'forward', 'sneak')] + [(234, 'grab', 'off')]
        ev += [(236, 'rcon', f'execute if block {ox} {y + 3} {oz + z} minecraft:{block} run say BRIDGE c{client} s{seed} z{z}') for z in (3, 1, -1, -3)]
        sc = {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 240, 'events': sorted(ev, key=lambda e: e[0])}
        clean = [f'clear {p}', f'fill {ox - 6} {y + 1} {oz - 10} {ox + 6} {y + 8} {oz + 10} minecraft:air',
                 f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        return sc, clean, clean
    return make


BY_NAME.update({f'bridge-{k}': {'make': bridge(k), 'expect': '0 on every build: honest sneak-bridging'} for k in range(48)})
BY_NAME.update({f'bridge-{k}-{v}': {'make': bridge(k), 'version': v, 'expect': '0 on every build: honest sneak-bridging'}
                for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(48)})
BY_NAME.update({f'{n}-{v}': {'make': m, 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.1', '1.21.4') for n, m in EDGE.items()})

def edge_tap(k):
    # 12-24, Cyramek asks if the copy without the .003 drop in applyMovementThreshold is still needed: press into an edge, tap
    # along it for 1-3 ticks and let go of the key into the edge from 3 ticks before to 4 after. 1.21.5+ drops both axes together
    # under .003, so what the edge holds back decides if the speed along it stays. Four times, pressing 30, 12, 6 and 3 ticks first
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        tap, gap = 1 + k % 3, k // 3 % 8 - 3
        ev = [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz + 3.5} 0 0'), (14, 'down', 'sneak')]
        t = 20
        for i, press in enumerate((30, 12, 6, 3)):
            side = 'left' if i % 2 == 0 else 'right'
            ev += [(t, 'down', 'forward'), (t + press, 'down', side), (t + press + tap, 'up', side),
                   (max(t + 1, t + press + tap + gap), 'up', 'forward')]
            t += press + tap + 24
            ev += [(t - 8, 'down', 'back'), (t - 5, 'up', 'back')]          # off the edge again so the next press moves
        ev += [(t, 'up', 'sneak')]
        return {'build': [('fill', (-5, 1, 3, 5, 1, 3), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 2,
                'events': sorted(ev, key=lambda e: e[0])}, [], []
    return make


BY_NAME.update({f'edge-tap-{k}': {'make': edge_tap(k), 'expect': '0 on every build that knows or allows for the held speed'} for k in range(24)})
BY_NAME.update({f'edge-tap-{k}-{v}': {'make': edge_tap(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.4', '1.21.8') for k in range(24)})


def edge_jump(k):
    # 12-24, Cyramek: the part of the edge rule that lets go while moving up is from 1.19. Jump at an edge while sneaking: up to
    # 1.18.2 the client stays held until it is .6 up, from 1.19 on it is free from the jump tick. Fly it with a build that forces
    # setbacks at an edge and look at where the ones on the way up put the player
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev = [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz + 3.5} 0 0'), (14, 'down', 'sneak'), (20, 'down', 'forward')]
        for i in range(9):
            t = 40 + 24 * i + (k + i) % 6
            ev += [(t, 'down', 'jump'), (t + 1 + k // 6, 'up', 'jump'), (42 + 24 * i + 10, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz + 4.1} 0 0')]
        ev += [(258, 'up', 'forward'), (260, 'up', 'sneak')]
        return {'build': [('fill', (-5, 3, 3, 5, 3, 3), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': 262,
                'events': sorted(ev, key=lambda e: e[0])}, [], []
    return make


BY_NAME.update({f'edge-jump-{k}': {'make': edge_jump(k), 'expect': 'nothing'} for k in range(12)})
BY_NAME.update({f'edge-jump-{k}-{v}': {'make': edge_jump(k), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.8') for k in range(12)})


def tap_use(k):
    # 12-24: edge-mix-9 flags PacketOrderI (place after a cancelled dig in one tick) every time on 2.0. Stand on grass looking down, hold
    # use and tap attack for a tick, every 5 to 10 ticks so the taps meet the 4 tick place delay in every phase. k 6-11 get
    # nudged by a teleport on every tap, k 12-23 the same with a stick in hand (nothing to place)
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        item = 'stone' if k < 12 else 'stick'
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:{item} 64') for h in range(9)]
        ev += [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0')] + [(10 + i, 'flick', f'0 {10 * (i + 1)}') for i in range(6)]
        ev += [(20, 'down', 'forward'), (24, 'down', 'use')]
        for t in range(30, 150, 5 + k % 6):
            ev += [(t, 'down', 'attack'), (t + 1, 'up', 'attack')]
            if k // 6 % 2:
                ev.append((t, 'rcon', f'execute at {p} run tp {p} ~0.05 ~ ~'))
        ev += [(152, 'up', 'use'), (152, 'up', 'forward'), (154, 'grab', 'off')]
        clean = [f'clear {p}', f'fill {ox - 9} {y + 1} {oz - 9} {ox + 9} {y + 6} {oz + 9} minecraft:air',
                 f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 156, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'tap-use-{k}': {'make': tap_use(k), 'expect': 'nothing: plain key presses'} for k in range(24)})
BY_NAME.update({f'tap-use-{k}-{v}': {'make': tap_use(k), 'version': v, 'expect': 'nothing: plain key presses'} for v in ('1.21.4', '1.21.8') for k in range(24)})


def ceil_swim(seed, effect='slow_falling'):
    # 12-24: hold jump in water with the head against a ceiling and slow falling. The client is still going up, so it keeps normal gravity.
    # Grim lowers the start at a ceiling and then takes it as falling. Shows on the tick they come out from under it. Plain key presses
    def make(client):
        r = random.Random(4_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        roof = r.choice(['stone', 'glass', 'oak_slab[type=bottom]', 'oak_trapdoor[half=bottom,open=false]'])
        build = [('fill', (-3, 1, -6, 3, 5, 6), 'glass'), ('fill', (-2, 1, -5, 2, 4, 5), 'water')]
        for z0 in range(-5, 5, 4):                              # a strip of roof, then a gap
            build.append(('fill', (-2, 3, z0, 2, 3, z0 + r.randint(1, 2)), roof))
        ev = [(1, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0')]
        held, yaw, move = set(), 0.0, 20
        ev += [(16, 'down', 'jump')]
        jump = True
        for t in range(20, 230):
            if t >= move:
                want = {k for k, c in (('forward', .75), ('back', .1), ('left', .3), ('right', .3), ('sprint', .2)) if r.random() < c}
                ev += [(t, 'up', k) for k in sorted(held - want)] + [(t, 'down', k) for k in sorted(want - held)]
                held, move = want, t + r.randint(4, 25)
                yaw = r.uniform(-180, 180) if r.random() < .5 else yaw
                ev.append((t, 'flick', f'{yaw:.2f} {r.uniform(-20, 20):.1f}'))
            if r.random() < .03:
                jump = not jump
                ev.append((t, 'down' if jump else 'up', 'jump'))
        ev += [(232, 'up', k) for k in ('forward', 'back', 'left', 'right', 'sprint', 'jump')]
        clean = [f'fill {ox - 4} {y + 1} {oz - 7} {ox + 4} {y + 6} {oz + 7} minecraft:air', f'fill {ox - 6} {y + 1} {oz - 9} {ox + 6} {y + 2} {oz + 9} minecraft:air replace minecraft:water']
        return {'build': build, 'effects': [[effect, 0]] if effect else [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'ceil-swim-{k}': {'make': ceil_swim(k), 'expect': 'nothing once the gravity goes by the speed before the ceiling'} for k in range(48)})
BY_NAME.update({f'ceil-swim-{k}-{v}': {'make': ceil_swim(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(48)})


def ceil_hop(seed):
    # 12-24: jump from standing still under a low ceiling with slow falling. Grim can miss the ceiling on that tick and carry on with the
    # cut jump, the tick after it only matches because a ceiling lowers the start. Then the start points up while the player falls
    def make(client):
        r = random.Random(5_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        floor = r.choice([None, None, 'white_carpet', 'snow[layers=2]', 'oak_slab[type=bottom]', 'lantern'])
        roof = r.choice(['stone', 'glass', 'oak_slab[type=top]', 'oak_trapdoor[half=bottom,open=false]'])
        build = [('fill', (-3, 3, -5, 3, 3, r.randint(0, 5)), roof)] + ([('fill', (-3, 1, -5, 3, 1, 5), floor)] if floor else [])
        ev, held, yaw, t = [(1, 'rcon', f'tp {p} {ox + 0.5} {y + 1.6} {oz - 1.5} 0 0')], set(), 0.0, 20
        while t < 215:
            want = {k for k, c in (('forward', .45), ('left', .2), ('right', .2), ('sprint', .2), ('sneak', .25)) if r.random() < c}
            ev += [(t, 'up', k) for k in sorted(held - want)] + [(t, 'down', k) for k in sorted(want - held)]
            held = want
            if r.random() < .8:                                 # half the time from standing still, then the tick before sends nothing
                j = t + r.randint(2, 6)
                ev += [(j, 'down', 'jump'), (j + r.randint(1, 6), 'up', 'jump')]
            if r.random() < .5:
                yaw = r.uniform(-180, 180)
                ev.append((t, 'flick', f'{yaw:.2f} {r.uniform(-20, 20):.1f}'))
            t += r.randint(9, 22)
        ev += [(232, 'up', k) for k in ('forward', 'left', 'right', 'sprint', 'sneak', 'jump')]
        clean = [f'fill {ox - 5} {y + 1} {oz - 7} {ox + 5} {y + 6} {oz + 7} minecraft:air']
        return {'build': build, 'effects': [['slow_falling', 0]], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'ceil-hop-{k}': {'make': ceil_hop(k), 'expect': 'the same as on 2.0 or better'} for k in range(48)})
BY_NAME.update({f'ceil-hop-{k}-{v}': {'make': ceil_hop(k), 'version': v, 'expect': 'the same as on 2.0 or better'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(48)})


def lava_sink(seed, kind='ledge'):
    # 12-24: sinking in lava settles at exactly .04 a tick, 25 steps a block, so the last one ends on the floor to the last decimal. The
    # client wasn't stopped and says it's in the air for one more tick, our collision epsilon says ground. Walk off ledges at the bottom of
    # a lava lake with fire resistance, or (ceil) swim up to a ceiling in it and let go. Plain key presses
    def make(client):
        r = random.Random(6_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        block = r.choice(['netherrack', 'basalt', 'blackstone', 'obsidian'])
        top = 3 if kind == 'ceil' else 6                       # ceil: feet end 1.2 above the floor, a multiple of .04
        h = r.randint(2, 4)
        build = [('fill', (-4, 1, -6, 4, top + 1, 7), 'glass'), ('fill', (-3, 1, -5, 3, top, 6), 'lava')]
        if kind == 'ledge':
            build.append(('fill', (-3, 1, -5, 3, h, -2), block))
        ev, back = [], (f'tp {p} {ox + 0.5} {y + h + 1} {oz - 2.5} 0 0' if kind == 'ledge' else f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0')
        t = 1
        while t < 215:
            ev.append((t, 'rcon', back))
            if kind == 'ledge':
                yaw, go = r.uniform(-25, 25), t + r.randint(12, 18)
                ev += [(t + 4, 'flick', f'{yaw:.2f} {r.uniform(-20, 40):.1f}'), (go, 'down', 'forward'), (go + r.randint(45, 70), 'up', 'forward')]
                t = go + 26 * h + r.randint(34, 46)
            else:
                go, up = t + r.randint(10, 14), r.randint(70, 85)
                ev += [(go, 'down', 'jump'), (go + up, 'up', 'jump')]
                if r.random() < .5:
                    ev += [(go + 5, 'down', 'forward'), (go + r.randint(30, 60), 'up', 'forward')]
                t = go + up + 31 + r.randint(10, 20)
        ev = [e for e in ev if e[0] < 230] + [(231, 'up', k) for k in ('forward', 'jump')]
        clean = [f'fill {ox - 4} {y + 1} {oz - 6} {ox + 4} {y + 7} {oz + 7} minecraft:air']
        return {'build': build, 'effects': [['fire_resistance', 0]], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _k in ('ledge', 'ceil'):
    BY_NAME.update({f'lava-{_k}-{k}': {'make': lava_sink(k, _k), 'expect': 'nothing: an exact landing is too close to call'} for k in range(24)})
    BY_NAME.update({f'lava-{_k}-{k}-{v}': {'make': lava_sink(k, _k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(24)})


def creative_mix(seed):
    # 12-24: issues 2830 and 3089, holding sneak to land from creative flight flags. The random seeds only fly survival. Double tap jump to
    # take off, fly around, then land with sneak (let go before, at or after the touchdown) or switch flight off and drop. The landing tick
    # is worked out here from the vertical movement alone, blocks on the plot make some of them land earlier
    def make(client):
        r = random.Random(7_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        build = []
        for _ in range(r.randint(0, 5)):
            b = r.choice(['stone', 'oak_slab[type=bottom]', 'oak_slab[type=top]', 'oak_stairs[facing=north]', 'snow[layers=3]', 'white_carpet', 'oak_fence', 'slime_block'])
            x, z = r.randint(-5, 5), r.randint(-5, 5)
            if abs(x) + abs(z) > 1:
                build.append(('fill', (x, 1, z, min(5, x + r.randint(0, 3)), 1, min(5, z + r.randint(0, 3))), b))
        if r.random() < .2:
            build.append(('fill', (-5, 6, -5, 5, 6, 5), 'glass'))
        ev, t, yaw = [(1, 'rcon', f'gamemode creative {p}')], 8, 0.0
        while t < 190:
            tap, gap, up = r.randint(1, 2), r.randint(3, 5), r.randint(3, 16)
            on = t + gap                                       # flight starts, the second press is held to climb
            ev += [(t, 'down', 'jump'), (t + tap, 'up', 'jump'), (on, 'down', 'jump'), (on + up, 'up', 'jump')]
            coast = r.randint(0, 10)
            sink = on + up + coast
            h, v = 0.0, .42                                    # up to the landing tick on an empty plot
            for _ in range(gap):
                h, v = h + v, (v - .08) * .98
            k = on
            while k < on + 200:
                v += .15 * ((1 if k < on + up else 0) - (1 if k >= sink else 0))
                if h + v < 0:
                    break
                h, v, k = h + v, v * .6, k + 1
            how = r.random()
            if how < .8:
                end = max(sink + 2, k + r.choice([-8, -3, -1, 0, 1, 2, 4, 12, 25]))
                ev += [(sink, 'down', 'sneak'), (end, 'up', 'sneak')]
                if end < k:                                    # let go above the floor: hover, then go down for good
                    ev += [(end + 5, 'down', 'sneak'), (end + 35, 'up', 'sneak')]
                    end += 35
            else:                                              # switch flight off up there and drop
                ev += [(sink, 'down', 'jump'), (sink + 1, 'up', 'jump'), (sink + 3, 'down', 'jump'), (sink + 4, 'up', 'jump')]
                end = sink + 40
            if r.random() < .7:                                # there and back, the way back often lasts into the landing
                a, b = r.choice([('forward', 'back'), ('back', 'forward'), ('left', 'right'), ('right', 'left')])
                go, n = r.randint(t, sink), r.randint(4, 12)
                back = r.choice([go + n + r.randint(1, 6), max(go + n + 1, k - r.randint(1, 6))])
                ev += [(go, 'down', a), (go + n, 'up', a), (back, 'down', b), (back + n, 'up', b)]
                if a == 'forward' and r.random() < .5:
                    ev += [(go, 'down', 'sprint'), (go + n, 'up', 'sprint')]
                end = max(end, back + n)
            t = max(end, k) + r.randint(6, 16)
            if r.random() < .5:
                yaw = r.uniform(-90, 90)
                ev.append((t - 4, 'look', f'{yaw:.3f} 0'))
            ev.append((t - 5, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5}'))
        last = max(e[0] for e in ev) + 2
        ev += [(last, 'up', k) for k in ('forward', 'back', 'left', 'right', 'sprint', 'sneak', 'jump')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': last + 2, 'events': sorted(ev, key=lambda e: e[0])}, [f'gamemode survival {p}'], [f'gamemode survival {p}']
    return make


BY_NAME.update({f'creative-mix-{k}': {'make': creative_mix(k), 'expect': 'nothing, once 2830 is fixed'} for k in range(96)})
BY_NAME.update({f'creative-mix-{k}-{v}': {'make': creative_mix(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(96)})
BY_NAME.update({f'creative-land-{v}': {'make': creative_land, 'version': v, 'expect': 'issue 2830 on an older client'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8')})


def lava_deep(seed):
    # 12-24: lava-ledge put the player back before the higher ledges were done, and whether a landing is exact depends on the height of the
    # floor (rounding). So: a lava lake with its floor at 5 to 31 like in the nether, the player right at the ledge, and time to land
    def make(client):
        r = random.Random(8_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, f, h = f'AidanFuzz{client}', r.randint(5, 31), r.randint(2, 4)
        dy = f - fuzz.FLOOR_Y                                  # f is where the feet end up, the floor block is one below
        block = r.choice(['netherrack', 'basalt', 'blackstone', 'obsidian'])
        build = [('fill', (-4, dy - 1, -6, 4, dy + 6, 5), 'glass'), ('fill', (-3, dy, -5, 3, dy + 5, 4), 'lava'),
                 ('fill', (-3, dy, -5, 3, dy + h - 1, -2), block)]
        ev, t = [], 1
        while t + 40 + 26 * h < 236:
            ev.append((t, 'rcon', f'tp {p} {ox + 0.5} {f + h} {oz - 1.2:.1f} 0 0'))
            yaw, go = r.uniform(-25, 25), t + r.randint(12, 18)
            ev += [(t + 4, 'flick', f'{yaw:.2f} {r.uniform(-20, 40):.1f}'), (go, 'down', 'forward'), (go + r.randint(22, 40), 'up', 'forward')]
            t = go + 18 + 26 * h + r.randint(10, 16)
        clean = [f'fill {ox - 4} {f - 1} {oz - 6} {ox + 4} {f + 6} {oz + 5} minecraft:air']
        ev.append((t, 'up', 'forward'))
        return {'build': build, 'effects': [['fire_resistance', 0]], 'yaw': 0.0, 'ticks': t + 2, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'lava-deep-{k}': {'make': lava_deep(k), 'expect': 'nothing: an exact landing is too close to call'} for k in range(48)})
BY_NAME.update({f'lava-deep-{k}-{v}': {'make': lava_deep(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(48)})


def fly_heights(jump, sneak, start, ticks=200):
    # the client's vertical movement in creative over flat ground: {tick: (height, flying)} and the landing ticks. jump and sneak are lists of
    # (from, to) the key is held. Two presses within 7 ticks switch flight, touching the ground switches it off
    y, v, fly, ground, trigger, was, out, lands = 0.0, -.0784, False, True, 0, False, {}, []
    for t in range(start, start + ticks):
        j, s = any(a <= t < b for a, b in jump), any(a <= t < b for a, b in sneak)
        trigger = max(0, trigger - 1)
        if j and not was:
            if trigger == 0:
                trigger = 7
            else:
                fly, trigger = not fly, 0
                if fly and ground:
                    v = .42
        was = j
        if j and ground and not fly:
            v = .42
        if fly:
            v += .15 * (j - s)
        d = max(v, -y)
        hit = v < -y
        y += d
        if hit and not ground:
            lands.append(t)
        v = v * .6 if fly else ((0.0 if hit else v) - .08) * .98
        ground = hit
        fly = fly and not hit
        out[t] = (y, fly)
    return out, lands


def creative_sprint(seed):
    # issue 1286: fly forward while sprinting, go down and land with everything still held
    def make(client):
        r = random.Random(9_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev, t = [(1, 'rcon', f'gamemode creative {p}')], 8
        while t < 180:
            up, side = r.randint(3, 10), r.choice([None, None, 'left', 'right'])
            on, sink = t + 3, t + 3 + up + r.randint(0, 6)
            _, lands = fly_heights([(t, t + 1), (on, on + up)], [(sink, sink + 100)], t)
            down = next(x for x in lands if x > sink) + r.randint(0, 12)
            ev += [(t, 'down', 'forward'), (t, 'down', 'sprint'), (t, 'down', 'jump'), (t + 1, 'up', 'jump'), (on, 'down', 'jump'), (on + up, 'up', 'jump'),
                   (sink, 'down', 'sneak'), (down, 'up', 'sneak'), (down + 3, 'up', 'sprint'), (down + 3, 'up', 'forward')]
            if side:
                ev += [(on, 'down', side), (down + 2, 'up', side)]
            t = down + 24
            ev += [(t - 9, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0')]
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t, 'events': sorted(ev, key=lambda e: e[0])}, [f'gamemode survival {p}'], [f'gamemode survival {p}']
    return make


def creative_late(seed):
    # issue 1441: falling in creative, switch flight on 1 to 4 ticks before touching the ground, half the time with sneak held into it
    def make(client):
        r = random.Random(10_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev, t = [(1, 'rcon', f'gamemode creative {p}')], 8
        while t < 170:
            up = r.randint(6, 18)
            jump = [(t, t + 1), (t + 3, t + 3 + up)]
            off = t + 3 + up + r.randint(2, 6)
            jump += [(off, off + 1), (off + 3, off + 4)]        # flight off, fall
            _, lands = fly_heights(jump, [], t)
            hit, d = next(x for x in lands if x > off), r.randint(1, 4)
            if hit - d - 3 <= off + 4:                          # too low to tap twice more on the way down
                t += 1
                continue
            jump += [(hit - d - 3, hit - d - 2), (hit - d, hit - d + r.randint(1, 2))]
            sneak = [(hit - d + 1, hit - d + 25)] if r.random() < .5 else [(hit + 8, hit + 30)]
            for a, b in jump:
                ev += [(a, 'down', 'jump'), (b, 'up', 'jump')]
            ev += [(sneak[0][0], 'down', 'sneak'), (sneak[0][1], 'up', 'sneak')]
            if r.random() < .5:
                ev += [(off, 'down', 'forward'), (hit + 6, 'up', 'forward')]
            t = hit + 45
            ev.append((t - 8, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0'))
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t, 'events': sorted(ev, key=lambda e: e[0])}, [f'gamemode survival {p}'], [f'gamemode survival {p}']
    return make


for _n, _f, _w in (('sprint', creative_sprint, 'issue 1286'), ('late', creative_late, 'issue 1441')):
    BY_NAME.update({f'creative-{_n}-{k}': {'make': _f(k), 'expect': f'nothing, once {_w} is fixed'} for k in range(24)})
    BY_NAME.update({f'creative-{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(24)})


# 1.8.9 rebuilds the box every tick (updatePlayerSize), 1.14.4 is the first that doesn't: 0 and all of them on 2.0
for _v in ('1.8.9', '1.14.4'):
    BY_NAME[f'creative-land-{_v}'] = {'make': creative_land, 'version': _v, 'expect': 'issue 2830 on the oldest clients'}
    BY_NAME.update({f'creative-{_n}-{k}-{_v}': {'make': _f(k), 'version': _v, 'expect': 'the same'} for _n, _f in (('mix', creative_mix), ('sprint', creative_sprint)) for k in range(8)})


def fence_walk(seed):
    # issue 1670 (2024, vanilla 1.21 and 1.19.4, not 1.12.2): fences and walls in turn, sneak along the top. Between a fence post and a wall
    # post there are 0.625 blocks, the player is 0.6 wide, so there is a spot of 0.025 where the edge check finds a hole
    def make(client):
        r = random.Random(11_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        kinds = [r.choice(['oak_fence', 'nether_brick_fence']), r.choice(['cobblestone_wall', 'stone_brick_wall'])]
        if seed % 2:
            kinds.reverse()
        build = [('set', (0, 1, z), kinds[z % 2]) for z in range(-7, 8)]
        ev = [(2, 'rcon', f'tp {p} {ox + 0.5} {y + 2.5} {oz - 6.5} 0 0'), (8, 'down', 'sneak')]
        effects, t, yaw = [], 14, 0.0
        if seed % 3 == 1:
            effects = [['speed', r.randint(0, 2)]]
        way = 'forward'
        while t < 226:
            n = r.randint(20, 80)
            ev += [(t, 'down', way), (min(t + n, 228), 'up', way)]
            if r.random() < .3:
                yaw = r.uniform(-4, 4)
                ev.append((t, 'flick', f'{yaw:.3f} {r.uniform(0, 60):.2f}'))
            t += n + r.randint(1, 8)
            if r.random() < .35:
                way = 'back' if way == 'forward' else 'forward'
        ev.append((232, 'up', 'sneak'))
        clean = [f'fill {ox - 2} {y + 1} {oz - 8} {ox + 2} {y + 3} {oz + 8} minecraft:air']
        return {'build': build, 'effects': effects, 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def swift_bridge(seed):
    # issue 2497 (2026, 1.21.11 client on 1.21.4): swift sneak 3 leggings and speed 3 or more, bridging while sneaking, "flags continuously"
    def make(client):
        r = random.Random(12_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        sc, before, after = bridge(seed)(client)
        ev = [e for e in sc['events'] if e[0] < 126]
        down = set()
        for t, act, arg in ev:
            if act == 'down':
                down.add(arg)
            elif act == 'up':
                down.discard(arg)
        legs = 'minecraft:netherite_leggings[minecraft:enchantments={"minecraft:swift_sneak":3}]'
        ev += [(2, 'rcon', f'item replace entity {p} armor.legs with {legs}')] + [(127, 'up', k) for k in sorted(down)] + [(130, 'grab', 'off')]
        far = [f'fill {ox - 6} {y + 1} {oz - 42} {ox + 6} {y + 8} {oz + 10} minecraft:air']
        return dict(sc, effects=[['speed', r.choice([2, 2, 3, 4])]], ticks=134, events=sorted(ev, key=lambda e: e[0])), before + far, after + far
    return make


for _n, _f, _w, _vs in (('fence-walk', fence_walk, 'issue 1670', ('1.18.1', '1.21.1', '1.21.4', '1.21.8')), ('swift-bridge', swift_bridge, 'issue 2497', ('1.21.1', '1.21.4', '1.21.8'))):
    BY_NAME.update({f'{_n}-{k}': {'make': _f(k), 'expect': f'nothing, once {_w} is fixed'} for k in range(24)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'the same as on 26.3'} for v in _vs for k in range(24)})


def boat_keys(seed, floor='grass'):
    # 12-22 as ride-keys-boat on the rig branch: in a boat with the movement keys and jump at random. Flagged Simulation on an honest client in 11 of 16
    # flights on e6dbfab and nobody looked at it. Issues 2863 and 2891 (26.2) say boats on water flag. floor: grass (seed 5 is the old case), water, ice, river (it flows)
    def make(client):
        rng = random.Random(seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rk{client}'
        lift = 2 if floor in ('water', 'river') else 1
        ev = [(4, 'rcon', f'summon minecraft:oak_boat {ox + 0.5} {y + lift} {oz + 0.5} {{Tags:["{tag}"]}}'), (12, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        down = {}
        for t in range(24, 150):
            for k in [k for k, until in down.items() if until <= t]:
                ev.append((t, 'up', k)); del down[k]
            for k, chance, lo, hi in (('forward', .06, 1, 8), ('back', .06, 1, 8), ('left', .1, 1, 8), ('right', .1, 1, 8), ('jump', .06, 1, 15)):
                if k not in down and rng.random() < chance:
                    ev.append((t, 'down', k)); down[k] = t + rng.randint(lo, hi)
        ev += [(150, 'up', k) for k in down] + [(156, 'down', 'sneak'), (160, 'up', 'sneak'), (168, 'down', 'forward'), (180, 'up', 'forward')]
        clean = [f'kill @e[tag={tag}]']
        build = {'grass': [], 'ice': [('fill', (-10, 0, -10, 10, 0, 10), 'packed_ice')],
                 'water': [('fill', (-10, 1, -10, 10, 1, 10), 'stone'), ('fill', (-9, 1, -9, 9, 1, 9), 'water')],
                 'river': [('fill', (-10, 1, -10, 10, 1, 10), 'stone'), ('fill', (-9, 1, -9, 9, 1, 9), 'air'), ('fill', (-9, 1, -9, 9, 1, -9), 'water')]}[floor]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 190, 'events': ev}, clean, clean
    return make


def boat_boom(seed):
    # 12-26: a wind charge goes off next to the boat somebody drives. 26.4+ servers push it with ClientboundAddEntityMotionPacket and the boat engine never looked at that one,
    # up to 26.3 it's a normal velocity. Water (even) or grass (odd)
    def make(client):
        rng = random.Random(45_224_000 + seed)
        sc, before, after = boat_keys(seed, 'water' if seed % 2 == 0 else 'grass')(client)
        ev, t = list(sc['events']), 34
        while t < 146:
            ev.append((t, 'rcon', f'execute at @e[tag=rk{client},limit=1] run summon minecraft:breeze_wind_charge ~{rng.uniform(1.1, 2.2) * rng.choice((-1, 1)):.2f} ~1.0 ~{rng.uniform(1.1, 2.2) * rng.choice((-1, 1)):.2f} {{Motion:[0.0d,-0.9d,0.0d]}}'))
            t += rng.randint(18, 30)
        return dict(sc, events=sorted(ev, key=lambda e: e[0])), before, after
    return make


def steer(rng, ev, t0, t1):
    # the movement keys at random, like boat_keys
    down = {}
    for t in range(t0, t1):
        for k in [k for k, until in down.items() if until <= t]:
            ev.append((t, 'up', k)); del down[k]
        for k, chance, lo, hi in (('forward', .08, 2, 14), ('back', .05, 1, 8), ('left', .09, 1, 9), ('right', .09, 1, 9)):
            if k not in down and rng.random() < chance:
                ev.append((t, 'down', k)); down[k] = t + rng.randint(lo, hi)
    ev += [(t1, 'up', k) for k in down]


def boat_piston(seed):
    # 12-28, issue 3090 (26.2): steering a boat on a flying machine flags AimModulo360 over and over. The rider has turned around once, so their yaw and the boat's are a full
    # turn apart. Even seeds: pistons under the boat push it up and let it down again, odd: the same without the pistons moving
    def make(client):
        rng = random.Random(3_090_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'bp{client}'
        yaw = rng.choice((-1, 1)) * rng.uniform(190, 300); boat = (yaw + 180) % 360 - 180
        ev = [(1, 'grab', 'on'), (3, 'flick', f'{yaw / 2:.1f} 20.0'), (6, 'flick', f'{yaw:.1f} 20.0'),
              (8, 'rcon', f'summon minecraft:oak_boat {ox + 0.5} {y + 2} {oz + 6.5} {{Rotation:[{boat:.1f}f,0.0f],Tags:["{tag}"]}}'), (16, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        steer(rng, ev, 26, 190)
        under = f'{ox - 4} {y} {oz + 2} {ox + 4} {y} {oz + 10}'
        if seed % 2 == 0: ev += [e for t in range(34, 186, 20) for e in ((t, 'rcon', f'fill {under} minecraft:redstone_block'), (t + 10, 'rcon', f'fill {under} minecraft:stone'))]
        ev += [(196, 'down', 'sneak'), (200, 'up', 'sneak'), (206, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'fill {under} minecraft:stone']
        return {'build': [('fill', (-4, 0, 2, 4, 0, 10), 'stone'), ('fill', (-4, 1, 2, 4, 1, 10), 'piston[facing=up]')], 'effects': [], 'yaw': 0.0, 'ticks': 210, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def short_way(ev):
    # the same directions, each one the short way round from the one before. No mouse turns over 320 degrees in a tick, and AimModulo360 flags whoever does
    last, out = 0.0, []
    for t, what, arg in sorted(ev, key=lambda e: e[0]):
        if what == 'rcon' and arg.startswith('tp Aidan'): last = float(arg.split()[-2])      # a tp turns them back
        if what == 'flick':
            yaw, pitch = (float(x) for x in arg.split()); last += (yaw - last + 180) % 360 - 180; arg = f'{last:.1f} {pitch:.1f}'
        out.append((t, what, arg))
    return out


def boat_land(seed):
    # 12-25: walk up to a boat on land until they touch, right click it and drive around for a while. On 2.0 since b61985c4a the riptide counter is a byte that
    # wraps to 127, so half of the time a boat (it touched the player before they got in) has a second possible velocity, and that one got half the friction
    def make(client):
        rng = random.Random(25_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'bl{client}'
        floor = ('grass_block', 'stone', 'packed_ice', 'sand')[seed % 4]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 2.5} 0 0'), (4, 'rcon', f'summon minecraft:oak_boat {ox + 0.5} {y + 1} {oz + 0.5} {{Tags:["{tag}"]}}')]
        pitch = 0.0
        for t in range(6, 13):
            pitch = min(38.0, pitch + 6.0); ev.append((t, 'flick', f'0.0 {pitch:.1f}'))
        ev += [(16, 'down', 'forward')]                            # 4.3 blocks per second, it is there after about 7 ticks and keeps pushing
        click = 28 + rng.randint(0, 6)
        ev += [(click, 'down', 'use'), (click + 1, 'up', 'use'), (click + 3, 'up', 'forward')]
        steer(rng, ev, click + 12, 330)
        ev += [(336, 'down', 'sneak'), (340, 'up', 'sneak'), (346, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]']
        return {'build': [('fill', (-10, 0, -10, 10, 0, 10), floor)], 'effects': [], 'yaw': 0.0, 'ticks': 350, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def boat_place(seed):
    # 12-25, issues 2863 and 2891: put a boat on water and get in a moment later, while it still sinks to its height. Since 1.21.2 the client keeps gliding it to where the
    # server had it after it took over, and until that is done it sends that spot. The wait goes through 4 to 27 ticks, after about 20 the boat lies still
    def make(client):
        rng = random.Random(26_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz - 2.5} 0 0'), ] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:oak_boat') for h in range(9)]
        pitch = 0.0                                                # 33 degrees: the click lands on the water 2.7 blocks ahead, clear of the rim, and later on the boat, 2.8 from the eye
        for t in range(6, 13):
            pitch = min(33.0, pitch + 6.0); ev.append((t, 'flick', f'0.0 {pitch:.1f}'))
        put = 18 + rng.randint(0, 5)
        wait = 4 + seed % 24
        for t in (put, put + wait, put + wait + 6):                # the last click only matters when the one before came too early
            ev += [(t, 'down', 'use'), (t + 1, 'up', 'use')]
        steer(rng, ev, put + wait + 14, 150)
        ev += [(156, 'down', 'sneak'), (160, 'up', 'sneak'), (166, 'grab', 'off')]
        clean = [f'kill @e[type=minecraft:oak_boat,distance=..60,x={ox},y={y},z={oz}]', f'clear {p}']
        build = [('fill', (-10, 0, -10, 10, 0, 10), 'stone'), ('fill', (-10, 1, -10, 10, 1, 10), 'stone'), ('fill', (-9, 1, -1, 9, 1, 9), 'water')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 170, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def _runner(what, tag, x, y, z):
    # an animal that keeps running: it panics whenever it gets hurt
    return f'summon minecraft:{what} {x} {y} {z} {{Tame:1b,Silent:1b,Health:900f,attributes:[{{id:"minecraft:max_health",base:900}}],equipment:{{saddle:{{id:"minecraft:saddle",count:1}}}},Tags:["{tag}"]}}'


_PEN = [('fill', (-22, 0, -22, 22, 0, 22), 'smooth_stone'), ('fill', (-22, 1, -22, 22, 2, 22), 'smooth_stone'), ('fill', (-21, 1, -21, 21, 2, 21), 'air')]


def stick_swap(seed):
    # 12-25, issue 2218: on a running pig (even seeds) or strider (odd), swap between the stick and nothing. Since 1.21.2 the client finishes gliding it to the server's
    # last spot after it took over, and it no longer overwrites the server's position with its own
    def make(client):
        rng = random.Random(27_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'ss{client}'
        what, stick = ('pig', 'carrot_on_a_stick') if seed % 2 == 0 else ('strider', 'warped_fungus_on_a_stick')
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'),
              (3, 'press', 'hotbar 1'), (4, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz + 0.5)), (14, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        ev += [(t, 'rcon', f'damage @e[tag={tag},limit=1] 1 minecraft:generic') for t in range(8, 236, 24)]
        t, held = 24 + rng.randint(0, 8), False
        while t < 230:
            held = not held; ev.append((t, 'press', 'hotbar 0' if held else 'hotbar 1'))
            if held: ev.append((t - 1, 'flick', f'{rng.uniform(-180, 180):.1f} 0.0'))
            t += rng.randint(4, 16) if held else rng.randint(2, 14)
        ev += [(238, 'down', 'sneak'), (242, 'up', 'sneak'), (248, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': 252, 'events': short_way(ev)}, clean, clean
    return make


def run_mount(seed):
    # 12-25: get on an animal while it runs, then ride it. seed % 4: horse, pig with the stick in hand, strider with its stick, camel
    def make(client):
        rng = random.Random(28_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rm{client}'
        what = ('horse', 'pig', 'strider', 'camel')[seed % 4]
        stick = {'pig': 'carrot_on_a_stick', 'strider': 'warped_fungus_on_a_stick'}.get(what)
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'), (3, 'press', 'hotbar 0')]
        if stick: ev.append((2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'))
        ev.append((4, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz + 0.5)))
        ev += [(t, 'rcon', f'damage @e[tag={tag},limit=1] 1 minecraft:generic') for t in (8, 22, 72, 86, 136, 150)]
        for start in (16, 80, 144):                                # three times per flight: run, get on, ride, get off
            on = start + rng.randint(6, 22)
            ev += [(on - 2, 'flick', f'{rng.uniform(-180, 180):.1f} 0.0'), (on, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
            if not stick: ev += [(on + 6, 'down', 'forward'), (on + 26, 'up', 'forward')]
            ev += [(on + 32, 'down', 'sneak'), (on + 36, 'up', 'sneak')]
        ev.append((212, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': 216, 'events': short_way(ev)}, clean, clean
    return make


def mixed_floor(make_one):
    # 12-26, the review bot on the vehicle PR: in the ticks Grim can't see it went by the block under the spot the animal glides to. Carpets with stone, soul sand, ice and honey
    # under them: the same height everywhere, but another friction or slowdown on every block. Same rides as stick-swap and run-mount
    def make(client):
        sc, before, after = make_one(client)
        under = ('smooth_stone', 'soul_sand', 'packed_ice', 'honey_block')
        floor = [('fill', (x, 0, -21, x, 0, 21), under[x % 4]) for x in range(-21, 22)] + [('fill', (-21, 0, z, 21, 0, z), under[(z // 3) % 4]) for z in range(-21, 22, 3)]
        return dict(sc, build=_PEN + floor + [('fill', (-21, 1, -21, 21, 1, 21), 'white_carpet')]), before, after
    return make


def hilly(make_one, seed):
    # 12-26: every ride so far was on flat ground. Patches of 4 by 4 with slabs, full blocks and some walls nobody gets over, so the animal steps up, falls off a ledge or stands
    # pressed against something when the stick comes out. In the simulator 3 of 160 rides were off by a full block and 9 had Phase
    def make(client):
        rng = random.Random(45_224_000 + seed)
        sc, before, after = make_one(client)
        floor = []
        for i in range(-4, 4):
            for j in range(-4, 4):
                h = rng.random()
                if h < .5 or -1 <= i <= 0 and -1 <= j <= 0: continue
                floor.append(('fill', (4 * i, 1, 4 * j, 4 * i + 3, 2 if h > .9 else 1, 4 * j + 3), 'smooth_stone_slab[type=bottom]' if h < .75 else 'smooth_stone'))
        return dict(sc, build=_PEN + floor), before, after
    return make


def ride_fresh(seed):
    # 12-26: get on a pig (even) or strider (odd) the tick after it spawned. The server sends its speed a few ticks later, the client uses the default of that animal until then, Grim .1
    def make(client):
        rng = random.Random(47_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rf{client}'
        what, stick = ('pig', 'carrot_on_a_stick') if seed % 2 == 0 else ('strider', 'warped_fungus_on_a_stick')
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} {rng.uniform(-170, 170):.1f} 0'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'), (3, 'press', 'hotbar 0')]
        t = 12
        for _ in range(5):
            ev += [(t, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz + 0.5)), (t + 1, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'), (t + 24, 'down', 'sneak'), (t + 28, 'up', 'sneak'),
                   (t + 30, 'rcon', f'kill @e[tag={tag}]'), (t + 34, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} {rng.uniform(-170, 170):.1f} 0')]
            t += 44
        ev.append((t, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': t + 4, 'events': short_way(ev)}, clean, clean
    return make


def ride_past(seed):
    # 12-26: ride past three boats next to the way, a strider past other striders. Within a block of something solid Grim gives extra room, and on the last of those ticks it took the
    # animal for airborne. In the simulator every ride past a boat flags. seed % 4 as in run_mount, nothing touches
    def make(client):
        rng = random.Random(46_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, by = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rp{client}', f'rpb{client}'
        what = ('horse', 'pig', 'strider', 'camel')[seed % 4]
        stick = {'pig': 'carrot_on_a_stick', 'strider': 'warped_fungus_on_a_stick'}.get(what)
        half = {'horse': .7, 'camel': .85}.get(what, .45) + (.45 if what == 'strider' else .69) + rng.uniform(.45, .75); yaw = rng.choice((-1, 1)) * rng.uniform(.1, .3)      # exactly 0 or 180 has its own bug
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 19.5} {yaw:.2f} 0'), (3, 'press', 'hotbar 0')]
        if stick: ev.append((2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'))
        for n, z in enumerate((-8, 0, 8) if what == 'horse' else (-14, -10, -6)):
            ev.append((4, 'rcon', f'summon minecraft:{"strider" if what == "strider" else "oak_boat"} {ox + 0.5 + (half if n % 2 else -half):.3f} {y + 1} {oz + z + rng.uniform(0, 1):.3f} {{NoAI:1b,Silent:1b,Tags:["{by}"]}}'))
        ev += [(5, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz - 17.5)), (18, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]      # not right away, a pig that just spawned has its own bug (ride-fresh)
        n = 66 if what == 'horse' else 150
        ev += [(26, 'down', 'forward'), (26 + n, 'up', 'forward')]
        t = 26 + n + 10
        if what == 'horse': ev += [(t, 'flick', f'{180 + yaw:.2f} 0.0'), (t + 6, 'down', 'forward'), (t + 6 + n, 'up', 'forward')]; t += n + 16
        ev += [(t, 'down', 'sneak'), (t + 4, 'up', 'sneak'), (t + 10, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={by}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': t + 14, 'events': short_way(ev)}, clean, clean
    return make


def running_takeover(seed):
    # 12-26: mixed-swap gave the stick back after 2 to 14 ticks, the animal was standing still by then and only 4 of 284 hidden ticks ended on another block. Here it gets hurt, runs for
    # 16 to 30 ticks, and then the stick comes out. Stone and ice under the carpets keep it fast, one stripe of soul sand. Pig (even) or strider (odd), about ten takeovers per flight
    def make(client):
        rng = random.Random(39_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rt{client}'
        what, stick = ('pig', 'carrot_on_a_stick') if seed % 2 == 0 else ('strider', 'warped_fungus_on_a_stick')
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1.0625} {oz - 3.5} 0 0'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'),
              (3, 'press', 'hotbar 1'), (4, 'rcon', _runner(what, tag, ox + 0.5, y + 1.0625, oz + 0.5)), (14, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        t = 20
        while t < 330:
            ev += [(t, 'rcon', f'damage @e[tag={tag},limit=1] 1 minecraft:generic'), (t + 11, 'rcon', f'damage @e[tag={tag},limit=1] 1 minecraft:generic')]
            t += rng.randint(16, 30)
            ev += [(t - 1, 'flick', f'{rng.uniform(-180, 180):.1f} 0.0'), (t, 'press', 'hotbar 0')]
            t += rng.randint(5, 9)
            ev.append((t, 'press', 'hotbar 1')); t += 2
        ev += [(t + 4, 'down', 'sneak'), (t + 8, 'up', 'sneak'), (t + 14, 'grab', 'off')]
        under = ('smooth_stone', 'packed_ice', 'smooth_stone', 'packed_ice', 'smooth_stone', 'soul_sand')
        floor = [('fill', (x, 0, -21, x, 0, 21), under[x % 6]) for x in range(-21, 22)] + [('fill', (-21, 0, z, 21, 0, z), under[(z // 3) % 2]) for z in range(-21, 22, 3)]
        clean = [f'kill @e[tag={tag}]', f'clear {p}']
        return {'build': _PEN + floor + [('fill', (-21, 1, -21, 21, 1, 21), 'white_carpet')], 'effects': [], 'yaw': 0.0, 'ticks': t + 18, 'events': short_way(ev)}, clean, clean
    return make


def hit_takeover(seed, boom=False):
    # 12-26: a real hit (knockback, not just damage) right when somebody takes the animal over. The server moves it until then and the client slows the knockback down by 2% in every tick
    # without control, Grim did that before it handed the knockback over. seed % 4: pig, strider (the stick goes away for 2 to 5 ticks), horse, camel (getting on). An armor stand is the one who hits
    def make(client):
        rng = random.Random(41_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, mob = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'ht{client}', f'htm{client}'
        what = ('pig', 'strider', 'horse', 'camel')[seed % 4]
        stick = {'pig': 'carrot_on_a_stick', 'strider': 'warped_fungus_on_a_stick'}.get(what)
        hit = f'damage @e[tag={tag},limit=1] 1 minecraft:mob_attack by @e[tag={mob},limit=1]'
        # boom: a breeze's wind charge next to it instead, no damage and no broken blocks. The explosion packet has the push for the rider, only the velocity after it is the animal's
        if boom: hit = f'execute at @e[tag={tag},limit=1] run summon minecraft:breeze_wind_charge ~{rng.uniform(1, 2.5) * rng.choice((-1, 1)):.2f} ~0.7 ~{rng.uniform(1, 2.5) * rng.choice((-1, 1)):.2f} {{Motion:[0.0d,-0.9d,0.0d]}}'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'), (3, 'press', 'hotbar 0'), (4, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz + 0.5)),
              (4, 'rcon', f'summon minecraft:armor_stand {ox + rng.choice((-12.5, 12.5))} {y + 1} {oz + rng.choice((-12.5, 12.5))} {{Silent:1b,Invulnerable:1b,NoGravity:1b,Tags:["{mob}"]}}')]
        if stick:
            ev += [(2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'), (14, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
            t = 34
            while t < 330:
                ev += [(t - 6, 'flick', f'{rng.uniform(-180, 180):.1f} 0.0'), (t, 'press', 'hotbar 1'), (t + rng.randint(-3, 2), 'rcon', hit)]
                t += rng.randint(2, 5); ev.append((t, 'press', 'hotbar 0')); t += rng.randint(18, 26)
        else:
            t = 24
            while t < 320:
                ev += [(t - 6, 'flick', f'{rng.uniform(-180, 180):.1f} 0.0'), (t, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'), (t + rng.randint(-3, 4), 'rcon', hit), (t + 5, 'down', 'forward'), (t + 15, 'up', 'forward')]
                ev += [(t + 19, 'down', 'sneak'), (t + 23, 'up', 'sneak')]; t += rng.randint(38, 46)
        ev += [(t + 4, 'down', 'sneak'), (t + 8, 'up', 'sneak'), (t + 14, 'grab', 'off')]; ev.sort(key=lambda e: e[0])
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={mob}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': t + 18, 'events': short_way(ev)}, clean, clean
    return make


def ride_hit(seed, sword=False):
    # 12-26: hit something while riding. The client slows the player down by 40% for that and stops their sprint, never the animal, Grim slowed the animal down. That's any hit from a
    # sprinting camel and, up to 1.20.6, any with a Knockback sword from a horse (sword). A minecart counts like another player here (hurtClient), so one client is enough
    def make(client):
        rng = random.Random(43_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, cart = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'hi{client}', f'hic{client}'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 2.5} 0 0'), (3, 'press', 'hotbar 0'),
              (4, 'rcon', _runner('horse' if sword else 'camel', tag, ox + 0.5, y + 1, oz + 0.5)), (6, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        if sword: ev.append((2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:diamond_sword[minecraft:enchantments={{"minecraft:knockback":2}}]'))
        t, yaw = 26, rng.uniform(-180, 180)
        for _ in range(6):                                          # there and back, one or two hits each way
            ev += [(t - 6, 'flick', f'{yaw:.1f} 0.0'), (t, 'down', 'forward')] + ([] if sword else [(t + 1, 'down', 'sprint')])
            h = t + rng.randint(9, 16)
            while h < t + 32:
                ev += [(h - 4, 'rcon', f'execute as {p} at @s anchored eyes positioned ^ ^ ^3.3 run summon minecraft:minecart ~ ~-0.35 ~ {{NoGravity:1b,Silent:1b,Tags:["{cart}"]}}'),
                       (h, 'lclick', ''), (h + 2, 'rcon', f'kill @e[tag={cart}]')]; h += rng.randint(15, 19)      # 12-26: held the key down before, that never hits anything
            ev += [(t + 34, 'up', 'forward')] + ([] if sword else [(t + 34, 'up', 'sprint')]); t += 46; yaw += 180 + rng.uniform(-20, 20)
        ev += [(t, 'down', 'sneak'), (t + 4, 'up', 'sneak'), (t + 10, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={cart}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': t + 14, 'events': short_way(ev)}, clean, clean
    return make


def ride_gear(seed, what):
    # 12-26: whose gear counts while somebody rides. soul: the rider wears Soul Speed 3, the horse runs over soul sand and has nothing (Grim gave it the rider's boots up to 1.20.6).
    # depth: issue 1397, Depth Strider on the horse armor and water one block deep, the clients up to 1.20.4 look at every armor slot for it
    def make(client):
        rng = random.Random(44_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rg{client}'
        horse = _runner('horse', tag, ox + 0.5, y + 1, oz + 0.5)
        if what == 'wade' or what == 'rod' and seed % 2: horse = horse.replace('minecraft:horse ', 'minecraft:camel ')      # rod: just a ride, the test branch sends the hook. wade: a camel in shallow water while its rider sprints, only the rider does. Grim took .9 for the water
        if what == 'depth': horse = horse.replace('equipment:{', 'equipment:{body:{id:"minecraft:diamond_horse_armor",count:1,components:{"minecraft:enchantments":{"minecraft:depth_strider":3}}},')
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 2.5} 0 0'), (3, 'press', 'hotbar 0'), (4, 'rcon', horse), (6, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        # attr: the server gave the rider half the gravity and all the movement efficiency, the horse has neither. Soul sand with steps to fall off
        if what == 'attr': ev += [(5, 'rcon', f'attribute {p} minecraft:gravity base set 0.04'), (5, 'rcon', f'attribute {p} minecraft:movement_efficiency base set 1')]
        if what == 'soul': ev.append((2, 'rcon', f'item replace entity {p} armor.feet with minecraft:netherite_boots[minecraft:enchantments={{"minecraft:soul_speed":3}}]'))
        t, yaw = 26, rng.uniform(-180, 180)
        for _ in range(5):
            side = rng.choice(('left', 'right')); n = rng.randint(24, 44)
            ev += [(t - 6, 'flick', f'{yaw:.1f} 0.0'), (t, 'down', 'forward'), (t + 10, 'down', side), (t + 10 + rng.randint(4, 10), 'up', side), (t + n, 'up', 'forward')]
            if what == 'wade': ev += [(t + 1, 'down', 'sprint'), (t + n, 'up', 'sprint')]
            t += n + rng.randint(4, 14); yaw += 180 + rng.uniform(-40, 40)
        ev += [(t, 'down', 'sneak'), (t + 4, 'up', 'sneak'), (t + 10, 'grab', 'off')]
        floor = [('fill', (-21, 0, -21, 21, 0, 21), 'soul_sand')] + [('fill', (-21, 0, z, 21, 0, z + 2), 'smooth_stone') for z in range(-20, 20, 8)] if what == 'soul' else [('fill', (-21, 1, -21, 21, 1, 21), 'water')]
        if what == 'rod': floor = []
        if what == 'attr': floor = [('fill', (-21, 0, -21, 21, 0, 21), 'soul_sand')] + [('fill', (-21, 1, z, 21, 1, z + 3), 'smooth_stone') for z in range(-16, 18, 9)]
        clean = [f'kill @e[tag={tag}]', f'clear {p}'] + ([f'attribute {p} minecraft:gravity base reset', f'attribute {p} minecraft:movement_efficiency base reset'] if what == 'attr' else [])
        return {'build': _PEN + floor, 'effects': [], 'yaw': 0.0, 'ticks': t + 14, 'events': short_way(ev)}, clean, clean
    return make


def ride_hurt(seed):
    # 12-25: a mob hits the animal you ride. The server sends its velocity twice in that tick, once from the tracker and once because it got hurt, and when the client
    # ticks before it answers the last ping Grim wants the same knockback again a tick later. seed % 4 as in run_mount
    # The one who hits is an armor stand: the server is on peaceful, a zombie is gone before its first hit (so the flights of 12-25 morning had none)
    def make(client):
        rng = random.Random(29_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, mob = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rh{client}', f'rhm{client}'
        what = ('horse', 'pig', 'strider', 'camel')[seed % 4]
        stick = {'pig': 'carrot_on_a_stick', 'strider': 'warped_fungus_on_a_stick'}.get(what)
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'), (3, 'press', 'hotbar 0')]
        if stick: ev.append((2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'))
        ev.append((4, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz + 0.5)))
        ev.append((4, 'rcon', f'summon minecraft:armor_stand {ox + 12.5} {y + 1} {oz + 12.5} {{Silent:1b,Invulnerable:1b,NoGravity:1b,Tags:["{mob}"]}}'))
        ev.append((14, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'))
        t = 26 + rng.randint(0, 8)
        while t < 224:
            ev.append((t, 'rcon', f'damage @e[tag={tag},limit=1] 1 minecraft:mob_attack by @e[tag={mob},limit=1]')); t += rng.randint(11, 17)
        t, held = 30 + rng.randint(0, 10), False
        while t < 224 and not stick:
            held = not held; ev.append((t, 'down' if held else 'up', 'forward'))
            if held: ev.append((t - 1, 'flick', f'{rng.uniform(-180, 180):.1f} 0.0'))
            t += rng.randint(12, 30)
        if held: ev.append((228, 'up', 'forward'))
        ev += [(232, 'down', 'sneak'), (236, 'up', 'sneak'), (240, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={mob}]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': 244, 'events': short_way(ev)}, clean, clean
    return make


def ghast_hurt(seed):
    # 12-25, issue 2258 (2025-08-30, 1.21.8): get shot while you fly a happy ghast, AntiKB flags. Arrows from the side about every second
    def make(client):
        rng = random.Random(32_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'gh{client}'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz - 11.5} 0 0'), (3, 'press', 'hotbar 0'),
              (4, 'rcon', f'summon minecraft:happy_ghast {ox + 0.5} {y + 3} {oz + 0.5} {{Silent:1b,PersistenceRequired:1b,Health:900f,attributes:[{{id:"minecraft:max_health",base:900}}],equipment:{{body:{{id:"minecraft:white_harness",count:1}}}},Tags:["{tag}"]}}'),
              (14, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        t = 30 + rng.randint(0, 8)
        while t < 224:
            a = rng.uniform(0, 2 * math.pi); dx, dz = math.cos(a), math.sin(a)              # 6 blocks away, flies 3 blocks per tick, so it hits two ticks later
            ev.append((t, 'rcon', f'execute at @e[tag={tag},limit=1] run summon minecraft:arrow ~{6 * dx:.3f} ~2 ~{6 * dz:.3f} {{Motion:[{-3 * dx:.4f}d,0.0d,{-3 * dz:.4f}d],damage:0.4d,Tags:["{tag}a"]}}'))
            t += rng.randint(11, 22)
        t, held, look = 26 + rng.randint(0, 10), False, 0.0
        while t < 224:
            held = not held; ev.append((t, 'down' if held else 'up', 'forward'))
            if held: look += rng.uniform(-70, 70); ev.append((t - 1, 'flick', f'{look:.1f} {rng.uniform(-20, 20):.1f}'))
            t += rng.randint(12, 30)
        if held: ev.append((228, 'up', 'forward'))
        ev += [(232, 'rcon', f'ride {p} dismount'), (232, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz - 11.5} 0 0'), (240, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={tag}a]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': 244, 'events': short_way(ev)}, clean, clean
    return make


def _slow_turner(what, seed_base, build, height, nbt):
    # 12-25: happy ghasts turn 8% and nautiluses 50% of the way to where the rider looks per tick, and both go up and down with the look. Get on while it drifts, ride with
    # turns, get off, three times. The looks go past 180 degrees, a real player's yaw isn't wrapped either
    def case(seed):
        def make(client):
            rng = random.Random(seed_base + seed)
            ox, oz = fuzz.origin(client)
            p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'{what[:3]}{client}'
            ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz - 11.5} 0 0'), (3, 'press', 'hotbar 0'),
                  (4, 'rcon', f'summon minecraft:{what} {ox + 0.5} {y + height} {oz + 0.5} {{Silent:1b,Invulnerable:1b,PersistenceRequired:1b,{nbt},Tags:["{tag}"]}}')]
            for start in (16, 92, 168):
                on = start + rng.randint(4, 16); look = rng.uniform(-350, 350)
                ev += [(on - 2, 'flick', f'{look:.1f} {rng.uniform(-30, 40):.1f}'), (on, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
                t, held = on - 1 if rng.random() < .5 else on + rng.randint(2, 8), False           # half of them hold forward while they get on
                while t < on + 46:
                    held = not held; ev.append((t, 'down' if held else 'up', 'forward')); t += rng.randint(8, 24) if held else rng.randint(3, 8)
                if held: ev.append((on + 48, 'up', 'forward'))
                for t in range(on + rng.randint(5, 9), on + 46, 9):
                    look += rng.uniform(-60, 60); ev.append((t, 'flick', f'{look:.1f} {rng.uniform(-50, 50):.1f}'))
                if rng.random() < .6: ev += [(on + 20, 'down', 'jump'), (on + 20 + rng.randint(3, 14), 'up', 'jump')]
                ev += [(on + 52, 'rcon', f'ride {p} dismount'), (on + 52, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz - 11.5} 0 0')]
            ev.append((244, 'grab', 'off'))
            clean = [f'kill @e[tag={tag}]', f'clear {p}']
            return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 248, 'events': short_way(ev)}, clean, clean
        return make
    return case


_POOL = [('fill', (-12, 0, -13, 12, 0, 12), 'stone'), ('fill', (-12, 1, -13, 12, 7, 12), 'stone'), ('fill', (-11, 1, -9, 11, 7, 11), 'water'), ('fill', (-11, 1, -12, 11, 7, -10), 'air')]
ghast_ride = _slow_turner('happy_ghast', 30_224_000, _PEN, 3, 'equipment:{body:{id:"minecraft:white_harness",count:1}}')
nautilus_ride = _slow_turner('nautilus', 31_224_000, _POOL, 3, 'equipment:{saddle:{id:"minecraft:saddle",count:1}}')


BY_NAME.update({f'mixed-run-{k}': {'make': running_takeover(k), 'expect': 'nothing: an honest rider'} for k in range(24)})
BY_NAME.update({f'mixed-run-{k}-{v}': {'make': running_takeover(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.4', '1.21.8', '1.21.11') for k in range(24)})
BY_NAME.update({f'hit-takeover-{k}': {'make': hit_takeover(k), 'expect': 'nothing: an honest rider'} for k in range(24)})
BY_NAME.update({f'hit-takeover-{k}-{v}': {'make': hit_takeover(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.4', '1.21.8', '1.21.11') for k in range(24)})
BY_NAME.update({f'boom-takeover-{k}': {'make': hit_takeover(k, True), 'expect': 'nothing: an honest rider'} for k in range(24)})
BY_NAME.update({f'boom-takeover-{k}-{v}': {'make': hit_takeover(k, True), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.4', '1.21.8', '1.21.11') for k in range(24)})
BY_NAME.update({f'ride-hit-{k}': {'make': ride_hit(k), 'expect': 'nothing: an honest hit'} for k in range(24)})
BY_NAME.update({f'ride-hit-{k}-{v}': {'make': ride_hit(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})
BY_NAME.update({f'ride-knock-{k}-{v}': {'make': ride_hit(k, True), 'version': v, 'expect': 'nothing: an honest hit'} for v in ('1.14.4', '1.18.1', '1.21.1') for k in range(24)})
BY_NAME.update({f'boat-piston-{k}': {'make': boat_piston(k), 'expect': 'nothing: an honest boat'} for k in range(48)})
BY_NAME.update({f'boat-boom-{k}': {'make': boat_boom(k), 'expect': 'nothing: an honest boat'} for k in range(24)})
BY_NAME.update({f'boat-boom-{k}-{v}': {'make': boat_boom(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.4', '1.21.8') for k in range(24)})
BY_NAME.update({f'ride-fresh-{k}': {'make': ride_fresh(k), 'expect': 'nothing: an honest rider'} for k in range(24)})
BY_NAME.update({f'ride-fresh-{k}-{v}': {'make': ride_fresh(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(24)})
for _w in ('soul', 'depth', 'attr', 'wade', 'rod'):
    BY_NAME.update({f'ride-{_w}-{k}': {'make': ride_gear(k, _w), 'expect': 'nothing: an honest rider'} for k in range(24)})
    BY_NAME.update({f'ride-{_w}-{k}-{v}': {'make': ride_gear(k, _w), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(24)})
for _n, _f in (('hill-swap', stick_swap), ('hill-mount', run_mount)):
    BY_NAME.update({f'{_n}-{k}': {'make': hilly(_f(k), k), 'expect': 'nothing: an honest rider'} for k in range(48)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': hilly(_f(k), k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(48)})
BY_NAME.update({f'ride-past-{k}': {'make': ride_past(k), 'expect': 'nothing: an honest rider'} for k in range(48)})
BY_NAME.update({f'ride-past-{k}-{v}': {'make': ride_past(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(48)})
for _n, _f in (('mixed-swap', stick_swap), ('mixed-mount', run_mount)):
    BY_NAME.update({f'{_n}-{k}': {'make': mixed_floor(_f(k)), 'expect': 'nothing: an honest rider'} for k in range(24)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': mixed_floor(_f(k)), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.4', '1.21.8', '1.21.11') for k in range(24)})

for _n, _f in (('boat-land', boat_land), ('boat-place', boat_place), ('stick-swap', stick_swap), ('run-mount', run_mount), ('ride-hurt', ride_hurt), ('ghast-hurt', ghast_hurt), ('ghast-ride', ghast_ride), ('nautilus-ride', nautilus_ride)):
    BY_NAME.update({f'{_n}-{k}': {'make': _f(k), 'expect': 'nothing: an honest boat'} for k in range(96)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(96)})


for _f in ('grass', 'water', 'ice', 'river'):
    BY_NAME.update({f'boat-{_f}-{k}': {'make': boat_keys(k, _f), 'expect': 'nothing: an honest boat'} for k in range(48)})
    BY_NAME.update({f'boat-{_f}-{k}-{v}': {'make': boat_keys(k, _f), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(48)})


def soul_bridge(seed):
    # 12-25, issue 2498 (2026, 1.21.11 client on 1.21.4), the sister of 2497: swift sneak 3 and soul speed 3, no speed effect, bridging with soul sand
    # while sneaking. Two keys at once build up .194 at an edge (one key .143), so every flight also holds left or right for a while, like most people do
    def make(client):
        r = random.Random(24_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        sc, before, after = bridge(6 * seed + 4)(client)        # every sixth one places soul sand
        side = r.choice(('left', 'right'))
        ev = [e for e in sc['events'] if e[0] < 126 and not (e[1] in ('down', 'up') and e[2] in ('left', 'right'))]
        t = 34
        while t < 112:
            n = r.randint(8, 26)
            ev += [(t, 'down', side), (min(t + n, 125), 'up', side)]
            t += n + r.randint(3, 14)
            if r.random() < .3: side = 'left' if side == 'right' else 'right'
        down = set()
        for t, act, arg in sorted(ev, key=lambda e: e[0]):
            if act == 'down': down.add(arg)
            elif act == 'up': down.discard(arg)
        ev += [(2, 'rcon', f'item replace entity {p} armor.legs with minecraft:netherite_leggings[minecraft:enchantments={{"minecraft:swift_sneak":3}}]'),
               (2, 'rcon', f'item replace entity {p} armor.feet with minecraft:netherite_boots[minecraft:enchantments={{"minecraft:soul_speed":3}}]')]
        ev += [(127, 'up', k) for k in sorted(down)] + [(130, 'grab', 'off'), (131, 'rcon', f'item replace entity {p} armor.feet with minecraft:air'), (131, 'rcon', f'item replace entity {p} armor.legs with minecraft:air')]
        far = [f'fill {ox - 16} {y + 1} {oz - 42} {ox + 16} {y + 8} {oz + 10} minecraft:air']
        build = [(k, c, 'soul_sand' if b == 'stone' else b) for k, c, b in sc['build']]
        return dict(sc, build=build, effects=[], ticks=134, events=sorted(ev, key=lambda e: e[0])), before + far, after + far
    return make


BY_NAME.update({f'soul-bridge-{k}': {'make': soul_bridge(k), 'expect': 'nothing, once issue 2498 is fixed'} for k in range(24)})
BY_NAME.update({f'soul-bridge-{k}-{v}': {'make': soul_bridge(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


def slow_bridge(seed):
    # 12-25, Cyramek on the sneaking PR: soul sand and honey slow down the speed an edge holds back too. Swift sneak 3 and speed 3 to 5 like swift-bridge, but on soul sand (even) or honey (odd)
    # and no soul speed. The client builds up .06 at most there, so nothing may flag and Grim may not allow more than on stone
    def make(client):
        block = 'honey_block' if seed % 2 else 'soul_sand'
        sc, before, after = soul_bridge(seed)(client)
        ev = [(t, act, arg.replace('soul_sand', block) if act == 'rcon' else arg) for t, act, arg in sc['events'] if 'armor.feet' not in arg]
        build = [(k, c, block if b == 'soul_sand' else b) for k, c, b in sc['build']]
        return dict(sc, build=build, events=ev, effects=[['speed', random.Random(37_224_000 + seed).choice([2, 3, 4])]]), before, after
    return make


BY_NAME.update({f'slow-bridge-{k}': {'make': slow_bridge(k), 'expect': 'nothing'} for k in range(24)})
BY_NAME.update({f'slow-bridge-{k}-{v}': {'make': slow_bridge(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


def _bridger(r, start, edge, blocks, boost=1.0):
    # The client's own ticks for somebody who walks backwards off a platform (yaw 0, so towards -z), LocalPlayer.aiStep and Player.maybeBackOffFromEdge. Returns the key
    # events and how often the first tick of sneaking already held them completely, then the client sends no position while the speed below fades
    def gone(z): return z + 0.3 <= edge + 1e-7
    def held(v):
        while v and gone(z + v): v = 0.0 if abs(v) <= .05 else v + .05
        return v
    ev, z, vz, shift, crouch, t, full = [(26, 'down', 'back')], start, 0.0, False, False, 26, 0
    click = up = -1
    pause = 0
    while blocks and t < 260:
        crouch = shift
        if t == click:
            ev += [(t, 'down', 'use'), (t + 1, 'up', 'use')]; edge -= 1; blocks -= 1; click = -1; up = t + r.choice((0, 0, 1, 1, 2, 3, 5))
        if t == up: ev.append((t, 'up', 'sneak')); shift = False; up = -1
        v = (vz if abs(vz) >= .003 else 0.0) - (0 if pause > 0 else .098 * boost * (.3 if crouch else 1)); pause -= 1
        if pause == 0: ev.append((t + 1, 'down', 'back'))
        pressed = not shift and gone(z + v)
        if pressed: ev.append((t, 'down', 'sneak')); shift = True; click = t + r.randint(1, 5)
        d = held(v) if shift else v
        if pressed and d == 0: full += 1
        z += d; vz = v * .546; t += 1
        if shift and click < 0 and up < 0: click = t + r.randint(1, 5)
        if not shift and pause <= 0 and r.random() < .04: pause = r.randint(1, 5); ev.append((t, 'up', 'back'))
    return ev, t, full, blocks


def speed_bridge(seed, name='speed-bridge', amps=()):
    # 12-25: speed bridging, sneak goes down on the last tick before they would fall and up again once the block is there. When that tick ends right at the edge they don't
    # move at all, no position goes out, and Grim still counts on the speed from before (seen in a simulation first)
    def make(client):
        r = random.Random(33_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        start = 5.5 + round(r.random() * .9, 4)
        amp = r.choice(amps) if amps else None                     # speed 3 to 5: 0.1 * (1 + 0.2 * level)
        ev, end, full, left = _bridger(r, start, 4.0, 11, 1.0 if amp is None else 1 + .2 * (amp + 1))
        ev += [(1, 'grab', 'on'), (3, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz + start:.4f} 0 0')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:stone 64') for h in range(9)]
        pitch = 0.0
        for t in range(8, 17):
            pitch = min(80.7, pitch + 9.0); ev.append((t, 'flick', f'0.0 {pitch:.1f}'))
        ev += [(end + 1, 'up', 'back'), (end + 1, 'down', 'sneak'), (end + 6, 'up', 'sneak'), (end + 7, 'grab', 'off'),
               (end + 8, 'rcon', f'execute if block {ox} {y + 3} {oz - 7} minecraft:stone run say BRIDGE c{client} {name}-{seed} all 11, held completely {full}')]
        clean = [f'clear {p}', f'fill {ox - 3} {y + 1} {oz - 10} {ox + 3} {y + 6} {oz + 10} minecraft:air']
        return {'build': [('fill', (-1, 3, 4, 1, 3, 8), 'stone')], 'effects': [] if amp is None else [['speed', amp]], 'yaw': 0.0, 'ticks': end + 12, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'speed-bridge-{k}': {'make': speed_bridge(k), 'expect': 'nothing: an honest bridger'} for k in range(96)})
BY_NAME.update({f'speed-bridge-{k}-{v}': {'make': speed_bridge(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(96)})



def _jump(walk, sneak_after):
    # The client's own ticks along +z from standing still: forward down at tick 0, jump down at tick <walk>, sneak <sneak_after> ticks later. Returns how far it got by the
    # tick it lands and that tick. Sneak slows the keys down from the tick after, the edge only holds somebody who is on the ground already
    z = vz = y = 0.0; vy = -.0784; ground = True; t = 0
    while t < 80:
        crouch = t > walk + sneak_after; vz = vz if abs(vz) >= .003 else 0.0; was = ground
        if ground and t == walk: vy = .42
        vz += .98 * (.3 if crouch else 1) * (.1 if was else .02)
        z += vz; y += vy; ground = y <= 1e-9 and vy < 0
        if ground: y = 0.0
        vz *= .546 if was else .91; vy = -.0784 if ground else (vy - .08) * .98
        if ground and t > walk: return z, t
        t += 1


def edge_jump(seed):
    # 12-25, from a second review: jump, hold sneak in the air and come down right at the end of a block. The edge holds them completely still from the next tick on, so no
    # position goes out, and the next block is there before they move again. 2.0 only looks for the edge when a position comes or sneak goes down
    def make(client):
        r = random.Random(34_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev = [(1, 'grab', 'on')]; t = 4
        for n in range(4):
            sneak_after, walk = r.randint(2, 9), r.randint(3, 9)           # no sprinting: versions differ in when sneaking ends it, that moves the landing by .05
            far, landed = _jump(walk, sneak_after); gap = r.uniform(.0005, .05); start = round(6 + .3 - gap - far, 5)      # the strip ends at 6, the edge holds the middle of them at 6.3
            # first back to where they start, then the blocks at the end go. Taking the floor away under somebody flags GroundSpoof on every build
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz + start:.5f} 0 0'), (t + 7, 'rcon', f'fill {ox - 1} {y + 3} {oz + 6} {ox + 1} {y + 3} {oz + 9} minecraft:air')]
            go = t + 14; down = go + landed; hold = r.randint(3, 12)
            ev += [(go, 'down', 'forward'), (go + walk, 'down', 'jump'), (go + walk + 1, 'up', 'jump'), (go + walk + sneak_after, 'down', 'sneak')]
            ev += [(down + hold, 'rcon', f'fill {ox - 1} {y + 3} {oz + 6} {ox + 1} {y + 3} {oz + 7} minecraft:stone')]
            off = down + hold + r.randint(1, 8)
            ev += [(off, 'up', 'sneak'), (down + hold + 10, 'up', 'forward')]; t = down + hold + 14
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 10} {ox + 3} {y + 6} {oz + 10} minecraft:air']
        return {'build': [('fill', (-1, 3, -9, 1, 3, 5), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 4, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def edge_tp(seed):
    # 12-25, from the same review: a plugin teleports somebody who sneaks and walks right to an edge, it holds them, and then there is a block
    def make(client):
        r = random.Random(35_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev = [(1, 'grab', 'on')]; t = 4
        for n in range(5):
            gap = r.uniform(.0005, .05); hold = r.randint(4, 14)
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz - 4.5:.4f} 0 0'), (t + 7, 'rcon', f'fill {ox - 1} {y + 3} {oz + 6} {ox + 1} {y + 3} {oz + 9} minecraft:air'),
                   (t + 8, 'down', 'sneak'), (t + 10, 'down', 'forward'), (t + 16, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz + 6.3 - gap:.5f} 0 0'),
                   (t + 18 + hold, 'rcon', f'fill {ox - 1} {y + 3} {oz + 6} {ox + 1} {y + 3} {oz + 7} minecraft:stone')]
            off = t + 18 + hold + r.randint(1, 9)
            ev += [(off, 'up', 'sneak'), (t + 30 + hold, 'up', 'forward')]; t += 34 + hold
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 10} {ox + 3} {y + 6} {oz + 10} minecraft:air']
        return {'build': [('fill', (-1, 3, -9, 1, 3, 5), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 4, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def doorway(seed):
    # 12-25, two scenarios of the nightly fuzz (6401000295, 6412000403): stand still with a bit of the body under a ceiling two blocks up, like in a door, and jump out from under
    # it. The head hits in the first tick and they are out in the same one. Grim takes a start after ticks without a position with a box that is only 0.6 high
    def make(client):
        r = random.Random(36_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev = [(1, 'grab', 'on')]; t = 4
        for n in range(5):
            under = round(r.uniform(.002, .3), 4); sprint = r.random() < .7; long = r.random() < .5
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.3 - under:.4f} 0 0')]
            go = t + r.randint(16, 26)
            ev += [(go, 'down', 'forward'), (go, 'down', 'jump')] + ([(go, 'down', 'sprint')] if sprint else [])
            ev += [(go + (12 if long else 2), 'up', 'jump'), (go + 14, 'up', 'forward')] + ([(go + 14, 'up', 'sprint')] if sprint else [])
            t = go + 20
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 5} {ox + 3} {y + 6} {oz + 5} minecraft:air']
        return {'build': [('fill', (-2, 3, -4, 2, 3, -1), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 4, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def exact_corner(seed):
    # 12-25: facing exactly 180 or 90 the sine table leaves about 1e-16 sideways. 1.13+ clients drop that, Grim added its 1e-7 to it and stepped them up onto whatever low block they stand
    # flush against. With a wall in front as well that leftover is the only movement they have
    def make(client):
        r = random.Random(36_225_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, h = f'AidanFuzz{client}', fuzz.FLOOR_Y, .30000001192092896
        north, wall = seed % 2 == 0, seed // 2 % 2 == 0
        side = ('stone_slab[type=bottom]', 'snow[layers=3]', 'white_carpet')[seed // 4 % 3]
        if north: build = [('fill', (-1, 1, -7, -1, 1, 3), side)] + ([('fill', (0, 1, -1, 1, 2, -1), 'stone')] if wall else [])
        else: build = [('fill', (-7, 1, 1, 3, 1, 1), side)] + ([('fill', (-1, 1, -1, -1, 2, 0), 'stone')] if wall else [])
        ev = [(1, 'grab', 'on')]; t = 4
        for n in range(5):
            away = 0 if n % 2 == 0 else round(r.uniform(.1, .6), 3); up = (0, 0, .6, 1.2, .3)[n]; hop = n == 1 or r.random() < .3
            x, z = (ox + h, oz + h + away) if north else (ox + h + away, oz + 1 - h)
            ev += [(t, 'rcon', f'tp {p} {x!r} {y + 1 + up} {z!r} {180 if north else 90} 0')]
            go = t + (r.randint(12, 20) if up == 0 else r.randint(2, 6))
            ev += [(go, 'down', 'forward')] + ([(go + 3, 'down', 'jump'), (go + 5, 'up', 'jump')] if hop else []) + [(go + 20, 'up', 'forward')]
            t = go + 26
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'fill {ox - 8} {y + 1} {oz - 8} {ox + 4} {y + 6} {oz + 4} minecraft:air']
        return {'build': build, 'effects': [], 'yaw': 180.0 if north else 90.0, 'ticks': t + 4, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def tower(seed):
    # 12-25: a block change can get tied to a transaction the client already answered, then the floor is gone for Grim before the client even hears about it (0.5 to 2.5% of the block changes in the
    # recordings). A tower that loses its top floor every 9 to 12 ticks, they walk in circles on it and only ever fall one block.
    # 6 blocks away from where the driver puts them first, inside the tower that never syncs. Needs some ping (rig-case lag="40 60"), without any the client hears about it a moment later anyway
    def make(client):
        r = random.Random(36_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, H = f'AidanFuzz{client}', fuzz.FLOOR_Y, 40
        ev = [(1, 'grab', 'on'), (4, 'rcon', f'tp {p} {ox + 0.5} {y + 1 + H} {oz + 6.5} 0 0'), (18, 'down', 'forward')]
        t, yaw, turn = 26, 0, r.choice((-1, 1))
        for n in range(H - 2):
            ev.append((t, 'rcon', f'fill {ox - 3} {y + H - n} {oz + 3} {ox + 3} {y + H - n} {oz + 9} minecraft:air')); t += r.randint(9, 12)
        for k in range(20, t, 4): yaw = (yaw + turn * 50) % 360; ev.append((k, 'look', f'{yaw if yaw <= 180 else yaw - 360} 0'))
        ev += [(t, 'up', 'forward'), (t + 3, 'grab', 'off')]
        clean = [f'fill {ox - 5} {y + 1} {oz + 1} {ox + 5} {y + H + 4} {oz + 11} minecraft:air']
        return {'build': [('fill', (-3, 1, 3, 3, H, 9), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def slime_step(seed):
    # 12-26, fuzz find 6521000063: walk off slime onto something a bit higher. Standing on slime Grim allows a small bounce, up to .0784, and took the step up for one, so "in the air" and GroundSpoof
    def make(client):
        r = random.Random(46_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        kinds = ['white_carpet', 'smooth_stone_slab[type=bottom]', 'snow[layers=3]', 'oak_trapdoor[half=bottom,open=false]', 'repeater', 'stone_stairs[facing=south,half=bottom]', 'snow[layers=2]', 'heavy_weighted_pressure_plate']
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 1.5:.2f} 0 0')]
        t = 22
        for n in range(7):                                      # there and back, once in a while with sprint or a jump on the slime first
            ev += [(t, 'flick', f'{(0 if n % 2 == 0 else 180) + r.uniform(-25, 25):.2f} 0')]
            if r.random() < .3: ev += [(t + 1, 'down', 'jump'), (t + 3, 'up', 'jump')]
            go = t + r.randint(3, 16); ev += [(go, 'down', 'forward')]
            if r.random() < .4: ev += [(go + 1, 'down', 'sprint'), (go + 12, 'up', 'sprint')]
            end = go + r.randint(18, 26); ev += [(end, 'up', 'forward')]; t = end + r.randint(4, 8)
        ev += [(t + 2, 'grab', 'off')]
        build = [('fill', (-4, 0, -5, 4, 0, 8), 'slime_block'), ('fill', (-4, 1, 1, 4, 1, 3), kinds[seed % len(kinds)])]
        clean = [f'fill {ox - 5} {y + 1} {oz - 6} {ox + 5} {y + 4} {oz + 9} minecraft:air']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def web_climb(seed):
    # 12-26, fuzz find 6542000304: climb scaffolding, a ladder or vines with a cobweb next to it and speed. The client limits climbing to .15 and then the web takes 75%, Grim did it the other way round
    def make(client):
        r = random.Random(47_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        kind = seed % 3
        build = [('fill', (0, 1, 1, 0, 5, 1), ('scaffolding', 'ladder[facing=north]', 'vine[south=true]')[kind])]
        if kind: build = [('fill', (-1, 1, 2, 1, 5, 2), 'stone')] + build
        build += [('fill', (1, 1, 0, 1, 4, 1), 'cobweb')] if r.random() < .5 else [('fill', (-1, 1, 0, -1, 4, 1), 'cobweb'), ('set', (1, 2, 1), 'cobweb')]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5:.2f} 0 0'), (16, 'down', 'forward')]
        t = 20; side = r.choice(('left', 'right'))
        while t < 130:
            n = r.randint(6, 18); k = r.choice((side, side, 'left', 'right', 'jump', 'sprint'))
            ev += [(t, 'down', k), (t + n, 'up', k)]; t += n + r.randint(1, 5)
            if r.random() < .25: ev += [(t, 'flick', f'{r.uniform(-60, 60):.2f} 0')]
        ev += [(t + 1, 'up', 'forward'), (t + 4, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 2} {ox + 3} {y + 7} {oz + 4} minecraft:air']
        return {'build': build, 'effects': [('speed', r.choice((1, 1, 2, 3)))], 'yaw': 0.0, 'ticks': t + 7, 'events': short_way(sorted(ev, key=lambda e: e[0]))}, clean, clean
    return make


def scaf_jump(seed):
    # 12-26, issue 525 (May 2022): jump and place scaffolding under yourself on something that isn't a full block. Nothing holds it there (distance 7), so the client doesn't place it, Grim did and lets
    # them land on the thin plate at its bottom. Mud and stone hold it, there it really gets placed
    def make(client):
        r = random.Random(48_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        kind = ['smooth_stone_slab[type=bottom]', 'white_carpet', 'dirt_path', 'snow[layers=3]', 'stone_brick_stairs[facing=south,half=bottom]', 'mud', 'stone', 'composter', 'end_portal_frame', 'moss_carpet'][seed % 10]
        wipe = f'fill {ox - 3} {y + 2} {oz - 3} {ox + 3} {y + 6} {oz + 3} minecraft:air'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:scaffolding 64'), (2, 'press', 'hotbar 0'), (3, 'rcon', f'tp {p} {ox + 0.5} {y + 2.1} {oz + 0.5} 0 0'),
              (12, 'flick', f'{r.uniform(-40, 40):.1f} {r.uniform(84, 90):.1f}')]
        t = 24
        for n in range(11):
            ev += [(t, 'down', 'jump'), (t + 3, 'up', 'jump')]
            u = t + r.randint(0, 9); k = r.randint(2, 9)
            ev += [(u, 'down', 'use'), (u + k, 'up', 'use')]
            t = max(t + r.randint(17, 23), u + k + 3)
            ev.append((t - 2, 'rcon', wipe))
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'clear {p}', f'fill {ox - 4} {y + 1} {oz - 4} {ox + 4} {y + 7} {oz + 4} minecraft:air', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=24]']
        return {'build': [('fill', (-3, 1, -3, 3, 1, 3), kind)], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def web_hop(seed):
    # 12-26, issue 522 (May 2022): jump with a cobweb over the head and drop out of it, jump in one and get out sideways in the air, sprint jump through a few. Its videos have Simulation in multiples of .00392
    # (one tick of falling in a web) and GroundSpoof
    def make(client):
        r = random.Random(49_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, k = f'AidanFuzz{client}', fuzz.FLOOR_Y, seed % 4
        if k == 0: build = [('set', (0, 3, 0), 'cobweb')] + ([('set', (1, 3, 0), 'cobweb')] if r.random() < .5 else [])
        elif k == 1: build = [('fill', (-1, 4, -1, 1, 4, 1), 'cobweb')] if r.random() < .5 else [('set', (0, 4, 0), 'cobweb')]
        elif k == 2: build = [('fill', (0, 1, 0, 0, r.randint(1, 3), 0), 'cobweb')]
        else: build = [('fill', (-1, h, z, 1, h, z), 'cobweb') for z, h in ((3, r.randint(1, 3)), (7, r.randint(1, 4)), (11, r.randint(2, 4)))]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + (0.5 if k < 3 else -2.5)} 0 0')]
        t = 22
        for n in range(8 if k < 3 else 3):
            if k < 3:
                j = r.choice((2, 3, 12)); ev += [(t, 'down', 'jump'), (t + j, 'up', 'jump')]
                if r.random() < .6 or k == 2:
                    side = r.choice(('left', 'right', 'forward', 'back')); a = t + r.randint(2, 10); b = a + r.randint(2, 14)
                    ev += [(a, 'down', side), (b, 'up', side)]
                t += r.randint(22, 34); ev.append((t - 3, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0'))
            else:
                ev += [(t, 'down', 'forward'), (t + 1, 'down', 'sprint'), (t + r.randint(3, 6), 'down', 'jump')]; e = t + r.randint(40, 60)
                ev += [(e, 'up', 'jump'), (e, 'up', 'sprint'), (e, 'up', 'forward')]; t = e + 12
                ev.append((t - 4, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 2.5} 0 0'))
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 3} {y + 6} {oz + 14} minecraft:air']
        return {'build': build, 'effects': [('speed', 1)] if r.random() < .3 else [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


# 11-17 on the PC, 12-26 in here: the old "false positive" reports that could be put into keys, t<issue>-<what>, most of them after watching the report's video. On 8ec9b7d and a 26.3 client only 522 flagged
OLD_ISSUES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'old_issues.json')))
for _n, _sc in OLD_ISSUES.items():
    BY_NAME[_n] = {'make': plain(_sc), 'expect': 'nothing, issue ' + _n[1:].split('-')[0]}
    for _v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.8'): BY_NAME[f'{_n}-{_v}'] = {'make': plain(_sc), 'version': _v, 'expect': 'the same'}
BY_NAME.update({f'web-hop-{k}-{v}': {'make': web_hop(k), 'version': v, 'expect': 'nothing, issue 522'} for v in ('1.8.9', '1.14.4') for k in range(24)})
def shulker_roof(seed):
    # 12-26, issue 2431: a shulker box next to a chest, a roof two blocks above them, stand on both and open the shulker. The lid pushes them up against the roof, Phase flags on and on. Seeds with a higher
    # roof are the control
    def make(client):
        import math
        r = random.Random(50_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        px, roof = (1.0, .8, 1.15, .5)[seed % 4], 4 if seed % 8 < 6 else 5
        build = [('set', (0, 1, 0), 'shulker_box'), ('set', (1, 1, 0), 'chest'), ('fill', (-2, roof, -2, 3, roof, 2), 'stone')]
        aim = min(px - .2, .75); yaw, pitch = 90.0, math.degrees(math.atan2(1.62, px - aim))
        ev = [(1, 'grab', 'on'), (3, 'rcon', f'tp {p} {ox + px} {y + 2} {oz + 0.5} 90 0'), (14, 'flick', f'{yaw:.1f} {pitch:.1f}')]
        t = 26
        for n in range(5):
            w = r.randint(12, 34); ev += [(t, 'press', 'use'), (t + w, 'close', '')]; t += w + r.randint(14, 28)
        ev += [(t, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 4} {y + 6} {oz + 3} minecraft:air']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def boat_exit(seed):
    # 12-26, boat-water-0 of the PR tables: out of a boat in deep water with jump held. The first tick out isn't checked, and Grim only leaves room for falling in it, not for the .04 a tick of swimming up.
    # Out by tapping sneak, by the server and by the boat getting destroyed, the keys go down somewhere around it
    def make(client):
        r = random.Random(51_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'exit{client}'
        ev = [(1, 'grab', 'on')]
        t = 4
        for n in range(4):
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 2} {oz - 3.5} 0 0'), (t + 2, 'rcon', f'summon minecraft:oak_boat {ox + 0.5} {y + 2} {oz + 2.5} {{Tags:["{tag}"]}}'),
                   (t + 10, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
            a = t + 16; e = a + r.randint(8, 24)
            for key in r.sample(['forward', 'left', 'right', 'back'], 2): b = r.randint(a, e + 4); ev += [(b, 'down', key), (b + r.randint(4, 20), 'up', key)]
            j = e + r.randint(-5, 4); ev += [(j, 'down', 'jump'), (j + r.randint(8, 24), 'up', 'jump')]
            way = (seed + n) % 3
            if way == 0: ev += [(e, 'down', 'sneak'), (e + r.randint(1, 4), 'up', 'sneak')]
            elif way == 1: ev.append((e, 'rcon', f'ride {p} dismount'))
            else: ev.append((e, 'rcon', f'kill @e[tag={tag}]'))
            t = e + 34; ev.append((t - 2, 'rcon', f'kill @e[tag={tag}]'))
        ev += [(t + 2, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'fill {ox - 10} {y - 2} {oz - 10} {ox + 10} {y + 1} {oz + 10} minecraft:stone']
        build = [('fill', (-10, -2, -10, 10, 1, 10), 'stone'), ('fill', (-9, -1, -1, 9, 1, 9), 'water')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean[:1], clean[:1]
    return make


def slime_rows(seed):
    # 12-26, t974 on 1.21.1: rows of slime in the floor with something a bit higher between them, there and back walking, sprinting and jumping. slime-step only has blocks that lie on slime, and missed a mistake
    # in the first fix because of that
    def make(client):
        r = random.Random(52_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        kinds = ['smooth_stone_slab[type=bottom]', 'white_carpet', 'snow[layers=2]', 'snow[layers=3]', 'stone_stairs[facing=south,half=bottom]', 'repeater', 'dirt_path', 'oak_trapdoor[half=bottom,open=false]']
        build, z = [], 1
        while z < 9:
            a = r.randint(1, 2); build.append(('fill', (-3, 0, z, 3, 0, z + a - 1), 'slime_block')); z += a
            if r.random() < .85: b = r.randint(1, 2); build.append(('fill', (-3, 1, z, 3, 1, z + b - 1), kinds[seed % 8] if r.random() < .7 else r.choice(kinds))); z += b
            else: z += 1
        ev = [(1, 'grab', 'on')]
        t = 14
        for n in range(5):
            ev += [(t, 'flick', f'{(0 if n % 2 == 0 else 180) + r.uniform(-12, 12):.2f} 0')]
            go = t + 3; run = r.random() < .6; end = go + (r.randint(34, 46) if run else r.randint(46, 60))
            ev += [(go, 'down', 'forward'), (end, 'up', 'forward')]
            if run: ev += [(go, 'down', 'sprint'), (end, 'up', 'sprint')]
            for k in range(r.choice((0, 0, 1, 3))): j = r.randint(go + 3, end - 6); ev += [(j, 'down', 'jump'), (j + r.randint(1, 3), 'up', 'jump')]
            t = end + r.randint(4, 9)
        ev += [(t + 1, 'grab', 'off')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': short_way(sorted(ev, key=lambda e: e[0]))}, [], []
    return make


def shulker_old(seed):
    # issue 2431 again for older clients, the driver can't close a screen there: the server takes the shulker box away, that closes it, and puts a new one
    def make(client):
        import math
        r = random.Random(53_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        px, roof = (1.0, .8, 1.15, .5)[seed % 4], 4 if seed % 8 < 6 else 5
        aim = min(px - .2, .75); pitch = math.degrees(math.atan2(1.62, px - aim))
        ev = [(1, 'grab', 'on')]
        t = 4
        for n in range(4):
            w = r.randint(14, 34)
            ev += [(t, 'rcon', f'setblock {ox} {y + 1} {oz} minecraft:shulker_box'), (t + 2, 'rcon', f'tp {p} {ox + px} {y + 2} {oz + 0.5} 90 0'), (t + 10, 'flick', f'90.0 {pitch:.1f}'),
                   (t + 18, 'press', 'use'), (t + 18 + w, 'rcon', f'setblock {ox} {y + 1} {oz} minecraft:air')]
            t += 18 + w + r.randint(8, 16)
        ev += [(t, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 4} {y + 6} {oz + 3} minecraft:air']
        return {'build': [('set', (1, 1, 0), 'chest'), ('fill', (-2, roof, -2, 3, roof, 2), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def scaf_use(seed):
    # 12-26, the other half of issue 525: scaffolding that does get placed. Out over a row that gets placed on the way (the 7th one falls), up and down through it, next to it on the ground and against a wall
    def make(client):
        r = random.Random(54_226_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        h = 1 + seed % 4
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:scaffolding 64'), (2, 'press', 'hotbar 0'), (3, 'rcon', f'tp {p} {ox + 0.5} {y + 1 + h} {oz + 0.5} 0 0')]
        t, yaw = 14, r.choice((0, 90, 180, 270))
        for n in range(6):
            ev.append((t, 'flick', f'{yaw + r.uniform(-10, 10):.1f} {r.uniform(58, 80):.1f}'))
            a = t + 4; way = 'out' if n == 0 else r.choice(('out', 'out', 'up', 'down', 'back'))
            if way == 'out':
                e = a + r.randint(16, 38)
                ev += [(a, 'down', 'use'), (a + r.randint(2, 9), 'down', 'forward'), (e, 'up', 'forward'), (e + r.randint(0, 3), 'up', 'use')]
                if r.random() < .4: j = r.randint(a + 8, e - 5); ev += [(j, 'down', 'jump'), (j + r.randint(1, 4), 'up', 'jump')]
                yaw += r.choice((0, 90, 180, 270))
            elif way == 'back':
                e = a + r.randint(8, 20); ev += [(a, 'down', 'back'), (e, 'up', 'back')]
            else:
                e = a + r.randint(8, 22); ev += [(a, 'down', 'jump' if way == 'up' else 'sneak'), (e, 'up', 'jump' if way == 'up' else 'sneak')]
                if r.random() < .5: ev += [(a + 3, 'down', 'use'), (e - 1, 'up', 'use')]
            t = e + r.randint(5, 9)
        ev += [(t, 'grab', 'off')]
        clean = [f'clear {p}', f'fill {ox - 11} {y + 1} {oz - 11} {ox + 11} {y + 9} {oz + 11} minecraft:air', f'kill @e[type=minecraft:item,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]', f'kill @e[type=minecraft:falling_block,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]']
        return {'build': [('fill', (0, 1, 0, 0, h, 0), 'scaffolding[distance=0,bottom=false]'), ('fill', (4, 1, -1, 4, 2, 1), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': short_way(sorted(ev, key=lambda e: e[0]))}, clean, clean
    return make


BY_NAME.update({f'scaf-use-{k}-1.14.4': {'make': scaf_use(k), 'version': '1.14.4', 'expect': 'nothing, issue 525'} for k in range(24)})
for _n, _f in (('scaf-use', scaf_use), ('shulker-old', shulker_old), ('slime-rows', slime_rows), ('boat-exit', boat_exit), ('shulker-roof', shulker_roof), ('web-hop', web_hop), ('scaf-jump', scaf_jump), ('slime-step', slime_step), ('web-climb', web_climb), ('tower', tower), ('exact-corner', exact_corner), ('doorway', doorway), ('edge-jump', edge_jump), ('edge-tp', edge_tp), ('fast-bridge', lambda k: speed_bridge(k, 'fast-bridge', (2, 3, 4)))):
    BY_NAME.update({f'{_n}-{k}': {'make': _f(k), 'expect': 'nothing: an honest player at an edge'} for k in range(48)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(48)})
BY_NAME.update({f'{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'nothing, slime under their middle bounces them up to 1.19.4'} for _n, _f in (('slime-rows', slime_rows), ('slime-step', slime_step)) for v in ('1.8.9', '1.14.4') for k in range(24)})


def click_both(seed, gamemode='survival'):
    # issue 2989 (2026-10-30, vanilla 26.2): left and right click in the same tick on a thin block with a full block behind it. The client
    # breaks it at once and then uses the block it was still looking at, the server hears "break", then "place against it"
    import math

    def make(client):
        r = random.Random(13_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        thin = ['leaf_litter[segment_amount=4]', 'pink_petals[flower_amount=4]', 'short_grass', 'fern'][seed % 4]
        stair = gamemode == 'creative' and seed >= 8            # the block in the report, its low step towards the player
        if stair:
            thin = ['oak_stairs[facing=south]', 'stone_brick_stairs[facing=south]'][seed % 2]
        dist = r.choice([2, 2, 3])                              # blocks between the player and the thin block
        build = [('fill', (-1, 1, dist, 1, 1, dist + 1), 'grass_block'), ('fill', (-1, 2, dist + 1, 1, 2, dist + 1), 'stone')]
        put = f'setblock {ox} {y + 2} {oz + dist} minecraft:{thin}'
        ev = [(1, 'grab', 'on'), (1, 'rcon', f'gamemode {gamemode} {p}'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:cobblestone 64'), (2, 'press', 'hotbar 0')]
        t = 20
        while t < 200:
            side, depth = r.uniform(-.3, .3), r.uniform(.15, .45 if stair else .85)
            dz, dy = dist - .5 + depth, 1.62 - (1.0 + (.5 if stair else .0625 if seed % 4 < 2 else r.uniform(.1, .6)))
            yaw, pitch = math.degrees(math.atan2(-side, dz)), math.degrees(math.atan2(dy, math.hypot(side, dz)))
            ev += [(t, 'rcon', f'setblock {ox} {y + 2} {oz + dist} minecraft:air'), (t + 2, 'rcon', put), (t + 4, 'flick', f'{yaw:.3f} {pitch:.3f}'),
                   (t + 9, 'lclick', ''), (t + 9, 'down', 'use'), (t + 10, 'up', 'use')]
            t += r.randint(16, 22)
        ev += [(t, 'grab', 'off')]
        clean = [f'clear {p}', f'gamemode survival {p}', f'fill {ox - 2} {y + 1} {oz - 2} {ox + 2} {y + 4} {oz + 6} minecraft:air',
                 f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 2, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'click-both-{k}': {'make': click_both(k), 'expect': 'nothing, once issue 2989 is fixed'} for k in range(16)})
BY_NAME.update({f'click-both-c{k}': {'make': click_both(k, 'creative'), 'expect': 'the same in creative'} for k in range(16)})
BY_NAME.update({f'click-both-{k}-{v}': {'make': click_both(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.21.1', '1.21.8') for k in range(16) if k % 4 > 1})


def click_swap(seed):
    # 12-24, the review bot on the PositionPlace fix: a creative player breaks a full block, puts something flat in its place with the same click
    # and clicks that right after. The full block is still in the memory of broken blocks then, but it's the flat one they click
    import math

    def make(client):
        r = random.Random(16_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        flat = ['white_carpet', 'moss_carpet', 'leaf_litter'][seed % 3]
        dist = r.choice([2, 2, 3])
        build = [('fill', (-1, 1, dist, 1, 1, dist + 1), 'grass_block'), ('fill', (-1, 2, dist + 1, 1, 2, dist + 1), 'stone')]
        ev = [(1, 'grab', 'on'), (1, 'rcon', f'gamemode creative {p}'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{flat} 64'), (2, 'press', 'hotbar 0')]
        t = 20
        while t < 200:
            side, depth = r.uniform(-.3, .3), r.uniform(.3, .85)
            dz, dy = dist - .5 + depth, 1.62 - 1.0625
            yaw, pitch = math.degrees(math.atan2(-side, dz)), math.degrees(math.atan2(dy, math.hypot(side, dz)))
            ev += [(t, 'rcon', f'fill {ox - 1} {y + 2} {oz + dist} {ox + 1} {y + 3} {oz + dist} minecraft:air'), (t + 2, 'rcon', f'setblock {ox} {y + 2} {oz + dist} minecraft:stone'),
                   (t + 4, 'flick', f'{yaw:.3f} {pitch:.3f}'), (t + 9, 'lclick', ''), (t + 9, 'press', 'use'), (t + 10 + r.choice([0, 0, 1]), 'press', 'use')]
            t += r.randint(18, 24)
        ev += [(t, 'grab', 'off')]
        clean = [f'clear {p}', f'gamemode survival {p}', f'fill {ox - 2} {y + 1} {oz - 2} {ox + 2} {y + 4} {oz + 6} minecraft:air',
                 f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 2, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'click-swap-{k}': {'make': click_swap(k), 'expect': 'nothing'} for k in range(12)})


def fall_edge(seed):
    # 12-24: Entity.move of 1.21.4 only counts a fall when !isControlledByClient, and for players that is always true. So its fall distance stays 0
    # and a sneaking player who lands is held at an edge, however far they fell. Walk off a ledge, sneak in the air, land close to an edge
    def make(client):
        r = random.Random(14_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        drop, gap = r.choice([1, 2, 2, 3]), r.choice([0, 0, 1])
        top = y + 1 + drop + 1                                  # feet on the upper ledge, the lower strip is drop blocks under it
        build = [('fill', (-1, 1 + drop, -6, 1, 1 + drop, 0), 'stone')] + [('fill', (-2, 1, 1 + gap + 2 * k, 2, 1, 1 + gap + 2 * k), r.choice(['stone', 'soul_sand', 'oak_planks'])) for k in range(3)]
        ev = []
        for t in range(6, 230, 44):
            z = r.uniform(-1.6, -.4)
            keys = ['forward'] + (['sprint'] if r.random() < .4 else [])
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {top} {oz + z:.3f} 0 0')] + [(t + 6, 'down', k) for k in keys]
            ev += [(t + r.randint(9, 16), 'down', 'sneak'), (t + r.randint(30, 38), 'up', 'sneak')] + [(t + 40, 'up', k) for k in keys]
        fly = [f'fill {ox - 3} {y + 1} {oz - 7} {ox + 3} {y + 6} {oz + 8} minecraft:air']
        return {'build': build, 'effects': [['speed', r.randint(0, 3)]] if r.random() < .4 else [], 'yaw': 0.0, 'ticks': 232, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


def fall_snow(seed):
    # The same fall distance: powder snow carries a player who fell more than 2.5 blocks. 1.21.4 never thinks it did
    def make(client):
        r = random.Random(15_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        boots = 'minecraft:leather_boots' if seed % 3 == 0 else 'minecraft:air'
        ev = [(2, 'rcon', f'item replace entity {p} armor.feet with {boots}')]
        for t in range(6, 230, 56):
            ev += [(t, 'rcon', f'tp {p} {ox + r.uniform(-.5, 1.5):.3f} {y + 3 + r.uniform(2.0, 5.5):.3f} {oz + r.uniform(-.5, 1.5):.3f} 0 0')]
            if r.random() < .6:
                ev += [(t + r.randint(2, 20), 'down', 'forward'), (t + r.randint(26, 40), 'up', 'forward')]
            if r.random() < .4:
                ev += [(t + 34, 'down', 'jump'), (t + 40, 'up', 'jump')]
        ev += [(231, 'rcon', f'item replace entity {p} armor.feet with minecraft:air')]
        fly = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 3} {y + 9} {oz + 3} minecraft:air']
        return {'build': [('fill', (-2, 1, -2, 2, 2, 2), 'powder_snow')], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


for _n, _f in (('fall-edge', fall_edge), ('fall-snow', fall_snow)):
    BY_NAME.update({f'{_n}-{k}': {'make': _f(k), 'expect': 'nothing'} for k in range(24)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'nothing, once 1.21.4 stops counting its fall'} for v in ('1.21.1', '1.21.4', '1.21.8') for k in range(24)})


def snow_climb(seed):
    # 12-24: leather boots in a heap of powder snow. Climb it with jump, walk off, sink in with sneak, climb out again. While the client counts as
    # "was in powder snow" a held jump pushes it up by 0.2, and since 1.21.9 that goes by the path of the last tick
    def make(client):
        r = random.Random(17_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        h = [r.randint(1, 3) for _ in range(5)]
        build = [('fill', (-1, 1, z - 2, 1, h[z], z - 2), 'powder_snow') for z in range(5)]
        ev = [(1, 'rcon', f'item replace entity {p} armor.feet with minecraft:leather_boots'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0')]
        t = 10
        while t < 210:
            n = r.randint(12, 34)
            ks = r.choice([['forward', 'jump'], ['forward', 'jump'], ['back', 'jump'], ['jump'], ['sneak'], ['forward', 'sneak'], ['forward'], ['back']])
            for k in ks:
                a = t + r.randint(0, 3); ev += [(a, 'down', k), (max(a + 1, min(t + n - r.randint(0, 4), 222)), 'up', k)]
            t += n
        # off the snow first, without the boots they would fall in the moment the server takes them
        ev += [(225, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 4.5} 0 0'), (231, 'rcon', f'item replace entity {p} armor.feet with minecraft:air')]
        fly = [f'fill {ox - 3} {y + 1} {oz - 5} {ox + 3} {y + 6} {oz + 5} minecraft:air']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'snow-climb-{k}': {'make': snow_climb(k), 'expect': 'nothing'} for k in range(24)})
BY_NAME.update({f'snow-climb-{k}-{v}': {'make': snow_climb(k), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(24)})
BY_NAME.update({f'fall-snow-{k}-1.18.1': {'make': fall_snow(k), 'version': '1.18.1', 'expect': 'nothing'} for k in range(24)})


def snow_sink(seed, gap=1e-5):
    # 12-24: sinking through powder snow. The client slows whoever touches any of it with powder snow at the feet. On the tick the feet are a hair under
    # a block edge only the block above gets touched, the box is 1.0E-5 smaller for that (.001 up to 1.19.3). Start so high that a tick ends right there
    def make(client):
        r = random.Random(19_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        step = 1.5 * 0.08 * 0.9800000190734863                 # one tick in powder snow, it starts from zero every time
        ev = []
        for t in range(6, 230, 56):
            # not deeper than .45 of the gap, or it stops .0001 to .0003 over the floor at the end (hair_land, a different bug)
            start = y + r.choice((3, 4)) + r.randint(2, 7) * step - gap * r.uniform(.2, .45)
            ev += [(t, 'rcon', f'tp {p} {ox + r.uniform(.2, .8):.3f} {start:.9f} {oz + r.uniform(.2, .8):.3f} 0 0')]
            if r.random() < .3:
                ev += [(t + r.randint(2, 6), 'down', 'forward'), (t + r.randint(20, 40), 'up', 'forward')]
        fly = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 3} {y + 9} {oz + 3} minecraft:air']
        return {'build': [('fill', (-2, 1, -2, 2, 4, 2), 'powder_snow')], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'snow-sink-{k}': {'make': snow_sink(k), 'expect': 'nothing'} for k in range(12)})
BY_NAME.update({f'snow-sink-{k}-{v}': {'make': snow_sink(k, .001 if v == '1.18.1' else 1e-5), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(12)})


def hair_land(seed, snow=False):
    # 12-24: land with a tick ending a hair over the floor. The client drops a movement shorter than sqrt(1.0E-7) = .000316 but still collides, so it
    # stays up there and says it is on the ground. Over .0001 our closest prediction is the one that never touched the floor and GroundSpoof flags
    def make(client):
        r = random.Random(21_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        hairs = (.00015, .0002, .00025, .0003) if seed % 4 else (.00005, .0004, .002, .02)      # every fourth one is outside of it, those have to be clean anyway
        ev = []
        for t, hair in zip((6, 62, 118, 174), hairs):
            if snow: drop = r.randint(5, 15) * 1.5 * 0.08 * 0.9800000190734863
            else:
                drop = v = 0.0
                for _ in range(r.randint(6, 13)): v = (v - 0.08) * 0.9800000190734863; drop -= v
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 1 + drop + hair:.9f} {oz + 0.5} 0 0')]
            if r.random() < .5:                                 # walk off afterwards, or just stand until the next position is due
                ev += [(t + 34, 'down', 'forward'), (t + 46, 'up', 'forward')]
        fly = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 3} {y + 9} {oz + 3} minecraft:air']
        return {'build': [('fill', (-1, 1, -1, 1, 2, 1), 'powder_snow')] if snow else [], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


for _n, _s in (('hair-land', False), ('hair-snow', True)):
    BY_NAME.update({f'{_n}-{k}': {'make': hair_land(k, _s), 'expect': 'nothing'} for k in range(12)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': hair_land(k, _s), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(12)})


def snow_walk(seed):
    # 12-24, the video in issue 455: walk into powder snow, freeze for a while, walk back out and around next to it. Clients up to 1.21.4 slow themselves
    # down by their frozen ticks, those go up by one per tick in there and down by two outside
    def make(client):
        r = random.Random(20_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        h = 1 + seed % 2
        ev = [(2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.2} 0 0'), (6, 'down', 'forward')]
        t = 6 + r.randint(16, 34)                              # somewhere in the snow
        ev += [(t, 'up', 'forward')]
        while t < 205:
            t += r.choice((3, 12, 30, 55))                     # stand and freeze or thaw
            ks = r.choice((['forward'], ['back'], ['left'], ['right'], ['forward', 'sprint'], ['forward', 'jump'], ['back', 'jump'], ['forward', 'left'], ['forward', 'sneak']))
            n = r.randint(8, 40)
            if t + n > 226: break
            ev += [(t, 'down', k) for k in ks] + [(t + n, 'up', k) for k in ks]
            t += n
        fly = [f'fill {ox - 3} {y + 1} {oz - 5} {ox + 3} {y + 6} {oz + 5} minecraft:air']
        return {'build': [('fill', (-1, 1, -1, 1, h, 1), 'powder_snow')], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'snow-walk-{k}': {'make': snow_walk(k), 'expect': 'nothing'} for k in range(24)})
BY_NAME.update({f'snow-walk-{k}-{v}': {'make': snow_walk(k), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(24)})


def snow_frost(seed):
    # 12-24, issue 2853: sprint-jump while frozen. Freeze in one layer of powder snow, then sprint and jump out of it and keep going while it thaws
    def make(client):
        r = random.Random(22_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev, t = [], 4
        for freeze in (r.randint(60, 110), r.randint(25, 40)):
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0')]
            t += 3 + freeze; n = r.randint(38, 52)
            ks = ['forward', 'sprint'] + (['jump'] if r.random() < .8 else []) + ([r.choice(('left', 'right'))] if r.random() < .3 else [])
            ev += [(t, 'down', k) for k in ks] + [(min(t + n, 230), 'up', k) for k in ks]
            t += n + 4
        fly = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 3} {y + 6} {oz + 3} minecraft:air']
        return {'build': [('fill', (-1, 1, -1, 1, 1, 1), 'powder_snow')], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'snow-frost-{k}': {'make': snow_frost(k), 'expect': 'nothing'} for k in range(12)})
BY_NAME.update({f'snow-frost-{k}-{v}': {'make': snow_frost(k), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(12)})


def camel_sit(seed):
    # 12-24, issue 2427: get on a sitting camel and press forward, it gets up by itself on the client (52 ticks). Until it stands it neither moves nor dashes.
    # Then walk, dash (hold jump and let go) and sprint. seed % 4: 0 as reported, 1 tries to dash while it gets up, 2 walks sideways first, 3 a camel that stands.
    # Needs the runway: older clients stand on a small platform, and a dash with over 55 ticks in the air starts the cooldown again when it lands (Grim misses that)
    def make(client):
        r = random.Random(23_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'camel{client}', seed % 4
        pose = '' if kind == 3 else 'LastPoseTick:-1L,'
        what = 'camel_husk' if seed >= 8 else 'camel'
        ev = [(1, 'rcon', f'kill @e[tag={tag}]'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'),
              (4, 'rcon', f'summon minecraft:{what} {ox + 0.5} {y + 1} {oz + 0.5} {{{pose}Tame:1b,Invulnerable:1b,Silent:1b,equipment:{{saddle:{{id:"minecraft:saddle",count:1}}}},Tags:["{tag}"]}}'),
              (12, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        ev += [(18, 'flick', '0.0 0.0'), (22, 'flick', '0.0 0.0')]          # 1.21.11 looks where the camel looks after mounting, up to 35 degrees off the runway
        go = 24 + r.randint(0, 8)
        if kind == 2: ev += [(go, 'down', 'left'), (go + 14, 'up', 'left')]; go += 18
        ev += [(go, 'down', 'forward')]
        if kind == 1: ev += [(go + 10, 'down', 'jump'), (go + 10 + r.randint(8, 24), 'up', 'jump')]
        dash = go + (10 if kind == 3 else 62) + r.randint(0, 12)
        ev += [(dash, 'down', 'jump'), (dash + r.randint(6, 22), 'up', 'jump')]
        run = dash + 28 + r.randint(0, 20)
        ev += [(run, 'down', 'sprint'), (min(run + 70, 222), 'up', 'sprint'), (222, 'up', 'forward')]
        ev += [(226, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'), (228, 'rcon', f'kill @e[tag={tag}]')]
        ev += [(20, 'rcon', f'execute if block {ox} {y} {oz + z} minecraft:smooth_stone run say RUNWAY c{client} {z}') for z in (5, 20, 40, 58)]
        fly = [f'kill @e[tag={tag}]']
        return {'build': [('fill', (-3, 0, -6, 3, 0, 58), 'smooth_stone')], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'camel-sit-{k}': {'make': camel_sit(k), 'expect': 'nothing once Grim knows that camels sit (2427)'} for k in range(12)})
BY_NAME.update({f'camel-sit-{k}-{v}': {'make': camel_sit(k), 'version': v, 'expect': 'nothing once Grim knows that camels sit (2427)'} for v in ('1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(12)})


def boat_snow(seed):
    # 12-24: a boat on a slab or a block, the floor under it goes away and it falls into powder snow. Its block effects run twice per tick, so whoever
    # counts the fall in there counts it double: under 2.5 blocks it has to sink in, over that it lands on the snow
    def make(client):
        r = random.Random(18_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'bsnow{client}'
        ev = [(1, 'rcon', f'kill @e[tag={tag}]')]
        for n, t in enumerate((4, 80, 156)):
            high = ((1.5, 2.0), (2.0, 1.5), (1.5, 3.5), (2.0, 3.0), (3.0, 1.5), (3.5, 2.0), (4.0, 2.0), (2.0, 4.0))[(seed + n) % 8][n % 2]
            top = y + 3 + high; b = int(top // 1) - (0 if top % 1 else 1)     # the block the boat stands on, a slab for the halves
            at = f'{ox - 1} {b} {oz - 1} {ox + 1} {b} {oz + 1}'
            ev += [(t, 'rcon', f'fill {at} minecraft:{"smooth_stone_slab" if top % 1 else "glass"}'),
                   (t + 1, 'rcon', f'tp {p} {ox - 0.6} {top} {oz - 0.6} 0 0'),
                   (t + 3, 'rcon', f'summon minecraft:oak_boat {ox + 0.5} {top} {oz + 0.5} {{Tags:["{tag}"]}}'),
                   (t + 8, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'),
                   (t + 24, 'rcon', f'fill {at} minecraft:air'),
                   # a tp takes them out as well. /ride dismount flags on 2.0 by itself (dismount-minecart)
                   (t + 66, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 4.5} 0 0'), (t + 68, 'rcon', f'kill @e[tag={tag}]')]
            if r.random() < .5:
                k = r.choice(('forward', 'left', 'right')); ev += [(t + r.randint(26, 34), 'down', k), (t + r.randint(40, 58), 'up', k)]
        fly = [f'fill {ox - 3} {y + 1} {oz - 3} {ox + 3} {y + 9} {oz + 3} minecraft:air', f'kill @e[tag={tag}]']
        return {'build': [('fill', (-2, 1, -2, 2, 2, 2), 'powder_snow')], 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'boat-snow-{k}': {'make': boat_snow(k), 'expect': 'nothing'} for k in range(16)})
BY_NAME.update({f'boat-snow-{k}-{v}': {'make': boat_snow(k), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(16)})


def boat_brush(seed):
    # 12-25, from the review of 3134: powder snow holds a boat as soon as any part of it touches, a player needs the feet in it. Drive along and through rows,
    # single blocks and heaps of it, so most of the time a side or a corner touches while the block under the middle is something else
    def make(client):
        r = random.Random(27_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'bb{client}'
        kind, floor = seed % 4, ('stone', 'packed_ice')[seed // 4 % 2]
        build = [('fill', (-8, 1, -8, 8, 2, 8), 'glass'), ('fill', (-7, 1, -7, 7, 2, 7), 'air'), ('fill', (-7, 0, -7, 7, 0, 7), floor)]
        if kind == 0:                                              # a lane between two rows, it drifts into them
            build += [('fill', (-2, 1, -7, -2, r.randint(1, 2), 7), 'powder_snow'), ('fill', (2, 1, -7, 2, r.randint(1, 2), 7), 'powder_snow')]
        elif kind == 1:                                            # every second row, no way past without touching two of them
            build += [('fill', (-7, 1, z, 7, 1, z), 'powder_snow') for z in (-6, -4, -2, 2, 4, 6)]
        elif kind == 2:                                            # single blocks everywhere
            build += [('set', (x, 1, z), 'powder_snow') for x in range(-6, 7, 2) for z in range(-6, 7, 2) if (x, z) != (0, 0) and r.random() < .7]
        else:                                                      # a trench of it on both sides, it slides in from the edge and sinks
            build += [('fill', (-7, -1, 2, 7, 0, 6), 'powder_snow'), ('fill', (-7, -1, -6, 7, 0, -2), 'powder_snow'), ('fill', (-7, -2, -7, 7, -2, 7), 'stone')]
        ev = [(1, 'rcon', f'kill @e[tag={tag}]'), (2, 'rcon', f'tp {p} {ox - 0.6} {y + 1} {oz - 0.3} 0 0'),
              (4, 'rcon', f'summon minecraft:oak_boat {ox + 0.5} {y + 1} {oz + 0.5} {{Tags:["{tag}"]}}'), (12, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
        steer(r, ev, 24, 300)
        # a tp takes them out, getting off by itself flags on 2.0
        ev += [(308, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0'), (310, 'rcon', f'kill @e[tag={tag}]')]
        fly = [f'kill @e[tag={tag}]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 316, 'events': sorted(ev, key=lambda e: e[0])}, fly, fly
    return make


BY_NAME.update({f'boat-brush-{k}': {'make': boat_brush(k), 'expect': 'nothing'} for k in range(24)})
BY_NAME.update({f'boat-brush-{k}-{v}': {'make': boat_brush(k), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


# Random play on an older client: play-<seed>-<version>, the seeds the standard set does not use
BY_NAME.update({f'play-{s}-{v}': {'make': lambda client, s=s: (fuzz.scenario(s), [], []), 'version': v, 'expect': 'nothing'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for s in range(8_000_000, 8_000_096)})


def tp_dig(kind, off, walk=False):
    # 12-24: since 26.3 the client stops digging the moment it gets teleported, before it handles any keys, so the cancel is in one tick
    # with whatever they press. Hold attack on the ground, get nudged every 14 ticks and press something `off` ticks later.
    # walk: sneak forward and get put back to the start instead, servers without the tick end only get checked while the player moves
    def make(client):
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'tpdig{client}'
        held = {'place': 'stone', 'use': 'stick'}.get(kind, 'stick')
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:{held} 64') for h in range(9)]
        ev += [(3, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0')]
        if kind in ('mob', 'hit'):                              # right in front, out of the way of the block they dig
            ev += [(4, 'rcon', f'summon minecraft:pig {ox + 0.5} {y + 1} {oz + 2.6} {{NoAI:1b,Invulnerable:1b,Silent:1b,Tags:["{tag}"]}}')]
        # a real press is a click and a held button. Only holding it goes on with the last block and never sends a start
        ev += [(10 + i, 'flick', f'0 {12 * (i + 1)}') for i in range(6)] + [(24, 'down', 'attack'), (24, 'lclick', '')]
        if kind in ('place', 'use', 'mob'):
            ev += [(26, 'down', 'use')]                         # nothing happens as long as they dig
        if walk:
            ev += [(20, 'down', 'sneak'), (22, 'down', 'forward'), (222, 'up', 'forward'), (222, 'up', 'sneak')]
        for t in range(36, 220, 14):
            nudge = f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 72' if walk else f'execute at {p} run tp {p} ~{"" if t // 14 % 2 else "-"}0.05 ~ ~'
            ev += [(t - 6, 'up', 'attack'), (t - 5, 'down', 'attack'), (t - 5, 'lclick', ''), (t, 'rcon', nudge)]
            if kind in ('drop', 'swap'):
                ev += [(t + off, 'press', kind)]
            if kind in ('mob', 'hit'):                          # a quick look up at the pig and back down
                ev += [(t + off, 'flick', '0 25'), (t + off + 1, 'flick', '0 72')]
            if kind == 'hit':
                ev += [(t + off, 'lclick', '')]
        ev += [(222, 'up', 'use'), (222, 'up', 'attack'), (224, 'grab', 'off')]
        clean = [f'clear {p}', f'kill @e[tag={tag}]', f'fill {ox - 9} {y + 1} {oz - 9} {ox + 9} {y + 6} {oz + 9} minecraft:air',
                 f'fill {ox - 9} {y} {oz - 9} {ox + 9} {y} {oz + 9} minecraft:grass_block',
                 f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=14,dz=30]']
        floor = [('fill', (-3, 0, -3, 3, 0, 4), 'obsidian')]    # takes minutes to dig, so they're always digging
        return {'build': floor, 'effects': [], 'yaw': 0.0, 'ticks': 226, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'tp-dig-{k}-{o}': {'make': tp_dig(k, o), 'expect': 'nothing: plain key presses'} for k in ('place', 'use', 'drop', 'swap', 'mob', 'hit') for o in range(6)})
BY_NAME.update({f'tp-walk-{k}-{o}': {'make': tp_dig(k, o, True), 'expect': 'nothing: plain key presses'} for k in ('place', 'use', 'drop', 'swap', 'mob', 'hit') for o in range(6)})
BY_NAME.update({f'tp-dig-{k}-{o}-{v}': {'make': tp_dig(k, o), 'version': v, 'expect': 'nothing: plain key presses'} for v in ('1.21.4', '1.21.8') for k in ('place', 'use', 'drop', 'swap', 'mob', 'hit') for o in range(6)})


def crowd_wall(seed):
    # 12-24: a start with room in it gets stretched to where the player ended, so a wall they hit right there is missed and the speed
    # kept. Mobs that push give that room. Walk around in a narrow corridor with pigs in it, some of them gone again at random
    # so the room ends too. Plain key presses, no sneaking at edges
    def make(client):
        r = random.Random(3_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'crowd{client}'
        w = 1 + seed % 3                                        # how wide the corridor is, 1 leaves .2 on both sides
        wall = r.choice(['glass', 'stone', 'oak_fence', 'glass_pane'])
        build = [('fill', (-1, 1, -5, -1, 2, 5), wall), ('fill', (w, 1, -5, w, 2, 5), wall),
                 ('fill', (-1, 1, -6, w, 2, -6), 'stone'), ('fill', (-1, 1, 6, w, 2, 6), 'stone')]
        ev = [(3, 'rcon', f'tp {p} {ox + w / 2:.2f} {y + 1} {oz + 0.5} 0 0')]
        mobs = lambda t, n: [(t, 'rcon', f'summon minecraft:pig {ox + w / 2:.2f} {y + 1} {oz + r.uniform(-1.5, 2.5):.2f} {{Tags:["{tag}"],Silent:1b}}') for _ in range(n)]
        ev += mobs(10, r.randint(2, 6))
        held, until, yaw, wy, move, fuss = set(), {}, 0.0, r.uniform(-180, 180), 14, r.randint(40, 70)
        for t in range(14, 230):
            for k, at in list(until.items()):
                if t >= at:
                    ev.append((t, 'up', k))
                    del until[k]
            if t >= move:
                want = {k for k, c in (('forward', .6), ('back', .15), ('left', .3), ('right', .3), ('sprint', .3)) if r.random() < c}
                ev += [(t, 'up', k) for k in sorted(held - want)] + [(t, 'down', k) for k in sorted(want - held)]
                held, move = want, t + r.randint(3, 20)
            if 'jump' not in until and r.random() < .02:
                ev.append((t, 'down', 'jump'))
                until['jump'] = t + r.randint(1, 3)
            if r.random() < .06:
                wy = yaw + r.uniform(-150, 150)
            yaw += max(-14.0, min(14.0, wy - yaw))
            ev.append((t, 'flick', f'{yaw:.4f} 20'))
            if t >= fuss:                                       # one or all of them gone, some come back
                ev.append((t, 'rcon', f'kill @e[tag={tag}' + (',limit=1]' if r.random() < .5 else ']')))
                if r.random() < .7:
                    ev += mobs(min(228, t + r.randint(3, 15)), r.randint(1, 5))
                fuss = t + r.randint(15, 45)
        ev += [(232, 'up', k) for k in ('forward', 'back', 'left', 'right', 'sprint', 'jump')]
        clean = [f'kill @e[tag={tag}]', f'kill @e[type=!minecraft:player,x={ox - 14},y={y - 4},z={oz - 14},dx=28,dy=20,dz=28]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'crowd-wall-{k}': {'make': crowd_wall(k), 'expect': 'nothing once a wall takes the speed of a start with room'} for k in range(96)})
BY_NAME.update({f'crowd-wall-{k}-{v}': {'make': crowd_wall(k), 'version': v, 'expect': 'the same as on 26.3'} for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for k in range(96)})


def edge_mix(seed):
    # 12-24, Cyramek expects some issues with simulating the edge: sneak around on small platforms while everything that moves a
    # player happens to them. Hits, wind charges, mobs pushing, teleports, webs, water, honey, soul sand, effects, swift sneak,
    # a shield or food in use, hitting a golem with a knockback stick, floor that changes. All from the seed, nothing should flag
    def make(client):
        r = random.Random(2_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'emix{client}'
        floors = ['stone', 'stone', 'stone', 'packed_ice', 'soul_sand', 'honey_block', 'slime_block', 'oak_slab[type=bottom]', 'mud']
        w, d = r.randint(1, 3), r.randint(1, 3)
        x0, z0 = -r.randint(0, w - 1), -r.randint(0, d - 1)
        build = [('fill', (x0, 3, z0, x0 + w - 1, 3, z0 + d - 1), r.choice(floors))]
        for _ in range(r.randint(1, 3)):                        # more platforms, some a step up or down
            ax, az, h = r.randint(-4, 3), r.randint(-4, 3), r.choice([2, 3, 3, 3, 4])
            if ax <= 0 <= ax + 1 and az <= 0 <= az + 1:
                continue
            build.append(('fill', (ax, h, az, ax + r.randint(0, 1), h, az + r.randint(0, 1)), r.choice(floors)))
        for _ in range(r.randint(0, 3)):                        # walls at the edge
            ax, az = r.choice([(x0 - 1, r.randint(z0, z0 + d - 1)), (x0 + w, r.randint(z0, z0 + d - 1)),
                               (r.randint(x0, x0 + w - 1), z0 - 1), (r.randint(x0, x0 + w - 1), z0 + d)])
            build.append(('fill', (ax, 3, az, ax, 6, az), r.choice(['glass', 'stone', 'oak_fence', 'iron_bars'])))
        item = r.choice(['stone', 'stone', 'shield', 'golden_apple', 'stick[minecraft:enchantments={"minecraft:knockback":2}]'])
        home = f'tp {p} {ox + 0.5} {y + 4} {oz + 0.5}'
        ev = [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:{item}' + (' 64' if item in ('stone', 'golden_apple') else ''))
                                    for h in range(9)]
        ev += [(3, 'rcon', f'{home} 0 0'), (14, 'down', 'sneak')]
        if seed % 2:                                            # test builds send knockback at the edge to whoever holds a feather
            ev.append((2, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:feather'))
        low, high = (66.0, 82.0) if item == 'stone' else (0.0, 40.0)
        yaw, pitch, wy, wp = 0.0, 0.0, r.uniform(-180, 180), r.uniform(low, high)
        held, until, back, move, fuss, golem = set(), {}, 60, 20, 30, 0
        walk = ('forward', 'back', 'left', 'right')
        for t in range(14, 240):
            for k, at in list(until.items()):                   # taps that end, sneak goes back down
                if t >= at:
                    ev.append((t, 'down' if k == 'sneak' else 'up', k))
                    del until[k]
            if t >= move:
                want = {k for k in walk if r.random() < .38}
                ev += [(t, 'up', k) for k in sorted(held - want)] + [(t, 'down', k) for k in sorted(want - held)]
                held, move = want, t + r.randint(2, 16)
            for k, chance, most in (('sneak', .012, 3), ('jump', .015, 3), ('sprint', .008, 8), ('use', .03, 30)):
                if k not in until and r.random() < chance and t < 225:
                    ev.append((t, 'up' if k == 'sneak' else 'down', k))
                    until[k] = t + r.randint(1, most)
            if t < golem and r.random() < .25 and 'attack' not in until:
                ev.append((t, 'down', 'attack'))
                until['attack'] = t + 1
            if r.random() < .05:
                wy = yaw + r.uniform(-120, 120)
            if r.random() < .05:
                wp = r.uniform(low, high)
            yaw += max(-14.0, min(14.0, wy - yaw))
            pitch += max(-9.0, min(9.0, wp - pitch))
            ev.append((t, 'flick', f'{yaw:.4f} {pitch:.4f}'))
            if t >= back:                                       # whoever got knocked off is up there again
                ev.append((t, 'rcon', home))
                back = t + r.randint(40, 70)
            if t >= fuss and t < 225:
                fuss = t + r.randint(7, 24)
                dx, dz = r.uniform(-1.5, 1.5), r.uniform(-1.5, 1.5)
                what = r.choice(['hit', 'hit', 'wind', 'push', 'tp', 'nudge', 'block', 'block', 'floor', 'floor', 'effect', 'attribute', 'golem'])
                at = f'execute at {p} run '
                if what == 'hit':
                    ev.append((t, 'rcon', f'{at}damage {p} 0.5 minecraft:player_attack at ~{dx:.2f} ~ ~{dz:.2f}'))
                elif what == 'wind':
                    ev.append((t, 'rcon', f'{at}summon minecraft:wind_charge ~{dx / 2:.2f} ~2.5 ~{dz / 2:.2f} {{Motion:[0.0d,-0.8d,0.0d]}}'))
                elif what == 'push':
                    ev += [(t, 'rcon', f'{at}summon minecraft:pig ~{dx / 3 + i * .1:.2f} ~ ~{dz / 3:.2f} {{Tags:["{tag}"],Silent:1b}}') for i in range(r.randint(1, 3))]
                    ev.append((t + r.randint(8, 25), 'rcon', f'kill @e[tag={tag}]'))
                elif what == 'tp':
                    ev.append((t, 'rcon', f'tp {p} {ox + 0.5 + r.uniform(-.7, .7):.4f} {y + 4} {oz + 0.5 + r.uniform(-.7, .7):.4f}'))
                elif what == 'nudge':
                    ev.append((t, 'rcon', f'{at}tp {p} ~{r.choice([0, 0.05, -0.05])} ~ ~{r.choice([0, 0.05, -0.05])}'))
                elif what == 'block':
                    b = r.choice(['cobweb', 'powder_snow', 'water', 'white_carpet', 'ladder[facing=north]'])
                    ev += [(t, 'rcon', f'{at}setblock ~ ~ ~ minecraft:{b}'),
                           (t + r.randint(5, 20), 'rcon', f'fill {ox - 7} {y + 2} {oz - 7} {ox + 7} {y + 7} {oz + 7} minecraft:air replace minecraft:{b.split("[")[0]}')]
                elif what == 'floor':
                    ev.append((t, 'rcon', f'{at}setblock ~ ~-0.5 ~ minecraft:{r.choice(floors + ["air", "air"])}'))
                elif what == 'effect':
                    e, amp = r.choice([('speed', 2), ('slowness', 2), ('jump_boost', 2), ('slow_falling', 0), ('levitation', 0)])
                    ev.append((t, 'rcon', f'effect give {p} minecraft:{e} {r.randint(1, 4)} {r.randint(0, amp)} true'))
                elif what == 'attribute':
                    a, v = r.choice([('sneaking_speed', r.choice([.3, .45, .6, .75, 1.0])), ('movement_speed', r.choice([.1, .13, .2])), ('step_height', r.choice([.6, 1.0]))])
                    ev.append((t, 'rcon', f'attribute {p} minecraft:{a} base set {v}'))
                elif what == 'golem':
                    ev += [(t, 'rcon', f'execute at {p} rotated as {p} rotated ~ 0 run summon minecraft:iron_golem ^ ^ ^1.7 {{NoAI:1b,Invulnerable:1b,Silent:1b,Tags:["{tag}"]}}'),
                           (t + 24, 'rcon', f'kill @e[tag={tag}]')]
                    golem = t + 24
        ev = [(min(t, 242), action, arg) for t, action, arg in ev]
        ev += [(242, 'up', k) for k in walk + ('jump', 'sprint', 'use', 'attack', 'sneak')] + [(244, 'grab', 'off')]
        sc = {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 246, 'events': sorted(ev, key=lambda e: e[0])}
        clean = [f'clear {p}', f'effect clear {p}', f'kill @e[tag={tag}]', f'attribute {p} minecraft:sneaking_speed base set 0.3',
                 f'attribute {p} minecraft:movement_speed base set 0.1', f'attribute {p} minecraft:step_height base set 0.6',
                 f'kill @e[type=!minecraft:player,x={ox - 14},y={y - 4},z={oz - 14},dx=28,dy=20,dz=28]']
        return sc, clean, clean
    return make


BY_NAME.update({f'edge-mix-{k}': {'make': edge_mix(k), 'expect': '0 with the edge simulated'} for k in range(200)})
BY_NAME.update({f'edge-mix-{k}-{v}': {'make': edge_mix(k), 'version': v, 'expect': '0 with the edge simulated'} for v in ('1.21.4', '1.21.8') for k in range(200)})

# 12-27: what the server changes about a player's own speed lands a client tick after the ping in front of it once in a while. w-tap: sprint
# held, forward let go of for 1 to 3 ticks every few ticks, so the server's answer to each stop (speed without the bonus) reaches a client
# that sprints again (issues 838, 1013, 2040). fx-swap: speed, slowness and jump boost given and taken away all the time while running. Both in circles
def speed_echo(seed, what):
    def make(client):
        r = random.Random(f'{what}-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        yaw, turn = r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(7, 11)
        ev = [(4, 'down', 'sprint'), (4, 'down', 'forward')] + [(t, 'flick', f'{yaw + turn * t:.4f} 0') for t in range(4, 226)]
        t = 14
        while t < 215:
            if what == 'w-tap':
                off = r.choice([1, 1, 2, 3])
                ev += [(t, 'up', 'forward'), (t + off, 'down', 'forward')]
                t += off + r.randint(2, 9)
            else:
                e = r.choice(['speed', 'speed', 'slowness', 'slowness', 'jump_boost'])
                ev.append((t, 'rcon', f'effect give {p} minecraft:{e} 30 {r.randint(0, 2)} true' if r.random() < .6 else f'effect clear {p}'))
                if r.random() < .2:
                    ev += [(t + 1, 'down', 'jump'), (t + 3, 'up', 'jump')]
                t += r.randint(5, 12)
        ev += [(226, 'up', 'forward'), (226, 'up', 'sprint'), (226, 'up', 'jump')]
        clean = [f'effect clear {p}']
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 232, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _w in ('w-tap', 'fx-swap'):
    BY_NAME.update({f'{_w}-{k}': {'make': speed_echo(k, _w), 'expect': 'nothing: plain running'} for k in range(48)})
    BY_NAME.update({f'{_w}-{k}-{v}': {'make': speed_echo(k, _w), 'version': v, 'expect': 'nothing: plain running'}
                    for v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(48)})

# 12-27: issue 2000, what its video shows. A wall of sand lands on them while they walk into that spot at an angle, and they keep walking: the client pushes them out until the corner it
# looks at (.35 of the width) is free, the next step goes back in, and so on. If they stand still when it lands they get thrown out for good, so forward is held from before
def sand_wall(seed):
    def make(client):
        r = random.Random(f'sand-wall-{seed}')
        ox, oz = fuzz.origin(client)
        p, y, what = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, r.choice(['sand', 'gravel', 'sand'])
        ev, t = [(2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true')], 8
        for k in range(3):
            side, turn = 1 if k % 2 == 0 else -1, r.choice([-1, 1]) * r.uniform(12, 56); face = turn if side == 1 else 180 + turn
            along = -side * (1 if turn > 0 else -1); x = ox + .5 - along * 6; wall = oz + side
            ev += [(t, 'rcon', f'fill {ox - 10} {y} {oz - 1} {ox + 10} {y + 2} {oz + 1} minecraft:air'), (t + 2, 'rcon', f'tp {p} {x:.4f} {y} {oz + .5 - side * .3:.4f} {face:.3f} 0'),
                   (t + 10, 'down', 'forward'), (t + 10 + r.randint(1, 4), 'rcon', f'fill {ox - 10} {y} {wall} {ox + 10} {y + 2} {wall} minecraft:{what}'), (t + 60, 'up', 'forward')]
            if r.random() < .4: ev += [(t + 9, 'down', 'sprint'), (t + 58, 'up', 'sprint')]
            t += 66
        clean = [f'effect clear {p}', f'fill {ox - 10} {y} {oz - 1} {ox + 10} {y + 2} {oz + 1} minecraft:air']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 212, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'sand-wall-{k}': {'make': sand_wall(k), 'expect': 'nothing: walking into sand that landed inside them'} for k in range(24)})
BY_NAME.update({f'sand-wall-{k}-{v}': {'make': sand_wall(k), 'version': v, 'expect': 'nothing: walking into sand that landed inside them'}
                for v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})

# 12-27: issue 2000. Walking in circles through a pile of sand while the two blocks in front get dug out all the time, so whats above falls on them
def sand_pile(seed):
    def make(client):
        r = random.Random(f'sand-pile-{seed}')
        ox, oz = fuzz.origin(client)
        p, y, what = f'AidanFuzz{client}', fuzz.FLOOR_Y, r.choice(['sand', 'gravel', 'red_sand'])
        side, yaw, wy = r.choice([-1, 1]), 0.0, 0.0
        ev = [(2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true'), (4, 'rcon', f'execute at {p} run fill ~-5 ~ ~1 ~5 ~4 ~6 minecraft:{what}'),
              (4, 'rcon', f'execute at {p} run fill ~-5 ~ ~-6 ~5 ~4 ~-1 minecraft:{what}'), (100, 'rcon', f'execute at {p} run fill ~-5 ~3 ~-5 ~5 ~4 ~5 minecraft:{what} replace air'), (8, 'down', 'forward')]
        t = 14
        while t < 206:
            ev.append((t, 'rcon', f'execute at {p} rotated as {p} rotated ~ 0 positioned ^ ^ ^{r.choice((0.7, 0.9, 1.1))} run fill ~ ~ ~ ~ ~1 ~ minecraft:air')); t += r.randint(5, 11)
        for t in range(10, 208):
            if t % 9 == 0: wy += side * r.uniform(5, 65)
            yaw += max(-14.0, min(14.0, wy - yaw)); ev.append((t, 'flick', f'{yaw:.4f} 0'))
        t = 12
        while t < 196:
            k, n = r.choice(['sprint', 'left', 'right', 'sneak', 'jump', 'none']), r.randint(2, 12)
            if k != 'none': ev += [(t, 'down', k), (t + n, 'up', k)]
            t += n + r.randint(1, 10)
        ev.append((210, 'up', 'forward'))
        clean = [f'effect clear {p}', f'clear {p}', f'kill @e[type=!minecraft:player,x={ox - 12},y={y - 4},z={oz - 12},dx=24,dy=16,dz=24]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 214, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'sand-pile-{k}': {'make': sand_pile(k), 'expect': 'nothing: sand falling on them'} for k in range(24)})
BY_NAME.update({f'sand-pile-{k}-{v}': {'make': sand_pile(k), 'version': v, 'expect': 'nothing: sand falling on them'}
                for v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})

# 12-27: hits while sprinting, all the time (issue 838). Forward and sprint stay held, around a square of 12 blocks, and every 14 ticks a pig shows up
# above the way a little ahead, high enough to run under it, and gets hit in passing. A 1.8 to 26.x server turns its own copy of the sprint off on
# every one of those, so its answer (not sprinting, then the speed without the bonus) reaches a client that never let go of the key
def sprint_hits(seed):
    def make(client):
        r = random.Random(f'sprint-hit-{seed}')
        ox, oz = fuzz.origin(client)
        p, tag = f'AidanFuzz{client}', f'sh{client}'
        pig = f'{{NoAI:1b,NoGravity:1b,Silent:1b,Health:900f,attributes:[{{id:"minecraft:max_health",base:900}}],DeathLootTable:"minecraft:empty",Tags:["{tag}"]}}'
        side, yaw, ev, t = r.choice([-1, 1]), 0.0, [(4, 'flick', '0 -14'), (5, 'flick', '0 -28'), (5, 'down', 'sprint'), (5, 'down', 'forward')], 6
        for length in (22, 22, 43, 43, 43, 43):
            h = t + r.randint(9, 11)
            while h < t + length - 5 and h < 212:
                ev += [(h - 5, 'rcon', f'execute at {p} rotated as {p} rotated ~ 0 positioned ^ ^2.05 ^3.2 run summon minecraft:pig ~ ~ ~ {pig}'), (h - 1, 'lclick', ''), (h + 1, 'lclick', ''), (h + 3, 'lclick', ''),
                       (h + 7, 'rcon', f'kill @e[tag={tag}]')]
                h += r.randint(13, 16)
            t += length
            ev += [(t + i, 'flick', f'{yaw + side * 30 * (i + 1):.1f} -28') for i in range(3) if t + i < 214]
            yaw += side * 90
        ev += [(216, 'up', 'forward'), (216, 'up', 'sprint')]
        clean = [f'kill @e[tag={tag}]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'sprint-hit-{k}': {'make': sprint_hits(k), 'expect': 'nothing: hits while sprinting'} for k in range(24)})
BY_NAME.update({f'sprint-hit-{k}-{v}': {'make': sprint_hits(k), 'version': v, 'expect': 'nothing: hits while sprinting'}
                for v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})

# 12-27: a sprint hit with the key held, the client sprints on without telling anyone, then a sneak: the server sends its flags again with the sprint off, the client reports a stop but
# keeps the bonus on its speed until it sprints the next time (MC-69459). Then through water with Depth Strider, where only the speed we think they have counts
def hit_sneak_swim(seed):
    def make(client):
        r = random.Random(f'hit-sneak-swim-{seed}')
        ox, oz = fuzz.origin(client)
        p, tag, y = f'AidanFuzz{client}', f'hs{client}', fuzz.FLOOR_Y + 1
        pig = f'{{NoAI:1b,NoGravity:1b,Silent:1b,Health:900f,attributes:[{{id:"minecraft:max_health",base:900}}],DeathLootTable:"minecraft:empty",Tags:["{tag}"]}}'
        ev = [(2, 'rcon', f'item replace entity {p} armor.feet with minecraft:diamond_boots[minecraft:enchantments={{"minecraft:depth_strider":3}}]')]
        for t in (5, 112):
            h = t + r.randint(13, 18); s = h + r.randint(4, 12); e = s + r.randint(3, 8)
            ev += [(t, 'rcon', f'tp {p} {ox + .5 + r.uniform(-3, 3):.4f} {y} {oz - 9.5} 0 -14'), (t + 5, 'flick', '0 -28'), (t + 6, 'down', 'sprint'), (t + 6, 'down', 'forward'),
                   (h - 5, 'rcon', f'execute at {p} rotated as {p} rotated ~ 0 positioned ^ ^2.05 ^3.2 run summon minecraft:pig ~ ~ ~ {pig}'), (h - 1, 'lclick', ''), (h + 1, 'lclick', ''), (h + 3, 'lclick', ''),
                   (h + 7, 'rcon', f'kill @e[tag={tag}]'), (s + r.randint(-2, 3), 'up', 'sprint'), (s, 'down', 'sneak'), (e, 'up', 'sneak'), (t + 98, 'up', 'forward')]
        clean = [f'kill @e[tag={tag}]', f'clear {p}']
        return {'build': [('fill', (-10, -1, 1, 10, -1, 10), 'stone'), ('fill', (-10, 0, 1, 10, 0, 10), 'water')], 'effects': [], 'yaw': 0.0, 'ticks': 214, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


# 12-27: sand lands on someone who stands close to a block that never pushes (copper grates, mangrove roots, glass, leaves), so the client pushes them towards it
def sand_grate(seed):
    def make(client):
        r = random.Random(f'sand-grate-{seed}')
        ox, oz = fuzz.origin(client)
        p, y, ev = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, []
        ev.append((2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true'))
        for t in (6, 56, 106, 156):
            what = r.choice(['copper_grate', 'waxed_oxidized_copper_grate', 'exposed_copper_grate', 'mangrove_roots', 'mangrove_roots', 'glass', 'tinted_glass', 'oak_leaves[persistent=true]', 'stone'])
            dx, dz = r.choice([(1, 0), (-1, 0), (0, 1), (0, -1)]); o, side = r.uniform(.03, .19), r.uniform(-.02, .02)
            ev += [(t, 'rcon', f'fill {ox - 3} {y} {oz - 3} {ox + 3} {y + 2} {oz + 3} minecraft:air'), (t + 1, 'rcon', f'fill {ox + dx} {y} {oz + dz} {ox + dx} {y + 1} {oz + dz} minecraft:{what}'),
                   (t + 2, 'rcon', f'tp {p} {ox + .5 + dx * o + (side if dz else 0):.4f} {y} {oz + .5 + dz * o + (side if dx else 0):.4f} {r.uniform(-180, 180):.2f} 0'), (t + 14, 'rcon', f'setblock {ox} {y} {oz} minecraft:sand')]
            if r.random() < .5: ev += [(t + 12 + r.randint(0, 8), 'down', 'forward'), (t + 40, 'up', 'forward')]
        clean = [f'effect clear {p}', f'fill {ox - 3} {y} {oz - 3} {ox + 3} {y + 2} {oz + 3} minecraft:air']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 208, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for name, make, what in (('hit-sneak-swim', hit_sneak_swim, 'a sprint hit, a sneak, then water with Depth Strider'), ('sand-grate', sand_grate, 'sand on them next to a block that never pushes')):
    BY_NAME.update({f'{name}-{k}': {'make': make(k), 'expect': f'nothing: {what}'} for k in range(24)})
    BY_NAME.update({f'{name}-{k}-{v}': {'make': make(k), 'version': v, 'expect': f'nothing: {what}'} for v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})

# 12-27: blocks that end up inside the player, sand that falls on them, a wall or a slab put where they stand. The client pushes itself out with
# exactly 0.1 a tick (moveTowardsClosestSpace), three fuzz finds of the night of 12-27 were that. They walk, sprint, sneak and jump at random or stand still
def in_block(seed):
    def make(client):
        r = random.Random(f'in-block-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        at, ev, held, yaw, wy, still = f'execute at {p} run ', [(2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true')], set(), 0.0, 0.0, seed % 3 == 0
        chance = {'forward': .6, 'back': .15, 'left': .25, 'right': .25, 'sprint': .4, 'sneak': .2, 'jump': .15}
        for t in range(6, 214):
            if r.random() < (.02 if still else .08):
                want = {k for k, c in chance.items() if r.random() < (c / 3 if still else c)}
                ev += [(t, 'up', k) for k in sorted(held - want)] + [(t, 'down', k) for k in sorted(want - held)]
                held = want
            if r.random() < .06 or t % 20 == 0:                            # back to the middle now and then, the plot is 21 wide
                wy = yaw + r.uniform(-140, 140)
            yaw += max(-14.0, min(14.0, wy - yaw))
            ev.append((t, 'flick', f'{yaw:.4f} 0'))
        t = 14
        while t < 200:
            what, off = r.random(), r.randint(6, 18)
            if what < .3: ev.append((t, 'rcon', at + 'setblock ~ ~ ~ minecraft:sand'))
            elif what < .55: ev.append((t, 'rcon', at + f'setblock ~ ~{r.choice([3, 4])} ~ minecraft:{r.choice(["sand", "gravel"])}')); off += 10
            elif what < .75: ev.append((t, 'rcon', at + f'fill ~ ~ ~ ~{r.choice([-1, 0, 1])} ~1 ~{r.choice([-1, 0, 1])} minecraft:{r.choice(["stone", "glass", "oak_planks"])}'))
            else: ev.append((t, 'rcon', at + f'setblock ~ ~{r.choice([0, 1])} ~ minecraft:{r.choice(["stone_slab", "oak_fence", "chest", "stone_brick_wall", "oak_stairs", "soul_sand"])}'))
            ev.append((t + off, 'rcon', at + 'fill ~-3 ~ ~-3 ~3 ~4 ~3 minecraft:air'))
            t += off + r.randint(4, 14)
        ev += [(218, 'up', k) for k in sorted(held)]
        clean = [f'effect clear {p}', f'clear {p}', f'kill @e[type=!minecraft:player,x={ox - 12},y={y - 4},z={oz - 12},dx=24,dy=16,dz=24]']
        # a floor wide enough that nobody walks off it: the plots of old clients are in the air, and below y 0 a 1.8 to 1.17 client has no blocks at all
        return {'build': [('fill', (-23, 0, -30, 23, 0, 30), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': 222, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'in-block-{k}': {'make': in_block(k), 'expect': 'nothing: blocks inside a legit player'} for k in range(48)})
BY_NAME.update({f'in-block-{k}-{v}': {'make': in_block(k), 'version': v, 'expect': 'nothing: blocks inside a legit player'}
                for v in ('1.8.9', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(48)})

# 12-23: the scenario of a fuzz seed on an older client, old-<version>-<seed>. Finds with slow falling, sneaking near an
# edge (SNEAK) and walking off slime (SLIME)
SNEAK = [6231000320, 6252000441, 6171000318, 6002000395, 6062000037, 6091000315, 5931000181, 5931000211, 5941000480, 5951000589,
         5712000524, 5691000034, 5641000375, 5621000514, 5681000006, 5521000249, 5582000446, 5481000294, 5322000035, 5342000389,
         5271000383, 5232000250, 5242000530, 5232000495]
SLIME = [6232000346, 6202000124, 6231000378, 6262000028, 6222000487, 6212000082, 6242000138, 6151000257, 6111000331, 6181000376,
         6161000153, 6161000388, 6141000405, 6192000219, 6102000392, 6111000368, 6031000250, 6082000234, 6041000281, 6062000179,
         6052000151, 6091000045, 5901000363, 5992000091]
BY_NAME.update({f'old-{v}-{s}': {'make': lambda client, s=s: (fuzz.scenario(s), [], []), 'version': v, 'expect': 'a find on 26.3'}
                for v in ('1.18.1', '1.21.1', '1.21.4', '1.21.8') for s in SNEAK + SLIME})


# 12-27: since bc298f8b0 NoSlow flags after one tick at full speed while something is in use. Up to 1.12.2 the client compares the stack it uses by object, so any update of that slot stops
# it for one tick and the held key starts it again. shield-hit: walking with the shield up while a mob hits it, so it wears down. apple-pickup: eating while more apples get picked up.
# eat-ride: eating while getting on and off a horse, nobody is slowed while they ride
def use_update(seed, what):
    def make(client):
        r = random.Random(f'{what}-{seed}')
        ox, oz = fuzz.origin(client)
        p, tag, y = f'AidanFuzz{client}', f'uu{client}', fuzz.FLOOR_Y + 1
        yaw, turn = r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(7, 11)
        ev = [(1, 'grab', 'on'), (8, 'down', 'forward')] + [(t, 'flick', f'{yaw + turn * t:.4f} 0') for t in range(4, 214)]
        if what == 'shield-hit':
            ev += [(2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:diamond_sword'), (2, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:shield')]
        else:
            ev.append((2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:golden_apple 16'))
        if 'ride' in what:
            ev.append((4, 'rcon', f'summon minecraft:horse {ox + .5} {y} {oz + 3.5} {{Tame:1b,Silent:1b,Tags:["{tag}"],equipment:{{saddle:{{id:"minecraft:saddle",count:1}}}}}}'))
        t = 16
        while t < 186 and what == 'sneak-ride':
            # sneaks on foot, lets go, gets on a moment later with forward held all along, and off again with sneak or because the server says so
            a = t + r.randint(3, 9); h = a + r.randint(1, 7); e = h + r.randint(10, 18)
            ev += [(t, 'down', 'sneak'), (a, 'up', 'sneak'), (h, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
            ev += [(e, 'rcon', f'ride {p} dismount')] if r.random() < .5 else [(e, 'down', 'sneak'), (e + 2, 'up', 'sneak')]
            t = e + r.randint(6, 12)
        while t < 186:
            e = min(208, t + r.randint(26, 46))
            ev += [(t, 'down', 'use'), (e, 'up', 'use')]
            h = t + r.randint(9, 14)
            while h < e + 2:
                if what == 'shield-hit':
                    # from a spot in front of them: the world is peaceful, a mob would be gone at once and its damage counts as 0
                    ev.append((h, 'rcon', f'execute at {p} rotated as {p} rotated ~ 0 positioned ^ ^1 ^2.6 run damage {p} {r.randint(4, 8)} minecraft:mob_attack at ~ ~ ~'))
                    h += r.randint(12, 16)
                elif what == 'apple-pickup':
                    ev.append((h, 'rcon', f'execute at {p} run summon minecraft:item ~ ~ ~ {{Item:{{id:"minecraft:golden_apple",count:1}},PickupDelay:0s}}'))
                    h += r.randint(9, 16)
                else:
                    ev += [(h, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
                    h += r.randint(9, 16)
                    ev += [(h, 'rcon', f'ride {p} dismount')] if r.random() < .5 else [(h, 'down', 'sneak'), (h + 2, 'up', 'sneak')]
                    h += r.randint(9, 16)
            t = e + r.randint(3, 8)
        if 'ride' in what: ev.append((210, 'rcon', f'ride {p} dismount'))
        ev += [(214, 'up', 'forward'), (216, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'clear {p}', f'effect clear {p}', f'kill @e[type=!minecraft:player,x={ox - 14},y={y - 4},z={oz - 14},dx=28,dy=16,dz=28]']
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _w in ('shield-hit', 'apple-pickup', 'eat-ride', 'sneak-ride'):
    BY_NAME.update({f'{_w}-{k}': {'make': use_update(k, _w), 'expect': 'nothing: plain item use'} for k in range(24)})
    BY_NAME.update({f'{_w}-{k}-{v}': {'make': use_update(k, _w), 'version': v, 'expect': 'nothing: plain item use'} for v in ('1.8.9', '1.12.2', '1.14.4', '1.18.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


# 12-27: what the review bot said about the sand PR. Someone stuck in a block gets pushed to the nearest open side. The open side flips between two opposite ones, so if the change and its ping
# end up in different client ticks they still go the old way while Grim is at the new one
def push_flip(seed):
    def make(client):
        r = random.Random(f'push-flip-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        kind, x = ('sand', 'stone', 'gravel', 'oak_planks')[seed % 4], seed // 4 % 2 == 0
        side = lambda n: f'{ox + n} {y} {oz} {ox + n} {y + 1} {oz}' if x else f'{ox} {y} {oz + n} {ox} {y + 1} {oz + n}'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true'), (6, 'rcon', f'tp {p} {ox + .5} {y} {oz + .5} {r.uniform(-180, 180):.2f} 0'),
              (14, 'rcon', f'fill {ox - 1} {y} {oz - 1} {ox + 1} {y + 1} {oz + 1} minecraft:{kind}'), (14, 'rcon', f'fill {side(-1)} minecraft:air')]
        t, n = 17, 1
        while t < 206:
            ev += [(t, 'rcon', f'fill {side(-n)} minecraft:{kind}'), (t, 'rcon', f'fill {side(n)} minecraft:air')]
            t, n = t + r.randint(2, 4), -n
        ev += [(210, 'rcon', f'fill {ox - 1} {y} {oz - 1} {ox + 1} {y + 1} {oz + 1} minecraft:air'), (214, 'grab', 'off')]
        clean = [f'effect clear {p}', f'fill {ox - 2} {y} {oz - 2} {ox + 2} {y + 2} {oz + 2} minecraft:air', f'kill @e[type=!minecraft:player,x={ox - 12},y={y - 4},z={oz - 12},dx=24,dy=16,dz=24]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


# 12-27: the same without anything else in it. The side flips every two ticks, one tick after they get stuck, so they only go from .4 to .6 and their box never reaches the next block:
# no Phase, and no teleport from the server because something new is in the way
def push_swap(seed):
    def make(client):
        sc, before, after = push_flip(seed)(client)
        ox, oz = fuzz.origin(client)
        y, kind, x = fuzz.FLOOR_Y + 1, ('sand', 'stone', 'gravel', 'oak_planks')[seed % 4], seed // 4 % 2 == 0
        side = lambda n: f'{ox + n} {y} {oz} {ox + n} {y + 1} {oz}' if x else f'{ox} {y} {oz + n} {ox} {y + 1} {oz + n}'
        ev = [e for e in sc['events'] if e[0] < 17 or e[0] > 206]; n = 1
        for t in range(15 if seed // 8 % 2 == 0 else 16, 206, 2):
            ev += [(t, 'rcon', f'fill {side(-n)} minecraft:{kind}'), (t, 'rcon', f'fill {side(n)} minecraft:air')]; n = -n
        return {**sc, 'events': sorted(ev, key=lambda e: e[0])}, before, after
    return make


# 12-27: the bot on the scaffolding PR. It says 1.14 and 1.15 clients put scaffolding on leaves, their own code says they don't. Same as scaf-jump, just on leaves
def scaf_leaves(seed):
    def make(client):
        sc, before, after = scaf_jump(seed)(client)
        return {**sc, 'build': [('fill', (-3, 1, -3, 3, 1, 3), 'oak_leaves[persistent=true]')]}, before, after
    return make


# 12-27: the bot on the item update PR. They start to eat and pick up another apple right then. The update of the slot stops them, and when the server's "you're eating" comes a tick later
# that starts it again without them sending anything
def use_start(seed):
    def make(client):
        r = random.Random(f'use-start-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        yaw, turn = r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(7, 11)
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:golden_apple 16'), (8, 'down', 'forward')] + [(t, 'flick', f'{yaw + turn * t:.4f} 0') for t in range(4, 214)]
        t = 16
        while t < 198:
            e = t + r.randint(12, 16)
            ev += [(t, 'down', 'use'), (e, 'up', 'use'), (t + r.randint(-1, 3), 'rcon', f'execute at {p} run summon minecraft:item ~ ~ ~ {{Item:{{id:"minecraft:golden_apple",count:1}},PickupDelay:0s}}')]
            t = e + r.randint(3, 6)
        ev += [(214, 'up', 'forward'), (216, 'grab', 'off')]
        clean = [f'clear {p}', f'effect clear {p}', f'kill @e[type=!minecraft:player,x={ox - 14},y={y - 4},z={oz - 14},dx=28,dy=16,dz=28]']
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _n, _f in (('push-flip', push_flip), ('push-swap', push_swap), ('scaf-leaves', scaf_leaves), ('use-start', use_start)):
    BY_NAME.update({f'{_n}-{k}': {'make': _f(k), 'expect': 'nothing, what the review bot said on 12-27'} for k in range(24)})
    BY_NAME.update({f'{_n}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'nothing, what the review bot said on 12-27'} for v in ('1.12.2', '1.14.4', '1.18.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


# 12-28: old reports nobody has flown yet, are they still there on 2.0? leaf-dig: 1442 (2024), waterlogged leaves mined while walking into them. soul-bump: 1082 (2023), soul speed and
# bumping into blocks. levitate-bow: 1348 (2024), drawing a bow while levitating. click-full: 1649 (2024), left and right click at once on slime and honey, also with the block in the offhand.
# cactus: 413 (2022), walking into a cactus and quickly back
def old_report(seed, what):
    import math

    def make(client):
        r = random.Random(f'{what}-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev, build, after = [(1, 'grab', 'on')], [], [f'clear {p}', f'effect clear {p}', f'fill {ox - 12} {y + 1} {oz - 12} {ox + 12} {y + 6} {oz + 12} minecraft:air', f'kill @e[type=minecraft:item,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]']
        if what == 'leaf-dig':
            build = [('fill', (-1, 1, 2, 1, 2, 6), f'{r.choice(["oak", "azalea", "mangrove"])}_leaves[persistent=true,waterlogged=true]')]
            tool = [None, 'shears', 'diamond_hoe'][seed % 3]
            if tool: ev.append((2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:{tool}'))
            ev += [(10, 'down', 'forward'), (12, 'down', 'attack')] + ([(10, 'down', 'sprint')] if r.random() < .5 else [])
            t = 8
            while t < 200: ev.append((t, 'flick', f'{r.uniform(-12, 12):.3f} {r.choice([r.uniform(-5, 10), r.uniform(30, 50)]):.3f}')); t += r.randint(6, 22)
        elif what == 'soul-bump':
            build = [('fill', (-9, 0, -9, 9, 0, 9), r.choice(['soul_sand', 'soul_sand', 'soul_soil'])), ('fill', (-10, 1, -10, 10, 2, -10), 'stone'), ('fill', (-10, 1, 10, 10, 2, 10), 'stone'), ('fill', (-10, 1, -10, -10, 2, 10), 'stone'), ('fill', (10, 1, -10, 10, 2, 10), 'stone')]
            for _ in range(14):
                x, z, h = r.randint(-8, 8), r.randint(-8, 8), r.choice([1, 1, 2])
                if abs(x) + abs(z) > 1: build.append(('fill', (x, 1, z, x, h, z), r.choice(['stone', 'stone', 'stone_slab', 'soul_sand'])))
            ev += [(2, 'rcon', f'item replace entity {p} armor.feet with minecraft:netherite_boots[minecraft:enchantments={{"minecraft:soul_speed":3}}]'), (8, 'down', 'forward'), (9, 'down', 'sprint')]
            yaw, t = r.uniform(-180, 180), 6
            while t < 206:
                yaw += r.choice([r.uniform(-25, 25), r.uniform(-120, 120)]); ev.append((t, 'flick', f'{yaw:.3f} 0'))
                if r.random() < .2: ev += [(t + 1, 'down', 'jump'), (t + 3, 'up', 'jump')]
                if r.random() < .15: ev += [(t + 1, 'up', 'sprint'), (t + 4, 'down', 'sprint')]
                t += r.randint(5, 16)
            after.append(f'fill {ox - 9} {y} {oz - 9} {ox + 9} {y} {oz + 9} minecraft:stone')
        elif what == 'levitate-bow':
            ev += [(2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:bow'), (2, 'rcon', f'item replace entity {p} hotbar.1 with minecraft:arrow 64'), (2, 'press', 'hotbar 0'), (2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true'), (8, 'down', 'forward')]
            yaw, turn, t = r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(6, 10), 14
            ev += [(k, 'flick', f'{yaw + turn * k:.3f} {r.uniform(-20, 20) if k % 9 == 0 else 0:.3f}') for k in range(4, 208)]
            while t < 180:
                n = r.randint(14, 34); ev += [(t, 'rcon', f'effect give {p} minecraft:levitation 1 {r.randint(0, 3)} true'), (t + r.randint(-4, 8), 'down', 'use'), (t + 8 + n, 'up', 'use')]; t += n + 8 + r.randint(6, 20)
        elif what == 'click-full':
            block, dist, off = ['slime_block', 'honey_block'][seed % 2], r.choice([2, 2, 3]), seed % 4 >= 2
            build = [('fill', (-1, 1, dist, 1, 1, dist + 1), 'grass_block'), ('fill', (-1, 2, dist + 1, 1, 2, dist + 1), 'stone')]
            ev += [(2, 'rcon', f'item replace entity {p} {"weapon.offhand" if off else "hotbar.0"} with minecraft:cobblestone 64'), (2, 'press', 'hotbar 0')]; t = 20
            while t < 200:
                side, high, dz = r.uniform(-.3, .3), r.uniform(.2, .8), dist - .5
                ev += [(t, 'rcon', f'fill {ox - 1} {y + 2} {oz + dist - 1} {ox + 1} {y + 3} {oz + dist} minecraft:air'), (t + 2, 'rcon', f'setblock {ox} {y + 2} {oz + dist} minecraft:{block}'),
                       (t + 4, 'flick', f'{math.degrees(math.atan2(-side, dz)):.3f} {math.degrees(math.atan2(.62 - high, math.hypot(side, dz))):.3f}'), (t + 9, 'lclick', ''), (t + 9 + r.choice([0, 0, 1]), 'press', 'use')]; t += r.randint(16, 22)
        elif what == 'cactus':
            build = [('fill', (-1, 0, 3, 1, 0, 3), 'sand')] + [('fill', (x, 1, 3, x, 2, 3), 'cactus') for x in ((0,) if seed % 2 else (-1, 1))]
            ev.append((2, 'rcon', f'effect give {p} minecraft:regeneration infinite 4 true')); t = 10
            while t < 196:
                a, k = r.randint(8, 16), r.choice([None, 'left', 'right']); ev += [(t, 'down', 'forward'), (t + a, 'up', 'forward'), (t + a + r.choice([0, 0, 1]), 'down', 'back')]
                if k: ev += [(t + r.randint(0, a), 'down', k), (t + a + 4, 'up', k)]
                if r.random() < .3: ev += [(t + 2, 'down', 'sprint'), (t + a, 'up', 'sprint')]
                n = r.randint(2, 9); ev.append((t + a + 1 + n, 'up', 'back')); t += a + n + r.randint(3, 8)
            after.append(f'fill {ox - 1} {y} {oz + 3} {ox + 1} {y} {oz + 3} minecraft:stone')
        ev += [(210, 'up', k) for k in ('forward', 'sprint', 'attack', 'use', 'left', 'right', 'back')] + [(214, 'grab', 'off')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, after, after
    return make


for _w in ('leaf-dig', 'soul-bump', 'levitate-bow', 'click-full', 'cactus'):
    BY_NAME.update({f'{_w}-{k}': {'make': old_report(k, _w), 'expect': 'an old report, does it still flag?'} for k in range(24)})
    BY_NAME.update({f'{_w}-{k}-{v}': {'make': old_report(k, _w), 'version': v, 'expect': 'an old report, does it still flag?'} for v in ('1.8.9', '1.12.2', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


# 12-28, more old reports. glide-step: 2301 (2025, two people reproduced it), gliding into something low enough to step onto with forward held. bed-wake: 2165 (2025), sleeping until the morning
def glide_step(seed):
    def make(client):
        r = random.Random(f'glide-step-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        build, z = [('fill', (-6, 0, -30, 6, 0, 30), 'stone')], -14
        while z < 26:
            what = r.choice(['stone_slab', 'stone_slab', 'oak_stairs[facing=south]', 'white_carpet', 'snow[layers=4]', 'stone_brick_slab[type=bottom]'])
            deep = r.randint(1, 4); build.append(('fill', (-6, 1, z, 6, 1, z + deep - 1), what)); z += deep + r.randint(1, 5)
        up, start = r.uniform(3, 9), r.uniform(-26, -20)
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'item replace entity {p} armor.chest with minecraft:elytra'), (2, 'rcon', f'effect give {p} minecraft:resistance infinite 4 true'), (6, 'rcon', f'tp {p} {ox + .5} {y + 1 + up:.3f} {oz + start:.3f} 0 10'),
              (8, 'down', 'forward'), (9, 'down', 'jump'), (11, 'up', 'jump')]
        pitch = r.uniform(0, 14)
        for t in range(12, 200, r.choice([5, 8, 12])):
            pitch = max(-14.0, min(24.0, pitch + r.uniform(-7, 7))); ev.append((t, 'flick', f'{r.uniform(-3, 3):.3f} {pitch:.3f}'))
        t = 40
        while t < 170:      # off again after a landing: a jump, and jump once more in the air
            ev += [(t, 'down', 'jump'), (t + 2, 'up', 'jump'), (t + 5, 'down', 'jump'), (t + 7, 'up', 'jump')]; t += r.randint(24, 40)
        ev += [(204, 'up', 'forward'), (206, 'grab', 'off')]
        clean = [f'clear {p}', f'effect clear {p}', f'fill {ox - 6} {y + 1} {oz - 30} {ox + 6} {y + 2} {oz + 30} minecraft:air', f'tp {p} {ox + .5} {y + 1} {oz + .5} 0 0']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 212, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def bed_wake(seed):
    def make(client):
        r = random.Random(f'bed-wake-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        after, keys = r.randint(0, 6), r.sample(['forward', 'left', 'right', 'jump', 'sprint'], 2)
        ev = [(1, 'grab', 'on'), (3, 'rcon', 'time set midnight'), (4, 'rcon', f'setblock {ox} {y + 1} {oz + 2} minecraft:red_bed[facing=south,part=foot]'), (4, 'rcon', f'setblock {ox} {y + 1} {oz + 3} minecraft:red_bed[facing=south,part=head]'), (8, 'flick', '0 33'), (20, 'press', 'use')]
        w = r.randint(50, 110)
        ev += [(w, 'rcon', 'time set day')] + [(w + after, 'down', k) for k in keys] + [(w + after + 40, 'up', k) for k in keys] + [(w + 50, 'grab', 'off')]
        clean = [f'fill {ox - 1} {y + 1} {oz + 1} {ox + 1} {y + 1} {oz + 4} minecraft:air', 'time set day', f'kill @e[type=minecraft:item,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': w + 54, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def bed_hold(seed):      # the same with the keys held right through waking up, like somebody who keeps W down in the bed (closing the sleep screen lets go of what the driver holds, so it's pressed again every tick)
    def make(client):
        r = random.Random(f'bed-hold-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        keys = [['forward'], ['forward', 'sprint'], ['left'], ['forward', 'right'], ['forward', 'jump'], ['back']][seed % 6]
        ev = [(1, 'grab', 'on'), (3, 'rcon', 'time set midnight'), (4, 'rcon', f'setblock {ox} {y + 1} {oz + 2} minecraft:red_bed[facing=south,part=foot]'), (4, 'rcon', f'setblock {ox} {y + 1} {oz + 3} minecraft:red_bed[facing=south,part=head]'), (8, 'flick', '0 33'), (20, 'press', 'use')]
        w = r.randint(50, 80)
        ev += [(w, 'rcon', 'time set day')] + [(w + t, 'down', k) for t in range(0, 14) for k in keys] + [(w + 44, 'up', k) for k in keys] + [(w + 50, 'grab', 'off')]
        clean = [f'fill {ox - 1} {y + 1} {oz + 1} {ox + 1} {y + 1} {oz + 4} minecraft:air', 'time set day', f'kill @e[type=minecraft:item,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': w + 54, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _w, _f in (('glide-step', glide_step), ('bed-wake', bed_wake), ('bed-hold', bed_hold)):
    BY_NAME.update({f'{_w}-{k}': {'make': _f(k), 'expect': 'an old report, does it still flag?'} for k in range(24)})
    BY_NAME.update({f'{_w}-{k}-{v}': {'make': _f(k), 'version': v, 'expect': 'an old report, does it still flag?'} for v in ('1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11') for k in range(24)})


# 12-28, 2947 ("feeding a slime with dandelions flags Hitboxes, further away Reach"). A small sulfur cube is a baby, the client still has it .49 wide. Golden dandelions and hits on its outer half
def cube_feed(seed):
    def make(client):
        r = random.Random(f'cube-feed-{seed}')
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'cube{client}'
        hit = seed % 2
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + .5} {y + 1} {oz + .5} 0 0'), (2, 'rcon', f'clear {p}'), (3, 'rcon', f'effect give {p} minecraft:weakness infinite 200 true')]
        if not hit: ev.append((3, 'rcon', f'give {p} minecraft:golden_dandelion 64'))
        t = 14
        for k in range(6):
            off, dist, at = r.uniform(.17, .225) * r.choice((-1, 1)), r.uniform(1.4, 2.6), r.uniform(.12, .38)
            if seed >= 12: off, dist, at = r.uniform(-.05, .05), r.uniform(2.5, 2.56), .12      # just in reach of its real front, that's Reach
            pitch = math.degrees(math.atan((1.62 - at) / dist))
            ev += [(t, 'rcon', f'summon minecraft:sulfur_cube {ox + .5 + off:.4f} {y + 1} {oz + .5 + dist + .245:.4f} {{NoAI:1b,Silent:1b,Size:0,Age:-24000,Health:1000f,attributes:[{{id:"minecraft:max_health",base:1000}}],Tags:["{tag}"]}}'),
                   (t + 1, 'flick', f'0 {pitch:.3f}'), (t + 12, 'lclick' if hit else 'press', '' if hit else 'use'), (t + 20, 'rcon', f'kill @e[tag={tag}]')]
            t += 26
        ev.append((t + 4, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'clear {p}', f'effect clear {p}', f'kill @e[type=minecraft:item,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 8, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


BY_NAME.update({f'cube-feed-{k}': {'make': cube_feed(k), 'expect': 'Hitboxes and Reach on 2.0 (even: golden dandelion, odd: hits), nothing with the right size'} for k in range(24)})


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


def key_mash(seed, hotbar=True, offhand=True):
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
                if rng.random() < chance and not (what == 'press swap' and not offhand):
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

# 12-28: the same keys on every client a 2.3.74 server sees, before those checks go on for all of them with the next release
KEYS_ON = ('1.8.9', '1.12.2', '1.14.4', '1.18.1', '1.21.1', '1.21.4', '1.21.8', '1.21.11')
_H = 'an honest client, nothing may flag'
for _v in (None, *KEYS_ON):
    _x = f'-{_v}' if _v else ''
    _add = {f'key-mash-{_s}{_x}': {'make': key_mash(_s, offhand=_v != '1.8.9'), 'expect': _H} for _s in range(1, 81)}
    _add |= {f'mine-wall-{_n}{_x}': {'make': (lambda c, q=_q: mine_wall(c, *q)), 'expect': _H} for _n, _q in (('sweep', (15,)), ('sweep-fast', (37,)), ('strafe', (0, True)), ('both', (15, True)))}
    _add |= {f'ride-keys-{_k.replace("oak_", "")}-{_s}{_x}': {'make': ride_keys(_k, _s), 'expect': _H} for _k in ('oak_boat', 'minecart', 'horse') for _s in (5, 6)}
    if _v:
        for _q in _add.values(): _q['version'] = _v
    BY_NAME.update(_add)


# 12-28: normal mining and building with a short step now and then. Up to 1.18.1 the client only sends a movement once it's more than 0.03, so after every
# step its eyes are a bit off from what it last sent, and RotationBreak (on by default since e6dbfab00) and RotationPlace look from there
def nudge(seed, what):
    def make(client):
        r = random.Random(f'nudge-{what}-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        wall = f'fill {ox - 7} {y + 1} {oz + 3} {ox + 7} {y + 4} {oz + 5} minecraft:stone'
        air = f'fill {ox - 7} {y + 1} {oz - 6} {ox + 7} {y + 5} {oz + 2} minecraft:air'
        item = NETH5 if what == 'mine' else 'minecraft:cobblestone 64'
        key = 'attack' if what == 'mine' else 'use'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'clear {p}'), (3, 'rcon', f'item replace entity {p} hotbar.0 with {item}'), (4, 'press', 'hotbar 0'), (4, 'rcon', wall)]
        yaw, pitch, t = r.uniform(-20, 20), r.uniform(5, 20), 6
        to = (yaw, pitch)
        for t in range(6, 226):                            # the mouse: a slow way to the next block, then it rests there
            if t % 14 == 6: to = (r.uniform(-35, 35), r.uniform(-8, 32)); step = r.uniform(1.0, 5.0)
            dy, dp = to[0] - yaw, to[1] - pitch; far = math.hypot(dy, dp)
            if far > .01:
                k = min(1.0, step / far); yaw += dy * k; pitch += dp * k; ev.append((t, 'flick', f'{yaw:.3f} {pitch:.3f}'))
        ev += [(20, 'down', key), (226, 'up', key)]
        t, side = 24, 0.0
        while t < 215:                                     # one to three ticks of a key, stays within two blocks of where it started
            n = r.randint(1, 3); k = r.choice(['left', 'right', 'forward', 'back']) if abs(side) < 1 else 'right' if side > 0 else 'left'
            side += {'left': n * .15, 'right': n * -.15}.get(k, 0); ev += [(t, 'down', k), (t + n, 'up', k)]; t += n + r.randint(7, 26)
        ev += [(k, 'rcon', wall) for k in range(60, 220, 40)] + ([(k + 1, 'rcon', air) for k in range(40, 220, 20)] if what == 'place' else []) + [(230, 'grab', 'off')]
        clean = [f'clear {p}', f'fill {ox - 8} {y + 1} {oz - 8} {ox + 8} {y + 6} {oz + 8} minecraft:air', f'kill @e[type=minecraft:item,x={ox - 14},y={y - 3},z={oz - 14},dx=28,dy=14,dz=28]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 236, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _w in ('mine', 'place'):
        for _s in range(24):
            BY_NAME[f'nudge-{_w}-{_s}' + (f'-{_v}' if _v else '')] = {'make': nudge(_s, _w), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


# 12-28: #3006 on top of the merged sprint fix (#3062). Everything from the table in its text (fuzz/dismount_sweep.py), and what never flew: a teleport to another
# world while on the seat. Sprint, get on something you don't steer, get off 20 ticks later with both keys still held
SEATS = [('stand', 'off', None), ('minecart', 'off', None)] + [('stand', 'off', (_k, _n)) for _k in ('sprint', 'sneak') for _n in (1, 2, 3)] + \
        [('stand', 'sneak', None), ('minecart', 'sneak', None), ('stand', 'sneak', 'hit'), ('stand', 'off', 'hit'), (None, 'off', None), (None, 'off', 'hit'), ('stand', 'world', None), ('minecart', 'world', None)]


def seat(vehicle, way, then):
    def make(client):
        ox, oz = fuzz.origin(client)
        p, tag, y, start = f'AidanFuzz{client}', f'dv{client}', fuzz.FLOOR_Y + 1, oz + 0.5
        vz = start - 2.5
        off = start if not vehicle else vz if vehicle == 'stand' else vz - 1
        ev = [(0, 'flick', '180.0 20.0'), (1, 'grab', 'on')]
        nether = f'execute in minecraft:the_nether run '
        if vehicle:
            what = {'stand': f'armor_stand {ox + 0.5} {y} {vz} {{Marker:1b,Invisible:1b,NoGravity:1b,Tags:["{tag}"]}}', 'minecart': f'minecart {ox + 0.5} {y} {vz} {{Rotation:[0f,0f],Tags:["{tag}"]}}'}[vehicle]
            ev += [(1, 'rcon', f'summon minecraft:{what}'), (4, 'down', 'forward'), (5, 'down', 'sprint'), (15, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]')]
            if way == 'sneak': ev += [(35, 'down', 'sneak'), (37, 'up', 'sneak')]
            elif way == 'off': ev += [(35, 'rcon', f'ride {p} dismount')]
            else: ev += [(35, 'rcon', nether + f'tp {p} {ox + 0.5} 201 {oz + 30.5} 180 20')]
        else:
            ev += [(5, 'down', 'sprint'), (35, 'down', 'forward')]
        if then == 'hit':
            ev += [(2, 'rcon', f'summon minecraft:cow {ox + 0.5} {y} {off - (4 if way == "sneak" else 5)} {{NoAI:1b,Silent:1b,Health:1f,Rotation:[0f,0f]}}'), (49, 'down', 'attack'), (51, 'up', 'attack')]
        elif then:
            ev += [(35 + then[1], 'up', 'sprint')] if then[0] == 'sprint' else [(35 + then[1], 'down', 'sneak'), (37 + then[1], 'up', 'sneak')]
        end = 110 if way == 'world' else 80
        ev += [(end, 'up', 'forward'), (end, 'up', 'sprint'), (end, 'grab', 'off')]
        lane = [('fill', (-2, 1, -32, 2, 6, -10), 'air'), ('fill', (-2, 0, -32, 2, 0, -10), 'grass_block')]
        before = [f'clear {p}', f'kill @e[type=!minecraft:player,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 34},dx=24,dy=24,dz=46]', f'kill @e[tag={tag}]']
        after = [f'kill @e[tag={tag}]']
        if way == 'world':
            before += [nether + f'forceload add {ox - 4} {oz - 34} {ox + 4} {oz + 34}', nether + f'fill {ox - 4} 200 {oz - 34} {ox + 4} 200 {oz + 34} minecraft:stone', nether + f'fill {ox - 4} 201 {oz - 34} {ox + 4} 206 {oz + 34} minecraft:air']
            after += [f'execute in minecraft:overworld run tp {p} {ox + 0.5} {y} {oz + 0.5} 0 0']
        return {'build': lane, 'effects': [], 'yaw': 180.0, 'ticks': end, 'events': sorted(ev, key=lambda e: e[0])}, before, after
    return make


for _v in (None, *KEYS_ON):
    for _s, _q in enumerate(SEATS):
        BY_NAME[f'seat-{_s}' + (f'-{_v}' if _v else '')] = {'make': seat(*_q), 'expect': 'Simulation when the server takes them off, until #3006 merges'} | ({'version': _v} if _v else {})


# 12-28: what a shield is worth after a hit it blocked. It's held up all the time, six times two hits come from the front, the second one 2 to 9 ticks after the first. Vanilla blocks both,
# a use that starts over on the server needs 5 ticks before it blocks again. How many get through is in the health the client gets
def shield_pair(seed):
    def make(client):
        r = random.Random(f'shield-pair-{seed}')
        ox, oz = fuzz.origin(client); p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        yaw, turn, gap = r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(7, 11), 2 + seed % 8
        ev = [(1, 'grab', 'on'), (8, 'down', 'forward')] + [(t, 'flick', f'{yaw + turn * t:.4f} 0') for t in range(4, 214)]
        ev += [(2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:diamond_sword'), (2, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:shield'), (2, 'rcon', f'effect give {p} minecraft:saturation 1 5 true')]
        hit = f'execute at {p} rotated as {p} rotated ~ 0 positioned ^ ^1 ^2.6 run damage {p} 3 minecraft:mob_attack at ~ ~ ~'
        ev += [(16, 'down', 'use'), (208, 'up', 'use')]
        for t in range(34, 204, 28): ev += [(t, 'rcon', hit), (t + gap, 'rcon', hit)]
        ev += [(214, 'up', 'forward'), (216, 'grab', 'off')]
        clean = [f'clear {p}', f'effect give {p} minecraft:instant_health 1 5 true', f'kill @e[type=!minecraft:player,x={ox - 14},y={y - 4},z={oz - 14},dx=28,dy=16,dz=28]']
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'shield-pair-{_s}' + (f'-{_v}' if _v else '')] = {'make': shield_pair(_s), 'expect': 'nothing: a shield that is held up'} | ({'version': _v} if _v else {})


# 12-29: the shield is held up all along and its slot gets updated twice 1 to 3 ticks apart. The client clicks again right after the first one, so after the second it has to wait up to 4 ticks.
# The server teleports them to where they are once or twice in between, the answer to that is a movement packet too. The server may never take the shield down
def shield_tp(seed):
    def make(client):
        r = random.Random(f'shield-tp-{seed}')
        ox, oz = fuzz.origin(client); p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        yaw, turn = r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(7, 11)
        ev = [(1, 'grab', 'on'), (8, 'down', 'forward')] + [(t, 'flick', f'{yaw + turn * t:.4f} 0') for t in range(4, 214)]
        ev += [(2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:diamond_sword'), (2, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:shield')]
        ev += [(16, 'down', 'use'), (208, 'up', 'use')]
        t, n = 32, 1
        while t < 196:
            gap = r.randint(1, 3)
            ev += [(t, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:shield[damage={n}]'), (t + gap, 'rcon', f'item replace entity {p} weapon.offhand with minecraft:shield[damage={n + 1}]')]
            ev += [(t + gap + d, 'rcon', f'execute as {p} at @s run tp @s ~ ~ ~') for d in r.sample(range(0, 4), r.randint(1, 2))]
            n += 2; t += r.randint(11, 16)
        ev += [(214, 'up', 'forward'), (216, 'grab', 'off')]
        clean = [f'clear {p}', f'kill @e[type=!minecraft:player,x={ox - 14},y={y - 4},z={oz - 14},dx=28,dy=16,dz=28]']
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'shield-tp-{_s}' + (f'-{_v}' if _v else '')] = {'make': shield_tp(_s), 'expect': 'nothing: a shield that is held up'} | ({'version': _v} if _v else {})


# Held in place, like a freeze or a countdown that cancels every move: the server puts them back on the same spot whenever they left it while they hold the keys.
# The client doesn't send a position when it ends a tick where the last one it sent was, a teleport in between doesn't change that
HELD_BACK = (('forward',), ('forward', 'sprint'), ('forward', 'turn'), ('back',), ('forward', 'jump'), ('forward', 'left'), ('forward', 'sneak'), ('forward', 'sprint', 'turn'))


def held_back(seed):
    def make(client):
        r = random.Random(f'held-back-{seed}')
        ox, oz = fuzz.origin(client); p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        yaw, keys = r.uniform(-180, 180), HELD_BACK[seed % len(HELD_BACK)]
        x, z, start = ox + .5, oz + .5, 20 + seed // len(HELD_BACK)
        ev = [(1, 'grab', 'on'), (3, 'rcon', f'tp {p} {x} {y} {z} {yaw:.3f} 0')]
        ev += [(t, 'rcon', f'execute as {p} at @s unless entity @s[x={x},y={y},z={z},distance=..0.0001] run tp @s {x} {y} {z}') for t in range(8, 130)]
        ev += [(start, 'down', k) for k in keys if k != 'turn'] + [(150, 'up', k) for k in keys if k != 'turn']
        if 'turn' in keys: ev += [(t, 'flick', f'{yaw + 4 * t:.4f} 0') for t in range(12, 150)]
        ev += [(156, 'grab', 'off')]
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 160, 'events': sorted(ev, key=lambda e: e[0])}, [], []
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'held-back-{_s}' + (f'-{_v}' if _v else '')] = {'make': held_back(_s), 'expect': 'nothing: they only hold the keys'} | ({'version': _v} if _v else {})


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

# 12-29: into another world and back on foot with the keys held all the way, like a portal, /spawn or a lobby. Right after it Grim can have the chunk before the client does:
# the client falls for a tick, Grim thinks it landed, and that ground stayed through the teleport that puts them back
ON_FOOT = (('forward',), ('forward', 'sprint'), ('forward', 'sprint', 'jump'), ('forward', 'left'), ('forward', 'sneak'), (), ('back',), ('forward', 'jump'))


def on_foot(seed):
    def make(client):
        ox, oz = fuzz.origin(client); p, y, keys = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, ON_FOOT[seed % len(ON_FOOT)]
        nether, wait = 'execute in minecraft:the_nether run ', seed // len(ON_FOOT)
        there = nether + f'tp {p} {ox + 0.5} 201 {oz + 0.5} 180 10'
        back = f'execute in minecraft:overworld run tp {p} {ox + 0.5} {y} {oz - 14.5} 180 10'
        ev = [(0, 'flick', '180.0 10.0'), (1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y} {oz - 14.5} 180 10')] + [(8, 'down', k) for k in keys]
        ev += [(28 + wait, 'rcon', there), (78 + wait, 'rcon', back), (128 + wait, 'rcon', there), (178 + wait, 'rcon', back)]
        # a mob right where they arrive pushes them behind the loading screen, that's a different bug
        ev += [(t + wait, 'rcon', nether + f'kill @e[type=!minecraft:player,x={ox},y=201,z={oz},distance=..60]') for t in (26, 126)]
        ev += [(228, 'up', k) for k in keys] + [(230, 'grab', 'off')]
        lane = [('fill', (-2, 1, -32, 2, 6, -4), 'air'), ('fill', (-2, 0, -32, 2, 0, -4), 'grass_block')]
        before = [f'clear {p}', nether + f'forceload add {ox - 8} {oz - 34} {ox + 8} {oz + 34}', nether + f'fill {ox - 8} 200 {oz - 34} {ox + 8} 200 {oz + 34} minecraft:stone', nether + f'fill {ox - 8} 201 {oz - 34} {ox + 8} 206 {oz + 34} minecraft:air']
        return {'build': lane, 'effects': [], 'yaw': 180.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, before, [f'execute in minecraft:overworld run tp {p} {ox + 0.5} {y} {oz + 0.5} 0 0']
    return make


for _v in (None, *KEYS_ON, '1.20.1', '1.20.4'):
    for _s in range(16):
        BY_NAME[f'on-foot-{_s}' + (f'-{_v}' if _v else '')] = {'make': on_foot(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: dying with the keys held, the server has immediate respawn on. Four deaths, always back to the same spawn point
def dying(seed):
    def make(client):
        ox, oz = fuzz.origin(client); p, y, keys = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, ON_FOOT[seed % len(ON_FOOT)]
        ev = [(0, 'flick', '180.0 10.0'), (1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y} {oz - 14.5} 180 10')] + [(8, 'down', k) for k in keys]
        ev += [(t, 'rcon', f'kill {p}') for t in (28, 78, 128, 178)]
        ev += [(t, 'rcon', 'execute in minecraft:overworld run kill @e[type=!minecraft:player,x=0,y=-60,z=0,distance=..60]') for t in (26, 76, 126, 176)]
        ev += [(228, 'up', k) for k in keys] + [(230, 'grab', 'off')]
        lane = [('fill', (-2, 1, -32, 2, 6, -4), 'air'), ('fill', (-2, 0, -32, 2, 0, -4), 'grass_block')]
        before = [f'clear {p}', f'execute in minecraft:overworld run spawnpoint {p} {ox} {y} {oz - 15} 180']
        return {'build': lane, 'effects': [], 'yaw': 180.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, before, [f'execute in minecraft:overworld run tp {p} {ox + 0.5} {y} {oz + 0.5} 0 0']
    return make


for _v in (None, *KEYS_ON, '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'dying-{_s}' + (f'-{_v}' if _v else '')] = {'make': dying(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: changing worlds into a tight spot on both sides. Ceiling block at head height (rel 2) or one above it, water in the lane or not, how far over the floor they arrive, keys
LOW = (('stone_slab[type=top]', 2, False, 0, ('forward', 'sneak')), ('stone_slab[type=top]', 2, False, 0, ('forward',)), ('stone', 2, False, 0, ('forward',)),
       ('oak_trapdoor[half=top,open=false]', 2, False, 0, ('forward',)), ('oak_trapdoor[half=top,open=false]', 2, False, 0, ('forward', 'sprint', 'jump')),
       ('stone', 3, True, 0.2, ('forward', 'jump')), ('stone', 3, True, 0.2, ('jump',)), ('stone', 3, False, 0.2, ('forward', 'jump')))


def low(seed):
    def make(client):
        ceil, at, wet, up, keys = LOW[seed % len(LOW)]; ox, oz = fuzz.origin(client); p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        nether = 'execute in minecraft:the_nether run '; there = nether + f'tp {p} {ox + 0.5} {201 + up} {oz + 0.5} 180 10'
        back = f'execute in minecraft:overworld run tp {p} {ox + 0.5} {y + up} {oz - 14.5} 180 10'
        ev = [(0, 'flick', '180.0 10.0'), (1, 'grab', 'on'), (2, 'rcon', back)] + [(8, 'down', k) for k in keys]
        ev += [(28, 'rcon', there), (78, 'rcon', back), (128, 'rcon', there), (178, 'rcon', back)]
        ev += [(228, 'up', k) for k in keys] + [(230, 'grab', 'off')]
        lane = [('fill', (-2, 1, -32, 2, 6, -4), 'glass'), ('fill', (-1, 1, -31, 1, 5, -5), 'air'), ('fill', (-2, 0, -32, 2, 0, -4), 'grass_block'), ('fill', (-1, at, -31, 1, at, -5), ceil)]
        if wet: lane.append(('fill', (-1, 1, -31, 1, 2, -5), 'water'))
        n = lambda x1, y1, z1, x2, y2, z2, b: nether + f'fill {ox + x1} {200 + y1} {oz + z1} {ox + x2} {200 + y2} {oz + z2} minecraft:{b}'
        before = [f'clear {p}', nether + f'forceload add {ox - 8} {oz - 34} {ox + 8} {oz + 34}', n(-8, 0, -34, 8, 0, 34, 'stone'), n(-8, 1, -34, 8, 6, 34, 'air'),
                  n(-2, 1, -28, 2, 6, 6, 'glass'), n(-1, 1, -27, 1, 5, 5, 'air'), n(-1, at, -27, 1, at, 5, ceil)] + ([n(-1, 1, -27, 1, 2, 5, 'water')] if wet else [])
        after = [f'execute in minecraft:overworld run tp {p} {ox + 0.5} {y} {oz + 0.5} 0 0', n(-8, 1, -34, 8, 6, 34, 'air')]
        return {'build': lane, 'effects': [], 'yaw': 180.0, 'ticks': 234, 'events': sorted(ev, key=lambda e: e[0])}, before, after
    return make


for _v in (None, *KEYS_ON, '1.20.1', '1.20.4'):
    for _s in range(len(LOW)):
        BY_NAME[f'low-{_s}' + (f'-{_v}' if _v else '')] = {'make': low(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: the same world changes, deaths and tight spots with keys like a real keyboard has them. The loading screen releases them all and they come back when it closes,
# the cases above hold them down right through it, no player can do that
def real(make_case):
    def make(client):
        sc, before, after = make_case(client)
        return sc | {'events': sorted(sc['events'] + [(1, 'screens', 'on')], key=lambda e: e[0])}, before, after
    return make


for _v in (None, *KEYS_ON, '1.20.1', '1.20.4'):
    for _f, _g in (('foot', on_foot), ('dying', dying), ('low', low)):
        for _s in range(8):
            BY_NAME[f'real-{_f}-{_s}' + (f'-{_v}' if _v else '')] = {'make': real(_g(_s)), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: let go of the keys behind the loading screen, a second later press them again. 1.21.2 to 1.21.5 clients start with an empty last sent input after a respawn,
# so nothing tells the server that the keys are up
def letgo(seed):
    def make(client):
        sc, before, after = on_foot(0)(client); keys, late = ('forward',) if seed < 4 else ('forward', 'sprint'), 1 + seed % 4
        ev = [e for e in sc['events'] if e[1] not in ('down', 'up')] + [(1, 'screens', 'on')] + [(8, 'down', k) for k in keys]
        ev += [(t + late, 'up', k) for t in (28, 78, 128, 178) for k in keys] + [(t + 30, 'down', k) for t in (28, 78, 128) for k in keys]
        return sc | {'events': sorted(ev, key=lambda e: e[0])}, before, after
    return make


for _v in (None, *KEYS_ON, '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'letgo-{_s}' + (f'-{_v}' if _v else '')] = {'make': letgo(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: his #3108's cases (tp-same-spot, tp-same-spot-look and respawn-walk from 202c40cc3) with more keys. The server teleports them to one fixed spot again and again,
# a freeze command or a region border does that. 1 also turns .1 every tick, 2 is three deaths while walking
SAME = (('forward',), ('forward',), ('forward',), ('forward', 'sprint'), ('forward', 'jump'), ('forward', 'sneak'), (), ('back', 'left'))


def same(seed):
    def make(client):
        ox, oz = fuzz.origin(client); p, keys = f'AidanFuzz{client}', SAME[seed % 8]; tp = f'tp {p} {ox + 0.5} {fuzz.FLOOR_Y + 1} {oz + 0.5}'
        if seed % 8 == 2:
            ev = [(1, 'grab', 'on'), (1, 'screens', 'on'), (10, 'down', 'forward')] + [(70 + 40 * i, 'rcon', f'kill {p}') for i in range(3)]
            ev += [(20 + 14 * i, 'look', str(90.0 * ((i + 1) % 4))) for i in range(12)] + [(195, 'up', 'forward')]
            return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 220, 'events': ev}, [], []
        ev = [(1, 'grab', 'on')] + [(10, 'down', k) for k in keys] + [(30 + i, 'rcon', tp) for i in range(12)] + [(70 + 2 * i, 'rcon', tp) for i in range(8)]
        ev += [(110 + 3 * i, 'rcon', tp) for i in range(6)] + [(150, 'up', k) for k in keys]
        if seed % 8 == 1: ev += [(29 + i, 'flick', f'{0.1 * (i % 2):.1f} 0') for i in range(100)]
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 165, 'events': sorted(ev, key=lambda e: e[0])}, [], []
    return make


for _v in (None, *KEYS_ON, '1.18.2', '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'same-{_s}' + (f'-{_v}' if _v else '')] = {'make': same(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})
for _v in ('1.18.2',):
    for _f, _g in (('foot', on_foot), ('dying', dying)):
        for _s in range(8): BY_NAME[f'real-{_f}-{_s}-{_v}'] = {'make': real(_g(_s)), 'expect': 'an honest client, nothing may flag', 'version': _v}

# 12-29: the same teleports with a wall that touches them on one side, +x is left at yaw 0
WALL = ((1, ('forward',)), (-1, ('forward',)), (1, ('forward', 'sprint')), (-1, ('forward', 'sprint')), (1, ('forward', 'left')), (-1, ('forward', 'right')), (1, ()), (1, ('forward', 'jump')))


def wall(seed):
    def make(client):
        side, keys = WALL[seed % 8]; sc, before, after = same(0)(client); ox, oz = fuzz.origin(client); p = f'AidanFuzz{client}'
        half = 0.30000001192092896      # half of .6f. At a rounded .7 the box is 1.2e-8 inside the wall and Paper takes back every step from there, 2.0 loops then
        tp = f'tp {p} {ox + 1 - half if side > 0 else ox + half!r} {fuzz.FLOOR_Y + 1} {oz + 0.5}'
        ev = [(t, a, tp if a == 'rcon' else x) for t, a, x in sc['events'] if a not in ('down', 'up')] + [(4, 'rcon', tp)] + [(10, 'down', k) for k in keys] + [(150, 'up', k) for k in keys]
        return sc | {'build': [('fill', (side, 1, -3, side, 4, 14), 'stone')], 'events': sorted(ev, key=lambda e: e[0])}, before, after
    return make


for _v in (None, *KEYS_ON, '1.18.2', '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'wall-{_s}' + (f'-{_v}' if _v else '')] = {'make': wall(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: teleported far away in the same world and back, like /spawn or /home. No loading screen there, the client walks on in chunks it doesn't have yet
def far(seed):
    def make(client):
        sc, _, _ = on_foot(seed)(client); ox, oz = fuzz.origin(client); p, y, fx = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, ox + 6000
        o = 'execute in minecraft:overworld run '; back = o + f'tp {p} {ox + 0.5} {y} {oz - 14.5} 180 10'; there = o + f'tp {p} {fx + 0.5} {y} {oz + 0.5} 180 10'
        ev = [e for e in sc['events'] if not (e[1] == 'rcon' and e[0] > 20)] + [(1, 'screens', 'on'), (28, 'rcon', there), (78, 'rcon', back), (128, 'rcon', there), (178, 'rcon', back)]
        before = [f'clear {p}', o + f'forceload add {fx - 8} {oz - 34} {fx + 8} {oz + 34}', o + f'fill {fx - 8} {y - 1} {oz - 34} {fx + 8} {y - 1} {oz + 34} minecraft:stone',
                  o + f'fill {fx - 8} {y} {oz - 34} {fx + 8} {y + 5} {oz + 34} minecraft:air']
        return sc | {'events': sorted(ev, key=lambda e: e[0])}, before, [o + f'tp {p} {ox + 0.5} {y} {oz + 0.5} 0 0']
    return make


for _v in (None, *KEYS_ON, '1.18.2', '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'real-far-{_s}' + (f'-{_v}' if _v else '')] = {'make': far(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: a hit 0 to 7 ticks after every far teleport, while the chunks aren't there yet. The knockback has to reach them and may not flag. Hits from different sides, so that
# the one before can't be mistaken for the next one
def hit(seed):
    def make(client):
        sc, before, after = far(0 if seed % 2 else 1)(client); ox, oz = fuzz.origin(client); p, y, fx = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, ox + 6000
        ev = list(sc['events'])
        for i, (t, x, z) in enumerate(((28, fx + 0.5, oz + 0.5), (78, ox + 0.5, oz - 14.5), (128, fx + 0.5, oz + 0.5), (178, ox + 0.5, oz - 14.5))):
            ev.append((t + seed % 8, 'rcon', f'damage {p} 1 minecraft:mob_attack at {x + (2 if i % 2 else -2)} {y} {z - 1}'))
        return sc | {'events': sorted(ev, key=lambda e: e[0])}, before + [f'effect give {p} minecraft:regeneration 60 3 true'], after + [f'effect clear {p}']
    return make


for _v in (None, *KEYS_ON, '1.18.2', '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'real-hit-{_s}' + (f'-{_v}' if _v else '')] = {'make': hit(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: a plugin seats them 1 to 4 ticks after every far teleport, while the chunks aren't there yet. 0 to 3 on an armor stand like GSit, 4 to 7 in a boat they drive.
# They have to stay on it until the server takes them off 25 ticks later, and nothing may flag
def seat(seed):
    def make(client):
        sc, before, after = far(0)(client); ox, oz = fuzz.origin(client); p, y, fx, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, ox + 6000, f'seat{client}'
        what, late = ('armor_stand', 'oak_boat')[seed // 4 % 2], 1 + seed % 4; ev = list(sc['events'])
        nbt = '{NoGravity:1b,Invulnerable:1b,Tags:["%s"]}' % tag
        for t, x, z in ((28, fx + 0.5, oz + 0.5), (78, ox + 0.5, oz - 14.5), (128, fx + 0.5, oz + 0.5), (178, ox + 0.5, oz - 14.5)):
            ev += [(t - 6, 'rcon', f'kill @e[tag={tag}]'), (t - 5, 'rcon', f'summon minecraft:{what} {x} {y} {z} {nbt}'), (t + late, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'),
                   (t + late + 25, 'rcon', f'ride {p} dismount')]
        return sc | {'events': sorted(ev, key=lambda e: e[0])}, [f'kill @e[tag={tag}]'] + before, after + [f'kill @e[tag={tag}]']
    return make


for _v in (None, *KEYS_ON, '1.18.2', '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'real-seat-{_s}' + (f'-{_v}' if _v else '')] = {'make': seat(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: does the server count a jump while they change worlds or respawn without jumping. The count goes to the client as chat, "JUMPS <n>" in the recording
def jumpstat(seed):
    def make(client):
        sc, before, after = real((on_foot, dying)[seed % 2](0 if seed < 4 else 1))(client); p = f'AidanFuzz{client}'
        ask = f'tellraw {p} ["JUMPS ",{{"score":{{"name":"{p}","objective":"jumps"}}}}]'
        before = before + ['scoreboard objectives add jumps minecraft.custom:minecraft.jump', f'scoreboard players set {p} jumps 0']
        return sc | {'events': sorted(sc['events'] + [(231, 'rcon', ask)], key=lambda e: e[0])}, before, after
    return make


for _v in (None, *KEYS_ON, '1.18.2', '1.20.1', '1.20.4'):
    for _s in range(8):
        BY_NAME[f'jumpstat-{_s}' + (f'-{_v}' if _v else '')] = {'make': jumpstat(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# 12-29: nightly find 6811000080. Since 1.21.9 you can sprint in shallow water. A sprint there has no gravity, so after a few ticks there's no speed down left and the client isn't on the
# ground anymore, it can't step up a slab at the end of the pool. Grim tests for ground with .0000001 down, took that for a movement down and expected the step
POOL = ('stone_slab', 'oak_stairs[facing=north]', 'stone_slab[waterlogged=true]', 'stonecutter', 'daylight_detector', 'oak_stairs[facing=east]', 'oak_trapdoor[half=bottom]', 'stone')


def pool(seed):
    def make(client):
        ox, oz = fuzz.origin(client); p, y, end = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, POOL[seed % len(POOL)]
        yaw = 180.0 if seed < len(POOL) else 180.0 - 28
        build = [('fill', (-3, 1, -14, 3, 5, 6), 'air'), ('fill', (-3, 1, -14, 3, 2, 3), 'glass'), ('fill', (-2, 1, -10, 2, 1, -2), 'water'), ('fill', (-2, 2, -13, 2, 2, 2), 'air'),
                 ('fill', (-2, 1, -1, 2, 1, 2), 'stone'), ('fill', (-2, 1, -13, 2, 1, -12), 'stone'), ('fill', (-2, 1, -11, 2, 1, -11), end)]
        ev = [(0, 'flick', f'{yaw} 10.0'), (1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 1.5} {yaw} 10'), (8, 'down', 'forward'), (8, 'down', 'sprint')]
        ev += [(120, 'down', 'jump'), (140, 'up', 'jump'), (160, 'up', 'forward'), (160, 'up', 'sprint'), (162, 'grab', 'off')]
        return {'build': build, 'effects': [], 'yaw': yaw, 'ticks': 166, 'events': sorted(ev, key=lambda e: e[0])}, [f'clear {p}'], []
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'pool-{_s}' + (f'-{_v}' if _v else '')] = {'make': pool(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def ride_off(seed):
    # 12-29, JimSpecter's 3160: get off an animal that still moves, in a corridor where nothing beside it is free, so they land right inside it and it pushes them. A move from the server's
    # last tick before that was ignored by the client (it still controlled the animal), Grim queued it and had the animal up to 3 ticks behind. seed % 4: camel, horse, donkey, camel
    def make(client):
        rng = random.Random(3_160_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'ro{client}'
        what = ('camel', 'horse', 'donkey', 'camel')[seed % 4]
        build = _PEN + [('fill', (-1, 1, -21, -1, 3, 21), 'smooth_stone'), ('fill', (2, 1, -21, 2, 3, 21), 'smooth_stone')]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 1.0} {y + 1} {oz - 16.5} 0 0'), (4, 'rcon', _runner(what, tag, ox + 1.0, y + 1, oz - 14.5))]
        t = 12
        for _ in range(6):                                      # six times: get on, ride, get off while it still moves, stand or walk inside it
            go, off, stop = t + 4, t + 4 + rng.randint(6, 12), rng.randint(-2, 3)
            ev += [(t, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'), (t + 1, 'flick', f'{rng.choice([0, 180]) + rng.uniform(-3, 3):.1f} 0.0'), (go, 'down', 'forward'),
                   (off + stop, 'up', 'forward'), (off, 'down', 'sneak'), (off + 3, 'up', 'sneak')]
            t = off + rng.randint(16, 22)
        ev.append((t + 4, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'clear {p}']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 8, 'events': short_way(sorted(ev, key=lambda e: e[0]))}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(24):
        BY_NAME[f'ride-off-{_s}' + (f'-{_v}' if _v else '')] = {'make': ride_off(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def sit_ride(seed):
    # 12-29, his vehicle PR: get on a camel that sits while W is held. It refuses to move, 2.0 always allows no input for ridden animals, a hidden tick in the PR doesn't. seed % 4: 0 1 W before
    # getting on, 2 W in the tick they get on, 3 a camel that stands. Four camels per flight, W is up again before one could stand up on the client (52 ticks)
    def make(client):
        rng = random.Random(3_142_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'si{client}'
        ev, t = [(1, 'grab', 'on')], 2
        for _ in range(4):
            on = t + rng.randint(10, 14)
            w = on - rng.randint(1, 4) if seed % 4 != 2 else on
            pose = '' if seed % 4 == 3 else 'LastPoseTick:-1L,'
            ev += [(t, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 4.5} 0 0'),
                   (t + 1, 'rcon', f'summon minecraft:camel {ox + 0.5} {y + 1} {oz + 0.5} {{{pose}Tame:1b,Invulnerable:1b,Silent:1b,equipment:{{saddle:{{id:"minecraft:saddle",count:1}}}},Tags:["{tag}"]}}'),
                   (w, 'down', 'forward'), (on, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'), (on + rng.randint(8, 24), 'up', 'forward'),
                   (on + 30, 'down', 'sneak'), (on + 33, 'up', 'sneak'), (on + 38, 'rcon', f'kill @e[tag={tag}]')]
            t = on + 41
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'sit-ride-{_s}' + (f'-{_v}' if _v else '')] = {'make': sit_ride(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def cart_mount(seed):
    # 12-29, from the review of the change in his vehicle PR: sit in a minecart (the server moves it), then get on a pig (even seeds) or strider (odd) that runs, with the stick in hand.
    # After the cart Grim took the first look on the pig for a second tick without control
    def make(client):
        rng = random.Random(29_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'cm{client}'
        what, stick = ('pig', 'carrot_on_a_stick') if seed % 2 == 0 else ('strider', 'warped_fungus_on_a_stick')
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 3.5} 0 0'), (3, 'press', 'hotbar 0'), (2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'),
              (4, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz + 0.5)), (4, 'rcon', f'summon minecraft:minecart {ox + 3.5} {y + 1} {oz - 3.5} {{Tags:["{tag}c"]}}')]
        ev += [(t, 'rcon', f'damage @e[tag={tag},limit=1] 1 minecraft:generic') for t in (8, 22, 72, 86, 136, 150)]
        for start in (16, 80, 144):
            on = start + rng.randint(8, 22)
            ev += [(on - rng.randint(4, 8), 'rcon', f'ride {p} mount @e[tag={tag}c,limit=1]'), (on, 'rcon', f'ride {p} dismount'), (on, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'),
                   (on + 32, 'down', 'sneak'), (on + 36, 'up', 'sneak')]
        ev.append((212, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={tag}c]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': 216, 'events': short_way(ev)}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'cart-mount-{_s}' + (f'-{_v}' if _v else '')] = {'make': cart_mount(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def near_boats(seed):
    # 12-29, ManInMyVan in #on-topic: how small can the room next to boats get? What an honest player does around them ON FOOT: walk and sprint along them, step onto them, jump onto and off
    # them, stand on them while they get pushed. seed % 4: 0 boats in a row on the ground, 1 boats two high, 2 boats on water, 3 shulkers next to and under them. Nothing may flag, and the
    # playback prints how far they were from the prediction
    def make(client):
        rng = random.Random(30_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'nb{client}', seed % 4
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')]
        if kind == 2: build += [('fill', (-6, 0, -4, 6, 0, 8), 'water'), ('fill', (-6, -1, -4, 6, -1, 8), 'smooth_stone')]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 6.5} 0 0')]
        what = ('oak_boat', 'spruce_boat', 'bamboo_raft', 'birch_boat')
        for i in range(6):                                                     # a field of them to walk into, two blocks apart, some touching
            x, z = ox + rng.choice([-1.2, -0.2, 0.5, 1.2, 2.0]), oz - 2.5 + i * rng.choice([1.3, 1.7, 2.1])
            thing = 'shulker' if kind == 3 and i % 2 else what[i % 4]
            nbt = f'{{Rotation:[{rng.randint(0, 359)}f,0f],Tags:["{tag}"]}}' if thing != 'shulker' else f'{{NoAI:{rng.randint(0, 1)}b,Silent:1b,Invulnerable:1b,Tags:["{tag}"]}}'
            ev.append((4, 'rcon', f'summon minecraft:{thing} {x:.2f} {y + 1} {z:.2f} {nbt}'))
            if kind == 1 and i % 2 == 0: ev.append((6, 'rcon', f'summon minecraft:{what[(i + 1) % 4]} {x:.2f} {y + 2} {z:.2f} {{Tags:["{tag}"]}}'))
        t = 16
        for leg in range(5):                                                   # there and back, mostly forward, some strafing, jumping now and then
            yaw = 0 if leg % 2 == 0 else 180
            ev += [(t, 'flick', f'{yaw + rng.uniform(-14, 14):.1f} {rng.uniform(0, 25):.1f}'), (t + 1, 'down', 'forward')]
            if rng.random() < .5: ev += [(t + 1, 'down', 'sprint'), (t + 26, 'up', 'sprint')]
            for _ in range(rng.randint(0, 4)):
                j = t + rng.randint(2, 28); ev += [(j, 'down', 'jump'), (j + rng.randint(1, 5), 'up', 'jump')]
            if rng.random() < .5: s, k = t + rng.randint(3, 18), rng.choice(['left', 'right']); ev += [(s, 'down', k), (s + rng.randint(3, 9), 'up', k)]
            if rng.random() < .3: s = t + rng.randint(4, 20); ev += [(s, 'down', 'sneak'), (s + 6, 'up', 'sneak')]
            ev += [(t + 32, 'up', 'forward')]; t += rng.randint(36, 42)
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(32):
        BY_NAME[f'near-boats-{_s}' + (f'-{_v}' if _v else '')] = {'make': near_boats(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def boat_roof(seed):
    # 12-29, ManInMyVan in #on-topic about the room near boats: "and colliding with it like a roof". On foot under boats that lie across a lane one block wide: walk, sprint and jump into them from
    # below, also where the roof starts and ends. seed % 4: 0 the roof is 2 blocks above the floor, 1 2.5, 2 3, 3 shulkers at 2 or 3. Nothing may flag
    def make(client):
        rng = random.Random(32_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'br{client}', seed % 4
        high = (2, 2.5, 3, rng.choice([2, 3]))[kind]
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')]
        for x in (-1, 1):
            build.append(('fill', (x, 1, -5, x, 3 if high == 3 or kind == 3 else 2, 8), 'smooth_stone'))
            if high == 2.5: build.append(('fill', (x, 3, -5, x, 3, 8), 'smooth_stone_slab'))
            if kind == 3 and high == 3: build.append(('fill', (x, 4, -5, x, 4, 8), 'smooth_stone'))
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 6.5} 0 0')]
        what = ('oak_boat', 'spruce_boat', 'bamboo_raft', 'birch_boat')
        z = oz - 4.0
        for i in range(8):
            if kind == 3: ev.append((4, 'rcon', f'summon minecraft:shulker {ox + 0.5} {y + 1 + high} {int(z) + 0.5} {{NoAI:{rng.randint(0, 1)}b,Silent:1b,Invulnerable:1b,AttachFace:4b,Tags:["{tag}"]}}'))
            else: ev.append((4, 'rcon', f'summon minecraft:{what[i % 4]} {ox + 0.5 + rng.uniform(-.15, .15):.2f} {y + 1.05 + high} {z:.2f} {{Rotation:[{rng.randint(0, 359)}f,0f],Tags:["{tag}"]}}'))
            z += rng.choice([1.4, 1.4, 2.1, 2.8])
        t = 16
        for leg in range(5):                                                   # there and back below them. Half of the legs with jump held, that's how people run through low tunnels
            yaw = 0 if leg % 2 == 0 else 180
            ev += [(t, 'flick', f'{yaw + rng.uniform(-5, 5):.1f} {rng.uniform(0, 25):.1f}'), (t + 1, 'down', 'forward')]
            if rng.random() < .7: ev += [(t + 1, 'down', 'sprint'), (t + 31, 'up', 'sprint')]
            if rng.random() < .5: ev += [(t + 3, 'down', 'jump'), (t + 31, 'up', 'jump')]
            else:
                for _ in range(rng.randint(2, 5)):
                    j = t + rng.randint(2, 28); ev += [(j, 'down', 'jump'), (j + rng.randint(1, 5), 'up', 'jump')]
            if rng.random() < .3: s = t + rng.randint(4, 20); ev += [(s, 'down', 'sneak'), (s + 6, 'up', 'sneak')]
            ev += [(t + 32, 'up', 'forward')]; t += rng.randint(36, 42)
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


def in_boat(seed):
    # 12-29, the second half of ManInMyVan's answer: "the boat pushing you around while you're inside of the collision box". Somebody puts boats right on top of them, six times.
    # seed % 4: 0 while they stand still, 1 while they walk, 2 in water one block deep, 3 two or three boats at once in a sprint with jumps. Nothing may flag
    def make(client):
        rng = random.Random(33_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'ib{client}', seed % 4
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')]
        if kind == 2: build += [('fill', (-8, 0, -8, 8, 0, 8), 'water'), ('fill', (-8, -1, -8, 8, -1, 8), 'smooth_stone')]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 4.5} 0 0')]
        what = ('oak_boat', 'spruce_boat', 'bamboo_raft', 'birch_boat')
        t = 14
        for leg in range(6):
            yaw = 0 if leg % 2 == 0 else 180
            ev.append((t, 'flick', f'{yaw + rng.uniform(-20, 20):.1f} {rng.uniform(0, 25):.1f}'))
            at = t + rng.randint(3, 12)
            for i in range(rng.randint(2, 3) if kind == 3 else 1):
                ev.append((at + i, 'rcon', f'execute at {p} run summon minecraft:{what[(leg + i) % 4]} ~{rng.uniform(-.6, .6):.2f} ~ ~{rng.uniform(-.6, .6):.2f} {{Rotation:[{rng.randint(0, 359)}f,0f],Tags:["{tag}"]}}'))
            go = (at + rng.randint(6, 14)) if kind == 0 else t + 1              # standing still first, then they walk out of it
            ev += [(go, 'down', 'forward'), (t + 31, 'up', 'forward')]
            if kind == 3 or rng.random() < .3: ev += [(go, 'down', 'sprint'), (t + 31, 'up', 'sprint')]
            for _ in range(rng.randint(2, 4) if kind == 3 else rng.randint(0, 2)):
                j = t + rng.randint(2, 28); ev += [(j, 'down', 'jump'), (j + rng.randint(1, 4), 'up', 'jump')]
            ev.append((t + 33, 'rcon', f'kill @e[tag={tag}]')); t += rng.randint(37, 42)
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        for _n, _f in (('boat-roof', boat_roof), ('in-boat', in_boat)):
            BY_NAME[f'{_n}-{_s}' + (f'-{_v}' if _v else '')] = {'make': _f(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def boat_ram(seed):
    # 12-30, ManInMyVan in #on-topic: "does the boat moving into you push you differently than normal entities? i.e. one player rides a boat into another player". A boat slides over blue ice into a
    # player, six times, .4 to 2 blocks a tick. seed % 4: 0 they stand still, 1 they walk at it, 2 they jump, 3 somebody sits in it. Nothing may flag
    def make(client):
        rng = random.Random(34_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'rm{client}', seed % 4
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'blue_ice'), ('fill', (-2, 0, -2, 2, 0, 2), 'smooth_stone')]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0')]
        what = ('oak_boat', 'spruce_boat', 'bamboo_raft', 'birch_boat')
        t = 14
        for hit in range(6):
            side = rng.choice([1, -1]); speed = rng.choice([.4, .8, 1.3, 2.0]); away = 8 if speed > .5 else 4
            rider = ',Passengers:[{id:"minecraft:zombie",NoAI:1b,Silent:1b,Tags:["%s"]}]' % tag if kind == 3 else ''
            ev.append((t, 'flick', f'{(180 if side > 0 else 0) + rng.uniform(-15, 15):.1f} {rng.uniform(0, 20):.1f}'))   # they look at where it comes from
            ev.append((t + 1, 'rcon', f'execute at {p} run summon minecraft:{what[hit % 4]} ~{rng.uniform(-.7, .7):.2f} ~ ~{away * side} {{Motion:[0.0,0.0,{-speed * side}],Rotation:[{rng.randint(0, 359)}f,0f],Tags:["{tag}"]{rider}}}'))
            there = t + 2 + int(away / speed)                                  # about when it arrives
            if kind == 1 or kind == 3 and hit % 2: ev += [(max(t + 2, there - 8), 'down', 'forward'), (there + 6, 'up', 'forward')]
            if kind == 2: ev += [(max(t + 2, there - rng.randint(1, 7)), 'down', 'jump'), (there + rng.randint(0, 6), 'up', 'jump')]
            ev.append((there + 16, 'rcon', f'kill @e[tag={tag}]')); ev.append((there + 17, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5}'))
            t = there + 22
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'boat-ram-{_s}' + (f'-{_v}' if _v else '')] = {'make': boat_ram(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def near_ride(seed):
    # 12-29, second half of near-boats: the same field of boats and shulkers, but riding over and between them. seed % 4: horse, camel (steps up 1.5), pig with its stick, strider with its stick
    def make(client):
        rng = random.Random(31_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'nr{client}'
        what, stick = (('horse', None), ('camel', None), ('pig', 'carrot_on_a_stick'), ('strider', 'warped_fungus_on_a_stick'))[seed % 4]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz - 10.5} 0 0'), (3, 'press', 'hotbar 0'), (4, 'rcon', _runner(what, tag, ox + 0.5, y + 1, oz - 8.5))]
        if stick: ev.append((2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:{stick}'))
        kinds = ('oak_boat', 'spruce_boat', 'bamboo_raft', 'birch_boat')
        for i in range(8):
            x, z = ox + rng.choice([-1.4, -0.4, 0.5, 1.4, 2.4]), oz - 4.5 + i * rng.choice([1.4, 1.9, 2.4])
            thing = 'shulker' if seed % 8 >= 4 and i % 2 else kinds[i % 4]
            nbt = f'{{Rotation:[{rng.randint(0, 359)}f,0f],Tags:["{tag}b"]}}' if thing != 'shulker' else f'{{NoAI:{rng.randint(0, 1)}b,Silent:1b,Invulnerable:1b,Tags:["{tag}b"]}}'
            ev.append((4, 'rcon', f'summon minecraft:{thing} {x:.2f} {y + 1} {z:.2f} {nbt}'))
        ev += [(14, 'rcon', f'ride {p} mount @e[tag={tag},limit=1]'), (16, 'flick', '0.0 0.0')]
        t = 20
        for leg in range(5):                                                   # there and back over them. Pigs and striders walk by themselves, the others with W
            yaw = 0 if leg % 2 == 0 else 180
            ev.append((t, 'flick', f'{yaw + rng.uniform(-12, 12):.1f} 0.0'))
            if not stick:
                ev += [(t + 1, 'down', 'forward'), (t + 30, 'up', 'forward')]
                if rng.random() < .5: j = t + rng.randint(4, 14); ev += [(j, 'down', 'jump'), (j + rng.randint(4, 12), 'up', 'jump')]
            t += rng.randint(34, 40)
        ev += [(t, 'down', 'sneak'), (t + 4, 'up', 'sneak'), (t + 8, 'grab', 'off')]
        clean = [f'kill @e[tag={tag}]', f'kill @e[tag={tag}b]', f'clear {p}']
        return {'build': _PEN, 'effects': [], 'yaw': 0.0, 'ticks': t + 11, 'events': short_way(sorted(ev, key=lambda e: e[0]))}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(24):
        BY_NAME[f'near-ride-{_s}' + (f'-{_v}' if _v else '')] = {'make': near_ride(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def piston_ride(seed):
    # 12-30, issue 3171: the room next to a piston may not survive a teleport. An honest player on foot on top of and next to moving pistons, standing, walking and jumping.
    # seed % 4: 0 a floor of pistons goes up and down under them, 1 pistons push them from the side, 2 the floor has slime on it and throws them up, 3 shulkers open and close under them. Nothing may flag
    def make(client):
        rng = random.Random(35_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'pr{client}', seed % 4
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')]
        power, off, top = f'{ox - 4} {y} {oz - 4} {ox + 4} {y} {oz + 4}', 'smooth_stone', 2
        if kind in (0, 2): build.append(('fill', (-4, 1, -4, 4, 1, 4), 'piston[facing=up]'))
        if kind == 2: build.append(('fill', (-4, 2, -4, 4, 2, 4), 'slime_block')); top = 3
        if kind == 1:
            build += [('fill', (-8, 1, -2, 8, 2, -2), 'piston[facing=south]'), ('fill', (-8, 1, 2, 8, 2, 2), 'smooth_stone')]
            power, top = f'{ox - 8} {y + 1} {oz - 3} {ox + 8} {y + 2} {oz - 3}', 1
        if kind == 3: top = 2
        ev = [(1, 'grab', 'on')]
        if kind == 3: ev += [(2, 'rcon', f'summon minecraft:shulker {ox + i + 0.5} {y + 1} {oz + k + 0.5} {{NoAI:1b,Silent:1b,Invulnerable:1b,Tags:["{tag}"]}}') for i in (-1, 0, 1) for k in (-1, 0, 1)]
        ev.append((6, 'rcon', f'tp {p} {ox + 0.5 - (5 if kind == 1 else 0)} {y + top} {oz + 0.5} {-90 if kind == 1 else 0} 0'))
        t, up = 16, False
        while t < 176:
            up = not up
            if kind == 3: ev.append((t, 'rcon', f'execute as @e[tag={tag}] run data merge entity @s {{Peek:{100 if up else 0}b}}'))
            else: ev.append((t, 'rcon', f'fill {power} minecraft:{"redstone_block" if up else off if kind != 1 else "air"}'))
            t += rng.randint(5, 16)
        t = 20
        while t < 170:                                                         # short walks in every direction, about half of the time standing still
            if rng.random() < .55:
                d = rng.randint(3, 12); ev += [(t, 'flick', f'{(-90 if kind == 1 else 0) + rng.choice([0, 180, 90, -90]) * (kind != 1) + rng.uniform(-30, 30):.1f} {rng.uniform(0, 30):.1f}'), (t + 1, 'down', 'forward'), (t + 1 + d, 'up', 'forward')]
            if rng.random() < .4: j = t + rng.randint(1, 8); ev += [(j, 'down', 'jump'), (j + rng.randint(1, 4), 'up', 'jump')]
            if rng.random() < .2: j = t + rng.randint(1, 6); ev += [(j, 'down', 'sneak'), (j + rng.randint(3, 8), 'up', 'sneak')]
            t += rng.randint(15, 22)
        ev.append((186, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'fill {power} minecraft:{"air" if kind == 1 else off}']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 190, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(32):
        BY_NAME[f'piston-ride-{_s}' + (f'-{_v}' if _v else '')] = {'make': piston_ride(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def hit_walk(seed):
    # 12-30, issue 3171: knockback from before a teleport may not come back after it, and the one after it has to count. Somebody walks, sprints, jumps and sneaks around and gets hit from every side,
    # seed % 2: 1 every third one is a wind charge. Nothing may flag
    def make(client):
        rng = random.Random(36_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 0'), (3, 'rcon', f'effect give {p} minecraft:resistance 60 4 true')]
        t, i = 16, 0
        while t < 190:
            a = rng.uniform(0, 6.283); x, z = 1.5 * math.cos(a), 1.5 * math.sin(a); i += 1
            if seed % 2 and i % 3 == 0: ev.append((t, 'rcon', f'execute at {p} run summon minecraft:wind_charge ~{x:.2f} ~1.5 ~{z:.2f} {{Motion:[0.0d,-0.8d,0.0d]}}'))
            else: ev.append((t, 'rcon', f'execute at {p} run damage {p} 1 minecraft:mob_attack at ~{x:.2f} ~ ~{z:.2f}'))
            t += rng.randint(11, 22)
        t = 12
        while t < 185:
            d = rng.randint(6, 16); ev += [(t, 'flick', f'{rng.uniform(-180, 180):.1f} {rng.uniform(0, 30):.1f}'), (t + 1, 'down', 'forward'), (t + d, 'up', 'forward')]
            if rng.random() < .5: ev += [(t + 1, 'down', 'sprint'), (t + d, 'up', 'sprint')]
            if rng.random() < .5: j = t + rng.randint(1, d); ev += [(j, 'down', 'jump'), (j + rng.randint(1, 5), 'up', 'jump')]
            if rng.random() < .2: ev += [(t + 2, 'down', 'sneak'), (t + d - 1, 'up', 'sneak')]
            t += d + rng.randint(1, 6)
        ev.append((204, 'grab', 'off'))
        clean = [f'effect clear {p}']
        return {'build': [('fill', (-20, 0, -20, 20, 0, 20), 'smooth_stone')], 'effects': [], 'yaw': 0.0, 'ticks': 208, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(32):
        BY_NAME[f'hit-walk-{_s}' + (f'-{_v}' if _v else '')] = {'make': hit_walk(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})
for _v in KEYS_ON:                                                             # the edge and slime ones for every client there is
    for _n, _f in (('speed-bridge', speed_bridge), ('bridge', bridge), ('swift-bridge', swift_bridge), ('slime-rows', slime_rows), ('slime-step', slime_step), ('edge-mix', edge_mix)):
        for _s in range(16): BY_NAME.setdefault(f'{_n}-{_s}-{_v}', {'make': _f(_s), 'version': _v, 'expect': 'the same as on 26.3'})


def rel_tp(make_one, seed):
    # 12-30, PR 3173 forgets the speed an edge holds back on every teleport. One that keeps the player's speed (/tp @s ~ ~ ~) leaves it there. The bridging scenarios with one of those every 6 to 14 ticks
    def make(client):
        rng = random.Random(37_224_000 + seed); p = f'AidanFuzz{client}'
        sc, before, after = make_one(client); sc = dict(sc); ev = list(sc['events']); t = 20
        while t < sc['ticks'] - 8: ev.append((t, 'rcon', f'execute as {p} at {p} run tp @s ~ ~ ~')); t += rng.randint(6, 14)
        sc['events'] = sorted(ev, key=lambda e: e[0]); return sc, before, after
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        for _n, _f in (('rel-bridge', speed_bridge), ('rel-edge', bridge)):
            BY_NAME[f'{_n}-{_s}' + (f'-{_v}' if _v else '')] = {'make': rel_tp(_f(_s), _s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def held_walk(seed):
    # 12-30, PR 3173: press against an edge while sneaking for 8 to 20 ticks, no position goes out in that time, then the next row is there and they walk on. A build with the test hook resyncs them once per hold.
    # seed % 4: 0 stone, 1 speed 2, 2 packed ice, 3 diagonal and they let go of sneak for a bit once the row is there
    def make(client):
        r = random.Random(38_224_000 + seed); how = seed % 4
        ox, oz = fuzz.origin(client); p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        block = 'packed_ice' if how == 2 else 'stone'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 4} {oz - 5.5} 0 0'), (12, 'down', 'sneak'), (16, 'down', 'forward')]
        t, z = 34, -5
        while t < 210 and z < 8:
            t += r.randint(8, 20); n = r.randint(1, 2)
            ev.append((t, 'rcon', f'fill {ox - 1} {y + 3} {oz + z} {ox + 5} {y + 3} {oz + z + n - 1} minecraft:{block}')); z += n
            if how == 3: side = ('left', 'right')[len(ev) % 2]; ev += [(t - 5, 'down', side), (t + 4, 'up', side), (t + 5, 'up', 'sneak'), (t + 7, 'down', 'sneak')]
            t += {0: 16, 1: 11, 2: 26, 3: 13}[how] * n + r.randint(0, 3)
        ev += [(t + 2, 'up', k) for k in ('forward', 'sneak')] + [(t + 4, 'grab', 'off')]
        clean = [f'fill {ox - 3} {y + 1} {oz - 10} {ox + 7} {y + 6} {oz + 10} minecraft:air']
        return {'build': [('fill', (-1, 3, -9, 5, 3, -6), block)], 'effects': [('speed', 1)] if how == 1 else [], 'yaw': 0.0, 'ticks': t + 6, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'held-walk-{_s}' + (f'-{_v}' if _v else '')] = {'make': held_walk(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def shulker_wall(seed):
    # 12-30, before the room next to boats and shulkers gets smaller: in End cities they sit on the walls, so the lid opens sideways into you, near-boats only had them on the floor. On foot right next to
    # them, pressing against them, standing and jumping there while they open and close. seed % 4: 0 one wall of them, two high, 1 both walls, one block between the open lids, 2 on the ceiling right over
    # the head, 3 real ones with AI on the walls and the floor, they shoot (levitation). Nothing may flag
    def make(client):
        rng = random.Random(39_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, tag, kind = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'sw{client}', seed % 4
        build, spots = [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')], []   # spots: x, y, z and the side they hold on to (0 below, 1 above, 4 west, 5 east)
        for z in range(-5, 7):
            for h in (1, 2):
                if kind != 2 and rng.random() < .7: spots.append((-2, h, z, 4))
                if kind in (1, 3) and rng.random() < .7: spots.append((2, h, z, 5))
            if kind == 2 and rng.random() < .8: spots.append((0, 3, z, 1))
        if kind == 2: build.append(('fill', (-1, 4, -7, 1, 4, 8), 'smooth_stone'))
        else: build += [('fill', (-3, 1, -7, -3, 4, 8), 'smooth_stone'), ('fill', (3, 1, -7, 3, 4, 8), 'smooth_stone')]
        build += [('fill', (-3, 1, -7, 3, 4, -7), 'smooth_stone'), ('fill', (-3, 1, 8, 3, 4, 8), 'smooth_stone')]      # both ends shut, in the first version they walked off before a lid got to them
        if kind == 3: build.append(('fill', (-3, 5, -7, 3, 5, 8), 'smooth_stone')); spots += [(0, 1, z, 0) for z in (-3, 1, 5)]
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + (0.5 if kind == 2 else -0.65):.2f} {y + 1} {oz + rng.uniform(-5.0, -3.5):.2f} 0 0'), (2, 'rcon', f'effect give {p} minecraft:resistance 60 4 true')]
        for i, (x, h, z, face) in enumerate(spots):
            ev.append((3 + i // 5, 'rcon', f'summon minecraft:shulker {ox + x + 0.5} {y + h} {oz + z + 0.5} {{NoAI:{int(kind != 3)}b,Silent:1b,Invulnerable:1b,AttachFace:{face}b,Tags:["{tag}","{tag}{"ab"[i % 2]}"]}}'))
        if kind != 3:
            for g in 'ab':                                                     # half of them each, a lid takes 20 ticks to open all the way
                t, up = rng.randint(14, 24), False
                while t < 200: up = not up; ev.append((t, 'rcon', f'execute as @e[tag={tag}{g}] run data merge entity @s {{Peek:{100 if up else 0}b}}')); t += rng.randint(6, 26)
        t = 16
        for leg in range(5):                                                   # there and back, leaning into the wall with the shulkers
            lean = rng.uniform(-8, 8) if kind == 2 else rng.uniform(12, 55) * (1 if kind == 0 else rng.choice([1, -1]))
            ev.append((t, 'flick', f'{lean if leg % 2 == 0 else 180 - lean:.1f} {rng.uniform(0, 25):.1f}'))
            a, end = t + 1, t + 33
            while a < end - 2:                                                 # some steps, then they stand there for a bit
                e = min(a + rng.randint(4, 14), end); ev += [(a, 'down', 'forward'), (e, 'up', 'forward')]
                if rng.random() < .35: ev += [(a, 'down', 'sprint'), (e, 'up', 'sprint')]
                a = e + rng.randint(2, 9)
            for _ in range(rng.randint(0, 3)):
                j = t + rng.randint(2, 28); ev += [(j, 'down', 'jump'), (j + rng.randint(1, 5), 'up', 'jump')]
            if rng.random() < .3: s = t + rng.randint(4, 20); ev += [(s, 'down', 'sneak'), (s + 6, 'up', 'sneak')]
            t += rng.randint(36, 42)
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]', f'effect clear {p}']
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(32):
        BY_NAME[f'shulker-wall-{_s}' + (f'-{_v}' if _v else '')] = {'make': shulker_wall(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


def corner_start(seed):
    # 12-30: two blocks exactly equally far away. Plugins teleport people to whole coordinates (a spawn at x.0 z.0), that's the corner of four blocks. The four aren't the same kind, then they walk off, sprint
    # or jump. Eight teleports per run, a new mix every time. seed % 4: 0 packed ice and stone, 1 blue ice and stone, 2 soul sand and stone, 3 slime and stone. Nothing may flag
    def make(client):
        rng = random.Random(40_224_000 + seed)
        ox, oz = fuzz.origin(client)
        p, y, odd = f'AidanFuzz{client}', fuzz.FLOOR_Y, ('packed_ice', 'blue_ice', 'soul_sand', 'slime_block')[seed % 4]
        ev, t = [(1, 'grab', 'on')], 6
        for _ in range(8):
            mix = [odd, 'smooth_stone', rng.choice([odd, 'smooth_stone']), rng.choice([odd, 'smooth_stone'])]; rng.shuffle(mix)
            for (dx, dz), b in zip(((-1, -1), (-1, 0), (0, -1), (0, 0)), mix): ev.append((t, 'rcon', f'setblock {ox + dx} {y} {oz + dz} minecraft:{b}'))
            yaw = rng.choice([0, 45, 90, 135, 180, -45, -90, -135]) if rng.random() < .5 else rng.randint(-179, 179)
            ev.append((t + 2, 'rcon', f'tp {p} {ox}.0 {y + 1} {oz}.0 {yaw} 10')); go = t + 6 + rng.randint(0, 4)
            ev += [(go, 'down', 'forward'), (go + 11, 'up', 'forward')]
            if rng.random() < .4: ev += [(go, 'down', 'sprint'), (go + 11, 'up', 'sprint')]
            if rng.random() < .25: ev += [(go, 'down', 'jump'), (go + 2, 'up', 'jump')]
            t = go + 15
        ev.append((t + 2, 'grab', 'off'))
        clean = [f'fill {ox - 1} {y} {oz - 1} {ox} {y} {oz} minecraft:smooth_stone']
        return {'build': [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 5, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(32):
        BY_NAME[f'corner-start-{_s}' + (f'-{_v}' if _v else '')] = {'make': corner_start(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


for _v in KEYS_ON:                                                             # 12-30, issue 3175: mobs, cobwebs and ladders for every client there is
    for _n, _f in (('crowd-wall', crowd_wall), ('web-climb', web_climb), ('web-hop', web_hop)):
        for _s in range(16): BY_NAME.setdefault(f'{_n}-{_s}-{_v}', {'make': _f(_s), 'version': _v, 'expect': 'the same as on 26.3'})


# 01-01: what the review bot said about the Timer PR (3183). For a build with forced lag spikes: Timer cancels a movement now and then, and every other check still has to see that tick.
# They start and stop sprinting all the time and right click with a stick on every tick. An honest client, only the forced Timer flags may show up
def sprint_clicks(seed):
    def make(client):
        r = random.Random(f'sprint-clicks-{seed}')
        ox, oz = fuzz.origin(client)
        p, yaw, turn = f'AidanFuzz{client}', r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(2, 5)
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'item replace entity {p} weapon.mainhand with minecraft:stick'), (8, 'down', 'sprint')]
        ev += [(t, 'flick', f'{yaw + turn * t:.4f} 0') for t in range(4, 210)] + [(t, 'press', 'use') for t in range(12, 208)]
        t = 10
        while t < 200:
            a, b = r.randint(1, 3), r.randint(1, 3)
            ev += [(t, 'down', 'forward'), (t + a, 'up', 'forward')]; t += a + b
        ev += [(210, 'up', 'sprint'), (212, 'grab', 'off')]
        clean = [f'clear {p}']
        return {'build': [], 'effects': [], 'yaw': yaw, 'ticks': 216, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(16):
        BY_NAME[f'sprint-clicks-{_s}' + (f'-{_v}' if _v else '')] = {'make': sprint_clicks(_s), 'expect': 'an honest client, only forced Timer flags'} | ({'version': _v} if _v else {})


# 01-01: hits with a mouse that never rests, for the look they get checked with when Timer cancels a movement. Stands in front of a pig, the mouse goes back and
# forth over it the whole time and clicks every third tick wherever it is, one to three ticks of a strafe key now and then. Nothing but forced Timer flags
def turn_hits(seed):
    def make(client):
        r = random.Random(f'turn-hit-{seed}')
        ox, oz = fuzz.origin(client)
        p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y, f'th{client}'
        pig = f'{{NoAI:1b,Silent:1b,Health:900f,attributes:[{{id:"minecraft:max_health",base:900}}],DeathLootTable:"minecraft:empty",Tags:["{tag}"]}}'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} 0 28'), (3, 'rcon', f'summon minecraft:pig {ox + 0.5} {y + 1} {oz + 2.7} {pig}')]
        yaw, to, step = 0.0, r.choice([-1, 1]) * r.uniform(12, 24), r.uniform(3, 9)
        for t in range(8, 214):
            yaw += max(-step, min(step, to - yaw)); ev.append((t, 'flick', f'{yaw:.2f} {28 + 3 * math.sin(t / 7):.2f}'))
            if abs(to - yaw) < .01: to, step = -math.copysign(r.uniform(12, 24), to), r.uniform(3, 9)
            if t % 3 == seed % 3: ev.append((t, 'lclick', ''))
        t, side = 20, 0
        while t < 205:
            n = r.randint(1, 3); k = r.choice(['left', 'right']) if not side else 'right' if side > 0 else 'left'
            side += n if k == 'left' else -n; side = 0 if abs(side) < 2 else side; ev += [(t, 'down', k), (t + n, 'up', k)]; t += n + r.randint(8, 24)
        ev.append((216, 'grab', 'off'))
        clean = [f'kill @e[tag={tag}]']
        return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 220, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(24):
        BY_NAME[f'turn-hit-{_s}' + (f'-{_v}' if _v else '')] = {'make': turn_hits(_s), 'expect': 'an honest client, only forced Timer flags'} | ({'version': _v} if _v else {})


# 01-02, issue 3187 and the simulator: somebody gets a cobweb put on them and it is broken again a moment later, while they stand, walk, sprint or jump, like in a fight.
# A jump in one is .021 high, clients before 1.18.2 don't send that. An honest client, nothing may flag
def web_trap(seed):
    def make(client):
        r = random.Random(f'web-trap-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        gone = f'fill {ox - 12} {y + 1} {oz - 12} {ox + 12} {y + 5} {oz + 12} minecraft:air replace minecraft:cobweb'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} {r.uniform(-180, 180):.1f} 0')]
        t = 18
        while t < 300:
            keys = r.choice([(), (), ('forward',), ('forward',), ('back',), ('left',), ('right',), ('forward', 'sprint'), ('forward', 'left')])
            stay = r.randint(6, 40)                                            # how long the cobweb is there
            on = t + r.randint(3, 8); off = on + stay
            ev += [(t, 'down', k) for k in keys] + [(off + r.randint(0, 6), 'up', k) for k in keys]
            at = [(0, 0)] if r.random() < .6 else [(0, 0), (0, 1)] if r.random() < .7 else [(0, 1)]
            ev += [(on, 'rcon', f'execute at {p} run setblock ~{dx} ~{dy} ~ minecraft:cobweb keep') for dx, dy in at] + [(off, 'rcon', gone)]
            if r.random() < .25: ev.append((on - r.randint(1, 3), 'down', 'jump')); ev.append((on + r.randint(4, 20), 'up', 'jump'))   # held from before
            else:
                j = on + r.randint(3, 8)
                while j < off: n = r.choice([1, 2, 3, 3, 9]); ev += [(j, 'down', 'jump'), (j + n, 'up', 'jump')]; j += n + r.randint(5, 16)
            if r.random() < .3: ev.append((on + r.randint(2, 12), 'flick', f'{r.uniform(-180, 180):.1f} {r.uniform(-20, 40):.1f}'))
            t = off + r.randint(10, 18)
            ev.append((t - 4, 'rcon', f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} {r.uniform(-180, 180):.1f} 0'))
        ev += [(t + 2, 'up', k) for k in ('jump', 'sprint', 'forward', 'back', 'left', 'right')] + [(t + 4, 'grab', 'off')]
        return {'build': [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 8, 'events': sorted(ev, key=lambda e: e[0])}, [gone], [gone]
    return make


for _v in (None, *KEYS_ON):
    for _s in range(24):
        BY_NAME[f'web-trap-{_s}' + (f'-{_v}' if _v else '')] = {'make': web_trap(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})

# A cobweb in the air: they fall into it, sink (walking and jumping in there) and drop out of it once somebody breaks it
def web_drop(seed):
    def make(client):
        r = random.Random(f'web-drop-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        gone = f'fill {ox - 2} {y} {oz - 2} {ox + 2} {y + 6} {oz + 2} minecraft:air replace minecraft:cobweb'
        ev = [(1, 'grab', 'on')]
        t = 6
        while t < 300:
            high = r.choice([1, 2, 2]); low = high - (r.random() < .4)          # blocks above the floor, 2 drops them 3 at most
            ev += [(t, 'rcon', f'fill {ox - 1} {y + low} {oz - 1} {ox + 1} {y + high} {oz + 1} minecraft:cobweb'),
                   (t + 3, 'rcon', f'tp {p} {ox + 0.5} {y + high + r.choice([1, 2, 2])} {oz + 0.5} {r.uniform(-180, 180):.1f} 0')]
            on = t + 14; off = on + r.randint(4, 45) if seed < 12 else t + 3 + r.randint(6, 18)     # from 12 on it breaks right after they fell in
            if seed >= 12: on = t + 5
            keys = r.choice([(), (), (), ('forward',), ('forward',), ('back',), ('left',), ('forward', 'sprint')])
            ev += [(on, 'down', k) for k in keys] + [(off + r.randint(0, 8), 'up', k) for k in keys] + [(off, 'rcon', gone)]
            if r.random() < .5:
                j = on + r.randint(1, 8)
                while j < off: n = r.choice([1, 2, 3, 9]); ev += [(j, 'down', 'jump'), (j + n, 'up', 'jump')]; j += n + r.randint(4, 14)
            if r.random() < .3: ev.append((on + r.randint(1, 10), 'flick', f'{r.uniform(-180, 180):.1f} {r.uniform(-20, 40):.1f}'))
            t = off + r.randint(16, 24)
        ev += [(t + 2, 'up', k) for k in ('jump', 'sprint', 'forward', 'back', 'left', 'right')] + [(t + 4, 'grab', 'off')]
        return {'build': [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 8, 'events': sorted(ev, key=lambda e: e[0])}, [gone], [gone]
    return make


for _v in (None, *KEYS_ON):
    for _s in range(24):
        BY_NAME[f'web-drop-{_s}' + (f'-{_v}' if _v else '')] = {'make': web_drop(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


# 01-02: berry bushes slow so little that 0.03 can hide it. In and out of rows of them (age 0, those don't hurt) on foot, sprinting, jumping and sneaking, and every fourth time one gets put on somebody standing still
def bush_walk(seed):
    def make(client):
        r = random.Random(f'bush-walk-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
        bush = 'sweet_berry_bush[age=0]'
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'grass_block')]
        for i in range(26):
            x, z, n = r.randint(-10, 8), r.randint(-10, 8), r.randint(0, 3)
            if -5 < x < 2 and -5 < z < 2: continue
            build.append(('fill', (x, 1, z, x + n, 1, z) if i % 2 else (x, 1, z, x, 1, z + n), bush))
        home = lambda: f'tp {p} {ox + 0.5} {y + 1} {oz + 0.5} {r.uniform(-180, 180):.1f} 10'
        gone = f'fill {ox - 13} {y + 1} {oz - 13} {ox + 13} {y + 1} {oz + 13} minecraft:air replace minecraft:sweet_berry_bush'
        ev = [(1, 'grab', 'on'), (2, 'rcon', home())]
        t, n = 14, 0
        while t < 290:
            n += 1
            if n % 4 == 0:
                ev += [(t, 'rcon', home()), (t + 9, 'rcon', f'execute at {p} run setblock ~ ~ ~ minecraft:{bush} keep'), (t + 13, 'down', r.choice(['jump', 'jump', 'forward']))]
                ev += [(t + 15, 'up', 'jump'), (t + 15, 'up', 'forward'), (t + 24, 'rcon', f'setblock {ox} {y + 1} {oz} minecraft:air')]
                t += 28
                continue
            d = r.randint(8, 24)
            ev += [(t, 'flick', f'{r.uniform(-180, 180):.1f} 10.0'), (t + 1, 'down', 'forward'), (t + d, 'up', 'forward')]
            if r.random() < .5: ev += [(t + 1, 'down', 'sprint'), (t + d, 'up', 'sprint')]
            if r.random() < .5: j = t + r.randint(1, d - 2); ev += [(j, 'down', 'jump'), (j + r.randint(1, 5), 'up', 'jump')]
            if r.random() < .25: ev += [(t + 2, 'down', 'sneak'), (t + d - 1, 'up', 'sneak')]
            t += d + r.randint(1, 6)
        ev += [(t + 2, 'up', k) for k in ('jump', 'sprint', 'sneak', 'forward')] + [(t + 4, 'grab', 'off')]
        return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': t + 8, 'events': sorted(ev, key=lambda e: e[0])}, [gone], [gone]
    return make


# 01-02: hit while they stand, jump or sink in a cobweb, some of those break at the same time
def web_hit(seed):
    def make(client):
        r = random.Random(f'web-hit-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        gone = f'fill {ox - 6} {y} {oz - 6} {ox + 6} {y + 6} {oz + 6} minecraft:air replace minecraft:cobweb'
        ev = [(1, 'grab', 'on'), (2, 'rcon', f'effect give {p} minecraft:resistance 60 4 true')]
        t = 6
        while t < 290:
            air = r.random() < .6; high = r.choice([1, 2]) if air else 0
            ev += [(t, 'rcon', f'fill {ox - 1} {y + high} {oz - 1} {ox + 1} {y + high} {oz + 1} minecraft:cobweb'),
                   (t + 3, 'rcon', f'tp {p} {ox + 0.5} {y + high + (r.choice([1, 2]) if air else 0)} {oz + 0.5} {r.uniform(-180, 180):.1f} 0')]
            on = t + (12 if air else 8); off = on + r.randint(8, 30)
            keys = r.choice([(), (), ('forward',), ('back',), ('forward', 'sprint')])
            ev += [(on, 'down', k) for k in keys] + [(off + r.randint(0, 6), 'up', k) for k in keys]
            if r.random() < .4: j = on + r.randint(1, 5); ev += [(j, 'down', 'jump'), (j + r.randint(1, 4), 'up', 'jump')]
            for _ in range(r.choice([1, 1, 2])):
                a = r.uniform(0, 6.283); ev.append((on + r.randint(2, off - on + 1), 'rcon', f'execute at {p} run damage {p} 1 minecraft:mob_attack at ~{1.5 * math.cos(a):.2f} ~ ~{1.5 * math.sin(a):.2f}'))
            ev.append((off, 'rcon', gone)); t = off + r.randint(16, 24)
        ev += [(t + 2, 'up', k) for k in ('jump', 'sprint', 'forward', 'back')] + [(t + 4, 'grab', 'off')]
        clean = [gone, f'effect clear {p}']
        return {'build': [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone')], 'effects': [], 'yaw': 0.0, 'ticks': t + 8, 'events': sorted(ev, key=lambda e: e[0])}, clean, clean
    return make


for _v in (None, *KEYS_ON):
    for _s in range(12):
        for _n, _f in (('bush-walk', bush_walk), ('web-hit', web_hit)):
            BY_NAME[f'{_n}-{_s}' + (f'-{_v}' if _v else '')] = {'make': _f(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})


# 01-02: standing in a doorway or at the end of a tunnel two blocks high, the head barely under the lower part (.01 to .14), and then forward and jump in the same tick. The roof stops the jump at .2 and that tick already leaves it.
# seed % 3: 0 both keys at once, 1 forward a tick or two before, 2 stopped just now
def door_jump(seed):
    def make(client):
        r = random.Random(f'door-jump-{seed}')
        ox, oz = fuzz.origin(client)
        p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
        ev = [(1, 'grab', 'on')]
        t = 4
        while t < 300:
            o = r.uniform(.01, .14); x = r.uniform(-.9, 1.9); k = seed % 3
            ev.append((t, 'rcon', f'tp {p} {ox + x:.4f} {y} {oz - .3 + o + (.35 if k == 2 else 0):.4f} {180 + r.uniform(-25, 25):.1f} 0'))
            j = t + 14
            if k == 2: ev += [(j - 5, 'down', 'forward'), (j - 3, 'up', 'forward')]
            f = j - (r.choice([1, 2]) if k == 1 else 0)
            ev += [(f, 'down', 'forward'), (j, 'down', 'jump'), (j + r.randint(1, 3), 'up', 'jump'), (j + r.randint(4, 9), 'up', 'forward')]
            t = j + r.randint(14, 18)
        ev += [(t + 2, 'up', q) for q in ('jump', 'forward')] + [(t + 4, 'grab', 'off')]
        build = [('fill', (-12, 0, -12, 12, 0, 12), 'smooth_stone'), ('fill', (-3, 3, 0, 3, 3, 3), 'stone')]
        return {'build': build, 'effects': [], 'yaw': 180.0, 'ticks': t + 8, 'events': sorted(ev, key=lambda e: e[0])}, [], []
    return make


for _v in (None, *KEYS_ON):
    for _s in range(12):
        BY_NAME[f'door-jump-{_s}' + (f'-{_v}' if _v else '')] = {'make': door_jump(_s), 'expect': 'an honest client, nothing may flag'} | ({'version': _v} if _v else {})
