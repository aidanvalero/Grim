#!/usr/bin/env python3
# Login probe: a status ping for the protocol number, then logins with offline names. Prints how long the server
# takes to send login success, and which configuration packets follow it.
import hashlib, json, socket, struct, sys, time, zlib


def varint(n):
    n &= 0xFFFFFFFF
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def read_varint(buf, i):
    n = shift = 0
    while True:
        b = buf[i]
        i += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, i
        shift += 7
        if shift > 35:
            raise ValueError('varint too long')


def mcstr(s):
    b = s.encode()
    return varint(len(b)) + b


class Conn:
    def __init__(self, host, port, timeout):
        self.s = socket.create_connection((host, port), timeout=timeout)
        self.buf = b''
        self.threshold = -1

    def _fill(self, n):
        while len(self.buf) < n:
            chunk = self.s.recv(65536)
            if not chunk:
                raise EOFError('server closed the connection')
            self.buf += chunk

    def recv(self):
        i = 0
        while True:
            self._fill(i + 1)
            if not self.buf[i] & 0x80:
                break
            i += 1
        length, start = read_varint(self.buf, 0)
        self._fill(start + length)
        data, self.buf = self.buf[start:start + length], self.buf[start + length:]
        if self.threshold >= 0:
            dlen, j = read_varint(data, 0)
            try:
                data = zlib.decompress(data[j:]) if dlen else data[j:]
            except zlib.error as e:
                raise ValueError('bad compressed packet (%s), first bytes %s' % (e, data[:24].hex()))
        pid, j = read_varint(data, 0)
        return pid, data[j:]

    def send(self, pid, payload=b''):
        body = varint(pid) + payload
        if self.threshold >= 0:
            body = (varint(len(body)) + zlib.compress(body)) if len(body) >= self.threshold else (varint(0) + body)
        self.s.sendall(varint(len(body)) + body)


def handshake(c, proto, host, port, state):
    c.send(0x00, varint(proto) + mcstr(host) + struct.pack('>H', port) + varint(state))


def status(host, port):
    c = Conn(host, port, 15)
    handshake(c, -1, host, port, 1)
    c.send(0x00)
    _, data = c.recv()
    n, i = read_varint(data, 0)
    js = json.loads(data[i:i + n].decode())
    c.s.close()
    return js['version']['protocol'], js['version'].get('name')


def offline_uuid(name):
    h = bytearray(hashlib.md5(('OfflinePlayer:' + name).encode()).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return bytes(h)


def login(host, port, proto, name, wait=40):
    c = Conn(host, port, wait)
    t0 = time.time()
    ev = []

    def log(msg):
        ev.append('%6.2fs %s' % (time.time() - t0, msg))

    handshake(c, proto, host, port, 2)
    c.send(0x00, mcstr(name) + offline_uuid(name))
    result = 'no login success'
    try:
        while True:
            pid, data = c.recv()
            if pid == 0x03:
                c.threshold = read_varint(data, 0)[0]
                log('set compression %d' % c.threshold)
            elif pid == 0x04:
                mid, i = read_varint(data, 0)
                n, j = read_varint(data, i)
                log('login plugin request ' + data[j:j + n].decode(errors='replace'))
                c.send(0x02, varint(mid) + b'\x00')
            elif pid == 0x05:
                n, j = read_varint(data, 0)
                key = data[j:j + n].decode(errors='replace')
                log('cookie request ' + key)
                c.send(0x04, mcstr(key) + b'\x00')
            elif pid == 0x02:
                log('LOGIN SUCCESS')
                result = 'login success'
                c.send(0x03)
                break
            elif pid == 0x00:
                log('DISCONNECT ' + data[:300].decode(errors='replace'))
                return 'disconnected in login', ev
            elif pid == 0x01:
                log('encryption request, online mode')
                return 'online mode', ev
            else:
                log('login packet 0x%02x, %d bytes' % (pid, len(data)))
        c.s.settimeout(3)
        end, ids = time.time() + 8, []
        while time.time() < end:
            try:
                pid, _ = c.recv()
                ids.append('0x%02x' % pid)
            except socket.timeout:
                break
        log('configuration packets: ' + ' '.join(ids[:40]))
    except socket.timeout:
        log('TIMEOUT, nothing more from the server')
        if result == 'no login success':
            result = 'hung in login'
    except EOFError as e:
        log('closed: %s' % e)
    except Exception as e:
        log('PROBE ERROR %s: %s' % (type(e).__name__, e))
        result = 'probe error'
    finally:
        try:
            c.s.close()
        except Exception:
            pass
    return result, ev


if __name__ == '__main__':
    host, port, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    sproto, vname = status(host, port)
    print('server', vname, 'protocol', sproto, flush=True)
    for proto in [int(x) for x in sys.argv[4:]] or [sproto]:
        for k in range(count):
            name = 'P%dn%d' % (proto, k + 1)
            try:
                res, ev = login(host, port, proto, name)
            except Exception as e:
                res, ev = 'probe error', ['%s: %s' % (type(e).__name__, e)]
            print('== protocol', proto, name, '->', res, flush=True)
            for e in ev:
                print('   ', e, flush=True)
            time.sleep(2)
