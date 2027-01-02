#!/usr/bin/env python3
# Does Grim lose track of new clients that sit on old servers? 01-01, for GrimAnticheat/Grim #2611 (BadPacketsN with GSit, 1.16.5 server, 1.21.4 client).
# A server with Grim, ViaVersion, GSit (from 1.16.5 on) and SeatProbe, one real client that holds W (WALK=1) or stands still. SeatProbe sits it down and gets it up again, three
# times on each seat. Nothing here expects a flag.
#   seats.py <grim jar> <label> <platform>...
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
JAR, LABEL, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
CLIENT, VIA = os.environ.get('CLIENT', '26.4.1'), '5.13.2'
CJAVA = '/opt/jre8/bin/java' if CLIENT in ('1.8.9', '1.12.2', '1.14.4') else '/opt/jre17/bin/java' if CLIENT.startswith('1.20') and CLIENT not in ('1.20.5', '1.20.6') else '/opt/jdk21/bin/java' if CLIENT.startswith('1.') else '/opt/jdk/bin/java'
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
    v = next(v for v in json.loads(get('https://api.modrinth.com/v2/project/gsit/version')) if v['version_number'] == '3.9.0')
    open('/tmp/gsit.jar', 'wb').write(get(v['files'][0]['url']))


def one(p, k):
    kind, v = p.split('-', 1); t = tuple(int(x) for x in v.split('.')); name = f'L{k}' + re.sub(r'\W', '', p)[-12:]
    d, port, jdwp = f'/srv/{p}', 25600 + k, 5006 + k
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'grim': 'no', 'in': 'no', 'eaten': '-', 'commands': '-', 'flags': '-', 'errors': '-', 'first': ''}
    if kind == 'spigot': os.link(f'/probe2/{p}.jar', d + '/server.jar') if os.stat('/probe2').st_dev == os.stat(d).st_dev else open(d + '/server.jar', 'wb').write(open(f'/probe2/{p}.jar', 'rb').read())
    else: open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in ((JAR, 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar'), ('/probe2/SeatProbe.jar', 'SeatProbe.jar')) + ((('/tmp/gsit.jar', 'GSit.jar'),) if t >= (1, 16, 5) else ()): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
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
        hits = []; n = len(con())
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port),
                               '--jvm', CJAVA, '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True,
                              env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
        if not until(name + r' ?\[.*logged in with entity id', 200): raise RuntimeError('client never got in')
        r['in'] = 'yes'; cmd(f'gamemode survival {name}'); time.sleep(12)
        fails = lambda k: re.findall(re.escape(name) + r' (?:§.|\x1b\[[\d;]*m)*failed (?:§.|\x1b\[[\d;]*m)*(\w+)', con()[k:])
        hits.append(f"join {' '.join(fails(n)) or '-'}")
        for kind in ('ARMOR_STAND', 'MINECART', 'BOAT', 'HORSE') if os.environ.get('FORCED') else (('GSIT',) if t >= (1, 16, 5) else ()) + ('ARMOR_STAND', 'MINECART', 'BOAT', 'PIG', 'HORSE'):
            down, up, stuck, frozen = [], [], 0, 0; kd = None
            if os.environ.get('WALK'):
                cmd(f'tp {name} 8.5 {y} 8.5'); time.sleep(1); open(f'/tmp/{p}.sched', 'w').write('1 grab on\n2 down forward\n' + ''.join(f'{t} look {t * 7 % 360 - 180} 10\n' for t in range(12, 296, 12)) + '300 up forward\n302 grab off\n304 end\n')
                kd = subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched', f'/stage/cobweb/names-{CLIENT}.properties'], env=dict(os.environ, JDWP_PORT=str(jdwp)),
                                      stdout=open(f'{OUT}/keys-{p}-{kind}.log', 'wb'), stderr=subprocess.STDOUT); time.sleep(2.5)
            for _ in range(3):
                n = len(con()); cmd(f'seatprobe sit {name} {kind}'); time.sleep(2.5); down += fails(n); stuck += con()[n:].count('STUCK ' + name)
                yaws = re.findall(r'PROBE yaw ' + re.escape(name) + r' (-?[\d.]+)', con()[n:]); frozen += len(yaws) > 3 and len(set(yaws)) == 1
                n = len(con()); cmd(f'seatprobe up {name}'); time.sleep(2.5); up += fails(n); stuck += con()[n:].count('STUCK ' + name)
            if kd:
                try: kd.wait(25)
                except subprocess.TimeoutExpired: kd.kill()
            c = lambda x: ' '.join(f'{k} x{x.count(k)}' for k in sorted(set(x))) or '-'
            hits.append(f'{kind}: down {c(down)}, up {c(up)}' + (f', STUCK {stuck}' if stuck else '') + (f', LOOK FROZEN {frozen} of 3' if frozen else ''))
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
