#!/usr/bin/env python3
# /grim commands that take a player, from the console, on a plain Paper server without players.   cmds.py <grim jar> <paper version>...
import json, os, re, subprocess, sys, threading, time, urllib.request
JAR, TODO = sys.argv[1], sys.argv[2:]; UA = {'User-Agent': 'grim-rig'}
get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
for v in TODO:
    d = f'/srv/{v}'; os.makedirs(d + '/plugins')
    b = json.loads(get(f'https://fill.papermc.io/v3/projects/paper/versions/{v}/builds'))[0]; open(d + '/server.jar', 'wb').write(get(b['downloads']['server:default']['url']))
    open(d + '/plugins/grim.jar', 'wb').write(open(JAR, 'rb').read()); open(d + '/eula.txt', 'w').write('eula=true\n'); open(d + '/server.properties', 'w').write('online-mode=false\nlevel-type=flat\nview-distance=3\n')
    p = subprocess.Popen(['/opt/jdk/bin/java', '-Xmx2g', '-jar', 'server.jar', '--nogui'], cwd=d, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1); out = []
    threading.Thread(target=lambda: [out.append(l.rstrip()) for l in p.stdout], daemon=True).start(); t = time.time()
    while time.time() - t < 240 and not any('Done (' in l for l in out): time.sleep(1)
    print(f'## Paper {v} build {b.get("id")}'); [print('  start:', l[:200]) for l in out if re.search(r'(?i)brigadier|GrimAC.*(version|v2|loading)|Enabling Grim', l)]
    for c in ('grim version', 'grim profile Steve', 'grim spectate Steve', 'grim debug Steve', 'grim consoledebug Steve', 'grim history Steve'):
        n = len(out); p.stdin.write(c + '\n'); p.stdin.flush(); time.sleep(4); new = out[n:]
        print(f'> {c}\n' + '\n'.join('    ' + l[:220] for l in new[:3]) + (f'\n    ... {len(new)} lines' if len(new) > 3 else ''))
        x = [l for l in new if 'Exception' in l or 'Error' in l]; print('    THROWS ' + x[0][:220] if x else '    no exception')
    p.stdin.write('stop\n'); p.stdin.flush()
    try: p.wait(40)
    except subprocess.TimeoutExpired: p.kill()
    open(f'/out/{v}.log', 'w').write('\n'.join(out))
