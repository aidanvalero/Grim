# Reads the ROCKET_TRACE files fuzz/rocket.py recorded and answers, per client version, from the client's own ticks:
#   1. does a rocket attached to the player tick before or after the player in a client tick
#   2. does that ever change while a rocket is alive
#   3. between two player ticks, how many times does each rocket tick (vanilla's boost runs once per rocket tick)
#   4. what did each rocket tick do to the player's velocity: exactly the vanilla step (0.5 x old + 0.85 x look, with the
#      look of that moment), nothing (not gliding), or something else
# and two checks on the recording itself: how fast the client really ticked, and how often the server moved the player
# back mid flight. A client that ticks too slowly gets its packets late, and the first run (11-29) showed what that does.
# Trace lines (KeyDriver.RocketTrace): T = top of a client tick, P = top of the player's tick, R = top of a rocket's tick,
# each with the player's velocity as that moment found it. So the velocity on the line after an R is what that rocket's
# tick left behind.
# A debug build of Grim may print "FW <player> off=<offset> n=<fireworks> glide=.. sim=.. uncertain=<extra starts> checked=.."
# for every tick with a firework around: its own prediction error on that tick. Those get a table too (console.log).
#   python3 rig/rocket_report.py <dir with rocket/*.txt and rocket/rocket-*.json> [more dirs]   -> markdown on stdout
import collections, glob, json, math, os, re, struct, sys


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


SIN = [f32(math.sin(i * math.pi * 2.0 / 65536.0)) for i in range(65536)]
RAD = f32(math.pi / 180.0)


def look_variants(yaw, pitch):
    """Entity.calculateViewVector(pitch, yaw) with each sine vanilla has used: the float table index (to 1.21.x), the
    double one (26.x), and plain trig as a fallback. The report takes the closest, and says how close."""
    f, g = f32(pitch * RAD), f32(-yaw * RAD)
    out = []
    for kind in ('float', 'double', 'trig'):
        if kind == 'float':
            s = lambda x: SIN[int(f32(x * f32(10430.378))) & 65535]
            c = lambda x: SIN[int(f32(f32(x * f32(10430.378)) + 16384.0)) & 65535]
        elif kind == 'double':
            s = lambda x: SIN[int(x * 10430.378350470453) & 65535]
            c = lambda x: SIN[int(x * 10430.378350470453 + 16384.0) & 65535]
        else:
            s, c = math.sin, math.cos
        h, i, j, k = c(g), s(g), c(f), s(f)
        out.append((f32(i * j), -k, f32(h * j)))
    return out


def parse(path):
    events = []
    for line in open(path, encoding='utf-8', errors='replace'):
        p = line.split()
        if len(p) < 3 or p[0] not in ('T', 'P', 'R') or 'dm=' not in line:
            continue
        ev = {'kind': p[0], 'tick': int(p[1])}
        if p[0] == 'T':
            ev['st'] = int(p[2])                        # the schedule tick, which stands still during a sync
        for tok in p[2:]:
            if '=' in tok:
                k, v = tok.split('=', 1)
                ev[k] = v
        ev['dm'] = [float(x) for x in ev['dm'].split(',')]
        if 'pos' in ev:
            ev['pos'] = [float(x) for x in ev['pos'].split(',')]
        events.append(ev)
    return events


def tick_slice(events, i, step):
    """The other P and R lines of the client tick events[i] is in, walking back (step -1) or forward (+1) to its T."""
    j = i + step
    while 0 <= j < len(events) and events[j]['kind'] != 'T':
        yield events[j]
        j += step


def blank():
    return {'flights': 0, 'rockets': 0, 'ticks': 0, 'after': 0, 'before': 0, 'alone': 0, 'changed': 0, 'first_before': 0,
            'gaps': collections.Counter(), 'did': collections.Counter(), 'miss': [], 'empty': 0, 'gaps_ms': [],
            'moved_back': 0, 'glide_ticks': 0}


def analyse(events, cutoff=None):
    # nothing after the flight's end marker counts: the next thing in the schedule is the teleport home
    if cutoff is not None:
        stop = next((i for i, e in enumerate(events) if e['kind'] == 'T' and e['st'] > cutoff), len(events))
        events = events[:stop]
    ours = {e['id'] for e in events if e['kind'] == 'R' and e.get('mine') == '1'}
    out = blank()
    out['rockets'] = len(ours)
    per_rocket = collections.defaultdict(list)
    for i, e in enumerate(events):
        if e['kind'] != 'R' or e['id'] not in ours:
            continue
        out['ticks'] += 1
        seen_p = any(x['kind'] == 'P' for x in tick_slice(events, i, -1))
        later_p = any(x['kind'] == 'P' for x in tick_slice(events, i, +1))
        order = 'after' if seen_p else 'before' if later_p else 'alone'
        out[order] += 1
        per_rocket[e['id']].append(order)
        if i + 1 >= len(events):
            continue
        v, w = e['dm'], events[i + 1]['dm']
        step = min(max(abs(w[a] - (0.5 * v[a] + 0.85 * look[a])) for a in range(3))
                   for look in look_variants(float(e['yaw']), float(e['pitch'])))
        if step <= 1e-6:
            out['did']['step'] += 1
            out['miss'].append(step)
        elif max(abs(w[a] - v[a]) for a in range(3)) <= 1e-12:
            out['did']['nothing'] += 1
        else:
            out['did']['other'] += 1
    for rid, orders in per_rocket.items():
        kinds = [o for o in orders if o != 'alone']
        out['changed'] += len(set(kinds)) > 1
        out['first_before'] += bool(kinds) and kinds[0] == 'before'
        # this rocket's ticks between two player ticks, over its life
        seq = [x['kind'] for x in events if x['kind'] == 'P' or (x['kind'] == 'R' and x['id'] == rid)]
        first, last = seq.index('R'), len(seq) - 1 - seq[::-1].index('R')
        n, started = 0, False
        for k in seq[first:last + 1]:
            if k == 'P':
                if started:
                    out['gaps'][n] += 1
                n, started = 0, True
            else:
                n += 1
    # the recording itself: real time between client ticks, and moves that go against the velocity (a teleport back)
    ts = [e for e in events if e['kind'] == 'T' and 'pos' in e]
    for a, b in zip(ts, ts[1:]):
        if 'ms' in a and 'ms' in b:
            out['gaps_ms'].append(int(b['ms']) - int(a['ms']))
        speed2 = sum(x * x for x in a['dm'])
        if speed2 > 0.64:
            out['glide_ticks'] += 1
            moved = [b['pos'][i] - a['pos'][i] for i in range(3)]
            out['moved_back'] += sum(moved[i] * a['dm'][i] for i in range(3)) < 0.25 * speed2
    return out


def offsets(dirs):
    """Grim's own prediction offset on the ticks a gliding player had a firework, from a debug build's FW lines."""
    rows = []
    for d in dirs:
        path = os.path.join(d, 'console.log')
        if not os.path.exists(path):
            continue
        got = collections.defaultdict(list)
        for line in open(path, encoding='utf-8', errors='replace'):
            i = line.find('FW AidanFuzz')
            if i < 0:
                continue
            f = dict(x.split('=', 1) for x in re.sub(r'\x1b\[[0-9;]*m', '', line[i:]).split()[2:] if '=' in x)
            if f.get('glide') != 'true' or f.get('checked') != 'true':
                continue
            got[('boost simulated' if f.get('sim') == 'true' else 'box',
                 'one start' if f.get('uncertain') == '0' else 'extra starts offered')].append(float(f['off']))
        for (how, kind), v in sorted(got.items()):
            v.sort()
            rows.append(f'| {os.path.basename(os.path.normpath(d))} | {how} | {kind} | {len(v)} | {v[len(v) // 2]:.1e} '
                        f'| {v[int(len(v) * 0.99)]:.1e} | {v[-1]:.1e} | {sum(1 for x in v if x > 1e-3)} |')
    if rows:
        print('\n**Grim\'s own prediction offset on gliding ticks with a firework** (blocks; 0.001 is where Simulation starts counting)\n')
        print('| job | how | tick | ticks | median | 99th percentile | worst | over 0.001 |')
        print('|---|---|---|---|---|---|---|---|')
        print('\n'.join(rows))


def main():
    by_version = collections.defaultdict(blank)
    by_crowd = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0]))   # rockets, first before, changed
    flags, flown, meta = collections.defaultdict(collections.Counter), collections.Counter(), {}
    for d in sys.argv[1:]:
        for path in glob.glob(os.path.join(d, '**', 'rocket-*.json'), recursive=True):
            for r in json.load(open(path))['flights']:
                flown[r['version']] += 1
                meta[r.get('trace')] = r
                for check, _ in r['flags']:
                    flags[r['version']][check] += 1
    for d in sys.argv[1:]:
        for path in sorted(glob.glob(os.path.join(d, '**', '*.txt'), recursive=True)):
            name = os.path.basename(path)
            if '-c' not in name or os.path.basename(os.path.dirname(path)) != 'rocket':
                continue
            version = name.split('-c')[0]
            m = meta.get(name, {})
            a = analyse(parse(path), m['ticks'] - 6 if 'ticks' in m else None)
            if name.split('-')[2] == 'wall':               # a player pressed against the wall looks like one moved back
                a['moved_back'] = a['glide_ticks'] = 0
            s = by_version[version]
            s['flights'] += 1
            s['empty'] += a['rockets'] == 0
            for k in ('rockets', 'ticks', 'after', 'before', 'alone', 'changed', 'first_before', 'moved_back', 'glide_ticks'):
                s[k] += a[k]
            s['gaps'].update(a['gaps'])
            s['did'].update(a['did'])
            s['miss'] += a['miss']
            s['gaps_ms'] += a['gaps_ms']
            key = f'{m.get("crowd", "?")} stands' + (', 12 more mid flight' if m.get('mid') else '')
            c = by_crowd[version][key]
            c[0] += a['rockets']; c[1] += a['first_before']; c[2] += a['changed']
    order = sorted(by_version, key=lambda x: [int(n) for n in x.split('.')])
    print('### Rocket flights on real vanilla clients, read from the client\'s own ticks\n')
    print('| client | flights | rockets | rocket ticks | after the player | before the player | rockets whose order changed '
          '| rocket ticks between two player ticks | did exactly one vanilla step | did nothing | did something else |')
    print('|---|---|---|---|---|---|---|---|---|---|---|')
    for v in order:
        s = by_version[v]
        ordered = s['after'] + s['before']
        pct = lambda n: f'{n} ({100 * n / ordered:.1f}%)' if ordered else str(n)
        gaps = ', '.join(f'{k}: {n}' for k, n in sorted(s['gaps'].items())) or '-'
        print(f'| {v} | {s["flights"]} | {s["rockets"]} | {s["ticks"]} | {pct(s["after"])} | {pct(s["before"])} | {s["changed"]} '
              f'| {gaps} | {s["did"]["step"]} | {s["did"]["nothing"]} | {s["did"]["other"]} |')
    print('\n**The recording itself**\n')
    print('| client | ms between client ticks, median | 99th percentile | over 75 ms | fast ticks checked (wall flight left out) | moved back by the server | Grim flags |')
    print('|---|---|---|---|---|---|---|')
    for v in order:
        s = by_version[v]
        g = sorted(s['gaps_ms'])
        med, p99 = (g[len(g) // 2], g[int(len(g) * 0.99)]) if g else ('-', '-')
        slow = f'{sum(1 for x in g if x > 75)} of {len(g)}' if g else '-'
        f = ', '.join(f'{k} {n}' for k, n in sorted(flags[v].items())) or 'none'
        print(f'| {v} | {med} | {p99} | {slow} | {s["glide_ticks"]} | {s["moved_back"]} | {f} in {flown[v]} flights |')
    print()
    for v in order:
        s = by_version[v]
        notes = [f'{s["first_before"]} of {s["rockets"]} rockets started out ticking before the player']
        if s['miss']:
            notes.append(f'worst miss on a matched step {max(s["miss"]):.1e}')
        notes.append(f'{s["alone"]} rocket ticks in a client tick with no player tick')
        if s['empty']:
            notes.append(f'{s["empty"]} flights recorded no rocket attached to the player')
        print(f'- **{v}**: ' + '; '.join(notes))
        for key, (n, first, changed) in sorted(by_crowd[v].items(), key=lambda kv: (len(kv[0]), kv[0])):
            print(f'  - {key}: {n} rockets, {first} started before the player, {changed} changed order mid flight')
    offsets(sys.argv[1:])
    json.dump({v: {**{k: (dict(x) if isinstance(x, collections.Counter) else x) for k, x in s.items() if k not in ('miss', 'gaps_ms')},
                   'flags': dict(flags[v]), 'by_crowd': {k: list(x) for k, x in by_crowd[v].items()}}
               for v, s in by_version.items()}, open('rocket-report.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
