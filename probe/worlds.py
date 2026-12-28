#!/usr/bin/env python3
# Chunks and world changes, 12-28, for issues 2772, 2860, 3002 and 2874. One real 26.4.1 client per server, RigWorlds.jar (source next to it) on the server:
#   1. a spawn plugin sends them to another world while they join (in the join event, and a tick later). Can they walk after that?
#   2. they change worlds while playing and walk right away
#   3. the server sends the chunk they stand in again while they sprint (World#refreshChunk, that's what FAWE does after an edit), without and with 100 ms ping
#   worlds.py <grim jar> <label> <platform>...
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
JAR, LABEL, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
CLIENT, VIA = '26.4.1', '5.13.2'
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
    d, port, jdwp, front, lagf = f'/srv/{p}', 25600 + k, 5006 + k, 25700 + k, f'/tmp/lag-{k}'
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'grim': 'no', 'in': 'no', 'eaten': '-', 'commands': '-', 'flags': '-', 'errors': '-', 'first': ''}
    if kind == 'spigot': os.link(f'/probe2/{p}.jar', d + '/server.jar') if os.stat('/probe2').st_dev == os.stat(d).st_dev else open(d + '/server.jar', 'wb').write(open(f'/probe2/{p}.jar', 'rb').read())
    else: open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in ((JAR, 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar'), ('/probe2/RigWorlds.jar', 'RigWorlds.jar')): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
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
    cl = relay = None
    try:
        lag = lambda v: open(lagf, 'w').write(v)
        lag('0 0')
        if not until(r'Done \([\d.,]+ ?m?s\)', 300): raise RuntimeError('server never got to Done')
        r['starts'] = 'yes'; r['grim'] = 'yes' if re.search(r'(?i)grim', con()) and not re.search(r'(?i)error occurred while enabling grim|could not load.*grim|disabling grimac|\[GrimAC\] Failed to start', con()) else 'no'
        os.makedirs(f'/mc/{p}'); open(f'/mc/{p}/options.txt', 'w').write(open('/stage/options.txt').read())
        hits = []; joins = 0
        def join():
            nonlocal cl, joins, relay
            if cl:
                try: os.killpg(cl.pid, signal.SIGKILL)
                except OSError: pass
                time.sleep(5)
            joins += 1
            if relay: relay.kill()
            relay = subprocess.Popen(['python3', '-I', '/stage/fuzz/hold_join.py', str(front), str(port), '/dev/null', '0'], env=dict(os.environ, HOLD_LAG_FILE=lagf), stdout=open(f'{OUT}/relay-{p}.log', 'ab'), stderr=subprocess.STDOUT); time.sleep(1)
            cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(front),
                                   '--jvm', '/opt/jdk/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}.log', 'ab'), stderr=subprocess.STDOUT, start_new_session=True,
                                  env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
            end = time.time() + 200
            while len(re.findall(name + r' ?\[.*logged in with entity id', con())) < joins:
                if time.time() > end or cl.poll() is not None or srv.poll() is not None: raise RuntimeError(f'join {joins} never got in')
                time.sleep(.5)
            time.sleep(14)
        for g in ('doMobSpawning false', 'doDaylightCycle false'): cmd('gamerule ' + g)
        def where():
            n = len(con()); cmd(f'rig where {name}'); end = time.time() + 5
            while time.time() < end:
                m = re.search(r'WHERE ' + name + r' (\S+) (\S+) (\S+) (\S+)', con()[n:].replace(',', '.'))
                if m: return m[1], float(m[2]), float(m[3]), float(m[4])
                time.sleep(.1)
            return ('?', 0.0, 0.0, 0.0)
        def walk(act, before=None, ticks=40, sprint=0):      # forward for that long, how far they really got. Grim sends its setbacks as packets, no event for those, but they show in the distance
            n = len(con())
            if before: before()
            a = where(); n2 = len(con()); ev = [(1, 'grab', 'on'), (2, 'look', '0 0'), (3, 'down', 'forward')] + ([(3, 'down', 'sprint'), (3 + ticks, 'up', 'sprint')] if sprint else []) + [(3 + ticks, 'up', 'forward'), (9 + ticks, 'grab', 'off'), (12 + ticks, 'end', '')]
            open(f'/tmp/{p}.sched', 'w').write('\n'.join(f'{x} {y2} {c}'.strip() for x, y2, c in ev) + '\n')
            k3 = subprocess.run(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
            time.sleep(.6); b = where(); c2 = con()[n:]; fl = {}
            for x in re.findall(re.escape(name) + r' (?:§.)*failed (\w+)', c2): fl[x] = fl.get(x, 0) + 1
            tp = [x for x in re.findall(r'TP ' + name + r' (\S+) (\S+) \S+ \S+ \S+ to (\S+)', con()[n2:]) if x[1] == x[2]]
            hits.append(f'{act} / {a[0]} to {b[0]}, moved {((b[1] - a[1]) ** 2 + (b[3] - a[3]) ** 2) ** .5:.2f}, server teleports {len(tp)}, flags {fl or "none"}' + ('' if 'done' in k3.stdout else ' DRIVER ' + k3.stdout[-160:].replace('\n', ' '))); print(p, LABEL, hits[-1], flush=True)
        for mode in ('event', 'tick'):
            for _ in range(int(os.environ.get('JOINS', '3'))):
                cmd(f'rig join {mode}'); join(); r['in'] = 'yes'; walk(f'joined, sent to the other world ({mode})')
        cmd('rig join off'); join(); cmd(f'gamemode survival {name}')
        for i in range(6): walk('changed worlds', lambda: (cmd(f'rig world {name} {"second" if i % 2 == 0 else "first"}'), time.sleep(.7)))
        cmd(f'rig world {name} second'); time.sleep(2)
        def back(): cmd(f'rig world {name} second'); time.sleep(1.2)
        for ms in ('0 0', '45 55 4'):
            lag(ms); time.sleep(1.5); g = 'no ping' if ms == '0 0' else '100 ms'
            for _ in range(2): walk(f'sprinting, {g}', back, 60, 1)
            for _ in range(4): walk(f'sprinting, {g}, their chunks sent again every 5 ticks', lambda: (back(), cmd(f'rig again {name} 5 30 1')), 60, 1)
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
    if relay: relay.kill()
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
