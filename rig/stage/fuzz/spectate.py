# A spectator with its camera on a mob while another mob falls a long way next to it (12-22, issue 3093: the spectator
# loses its connection, and others with it). 26.4.1 clients and server, nothing here is anything but vanilla: /spectate
# sends the same camera packet as clicking a mob in spectator mode.
#   control: client 1 in survival, no camera, one pig falls about 370 blocks beside it
#   camera:  client 1 spectates a cow, the same pig falls. Three pigs at most, stops once client 1 is gone
# Once a second: who is still online, how long the server takes to answer rcon, and how busy its busiest Netty thread is
# (/proc). A Netty thread that is busy for 4 s in a row gets one thread dump, which says where it is.
#   python3 -I fuzz/spectate.py <label>      -> /out/spectate/<label>.json, stack-<label>-<phase>.txt
import json, os, re, subprocess, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fuzz
from drive import Rcon, SERVER_LOG

OUT = '/out/spectate'
A, B = 'AidanFuzz1', 'AidanFuzz2'
TICK = os.sysconf('SC_CLK_TCK')


def server_pid():
    for d in filter(str.isdigit, os.listdir('/proc')):
        try:
            if b'paper.jar' in open(f'/proc/{d}/cmdline', 'rb').read() and open(f'/proc/{d}/comm').read().strip() == 'java':
                return int(d)
        except OSError:
            pass
    raise SystemExit('no server process')


def netty(pid):
    """cpu seconds so far per Netty thread"""
    out = {}
    for t in os.listdir(f'/proc/{pid}/task'):
        try:
            name = open(f'/proc/{pid}/task/{t}/comm').read().strip()
            if 'etty' in name:
                f = open(f'/proc/{pid}/task/{t}/stat').read().rsplit(')', 1)[1].split()
                out[int(t)] = (int(f[11]) + int(f[12])) / TICK
        except OSError:
            pass
    return out


def ask(cmd):
    t = time.time()
    try:
        return Rcon()(cmd), round(time.time() - t, 2)
    except OSError as e:
        return f'rcon: {e}', round(time.time() - t, 2)


def watch(label, phase, pid, seconds, stop_when_gone):
    rows, hot, dumped, last, t0, tl = [], 0, False, netty(pid), time.time(), time.time()
    while time.time() - t0 < seconds:
        time.sleep(1)
        who, took = ask('list')
        now, tn = netty(pid), time.time()
        busy = max([(now[t] - last.get(t, 0)) / (tn - tl) for t in now] or [0])
        last, tl = now, tn
        row = {'t': round(tn - t0, 1), 'a': A in who, 'b': B in who, 'rcon': took, 'netty': round(busy, 2)}
        rows.append(row)
        hot = hot + 1 if busy > 0.9 else 0
        if hot == 4 and not dumped:
            dumped = True
            dump = subprocess.run(['/opt/jdk/bin/jcmd', str(pid), 'Thread.print'], capture_output=True, text=True).stdout
            with open(f'{OUT}/stack-{label}-{phase}.txt', 'w') as f:
                f.write('\n\n'.join(b for b in dump.split('\n\n') if 'etty' in b.split('\n')[0]))
        if stop_when_gone and not row['a'] and not row['b']:
            break
        if stop_when_gone and not row['a'] and rows[-1]['t'] - next(r['t'] for r in rows if not r['a']) > 20:
            break       # 20 s more after the spectator is gone, to see whether the other one goes too
    gone = {k: next((r['t'] for r in rows if not r[k]), None) for k in 'ab'}
    return {'phase': phase, 'spectator_gone_at': gone['a'], 'other_gone_at': gone['b'], 'watched': rows[-1]['t'],
            'netty_max': max(r['netty'] for r in rows), 'netty_busy_seconds': sum(1 for r in rows if r['netty'] > 0.9),
            'rcon_max': max(r['rcon'] for r in rows), 'rows': rows}


def main():
    label = sys.argv[1]
    os.makedirs(OUT, exist_ok=True)
    pid = server_pid()
    ox, oz = fuzz.origin(1)
    y = fuzz.FLOOR_Y + 1
    pig = f'summon minecraft:pig {ox + 3.5} 318 {oz + 0.5} {{Tags:["fall"]}}'
    say = {}
    for cmd in (f'fill {ox - 8} {y} {oz - 8} {ox + 8} {y + 6} {oz + 8} minecraft:air', f'gamemode survival {A}', f'gamemode survival {B}',
                f'tp {A} {ox + 0.5} {y} {oz + 0.5} 0 0', f'tp {B} {ox - 5.5} {y} {oz + 0.5} -90 0',
                f'summon minecraft:cow {ox + 0.5} {y} {oz + 5.5} {{NoAI:1b,Silent:1b,Tags:["cam"]}}'):
        say[cmd] = ask(cmd)[0].strip()[:120]
    time.sleep(6)
    phases = []
    say['control pig'] = ask(pig)[0].strip()[:120]
    phases.append(watch(label, 'control', pid, 40, False))
    ask('kill @e[tag=fall]')
    say['gamemode'] = ask(f'gamemode spectator {A}')[0].strip()[:120]
    time.sleep(2)
    say['spectate'] = ask(f'spectate @e[tag=cam,limit=1] {A}')[0].strip()[:120]
    time.sleep(4)
    for n in (1, 2, 3):
        say[f'camera pig {n}'] = ask(pig)[0].strip()[:120]
        p = watch(label, f'camera{n}', pid, 60, True)
        phases.append(p)
        if p['spectator_gone_at'] is not None:
            break
    log = open(SERVER_LOG, encoding='utf-8', errors='replace').read()
    lost = [re.sub(r'\x1b\[[0-9;]*m', '', l)[:220] for l in log.splitlines()
            if re.search(r'lost connection|Disconnecting|timed out|left the game', l, re.I)]
    grim = re.findall(r'(?:GrimAC|grimac)[^\n]{0,20}?(2\.3\.\d+-[0-9a-f]+)', log)
    json.dump({'label': label, 'grim': grim[:1], 'say': say, 'phases': phases, 'lost': lost[-8:]},
              open(f'{OUT}/{label}.json', 'w'), indent=1)
    print(f"{label} grim {grim[:1]}: " + '; '.join(
        f"{p['phase']} spectator {'in' if p['spectator_gone_at'] is None else 'GONE at %ss' % p['spectator_gone_at']}, other "
        f"{'in' if p['other_gone_at'] is None else 'GONE at %ss' % p['other_gone_at']}, netty max {p['netty_max']}, busy {p['netty_busy_seconds']}s"
        for p in phases))
    for l in lost[-4:]:
        print('  ', l)


if __name__ == '__main__':
    main()
