# Legit rocket flights on real vanilla clients, recorded tick by tick (11-29, Grim's firework box, issue 3047).
# A vanilla client wears an elytra, drops from height, starts gliding with the jump key and fires rockets with the use
# key, all through KeyDriver's ordinary key presses. KeyDriver's ROCKET_TRACE writes, for every client tick, the order
# the client ticked the player and each rocket in, and the player's velocity as each one found it. rig/rocket_report.py
# turns the traces into: does a rocket tick before or after the player, does that change mid flight, and is every boost
# the one vanilla step v = 0.5 v + 0.85 look. Nothing here expects a flag; Grim's flags on these flights are only counted.
# One client flies at a time: a second player's rockets would be more stops for the tracer and nothing for the answer.
# Each flight also puts 0, 10, 30 or 70 armour stands on the plot first, and every other eight rocket flight summons 12
# more under the player half way: old clients tick entities out of a hash map, so how many the client knows of, and that
# number changing mid flight, is what can move a rocket to the other side of the player.
#   python3 -I fuzz/rocket.py <label> [--clients 1,2] [--client-versions 1=1.14.4,2=1.21.8] [--reps 3] [--multi 6] [--only a,b]
#   traces and rocket-<label>.json go to /out/rocket when /out exists (the CI container), else fuzz/out/rocket
import argparse, itertools, json, os, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, JAVA, HERE as COBWEB

ALT = 100                           # blocks over the plot floor: y 40 on the 26.3 plots, y 200 on the old clients' (0-255)
OUT = '/out/rocket' if os.path.isdir('/out') else os.path.join(fuzz.OUT, 'rocket')
GLIDE = [(4, 'down', 'jump'), (6, 'up', 'jump')]      # three ticks of falling after the teleport, then the jump key
CROWDS = [0, 10, 30, 70]
ALTS = {'land': 14, 'landw': 14, 'step': 0, 'stepctl': 0, 'stepair': 0, 'stepwall': 0, 'elevstand': 0, 'slowjump': 0}                 # blocks over the floor, for the flights that do not start from ALT
# the jump key tapped three times, two ticks apart: every tap is a fresh press
SPAM = [(t, a, 'jump') for t, a in ((4, 'down'), (5, 'up'), (6, 'down'), (7, 'up'), (8, 'down'), (9, 'up'))]
MAP = False
STAND = '{NoGravity:1b,Marker:1b,Invisible:1b,Tags:["rk"]}'


def fire(t, hold=1):
    # the use key for `hold` ticks: one rocket, or two with hold=5 (the client's 4 tick right click delay)
    return [(t, 'down', 'use'), (t + hold, 'up', 'use')]


def looks(t0, yaw, pitch, steps):
    # one camera step per tick, each (yaw change, pitch change); never over fuzz.MAX_TURN a tick
    ev = []
    for i, (dy, dp) in enumerate(steps):
        yaw, pitch = round(yaw + dy, 5), max(-89.0, min(89.0, round(pitch + dp, 5)))
        ev.append((t0 + i, 'look', f'{yaw} {pitch}'))
    return ev


def runway(client):
    # the plot is 21 blocks wide and, for old clients, in the air: a strip ahead of it to land on
    ox, oz = fuzz.origin(client)
    return f'{ox - 3} {fuzz.FLOOR_Y} {oz + 11} {ox + 3} {fuzz.FLOOR_Y} {oz + 60}'


STEPS = ('step', 'stepctl', 'stepair', 'stepwall')


def slabs(client, up=0):
    ox, oz = fuzz.origin(client)
    return f'{ox - 2} {fuzz.FLOOR_Y + 1 + up} {oz + 4} {ox + 2} {fuzz.FLOOR_Y + 1 + up} {oz + 8}'


def wall(client, y):
    ox, oz = fuzz.origin(client)
    return f'{ox - 4} {y - 25} {oz + 30} {ox + 4} {y + 6} {oz + 30}'


FLIGHTS = {
    # name: (start yaw, start pitch, rocket flight_duration, ticks, events). Start yaws stay inside -180..180: the server
    # sends 180 back as -180 and the first look would then be a 360 degree step in one tick (AimModulo360, first run)
    'straight': (0.0, -5.0, 1, 150, GLIDE + fire(14) + fire(60) + fire(106)),
    'turn': (0.0, -5.0, 2, 130, GLIDE + fire(14) + looks(16, 0.0, -5.0, [(12, 3 if i % 2 else -3) for i in range(24)])
             + fire(50) + looks(52, 288.0, -5.0, [(-25, 0)] * 24) + fire(90) + looks(92, -312.0, -5.0, [(30, -2)] * 10)),
    'two': (90.0, -10.0, 3, 90, GLIDE + fire(14, hold=5) + looks(20, 90.0, -10.0, [(8, 0)] * 20)),
    'climb': (135.0, -5.0, 3, 110, GLIDE + looks(8, 135.0, -5.0, [(0, -5)] * 9) + fire(18) + fire(60)),
    'dive': (-90.0, 0.0, 1, 80, GLIDE + looks(8, -90.0, 0.0, [(0, 5)] * 8) + fire(18) + looks(40, -90.0, 40.0, [(0, -5)] * 12)),
    # eight rockets in one flight: the one that says how often a rocket lands before or after the player
    'multi8': (45.0, -8.0, 1, 242, GLIDE + [e for k in range(8) for e in fire(14 + 26 * k)]
               + looks(14, 45.0, -8.0, [(2 if (i // 26) % 2 == 0 else -2, 0) for i in range(208)])),
    # a stone wall 30 blocks ahead: the rocket keeps pushing a player who can't move, so ticks go unsent
    'wall': (0.0, 0.0, 3, 90, GLIDE + fire(14)),
    # the straight flight with slow falling: the player hovers at about -0.02 a tick until the first rocket, and that
    # rocket takes them from falling to rising in one tick. Client 1 used to fly like this by accident, with the slow
    # falling its warm-up scenario leaves behind for 120 s, and that is how a first build of the firework fix was caught
    'slowfall': (0.0, -5.0, 1, 150, GLIDE + fire(14) + fire(60) + fire(106)),
    # no rockets: TNT going off three blocks under a glider. The knockback takes the velocity from falling to rising
    # between two ticks, the other way a tick can start from a Y the last one did not end on. 'slowblast' is the same
    # with slow falling: does the glide pick slow falling's gravity from the Y the tick starts from? (11-29)
    'blast': (0.0, -5.0, 1, 90, GLIDE + [(40, 'rcon', 'execute at @P run summon minecraft:tnt ~ ~-3 ~ {fuse:0}')]),
    'slowblast': (0.0, -5.0, 1, 90, GLIDE + [(40, 'rcon', 'execute at @P run summon minecraft:tnt ~ ~-3 ~ {fuse:0}')]),
    # a glide that ends on the ground at speed (12-01). A client before 1.15 only stops gliding when the server's
    # metadata says so, like it only starts then, so a tick can pass between the ping in front of that packet and the
    # packet. Starts 14 up looking 20 down and touches down about 26 blocks out at 0.9 a tick, around tick 57
    'land': (0.0, 20.0, 1, 95, GLIDE),
    # the same landing with the forward key held from before the touchdown: the first tick after the glide really
    # ends is then a walking tick with a key in it, the one a rule about the stop must not take for a glide
    'landw': (0.0, 20.0, 1, 95, GLIDE + [(40, 'down', 'forward'), (88, 'up', 'forward')]),
    # three taps of the jump key (12-01): a client before 1.15 that has not got "you are gliding" yet asks again on
    # every fresh press, and the server takes an ask from a player it already has gliding as "stop"
    'spam': (0.0, -5.0, 1, 70, SPAM),
    # no elytra in these two (12-01): a row of bottom slabs 3.5 blocks ahead on the plot floor and the forward key held.
    # 'step' has the server teleport the player to 0.005 short of the slabs at tick 14 (what /tp, /home or a setback
    # does), so the first tick after the teleport walks into the slab and the client steps up it. Grim does not allow
    # a step on the first tick after a teleport (Collisions, "Disallow step after setback"). 'stepctl' walks up the
    # same slabs with no teleport
    'step': (0.0, 0.0, 1, 60, [(4, 'down', 'forward'), (14, 'rcon', 'tp @P @SLAB 0 0'), (50, 'up', 'forward')]),
    'stepctl': (0.0, 0.0, 1, 60, [(4, 'down', 'forward'), (50, 'up', 'forward')]),
    # no elytra, a plain fall from ALT with an effect given and cleared on the way down (12-01). Grim switches an
    # effect on when the ping in front of the effect packet is answered, the same order it uses for gliding, so a
    # client before 1.17 behind Via may tick once more the old way. No keys: gravity is the only thing moving it
    'efall': (0.0, 0.0, 1, 80, [(10, 'rcon', 'effect give @P minecraft:slow_falling 30 0 true'),
                                (40, 'rcon', 'effect clear @P minecraft:slow_falling')]),
    'elev': (0.0, 0.0, 1, 80, [(10, 'rcon', 'effect give @P minecraft:levitation 30 1 true'),
                               (40, 'rcon', 'effect clear @P minecraft:levitation')]),
    # the neighbours of 'elev' (12-01): the weakest levitation, levitation given to a player standing still on the
    # floor (the case Grim fixed in 2022), and slow falling given at the top of a jump, where the speed passes
    # through 0 under a gravity of 0.01
    'elev0': (0.0, 0.0, 1, 80, [(10, 'rcon', 'effect give @P minecraft:levitation 30 0 true'),
                                (40, 'rcon', 'effect clear @P minecraft:levitation')]),
    'elevstand': (0.0, 0.0, 1, 70, [(14, 'rcon', 'effect give @P minecraft:levitation 30 1 true'),
                                    (40, 'rcon', 'effect clear @P minecraft:levitation')]),
    'slowjump': (0.0, 0.0, 1, 70, [(8, 'rcon', 'effect give @P minecraft:slow_falling 30 0 true'),
                                   (14, 'down', 'jump'), (16, 'up', 'jump'), (40, 'down', 'jump'), (42, 'up', 'jump')]),
    # the same teleport, but it catches the player in the middle of a jump: the client was not on the ground before
    # it and a teleport leaves it with no vertical speed, so on the first tick it does NOT step (blocked 0.005 on),
    # and steps on the second once it has fallen onto the floor. A change to the rule above must keep this one right
    # the 'step' teleport with a two block wall where the slabs are: nothing to step up, the player just stands
    # against it. The first tick after the teleport must come out the way it does on 2.0
    'stepwall': (0.0, 0.0, 1, 60, [(4, 'down', 'forward'), (14, 'rcon', 'tp @P @SLAB 0 0'), (50, 'up', 'forward')]),
    'stepair': (0.0, 0.0, 1, 60, [(4, 'down', 'forward'), (9, 'down', 'jump'), (11, 'up', 'jump'),
                                  (12, 'rcon', 'tp @P @SLAB 0 0'), (50, 'up', 'forward')]),
}

# Right clicks (12-07), no elytra: a stick in the main hand, cobblestone in the other, looking 28.4 down at the floor three
# blocks ahead. One click is three packets from the client's own startUseItem: the stick on the block, the stick used,
# then the cobblestone placed. Four clicks put down A on the floor, B and C in front of it towards the player, and D on
# top of C. Then the server is asked which of the four it has (LIM lines in the console), and the player holds forward
# and jump at them: with D there it can't get onto C. 'lim-click' clicks on four ticks in a row, 'lim-click-slow' every
# eighth tick. Nothing here expects a flag
def clicks(ts):
    asks = [(40 + i, 'rcon', f'execute if block @{b} minecraft:cobblestone run say LIM @P {b} yes') for i, b in enumerate('ABCD')]
    asks += [(44 + i, 'rcon', f'execute unless block @{b} minecraft:cobblestone run say LIM @P {b} no') for i, b in enumerate('ABCD')]
    return [(t, 'rclick', '1') for t in ts] + asks + [(52, 'down', 'forward'), (52, 'down', 'jump'), (92, 'up', 'forward'), (92, 'up', 'jump')]


FLIGHTS['lim-click'] = (0.0, 28.4, 1, 100, clicks([6, 7, 8, 9]))
FLIGHTS['lim-click-slow'] = (0.0, 28.4, 1, 100, clicks([6, 14, 22, 30]))
ALTS.update({'lim-click': 0, 'lim-click-slow': 0})


def lim_blocks(client):
    ox, oz = fuzz.origin(client)
    f = fuzz.FLOOR_Y
    return {'A': f'{ox} {f + 1} {oz + 3}', 'B': f'{ox} {f + 1} {oz + 2}', 'C': f'{ox} {f + 1} {oz + 1}', 'D': f'{ox} {f + 2} {oz + 1}'}


# Riptide (12-06), no elytra unless the flight glides. The client only launches from a trident it has been using for 10
# ticks, started and let go of in water or rain, and only if it still holds the item the use started with. Every flight
# here is plain key presses, and none expects a flag: where the client doesn't launch, Grim must not think it did.


def hold(t, ticks):
    return [(t, 'down', 'use'), (t + ticks, 'up', 'use')]


# standing in a pool one block deep, looking almost straight up: the use key held for this many ticks
for _h in (4, 9, 10, 11, 14):
    FLIGHTS[f'rip-h{_h}'] = (0.0, -80.0, 1, 70, hold(6, _h))
# two launches in a row from the pool, the second charged on the way down and let go of back in the water or not
FLIGHTS['rip-twice'] = (0.0, -80.0, 1, 150, hold(6, 14) + hold(40, 60))
# a shield held up for a second, then the trident's slot and the use key let go of in one tick: the client sends the
# release and launches nothing
FLIGHTS['rip-switch'] = (0.0, -80.0, 1, 70, [(3, 'press', 'hotbar 0'), (8, 'down', 'use'), (30, 'press', 'hotbar 1'), (30, 'up', 'use')])
# the same with a second of the trident held after the switch: the use key is still down, so the client starts a use
# of the trident by itself and launches from that one
FLIGHTS['rip-switch-hold'] = (0.0, -80.0, 1, 90, [(3, 'press', 'hotbar 0'), (8, 'down', 'use'), (30, 'press', 'hotbar 1'), (52, 'up', 'use')])
# standing on waterlogged slabs, where the water is too shallow to swim in and the jump key is a real jump: the
# trident let go of on each tick around the one the feet leave the water in
for _k in range(6):
    FLIGHTS[f'rip-jump-{_k}'] = (0.0, -80.0, 1, 70, hold(6, 24 + _k) + [(30, 'down', 'jump'), (31, 'up', 'jump')])
# a stone ceiling three blocks over the pool floor: the launch goes 1.2 blocks and stops
FLIGHTS['rip-ceiling'] = (0.0, -80.0, 1, 70, hold(6, 14))
# the pool is dry until the server fills it around a player who is standing still, so who sends no position: Grim
# hears of the water but runs no tick for the player in it before the launch
FLIGHTS['rip-bucket'] = (0.0, -80.0, 1, 70, [(4, 'rcon', 'fill @POOL minecraft:water')] + hold(8, 14))
# the same, with a step forward on the dry floor first so the last tick Grim ran for the player is a dry one. The step
# ends on tick 12, the client's position reminder comes 20 ticks after that, and the launch is on tick 29. (With the
# step on ticks 3 to 6 and the launch on 27 the reminder came on 26, a tick before it: run 47867280175)
FLIGHTS['rip-bucket-fast'] = (0.0, -80.0, 1, 80, [(8, 'down', 'forward'), (9, 'up', 'forward'),
                                                  (13, 'rcon', 'fill @POOL minecraft:water')] + hold(17, 11))
# two blocks of water and the jump key held to swim up, so the player moves on every tick it charges for
FLIGHTS['rip-deep'] = (0.0, -80.0, 1, 70, [(4, 'down', 'jump'), (30, 'up', 'jump')] + hold(6, 14))
# rain last, as it takes a while to stop: on dry ground, and gliding, which is how players cross a map with one
FLIGHTS['rip-rain'] = (0.0, -80.0, 1, 110, hold(40, 30))
FLIGHTS['rip-rain-glide'] = (0.0, -5.0, 1, 150, GLIDE + hold(40, 30) + hold(90, 30))
# a yaw far enough left that the sin table of a client before 1.21.11 cannot index it (12 million degrees, which the
# mouse reaches by turning long enough): sin and cos of it both read 0, so with a level pitch the look has no length and
# the launch divides by it. With the pitch at -80 the look keeps a length and the launch goes straight up. On 26.3 the
# table indexes it and both are ordinary launches. The look is the driver's, as in every other flight: /rotate with
# -1e30 was tried first and a 26.3 client stops ticking the tick after it gets that yaw (12-09)
SPUN = -12000000.0
FLIGHTS['rip-spun'] = (0.0, 0.0, 1, 90, [(4, 'look', f'{SPUN} 0.0')] + hold(8, 14))
FLIGHTS['rip-spun-up'] = (0.0, -80.0, 1, 90, [(4, 'look', f'{SPUN} -80.0')] + hold(8, 14))
RAIN = ('rip-rain', 'rip-rain-glide')
SLABS = tuple(n for n in FLIGHTS if n.startswith('rip-jump'))
POOLS = tuple(n for n in FLIGHTS if n.startswith('rip-') and n not in RAIN)
ALTS.update({n: 0 for n in FLIGHTS if n.startswith('rip-') and n != 'rip-rain-glide'})

# Item use while walking (12-07), no elytra: the client is slowed while it eats, blocks or draws a bow, on the ticks its
# own use says so. Every flight is plain key presses and none expects a flag


def use_walk(events, ticks=100):
    return 0.0, 0.0, 1, ticks, [(2, 'press', 'hotbar 0'), (4, 'down', 'forward')] + events + [(ticks - 12, 'up', 'forward')]


# a golden apple eaten walking (32 ticks), the key kept down a little after it
FLIGHTS['use-eat'] = use_walk(hold(10, 45))
# two in a row with the key held
FLIGHTS['use-eat-twice'] = use_walk(hold(10, 75), 110)
# let go of early, after 12, 5, 2 and 1 ticks
FLIGHTS['use-eat-stop'] = use_walk(hold(10, 12) + hold(30, 5) + hold(44, 2) + hold(52, 1))
# scrolled off the apple and back to it with the key down
FLIGHTS['use-eat-switch'] = use_walk([(10, 'down', 'use'), (24, 'press', 'hotbar 1'), (34, 'press', 'hotbar 0'), (70, 'up', 'use')])
# sprint jumping through it
FLIGHTS['use-eat-jump'] = use_walk(hold(10, 45) + [(8, 'down', 'sprint'), (14, 'down', 'jump'), (50, 'up', 'jump'), (60, 'up', 'sprint')])
# a shield in the other hand held up, and tapped for 1, 2 and 3 ticks
FLIGHTS['use-shield'] = use_walk(hold(10, 40))
FLIGHTS['use-shield-taps'] = use_walk(hold(10, 1) + hold(16, 2) + hold(24, 1) + hold(30, 3) + hold(40, 2) + hold(48, 1))
# a bow drawn and let go of, then a short draw
FLIGHTS['use-bow'] = use_walk(hold(10, 30) + hold(50, 8))


# The rig's positive control (KeyDriver kick): has to flag, or a run with no flags says nothing about the build
FLIGHTS['use-control-shove'] = use_walk([(20, 'kick', '0.42')], 60)
# Esc and Esc again with the item in use and forward held (12-08). From 26.4 the first Esc ends the use on the client
# at once and sends CANCEL_USE_ITEM; before that the use carries on behind the menu. The menu is up for 1, 2 and 5 ticks
def paused(at, ticks):
    return [(at, 'pause', ''), (at + ticks, 'resume', '')]


FLIGHTS['use-eat-pause1'] = use_walk(hold(10, 45) + paused(22, 1))
FLIGHTS['use-eat-pause'] = use_walk(hold(10, 45) + paused(22, 2))
FLIGHTS['use-eat-pause5'] = use_walk(hold(10, 45) + paused(22, 5))
FLIGHTS['use-shield-pause'] = use_walk(hold(10, 40) + paused(22, 2))
FLIGHTS['use-bow-pause'] = use_walk(hold(10, 30) + paused(22, 2))
ALTS.update({n: 0 for n in FLIGHTS if n.startswith('use-')})
TRIDENT = 'minecraft:trident[minecraft:enchantments={"minecraft:riptide":3}]'


# Two reports from a 1.8.9 player (12-08): Simulation while standing still after bouncing on slime, always the same
# offset, and AntiKB with Simulation when a punch bow hits a player sinking in a cobweb. No cheats in any of these: one
# jump or a drop and then no keys at all, and an arrow or a hit that the server delivers.
def still(events, ticks=170):
    return 0.0, 0.0, 1, ticks, events


# a player at rest on slime is on the ground every other tick only, so the key is down for three ticks to catch one
FLIGHTS['slime-jump'] = still([(6, 'down', 'jump'), (9, 'up', 'jump')])                  # one jump, then nothing
FLIGHTS['slime-jump-held'] = still([(6, 'down', 'jump'), (60, 'up', 'jump')], 230)        # the key held through the bounces
FLIGHTS['slime-drop'] = still([], 330)                                                   # let fall from 4 blocks up
FLIGHTS['slime-walk'] = still([(6, 'down', 'forward'), (14, 'up', 'forward')])           # walked onto it, never left the ground
# more heights, so the landings end their last reported tick at different distances over the block
FLIGHTS['slime-drop-low'] = still([], 230)                                               # from 0.6 up
FLIGHTS['slime-drop-mid'] = still([], 300)                                               # from 2.3 up
FLIGHTS['slime-drop-high'] = still([], 460)                                              # from 9 up
FLIGHTS['slime-jump-again'] = still([(6, 'down', 'jump'), (9, 'up', 'jump'), (120, 'down', 'jump'), (123, 'up', 'jump')], 280)
FLIGHTS['slime-jump-sneak'] = still([(6, 'down', 'jump'), (9, 'up', 'jump'), (14, 'down', 'sneak'), (60, 'up', 'sneak')], 200)  # sneaking kills the bounce
# sinking in a cobweb: a punch II arrow into the body, and a plain hit for comparison; 30 ticks in and 3 ticks in
FLIGHTS['web-punch'] = still([(30, 'rcon', '@WEBSHOT')], 110)
FLIGHTS['web-punch-early'] = still([(3, 'rcon', '@WEBSHOT')], 110)
FLIGHTS['web-hit'] = still([(30, 'rcon', '@WEBHIT')], 110)
# knocked back while standing on slime (12-08, a third report: "these slime blocks cause me to lagback and flag", with
# AntiKB between the Simulation flags): the same three hits on a slime floor long enough to come down on again
FLIGHTS['slime-hit'] = still([(30, 'rcon', '@WEBHIT')], 190)
FLIGHTS['slime-punch'] = still([(30, 'rcon', '@WEBSHOT')], 190)
FLIGHTS['slime-melee'] = still([], 190)
FLIGHTS['slime-wind'] = still([(30, 'rcon', '@WEBWIND')], 190)        # a hit and an explosion's push at once
SLIME_KB = ('slime-hit', 'slime-punch', 'slime-melee', 'slime-wind')
ALTS.update({'slime-hit': 1, 'slime-punch': 1, 'slime-melee': 1, 'slime-wind': 1})
# a slime launcher (12-08, the same player: "standing next to the slime and pressing the button, it should launch me but
# it lags me back and flags"): a piston pushes a slime block into a player standing next to it, or up under a player
# standing on it. A redstone block next to the piston is the button, put there 30 ticks in and taken away at 60
FLIGHTS['launch-side'] = still([(30, 'rcon', 'setblock @LEVER minecraft:redstone_block'), (60, 'rcon', 'setblock @LEVER minecraft:air')], 150)
FLIGHTS['launch-up'] = still([(30, 'rcon', 'setblock @LEVER minecraft:redstone_block'), (60, 'rcon', 'setblock @LEVER minecraft:air')], 170)
# his launcher is a wall of slime: the block that hits the player need not be the one in front of the piston. 'drag' is
# a second slime block stuck to the pushed one, with the player in front of that; 'wall' is 3 wide and 2 high
FLIGHTS['launch-drag'] = still([(30, 'rcon', 'setblock @LEVER minecraft:redstone_block'), (60, 'rcon', 'setblock @LEVER minecraft:air')], 150)
FLIGHTS['launch-wall'] = still([(30, 'rcon', 'setblock @LEVER minecraft:redstone_block'), (60, 'rcon', 'setblock @LEVER minecraft:air')], 150)
ALTS.update({'launch-side': 0, 'launch-up': 2, 'launch-drag': 0, 'launch-wall': 0})
# the launcher itself, as built on the test server (visited 12-08, 51 84 -81 there): a row of 12 slime blocks one block
# over the floor, so at the player's head, with nothing under it. One sticky piston at the south end pushes the end block
# sideways and the other 11 come with it: 12 is all a piston can move. Behind the row a ledge of snow blocks carries
# redstone dust from the button's block at the north end to the piston. The player stands against the row 9 blocks from
# the piston, and it flagged there both times: Simulation .8177, .2642, then the setback's own flags.
#   row       as built
#   row-11    one block shorter, so not at the limit
#   row-near  as built, the player in front of the piston's own block
#   row-bare  no ledge and no dust, the switch right behind the piston
#   row-short 3 blocks, the player in front of the piston's own block
ROW = [(8, 'rcon', 'tp @P @ROWPOS'), (40, 'rcon', 'setblock @LEVER minecraft:redstone_block'),
       (60, 'rcon', 'setblock @LEVER minecraft:quartz_block')]
for _n in ('launch-row', 'launch-row-11', 'launch-row-near', 'launch-row-short'):
    FLIGHTS[_n] = still(ROW, 150)
FLIGHTS['launch-row-bare'] = still([(8, 'rcon', 'tp @P @ROWPOS'), (40, 'rcon', 'setblock @LEVER minecraft:redstone_block'),
                                    (60, 'rcon', 'setblock @LEVER minecraft:air')], 150)
ROW_SOUTH = {'launch-row': 9, 'launch-row-11': 8, 'launch-row-near': 9, 'launch-row-bare': 9, 'launch-row-short': 0}
ALTS.update({n: 0 for n in ROW_SOUTH})
# a wind charge into the body: an explosion's push, which the server sends with the explosion itself
FLIGHTS['web-wind'] = still([(30, 'rcon', '@WEBWIND')], 110)
ALTS.update({'web-wind': 2.6})
# and the same two with no cobweb, standing on the floor
FLIGHTS['floor-punch'] = still([(30, 'rcon', '@WEBSHOT')], 110)
FLIGHTS['floor-hit'] = still([(30, 'rcon', '@WEBHIT')], 110)
# a real hit from a second client, with a Knockback II stick: the server sends that knockback at once, so it also reaches
# a player in a cobweb at full size (an arrow's goes out a tick later, after the 26.x server's cobweb has zeroed it). The
# hitter stands still 2 blocks off and left-clicks three times, through the client's own click handling
FLIGHTS['web-melee'] = still([], 130)
FLIGHTS['floor-melee'] = still([], 130)
MELEE_AT = (40, 62, 84)             # the hitter's own ticks; further apart than the 10 ticks a hit protects for
PRESENT = set()                     # every client on the server, set in main
ALTS.update({'web-melee': 2.8, 'floor-melee': 0})
ALTS.update({'slime-jump': 1, 'slime-jump-held': 1, 'slime-drop': 5, 'slime-walk': 1, 'slime-drop-low': 1.6, 'slime-drop-mid': 3.3,
             'slime-drop-high': 10, 'slime-jump-again': 1, 'slime-jump-sneak': 1, 'web-punch': 2.6, 'web-punch-early': 2.6,
             'web-hit': 2.6, 'floor-punch': 0, 'floor-hit': 0})


def webshot(client, y):
    # 3.5 blocks in front of the body and one block over the feet, 3 blocks a tick: it is in the player two ticks later
    ox, oz = fuzz.origin(client)
    return (f'summon minecraft:arrow {ox + 0.5} {y + 1.2} {oz + 4.0} {{Motion:[0.0d,0.0d,-3.0d],pickup:0b,Tags:["rk"],'
            f'weapon:{{id:"minecraft:bow",count:1,components:{{"minecraft:enchantments":{{"minecraft:punch":2}}}}}}}}')


def row_pos(client, name):
    # against the row's east face (the player is 0.6 wide), in front of the piston's own block for 'near'
    ox, oz = fuzz.origin(client)
    return f'{ox + 0.3} {fuzz.FLOOR_Y + 1} {oz + (9.5 if name == "launch-row-near" else 0.5)}'


def power_pos(client, name):
    ox, oz = fuzz.origin(client)
    if name == 'launch-row-bare':
        return f'{ox - 3} {fuzz.FLOOR_Y + 2} {oz + ROW_SOUTH[name]}'
    if name in ROW_SOUTH:
        return f'{ox} {fuzz.FLOOR_Y + 1} {oz - 3}'
    if name == 'launch-drag':
        return f'{ox + 1} {fuzz.FLOOR_Y + 1} {oz + 3}'
    return f'{ox} {fuzz.FLOOR_Y + 1} {oz + 3}' if name in ('launch-side', 'launch-wall') else f'{ox + 1} {fuzz.FLOOR_Y + 1} {oz}'


def webwind(client, y):
    ox, oz = fuzz.origin(client)
    return f'summon minecraft:wind_charge {ox + 0.5} {y + 1.0} {oz + 3.0} {{Motion:[0.0d,0.0d,-1.5d],Tags:["rk"]}}'


def webhit(client, y):
    ox, oz = fuzz.origin(client)
    return f'damage AidanFuzz{client} 1 minecraft:mob_attack at {ox + 0.5} {y + 1.2} {oz + 3.5}'


def hitter_schedule(hitter, client, name, rep):
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{hitter}'
    y = fuzz.FLOOR_Y + (3 if name.startswith('web-') else 2 if name.startswith('slime-') else 1)
    lines = [f'0 rcon tp {p} {ox + 0.5} {y} {oz + 2.75} 180 0', f'1 sync {ox + 0.5} {float(y)} {oz + 2.75}']
    lines += [f'{t + rep % 8} lclick' for t in MELEE_AT]              # a different tick each run
    lines.append(f'{MELEE_AT[-1] + 30} end')
    return '\n'.join(lines) + '\n'


def pool(client, grow=0, up=0):
    ox, oz = fuzz.origin(client)
    return f'{ox - 1 - grow} {fuzz.FLOOR_Y + 1 + up} {oz - 1 - grow} {ox + 1 + grow} {fuzz.FLOOR_Y + 1 + up} {oz + 1 + grow}'


def schedule(client, name, marker, y, mid):
    ox, oz = fuzz.origin(client)
    p = f'AidanFuzz{client}'
    yaw, pitch, _, ticks, events = FLIGHTS[name]
    if name in SLABS:
        y = y + 0.5
    lines = [(0, f'0 rcon tp {p} {ox + 0.5} {y} {oz + 0.5} {yaw} {pitch}'), (1, f'1 sync {ox + 0.5} {float(y)} {oz + 0.5}'),
             (2, f'2 rcon say FUZZ c{client} s{marker} start')]
    # @SLAB: 0.005 short of touching the slab row slabs() lays at z + 4 (the player is 0.6 wide)
    if name.startswith('lim-'):
        events = [(t, action, arg.replace('@A', lim_blocks(client)['A']).replace('@B', lim_blocks(client)['B'])
                   .replace('@C', lim_blocks(client)['C']).replace('@D', lim_blocks(client)['D'])) for t, action, arg in events]
    lines += [(t, f'{t} {action} {arg.replace("@POOL", pool(client) if name.startswith("rip-") else "").replace("@P", p).replace("@SLAB", f"{ox + 0.5} {y} {oz + 3.695}").replace("@WEBSHOT", webshot(client, y)).replace("@WEBHIT", webhit(client, y)).replace("@WEBWIND", webwind(client, y)).replace("@LEVER", power_pos(client, name) if name.startswith("launch-") else "").replace("@ROWPOS", row_pos(client, name) if name in ROW_SOUTH else "")}') for t, action, arg in events]
    # 12 more entities in view while a rocket is burning (the fifth rocket fires at 118)
    lines += [(120, f'120 rcon execute at {p} run summon minecraft:armor_stand ~ ~-6 ~ {STAND}')] * (12 if mid else 0)
    end = ticks + 10
    # back on the plot before the end marker's wait, so the next flight never starts from a fall
    lines += [(end, f'{end} rcon say FUZZ c{client} s{marker} end'),
              (end + 1, f'{end + 1} rcon tp {p} {ox + 0.5} {fuzz.FLOOR_Y + 1} {oz + 0.5} 0 0'), (end + 6, f'{end + 6} end')]
    return '\n'.join(line for _, line in sorted(lines, key=lambda x: x[0])) + '\n'


_marks = itertools.count(1)


def fly(rc, tail, client, version, name, rep):
    p = f'AidanFuzz{client}'
    ox, oz = fuzz.origin(client)
    y = fuzz.FLOOR_Y + 1 + ALTS.get(name, ALT)
    strip = name in ('land', 'landw') and 'FUZZ_FLOOR_Y' in os.environ     # the superflat plots have ground all the way
    marker = 800_000_000 + next(_marks)
    duration = FLIGHTS[name][2]
    crowd, mid = CROWDS[rep % len(CROWDS)], name == 'multi8' and rep % 2 == 1
    # effect clear: a flight has the effects it names and no others (the warm-up scenario's last 120 s)
    before = [f'clear {p}', 'kill @e[type=minecraft:firework_rocket]', 'kill @e[tag=rk]', f'effect clear {p}',
              f'effect give {p} minecraft:resistance 600 4 true', f'item replace entity {p} armor.chest with minecraft:elytra',
              f'item replace entity {p} weapon.mainhand with minecraft:firework_rocket[minecraft:fireworks={{flight_duration:{duration}}}] 64']
    before += [f'summon minecraft:armor_stand {ox - 5 + k % 10}.5 {fuzz.FLOOR_Y + 1} {oz - 5 + k // 10}.5 {STAND}' for k in range(crowd)]
    if name == 'wall':
        before.append(f'fill {wall(client, y)} minecraft:stone')
    if strip:
        before.append(f'fill {runway(client)} minecraft:stone')
    if name in STEPS:
        before += [f'fill {slabs(client)} minecraft:stone_slab', f'item replace entity {p} armor.chest with minecraft:air']
    if name == 'stepwall':
        before += [f'fill {slabs(client)} minecraft:stone', f'fill {slabs(client, 1)} minecraft:stone']
    if name in ('efall', 'elev', 'elev0', 'elevstand', 'slowjump'):
        before.append(f'item replace entity {p} armor.chest with minecraft:air')
    if name in ('slowfall', 'slowblast'):
        before.append(f'effect give {p} minecraft:slow_falling 600 0 true')
    if name.startswith('lim-'):
        before += [f'item replace entity {p} armor.chest with minecraft:air',
                   f'item replace entity {p} weapon.mainhand with minecraft:stick',
                   f'item replace entity {p} weapon.offhand with minecraft:cobblestone 64',
                   f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 5} {oz + 6} minecraft:air']
    if name.startswith('use-'):
        before += [f'item replace entity {p} armor.chest with minecraft:air',
                   f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 5} {oz + 40} minecraft:air']
        if 'shield' in name:
            before += [f'item replace entity {p} hotbar.0 with minecraft:diamond_sword', f'item replace entity {p} weapon.offhand with minecraft:shield']
        elif name.startswith('use-bow'):
            before += [f'item replace entity {p} hotbar.0 with minecraft:bow', f'item replace entity {p} inventory.0 with minecraft:arrow 64']
        else:
            before += [f'item replace entity {p} hotbar.0 with minecraft:golden_apple 64', f'item replace entity {p} hotbar.1 with minecraft:stick']
    if name.startswith(('slime-', 'web-', 'floor-', 'launch-')):
        before += [f'item replace entity {p} armor.chest with minecraft:air', f'item replace entity {p} weapon.mainhand with minecraft:air',
                   f'attribute {p} minecraft:knockback_resistance base set 0']
    if name.startswith('slime-'):
        # nothing over the slime: the warm-up scenario can leave a ceiling 3 or 4 blocks over the floor
        before += [f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 13} {oz + 2} minecraft:air',
                   f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 1} {oz + 2} minecraft:slime_block']
        if name in SLIME_KB:
            before += [f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 12} {ox + 2} {fuzz.FLOOR_Y + 13} {oz + 3} minecraft:air',
                       f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 12} {ox + 2} {fuzz.FLOOR_Y + 1} {oz + 3} minecraft:slime_block']
    if name.startswith('launch-'):
        # an obsidian floor (slime drags any block next to it that can move, and a piston gives up past 12 blocks: on
        # stone the sideways one never fired, 12-08) with room to be thrown along it and above it, then the piston and
        # the slime block
        before += [f'fill {ox - 1} {fuzz.FLOOR_Y} {oz - 16} {ox + 1} {fuzz.FLOOR_Y} {oz + 4} minecraft:obsidian',
                   f'fill {ox - 1} {fuzz.FLOOR_Y + 1} {oz - 16} {ox + 1} {fuzz.FLOOR_Y + 14} {oz + 4} minecraft:air']
        if name == 'launch-side':
            before += [f'setblock {ox} {fuzz.FLOOR_Y + 1} {oz + 2} minecraft:piston[facing=north]',
                       f'setblock {ox} {fuzz.FLOOR_Y + 1} {oz + 1} minecraft:slime_block']
        elif name == 'launch-drag':
            before += [f'setblock {ox + 1} {fuzz.FLOOR_Y + 1} {oz + 2} minecraft:piston[facing=north]',
                       f'fill {ox} {fuzz.FLOOR_Y + 1} {oz + 1} {ox + 1} {fuzz.FLOOR_Y + 1} {oz + 1} minecraft:slime_block']
        elif name == 'launch-wall':
            before += [f'setblock {ox} {fuzz.FLOOR_Y + 1} {oz + 2} minecraft:piston[facing=north]',
                       f'fill {ox - 1} {fuzz.FLOOR_Y + 1} {oz + 1} {ox + 1} {fuzz.FLOOR_Y + 2} {oz + 1} minecraft:slime_block']
        elif name in ROW_SOUTH:
            south, fy = oz + ROW_SOUTH[name], fuzz.FLOOR_Y
            before += [f'fill {ox - 4} {fy} {oz - 6} {ox + 8} {fy} {oz + 12} minecraft:obsidian',
                       f'fill {ox - 4} {fy + 1} {oz - 6} {ox + 8} {fy + 8} {oz + 12} minecraft:air']
            if name != 'launch-row-bare':
                # the ledge, the two blocks at the north end (the second is the button's), and the dust on all of them
                before += [f'fill {ox - 2} {fy + 1} {oz - 3} {ox - 2} {fy + 1} {south} minecraft:snow_block',
                           f'fill {ox - 1} {fy + 1} {oz - 3} {ox} {fy + 1} {oz - 3} minecraft:quartz_block',
                           f'fill {ox - 2} {fy + 2} {oz - 3} {ox - 2} {fy + 2} {south - 1} minecraft:redstone_wire',
                           f'fill {ox - 1} {fy + 2} {oz - 3} {ox} {fy + 2} {oz - 3} minecraft:redstone_wire']
            before += [f'setblock {ox - 2} {fy + 2} {south} minecraft:sticky_piston[facing=east]',
                       f'fill {ox - 1} {fy + 2} {oz - 2} {ox - 1} {fy + 2} {south} minecraft:slime_block']
        else:
            before += [f'setblock {ox} {fuzz.FLOOR_Y + 1} {oz} minecraft:piston[facing=up]',
                       f'setblock {ox} {fuzz.FLOOR_Y + 2} {oz} minecraft:slime_block']
    if name.startswith('floor-'):
        before.append(f'fill {ox - 2} {fuzz.FLOOR_Y} {oz - 4} {ox + 2} {fuzz.FLOOR_Y} {oz + 2} minecraft:stone')
    if name.startswith('web-'):
        before += [f'fill {ox - 1} {fuzz.FLOOR_Y + 1} {oz - 1} {ox + 1} {fuzz.FLOOR_Y + 5} {oz + 1} minecraft:air',
                   f'setblock {ox} {fuzz.FLOOR_Y + 3} {oz} minecraft:cobweb']
    hitter = None
    if name.endswith('-melee'):
        hitter = min(c for c in PRESENT if c != client)
        ph = f'AidanFuzz{hitter}'
        # the hits have to hurt for the server to send their knockback from the attack itself
        before += [f'effect clear {p} minecraft:resistance', f'effect give {p} minecraft:instant_health 1 4 true',
                   f'gamemode survival {ph}', f'clear {ph}', f'effect clear {ph}',
                   f'item replace entity {ph} weapon.mainhand with minecraft:stick[minecraft:enchantments={{"minecraft:knockback":2}}]']
        if name.startswith('web-'):
            # a 3 by 3 cobweb layer, so the knockback leaves the player in it, and a ledge for the hitter level with its
            # top: the hitter's eye line passes over the cobweb into the player's upper body
            before += [f'fill {ox - 1} {fuzz.FLOOR_Y + 1} {oz - 1} {ox + 1} {fuzz.FLOOR_Y + 6} {oz + 4} minecraft:air',
                       f'fill {ox - 1} {fuzz.FLOOR_Y + 3} {oz - 1} {ox + 1} {fuzz.FLOOR_Y + 3} {oz + 1} minecraft:cobweb',
                       f'fill {ox} {fuzz.FLOOR_Y + 2} {oz + 2} {ox} {fuzz.FLOOR_Y + 2} {oz + 3} minecraft:stone']
        elif name.startswith('floor-'):
            before += [f'fill {ox - 2} {fuzz.FLOOR_Y} {oz - 4} {ox + 2} {fuzz.FLOOR_Y} {oz + 4} minecraft:stone',
                       f'fill {ox - 1} {fuzz.FLOOR_Y + 1} {oz - 4} {ox + 1} {fuzz.FLOOR_Y + 4} {oz + 4} minecraft:air']
    if name.startswith('rip-'):
        before.append(f'item replace entity {p} weapon.mainhand with {TRIDENT}')
        if name != 'rip-rain-glide':
            before.append(f'item replace entity {p} armor.chest with minecraft:air')
        if name.startswith('rip-switch'):
            before += [f'item replace entity {p} weapon.mainhand with minecraft:air',
                       f'item replace entity {p} hotbar.0 with minecraft:shield', f'item replace entity {p} hotbar.1 with {TRIDENT}']
        if name in POOLS:
            # open sky first: the warm-up scenario can leave blocks over the plot, and a launch into them is another flight
            before += [f'fill {ox - 3} {fuzz.FLOOR_Y + 2} {oz - 3} {ox + 3} {fuzz.FLOOR_Y + 70} {oz + 3} minecraft:air',
                       f'fill {pool(client, 1)} minecraft:glass',
                       f'fill {pool(client)} ' + ('minecraft:stone_slab[type=bottom,waterlogged=true]' if name in SLABS
                                                  else 'minecraft:air' if name.startswith('rip-bucket') else 'minecraft:water')]
            if name == 'rip-deep':
                before += [f'fill {pool(client, 1, 1)} minecraft:glass', f'fill {pool(client, 0, 1)} minecraft:water']
            if name == 'rip-ceiling':
                before.append(f'fill {pool(client, 0, 3)} minecraft:stone')
        if name in RAIN:
            before.append('weather rain')
    for cmd in before:
        rc(cmd)
    time.sleep(0.7)                                     # the elytra and the stands have to reach the client first
    path = os.path.join(fuzz.OUT, f'rocket-sched-c{client}.txt')
    with open(path, 'w') as f:
        f.write(schedule(client, name, marker, y, mid))
    trace = f'{version}-c{client}-{name}-{rep}.txt'
    # 1.8 has no names for the rocket trace's breakpoints; the hit trace reads the same tick and needs none of them
    env = dict(os.environ, JDWP_PORT=str(5005 + client), **{'HIT_TRACE' if version.startswith('1.8') else 'ROCKET_TRACE': os.path.join(OUT, trace)})
    if MAP:
        env['ROCKET_MAP'] = '1'                          # the old client's entity hash map, slot by slot (KeyDriver.mapLine)
    nm = os.environ.get(f'NAMES_{client}') or os.environ.get('NAMES')
    names = [os.path.join(COBWEB, nm)] if nm else []
    rec = {'version': version, 'client': client, 'flight': name, 'rep': rep, 'marker': marker, 'trace': trace,
           'crowd': crowd, 'mid': mid, 'ticks': FLIGHTS[name][3] + 16}
    hp = None
    if hitter:
        hpath = os.path.join(fuzz.OUT, f'rocket-sched-h{hitter}.txt')
        with open(hpath, 'w') as f:
            f.write(hitter_schedule(hitter, client, name, rep))
        henv = dict(os.environ, JDWP_PORT=str(5005 + hitter), HIT_TRACE=os.path.join(OUT, trace.replace('.txt', '-hitter.txt')))
        hn = os.environ.get(f'NAMES_{hitter}') or os.environ.get('NAMES')
        hp = subprocess.Popen([JAVA, '-cp', COBWEB, 'KeyDriver', hpath] + ([os.path.join(COBWEB, hn)] if hn else []), env=henv,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        rec['hitter'] = hitter
    t0 = time.time()
    try:
        r = subprocess.run([JAVA, '-cp', COBWEB, 'KeyDriver', path] + names, env=env, capture_output=True, text=True,
                           timeout=FLIGHTS[name][3] / 20 + 120)
        rec['seconds'] = round(time.time() - t0, 1)
        rec['driver'] = (r.stdout + r.stderr).strip().splitlines()[-3:]
        rec['flags'] = [['DriverError', '']] if r.returncode else [list(f) for f in tail.result(client, marker)]
    except subprocess.TimeoutExpired as e:
        rec['flags'] = [['DriverTimeout', '']]
        # what the driver had printed by then says where it stopped: before or after "attached; running"
        said = [x.decode(errors='replace') if isinstance(x, bytes) else (x or '') for x in (e.stdout, e.stderr)]
        rec['driver'] = ''.join(said).strip().splitlines()[-3:]
    finally:
        if hp:
            try:
                said, _ = hp.communicate(timeout=60)
                rec['hitter_driver'] = (said or '').strip().splitlines()[-2:]
            except subprocess.TimeoutExpired:
                hp.kill()
                rec['hitter_driver'] = ['timeout']
            hx, hz = fuzz.origin(hitter)
            rc(f'clear AidanFuzz{hitter}')
            rc(f'tp AidanFuzz{hitter} {hx + 0.5} {fuzz.FLOOR_Y + 1} {hz + 0.5} 0 0')
            rc(f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 7} {oz + 4} minecraft:air')
        if name == 'wall':
            rc(f'fill {wall(client, y)} minecraft:air')
        if strip:
            rc(f'fill {runway(client)} minecraft:air')
        if name in STEPS:
            rc(f'fill {slabs(client)} minecraft:air')
            rc(f'fill {slabs(client, 1)} minecraft:air')
        if name.startswith('lim-'):
            rc(f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 5} {oz + 6} minecraft:air')
        if name in POOLS:
            rc(f'fill {pool(client, 1)} minecraft:air')
            rc(f'fill {pool(client, 1, 1)} minecraft:air')
            rc(f'fill {pool(client, 0, 3)} minecraft:air')
        if name in RAIN:
            rc('weather clear')
        if name.startswith(('slime-', 'web-')):
            rc(f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 2} {ox + 2} {fuzz.FLOOR_Y + 7} {oz + 2} minecraft:air')
        if name in SLIME_KB:
            rc(f'fill {ox - 2} {fuzz.FLOOR_Y + 1} {oz - 12} {ox + 2} {fuzz.FLOOR_Y + 7} {oz + 3} minecraft:air')
        if name.startswith('launch-'):
            rc(f'fill {ox - 1} {fuzz.FLOOR_Y + 1} {oz - 16} {ox + 1} {fuzz.FLOOR_Y + 14} {oz + 4} minecraft:air')
        if name in ROW_SOUTH:
            rc(f'fill {ox - 4} {fuzz.FLOOR_Y + 1} {oz - 6} {ox + 8} {fuzz.FLOOR_Y + 8} {oz + 12} minecraft:air')
        rc('kill @e[type=minecraft:arrow]')
        rc('kill @e[tag=rk]')
        rc(f'clear {p}')
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('label')
    ap.add_argument('--clients', default='1,2')
    ap.add_argument('--client-versions', default='', help='e.g. 1=1.14.4,2=1.21.8 (a client left out is 26.3)')
    ap.add_argument('--reps', type=int, default=3)
    ap.add_argument('--multi', type=int, default=6, help='runs of the eight rocket flight')
    ap.add_argument('--only', default='', help='comma-separated flight names')
    ap.add_argument("--map", default="", help="anything but empty: also record the old client entity hash map")
    a = ap.parse_args()
    global MAP
    MAP = bool(a.map)
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(fuzz.OUT, exist_ok=True)
    clients = [int(c) for c in a.clients.split(',')]
    versions = dict(x.split('=') for x in a.client_versions.split(',') if x)
    PRESENT.update(clients)
    PRESENT.update(int(k) for k in versions)
    names = [n for n in FLIGHTS if not a.only or n in a.only.split(',')]
    names = [n for n in names if not n.endswith('-melee') or len(PRESENT) > 1]      # a hit needs someone to deliver it
    work = [(n, k) for n in names for k in range(a.multi if n == 'multi8' else a.reps)]
    tail = fuzz.Tail()
    tail.start()
    rc = Rcon()
    t0 = time.time()
    records, failing = [], {c: 0 for c in clients}
    for c in clients:
        fuzz.play(rc, tail, fuzz.scenario(c * 1_000_000 - 1, ticks=20), c)              # warm-up, like the suite
    for name, rep in work:
        for c in clients:
            if failing[c] >= 4:                         # a client that is gone: no point timing out 20 more times
                continue
            rec = fly(rc, tail, c, versions.get(str(c), '26.3'), name, rep)
            records.append(rec)
            failing[c] = failing[c] + 1 if any(f[0] in ('DriverError', 'DriverTimeout') for f in rec['flags']) else 0
    json.dump({'label': a.label, 'minutes': round((time.time() - t0) / 60, 1), 'flights': records},
              open(os.path.join(OUT, f'rocket-{a.label}.json'), 'w'), indent=1)
    errors = sum(1 for r in records if any(f[0] in ('DriverError', 'DriverTimeout') for f in r['flags']))
    flagged = sum(1 for r in records if fuzz.real([tuple(f) for f in r['flags']]))
    print(f'rocket {a.label}: {len(records)} flights in {round((time.time() - t0) / 60, 1)} min, '
          f'{flagged} with a Grim flag, driver errors {errors}')


if __name__ == '__main__':
    main()
