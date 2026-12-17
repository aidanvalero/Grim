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


def piston_arm(client, facing):
    # 12-03, lowercase's 1.8.9 piston report: walk into the side of an extended piston's arm, in the gap between its
    # head and its base. The arm is 8 pixels wide on north, south and east heads in 1.7 and 1.8 and 4 from 1.9 (the
    # 1.8.8, 1.9.4, 1.11.2, 1.12.2 and 26.3 code), and grim had north at 4 on 1.8 and east at 8 on every version. A
    # redstone block under the base extends it and keeps it out
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    if facing == 'east':      # head at (3, 1, 2), arm along x: walk south into its side
        (sx, sz), yaw = (3.25, 1.0), 0.0
    else:                     # north, head at (2, 1, 1), arm along z: walk east into its side
        (sx, sz), yaw = (1.0, 1.75), -90.0
    ev = [(3, 'rcon', f'tp {p} {ox + sx} {fuzz.FLOOR_Y + 1} {oz + sz} {yaw} 0'), (6, 'flick', f'{yaw} 0'),
          (12, 'down', 'forward'), (52, 'up', 'forward')]
    # 12-03 night: where the player stood, in the client's chat log (rcon output isn't logged), and that the head was
    # there, so a run that flags nothing shows whether the client reached the arm at all
    hx, hz = (3, 2) if facing == 'east' else (2, 1)
    ev += [(10, 'rcon', f'execute if block {ox + hx} {fuzz.FLOOR_Y + 1} {oz + hz} minecraft:piston_head run say HEAD {facing} ok')]
    for t in (11, 25, 35, 50):
        ev += [(t, 'rcon', f'execute store result score {p} px run data get entity {p} Pos[0] 1000'),
               (t, 'rcon', f'execute store result score {p} pz run data get entity {p} Pos[2] 1000'),
               (t, 'rcon', f'tellraw @a ["POS t{t} ",{{"score":{{"name":"{p}","objective":"px"}}}}," ",'
                           f'{{"score":{{"name":"{p}","objective":"pz"}}}}]')]
    sc = {'build': [('set', (2, 0, 2), 'redstone_block'), ('set', (2, 1, 2), f'piston[facing={facing}]')],
          'effects': [], 'yaw': yaw, 'ticks': 60, 'events': ev}
    return sc, ['scoreboard objectives add px dummy', 'scoreboard objectives add pz dummy'], []


def pos_log(p, ticks):
    # where the player stood, in the client's chat log (rcon output isn't logged), x y z in thousandths
    ev = []
    for t in ticks:
        ev += [(t, 'rcon', f'execute store result score {p} px run data get entity {p} Pos[0] 1000'),
               (t, 'rcon', f'execute store result score {p} py run data get entity {p} Pos[1] 1000'),
               (t, 'rcon', f'execute store result score {p} pz run data get entity {p} Pos[2] 1000'),
               (t, 'rcon', f'tellraw @a ["POS t{t} ",{{"score":{{"name":"{p}","objective":"px"}}}}," ",'
                           f'{{"score":{{"name":"{p}","objective":"py"}}}}," ",{{"score":{{"name":"{p}","objective":"pz"}}}}]')]
    return ev


POS_BEFORE = ['scoreboard objectives add px dummy', 'scoreboard objectives add py dummy', 'scoreboard objectives add pz dummy']


def piston_pull_lily(client, pull=True):
    # 12-11, Wesley1808's issue 3085: a lily pad on a water source and a sticky piston two blocks from it, so the piston
    # can only pull it. A piston never pulls a block that breaks when pushed, so the pad stays (the server says so in the
    # log), but 2.0 reads no reaction for lily_pad (it starts a line of the DESTROY list, and that list's split glues it
    # onto lily_of_the_valley) and pulls it in its own copy of the world. Then the client walks south over the pad.
    # pull=False is the same walk with the piston never powered
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    y = fuzz.FLOOR_Y + 1
    yaw = 0.0                                   # south along x = 3.5, over the pad at (3, 1, 3)
    ev = [(3, 'rcon', f'tp {p} {ox + 3.5} {y} {oz + 0.5} {yaw} 0'), (6, 'flick', f'{yaw} 0')]
    if pull:                                    # a redstone block behind the base extends it, taking it away retracts it
        ev += [(8, 'rcon', f'setblock {ox} {y} {oz + 3} minecraft:redstone_block'),
               (14, 'rcon', f'setblock {ox} {y} {oz + 3} minecraft:air')]
    ev += [(18, 'rcon', f'execute if block {ox + 3} {y} {oz + 3} minecraft:lily_pad run say LILY c{client} stayed ok'),
           (20, 'down', 'forward'), (46, 'up', 'forward')]
    ev += pos_log(p, (19, 32, 45))
    sc = {'build': [('set', (3, 0, 3), 'water'), ('set', (3, 1, 3), 'lily_pad'),
                    ('set', (1, 1, 3), 'sticky_piston[facing=east]')],
          'effects': [], 'yaw': yaw, 'ticks': 56, 'events': ev}
    return sc, POS_BEFORE, []


def fluid_walk_in(client):
    # 12-04: 26.4 drops the fluid update LivingEntity.checkFallDamage runs during movement (26.3: `if (!isInWater())
    # updateFluidInteraction()`, gone in 26.4-rc-1), and packetevents reports a protocol past 26.3 as 26.3, so on a via
    # server grim runs one fluid update more than a 26.4 client. No public via has 26.4 yet, so this sizes it mirrored:
    # real 26.3 clients against test/fluid-update-mirror, which skips the update for 26.3. Walk from dry grass into the
    # thin end of a flowing water channel (source at z 9, flowing toward -z, last water at z 2), against the current
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    build = [('fill', (-2, 1, 1, -2, 2, 10), 'glass'), ('fill', (2, 1, 1, 2, 2, 10), 'glass'),
             ('fill', (-2, 1, 10, 2, 2, 10), 'glass'), ('set', (0, 1, 9), 'water')]
    # the water needs 35 ticks to spread 7 blocks, so the walk starts at 45
    ev = [(3, 'rcon', f'tp {p} {ox + 0.5} {y} {oz - 3.5} 0 0'), (6, 'flick', '0.0 0.0'),
          (40, 'rcon', f'execute if block {ox} {y} {oz + 2} minecraft:water run say WATER edge ok'),
          (45, 'down', 'forward'), (95, 'up', 'forward')] + pos_log(p, (44, 65, 75, 85, 98))
    sc = {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 100, 'events': ev}
    return sc, POS_BEFORE, []


def fluid_lava_stand(client):
    # 12-04, same mirror as fluid_walk_in: standing still in flowing lava. 26.3 pushes twice a tick there (the extra
    # update fires every tick since lava never counts as water), 26.4 once (26.4 snapshot 8 clients, no keys: .0070 a
    # tick on 26.3, .0047 on 26.4). Overworld lava spreads a block every 30 ticks, so the player waits off to the side
    # until it reaches z 1 (2 from the source), then is put in it for 60 ticks with fire resistance
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    ev = [(3, 'rcon', f'tp {p} {ox + 0.5} {y} {oz - 5.5} 0 0'), (6, 'flick', '0.0 0.0'),
          (95, 'rcon', f'execute if block {ox} {y} {oz + 1} minecraft:lava run say LAVA ok'),
          (100, 'rcon', f'tp {p} {ox + 0.5} {y} {oz + 1.5} 0 0')] + pos_log(p, (104, 120, 140, 160))
    sc = {'build': [('set', (0, 1, 3), 'lava')], 'effects': [('fire_resistance', 0)], 'yaw': 0.0, 'ticks': 162,
          'events': ev}
    return sc, POS_BEFORE, []


def pose_log(p, client, ticks):
    # whether the server has the player in the 0.6 tall crawl box: none of their box reaches the block above their feet
    ev = []
    for t in ticks:
        vol, me = f'execute at {p} positioned ~-0.5 ~1 ~-0.5', f'@a[name={p},dx=0,dy=0,dz=0]'
        ev += [(t, 'rcon', f'{vol} unless entity {me} run say POSE c{client} t{t} crawl'),
               (t, 'rcon', f'{vol} if entity {me} run say POSE c{client} t{t} stand')]
    return ev


def gsit_crawl(client, crawl, frames=()):
    # 12-04, issue 2843's baseline on an honest client: GSit's crawl keeps an invisible shulker over the player (sent
    # to them alone, moved on every step) so their client can't stand up. Started the way a player does it, GSit's
    # double sneak while looking down (a plugin command under `execute as` from rcon keeps the console as its sender on
    # Paper, so /crawl can't be run for them), and ended with its get up sneak. 40 ticks south, a turn, 40 ticks west.
    # The control keeps every look and key but the sneaks, so it walks the same timeline standing
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    ev = [(3, 'rcon', f'tp {p} {ox + 4.5} {y} {oz - 5.5} 0 0'), (6, 'flick', '0.0 80.0'), (24, 'flick', '0.0 0.0'),
          (30, 'down', 'forward'), (70, 'up', 'forward'), (72, 'look', '90.0'), (78, 'down', 'forward'),
          (118, 'up', 'forward')]
    if crawl:
        ev += [(14, 'down', 'sneak'), (16, 'up', 'sneak'), (18, 'down', 'sneak'), (20, 'up', 'sneak'),
               (122, 'down', 'sneak'), (124, 'up', 'sneak')]
    # frames: one long frame at each of these ticks (the client stops that long, then runs the ticks it missed at
    # once), what a slow machine does. A run with one can trip Timer and be voided, its flags are in voided.jsonl
    ev += [(t, 'freeze', str(ms)) for t, ms in frames]
    ev += pose_log(p, client, (12, 28, 60, 100, 120, 132)) + pos_log(p, (29, 71, 119, 134))
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 136, 'events': ev}
    # GSit ends a crawl on any teleport: one in place afterwards, so a crawl a missed key left running can't reach the next run
    return sc, POS_BEFORE, [f'execute as {p} at @s run tp @s ~ ~ ~'] if crawl else []


def gsit_crawl_slab(client):
    # 12-04, #2843: the same crawl on bottom slabs. On a block the player stands partway up, GSit puts its shulker a
    # block higher and opens its lid down to meet them, so this is the case where the lid moves. 2.5 blocks along the
    # slabs, then off their end onto the floor, where the lid closes and the box comes down a block
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    ev = [(3, 'rcon', f'tp {p} {ox + 4.5} {y + 0.5} {oz - 5.5} 0 0'), (6, 'flick', '0.0 80.0'),
          (14, 'down', 'sneak'), (16, 'up', 'sneak'), (18, 'down', 'sneak'), (20, 'up', 'sneak'), (24, 'flick', '0.0 0.0'),
          (40, 'down', 'forward'), (130, 'up', 'forward'), (134, 'down', 'sneak'), (136, 'up', 'sneak')]
    ev += pose_log(p, client, (12, 38, 70, 128, 144)) + pos_log(p, (39, 70, 100, 131, 146))
    sc = {'build': [('fill', (4, 1, -6, 4, 1, -4), 'smooth_stone_slab')], 'effects': [], 'yaw': 0.0, 'ticks': 148, 'events': ev}
    return sc, POS_BEFORE, [f'execute as {p} at @s run tp @s ~ ~ ~']


def gsit_crawl_roof(client):
    # 12-04, #2843: jumping into the box while crawling (it is the ceiling, so each jump stops 0.4 up), then under a
    # real one block high roof, where GSit takes its shulker away and the blocks hold the crawl, and out the far side
    # where it comes back
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    ev = [(3, 'rcon', f'tp {p} {ox + 4.5} {y} {oz - 4.5} 0 0'), (6, 'flick', '0.0 80.0'),
          (14, 'down', 'sneak'), (16, 'up', 'sneak'), (18, 'down', 'sneak'), (20, 'up', 'sneak'), (24, 'flick', '0.0 0.0'),
          (30, 'down', 'forward'), (40, 'down', 'jump'), (42, 'up', 'jump'), (52, 'down', 'jump'), (54, 'up', 'jump'),
          (170, 'up', 'forward'), (174, 'down', 'sneak'), (176, 'up', 'sneak')]
    ev += pose_log(p, client, (12, 28, 60, 110, 168, 184)) + pos_log(p, (29, 41, 43, 60, 110, 171, 186))
    sc = {'build': [('fill', (4, 2, -2, 4, 2, 0), 'stone')], 'effects': [], 'yaw': 0.0, 'ticks': 188, 'events': ev}
    return sc, POS_BEFORE, [f'execute as {p} at @s run tp @s ~ ~ ~']


def gsit_crawl_walking(client, getup='sneak'):
    # 12-04, #2843: into the crawl and out of it without stopping. W is down the whole time, so the tick the box
    # arrives and the tick it goes are both ticks the player is moving on: slow from the tick they are under it, full
    # speed again from the tick after it is gone. getup='tp': the crawl is ended by a teleport in place instead of the
    # sneak (GSit ends it on any teleport). With the sneak the player is crouching on the tick the box goes, slow
    # either way. With the teleport nothing slows them, they walk at full speed from the tick they have stood up
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    ev = [(3, 'rcon', f'tp {p} {ox + 4.5} {y} {oz - 5.5} 0 0'), (6, 'flick', '0.0 80.0'), (8, 'down', 'forward'),
          (14, 'down', 'sneak'), (16, 'up', 'sneak'), (18, 'down', 'sneak'), (20, 'up', 'sneak'), (24, 'flick', '0.0 0.0'),
          (130, 'up', 'forward')]
    ev += [(90, 'down', 'sneak'), (92, 'up', 'sneak')] if getup == 'sneak' else [(90, 'rcon', f'execute as {p} at @s run tp @s ~ ~ ~')]
    ev += pose_log(p, client, (12, 28, 60, 88, 100, 128)) + pos_log(p, (13, 29, 89, 101, 131))
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 134, 'events': ev}
    return sc, POS_BEFORE, [f'execute as {p} at @s run tp @s ~ ~ ~']


def box_shulker(client, peek):
    # 12-04, #2843: a shulker with no AI is what plugins use as a solid box. One on the floor in the player's way:
    # walk into its side, jump onto it holding forward, across the top and off the far side. With peek its lid starts
    # open, so it is two blocks tall and there is no getting onto it: into its side, then it is told to close while
    # the player still leans on it, and the same jump after
    ox, oz = fuzz.origin(client)
    p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, f'box{client}'
    nbt = f'{{NoAI:1b,Silent:1b,Invulnerable:1b,PersistenceRequired:1b,Peek:{peek}b,Tags:["{tag}"]}}'
    ev = [(3, 'rcon', f'tp {p} {ox + 0.5} {y} {oz - 3.5} 0 0'), (6, 'flick', '0.0 0.0'),
          (8, 'rcon', f'execute if entity @e[tag={tag}] run say BOX c{client} peek {peek} ok'), (30, 'down', 'forward')]
    jump = 60
    if peek:
        ev += [(60, 'rcon', f'data merge entity @e[tag={tag},limit=1] {{Peek:0b}}')]
        jump = 100
    ev += [(jump, 'down', 'jump'), (jump + 3, 'up', 'jump'), (jump + 40, 'up', 'forward')]
    ev += pos_log(p, (29, 58, jump - 2, jump + 12, jump + 42))
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': jump + 46, 'events': ev}
    # peaceful would take the shulker straight back out, and it is in place 2 s before the first key
    # 12-04: off peaceful slimes spawn on the flat world and hit the players (15 deaths in run 47397724676, and the
    # flags that came with them), so nothing may spawn by itself while the world is on easy. The rule's name changed
    # with the versions, the ones this server doesn't have just answer with an error
    before = POS_BEFORE + ['gamerule spawn_mobs false', 'gamerule spawn_monsters false', 'gamerule doMobSpawning false',
                           'difficulty easy', 'kill @e[type=minecraft:slime]', f'kill @e[tag={tag}]',
                           f'summon minecraft:shulker {ox + 0.5} {y} {oz + 0.5} {nbt}']
    # moved away before it dies: a dying shulker is there for a second, and the next run starts by standing on this spot
    return sc, before, [f'execute as @e[tag={tag}] at @s run tp @s ~ ~ ~-24', f'kill @e[tag={tag}]']


def box_shulker_top(client, mode):
    # 12-04, #2843, from review: on top of a shulker with no AI when its box changes under the player's feet. Up
    # onto it from the side, sneaking so the far edge holds them, then standing there. 'lid': it opens under them
    # (a block up in a second) and closes again. 'gone': it is moved away and they drop to the floor
    ox, oz = fuzz.origin(client)
    p, y, tag = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1, f'box{client}'
    nbt = f'{{NoAI:1b,Silent:1b,Invulnerable:1b,PersistenceRequired:1b,Peek:0b,Tags:["{tag}"]}}'
    box = f'@e[tag={tag},limit=1]'
    ev = [(3, 'rcon', f'tp {p} {ox + 0.5} {y} {oz - 2.5} 0 0'), (6, 'flick', '0.0 0.0'),
          (8, 'rcon', f'execute if entity @e[tag={tag}] run say BOX c{client} top {mode} ok'),
          (20, 'down', 'forward'), (40, 'down', 'jump'), (43, 'up', 'jump'), (46, 'down', 'sneak'), (60, 'up', 'forward')]
    if mode == 'lid':
        ev += [(70, 'rcon', f'data merge entity {box} {{Peek:100b}}'), (100, 'rcon', f'data merge entity {box} {{Peek:0b}}'),
               (130, 'up', 'sneak'), (132, 'down', 'forward'), (150, 'up', 'forward')]
        logs, ticks = (62, 95, 126, 152), 156
    else:
        ev += [(70, 'rcon', f'execute as {box} at @s run tp @s ~ ~ ~-16'), (90, 'up', 'sneak')]
        logs, ticks = (62, 68, 92), 100
    ev += pos_log(p, logs)
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': ticks, 'events': ev}
    before = POS_BEFORE + ['gamerule spawn_mobs false', 'gamerule spawn_monsters false', 'gamerule doMobSpawning false',
                           'difficulty easy', 'kill @e[type=minecraft:slime]', f'kill @e[tag={tag}]',
                           f'summon minecraft:shulker {ox + 0.5} {y} {oz + 0.5} {nbt}']
    return sc, before, [f'execute as @e[tag={tag}] at @s run tp @s ~ ~ ~-24', f'kill @e[tag={tag}]']


# Third party plugins a case needs, by release and sha256 (fuzz/plugins.py puts them into the staged server, only for
# the cases that name them). 'config' is a file from the jar written into plugins/ with the given edits
PLUGINS = {
    # GSit 3.8.0 (2026-11-04, GPL-3.0, github.com/gecolay/GSit), the newest release, with its 26.3 module. Its own
    # config with double sneak crawling on and 2 s between the two presses, so a slow CI tick can't miss the window
    'gsit': {'jar': 'GSit-3.8.0.jar', 'url': 'https://github.com/gecolay/GSit/releases/download/3.8.0/GSit-3.8.0.jar',
             'sha256': '669820b42047eac476ec754142c682dca4f396e0b84f178e7959cf236e64cc4a',
             'config': ('config.yml', 'GSit/config.yml', [('double-sneak: false', 'double-sneak: true'),
                                                         ('double-sneak-time: 400', 'double-sneak-time: 2000')])},
}
# the same GSit with 'layers: 2', nine boxes in a 3x3 over the player. It writes the same config file, so its cases go
# in a run of their own
PLUGINS['gsit-3x3'] = dict(PLUGINS['gsit'], config=('config.yml', 'GSit/config.yml', PLUGINS['gsit']['config'][2] + [('layers: 1', 'layers: 2')]))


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
BY_NAME.update({
    'piston-east-arm': {'make': lambda c: piston_arm(c, 'east'),
                        'expect': 'Phase and Simulation on 2.0 until the piston arm fix, 0 after'},
    'piston-north-arm': {'make': lambda c: piston_arm(c, 'north'), 'expect': '0 on every build, the 26.3 control'},
    'piston-north-arm-1.8.9': {'make': lambda c: piston_arm(c, 'north'), 'version': '1.8.9',
                               'expect': 'Simulation on 2.0 until the piston arm fix, 0 after'},
    'piston-east-arm-1.8.9': {'make': lambda c: piston_arm(c, 'east'), 'version': '1.8.9',
                              'expect': '0 on every build, the 1.8.9 control'},
    'piston-pull-lily': {'make': piston_pull_lily,
                         'expect': 'Simulation and GroundSpoof on 2.0 until the piston list fix, 0 after (issue 3085)'},
    'piston-pull-lily-control': {'make': lambda c: piston_pull_lily(c, False),
                                 'expect': '0 on every build: the same walk, the piston never powered'},
    'fluid-water-walk-in': {'make': fluid_walk_in,
                            'expect': '0 on 2.0, Simulation on test/fluid-update-mirror if one fluid update is over the threshold'},
    'fluid-lava-stand': {'make': fluid_lava_stand,
                         'expect': '0 on 2.0, Simulation on test/fluid-update-mirror if one fluid update is over the threshold'},
    'gsit-crawl': {'make': lambda c: gsit_crawl(c, True), 'plugins': ['gsit'],
                   'expect': '0 on every build: an honest client crawling with GSit (issue 2843 baseline)'},
    # the same two legs with a 300 ms frame in the middle of each: what a long frame costs a player on their feet,
    # and whether crawling under the box changes that
    'gsit-crawl-frames': {'make': lambda c: gsit_crawl(c, True, ((50, 300), (98, 300))), 'plugins': ['gsit'],
                          'expect': 'the same as gsit-crawl-control-frames on a build that checks crawlers (#2843)'},
    'gsit-crawl-control-frames': {'make': lambda c: gsit_crawl(c, False, ((50, 300), (98, 300))), 'plugins': ['gsit'],
                                  'expect': 'what a 300 ms frame costs a walking player on that build'},
    'gsit-crawl-slab': {'make': gsit_crawl_slab, 'plugins': ['gsit'],
                        'expect': '0 on every build: the crawl on slabs, where GSit opens the lid (#2843)'},
    'gsit-crawl-roof': {'make': gsit_crawl_roof, 'plugins': ['gsit'],
                        'expect': '0 on every build: jumping into the box, then under a real roof and out (#2843)'},
    'gsit-crawl-walking': {'make': gsit_crawl_walking, 'plugins': ['gsit'],
                           'expect': '0 on every build: into the crawl and out of it with W held (#2843)'},
    'gsit-crawl-tp': {'make': lambda c: gsit_crawl_walking(c, 'tp'), 'plugins': ['gsit'],
                      'expect': '0 on every build: W held, the crawl ended by a teleport in place, no sneak (#2843)'},
    'box-shulker': {'make': lambda c: box_shulker(c, 0), 'expect': '0 on every build: into, onto and off a shulker with no AI (#2843)'},
    'box-shulker-open': {'make': lambda c: box_shulker(c, 100),
                         'expect': '0 on every build: against a no AI shulker whose lid starts open and closes (#2843)'},
    'gsit-crawl-control': {'make': lambda c: gsit_crawl(c, False), 'plugins': ['gsit'],
                           'expect': '0 on every build: the same looks and keys without the crawl'},
})


# 12-04, #2843 on older clients through ViaBackwards: a shulker is on the block grid from 1.17 on and sat on a block
# position from its metadata before that, so 1.14.4 is here to see what an old client does with the same box
for _v in ('1.21.8', '1.18.1', '1.14.4'):
    BY_NAME.update({
        f'gsit-crawl-{_v}': {'make': lambda c: gsit_crawl(c, True), 'plugins': ['gsit'], 'version': _v,
                             'expect': f'0 on every build: gsit-crawl on a {_v} client (#2843)'},
        f'gsit-crawl-walking-{_v}': {'make': gsit_crawl_walking, 'plugins': ['gsit'], 'version': _v,
                                     'expect': f'0 on every build: gsit-crawl-walking on a {_v} client (#2843)'},
        f'gsit-crawl-tp-{_v}': {'make': lambda c: gsit_crawl_walking(c, 'tp'), 'plugins': ['gsit'], 'version': _v,
                                'expect': f'0 on every build: gsit-crawl-tp on a {_v} client (#2843)'},
        f'gsit-crawl-slab-{_v}': {'make': gsit_crawl_slab, 'plugins': ['gsit'], 'version': _v,
                                  'expect': f'0 on every build: gsit-crawl-slab on a {_v} client (#2843)'},
        f'gsit-crawl-roof-{_v}': {'make': gsit_crawl_roof, 'plugins': ['gsit'], 'version': _v,
                                  'expect': f'0 on every build: gsit-crawl-roof on a {_v} client (#2843)'},
        f'gsit-crawl-control-{_v}': {'make': lambda c: gsit_crawl(c, False), 'plugins': ['gsit'], 'version': _v,
                                     'expect': f'0 on every build: gsit-crawl-control on a {_v} client'},
        f'box-shulker-top-lid-{_v}': {'make': lambda c: box_shulker_top(c, 'lid'), 'version': _v,
                                      'expect': f'0 on every build: box-shulker-top-lid on a {_v} client (#2843)'},
        f'box-shulker-top-gone-{_v}': {'make': lambda c: box_shulker_top(c, 'gone'), 'version': _v,
                                       'expect': f'0 on every build: box-shulker-top-gone on a {_v} client (#2843)'},
        f'box-shulker-{_v}': {'make': lambda c: box_shulker(c, 0), 'version': _v,
                              'expect': f'0 on every build: box-shulker on a {_v} client (#2843)'},
        f'box-shulker-open-{_v}': {'make': lambda c: box_shulker(c, 100), 'version': _v,
                                   'expect': f'0 on every build: box-shulker-open on a {_v} client (#2843)'},
    })


BY_NAME.update({
    'box-shulker-top-lid': {'make': lambda c: box_shulker_top(c, 'lid'),
                            'expect': '0 on every build: standing on a no AI shulker while its lid opens and closes (#2843)'},
    'box-shulker-top-gone': {'make': lambda c: box_shulker_top(c, 'gone'),
                             'expect': '0 on every build: standing on a no AI shulker when it is moved away (#2843)'},
    'gsit-crawl-3x3': {'make': lambda c: gsit_crawl(c, True), 'plugins': ['gsit-3x3'],
                       'expect': '0 on every build: gsit-crawl under nine boxes (#2843)'},
    'gsit-crawl-walking-3x3': {'make': gsit_crawl_walking, 'plugins': ['gsit-3x3'],
                               'expect': '0 on every build: gsit-crawl-walking under nine boxes (#2843)'},
    'gsit-crawl-slab-3x3': {'make': gsit_crawl_slab, 'plugins': ['gsit-3x3'],
                            'expect': '0 on every build: gsit-crawl-slab under nine boxes (#2843)'},
    'gsit-crawl-roof-3x3': {'make': gsit_crawl_roof, 'plugins': ['gsit-3x3'],
                            'expect': '0 on every build: gsit-crawl-roof under nine boxes (#2843)'},
})


# 12-05, spear stabs on real 26.3 clients (FastStab). Every click goes through the client's own startAttack, which only
# stabs once the attack is fully charged (Player#cannotAttackWithItem with no slack), so whatever stabs go out are ones
# a vanilla client sends. Swaps press a hotbar key on the same tick as the click, the attribute swap: handleKeybinds
# takes the hotbar key first, so the stab rides the previous item's charge and attack speed
IRON_SPEAR = 'minecraft:iron_spear'
LUNGE_SPEAR = 'minecraft:iron_spear[minecraft:enchantments={"minecraft:lunge":3}]'
SATURATION = [('saturation', 0)]            # lunge needs 7 food and III eats 3 a stab


def _spear_hotbar(p, slots):
    return [(1, 'grab', 'on')] + [(2, 'rcon', f'item replace entity {p} hotbar.{h} with {item}') for h, item in slots.items()] \
        + [(3, 'press', 'hotbar 0')]


def spear_spam(client, item, effects=()):
    # a click every tick: the client stabs on the first tick its charge allows, every time
    p = f'AidanFuzz{client}'
    ev = _spear_hotbar(p, {0: item}) + [(t, 'lclick', '') for t in range(30, 270)]
    sc = {'build': [], 'effects': list(effects), 'yaw': 0.0, 'ticks': 280, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


def spear_swap(client, base, gaps, spear=LUNGE_SPEAR, effects=SATURATION):
    # hotbar 1 and a click on the same tick, hotbar 0 the tick after, then the next try `gap` ticks later. Both item
    # changes reset the charge at the end of their tick, so the click lands on charge gap - 1: one gap a tick short of
    # what the client allows (it doesn't stab, only swaps), one exactly on it, the rest after
    p = f'AidanFuzz{client}'
    slots = {1: spear} if base is None else {0: base, 1: spear}
    ev, t, i = _spear_hotbar(p, slots), 40, 0
    while t < 360:
        ev += [(t, 'press', 'hotbar 1'), (t, 'lclick', ''), (t + 1, 'press', 'hotbar 0')]
        t += 1 + gaps[i % len(gaps)]
        i += 1
    sc = {'build': [], 'effects': list(effects), 'yaw': 0.0, 'ticks': t + 10, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


def spear_after_mining(client):
    # mining swings don't reset the client's charge: dig a line of stone with a netherite pick for a while, then swap to
    # the spear and stab on the same tick while the attack key is still held, let go, swap back
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    ev, t = _spear_hotbar(p, {0: 'minecraft:netherite_pickaxe', 1: IRON_SPEAR}), 30
    for hold in (20, 26, 31, 37, 43, 50):
        ev += [(t, 'rcon', f'fill {ox} {fuzz.FLOOR_Y + 2} {oz + 2} {ox} {fuzz.FLOOR_Y + 2} {oz + 5} minecraft:stone'),
               (t + 2, 'down', 'attack'), (t + 2 + hold, 'press', 'hotbar 1'), (t + 2 + hold, 'lclick', ''),
               (t + 4 + hold, 'up', 'attack'), (t + 5 + hold, 'press', 'hotbar 0')]
        t += hold + 30
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': ev}
    items = f'kill @e[type=minecraft:item,x={ox - 12},y={fuzz.FLOOR_Y - 3},z={oz - 12},dx=24,dy=30,dz=24]'
    return sc, [f'clear {p}', items], [f'clear {p}', items]


def spear_melee_mix(client, seed):
    # sword hits on a villager in front, swaps, and stab tries in a random order: the client decides which stabs go out
    rng = random.Random(seed)
    ox, oz = fuzz.origin(client)
    p, tag = f'AidanFuzz{client}', f'sm{client}'
    nbt = '{NoAI:1b,Silent:1b,Invulnerable:1b,Tags:["%s"]}' % tag
    ev = _spear_hotbar(p, {0: 'minecraft:netherite_sword', 1: IRON_SPEAR})
    ev.append((4, 'rcon', f'summon minecraft:villager {ox + 0.5} {fuzz.FLOOR_Y + 1} {oz + 3.0} {nbt}'))
    t = 30
    while t < 330:
        r = rng.random()
        if r < 0.45:
            ev.append((t, 'lclick', ''))
        elif r < 0.7:
            ev.append((t, 'press', f'hotbar {rng.randint(0, 1)}'))
        else:
            ev += [(t, 'press', 'hotbar 1'), (t, 'lclick', '')]
        t += rng.randint(1, 9)
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 6, 'events': ev}
    return sc, [f'clear {p}', f'kill @e[tag={tag}]'], [f'clear {p}', f'kill @e[tag={tag}]']


def spear_respawn(client):
    # a click every tick through three deaths: the rig has immediate respawn on, so each kill is a new LocalPlayer that
    # starts at 0 charge and waits to load, and the first stab after it is on the first tick that player could
    p = f'AidanFuzz{client}'
    ev = _spear_hotbar(p, {0: IRON_SPEAR}) + [(t, 'lclick', '') for t in range(30, 330)]
    for k in (90, 170, 250):
        ev += [(k, 'rcon', f'kill {p}'), (k + 3, 'rcon', f'item replace entity {p} hotbar.0 with {IRON_SPEAR}'),
               (k + 3, 'press', 'hotbar 0')]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 340, 'events': ev}
    keep = ['gamerule keepInventory true', 'gamerule keep_inventory true']
    return sc, [f'clear {p}'] + keep, [f'clear {p}', 'gamerule keepInventory false', 'gamerule keep_inventory false']


BY_NAME.update({
    'spear-respawn': {'make': spear_respawn,
                      'expect': '0 on every build: an iron spear clicked every tick through three respawns'},
    'spear-stab-spam': {'make': lambda c: spear_spam(c, IRON_SPEAR),
                        'expect': '0 on every build: an iron spear clicked every tick, so each stab is on the first tick it charges'},
    'spear-stab-spam-lunge': {'make': lambda c: spear_spam(c, LUNGE_SPEAR, SATURATION),
                              'expect': '0 on every build: the same with lunge III'},
    'spear-swap-sword': {'make': lambda c: spear_swap(c, 'minecraft:netherite_sword', (13, 14, 15, 16)),
                         'expect': '0 on every build: sword to lunge spear on the same tick as the click, at 12.5 ticks and around it'},
    'spear-swap-hand': {'make': lambda c: spear_swap(c, None, (5, 6, 7, 8)),
                        'expect': '0 on every build: empty hand to lunge spear on the same tick as the click, at 5 ticks and around it'},
    'spear-after-mining': {'make': spear_after_mining,
                           'expect': '0 on every build: dig with a pick, then swap to a spear and stab while the key is held'},
    'spear-melee-mix-1': {'make': lambda c: spear_melee_mix(c, 1), 'expect': '0 on every build: hits, swaps and stabs mixed'},
    'spear-melee-mix-2': {'make': lambda c: spear_melee_mix(c, 2), 'expect': '0 on every build: hits, swaps and stabs mixed'},
})


# 12-14, the charge after a slot change (FastStab, the review's "set the ticks to 1"). The client zeroes its charge in
# Player#tick once the main hand holds a different item, so the first stab after a swap is a full charge later
COPPER_SPEAR = 'minecraft:copper_spear'


def spear_swap_wait(client, base, spear, back, walk=False, scroll=False):
    # hotbar 1 with no click, then a click every tick: the first stab goes out on the first tick the spear is charged
    # after the swap. hotbar 0 comes `back` ticks after the swap. walk = the same while moving, where a movement packet
    # closes the tick instead of the tick end
    p = f'AidanFuzz{client}'
    ev, t = _spear_hotbar(p, {0: base, 1: spear}), 40
    while t < 360:
        to = (lambda t, s: (t, 'scroll', str(s))) if scroll else (lambda t, s: (t, 'press', f'hotbar {s}'))
        ev += [to(t, 1)] + [(t + k, 'lclick', '') for k in range(1, back)] + [to(t + back, 0)]
        if walk:        # half the wait each way, so it stays on the plot
            half = back // 2
            ev += [(t, 'down', 'forward'), (t + half, 'up', 'forward'), (t + half, 'down', 'back'), (t + back, 'up', 'back')]
        t += back + 6
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 10, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


def spear_hand_swap(client, gap):
    # 12-15: a different spear in each hand, the swap hands key every `gap` ticks and a click every tick. The server does
    # the swap, so the other spear gets to the client a round trip later and its charge starts over on that tick
    p = f'AidanFuzz{client}'
    ev = _spear_hotbar(p, {0: IRON_SPEAR}) + [(2, 'rcon', f'item replace entity {p} weapon.offhand with {COPPER_SPEAR}')]
    ev += [(t, 'lclick', '') for t in range(30, 330)] + [(t, 'press', 'swap') for t in range(40, 330, gap)]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 340, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


def spear_server_swap(client, gap):
    # 12-15: the server puts a different spear in the held slot every `gap` ticks, a click every tick
    p = f'AidanFuzz{client}'
    items = (IRON_SPEAR, COPPER_SPEAR)
    ev = _spear_hotbar(p, {0: IRON_SPEAR}) + [(t, 'lclick', '') for t in range(30, 330)]
    ev += [(t, 'rcon', f'item replace entity {p} hotbar.0 with {items[(i + 1) % 2]}') for i, t in enumerate(range(40, 330, gap))]
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 340, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


def spear_server_swap_click(client, flicker=False):
    # 12-15: no clicks until the spear is charged, then the server puts a different spear in the held slot and one click
    # goes out 0 to 5 ticks after that. A click before the new spear is there, or on the tick it gets there, still stabs
    # on the old charge; one after that doesn't stab. flicker = the first spear is back a tick later, so a client that
    # got both between two ticks never had its charge start over and stabs
    p = f'AidanFuzz{client}'
    items = (IRON_SPEAR, COPPER_SPEAR)
    ev, t, i, cur = _spear_hotbar(p, {0: IRON_SPEAR}), 70, 0, 0
    while t < 470:
        ev.append((t, 'rcon', f'item replace entity {p} hotbar.0 with {items[1 - cur]}'))
        if flicker:
            ev.append((t + 1, 'rcon', f'item replace entity {p} hotbar.0 with {items[cur]}'))
        else:
            cur = 1 - cur
        ev.append((t + i % 6, 'lclick', ''))
        t += 40
        i += 1
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 10, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


def spear_swap_spam(client, items, gap):
    # a click every tick while the slots go round every `gap` ticks, the swap and a click on the same tick. With the same
    # item in both slots the client keeps its charge through the swaps, with two different spears it starts over
    p = f'AidanFuzz{client}'
    ev = _spear_hotbar(p, dict(enumerate(items))) + [(t, 'lclick', '') for t in range(30, 330)]
    ev += [(t, 'press', f'hotbar {(i + 1) % len(items)}') for i, t in enumerate(range(40, 330, gap))]
    sc = {'build': [], 'effects': list(SATURATION), 'yaw': 0.0, 'ticks': 340, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


BY_NAME.update({
    'spear-scroll-wait': {'make': lambda c: spear_swap_wait(c, 'minecraft:netherite_sword', IRON_SPEAR, 30, scroll=True),
                          'expect': '0 on every build: the scroll wheel, the client ends the swap tick at 0 and not 1'},
    'spear-scroll-wait-walk': {'make': lambda c: spear_swap_wait(c, 'minecraft:netherite_sword', IRON_SPEAR, 30, walk=True, scroll=True),
                               'expect': '0 on every build: the scroll wheel while moving'},
    'spear-swap-wait': {'make': lambda c: spear_swap_wait(c, 'minecraft:netherite_sword', IRON_SPEAR, 30),
                        'expect': '0 on every build: swap to the spear, then a click every tick until it is charged'},
    'spear-swap-wait-walk': {'make': lambda c: spear_swap_wait(c, 'minecraft:netherite_sword', IRON_SPEAR, 30, walk=True),
                             'expect': '0 on every build: the same while walking'},
    'spear-swap-same': {'make': lambda c: spear_swap_spam(c, (IRON_SPEAR, LUNGE_SPEAR), 7),
                        'expect': '0 on every build: two iron spears, the client keeps its charge through the swaps'},
    'spear-hand-swap': {'make': lambda c: spear_hand_swap(c, 26),
                        'expect': '0 on every build: the swap hands key between two spears, a click every tick'},
    'spear-server-swap': {'make': lambda c: spear_server_swap(c, 26),
                          'expect': '0 on every build: the server changes the held spear, a click every tick'},
    'spear-server-swap-click': {'make': lambda c: spear_server_swap_click(c),
                                'expect': '0 on every build: one click around the tick the server changes the held spear'},
    'spear-server-flicker-click': {'make': lambda c: spear_server_swap_click(c, flicker=True),
                                   'expect': '0 on every build: the server changes the held spear and puts it back a tick later'},
    'spear-swap-spears': {'make': lambda c: spear_swap_spam(c, (IRON_SPEAR, COPPER_SPEAR), 26),
                          'expect': '0 on every build: iron and copper spear, each swap on the same tick as a click'},
})


# 12-14, /tick rate and /tick freeze (#2609). A 1.20.3+ client ticks at the server's rate when that is below 20, and at
# 20 again while frozen (Minecraft#getTickTargetMillis only takes the rate if the game runs normally). The rate is the
# whole server's, so only client 1 sends the commands and client 2 walks along under whatever the rate is. With both
# sending them, one's cleanup put the rate back to 20 in the middle of the other's flight
def _rate_by_client_1(client, sc):
    if client != 1:
        sc['events'] = [e for e in sc['events'] if not (e[1] == 'rcon' and e[2].startswith('tick '))]
        return sc, [], []
    normal = ['tick unfreeze', 'tick rate 20']
    return sc, normal, normal


def tick_rate(client, rate, freezes=0):
    # walk back and forth, the rate drops at tick 30, then freeze and unfreeze every 15 ticks
    p = f'AidanFuzz{client}'
    ev = [(1, 'grab', 'on'), (30, 'rcon', f'tick rate {rate}')]
    end = 60 + 30 * max(freezes, 4)
    for i in range(freezes):
        ev += [(60 + 30 * i, 'rcon', 'tick freeze'), (75 + 30 * i, 'rcon', 'tick unfreeze')]
    for i, t in enumerate(range(10, end, 20)):
        key = 'back' if i % 2 else 'forward'
        ev += [(t, 'down', key), (t + 18, 'up', key)]
    ev.append((end, 'rcon', 'tick rate 20'))
    return _rate_by_client_1(client, {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': end + 30, 'events': ev})


def tick_rate_walk(client, rate):
    # forward held the whole way round a square, so nothing stands still long enough to reset NegativeTimer
    ev = [(1, 'grab', 'on'), (10, 'down', 'forward'), (30, 'rcon', f'tick rate {rate}')]
    ev += [(20 + 14 * i, 'look', str(90.0 * ((i + 1) % 4))) for i in range(9)]
    ev += [(150, 'up', 'forward'), (152, 'rcon', 'tick rate 20')]
    return _rate_by_client_1(client, {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 180, 'events': ev})


BY_NAME.update({
    'tickrate-5-walk': {'make': lambda c: tick_rate_walk(c, 5), 'expect': '2.0 flags NegativeTimer (#2609): walk on at 5 ticks a second'},
    'tickrate-10': {'make': lambda c: tick_rate(c, 10), 'expect': '2.0 flags NegativeTimer (#2609): walk at 10 ticks a second'},
    'tickrate-10-freeze': {'make': lambda c: tick_rate(c, 10, 6), 'expect': '2.0 flags (#2609): the same, frozen and unfrozen six times'},
    'tickrate-5-freeze': {'make': lambda c: tick_rate(c, 5, 6), 'expect': '2.0 flags (#2609): at 5 ticks a second, frozen and unfrozen six times'},
    'tickrate-20-freeze': {'make': lambda c: tick_rate(c, 20, 6), 'expect': '0 on every build: freezes at the normal rate'},
})


# 12-14, the boxes a client before 1.13 works out from the blocks next to it. Grim had the chorus plant's sides mixed up
# (north as east, south and west as north) and looked for a double chest's other half on the wrong axis
def chorus_walk(client, side):
    # walk south into a chorus plant on end stone with one more plant on `side` of it, then along it
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    dx = {'west': -1, 'east': 1, None: 0}[side]
    ev = [(2, 'rcon', f'fill {ox - 2} {y} {oz + 3} {ox + 2} {y} {oz + 3} minecraft:end_stone'),
          (4, 'rcon', f'setblock {ox} {y + 1} {oz + 3} minecraft:chorus_plant[down=true]')]
    if side:
        ev.append((5, 'rcon', f'setblock {ox + dx} {y + 1} {oz + 3} minecraft:chorus_plant[down=true]'))
    ev += [(20, 'down', 'forward'), (60, 'up', 'forward'), (66, 'down', 'back'), (76, 'up', 'back'), (82, 'down', 'forward'), (110, 'up', 'forward')]
    clean = [f'fill {ox - 2} {y + 1} {oz + 3} {ox + 2} {y + 1} {oz + 3} minecraft:air', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=24,dz=24]']
    return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 120, 'events': ev}, clean, clean


def chest_place(client, seam):
    # sneak and place cobblestone on top of a double chest (seam: aimed 0.03 from where the halves meet, else mid chest),
    # taken away again after each place
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    tx, tz = (0.97 if seam else 0.5) - 0.5, 2.0
    yaw, pitch = -math.degrees(math.atan2(tx, tz)), math.degrees(math.atan2(1.54 - 0.875, math.hypot(tx, tz)))
    ev = [(2, 'rcon', f'setblock {ox} {y + 1} {oz + 2} minecraft:chest[facing=north,type=left]'),
          (2, 'rcon', f'setblock {ox + 1} {y + 1} {oz + 2} minecraft:chest[facing=north,type=right]'),
          (3, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:cobblestone 64'), (10, 'grab', 'on'), (12, 'down', 'sneak'), (20, 'flick', f'{yaw:.3f} {pitch:.3f}')]
    for t in range(40, 200, 20):
        ev += [(t, 'down', 'use'), (t + 1, 'up', 'use'), (t + 10, 'rcon', f'fill {ox} {y + 2} {oz + 2} {ox + 1} {y + 2} {oz + 2} minecraft:air')]
    ev.append((204, 'up', 'sneak'))
    clean = [f'clear {p}', f'fill {ox} {y + 1} {oz + 2} {ox + 1} {y + 2} {oz + 2} minecraft:air', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=24,dz=24]']
    return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 212, 'events': ev}, clean, clean


for _v in ('1.12.2', '1.8.9'):
    if _v == '1.12.2':
        BY_NAME.update({
            'chorus-west-1.12.2': {'make': lambda c: chorus_walk(c, 'west'), 'version': _v, 'expect': 'Simulation on 2.0 until the chorus fix, 0 after'},
            'chorus-east-1.12.2': {'make': lambda c: chorus_walk(c, 'east'), 'version': _v, 'expect': '0 on every build, east was right'},
            'chorus-alone-1.12.2': {'make': lambda c: chorus_walk(c, None), 'version': _v, 'expect': '0 on every build, a plant with nothing next to it'},
        })
    BY_NAME.update({
        f'chest-seam-{_v}': {'make': lambda c: chest_place(c, True), 'version': _v, 'expect': 'a place flag on 2.0 until the chest fix, 0 after'},
        f'chest-middle-{_v}': {'make': lambda c: chest_place(c, False), 'version': _v, 'expect': '0 on every build'},
    })


# 12-15, calcastor's water fix (3095): stand in water on a block and break it. The client sinks slower than it reports a
# position for, so its first packet only says it left the ground, and 2.0 pulls it back for that. There is no flag, so this
# needs a build that logs pull-backs (test/pullback-log-*): count the PULLBACK lines in console.log
def sink(client, fluid, dig, walk=False):
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    build = [('fill', (-2, 1, -2, 2, 3, 2), 'glass'), ('fill', (-1, 1, -1, 1, 3, 1), fluid or 'air')]
    name = f'{fluid or "dry"}-{"walk" if walk else "dig" if dig else "pop"}'
    ev = [(2, 'rcon', f'say SINK c{client} {name} start'), (3, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:diamond_shovel'),
          (10, 'grab', 'on'), (20, 'flick', '0.0 30.0'), (21, 'flick', '0.0 60.0'), (22, 'flick', '0.0 88.0')]
    if walk:      # nothing breaks: walk, turn round, walk back, jump
        ev += [(30, 'down', 'forward'), (50, 'up', 'forward'), (52, 'down', 'back'), (70, 'up', 'back'), (72, 'down', 'jump'), (84, 'up', 'jump')]
    elif dig:
        ev += [(40, 'down', 'attack'), (75, 'up', 'attack')]
    else:
        ev += [(50, 'rcon', f'setblock {ox} {y} {oz} minecraft:{fluid or "air"}')]
    ev += [(80, 'rcon', f'execute unless block {ox} {y} {oz} minecraft:grass_block run say SINK c{client} {name} gone'), (96, 'grab', 'off')] + pos_log(p, (35, 95))
    clean = [f'clear {p}', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 5},z={oz - 12},dx=24,dy=24,dz=24]']
    effects = [('fire_resistance', 0)] if fluid == 'lava' else []
    return {'build': build, 'effects': effects, 'yaw': 0.0, 'ticks': 100, 'events': ev}, POS_BEFORE + clean, clean


def _sink(fluid, dig, walk=False):
    return lambda c: sink(c, fluid, dig, walk)


for _v in ('1.8.9', '1.12.2', '1.14.4', '26.3'):
    for _f in ('water', 'lava'):
        BY_NAME[f'sink-{_f}-walk-{_v}'] = {'make': _sink(_f, False, True), 'version': _v, 'expect': '0 on every build, walking about in it'}
    for _n, _f, _d in (('water-dig', 'water', True), ('water-pop', 'water', False), ('lava-pop', 'lava', False), ('dry-dig', None, True)):
        BY_NAME[f'sink-{_n}-{_v}'] = {'make': _sink(_f, _d), 'version': _v, 'expect': 'no flag on any build, count PULLBACK lines'}


# 12-16, Axionize's instant break change (eaa70d5e8): WrongBreak judges a start by the selected slot alone now. A number
# key and a click on the same tick send the start before the slot: Minecraft#tick sends the held slot in
# MultiPlayerGameMode#tick, before handleKeybinds, and startDestroyBlock doesn't send it. So dig dirt by hand, look up so
# it cancels, key to shears and click the leaves on one tick (instant with shears, 6 ticks by hand), then key back and
# look at the dirt with the attack key still down: the client finishes it with no new start
def key_shears_leaves(client):
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    dirt = f'0.0 {math.degrees(math.atan2(0.12, 1.5)):.2f}'
    leaves = f'{-math.degrees(math.atan2(1.25, 1.5)):.2f} {math.degrees(math.atan2(0.12, math.hypot(1.25, 1.5))):.2f}'
    ev, t = _spear_hotbar(p, {1: 'minecraft:shears'}), 30
    while t < 330:
        ev += [(t, 'rcon', f'setblock {ox} {y + 2} {oz + 2} minecraft:dirt'),
               (t, 'rcon', f'setblock {ox + 1} {y + 2} {oz + 2} minecraft:oak_leaves[persistent=true]'),
               (t + 4, 'flick', dirt), (t + 6, 'down', 'attack'), (t + 12, 'flick', '0.0 -80.0'), (t + 14, 'up', 'attack'),
               (t + 16, 'flick', leaves), (t + 18, 'press', 'hotbar 1'), (t + 18, 'down', 'attack'),
               (t + 19, 'press', 'hotbar 0'), (t + 19, 'flick', dirt), (t + 42, 'up', 'attack')]
        t += 50
    sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': t + 10, 'events': ev}
    return sc, [f'clear {p}'], [f'clear {p}']


for _v in ('26.3', '1.21.8'):
    BY_NAME['key-shears-leaves' + ('' if _v == '26.3' else f'-{_v}')] = {
        'make': key_shears_leaves, 'version': _v, 'expect': 'WrongBreak on 2.0 since the instant break change (eaa70d5e8), 0 before'}


# 12-15, ManInMyVan's pre-via change (3065): open a block's window and click around in it. Window numbers differ by version
# (1.20.3 put the crafter in front of the rest), so a 1.14.4 client's loom has the number a 26.3 server has for a lectern
def window_click(client, block, slots):
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    pitch = math.degrees(math.atan2(1.62 - 0.5, 1.5))
    ev = [(2, 'rcon', f'item replace entity {p} hotbar.0 with minecraft:dirt 5'), (8, 'grab', 'on'), (12, 'flick', f'0.0 {pitch:.2f}'), (24, 'down', 'use'), (25, 'up', 'use')]
    # the player's first hotbar slot comes after the block's own slots and the 27 of the inventory
    for t in range(50, 130, 10): ev.append((t, 'clickopen', str(slots + 27)))
    ev += [(140, 'close', ''), (150, 'grab', 'off')]
    return {'build': [('set', (0, 1, 2), block)], 'effects': [], 'yaw': 0.0, 'ticks': 160, 'events': ev}, [f'clear {p}'], [f'clear {p}']


def craft_return_tower(client, fast=False):
    # 12-15, Kingsadev's inventory slot fix (3102, issue 3075): put the stone from the inventory into a crafting table's grid
    # and close it. The server hands it back into the first free slot, the empty hand, with its player inventory slot
    # packet. Then build up with it: look down, hold jump and use
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    pitch = math.degrees(math.atan2(1.62 - 0.5, 1.5))
    ev = [(2, 'rcon', f'clear {p}'), (3, 'rcon', f'item replace entity {p} container.9 with minecraft:stone 64'),
          (8, 'grab', 'on'), (12, 'flick', f'0.0 {pitch:.2f}'), (24, 'down', 'use'), (25, 'up', 'use'),
          (60, 'clickopen', '10'), (72, 'clickopen', '1'), (84, 'close', '')]
    # fast: already looking down with use and jump held when the stone comes back, so the first place goes out on the
    # tick the client has it
    t = 86 if fast else 104
    ev += [(85 if fast else 96, 'flick', '0.0 90.0'), (t, 'down', 'jump'), (t, 'down', 'use'), (224, 'up', 'use'), (224, 'up', 'jump')]
    clean = [f'clear {p}', f'fill {ox} {y + 1} {oz} {ox} {y + 40} {oz} minecraft:air',
             f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=60,dz=24]']
    return {'build': [('set', (0, 1, 2), 'crafting_table')], 'effects': [], 'yaw': 0.0, 'ticks': 240, 'events': ev}, clean, clean


def chest_cursor_tower(client):
    # 12-15, the same packet without a window we don't track: open a chest, pick the stone in the inventory up on the
    # cursor and close. The server puts what the cursor held into the first free slot, the empty hand, with its player
    # inventory slot packet. Then build up with it
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    pitch = math.degrees(math.atan2(1.62 - 0.5, 1.5))
    ev = [(2, 'rcon', f'clear {p}'), (3, 'rcon', f'item replace entity {p} container.9 with minecraft:stone 64'),
          (8, 'grab', 'on'), (12, 'flick', f'0.0 {pitch:.2f}'), (24, 'down', 'use'), (25, 'up', 'use'),
          (60, 'clickopen', '27'), (72, 'close', ''), (73, 'flick', '0.0 90.0'), (74, 'down', 'jump'), (74, 'down', 'use'),
          (214, 'up', 'use'), (214, 'up', 'jump')]
    clean = [f'clear {p}', f'fill {ox} {y + 1} {oz} {ox} {y + 40} {oz} minecraft:air',
             f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 12},dx=24,dy=60,dz=24]']
    return {'build': [('set', (0, 1, 2), 'chest')], 'effects': [], 'yaw': 0.0, 'ticks': 230, 'events': ev}, clean, clean


BY_NAME['chest-cursor-tower'] = {'make': chest_cursor_tower,
                                 'expect': '0 on every build: a stack on the cursor when a chest closes lands in the hand, then built up with'}
def chest_cursor_boots(client):
    # 12-15, the same packet into hotbar slot 9: slots 1 to 8 are full, so what the cursor held when the chest closed
    # lands in the 9th, player inventory index 8, which is also the number of the boots slot in the inventory window.
    # Depth strider boots on, standing in a water lane: close the chest, turn round and walk down the lane
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    pitch = math.degrees(math.atan2(1.62 - 0.5, 1.5))
    boots = 'minecraft:diamond_boots[minecraft:enchantments={"minecraft:depth_strider":3}]'
    ev = [(2, 'rcon', f'clear {p}'), (3, 'rcon', f'item replace entity {p} container.9 with minecraft:stone 64'),
          (3, 'rcon', f'item replace entity {p} armor.feet with {boots}')]
    ev += [(3, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:stick') for h in range(8)]
    ev += [(8, 'grab', 'on'), (12, 'flick', f'0.0 {pitch:.2f}'), (24, 'down', 'use'), (25, 'up', 'use'),
           (60, 'clickopen', '27'), (72, 'close', ''), (73, 'flick', '180.0 0.0'), (74, 'down', 'forward'), (134, 'up', 'forward')]
    build = [('fill', (-1, 1, -12, 1, 2, 1), 'glass'), ('fill', (0, 1, -11, 0, 1, 1), 'water'), ('fill', (0, 2, -11, 0, 2, 1), 'air'),
             ('set', (0, 1, 2), 'chest')]
    clean = [f'clear {p}', f'fill {ox - 1} {y + 1} {oz - 12} {ox + 1} {y + 2} {oz + 2} minecraft:air',
             f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 14},dx=24,dy=24,dz=28]']
    return {'build': build, 'effects': [], 'yaw': 0.0, 'ticks': 150, 'events': ev}, clean, clean


BY_NAME['chest-cursor-boots'] = {'make': chest_cursor_boots,
                                 'expect': '0 on every build: a stack off the cursor lands in hotbar slot 9, then a walk in water with depth strider'}
def chest_cursor_snow(client):
    # 12-15, the same packet into hotbar slot 9 (index 8, the boots slot's number in the inventory window), with something
    # that still reads our copy of the boots on a new client: leather boots on powder snow. The floor strip turns into
    # powder snow once the boots are on, then: chest, stack on the cursor, close, turn round and walk the strip
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y
    pitch = math.degrees(math.atan2(1.62 - 0.5, 1.5))
    ev = [(2, 'rcon', f'clear {p}'), (3, 'rcon', f'item replace entity {p} container.9 with minecraft:stone 64'),
          (3, 'rcon', f'item replace entity {p} armor.feet with minecraft:leather_boots')]
    ev += [(3, 'rcon', f'item replace entity {p} hotbar.{h} with minecraft:stick') for h in range(8)]
    ev += [(7, 'rcon', f'fill {ox} {y} {oz - 10} {ox} {y} {oz + 1} minecraft:powder_snow'),
           (8, 'grab', 'on'), (12, 'flick', f'0.0 {pitch:.2f}'), (24, 'down', 'use'), (25, 'up', 'use'),
           (60, 'clickopen', '27'), (72, 'close', ''), (73, 'flick', '180.0 0.0'), (74, 'down', 'forward'), (114, 'up', 'forward')]
    clean = [f'clear {p}', f'kill @e[type=minecraft:item,x={ox - 12},y={y - 3},z={oz - 14},dx=24,dy=24,dz=28]']
    return {'build': [('set', (0, 1, 2), 'chest')], 'effects': [], 'yaw': 0.0, 'ticks': 130, 'events': ev}, clean, clean


BY_NAME['chest-cursor-snow'] = {'make': chest_cursor_snow,
                                'expect': '0 on every build: a stack off the cursor lands in hotbar slot 9, then a walk on powder snow in leather boots'}
BY_NAME['craft-return-tower-fast'] = {'make': lambda c: craft_return_tower(c, fast=True),
                                      'expect': '0 on every build: the same, placing from the tick the stone is back'}
BY_NAME['craft-return-tower'] = {'make': craft_return_tower,
                                 'expect': '0 on every build: stone handed back from a crafting grid into the hand, then built up with'}


def _window(block, slots):
    return lambda c: window_click(c, block, slots)


for _v in ('1.14.4', '1.21.8', '26.3'):
    for _n, _s in (('loom', 4), ('hopper', 5), ('stonecutter', 2)):
        if _v != '1.21.8': BY_NAME[f'window-{_n}-{_v}'] = {'make': _window(_n, _s), 'version': _v, 'expect': '0 on every build: an honest player clicking in a window'}


# 12-15, ManInMyVan's camera change (3032): nothing in the suite looks through another entity. Two cows in the plot to
# spectate. After it the player is back in survival and digs, so the checks that wait for the own camera run again
def spectate(client, how):
    ox, oz = fuzz.origin(client)
    p, y = f'AidanFuzz{client}', fuzz.FLOOR_Y + 1
    cow = lambda i: f'@e[type=minecraft:cow,tag=cam{client}x{i},limit=1]'
    before = [f'kill @e[type=minecraft:cow,tag=cam{client}]'] + [
        f'summon minecraft:cow {ox + dx}.5 {y} {oz + 6}.5 {{NoAI:1b,Silent:1b,Tags:["cam{client}","cam{client}x{i}"]}}' for i, dx in ((1, -3), (2, 3))]
    look, stop = (lambda i: f'spectate {cow(i)} {p}'), f'execute as {p} run spectate'
    ev = [(5, 'rcon', f'gamemode spectator {p}')]
    if how == 'plain': ev += [(15, 'rcon', look(1)), (35, 'rcon', stop), (50, 'rcon', look(2)), (70, 'rcon', stop)]
    elif how == 'switch': ev += [(15, 'rcon', look(1)), (25, 'rcon', look(2)), (26, 'rcon', look(1)), (27, 'rcon', look(2)), (40, 'rcon', stop), (41, 'rcon', look(1)), (42, 'rcon', stop), (43, 'rcon', stop)]
    elif how == 'gone': ev += [(15, 'rcon', look(1)), (35, 'rcon', f'kill {cow(1)}'), (50, 'rcon', look(2)), (65, 'rcon', f'tp {cow(2)} ~ ~40 ~')]
    elif how == 'survival': ev += [(15, 'rcon', look(1)), (35, 'rcon', f'gamemode survival {p}')]
    elif how == 'death': ev += [(15, 'rcon', look(1)), (35, 'rcon', f'gamemode survival {p}'), (36, 'rcon', f'kill {p}')]
    ev += [(90, 'rcon', stop), (92, 'rcon', f'gamemode survival {p}'), (94, 'rcon', f'tp {p} {ox}.5 {y} {oz}.5 0 0'), (110, 'grab', 'on'),
           (112, 'flick', '0.0 40.0'), (120, 'down', 'attack'), (150, 'up', 'attack'), (155, 'down', 'forward'), (175, 'up', 'forward'), (180, 'grab', 'off')]
    after = [f'gamemode survival {p}', f'kill @e[type=minecraft:cow,tag=cam{client}]']
    return {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': 190, 'events': ev}, before, after


def _spectate(how):
    return lambda c: spectate(c, how)


for _h in ('plain', 'switch', 'gone', 'survival', 'death'):
    BY_NAME[f'spectate-{_h}'] = {'make': _spectate(_h), 'expect': '0 on every build: look through a cow, then play on'}


def build(name, client):
    return (CASES.get(name) or BY_NAME[name])['make'](client)


def plugins(names):
    return sorted({p for n in names for p in (CASES.get(n) or BY_NAME.get(n) or {}).get('plugins', [])})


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
