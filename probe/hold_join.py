# Holds an old client's login until it has finished loading (11-07). Clients before 1.20 start connecting from --server
# while their resources are still loading. On a CI runner with software GL the join gets there first, and the first
# block level event kills them (1.14.4: TerrainParticle -> BlockModelShaper NPE, 1.18.1: ModelManager.modelGroups is
# null). On the PC the GPU loads in a second and the join comes after. This takes the client's connection, keeps it in
# the login phase with a login plugin request every 4 s (the client answers "not understood", which also keeps its 30 s
# read timeout from firing), and once the client's log shows the mob effect atlas, the last atlas a reload builds and
# after the block models, it waits 3 s more and hands the connection to the real server.
#   python3 -I hold_join.py <listen port> <server port> <client latest.log> [max hold seconds]
# HOLD_LAG_FILE=<path> (11-30): ping for this client. The file holds "<min ms> <max ms>", the one-way delay every chunk
# gets in each direction, picked evenly in that range (so the round trip is twice that). It is read again a few times a
# second, so a routine can change the ping between rounds. Chunks never overtake each other. No file, or 0 0: no delay
# A third number (12-27), "<min ms> <max ms> <spread ms>", makes it like a real connection: the delay stays the same for a second or so and
# then moves on, and every chunk only gets <spread> ms on top on average. Without it two packets sent right after each other can arrive up to
# max - min apart, that's a stress test for everything that counts on them coming together, not a rate anyone would see
import os, queue, random, re, socket, sys, threading, time

LISTEN, SERVER, LOG = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
MAX_HOLD = float(sys.argv[4]) if len(sys.argv) > 4 else 240
READY = re.compile(r'Created: .*mob_effect')
CHANNEL = b'rig:hold'


def varint(n):
    out = b''
    while True:
        b, n = n & 0x7F, n >> 7
        out += bytes([b | (0x80 if n else 0)])
        if not n:
            return out


def read_exact(sock, n):
    data = b''
    while len(data) < n:
        chunk = sock.recv(n - len(data))
        if not chunk:
            raise ConnectionError('client closed')
        data += chunk
    return data


def read_packet(sock):
    """one length-prefixed packet, returned as the raw bytes it came in as"""
    raw, n, shift = b'', 0, 0
    while True:
        b = read_exact(sock, 1)
        raw += b
        n |= (b[0] & 0x7F) << shift
        shift += 7
        if not b[0] & 0x80:
            return raw + read_exact(sock, n)


def loaded():
    try:
        return bool(READY.search(open(LOG, encoding='utf-8', errors='replace').read()))
    except OSError:
        return False


LAG_FILE = os.environ.get('HOLD_LAG_FILE')
lag_range, lag_read, lag_spread = (0.0, 0.0), 0.0, None


def lag(state):
    global lag_range, lag_read, lag_spread
    now = time.monotonic()
    if now - lag_read > 0.2:
        lag_read = now
        try:
            v = [float(x) for x in open(LAG_FILE).read().split()[:3]]
            lag_range, lag_spread = (v[0], v[1]), v[2] if len(v) > 2 else None
        except (OSError, ValueError, IndexError):
            lag_range, lag_spread = (0.0, 0.0), None
    if lag_spread is None:
        return random.uniform(*lag_range) / 1000
    if now >= state.get('until', 0):
        state['base'], state['until'] = random.uniform(*lag_range), now + random.uniform(0.5, 2)
    return (state['base'] + (random.expovariate(1 / lag_spread) if lag_spread else 0)) / 1000


def lagged_pipe(src, dst):
    chunks = queue.Queue()

    def read():
        due, state = 0.0, {}
        try:
            while True:
                b = src.recv(65536)
                if not b:
                    break
                due = max(time.monotonic() + lag(state), due)  # in order, whatever the delay does
                chunks.put((due, b))
        except OSError:
            pass
        chunks.put(None)

    threading.Thread(target=read, daemon=True).start()
    try:
        while True:
            item = chunks.get()
            if item is None:
                break
            wait = item[0] - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            dst.sendall(item[1])
    except OSError:
        pass
    for s in (src, dst):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


def pipe(src, dst):
    try:
        while True:
            b = src.recv(65536)
            if not b:
                break
            dst.sendall(b)
    except OSError:
        pass
    for s in (src, dst):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


srv = socket.socket()
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind(('127.0.0.1', LISTEN))
srv.listen(1)
print(f'listening on {LISTEN} for {LOG}', flush=True)
client, _ = srv.accept()
t0 = time.time()
first = read_packet(client) + read_packet(client)       # handshake and login start, sent on as they came
requests, ready_at, why = 0, None, 'max hold'
client.settimeout(0.5)
while time.time() - t0 < MAX_HOLD:
    if ready_at is None and loaded():
        ready_at = time.time()
    if ready_at is not None and time.time() - ready_at >= 3:
        why = 'loaded'
        break
    # login plugin request, packet 0x04 in the login state from 1.13 through 1.20.1
    requests += 1
    body = varint(0x04) + varint(requests) + varint(len(CHANNEL)) + CHANNEL
    client.sendall(varint(len(body)) + body)
    until = time.time() + 4
    while time.time() < until:                           # the answers are only for us, drop them
        try:
            if not client.recv(4096):
                sys.exit(f'client left after {time.time() - t0:.1f}s')
        except socket.timeout:
            pass
client.settimeout(1.5)                                   # an answer still on its way mustn't reach the server
try:
    while client.recv(4096):
        pass
except socket.timeout:
    pass
server = socket.create_connection(('127.0.0.1', SERVER))
server.sendall(first)
client.settimeout(None)
print(f'released after {time.time() - t0:.1f}s ({why}), {requests} plugin requests', flush=True)
relay = pipe
if LAG_FILE:
    for s in (client, server):
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    relay = lagged_pipe
    print(f'ping from {LAG_FILE}', flush=True)
threading.Thread(target=relay, args=(client, server), daemon=True).start()
relay(server, client)
