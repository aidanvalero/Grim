# 12-15, BriceFab's 3045: the whole server process stops for a while with players walking on it, then runs on. Every
# client walks back and forth the whole time; the server java is paused with SIGSTOP 5 s in. Alerts are counted from the
# console between the stop and 8 s after the last resume, per client and check
#   python3 -I fuzz/stall.py <label> <clients> [reps]
import collections, os, re, signal, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz

LABEL, N, REPS = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 3
PLANS = {'none': [], 'stop-2s': [2], 'stop-5s': [5], 'stop-16s': [16], 'stop-2s-twice': [2, 2]}
if N == 3: PLANS['connection-5s'] = ['relay']      # client 3 joins through fuzz/hold_join.py: pause that one, the server runs on
FLAG = re.compile(r'AidanFuzz(\d) failed (\S+)')
pid = lambda what: [int(p) for p in subprocess.run(['pgrep', '-f', what], capture_output=True, text=True).stdout.split() if int(p) != os.getpid()]
SERVER = [p for p in pid('paper.jar') if open(f'/proc/{p}/comm').read().strip() == 'java']
RELAY = [p for p in pid('hold_join.py') if 'python' in open(f'/proc/{p}/comm').read()]
print('server pid', SERVER, 'relay', RELAY, flush=True)
out = open('/out/stall.txt', 'w'); errors = 0; mark = 700000000


def say(s): print(s, file=out, flush=True); print(s, flush=True)


def drive(c, path, res):
    nm = os.environ.get(f'NAMES_{c}')
    r = subprocess.run([fuzz.JAVA, '-cp', fuzz.COBWEB, 'KeyDriver', path] + ([os.path.join(fuzz.COBWEB, nm)] if nm else []),
                       env=dict(os.environ, JDWP_PORT=str(5005 + c)), capture_output=True, text=True, timeout=180)
    res[c] = 'ok' if r.returncode == 0 else (r.stdout + r.stderr).strip()[-150:]


def counts(a, b):
    with open(fuzz.SERVER_LOG, encoding='utf-8', errors='replace') as f: f.seek(a); text = fuzz.ANSI.sub('', f.read(b - a))
    n = collections.defaultdict(collections.Counter)
    for c, check in FLAG.findall(text): n[int(c)][check] += 1
    return {c: dict(v) for c, v in sorted(n.items())}


size = lambda: os.path.getsize(fuzz.SERVER_LOG)
say(f'before the first round {counts(0, size())}')
for rep in range(REPS):
    for name, plan in PLANS.items():
        mark += 1; rc = fuzz.Rcon(); secs = sum(5 if d == 'relay' else d for d in plan) + len(plan)
        ticks = int((5 + secs + 10) * 20); ev = []
        for t in range(0, ticks - 30, 60): ev += [(t + 5, 'down', 'forward'), (t + 33, 'up', 'forward'), (t + 35, 'down', 'back'), (t + 63, 'up', 'back')]
        res, T = {}, []
        for c in range(1, N + 1):
            sc = {'build': [], 'effects': [], 'yaw': 0.0, 'ticks': ticks, 'events': ev, 'seed': mark}
            fuzz.build_world(rc, sc, c); path = os.path.join(fuzz.OUT, f'stall-c{c}.txt')
            with open(path, 'w') as f: f.write(fuzz.schedule(sc, c))
            T.append(threading.Thread(target=drive, args=(c, path, res)))
        rc.s.close(); [t.start() for t in T]; time.sleep(7); a = size(); took = []
        for d in plan:
            who = RELAY if d == 'relay' else SERVER; t0 = time.time()
            for p in who: os.kill(p, signal.SIGSTOP)
            time.sleep(5 if d == 'relay' else d)
            for p in who: os.kill(p, signal.SIGCONT)
            took.append(round(time.time() - t0, 1)); time.sleep(1)
        time.sleep(8); b = size(); [t.join() for t in T]
        bad = {c: r for c, r in res.items() if r != 'ok'}; errors += len(bad)
        say(f'{name} rep {rep} paused {took} alerts {counts(a, b)}' + (f' DRIVER {bad}' if bad else '')); time.sleep(2)
say(f'{LABEL} stall rounds done, driver errors {errors}')
