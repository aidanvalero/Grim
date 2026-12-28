#!/usr/bin/env python3
# Issue 2145, "1.8 - Dimension change false" (12-28). One real client per server, <platform>:<client>. RigWorlds.jar moves them to another world and back, and lets them die:
#   then walking, sprinting after that, and changing worlds in the middle of a sprint, each without an effect and with speed 2, without and with 100 ms ping
#   Clients before 1.15 start with new attributes in the new world. On 1.16+ servers ViaBackwards sends them the old ones again if the server keeps them
#   respawn.py <grim jar> <label> <platform>:<client>...
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
JAR, LABEL, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
VIAS = {'viaversion': '5.13.2', 'viabackwards': '5.13.2', 'viarewind': '4.2.1'}
OUT, HAD = '/out', 20
UA = {'User-Agent': 'grim-rig'}
lock, rows = threading.Lock(), []


def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except Exception:
            if i == 3: raise
            time.sleep(8 * (i + 1))


def via():
    q = urllib.parse.urlencode({'loaders': '["paper"]'})
    for x, want in VIAS.items():
        v = next(v for v in json.loads(get(f'https://api.modrinth.com/v2/project/{x}/version?{q}')) if v['version_number'] == want)
        open(f'/tmp/{x}.jar', 'wb').write(get(v['files'][0]['url']))


def one(p, k):
    p, CLIENT = p.split(':'); ct = tuple(int(x) for x in CLIENT.split('.')); kind, v = p.split('-', 1); t = tuple(int(x) for x in v.split('.')); name = f'AidanFuzz{k + 1}'
    d, port, jdwp, front, lagf = f'/srv/{p}-{CLIENT}', 25600 + k, 5006 + k, 25700 + k, f'/tmp/lag-{k}'
    os.makedirs(d + '/plugins'); r = {'platform': f'{p}:{CLIENT}', 'starts': 'no', 'grim': 'no', 'in': 'no', 'eaten': '-', 'commands': '-', 'flags': '-', 'errors': '-', 'first': ''}
    if kind == 'spigot': os.link(f'/probe2/{p}.jar', d + '/server.jar') if os.stat('/probe2').st_dev == os.stat(d).st_dev else open(d + '/server.jar', 'wb').write(open(f'/probe2/{p}.jar', 'rb').read())
    else: open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    old = ct < t and not (t == (1, 8, 8) and ct == (1, 8, 9))
    for a, b in ((JAR, 'grim.jar'), ('/tmp/viaversion.jar', 'ViaVersion.jar'), ('/probe2/RigWorlds.jar', 'RigWorlds.jar')) + ((('/tmp/viabackwards.jar', 'ViaBackwards.jar'),) if old else ()) + ((('/tmp/viarewind.jar', 'ViaRewind.jar'),) if old and ct < (1, 9) else ()): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
    os.makedirs(d + '/plugins/GrimAC', exist_ok=True); open(d + '/plugins/GrimAC/punishments.yml', 'w').write(open('/stage/punishments.yml').read())
    java = '/opt/jdk/bin/java' if t >= (26,) else '/opt/jdk21/bin/java' if t >= (1, 20, 5) else '/opt/jre17/bin/java'
    flat = 'minecraft\\:flat' if t >= (1, 19) else 'flat' if t >= (1, 16) else 'FLAT'
    y = -60 if t >= (1, 18) else 4
    open(d + '/eula.txt', 'w').write('eula=true\n')
    open(d + '/server.properties', 'w').write(f'online-mode=false\nwhite-list=false\nserver-port={port}\nlevel-type={flat}\nspawn-protection=0\nview-distance=5\nsimulation-distance=5\n'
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
    cl = relay = None
    try:
        lag = lambda v: open(lagf, 'w').write(v)
        lag('0 0')
        if not until(r'Done \([\d.,]+ ?m?s\)', 300): raise RuntimeError('server never got to Done')
        r['starts'] = 'yes'; r['grim'] = 'yes' if re.search(r'(?i)grim', con()) and not re.search(r'(?i)error occurred while enabling grim|could not load.*grim|disabling grimac|\[GrimAC\] Failed to start', con()) else 'no'
        os.makedirs(f'/mc/{p}-{CLIENT}'); open(f'/mc/{p}-{CLIENT}/options.txt', 'w').write(open('/stage/options.txt').read())
        hits = []
        held = (f'/mc/{p}-{CLIENT}/logs/latest.log', '240') if (1, 13) <= ct < (1, 20) else ('/dev/null', '0')      # these connect while they still load
        relay = subprocess.Popen(['python3', '-I', '/stage/fuzz/hold_join.py', str(front), str(port), *held], env=dict(os.environ, HOLD_LAG_FILE=lagf), stdout=open(f'{OUT}/relay-{p}-{CLIENT}.log', 'ab'), stderr=subprocess.STDOUT); time.sleep(1)
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}-{CLIENT}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(front),
                                   '--jvm', '/opt/jre8/bin/java' if ct < (1, 17) else '/opt/jdk/bin/java' if ct >= (26,) else '/opt/jre17/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}-{CLIENT}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True,
                                  env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
        if not until(name + r' ?\[.*logged in with entity id', 240, lambda: cl.poll() is not None): raise RuntimeError('client never got in')
        r['in'] = 'yes'; time.sleep(12); new = t >= (1, 13); cmd(f'gamemode survival {name}' if new else f'gamemode 0 {name}')
        names = f'/stage/cobweb/names-{CLIENT}.properties'; open(f'/tmp/{p}-{CLIENT}.names', 'w').write(open(names).read() if os.path.exists(names) else '')      # 26.x has its real names
        def where():
            n = len(con()); cmd(f'rig where {name}'); end = time.time() + 5
            while time.time() < end:
                m = re.search(r'WHERE ' + name + r' (\S+) (\S+) (\S+) (\S+)', con()[n:].replace(',', '.'))
                if m: return m[1], float(m[2]), float(m[3]), float(m[4])
                time.sleep(.1)
            return ('?', 0.0, 0.0, 0.0)
        def fly(act, sprint, ticks, change=None, look='0 0'):      # keys down for that long, the world change (if any) about a second and a half in
            n = len(con()); a = where(); ev = [(1, 'grab', 'on'), (2, 'look', look), (3, 'down', 'forward')] + ([(3, 'down', 'sprint'), (3 + ticks, 'up', 'sprint')] if sprint else []) + [(3 + ticks, 'up', 'forward'), (9 + ticks, 'grab', 'off'), (12 + ticks, 'end', '')]
            open(f'/tmp/{p}-{CLIENT}.sched', 'w').write('\n'.join(f'{x} {y2} {c}'.strip() for x, y2, c in ev) + '\n')
            k3 = subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}-{CLIENT}.sched'] + ([f'/tmp/{p}-{CLIENT}.names'] if ct < (26,) else []), env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if change: time.sleep(2.2); a = None; cmd(f'rig world {name} {change}'); time.sleep(.2); a = where()
            o = k3.communicate(timeout=90)[0]; time.sleep(.6); b = where(); f = re.findall(re.escape(name) + r' (?:§.)*failed (\w+)\*? \(x\d+\) ?([^\n]{0,40})', con()[n:]); c2 = {}
            for x, v2 in f: c2.setdefault(x, []).append(v2.strip())
            hits.append(f'{act} / moved {((b[1] - a[1]) ** 2 + (b[3] - a[3]) ** 2) ** .5:.2f} in {b[0]}, flags ' + (', '.join(f'{x} {len(v2)} ({v2[0]})' for x, v2 in c2.items()) or 'none') + ('' if 'done' in o else ' DRIVER ' + o[-160:].replace('\n', ' '))); print(p, LABEL, hits[-1], flush=True)
        clear = lambda: cmd(f'effect clear {name}' if new else f'effect {name} clear')
        def speed(): cmd(f'effect give {name} minecraft:speed 600 1 true' if new else f'effect {name} minecraft:speed 600 1 true'); time.sleep(2.5)
        # 12-28, issue 413 (2022): walking into a cactus and quickly back, the reporter had 300 ms ping. Three cactuses in a row with gaps, the damage statistic says if they really touched one
        import random
        cmd('scoreboard objectives add hurt ' + ('minecraft.custom:minecraft.damage_taken' if new else 'stat.damageTaken'))
        def hurt():
            n = len(con()); cmd(f'scoreboard players get {name} hurt' if new else f'scoreboard players list {name}'); time.sleep(.6); m = re.search(name + r' has (\d+) ' if new else r'hurt: (\d+)', con()[n:]); return int(m[1]) if m else 0
        cmd(f'rig world {name} first'); time.sleep(4)      # stone below, the floor is one block thick and the sand would fall
        for x in (-2, 0, 2):
            for y3, b3 in ((99, 'stone'), (100, 'sand'), (101, 'cactus'), (102, 'cactus')): cmd(f'setblock {x} {y3} 4 minecraft:{b3}'); time.sleep(.1)
        for ms in ('145 155',):
            lag(ms); time.sleep(1.5); g = 'no ping' if ms == '0 0' else '300 ms'
            for seed in [9, 9, 9, 9] + list(range(14, 40)):
                q = random.Random(f'cactus-{seed}'); ev, t3, first = [(1, 'grab', 'on'), (2, 'look', '0 0')], 3, True
                while t3 < 180:
                    a3 = q.randint(16, 20) if first else q.randint(5, 12); first = False; n3 = q.randint(2, 9); side = q.choice([None, None, 'left', 'right']); ev.append((t3, 'down', 'forward'))
                    if q.random() < .3: ev += [(t3 + 1, 'down', 'sprint'), (t3 + a3, 'up', 'sprint')]
                    if side: ev += [(t3 + a3 - 2, 'down', side), (t3 + a3 + 1, 'up', side)]
                    ev += [(t3 + a3, 'up', 'forward'), (t3 + a3 + q.choice([0, 0, 1]), 'down', 'back'), (t3 + a3 + 1 + n3, 'up', 'back')]; t3 += a3 + n3 + q.randint(2, 6)
                ev += [(196, 'up', z) for z in ('forward', 'back', 'left', 'right', 'sprint')] + [(200, 'grab', 'off'), (203, 'end', '')]
                cmd(f'say FUZZ c{k + 1} s{len(hits) + 1} start'); clear(); cmd(f'rig world {name} first'); cmd(f'effect give {name} minecraft:regeneration 600 4 true' if new else f'effect {name} minecraft:regeneration 600 4 true'); time.sleep(2.2); n = len(con()); h0 = hurt()
                open(f'/tmp/{p}-{CLIENT}.sched', 'w').write('\n'.join(f'{x} {y2} {c}'.strip() for x, y2, c in sorted(ev, key=lambda e: e[0])) + '\n')
                o = subprocess.run(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}-{CLIENT}.sched'] + ([f'/tmp/{p}-{CLIENT}.names'] if ct < (26,) else []), env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90).stdout
                time.sleep(1.2); cmd(f'say FUZZ c{k + 1} s{len(hits) + 1} end'); h1 = hurt(); f = re.findall(re.escape(name) + r' (?:§.)*failed (\w+)\*? \(x\d+\) ?([^\n]{0,40})', con()[n:]); c2 = {}
                for x, v2 in f: c2.setdefault(x, []).append(v2.strip())
                if len(hits) == 1 and h1 == 0: raise RuntimeError('two flights and no cactus touched')
                hits.append(f'{g}, cactus {seed} / damage {h1 - h0}, flags ' + (', '.join(f'{x} {len(v2)} ({v2[0]})' for x, v2 in c2.items()) or 'none') + ('' if 'done' in o else ' DRIVER ' + o[-160:].replace('\n', ' '))); print(p, LABEL, hits[-1], flush=True)
        r['eaten'] = ' ; '.join(hits)
    except Exception as e: r['first'] = f'{type(e).__name__}: {e}'[:200]
    c = con(); r['flags'] = len(re.findall(re.escape(name) + r' (?:§.)*failed', c))
    # what fails while Grim starts, and whatever is thrown after that. CraftBukkit's own java.lang.NoSuchFieldException: modifiers (old servers on Java 17) isn't ours
    ex = [x.strip() for x in re.findall(r'(?:[a-z][\w$]*\.)+[A-Z][\w$]*(?:Exception|Error)\b(?!\.)[^\n]*', c) if 'NoSuchFieldException: modifiers' not in x and not re.match(r'\S+\(\w+\.java', x)]
    r['errors'] = len(ex); r['commands'] = len(re.findall(r'(?i)unknown (?:or incomplete )?command', c)) or 'ok'
    if ex: r['first'] = ex[0][:230] + (' || ' + r['first'] if r['first'] else '')
    r['died'] = len(re.findall(r'DIED ' + name, c))
    if cl:
        try: os.killpg(cl.pid, signal.SIGKILL)
        except OSError: pass
    if relay: relay.kill()
    cmd('stop')
    try: srv.wait(30)
    except subprocess.TimeoutExpired: os.killpg(srv.pid, signal.SIGKILL)
    open(f'{OUT}/{p}-{CLIENT}.log', 'w', encoding='utf-8').write(c if len(c) < 9000000 else c[:150000] + '\n[...]\n' + c[-8000000:])
    subprocess.run(['rm', '-rf', d, f'/mc/{p}-{CLIENT}'])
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


via(); [subprocess.run(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', c, '--dry'], stdout=open(OUT + '/pmc.log', 'ab'), stderr=subprocess.STDOUT) for c in sorted({x.split(':')[1] for x in TODO})]
q = queue.Queue(); [q.put(p) for p in TODO]
lanes = [threading.Thread(target=lane, args=(k, q)) for k in range(2)]
for x in lanes: x.start(); time.sleep(5)
for x in lanes: x.join()
cols = ['platform', 'starts', 'grim', 'in', 'eaten', 'flags', 'errors', 'commands', 'died', 's', 'first']
with open(OUT + '/result.md', 'w', encoding='utf-8') as f:
    f.write('| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols) + '\n')
    for r in sorted(rows, key=lambda r: TODO.index(r['platform'])): f.write('| ' + ' | '.join(' '.join(str(r.get(c, '-')).replace('|', '/').split()) for c in cols) + ' |\n')
