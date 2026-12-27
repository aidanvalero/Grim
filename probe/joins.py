#!/usr/bin/env python3
# 1.8.9 and 1.14.4 clients that join a 26.3 server over and over through the relay (a steady ping, like rig-case lag="40 90 0.5"): does one drop
# right after it got in, and who hangs up? Run by run_old.sh as its extra command, the server and its plugins are already up.
#   joins.py <rounds>
import json, os, re, signal, subprocess, sys, threading, time
CON, ROUNDS, V = '/rig/repro263/console.log', int(sys.argv[1]), {1: '1.8.9', 2: '1.14.4'}
con = lambda: open(CON, encoding='utf-8', errors='replace').read()
s = open('/rig/fuzz/hold_join.py').read()
a = '''                b = src.recv(65536)
                if not b:
                    break
                due ='''
assert s.count(a) == 1
open('/tmp/relay.py', 'w').write(s.replace(a, a.replace('''                    break
''', '''                    print(f'{time.time():.3f} the {"client" if src is client else "server"} hung up', flush=True); break
''')))
open('/out/lag.txt', 'w').write('40 90 0.5'); rows, lock = [], threading.Lock()


def lane(i):
    v, name, d = V[i], f'AidanFuzz{i}', f'/rig/mc-fuzz/{i}'
    subprocess.run(['pkill', '-f', d]); subprocess.run(['pkill', '-f', f'hold_join.py {25610 + i} ']); time.sleep(8)
    for k in range(ROUNDS):
        subprocess.run(['rm', '-f', d + '/logs/latest.log']); n0 = len(con()); t0 = time.time()
        hold = subprocess.Popen(['python3', '-I', '/tmp/relay.py', str(25620 + i), '25600', d + '/logs/latest.log', '0' if v.startswith('1.8') else '240'],
                                stdout=open(f'/out/relay-{v}-{k}.log', 'wb'), stderr=subprocess.STDOUT, env=dict(os.environ, HOLD_LAG_FILE='/out/lag.txt')); time.sleep(1)
        cl = subprocess.Popen(['/opt/pmc/bin/portablemc', '--main-dir', '/cache/mc', 'start', '--mc-dir', d, v, '-u', name, '--join-server', 'localhost', '--join-server-port', str(25620 + i),
                               '--jvm', '/opt/jre8/bin/java', '--resolution', '320x240'], stdout=open(f'/out/client-{v}-{k}.log', 'wb'), stderr=subprocess.STDOUT, start_new_session=True)
        r = {'client': v, 'round': k, 'joined': False, 'dropped': '', 'after': ''}
        while time.time() - t0 < 200 and cl.poll() is None:
            if name + ' joined the game' in con()[n0:]: r['joined'] = True; break
            time.sleep(.3)
        t1 = time.time(); r['took'] = round(t1 - t0)
        while r['joined'] and time.time() - t1 < 20:
            m = re.search(name + r' lost connection: ([^\n]*)', con()[n0:])
            if m: r['dropped'] = m[1][:80]; r['after'] = round(time.time() - t1, 1); break
            time.sleep(.2)
        if r['dropped'] or not r['joined']:
            time.sleep(1); r['relay'] = ' / '.join(open(f'/out/relay-{v}-{k}.log', errors='replace').read().split('\n')[-4:])[:200]
            r['client says'] = ' / '.join(x for x in open(f'/out/client-{v}-{k}.log', errors='replace').read().split('\n') if re.search(r'(?i)exception|error|disconnect', x))[-400:]
        try: os.killpg(cl.pid, signal.SIGKILL)
        except OSError: pass
        hold.kill(); time.sleep(4)
        with lock: rows.append(r); print(json.dumps(r), flush=True); json.dump(rows, open('/out/joins.json', 'w'), indent=1)


L = [threading.Thread(target=lane, args=(i,)) for i in V]
for x in L: x.start()
for x in L: x.join()
with open('/out/result.md', 'w') as f:
    f.write('| client | joins | dropped within 20 s | never got in |\n|---|---|---|---|\n')
    for v in V.values(): q = [r for r in rows if r['client'] == v]; f.write(f'| {v} | {sum(r["joined"] for r in q)} | {sum(bool(r["dropped"]) for r in q)} ' + ', '.join(f'({r["dropped"]} after {r["after"]} s)' for r in q if r['dropped']) + f' | {sum(not r["joined"] for r in q)} |\n')
print(open('/out/result.md').read())
