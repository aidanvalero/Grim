# 12-04: one turn of a visit (visit.sh). Turn 0 waits for the client to be in and takes a screenshot. Every other turn
# reads /out/cmd-<k>.txt, runs it and takes a screenshot:
#   "<tick> <action> <arg>"   a key driver line (KeyDriver.java: look, down, up, press, lclick), lines in a row are one schedule
#   "sleep <seconds>", "xdo <xdotool arguments>", "say <chat line>", "shot <name>" (one more screenshot), "quit"
# The screenshot is Xvfb's own frame buffer file turned into a PNG here, so the image has nothing but python in it
import os
import shlex
import struct
import subprocess
import sys
import time
import zlib

OUT, COB, LOG = '/out', '/rig/cobweb', '/rig/mc-visit/logs/latest.log'
k = sys.argv[1]
env = dict(os.environ, DISPLAY=':99', JDWP_PORT='5006', NO_OFFHAND='1')
log = open(f'{OUT}/turn-{k}.log', 'w')


def say(*a):
    print(*a, file=log, flush=True)


def shot(name):
    raw = open('/tmp/fb/Xvfb_screen0', 'rb').read()
    h = struct.unpack('>20I', raw[:80])
    size, w, hgt, order, bpl, red, ncol = h[0], h[4], h[5], h[7], h[12], h[14], h[19]
    off = size + ncol * 12
    bgr = (order == 0) == (red == 0xff0000)
    rows = []
    for y in range(hgt):
        r = raw[off + y * bpl: off + y * bpl + w * 4]
        o = bytearray(w * 3)
        if bgr:
            o[0::3], o[1::3], o[2::3] = r[2::4], r[1::4], r[0::4]
        else:
            o[0::3], o[1::3], o[2::3] = r[1::4], r[2::4], r[3::4]
        rows.append(b'\x00' + bytes(o))

    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))

    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, hgt, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(b''.join(rows), 6)) + chunk(b'IEND', b''))
    open(f'{OUT}/{name}.png', 'wb').write(png)


def xdo(args):
    try:
        p = subprocess.run(['xdotool'] + shlex.split(args), env=env, capture_output=True, text=True, timeout=30)
        if p.returncode or p.stderr.strip():
            say('xdo', args, '->', p.returncode, p.stderr.strip()[-200:])
    except Exception as e:
        say('xdo', args, '->', repr(e))


def drive(lines, n=[0]):
    if not lines:
        return
    last = max(int(x.split()[0]) for x in lines)
    path = f'{OUT}/sched-{k}-{n[0]}.txt'
    n[0] += 1
    open(path, 'w').write('\n'.join(lines + [f'{last + 2} end']) + '\n')
    try:
        p = subprocess.run(['/opt/jdk/bin/java', '-cp', COB, 'KeyDriver', path, f'{COB}/names-1.8.9.properties'], env=env,
                           capture_output=True, text=True, timeout=last / 20 + 90)
        say('driver exit', p.returncode, '|', (p.stdout + p.stderr).strip().replace('\n', ' / ')[-400:])
    except subprocess.TimeoutExpired:
        say('driver timed out')


def chat_tail(n=14):
    try:
        lines = [x.rstrip() for x in open(LOG, encoding='utf-8', errors='replace')]
    except OSError:
        return say('no client log yet')
    say(f'-- client log, last {n} lines of {len(lines)}')
    for x in lines[-n:]:
        say('  ', x[:300])


if k == '0':
    seen = ''
    for i in range(150):
        try:
            seen = open(LOG, encoding='utf-8', errors='replace').read()
        except OSError:
            seen = ''
        if 'Connecting to' in seen:
            break
        time.sleep(1)
    say('waited', i, 's for the connect line, found:', 'Connecting to' in seen)
    time.sleep(25)
    xdo('mousemove 427 240')
    shot('shot-0')
    chat_tail(40)
    try:
        say('-- apt:', open(f'{OUT}/apt.log').read().strip()[-200:])
    except OSError:
        pass
    sys.exit(0)

sched = []
for line in open(f'{OUT}/cmd-{k}.txt', encoding='utf-8').read().splitlines():
    line = line.strip()
    if not line or line.startswith('#'):
        continue
    if line[0].isdigit():
        sched.append(line)
        continue
    drive(sched)
    sched = []
    op, _, arg = line.partition(' ')
    if op == 'sleep':
        time.sleep(min(float(arg), 60))
    elif op == 'xdo':
        xdo(arg)
    elif op == 'say':
        xdo('key t')
        time.sleep(0.5)
        xdo('type --delay 40 ' + shlex.quote(arg))
        time.sleep(0.3)
        xdo('key Return')
    elif op == 'shot':
        shot(f'shot-{k}-{arg or "x"}')
    elif op == 'quit':
        break
    else:
        say('unknown line:', line)
drive(sched)
time.sleep(0.7)
shot(f'shot-{k}')
chat_tail()
