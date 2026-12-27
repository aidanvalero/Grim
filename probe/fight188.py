#!/usr/bin/env python3
# Two real 1.8.9 clients hitting each other on a plain Paper 1.8.8 server with nothing but Grim on it (issue 2866: does it still flag without the attack slowdown, so with an item
# that has knockback -1, or without knockback and without sprinting). They stand on one line and always look at each other, so nobody has to aim: keys and clicks only, on the
# client's own key bindings. Nothing here expects a flag.
#   [MODES='sprint block-hit rod bow gapple ...'] [LAG='40 90 0.5'] fight188.py <grim jar> <label> <rounds per mode>
import collections, json, os, random, re, shutil, signal, subprocess, sys, time, urllib.request
JAR, LABEL, ROUNDS = sys.argv[1], sys.argv[2], int(sys.argv[3])
MODES = os.environ.get('MODES', 'sprint walk kb-1 water water-walk').split()
LAG = os.environ.get('LAG', '')                          # '40 90 0.5' = every packet 40 to 90 ms on its way, steady (hold_join.py)
OUT, V, UA, ACT = '/out', '1.8.9', {'User-Agent': 'grim-rig'}, 160
N = {1: 'AidanFuzz1', 2: 'AidanFuzz2'}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
d = '/srv/p'; os.makedirs(d + '/plugins')
open(d + '/server.jar', 'wb').write(get(json.loads(get('https://fill.papermc.io/v3/projects/paper/versions/1.8.8/builds'))[0]['downloads']['server:default']['url']))
shutil.copy(JAR, d + '/plugins/grim.jar'); shutil.copytree('/probe2/GrimAC', d + '/plugins/GrimAC')
open(d + '/eula.txt', 'w').write('eula=true\n')
open(d + '/server.properties', 'w').write('online-mode=false\nserver-port=25600\nlevel-type=FLAT\nspawn-protection=0\nview-distance=6\nuse-native-transport=false\ndifficulty=1\ngamemode=0\npvp=true\n'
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
subprocess.run(['cp', '-r', '/cache/mc', '/tmp/mc2'])                  # one install each: the launcher unpacks LWJGL again for every start, over the files the first game has open
cl = {}
ITEM = {'kb-1': 'stick 1 0 {ench:[{id:19s,lvl:-1s}]}', 'block-hit': 'iron_sword 1 0 {Unbreakable:1b}', 'rod': 'fishing_rod 1 0 {Unbreakable:1b}', 'bow': 'bow 1 0 {Unbreakable:1b}', 'gapple': 'golden_apple 64'}
if LAG: open('/tmp/lag.txt', 'w').write(LAG + '\n')
def start(k):
    shutil.rmtree(f'/mc/{k}', ignore_errors=True); os.makedirs(f'/mc/{k}'); shutil.copy('/stage/options.txt', f'/mc/{k}/options.txt')
    if LAG:                                                       # 1.8 only connects once it has loaded, so the relay holds nothing back, it only adds the ping
        subprocess.run(['pkill', '-f', f'hold_join.py {25610 + k} ']); time.sleep(1)
        subprocess.Popen(['python3', '-I', '/probe2/hold_join.py', str(25610 + k), '25600', f'/mc/{k}/logs/latest.log', '0'], stdout=open(f'{OUT}/hold{k}.log', 'ab'), stderr=subprocess.STDOUT, env=dict(os.environ, HOLD_LAG_FILE='/tmp/lag.txt')); time.sleep(1)
    cl[k] = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', {1: '/cache/mc', 2: '/tmp/mc2'}[k], 'start', '--mc-dir', f'/mc/{k}', V, '-u', N[k], '--join-server', 'localhost', '--join-server-port', str(25610 + k if LAG else 25600),
                              '--jvm', '/opt/jre8/bin/java', '--resolution', '320x240'], stdout=open(f'{OUT}/client{k}.log', 'ab'), stderr=subprocess.STDOUT, start_new_session=True,
                             env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{5005 + k}'))
for k in N:                                                     # one after the other, and again if it dies while it starts (the old LWJGL sometimes crashes there)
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
for c in ('gamerule doDaylightCycle false', 'gamerule keepInventory true', 'fill 58 1 -60 62 1 60 stone', 'fill 58 2 -60 62 3 60 water') + tuple(
        x for n in N.values() for x in (f'gamemode 0 {n}', f'effect {n} minecraft:regeneration 1000000 4 true', f'effect {n} minecraft:saturation 1000000 10 true', f'effect {n} minecraft:resistance 1000000 3 true')): cmd(c)
time.sleep(2); print(con()[-1500:], flush=True)


def plan(r, me, chaser, mode, marker):
    x, z, yaw = 60.5 if 'water' in mode else 0.5, -1.6 if me == 1 else 1.6, 0 if me == 1 else 180
    sprint, t = 'walk' not in mode, 14
    ev = [(0, f'rcon tp {N[me]} {x} 4 {z} {yaw} 0'), (10, f'rcon say FUZZ c{me} s{marker} start')]
    hold = lambda k, a, b: ev.extend([(a, f'down {k}'), (min(b, ACT), f'up {k}')])
    if sprint: hold('sprint', 13, ACT)
    while t < ACT - 4:
        if chaser: n = r.randint(8, 16); hold('forward', t, t + n); t += n + r.randint(1, 3)                     # lets go for a moment now and then, like people do
        else: n = r.randint(6, 12); hold('back', t, t + n); t += n + 1; n = r.randint(4, 8); hold('forward', t, t + n) if t < ACT - 4 else None; t += n + 1
    t = 15
    while t < ACT: ev.append((t, 'lclick')); t += r.randint(2, 4)
    t = 20
    while t < ACT - 14:                                          # a short step to the side and back again, so they stay in front of each other
        n, a = r.randint(1, 3), r.choice([('left', 'right'), ('right', 'left')]); hold(a[0], t, t + n); hold(a[1], t + n + 1, t + 2 * n + 1); t += 2 * n + r.randint(6, 24)
    t = 18
    while mode in ITEM and mode != 'kb-1' and t < ACT - 4:
        n, w = {'block-hit': (r.randint(2, 8), r.randint(4, 12)), 'rod': (1, r.randint(10, 18)), 'bow': (r.randint(8, 24), r.randint(3, 8)), 'gapple': (r.randint(33, 40), r.randint(6, 16))}[mode]; hold('use', t, t + n); t += n + w
    t = 14
    while t < ACT - 4:
        if 'water' in mode: n = r.randint(6, 30); hold('jump', t, t + n); t += n + r.randint(1, 6)
        else: t += r.randint(8, 40); hold('jump', t, t + 2) if t < ACT - 4 else None; t += 3
    return ''.join(f'{t} {a}\n' for t, a in sorted(ev, key=lambda e: e[0])) + f'{ACT + 2} rcon say FUZZ c{me} s{marker} end\n{ACT + 5} end\n'


rows = []
for i in range(ROUNDS * len(MODES)):
    mode, r, marker = MODES[i % len(MODES)], random.Random(f'fight-{i}'), 830_000_000 + i
    for n in N.values():
        cmd(f'clear {n}')
        if mode in ITEM: cmd(f'give {n} minecraft:{ITEM[mode]}')
        if mode == 'bow': cmd(f'give {n} minecraft:arrow 64')
    time.sleep(.6); n0 = len(con()); P = []
    for k in N:
        open(f'/tmp/s{k}.txt', 'w').write(plan(r, k, (i // len(MODES) + k) % 2 == 0, mode, marker))
        P.append(subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/tmp/kd', 'KeyDriver', f'/tmp/s{k}.txt', '/stage/cobweb/names-1.8.9.properties'], env=dict(os.environ, JDWP_PORT=str(5005 + k)),
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
    said = []
    for p in P:
        try: said.append((p.communicate(timeout=60)[0] or '').strip().splitlines()[-1:])
        except subprocess.TimeoutExpired: p.kill(); said.append(['timeout'])
    time.sleep(.5); q = con()[n0:]; F = re.findall(r'(AidanFuzz\d) (?:§.)*failed (?:§.)*(\w+) (?:§.)*\(x\d+\) ?(?:§.)*(\S*)', re.sub(r'\x1b\[[\d;]*m', '', q))
    rows.append({'round': i, 'mode': mode, 'marker': marker, 'flags': F, 'driver': said}); print(i, mode, collections.Counter(f[1] for f in F), F[:3], said, flush=True)
    json.dump(rows, open(f'{OUT}/fight-{LABEL}.json', 'w'), indent=1)
    if len(re.findall(r'(AidanFuzz\d) lost connection|(AidanFuzz\d) left the game', con())): print('a client left', con()[-800:]); break
with open(OUT + '/result.md', 'w') as f:
    f.write('| | rounds | with a flag | flags |\n|---|---|---|---|\n')
    for m in MODES:
        R = [x for x in rows if x['mode'] == m]; c = collections.Counter(k[1] for x in R for k in x['flags'])
        f.write(f'| {m} | {len(R)} | {sum(bool(x["flags"]) for x in R)} | {", ".join(f"{a} {b}" for a, b in c.most_common()) or "none"} |\n')
for c in cl.values():
    try: os.killpg(c.pid, signal.SIGKILL)
    except OSError: pass
cmd('stop'); time.sleep(6); shutil.copy(d + '/console.log', OUT + '/console.log')
