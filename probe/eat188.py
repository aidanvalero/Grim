#!/usr/bin/env python3
# ManInMyVan on #3155 (12-31): check for ViaVersion's shield instead of leaving out every server before 1.9.
# Two real 1.12.2 clients on a plain Paper 1.8.8 server with Grim and ViaVersion, both walk in circles and use what they hold:
#   apples       eating golden apples while they pick up more of them
#   apple-start  another apple comes right when they start to eat
#   bow          drawing a bow while it gets enchanted
#   sword        blocking with a sword while it gets enchanted. The 1.12.2 client does that with the shield ViaVersion puts in its offhand
# Keys only, on the client's own key bindings. Nothing here expects a flag.
#   [LAG='45 55'] [MODES='apples sword'] eat188.py <grim jar> <label> <rounds per mode>
import collections, json, os, random, re, shutil, signal, subprocess, sys, time, urllib.parse, urllib.request
JAR, LABEL, ROUNDS = sys.argv[1], sys.argv[2], int(sys.argv[3])
MODES = os.environ.get('MODES', 'apples apple-start bow sword').split()
LAG = os.environ.get('LAG', '')                          # '45 55' = every packet 45 to 55 ms on its way, both ways
OUT, V, VIA, UA, ACT = '/out', '1.12.2', '5.13.2', {'User-Agent': 'grim-rig'}, 200
N = {1: 'AidanFuzz1', 2: 'AidanFuzz2'}


def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except Exception:
            if i == 3: raise
            time.sleep(8 * (i + 1))


d = '/srv/p'; os.makedirs(d + '/plugins/GrimAC')
open(d + '/server.jar', 'wb').write(get(json.loads(get('https://fill.papermc.io/v3/projects/paper/versions/1.8.8/builds'))[0]['downloads']['server:default']['url']))
v = next(v for v in json.loads(get('https://api.modrinth.com/v2/project/viaversion/version?' + urllib.parse.urlencode({'loaders': '["paper"]'}))) if v['version_number'] == VIA)
open(d + '/plugins/ViaVersion.jar', 'wb').write(get(v['files'][0]['url']))
shutil.copy(JAR, d + '/plugins/grim.jar'); shutil.copy('/stage/punishments.yml', d + '/plugins/GrimAC/punishments.yml')
open(d + '/eula.txt', 'w').write('eula=true\n')
if os.environ.get('VIA_CONFIG'): os.makedirs(d + '/plugins/ViaVersion'); open(d + '/plugins/ViaVersion/config.yml', 'w').write(os.environ['VIA_CONFIG'] + '\n')     # e.g. 'shield-blocking: false': the client then blocks with the sword itself
open(d + '/server.properties', 'w').write('online-mode=false\nserver-port=25600\nlevel-type=FLAT\nspawn-protection=0\nview-distance=5\nuse-native-transport=false\ndifficulty=1\ngamemode=0\npvp=true\n'
    'allow-flight=true\nspawn-monsters=false\nspawn-animals=false\nspawn-npcs=false\ngenerate-structures=false\nmax-tick-time=-1\nenable-rcon=true\nrcon.port=25598\nrcon.password=repro\n')
log = open(d + '/console.log', 'wb')
srv = subprocess.Popen(['/opt/jre17/bin/java', '-DPaper.IgnoreJavaVersion=true', '-Dterminal.jline=false', '-Dterminal.ansi=false', '-Djline.terminal=jline.UnsupportedTerminal', '-Xms1G', '-Xmx2G',
                        '-jar', 'server.jar', 'nogui'], cwd=d, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
con = lambda: open(d + '/console.log', encoding='utf-8', errors='replace').read()
def cmd(c): srv.stdin.write((c + '\n').encode()); srv.stdin.flush()
def until(rx, s):
    end = time.time() + s
    while time.time() < end:
        if re.search(rx, con()): return True
        if srv.poll() is not None: break
        time.sleep(.5)
    raise SystemExit(f'waited for {rx}\n' + con()[-3000:])
until(r'Done \([\d.,]+ ?m?s\)', 240)
subprocess.run(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', V, '--dry'], stdout=open(OUT + '/pmc.log', 'wb'), stderr=subprocess.STDOUT)
subprocess.run(['cp', '-r', '/cache/mc', '/tmp/mc2'])    # one install each: the launcher unpacks LWJGL again for every start, over the files the first game has open
if LAG: open('/tmp/lag.txt', 'w').write(LAG + '\n')
cl = {}


def start(k):
    shutil.rmtree(f'/mc/{k}', ignore_errors=True); os.makedirs(f'/mc/{k}'); shutil.copy('/stage/options.txt', f'/mc/{k}/options.txt')
    if LAG:                                               # the relay holds nothing back, it only adds the ping
        subprocess.run(['pkill', '-f', f'hold_join.py {25610 + k} ']); time.sleep(1)
        subprocess.Popen(['python3', '-I', '/stage/fuzz/hold_join.py', str(25610 + k), '25600', '/dev/null', '0'], stdout=open(f'{OUT}/hold{k}.log', 'ab'), stderr=subprocess.STDOUT, env=dict(os.environ, HOLD_LAG_FILE='/tmp/lag.txt')); time.sleep(1)
    cl[k] = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', {1: '/cache/mc', 2: '/tmp/mc2'}[k], 'start', '--mc-dir', f'/mc/{k}', V, '-u', N[k], '--join-server', 'localhost', '--join-server-port', str(25610 + k if LAG else 25600),
                              '--jvm', '/opt/jre8/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client{k}.log', 'ab'), stderr=subprocess.STDOUT, start_new_session=True,
                             env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{5005 + k}'))


for k in N:                                               # one after the other, and again if it dies while it starts
    for n in range(4):
        start(k); end = time.time() + 150
        while time.time() < end and cl[k].poll() is None and not re.search(N[k] + r' ?\[.*logged in with entity id', con()): time.sleep(.5)
        if re.search(N[k] + r' ?\[.*logged in with entity id', con()): break
        print(f'client {k} did not get in, try {n + 1}', flush=True)
        try: os.killpg(cl[k].pid, signal.SIGKILL)
        except OSError: pass
        time.sleep(3)
    else: print(con()[-1500:]); sys.exit(1)
time.sleep(12)
for c in ('gamerule doDaylightCycle false', 'gamerule keepInventory true') + tuple(x for n in N.values() for x in (f'gamemode 0 {n}', f'effect {n} minecraft:resistance 1000000 4 true')): cmd(c)
time.sleep(2); print(con()[-1500:], flush=True)
if os.environ.get('VIA_CONFIG'): print('ViaVersion config:', [l for l in open(d + '/plugins/ViaVersion/config.yml', encoding='utf-8') if l.startswith(os.environ['VIA_CONFIG'].split(':')[0])], flush=True)
ITEM = {'apples': 'golden_apple 16', 'apple-start': 'golden_apple 16', 'bow': 'bow 1 0', 'sword': 'iron_sword 1 0'}
ENCHANTS = {'bow': [48, 49, 50, 51, 34], 'sword': [16, 19, 20, 21, 34]}     # an item only takes each of them once


def plan(r, me, mode, marker):
    p, yaw, turn = N[me], r.uniform(-180, 180), r.choice([-1, 1]) * r.uniform(7, 11)
    ev = [(0, f'rcon tp {p} {100 * me}.5 4 0.5 {yaw:.2f} 0'), (1, 'grab on'), (10, f'rcon say FUZZ c{me} s{marker} start'), (14, 'down forward'), (ACT, 'up forward'), (ACT + 1, 'grab off')]
    ev += [(t, f'look {yaw + turn * t:.4f} 0') for t in range(12, ACT)]
    left = list(ENCHANTS.get(mode, [])); t = 22
    while t < ACT - 20:
        e = min(ACT - 4, t + {'apples': r.randint(26, 46), 'apple-start': r.randint(12, 16), 'bow': r.randint(20, 32), 'sword': r.randint(26, 46)}[mode])
        ev += [(t, 'down use'), (e, 'up use')]
        if mode == 'apple-start': ev.append((t + r.randint(-1, 3), f'rcon give {p} minecraft:golden_apple 1'))
        else:
            h = t + r.randint(8, 13)
            while h < e + 2:
                if mode == 'apples': ev.append((h, f'rcon give {p} minecraft:golden_apple 1'))
                elif left: ev.append((h, f'rcon enchant {p} {left.pop(0)} 1'))
                h += r.randint(9, 16) if mode != 'bow' else 99
        t = e + r.randint(3, 8)
    return ''.join(f'{t} {a}\n' for t, a in sorted(ev, key=lambda e: e[0])) + f'{ACT + 2} rcon say FUZZ c{me} s{marker} end\n{ACT + 5} end\n'


rows = []
for i in range(ROUNDS * len(MODES)):
    mode, r, marker = MODES[i % len(MODES)], random.Random(f'eat-{i}'), 840_000_000 + i
    for n in N.values():
        cmd(f'clear {n}'); cmd(f'give {n} minecraft:{ITEM[mode]}')
        if mode == 'bow': cmd(f'give {n} minecraft:arrow 64')
    time.sleep(.8); n0 = len(con()); P = []
    for k in N:
        open(f'/tmp/s{k}.txt', 'w').write(plan(r, k, mode, marker))
        P.append(subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/tmp/kd', 'KeyDriver', f'/tmp/s{k}.txt', '/stage/cobweb/names-1.12.2.properties'], env=dict(os.environ, JDWP_PORT=str(5005 + k)),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
    said = []
    for p in P:
        try: said.append((p.communicate(timeout=60)[0] or '').strip().splitlines()[-1:])
        except subprocess.TimeoutExpired: p.kill(); said.append(['timeout'])
    time.sleep(.5); q = con()[n0:]; F = re.findall(r'(AidanFuzz\d) (?:§.)*failed (?:§.)*(\w+)\*? (?:§.)*\(x\d+\) ?(?:§.)*(\S*)', re.sub(r'\x1b\[[\d;]*m', '', q))
    rows.append({'round': i, 'mode': mode, 'marker': marker, 'flags': F, 'driver': said, 'enchanted': len(re.findall('Enchanting succeeded', q))})
    print(i, mode, dict(collections.Counter(f'{f[0][-1]}:{f[1]}' for f in F)), F[:3], said, rows[-1]['enchanted'], flush=True)
    json.dump(rows, open(f'{OUT}/eat-{LABEL}.json', 'w'), indent=1)
    if re.search(r'AidanFuzz\d lost connection|AidanFuzz\d left the game', con()): print('a client left', con()[-800:]); break
with open(OUT + '/result.md', 'w') as f:
    f.write('| | runs | NoSlow | Simulation | anything | flags |\n|---|---|---|---|---|---|\n')
    for m in MODES:
        R = [[x for x in row['flags'] if x[0] == n] for row in rows if row['mode'] == m for n in N.values()]; c = collections.Counter(x[1] for y in R for x in y)
        has = lambda w: sum(any(x[1] == w for x in y) for y in R)
        f.write(f'| {m} | {len(R)} | {has("NoSlow")} | {has("Simulation")} | {sum(bool(y) for y in R)} | {", ".join(f"{a} {b}" for a, b in c.most_common()) or "none"} |\n')
for c in cl.values():
    try: os.killpg(c.pid, signal.SIGKILL)
    except OSError: pass
cmd('stop'); time.sleep(6); shutil.copy(d + '/console.log', OUT + '/console.log')
