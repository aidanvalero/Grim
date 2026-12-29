#!/usr/bin/env python3
# Updating Grim on a server that already has a config and a history (12-28). The old release makes its own files, a real client gets on and is flagged (a server dismount from a seat, a known
# false flag), the owner changes some settings, then the new jar starts in the same folder. After that once more, and the old one again, in case somebody goes back
#   update.py <new jar> <out> <from>:<store>:<platform>:<client>...      from 2.3.74 or 2.3.73, store sqlite, mysql or postgres (services on localhost)
import glob, hashlib, json, os, re, shutil, signal, sqlite3, subprocess, sys, time, urllib.request
NEW, OUT, TODO = sys.argv[1], sys.argv[2], sys.argv[3:]
UA = {'User-Agent': 'grim-rig'}
OLD = {'2.3.74': ('https://cdn.modrinth.com/data/LJNGWSvH/versions/baDrVvfo/grimac-bukkit-2.3.74.jar', '3ac8793dccccc05b6ed671cd'),
       '2.3.73': ('https://cdn.modrinth.com/data/LJNGWSvH/versions/1FIGlM6Q/grimac-bukkit-2.3.73.jar', 'bf9be1194eb45afe1dec6bd8')}
rows = []


def get(u):
    for i in range(4):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
        except Exception:
            if i == 3: raise
            time.sleep(8 * (i + 1))


def one(job):
    frm, store, p, client = job.split(':'); kind, v = p.split('-', 1); t = tuple(int(x) for x in v.split('.')); tag = re.sub(r'\W', '_', job); name = 'Upd' + re.sub(r'\W', '', job)[-10:]
    d, port, jdwp = f'/srv/{tag}', 25600, 5006; os.makedirs(d + '/plugins'); os.makedirs(f'{OUT}/{tag}'); r = {'job': job, 'steps': []}
    open(d + '/server.jar', 'wb').write(get(json.loads(get(f'https://fill.papermc.io/v3/projects/{kind}/versions/{v}/builds'))[0]['downloads']['server:default']['url']))
    b = get(OLD[frm][0]); assert hashlib.sha512(b).hexdigest().startswith(OLD[frm][1]); open('/tmp/old.jar', 'wb').write(b)
    java = '/opt/jdk/bin/java' if t >= (26,) else '/opt/jdk21/bin/java' if t >= (1, 20, 5) else '/opt/jre17/bin/java'
    open(d + '/eula.txt', 'w').write('eula=true\n')
    open(d + '/server.properties', 'w').write(f'online-mode=false\nserver-port={port}\nlevel-type=minecraft\\:flat\nspawn-protection=0\nview-distance=5\nsimulation-distance=5\nuse-native-transport=false\n'
                                              'gamemode=survival\nspawn-monsters=false\nspawn-animals=false\ngenerate-structures=false\nmax-tick-time=-1\n')
    G = d + '/plugins/GrimAC'
    state = {}

    def con(): return open(state['log'], encoding='utf-8', errors='replace').read()

    def cmd(c):
        try: state['srv'].stdin.write((c + '\n').encode()); state['srv'].stdin.flush()
        except OSError: pass

    def until(rx, s, frm=0):
        end = time.time() + s
        while time.time() < end:
            m = re.search(rx, con()[frm:])
            if m: return m
            if state['srv'].poll() is not None: return None
            time.sleep(.4)

    def start(jar, step):
        shutil.copy(jar, d + '/plugins/grim.jar'); state['log'] = f'{OUT}/{tag}/{len(r["steps"]) + 1}-{step}.log'; a = time.time()
        state['srv'] = subprocess.Popen([java, '-Dterminal.jline=false', '-Dterminal.ansi=false', '-Xms512M', '-Xmx1536M', '-jar', 'server.jar', '--nogui'], cwd=d, stdin=subprocess.PIPE, stdout=open(state['log'], 'wb'), stderr=subprocess.STDOUT, start_new_session=True)
        ok = until(r'Done \([\d.,]+ ?m?s\)', 300); time.sleep(8); s = {'step': step, 'done': bool(ok), 's': round(time.time() - a - 8)}; r['steps'].append(s)
        m = re.search(r'\[GrimAC\][^\n]*(?:Loading|Enabling) (?:server plugin )?GrimAC v?(\S+)', con()); s['version'] = m[1] if m else '?'; return s

    def stop(s):
        cmd('stop')
        try: state['srv'].wait(40)
        except subprocess.TimeoutExpired: os.killpg(state['srv'].pid, signal.SIGKILL); s['hung'] = True
        c = con()
        s['bad'] = [x[:260] for x in re.findall(r'[^\n]*(?:WARN|ERROR|SEVERE)[^\n]*', c) if re.search(r'(?i)grim|hikari|sqlite|mysql|postgres|migrat|datastore|database', x)][:14]
        s['said'] = [x[:260] for x in re.findall(r'[^\n]*INFO[^\n]*', c) if re.search(r'(?i)migrat|datastore|database|backup|config-version|updat(?:ed|ing)[^\n]*yml|history', x) and not re.search(r'issued server command', x)][:20]
        s['thrown'] = sorted(set(x.strip()[:200] for x in re.findall(r'(?:[a-z][\w$]*\.)+[A-Z][\w$]*(?:Exception|Error)\b(?!\.)[^\n]*', c)))[:8]
        s['rows'] = counts()

    def counts():
        out = {}
        for f in sorted(glob.glob(G + '/**/*', recursive=True)):
            if not os.path.isfile(f) or not re.search(r'\.(sqlite|db|sqlite3)$', f): continue
            try:
                q = sqlite3.connect(f'file:{f}?mode=ro', uri=True); tabs = [x[0] for x in q.execute("select name from sqlite_master where type='table'")]
                out[os.path.relpath(f, G)] = {x: q.execute(f'select count(*) from "{x}"').fetchone()[0] for x in tabs if not x.startswith('sqlite_')}; q.close()
            except Exception as e: out[os.path.relpath(f, G)] = str(e)[:120]
        return out

    def ask(c, wait=2.5):
        n = len(con()); cmd(c); time.sleep(wait); return [re.sub(r'^\[[^\]]*\]:? ?', '', x).strip()[:200] for x in con()[n:].split('\n') if x.strip()]

    def play(s, flights):
        """a real client gets on, sprints, sits on a seat the server put there and is taken off again. That's a Simulation flag on every build so far (#3006)"""
        mc = f'/mc/{tag}'; os.makedirs(mc, exist_ok=True); shutil.copy('/stage/options.txt', mc + '/options.txt')
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', mc, client, '-u', name, '--join-server', 'localhost', '--join-server-port', str(port), '--jvm', '/opt/jdk/bin/java' if client.startswith('26') else '/opt/jdk21/bin/java', '--resolution', '320x240'],
                              stdout=open(f'{OUT}/{tag}/client-{s["step"]}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True, env=dict(os.environ, JAVA_TOOL_OPTIONS=f'-agentlib:jdwp=transport=dt_socket,server=y,suspend=n,address=127.0.0.1:{jdwp}'))
        try:
            s['in'] = bool(until(name + r' ?\[.*logged in with entity id', 240))
            if not s['in']: return
            time.sleep(12); n = len(con()); names = f'/stage/cobweb/names-{client}.properties'
            for i in range(flights):
                cmd(f'tp {name} 0.5 -60 0.5 0 0'); time.sleep(1.5)
                open('/tmp/u.sched', 'w').write('1 grab on\n2 look 0 0\n3 down forward\n4 down sprint\n110 up forward\n110 up sprint\n112 grab off\n114 end\n')
                k = subprocess.Popen(['/opt/jdk/bin/java', '-cp', '/stage/cobweb', 'KeyDriver', '/tmp/u.sched'] + ([names] if os.path.exists(names) else []), env=dict(os.environ, JDWP_PORT=str(jdwp)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
                time.sleep(2.0); cmd(f'execute at {name} run summon minecraft:armor_stand ~ ~ ~1 {{Marker:1b,Invisible:1b,NoGravity:1b,Tags:["seat"]}}'); time.sleep(.2); cmd(f'ride {name} mount @e[tag=seat,limit=1]'); time.sleep(1.0); cmd(f'ride {name} dismount'); cmd('kill @e[tag=seat]')
                o = k.communicate(timeout=60)[0]
                if 'done' not in o: s['driver'] = o[-200:]
            s['alerts'] = len(re.findall(re.escape(name) + r' (?:§.)*failed', con()[n:])); time.sleep(3)
        finally:
            try: os.killpg(cl.pid, signal.SIGKILL)
            except OSError: pass
            until(name + r' lost connection|' + name + r' left the game', 30); time.sleep(3)

    def edit(f, pairs):
        f = f'{G}/{f}'; x = open(f, encoding='utf-8').read()
        for a, b in pairs:
            n = len(re.findall(a, x, re.M)); assert n >= 1, (f, a); x = re.sub(a, b, x, count=1, flags=re.M)
        open(f, 'w', encoding='utf-8').write(x)

    def keep(step):
        for f in glob.glob(G + '/**/*', recursive=True):
            if os.path.isfile(f) and re.search(r'\.(yml|yaml|bak|old|json)(\.|$)|backup', f): os.makedirs(os.path.dirname(f'{OUT}/{tag}/files-{step}/{os.path.relpath(f, G)}'), exist_ok=True); shutil.copy(f, f'{OUT}/{tag}/files-{step}/{os.path.relpath(f, G)}')
        r['steps'][-1]['files'] = sorted(os.path.relpath(f, G) for f in glob.glob(G + '/**/*', recursive=True) if os.path.isfile(f))

    def log_all():                                              # 2.3.73 only saves a violation from the 100th on, so it would have nothing to carry over
        f = f'{G}/punishments.yml'; x = open(f, encoding='utf-8').read(); open(f, 'w', encoding='utf-8').write(re.sub(r'"\d+:\d+ \[log\]"', '"1:1 [log]"', x))

    db = {'mysql': ('MYSQL', 3306, 'root'), 'postgres': ('POSTGRESQL', 5432, 'postgres')}.get(store); base = 'grim' + re.sub(r'\D', '', frm)
    s = start('/tmp/old.jar', f'{frm}-first')
    if frm == '2.3.73' and not db: stop(s); log_all(); s = start('/tmp/old.jar', f'{frm}-logs-all')
    if db:                                                      # the owner points it at their database, the way each version wants it, and restarts
        stop(s)
        if frm == '2.3.73': edit('config.yml', [(r'^( +)type: SQLITE', rf'\1type: {db[0]}'), (r'^( +)port: 3306', rf'\1port: {db[1]}'), (r'^( +)database: grim\b', rf'\1database: {base}'), (r'^( +)username: root', rf'\1username: {db[2]}'), (r'^( +)password: ""', r'\1password: "grim"')])
        else:
            edit('database.yml', [(rf'^( +){c}: sqlite', rf'\1{c}: {store}') for c in ('violation', 'session', 'player-identity', 'setting')])
            f = f'databases/{store}.yml'; edit(f, [(r'^( +)host: .*', r'\1host: "localhost"'), (r'^( +)database: .*', rf'\1database: "{base}"'), (r'^( +)user: .*', rf'\1user: "{db[2]}"'), (r'^( +)password: .*', r'\1password: "grim"')])
        if frm == '2.3.73': log_all()
        s = start('/tmp/old.jar', f'{frm}-{store}')
    play(s, 3); s['history'] = ask(f'grim history {name}', 4); stop(s); keep('old')
    # what an owner changes: a comment, two values, their own punishment group
    edit('config.yml', [(r'^( *)setbackvl: 10', r'\1setbackvl: 7 # ours')]); open(f'{G}/config.yml', 'a').write('\n# don\'t touch, ask Kim first\n')
    if frm != '2.3.73': edit('database.yml', [(r'^( +)entries-per-page: 15', r'\1entries-per-page: 6'), (r'^( +)server-name: .*', r'\1server-name: "lobby-1"')])
    else: edit('config.yml', [(r'^( +)entries-per-page: 15', r'\1entries-per-page: 6'), (r'^( +)server-name: .*', r'\1server-name: lobby-1')])
    edit('punishments.yml', [(r'^Punishments:\s*\n', 'Punishments:\n  OurOwn:\n    remove-violations-after: 60\n    checks:\n      - "Reach"\n    commands:\n      - "3:0 say our own punishment"\n')])
    edit('messages.yml', [(r'^prefix: .*', 'prefix: "&cOurServer &8»"')]); edit('discord.yml', [(r'^webhook: .*', 'webhook: "https://discord.com/api/webhooks/1/ours"')])
    keep('edited')
    s = start(NEW, 'new'); s['history before'] = ask(f'grim history {name}', 4); play(s, 2); s['history'] = ask(f'grim history {name}', 4); s['reload'] = ask('grim reload', 3); stop(s); keep('new')
    s = start(NEW, 'new-again'); s['history'] = ask(f'grim history {name}', 4); stop(s); keep('new-again')
    s = start('/tmp/old.jar', f'back-to-{frm}'); s['history'] = ask(f'grim history {name}', 4); stop(s); keep('back')
    new = {f: open(f'{G}/{f}', encoding='utf-8', errors='replace').read() for f in ('config.yml', 'database.yml', 'punishments.yml')}
    n = lambda f: open(f'{OUT}/{tag}/files-new/{f}', encoding='utf-8', errors='replace').read()
    r['kept'] = {'our prefix': 'OurServer' in n('messages.yml'), 'our webhook': 'webhooks/1/ours' in n('discord.yml'), 'setbackvl: 7': 'setbackvl: 7' in n('config.yml'), 'the comment at the end': 'ask Kim first' in n('config.yml'), 'own punishment': 'our own punishment' in n('punishments.yml'), 'entries-per-page: 6': bool(re.search(r'entries-per-page: 6', n('database.yml'))), 'server-name': 'lobby-1' in n('database.yml'),
                 'routes': re.findall(r'^    (?:violation|session|player-identity|setting|blob): \S+', n('database.yml'), re.M), 'versions': {f: re.findall(r'^config-version: (\d+)', n(f), re.M) for f in ('config.yml', 'database.yml')}}
    subprocess.run(['rm', '-rf', d, f'/mc/{tag}']); return r


for c in sorted({x.split(':')[3] for x in TODO}): subprocess.run(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', c, '--dry'], stdout=open(OUT + '/pmc.log', 'ab'), stderr=subprocess.STDOUT)
for j in TODO:
    try: x = one(j)
    except Exception as e: x = {'job': j, 'failed': f'{type(e).__name__}: {e}'[:300]}; [subprocess.run(['pkill', '-9', '-f', z]) for z in ('server.jar', 'portablemc')]
    rows.append(x); json.dump(rows, open(OUT + '/update.json', 'w'), indent=1); print(json.dumps(x, indent=1), flush=True)
