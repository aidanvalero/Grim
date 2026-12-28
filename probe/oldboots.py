#!/usr/bin/env python3
# Does Grim's item use reset work on a server version? 12-27, for GrimAnticheat/Grim #3139, which moves it into the server's
# packet queue. Every platform gets a fresh server with Grim and ViaVersion and one real 26.4.1 client:
#   1. it holds right click on golden apples for 5 s. Every bite starts with a use item packet, Grim resets the use right before
#      the server handles that one. Run too late the reset would end the bite, so it has to get to eat 2 or 3 of them
#   2. it keeps holding right click while the server takes the apples and hands out others, every second: the item in the hand
#      changes its type, so Grim resets the use
#   3. it switches the slot in the middle of eating, three times
#   4. it hits a pig three times (not on Folia, no summon at a fixed spot there)
# Nothing here expects a flag. Two servers at a time, each with its own ports.
#   platforms.py <grim jar> <label> <platform>...      paper-1.8.8, folia-1.20.4, spigot-1.21.11 (that jar in /probe2)
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
JAR, LABEL, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
CLIENT, VIA = '26.4.1', '5.13.2'
OUT, HAD = '/out', 20
UA = {'User-Agent': 'grim-rig'}
lock, rows = threading.Lock(), []

import random
sys.path.insert(0, '/stage/fuzz'); sys.path.insert(0, '/stage/cobweb'); sys.modules['drive'] = type(sys)('drive')      # fuzz.py wants the rig's driver module, only its scenarios are used here
for x in ('Rcon', 'JAVA', 'HERE', 'SERVER_LOG', 'ANSI'): setattr(sys.modules['drive'], x, None)
import fuzz
OLD = {'blue_ice': 'packed_ice', 'honey_block': 'slime', 'slime_block': 'slime', 'mud': 'soul_sand', 'stone_slab[type=bottom]': 'stone_slab 0', 'stone_slab[type=top]': 'stone_slab 8', 'oak_stairs[facing=north]': 'oak_stairs 3',
       'oak_stairs[facing=east]': 'oak_stairs 0', 'oak_trapdoor[half=bottom,open=false]': 'trapdoor 0', 'oak_trapdoor[half=top,open=false]': 'trapdoor 8', 'oak_fence': 'fence', 'white_carpet': 'carpet 0', 'snow[layers=2]': 'snow_layer 1',
       'snow[layers=5]': 'snow_layer 4', 'scaffolding': 'web', 'cobweb': 'web', 'powder_snow': 'web', 'ladder[facing=north]': 'ladder 2', 'oak_fence_gate[open=true]': 'fence_gate 4', 'lantern': 'torch', 'chain': 'iron_bars', 'composter': 'cauldron 0',
       'end_rod': 'torch'}


def keys(events, t0):      # the scenario's keys and turns, turns at most 30 degrees a tick like in the rig
    out, cur = [], 0.0
    for t, a, b in events:
        if a in ('look', 'flick'):
            to = float(b.split()[0]); ls = []
            if a == 'look': _, cur = fuzz.turn(ls, t + t0, cur, to); out += ls
            else: cur = to; out.append((t + t0, f'{t + t0} look {b}'))
        else: out.append((t + t0, f'{t + t0} {a} {b}'))
    return out


def moves(seed, y):
    sc = fuzz.scenario(seed); tell = []
    for kind, c, b in sc['build']:
        b = OLD.get(b, b); at = f'{c[0]} {y - 1 + c[1]} {c[2]}' + (f' {c[3]} {y - 1 + c[4]} {c[5]}' if kind == 'fill' else ''); tell.append(('fill ' if kind == 'fill' else 'setblock ') + at + ' minecraft:' + b)
    tell += [f'effect NAME minecraft:{n} 120 {a} true' for n, a in sc['effects'] if n != 'slow_falling']
    l = keys([(0, 'look', f"{sc['yaw'] % 360} 0")] + [(t + 40, a, (f'{float(b.split()[0]) % 360} 0' if a in ('look', 'flick') else b)) for t, a, b in sc['events']], 2); end = sc['ticks'] + 60
    return [x for _, x in sorted(l, key=lambda x: x[0])] + [f'{end} end'], tell


def actions(seed, y):
    r = random.Random(seed); ev, t, yaw, pitch = [(0, 'grab', 'on')], 6, 0.0, 0.0; held = set()
    kit = [('diamond_sword', 1), ('diamond_pickaxe', 1), ('cobblestone', 64), ('golden_apple', 32), ('bow', 1), ('dirt', 64), ('fishing_rod', 1), ('ender_pearl', 4), ('arrow', 64)]
    tell = [f'replaceitem entity NAME slot.hotbar.{i} minecraft:{n} {c}' for i, (n, c) in enumerate(kit)] + [f'summon PIG {x} {y} {z} {{NoAI:1,Silent:1}}' for x, z in ((.5, 2.8), (3.2, .5), (-2.2, -1.5))]
    def aim(t, a, b):
        nonlocal yaw, pitch
        a, b = round(a, 4), round(b, 4)
        while abs(a - yaw) > 1e-6 or abs(b - pitch) > 1e-6:
            yaw = round(yaw + max(-25, min(25, a - yaw)), 4); pitch = round(pitch + max(-20, min(20, b - pitch)), 4); ev.append((t, 'look', f'{yaw} {pitch}')); t += 1
        return t
    while t < 260:
        want = {k for k, q in (('forward', .5), ('sprint', .25), ('sneak', .15), ('jump', .15), ('left', .12), ('right', .12)) if r.random() < q}
        for k in sorted(held - want): ev.append((t, 'up', k))
        for k in sorted(want - held): ev.append((t, 'down', k))
        held = want; what = r.choice(['hit', 'hit', 'place', 'place', 'dig', 'eat', 'bow', 'block', 'slots', 'rod', 'drop', 'pillar'])
        slot = {'hit': 0, 'place': 2, 'dig': 1, 'eat': 3, 'bow': 4, 'block': 0, 'slots': r.randint(0, 5), 'rod': 6, 'drop': 5, 'pillar': 5}[what]; ev.append((t, 'press', f'hotbar {slot}')); t += r.randint(0, 2)
        if what == 'hit':
            t = aim(t, r.choice([0, -90, 120]) + r.uniform(-4, 4), r.uniform(20, 40))
            for _ in range(r.randint(1, 6)): ev.append((t, 'lclick', '')); t += r.randint(2, 11)
        elif what in ('place', 'pillar'):
            t = aim(t, r.uniform(-180, 180) if what == 'place' else yaw, r.uniform(45, 75) if what == 'place' else 89.0)
            if what == 'pillar': ev.append((t, 'down', 'jump')) if 'jump' not in held else None
            ev.append((t + 1, 'down', 'use')); n = r.randint(3, 26); ev.append((t + 1 + n, 'up', 'use')); t += n + 2
            if what == 'pillar' and 'jump' not in held: ev.append((t, 'up', 'jump'))
        elif what == 'dig': t = aim(t, r.uniform(-180, 180), r.uniform(40, 85)); n = r.randint(5, 40); ev += [(t, 'down', 'attack'), (t + n, 'up', 'attack')]; t += n + 1
        elif what in ('eat', 'bow', 'block', 'rod'): n = r.randint(2, 45) if what != 'rod' else r.randint(1, 3); ev += [(t, 'down', 'use'), (t + n, 'up', 'use')]; t += n + 1
        elif what == 'slots':
            for _ in range(r.randint(1, 5)): ev.append((t, 'press', f'hotbar {r.randint(0, 6)}')); t += r.randint(1, 4)
        elif what == 'drop': ev.append((t, 'press', 'drop')); t += 2
        t += r.randint(0, 6)
    for k in sorted(held): ev.append((t, 'up', k))
    ev += [(t + 1, 'grab', 'off'), (t + 8, 'end', '')]
    return [f'{a} {b} {c}'.strip() for a, b, c in sorted(ev, key=lambda e: e[0])], tell



def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except Exception:
            if i == 3: raise
            time.sleep(8 * (i + 1))


def via():
    q = urllib.parse.urlencode({'loaders': '["paper"]'})
    v = next(v for v in json.loads(get(f'https://api.modrinth.com/v2/project/viaversion/version?{q}')) if v['version_number'] == VIA)
    open('/tmp/via.jar', 'wb').write(get(v['files'][0]['url']))


def one(p, k):
    kind, v = p.split('-', 1); t = tuple(int(x) for x in v.split('.')); name = f'L{k}' + re.sub(r'\W', '', p)[-12:]
    d, port, jdwp = f'/srv/{p}', 25600 + k, 5006 + k
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'grim': 'no', 'in': 'no', 'eaten': '-', 'commands': '-', 'flags': '-', 'errors': '-', 'first': ''}
    if kind == 'spigot': os.link(f'/probe2/{p}.jar', d + '/server.jar') if os.stat('/probe2').st_dev == os.stat(d).st_dev else open(d + '/server.jar', 'wb').write(open(f'/probe2/{p}.jar', 'rb').read())
    else: open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in ((JAR, 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar')): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
    os.makedirs(d + '/plugins/GrimAC', exist_ok=True); open(d + '/plugins/GrimAC/punishments.yml', 'w').write(open('/stage/punishments.yml').read())
    os.makedirs(d + '/plugins/ViaVersion', exist_ok=True); open(d + '/plugins/ViaVersion/config.yml', 'w').write('fix-1_21-placement-rotation: false\n')
    java = '/opt/jdk/bin/java' if t >= (26,) else '/opt/jdk21/bin/java' if t >= (1, 20, 5) else '/opt/jre17/bin/java'
    flat = 'minecraft\\:flat' if t >= (1, 19) else 'flat' if t >= (1, 16) else 'FLAT'
    y = -60 if t >= (1, 18) else 4
    open(d + '/eula.txt', 'w').write('eula=true\n')
    open(d + '/server.properties', 'w').write(f'online-mode=false\nwhite-list=false\nserver-port={port}\nlevel-type={flat}\nspawn-protection=16\nview-distance=4\nsimulation-distance=4\n'
        'use-native-transport=false\ndifficulty=easy\ngamemode=survival\nspawn-monsters=false\nspawn-animals=false\ngenerate-structures=false\nmax-tick-time=-1\nenable-rcon=false\n')
    log = open(d + '/console.log', 'wb')
    srv = subprocess.Popen([java, '-DPaper.IgnoreJavaVersion=true', '-Dterminal.jline=false', '-Dterminal.ansi=false', '-Djline.terminal=jline.UnsupportedTerminal', '-Xms512M', '-Xmx1536M',
                            '-jar', 'server.jar', '--nogui' if t >= (1, 21, 9) else 'nogui'], cwd=d, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    con = lambda: open(d + '/console.log', encoding='utf-8', errors='replace').read()
    def cmd(c):
        try: srv.stdin.write((c + '\n').encode()); srv.stdin.flush()
        except OSError: pass
    def until(rx, s, also=lambda: False):
        end = time.time() + s
        while time.time() < end:
            m = re.search(rx, con())
            if m: return m
            if srv.poll() is not None or also(): return None
            time.sleep(.5)
    cl = None
    try:
        if not until(r'Done \([\d.,]+ ?m?s\)', 300): raise RuntimeError('server never got to Done')
        r['starts'] = 'yes'; r['grim'] = 'yes' if re.search(r'(?i)grim', con()) and not re.search(r'(?i)error occurred while enabling grim|could not load.*grim|disabling grimac|\[GrimAC\] Failed to start', con()) else 'no'
        os.makedirs(f'/mc/{p}'); open(f'/mc/{p}/options.txt', 'w').write(open('/stage/options.txt').read())
        hits = []; joins = 0
        def join():
            nonlocal cl, joins
            if cl:
                try: os.killpg(cl.pid, signal.SIGKILL)
                except OSError: pass
                time.sleep(5)
            joins += 1
            cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port),
                                   '--jvm', '/opt/jdk/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}.log', 'ab'), stderr=subprocess.STDOUT, start_new_session=True,
                                  env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
            end = time.time() + 200
            while len(re.findall(name + r' ?\[.*logged in with entity id', con())) < joins:
                if time.time() > end or cl.poll() is not None or srv.poll() is not None: raise RuntimeError(f'join {joins} never got in')
                time.sleep(.5)
            time.sleep(14)
        join(); r['in'] = 'yes'
        new = t >= (1, 13); give = (lambda q, it, n: f'replaceitem entity {name} slot.hotbar.{q} minecraft:{it} {n}') if not new else (lambda q, it, n: f'replaceitem entity {name} hotbar.{q} minecraft:{it} {n}') if t < (1, 17) else (lambda q, it, n: f'item replace entity {name} hotbar.{q} with minecraft:{it} {n}')
        for g in ('doTileDrops false', 'doMobSpawning false', 'doDaylightCycle false'): cmd('gamerule ' + g)
        cmd(f'gamemode survival {name}' if new else f'gamemode 0 {name}')
        # Depth Strider 3 boots. ViaVersion tells a 1.21+ client about them when it closes its inventory (LegacyChangeItemListener), or on Paper's own slot event
        boots = (f'replaceitem entity {name} slot.armor.feet minecraft:diamond_boots 1 0 {{ench:[{{id:8s,lvl:3s}}]}}' if not new else f'replaceitem entity {name} armor.feet minecraft:diamond_boots{{Enchantments:[{{id:"minecraft:depth_strider",lvl:3}}]}} 1' if t < (1, 17)
                 else f'item replace entity {name} armor.feet with minecraft:diamond_boots{{Enchantments:[{{id:"minecraft:depth_strider",lvl:3}}]}} 1')
        cmd(f'fill -4 {y} -2 4 {y + 12} 26 minecraft:air'); cmd(f'fill -4 {y} -2 4 {y + 4} 26 minecraft:stone'); cmd(f'fill -3 {y + 1} -1 3 {y + 4} 25 minecraft:water'); time.sleep(1)
        F, J = ('down', 'forward'), ('down', 'jump')
        def swim(gear, close):
            for way, keys2 in (('walking under water', [(30, *F)]), ('swimming up', [(30, *F), (30, *J)])):
                cmd(f'tp {name} 0.5 {y + 1} 0.5 0 0'); cmd(f'effect give {name} minecraft:water_breathing 60 1 true' if new else f'effect {name} minecraft:water_breathing 60 1 true'); time.sleep(1.0); act = f'{gear}, {way}'; cmd(f'say flight {act}'); n = len(con())
                ev = [(4, 'grab', 'on'), (6, 'look', '0 0')] + ([(8, 'close', '')] if close else []) + keys2 + [(75, 'up', x[2]) for x in keys2] + [(80, 'grab', 'off'), (90, 'end', '')]
                open(f'/tmp/{p}.sched', 'w').write('\n'.join(f'{a} {b} {c}'.strip() for a, b, c in sorted(ev, key=lambda e: e[0])) + '\n')
                k3 = subprocess.run(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
                time.sleep(.5); f = re.findall(re.escape(name) + r' (?:§.)*failed (\w+)\*? \(x\d+\) ?([^\n]{0,70})', con()[n:]); c2 = {}
                for a, b in f: c2.setdefault(a, []).append(b.strip())
                hits.append(f'{act} / dig: ' + (', '.join(f'{a} {len(b)} ({b[0]})' for a, b in c2.items()) or 'nothing') + ('' if 'done' in k3.stdout else ' DRIVER ' + k3.stdout[-160:].replace('\n', ' '))); print(p, LABEL, hits[-1], flush=True)
        def run(act, before):      # sprints ahead on stone in the world it's in, flags count from before the world change on
            cmd(f'say flight {act}'); n = len(con()); before(); time.sleep(4)
            ev = [(4, 'grab', 'on'), (6, 'look', '0 0'), (12, *F), (12, 'down', 'sprint'), (60, 'up', 'sprint'), (60, 'up', 'forward'), (66, 'grab', 'off'), (72, 'end', '')]
            open(f'/tmp/{p}.sched', 'w').write('\n'.join(f'{a} {b} {c}'.strip() for a, b, c in ev) + '\n')
            k3 = subprocess.run(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
            time.sleep(.5); f = re.findall(re.escape(name) + r' (?:§.)*failed (\w+)\*? \(x\d+\) ?([^\n]{0,70})', con()[n:]); c2 = {}
            for a, b in f: c2.setdefault(a, []).append(b.strip())
            cmd(f'data get entity {name} Pos'); time.sleep(.6); at = re.findall(r'has the following entity data: \[([^\]]*)\]', con()[n:])
            hits.append(f'{act}, ended at {at[-1] if at else "?"} / dig: ' + (', '.join(f'{a} {len(b)} ({b[0]})' for a, b in c2.items()) or 'nothing') + ('' if 'done' in k3.stdout else ' DRIVER ' + k3.stdout[-160:].replace('\n', ' '))); print(p, LABEL, hits[-1], flush=True)
        swim('no boots', 0); cmd(boots); time.sleep(1); swim('boots put on', 0)
        for _ in range(2):
            join(); swim('joined with the boots on', 0); swim('closed the inventory after that', 1)
        if t >= (1, 16):      # ViaVersion sends all of its attributes again after every respawn packet, with a plain movement speed
            cmd('gamerule keepInventory true'); cmd('gamerule doImmediateRespawn true'); cmd(f'spawnpoint {name} 0 {y + 6} 10')
            for _ in range(2): cmd(f'kill {name}'); time.sleep(5); swim('died and still has the boots on', 0)
            nether = 'execute in minecraft:the_nether run '
            for c in ('forceload add -8 -8 8 40', 'fill -5 100 -3 5 106 34 air', 'fill -5 99 -3 5 99 34 stone'): cmd(nether + c); time.sleep(2.5)
            for c in ('forceload add -8 32 8 100', f'fill -5 {y} 38 5 {y + 8} 70 air', f'fill -5 {y} 71 5 {y + 8} 100 air', f'fill -5 {y} 38 5 {y} 100 stone'): cmd(c); time.sleep(1.5)
            there, back = f'{nether}tp {name} 0.5 100 0.5 0 0', f'execute in minecraft:overworld run tp {name} 0.5 {y + 1} 40.5 0 0'
            for gear in ('no effect', 'speed 2'):
                if gear != 'no effect': cmd(f'effect give {name} minecraft:speed 600 1 true'); time.sleep(1)
                for _ in range(2): run(f'{gear}, into the nether', lambda: cmd(there)); run(f'{gear}, back again', lambda: cmd(back))
        r['eaten'] = ' ; '.join(hits)
    except Exception as e: r['first'] = f'{type(e).__name__}: {e}'[:200]
    c = con(); r['flags'] = len(re.findall(re.escape(name) + r' (?:§.)*failed', c))
    # what fails while Grim starts, and whatever is thrown after that. CraftBukkit's own java.lang.NoSuchFieldException: modifiers (old servers on Java 17) isn't ours
    ex = [x.strip() for x in re.findall(r'(?:[a-z][\w$]*\.)+[A-Z][\w$]*(?:Exception|Error)\b(?!\.)[^\n]*', c) if 'NoSuchFieldException: modifiers' not in x and not re.match(r'\S+\(\w+\.java', x)]
    r['errors'] = len(ex); r['commands'] = len(re.findall(r'(?i)unknown (?:or incomplete )?command', c)) or 'ok'
    if ex: r['first'] = ex[0][:230] + (' || ' + r['first'] if r['first'] else '')
    if cl:
        try: os.killpg(cl.pid, signal.SIGKILL)
        except OSError: pass
    cmd('stop')
    try: srv.wait(30)
    except subprocess.TimeoutExpired: os.killpg(srv.pid, signal.SIGKILL)
    open(f'{OUT}/{p}.log', 'w', encoding='utf-8').write(c if len(c) < 9000000 else c[:150000] + '\n[...]\n' + c[-250000:])
    subprocess.run(['rm', '-rf', d, f'/mc/{p}'])
    return r


def lane(k, q):
    while True:
        try: p = q.get_nowait()
        except queue.Empty: return
        a = time.time()
        try: r = one(p, k)
        except Exception as e: r = {'platform': p, 'first': f'{type(e).__name__}: {e}'[:200]}
        r['s'] = round(time.time() - a)
        with lock:
            rows.append(r); print(json.dumps(r), flush=True)
            json.dump(rows, open(f'{OUT}/platforms-{LABEL}.json', 'w'), indent=1)


via(); subprocess.run(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', CLIENT, '--dry'], stdout=open(OUT + '/pmc.log', 'wb'), stderr=subprocess.STDOUT)
q = queue.Queue(); [q.put(p) for p in TODO]
lanes = [threading.Thread(target=lane, args=(k, q)) for k in range(2)]
for x in lanes: x.start(); time.sleep(5)
for x in lanes: x.join()
cols = ['platform', 'starts', 'grim', 'in', 'eaten', 'flags', 'errors', 'commands', 's', 'first']
with open(OUT + '/result.md', 'w', encoding='utf-8') as f:
    f.write('| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols) + '\n')
    for r in sorted(rows, key=lambda r: TODO.index(r['platform'])): f.write('| ' + ' | '.join(' '.join(str(r.get(c, '-')).replace('|', '/').split()) for c in cols) + ' |\n')
