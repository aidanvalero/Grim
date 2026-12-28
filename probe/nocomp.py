#!/usr/bin/env python3
# 12-28: does a join flag when the connection isn't compressed (network-compression-threshold=-1, what most servers behind a proxy have, and what Geyser's own
#   connection is like)? A real client joins six times, stands for ten seconds, nothing else
#   nocomp.py <label> <grim version> <server:client:threshold>...      paper-26.2:26.4.1:-1
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
LABEL, GRIM, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
VIA, BACK, JOINS = '5.13.2', '5.13.2', 6
OUT = '/out'
UA = {'User-Agent': 'grim-rig'}
lock, rows = threading.Lock(), []


def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
        except Exception:
            if i == 3: raise
            time.sleep(8 * (i + 1))


def modrinth(project, loader, number, to):
    q = urllib.parse.urlencode({'loaders': json.dumps([loader])})
    v = next(v for v in json.loads(get(f'https://api.modrinth.com/v2/project/{project}/version?{q}')) if v['version_number'] in (number, f'{number}+{loader}'))
    f = next(f for f in v['files'] if 'sources' not in f['filename']); open(to, 'wb').write(get(f['url'])); print(project, v['version_number'], v['id'], f['filename'], flush=True)


def one(p, k):
    p0, CLIENT, COMP = p.split(':'); pe = ''; kind, v = p0.split('-', 1); t = tuple(int(x) for x in v.split('.')); name = f'L{k}' + re.sub(r'\W', '', p)[-12:]; old = t < (1, 17)
    tag = p.replace(':', '_').replace('-', '_'); d, port, jdwp = f'/srv/{tag}', 25600 + k, 5006 + k
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'grim': 'no', 'joins': 0, 'in after 10 s': 0, 'opened the chest': 0, 'in after that': 0, 'in after a sound': 0, 'invalid packet': 0, 'ids': '', 'flags': '-', 'first': ''}
    open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in (('/tmp/grim.jar', 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar'), ('/tmp/back.jar', 'ViaBackwards.jar')) + (((f'/tmp/pe-{pe}.jar', 'packetevents.jar'),) if pe else ()): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
    os.makedirs(d + '/plugins/GrimAC', exist_ok=True); open(d + '/plugins/GrimAC/punishments.yml', 'w').write(open('/stage/punishments.yml').read())
    flat = 'minecraft\\:flat' if t >= (1, 19) else 'flat' if t >= (1, 16) else 'FLAT'
    java = '/opt/jdk/bin/java' if t >= (26,) else '/opt/jdk21/bin/java' if t >= (1, 20, 5) else '/opt/jre17/bin/java'
    y = -60; open(d + '/eula.txt', 'w').write('eula=true\n')
    open(d + '/server.properties', 'w').write(f'online-mode=false\nwhite-list=false\nserver-port={port}\nlevel-type={flat}\nspawn-protection=0\nview-distance=4\nsimulation-distance=4\n'
        'use-native-transport=false\ndifficulty=easy\ngamemode=survival\nspawn-monsters=false\nspawn-animals=false\ngenerate-structures=false\nmax-tick-time=-1\nenable-rcon=false\nnetwork-compression-threshold={COMP}\n')      # Geyser's own connection to the server isn't compressed either, with it 2.3.74 never lets a 26.4 client in (#3087)
    log = open(d + '/console.log', 'wb')
    srv = subprocess.Popen([java, '-DPaper.IgnoreJavaVersion=true', '-Dterminal.jline=false', '-Dterminal.ansi=false', '-Djline.terminal=jline.UnsupportedTerminal', '-Xms512M', '-Xmx1536M', '-jar', 'server.jar', '--nogui' if t >= (1, 21, 9) else 'nogui'],
                           cwd=d, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    con = lambda: open(d + '/console.log', encoding='utf-8', errors='replace').read()
    def cmd(c):
        try: srv.stdin.write((c + '\n').encode()); srv.stdin.flush()
        except OSError: pass
    cl = None; notes = []
    try:
        end = time.time() + 300
        while not re.search(r'Done \([\d.,]+ ?m?s\)', con()):
            if time.time() > end or srv.poll() is not None: raise RuntimeError('server never got to Done')
            time.sleep(.5)
        r['starts'] = 'yes'; r['grim'] = (re.search(r'Grim Version: (\S+)', con()) or ['', 'no'])[1]
        os.makedirs(f'/mc/{tag}'); open(f'/mc/{tag}/options.txt', 'w').write(open('/stage/options.txt').read())
        cmd('gamerule spawn_mobs false'); cmd('gamerule doMobSpawning false'); cmd('setworldspawn 0 -60 0')
        for i in range(JOINS):
            if cl:
                try: os.killpg(cl.pid, signal.SIGKILL)
                except OSError: pass
                time.sleep(5)
            n = len(con()); r['joins'] += 1
            cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{tag}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port),
                                   '--jvm', '/opt/jdk/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{tag}.log', 'ab'), stderr=subprocess.STDOUT, start_new_session=True,
                                  env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
            here = lambda: re.search(name + r'[^\n]*logged in with entity id', con()[n:]) and not re.search(name + r'[^\n]*lost connection', con()[n:])
            end = time.time() + 200
            while not re.search(name + r'[^\n]*(?:logged in with entity id|lost connection)', con()[n:]):
                if time.time() > end or cl.poll() is not None or srv.poll() is not None: break
                time.sleep(.5)
            time.sleep(10); note = f'join {i + 1}: ' + ('in' if here() else 'out'); r['in after 10 s'] += bool(here())
            f = {}
            for x in re.findall(re.escape(name) + r' (?:§.)*failed (\w+)', con()[n:]): f[x] = f.get(x, 0) + 1
            note += ', ' + (' '.join(f'{a}x{b}' for a, b in f.items()) or 'nothing'); r['joins that flag'] = r.get('joins that flag', 0) + bool({k for k in f if not k.startswith('Timer')})
            c2 = con()[n:]; note += f", invalid packet {len(re.findall('due to an invalid packet', c2))}"; notes.append(note); print(p, LABEL, note, flush=True)
    except Exception as e: r['first'] = f'{type(e).__name__}: {e}'[:200]
    c = con(); r['invalid packet'] = len(re.findall('due to an invalid packet', c)); r['ids'] = ' '.join(f'{a}/{b}' for a, b in re.findall(r'Failed to map the Packet ID (\d+)[^\n]*?Connection state: (\w+)', c))
    r['flags'] = len(re.findall(re.escape(name) + r' (?:§.)*failed', c))
    ex = [x.strip() for x in re.findall(r'(?:[a-z][\w$]*\.)+[A-Z][\w$]*(?:Exception|Error)\b(?!\.)[^\n]*', c) if not re.match(r'\S+\(\w+\.java', x)]
    if ex: r['first'] = ex[0][:230] + (' || ' + r['first'] if r['first'] else '')
    if cl:
        try: os.killpg(cl.pid, signal.SIGKILL)
        except OSError: pass
    cmd('stop')
    try: srv.wait(30)
    except subprocess.TimeoutExpired: os.killpg(srv.pid, signal.SIGKILL)
    open(f'{OUT}/{tag}.log', 'w', encoding='utf-8').write(c if len(c) < 9000000 else c[:150000] + '\n[...]\n' + c[-250000:]); r['notes'] = ' ; '.join(notes)
    subprocess.run(['rm', '-rf', d, f'/mc/{tag}'])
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


modrinth('grimac', 'paper', GRIM, '/tmp/grim.jar'); modrinth('viaversion', 'paper', VIA, '/tmp/via.jar'); modrinth('viabackwards', 'paper', BACK, '/tmp/back.jar')
for c in sorted({p.split(':')[1] for p in TODO}): subprocess.run(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', c, '--dry'], stdout=open(OUT + '/pmc.log', 'ab'), stderr=subprocess.STDOUT)
q = queue.Queue(); [q.put(p) for p in TODO]
lanes = [threading.Thread(target=lane, args=(k, q)) for k in range(2)]
for x in lanes: x.start(); time.sleep(5)
for x in lanes: x.join()
cols = ['platform', 'starts', 'grim', 'joins', 'in after 10 s', 'joins that flag', 'invalid packet', 'ids', 'flags', 's', 'notes', 'first']
with open(OUT + '/result.md', 'w', encoding='utf-8') as f:
    f.write('| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols) + '\n')
    for r in sorted(rows, key=lambda r: TODO.index(r['platform'])): f.write('| ' + ' | '.join(' '.join(str(r.get(c, '-')).replace('|', '/').split()) for c in cols) + ' |\n')
