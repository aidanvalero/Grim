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
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', f'/mc/{p}', CLIENT, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port),
                               '--jvm', '/opt/jdk/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client-{p}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True,
                              env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
        if not until(name + r' ?\[.*logged in with entity id|' + name + ' joined the game', 240, lambda: cl.poll() is not None): raise RuntimeError('client never got in')
        r['in'] = 'yes'; time.sleep(8); cmd(f'gamemode {"survival" if t >= (1, 13) else 0} {name}')
        if kind != 'folia':
            cmd(f'tp {name} 0.5 {y} 0.5 0 0'); cmd(f'summon {"pig" if t >= (1, 11) else "Pig"} 0.5 {y} 2.6 ' + ('{NoAI:1b,Silent:1b}' if t >= (1, 11) else '{NoAI:1,Silent:1}'))
        cmd(f'give {name} minecraft:golden_apple {HAD}'); time.sleep(3)
        s = ['0 press hotbar 0', '5 look 0 -50', '10 down use', '110 up use', '140 down use', '235 up use']
        for j in range(3): b = 250 + 28 * j; s += [f'{b} down use', f'{b + 9} press hotbar 1', f'{b + 14} up use', f'{b + 20} press hotbar 0']
        s += ['335 look 0 32', '342 lclick', '354 lclick', '366 lclick', '374 end']
        open(f'/tmp/{p}.sched', 'w').write('\n'.join(s) + '\n')
        kd = subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', f'/tmp/{p}.sched'], env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        said = []
        for line in kd.stdout:
            said.append(line)
            if line.startswith('attached'): break
        t0 = time.time()
        time.sleep(max(0, t0 + 6.0 - time.time())); n0 = len(con()); cmd(f'clear {name} minecraft:golden_apple 0' + ('' if t >= (1, 13) else ' 0')); time.sleep(.7)
        m = re.search(r'Found (\d+) matching|has (\d+) items? that match', con()[n0:])
        if m: r['eaten'] = HAD - int(m[1] or m[2])
        for i in range(4):
            time.sleep(max(0, t0 + 7.6 + i - time.time())); cmd(f'clear {name}'); time.sleep(.1); cmd(f'give {name} minecraft:{("golden_apple", "golden_carrot")[i % 2]} 9')
        cmd(f'give {name} minecraft:golden_apple 9'); said += list(kd.stdout); kd.wait(60)
        if not any(x.startswith('done') for x in said): r['first'] = 'keys: ' + ' '.join(said)[-200:]
        time.sleep(3)
        if re.search(name + r'.*(lost connection|left the game)', con()): r['in'] = 'dropped'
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
