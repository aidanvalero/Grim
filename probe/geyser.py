#!/usr/bin/env python3
# 12-28: Geyser joins as Java 26.4 since christmas. A real 26.4.1 client behind ViaVersion on the server, with a Grim build from Modrinth, alone and with the
#   packetevents plugin next to it: it joins, opens a chest with its own right click, then the server plays it a sound. Counts who is still in after each of them
#   geyser.py <label> <grim version> <platform>...      paper-26.2+2.14.0 has that release of the packetevents plugin next to Grim
import json, os, queue, re, signal, subprocess, sys, threading, time, urllib.parse, urllib.request
LABEL, GRIM, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
CLIENT, VIA, BACK, JOINS = '26.4.1', '5.13.2', '5.13.2', 4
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
    p0, _, pe = p.partition('+'); kind, v = p0.split('-', 1); t = tuple(int(x) for x in v.split('.')); name = f'L{k}' + re.sub(r'\W', '', p)[-12:]
    tag = p.replace('+', '-'); d, port, jdwp = f'/srv/{tag}', 25600 + k, 5006 + k
    os.makedirs(d + '/plugins'); r = {'platform': p, 'starts': 'no', 'grim': 'no', 'joins': 0, 'in after 10 s': 0, 'opened the chest': 0, 'in after that': 0, 'in after a sound': 0, 'invalid packet': 0, 'ids': '', 'flags': '-', 'first': ''}
    open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    for a, b in (('/tmp/grim.jar', 'grim.jar'), ('/tmp/via.jar', 'ViaVersion.jar'), ('/tmp/back.jar', 'ViaBackwards.jar')) + (((f'/tmp/pe-{pe}.jar', 'packetevents.jar'),) if pe else ()): open(f'{d}/plugins/{b}', 'wb').write(open(a, 'rb').read())
    os.makedirs(d + '/plugins/GrimAC', exist_ok=True); open(d + '/plugins/GrimAC/punishments.yml', 'w').write(open('/stage/punishments.yml').read())
    y = -60; open(d + '/eula.txt', 'w').write('eula=true\n')
    open(d + '/server.properties', 'w').write(f'online-mode=false\nwhite-list=false\nserver-port={port}\nlevel-type=minecraft\\:flat\nspawn-protection=0\nview-distance=4\nsimulation-distance=4\n'
        'use-native-transport=false\ndifficulty=easy\ngamemode=survival\nspawn-monsters=false\nspawn-animals=false\ngenerate-structures=false\nmax-tick-time=-1\nenable-rcon=false\nnetwork-compression-threshold=-1\n')      # Geyser's own connection to the server isn't compressed either, with it 2.3.74 never lets a 26.4 client in (#3087)
    log = open(d + '/console.log', 'wb')
    srv = subprocess.Popen(['/opt/jdk/bin/java', '-DPaper.IgnoreJavaVersion=true', '-Dterminal.jline=false', '-Dterminal.ansi=false', '-Xms512M', '-Xmx1536M', '-jar', 'server.jar', '--nogui'],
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
        cmd('scoreboard objectives add opened minecraft.custom:minecraft.open_chest'); cmd('gamerule spawn_mobs false'); cmd('setworldspawn 0 -60 0')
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
            if here():
                cmd(f'gamemode survival {name}'); cmd(f'scoreboard players reset {name} opened'); cmd(f'tp {name} 0.5 {y} 0.5 0 0'); cmd(f'setblock 0 {y} 2 minecraft:air'); cmd(f'setblock 0 {y} 2 minecraft:chest'); time.sleep(1.5)
                ev = ['4 grab on', '6 look 0 20', '10 look 0 40', '30 down use', '32 up use', '60 grab off', '70 end']; open(f'/tmp/{tag}.sched', 'w').write('\n'.join(ev) + '\n')
                k3 = subprocess.run(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{tag}.sched'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=90)
                open(f'{OUT}/keys-{tag}.log', 'a').write(k3.stdout + '\n'); time.sleep(1.5); m = len(con()); cmd(f'scoreboard players get {name} opened'); time.sleep(1.5)
                got = re.search(name + r' has (\d+) ', con()[m:]); note += f", chest opened {got[1] if got else '?'} times, " + ('in' if here() else 'out'); r['opened the chest'] += bool(got and int(got[1])); r['in after that'] += bool(here())
            if here():
                cmd(f'playsound minecraft:block.chest.open block {name} 0 {y} 2'); time.sleep(3); note += ', a sound, ' + ('in' if here() else 'out'); r['in after a sound'] += bool(here())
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
for pe in sorted({p.partition('+')[2] for p in TODO} - {''}): modrinth('packetevents', 'spigot', pe, f'/tmp/pe-{pe}.jar')
subprocess.run(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', CLIENT, '--dry'], stdout=open(OUT + '/pmc.log', 'wb'), stderr=subprocess.STDOUT)
q = queue.Queue(); [q.put(p) for p in TODO]
lanes = [threading.Thread(target=lane, args=(k, q)) for k in range(2)]
for x in lanes: x.start(); time.sleep(5)
for x in lanes: x.join()
cols = ['platform', 'starts', 'grim', 'joins', 'in after 10 s', 'opened the chest', 'in after that', 'in after a sound', 'invalid packet', 'ids', 'flags', 's', 'notes', 'first']
with open(OUT + '/result.md', 'w', encoding='utf-8') as f:
    f.write('| ' + ' | '.join(cols) + ' |\n|' + '---|' * len(cols) + '\n')
    for r in sorted(rows, key=lambda r: TODO.index(r['platform'])): f.write('| ' + ' | '.join(' '.join(str(r.get(c, '-')).replace('|', '/').split()) for c in cols) + ' |\n')
