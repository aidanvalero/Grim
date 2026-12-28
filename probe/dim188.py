#!/usr/bin/env python3
# Issue 2145, "1.8 - Dimension change false" (12-28). A 1.8.9 client on Paper 1.8.8 and a 1.12.2 client on Paper 1.12.2, RigWorlds.jar moves them to another world:
#   standing and then walking, and in the middle of a sprint, each without an effect and with speed 2. Clients before 1.15 start with new attributes in the new world
#   dim188.py <grim jar> <label> <platform>
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
JAR, LABEL, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
CLIENT, VIA = TODO[0].split('-')[1].replace('1.8.8', '1.8.9'), '5.13.2'      # the client of that server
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
    v = next(v for v in json.loads(get(f'https://api.modrinth.com/v2/project/viaversion/version?{q}')) if v['version_number'] == VIA)
    open('/tmp/via.jar', 'wb').write(get(v['files'][0]['url']))


def one(p, k):
    kind, v = p.split('-', 1); t = tuple(int(x) for x in v.split('.')); name = f'L{k}' + re.sub(r'\W', '', p)[-12:]
    d, port, jdwp = f'/srv/{p}', 25600 + k, 5006 + k
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'grim': 'no', 'in': 'no', 'eaten': '-', 'commands': '-', 'flags': '-', 'errors': '-', 'first': ''}
    if kind == 'spigot': os.link(f'/probe2/{p}.jar', d + '/server.jar') if os.stat('/probe2').st_dev == os.stat(d).st_dev else open(d + '/server.jar', 'wb').write(open(f'/probe2/{p}.jar', 'rb').read())
    else: open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in ((JAR, 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar'), ('/probe2/RigWorlds.jar', 'RigWorlds.jar')): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
    os.makedirs(d + '/plugins/GrimAC', exist_ok=True); open(d + '/plugins/GrimAC/punishments.yml', 'w').write(open('/stage/punishments.yml').read())
    java = '/opt/jdk/bin/java' if t >= (26,) else '/opt/jdk21/bin/java' if t >= (1, 20, 5) else '/opt/jre17/bin/java'
    flat = 'minecraft\\:flat' if t >= (1, 19) else 'flat' if t >= (1, 16) else 'FLAT'
    y = -60 if t >= (1, 18) else 4
    open(d + '/eula.txt', 'w').write('eula=true\n')
    open(d + '/server.properties', 'w').write(f'online-mode=false\nwhite-list=false\nserver-port={port}\nlevel-type={flat}\nspawn-protection=0\nview-distance=4\nsimulation-distance=4\n'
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
        hits = []
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port),
                                   '--jvm', '/opt/jre8/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True,
                                  env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
        if not until(name + r' ?\[.*logged in with entity id', 240, lambda: cl.poll() is not None): raise RuntimeError('client never got in')
        r['in'] = 'yes'; time.sleep(12); cmd('gamerule doTileDrops false'); cmd('gamerule doMobSpawning false'); cmd('gamerule doDaylightCycle false'); cmd(f'gamemode 0 {name}')
        open(f'/tmp/{p}.names', 'w').write(open(f'/stage/cobweb/names-{CLIENT}.properties').read())
        def where():
            n = len(con()); cmd(f'rig where {name}'); end = time.time() + 5
            while time.time() < end:
                m = re.search(r'WHERE ' + name + r' (\S+) (\S+) (\S+) (\S+)', con()[n:].replace(',', '.'))
                if m: return m[1], float(m[2]), float(m[3]), float(m[4])
                time.sleep(.1)
            return ('?', 0.0, 0.0, 0.0)
        def fly(act, sprint, ticks, change=None):      # keys down for that long, the world change (if any) about a second and a half in
            n = len(con()); a = where(); ev = [(1, 'grab', 'on'), (2, 'look', '0 0'), (3, 'down', 'forward')] + ([(3, 'down', 'sprint'), (3 + ticks, 'up', 'sprint')] if sprint else []) + [(3 + ticks, 'up', 'forward'), (9 + ticks, 'grab', 'off'), (12 + ticks, 'end', '')]
            open(f'/tmp/{p}.sched', 'w').write('\n'.join(f'{x} {y2} {c}'.strip() for x, y2, c in ev) + '\n')
            k3 = subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched', f'/tmp/{p}.names'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if change: time.sleep(2.2); a = None; cmd(f'rig world {name} {change}'); time.sleep(.2); a = where()
            o = k3.communicate(timeout=90)[0]; time.sleep(.6); b = where(); f = re.findall(re.escape(name) + r' (?:§.)*failed (\w+)\*? \(x\d+\) ?([^\n]{0,40})', con()[n:]); c2 = {}
            for x, v2 in f: c2.setdefault(x, []).append(v2.strip())
            hits.append(f'{act} / moved {((b[1] - a[1]) ** 2 + (b[3] - a[3]) ** 2) ** .5:.2f} in {b[0]}, flags ' + (', '.join(f'{x} {len(v2)} ({v2[0]})' for x, v2 in c2.items()) or 'none') + ('' if 'done' in o else ' DRIVER ' + o[-160:].replace('\n', ' '))); print(p, LABEL, hits[-1], flush=True)
        for gear in ('no effect', 'speed 2'):
            for rep in range(3):
                cmd(f'effect {name} clear'); cmd(f'rig world {name} first'); time.sleep(2.5)
                if gear != 'no effect': cmd(f'effect {name} minecraft:speed 600 1 true'); time.sleep(3)
                fly(f'{gear}, walking', 0, 30)
                cmd(f'rig world {name} second'); time.sleep(2)
                fly(f'{gear}, changed worlds, then walking', 0, 40); fly(f'{gear}, and sprinting after that', 1, 40)
                cmd(f'rig world {name} first'); time.sleep(2); fly(f'{gear}, changed worlds in a sprint', 1, 100, 'second')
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
    open(f'{OUT}/{p}.log', 'w', encoding='utf-8').write(c if len(c) < 400000 else c[:150000] + '\n[...]\n' + c[-250000:])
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
