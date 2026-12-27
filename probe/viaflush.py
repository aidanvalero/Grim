#!/usr/bin/env python3
# Old servers, new client: ViaVersion turns Grim's confirmation into a ping. Up to build 1184 it flushed each one by itself, since 1185 (12-27) not
# anymore. One real 26.4.1 client w-taps in circles (sprint held, forward let go of for 1 to 3 ticks), through the relay: first a connection like a
# real one, then every piece of data with its own delay. Every flag goes to the console (probe/GrimAC). Nothing here expects a flag.
#   VIA=<version> viaflush.py <grim jar> <label> <platform>...
import json, os, queue, random, shutil, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
JAR, LABEL, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
CLIENT, VIA = '26.4.1', os.environ['VIA']
PHASES = [('40 90 0.5', 120), ('40 90', 60)]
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
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'in': 'no', 'like a real connection, 120 s': '-', 'stress, 60 s': '-', 'offsets': '', 'first': ''}
    if kind == 'spigot': os.link(f'/probe2/{p}.jar', d + '/server.jar') if os.stat('/probe2').st_dev == os.stat(d).st_dev else open(d + '/server.jar', 'wb').write(open(f'/probe2/{p}.jar', 'rb').read())
    else: open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in ((JAR, 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar')): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
    shutil.copytree('/probe2/GrimAC', d + '/plugins/GrimAC')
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
        r['starts'] = 'yes'
        open(f'/tmp/{p}.lag', 'w').write(PHASES[0][0]); os.makedirs(f'/mc/{p}/logs', exist_ok=True)
        relay = subprocess.Popen(['python3', '-I', '/probe2/relay.py', str(port + 100), str(port), f'/mc/{p}/logs/latest.log', '0'], stdout=open(f'{OUT}/relay-{p}.log', 'wb'), stderr=subprocess.STDOUT, env=dict(os.environ, HOLD_LAG_FILE=f'/tmp/{p}.lag')); time.sleep(1)
        open(f'/mc/{p}/options.txt', 'w').write(open('/stage/options.txt').read())
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port + 100),
                               '--jvm', '/opt/jdk/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True,
                              env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
        if not until(name + r' ?\[.*logged in with entity id|' + name + ' joined the game', 240, lambda: cl.poll() is not None): raise RuntimeError('client never got in')
        r['in'] = 'yes'; time.sleep(8); cmd(f'gamemode {"survival" if t >= (1, 13) else 0} {name}')
        cmd('difficulty peaceful'); cmd(f'tp {name} 0.5 {y} 0.5 0 0'); time.sleep(6)
        rnd, ticks, yaw = random.Random(p), sum(x[1] for x in PHASES) * 20 + 60, 0.0
        s = [(4, 'down sprint'), (4, 'down forward')] + [(t, f'look {(9.0 * t) % 360 - 180:.4f} 0') for t in range(4, ticks)]; t = 14
        while t < ticks - 20: off = rnd.choice([1, 1, 2, 3]); s += [(t, 'up forward'), (t + off, 'down forward')]; t += off + rnd.randint(2, 9)
        s += [(ticks, 'up forward'), (ticks, 'up sprint'), (ticks + 5, 'end')]
        open(f'/tmp/{p}.sched', 'w').write('\n'.join(f'{t} {x}' for t, x in sorted(s, key=lambda e: e[0])) + '\n')
        kd = subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=open(f'{OUT}/keys-{p}.log', 'wb'), stderr=subprocess.STDOUT)
        said = lambda: open(f'{OUT}/keys-{p}.log', encoding='utf-8', errors='replace').read()
        for i in range(120):
            if 'attached' in said() or kd.poll() is not None: break
            time.sleep(.25)
        for (lag, secs), col in zip(PHASES, ('like a real connection, 120 s', 'stress, 60 s')):
            open(f'/tmp/{p}.lag', 'w').write(lag); time.sleep(1); n0, t0 = len(con()), time.time(); time.sleep(max(0, t0 + secs - time.time()))
            f = re.findall(r'\[(\d+):(\d+):(\d+)[^\n]*?' + re.escape(name) + r' (?:§.)*failed (?:§.)*(\w+)[^\n]*?(\.\d+)?(?= |$)', con()[n0:]); eps, last = 0, -99
            for h, m, sec, check, _ in f:
                if check != 'Simulation': continue
                x = int(h) * 3600 + int(m) * 60 + int(sec); eps += x - last > 2; last = x
            r[col] = f'{eps} times, {sum(x[3] == "Simulation" for x in f)} flags'; r['offsets'] += f' {lag}: ' + ' '.join(re.findall(r'failed Simulation \(x\d+\) (\S+)', con()[n0:])[:6])
        kd.wait(60); r['first'] = 'keys done' if 'done' in said() else 'keys: ' + said()[-200:]
        if re.search(name + r'.*(lost connection|left the game)', con()): r['in'] = 'dropped'
    except Exception as e: r['first'] = f'{type(e).__name__}: {e}'[:200]
    c = con()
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
cols = ['platform', 'starts', 'in', 'like a real connection, 120 s', 'stress, 60 s', 's', 'offsets', 'first']
with open(OUT + '/result.md', 'w', encoding='utf-8') as f:
    f.write('| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols) + '\n')
    for r in sorted(rows, key=lambda r: TODO.index(r['platform'])): f.write('| ' + ' | '.join(' '.join(str(r.get(c, '-')).replace('|', '/').split()) for c in cols) + ' |\n')
