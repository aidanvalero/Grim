# Reads the ROCKET_TRACE files fuzz/rocket.py recorded and answers, per client version, from the client's own ticks:
#   1. does a rocket attached to the player tick before or after the player in a client tick
#   2. does that ever change while a rocket is alive
#   3. between two player ticks, how many times does each rocket tick (vanilla's boost runs once per rocket tick)
#   4. is every boost exactly the vanilla step, new velocity = 0.5 x old + 0.85 x look, with the look of that moment
# Trace lines (KeyDriver.rocketLine): T = top of a client tick, P = top of the player's tick, R = top of a rocket's tick,
# each with the player's velocity as that moment found it. So the velocity on the line after an R is what that rocket's
# tick left behind.
#   python3 rig/rocket_report.py <dir with rocket/*.txt and rocket/rocket-*.json> [more dirs]   -> markdown on stdout
import collections, glob, json, math, os, struct, sys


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
        if len(p) < 3 or p[0] not in 'TPR' or 'dm=' not in line:
            continue
        ev = {'kind': p[0], 'tick': int(p[1])}
        for tok in p[2:]:
            if '=' in tok:
                k, v = tok.split('=', 1)
                ev[k] = v
        ev['dm'] = [float(x) for x in ev['dm'].split(',')]
        events.append(ev)
    return events


def analyse(events):
    ours = {e['id'] for e in events if e['kind'] == 'R' and e.get('mine') == '1'}
    out = {'rockets': len(ours), 'ticks': 0, 'after': 0, 'before': 0, 'alone': 0, 'changed': 0,
           'gaps': collections.Counter(), 'boosts': 0, 'resid': [], 'noglide': 0, 'noglide_moved': 0, 'first_before': 0}
    per_rocket = collections.defaultdict(list)
    for i, e in enumerate(events):
        if e['kind'] != 'R' or e['id'] not in ours:
            continue
        out['ticks'] += 1
        # where the player's tick sits in this same client tick
        seen_p = any(x['kind'] == 'P' for x in tick_slice(events, i, -1))
        later_p = any(x['kind'] == 'P' for x in tick_slice(events, i, +1))
        order = 'after' if seen_p else 'before' if later_p else 'alone'
        out[order] += 1
        per_rocket[e['id']].append(order)
        if i + 1 >= len(events):
            continue
        v, w = e['dm'], events[i + 1]['dm']
        if e.get('gliding') == '1':
            out['boosts'] += 1
            best = min(max(abs(w[a] - (0.5 * v[a] + 0.85 * look[a])) for a in range(3))
                       for look in look_variants(float(e['yaw']), float(e['pitch'])))
            out['resid'].append(best)
        else:
            out['noglide'] += 1
            out['noglide_moved'] += any(abs(w[a] - v[a]) > 1e-12 for a in range(3))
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
    return out


def tick_slice(events, i, step):
    """The other P and R lines of the client tick events[i] is in, walking back (step -1) or forward (+1) to its T."""
    j = i + step
    while 0 <= j < len(events) and events[j]['kind'] != 'T':
        yield events[j]
        j += step


def main():
    by_version = collections.defaultdict(lambda: {'flights': 0, 'rockets': 0, 'ticks': 0, 'after': 0, 'before': 0, 'alone': 0,
                                                  'changed': 0, 'gaps': collections.Counter(), 'boosts': 0, 'resid': [],
                                                  'noglide': 0, 'noglide_moved': 0, 'first_before': 0, 'empty': 0})
    flags = collections.defaultdict(collections.Counter)
    flown = collections.Counter()
    for d in sys.argv[1:]:
        for path in sorted(glob.glob(os.path.join(d, '**', '*.txt'), recursive=True)):
            name = os.path.basename(path)
            if '-c' not in name or os.path.basename(os.path.dirname(path)) != 'rocket':
                continue
            version = name.split('-c')[0]
            a = analyse(parse(path))
            s = by_version[version]
            s['flights'] += 1
            s['empty'] += a['rockets'] == 0
            for k in ('rockets', 'ticks', 'after', 'before', 'alone', 'changed', 'boosts', 'noglide', 'noglide_moved', 'first_before'):
                s[k] += a[k]
            s['gaps'].update(a['gaps'])
            s['resid'] += a['resid']
        for path in glob.glob(os.path.join(d, '**', 'rocket-*.json'), recursive=True):
            for r in json.load(open(path))['flights']:
                flown[r['version']] += 1
                for check, _ in r['flags']:
                    flags[r['version']][check] += 1
    print('### Rocket flights on real vanilla clients, read from the client\'s own ticks\n')
    print('| client | flights | rockets | rocket ticks | after the player | before the player | rockets whose order changed '
          '| rocket ticks between two player ticks | boosts checked | worst miss vs one vanilla step |')
    print('|---|---|---|---|---|---|---|---|---|---|')
    for v in sorted(by_version, key=lambda x: [int(n) for n in x.split('.')]):
        s = by_version[v]
        ordered = s['after'] + s['before']
        pct = lambda n: f'{n} ({100 * n / ordered:.1f}%)' if ordered else str(n)
        gaps = ', '.join(f'{k}: {n}' for k, n in sorted(s['gaps'].items())) or '-'
        worst = f'{max(s["resid"]):.2e}' if s['resid'] else '-'
        print(f'| {v} | {s["flights"]} | {s["rockets"]} | {s["ticks"]} | {pct(s["after"])} | {pct(s["before"])} | {s["changed"]} '
              f'| {gaps} | {s["boosts"]} | {worst} |')
    print()
    for v in sorted(by_version, key=lambda x: [int(n) for n in x.split('.')]):
        s = by_version[v]
        r = sorted(s['resid'])
        notes = [f'{s["first_before"]} of {s["rockets"]} rockets started out ticking before the player']
        if r:
            notes.append(f'boost miss median {r[len(r) // 2]:.2e}, 99th percentile {r[int(len(r) * 0.99)]:.2e}')
        notes.append(f'{s["noglide"]} rocket ticks with the player not gliding, {s["noglide_moved"]} of them changed the velocity')
        notes.append(f'{s["alone"]} rocket ticks in a client tick with no player tick')
        if s['empty']:
            notes.append(f'{s["empty"]} flights recorded no rocket attached to the player')
        f = {k: n for k, n in flags[v].items()}
        notes.append(f'Grim on the server: {flown[v]} flights, flags {f if f else "none"}')
        print(f'- **{v}**: ' + '; '.join(notes))
    json.dump({v: {**{k: (dict(x) if isinstance(x, collections.Counter) else x) for k, x in s.items() if k != 'resid'},
                   'worst': max(s['resid']) if s['resid'] else None, 'flags': dict(flags[v])} for v, s in by_version.items()},
              open('rocket-report.json', 'w'), indent=1)


if __name__ == '__main__':
    main()
