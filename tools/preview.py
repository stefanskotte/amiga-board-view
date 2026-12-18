"""Small drawings of each board for the start page (data/preview/<id>.json), made from the board's own exported data.

Only the outline, the top and bottom copper tracks and the pads go in: no pours and no silkscreen, so the Commodore
logos and copyright text some boards carry in copper or ink never show. Geometry is fitted to LONG pixels on the long
side (a tall board is turned a quarter, so it fills the landscape box) and rounded to integers. Tracks are joined into
polylines, duplicates dropped, and packed as text (pack). Hatched fills and copper lettering, which some boards store
as tracks, are left out too (hatched, loose).

One signal per board is traced on the start page (pick_trace): a reset line if the board has one, else its busiest
small signal. Its route is stored oriented away from the pad it starts at, each polyline led by its distance from
that pad, so the dashes can flow outwards from it."""
import json, math, os, re, sys
from collections import defaultdict, deque

LONG = 480
TOL = 0.75   # pixels a track may move when its polyline is simplified
RESET = re.compile(r'[_~\-/]*(RST|RESET)', re.I)
MAX_PADS = 40


def pick_trace(nets, pads_per_net, power):
    """The net to trace: among nets not in power, a reset (RST or RESET, after any of _ ~ - /) with the most pads;
    else the net with the most pads that has at most MAX_PADS. Needs two pads. Ties go to the lower index. None if none."""
    power = set(power or [])
    ok = [n for n in range(len(nets)) if n not in power and nets[n] and pads_per_net.get(n, 0) >= 2]
    best = lambda c: max(c, key=lambda n: (pads_per_net[n], -n)) if c else None
    r = best([n for n in ok if RESET.fullmatch(nets[n])])
    return r if r is not None else best([n for n in ok if pads_per_net[n] <= MAX_PADS])


def start_pad(parts, net):
    """The pad the trace starts at: on a chip (U or IC) before any other part, then the part with the most pads on the net,
    then the biggest part (the CPU before a small chip), the first such part; its first pad there."""
    import re
    best, key = None, None
    for p in parts:
        on = [q for q in p[3] if q[8] == net]
        if not on: continue
        k = (bool(re.match(r'(U|IC)\d', p[0])), len(on), len(p[3]))
        if key is None or k > key: best, key = (p, on), k
    return (best[0][0], best[1][0]) if best else None


class Fit:
    """Board coordinates (0.01 mm) to preview pixels: the box of the outline fitted to LONG on its long side."""
    def __init__(self, box, long=LONG):
        x0, y0, x1, y1 = box
        self.x0, self.y0, self.x1 = x0, y0, x1
        w, h = max(1, x1 - x0), max(1, y1 - y0)
        self.rot = h > w * 1.05
        self.s = long / max(w, h)
        self.w, self.h = (round(h * self.s), round(w * self.s)) if self.rot else (round(w * self.s), round(h * self.s))

    def __call__(self, x, y):
        if self.rot: return (round((y - self.y0) * self.s), round((self.x1 - x) * self.s))
        return (round((x - self.x0) * self.s), round((y - self.y0) * self.s))


def box_of(b):
    xs, ys = [], []
    for o in b['outline']: xs += o[0::2]; ys += o[1::2]
    if not xs:   # no outline: the copper's extent
        for p in b['parts']:
            for q in p[3]: xs.append(q[1]); ys.append(q[2])
        for t in b['tracks']:
            for L in (1, 2): xs += t[L][0::5] + t[L][2::5]; ys += t[L][1::5] + t[L][3::5]
    return min(xs), min(ys), max(xs), max(ys)


def chains(segs):
    """Join segments (pairs of integer points) into polylines, dropping zero-length and repeated segments,
    and leaving out middle points on a straight run."""
    edges = {tuple(sorted(s)) for s in segs if s[0] != s[1]}
    adj = defaultdict(list)
    for e in edges: adj[e[0]].append(e); adj[e[1]].append(e)
    used, out = set(), []
    def walk(u):
        line = [u]
        while True:
            e = next((e for e in adj[u] if e not in used), None)
            if e is None: return line
            used.add(e); u = e[1] if e[0] == u else e[0]; line.append(u)
    for u in sorted(adj, key=lambda n: (len(adj[n]) == 2, n)):   # ends and junctions first, then closed loops
        while any(e not in used for e in adj[u]): out.append(straighten(walk(u)))
    return out


def straighten(line):
    keep = [line[0]]
    for i in range(1, len(line) - 1):
        a, b, c = keep[-1], line[i], line[i + 1]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) == 0 and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0: continue
        keep.append(b)
    keep.append(line[-1])
    return keep


def simplify(line, tol):
    """Douglas-Peucker: drop points within tol pixels of the line between the points kept around them."""
    if tol <= 0 or len(line) < 3: return line
    keep, todo = {0, len(line) - 1}, [(0, len(line) - 1)]
    while todo:
        i, j = todo.pop(); (ax, ay), (bx, by) = line[i], line[j]; dx, dy = bx - ax, by - ay; n = math.hypot(dx, dy)
        far, k = -1.0, 0
        for m in range(i + 1, j):
            x, y = line[m]
            d = abs(dx * (ay - y) - dy * (ax - x)) / n if n else math.hypot(x - ax, y - ay)
            if d > far: far, k = d, m
        if far > tol: keep.add(k); todo += [(i, k), (k, j)]
    return [line[i] for i in sorted(keep)]


# Packed polylines: integers as text, five bits a character, low bits first, signs folded in (0, -1, 1, -2 ... as
# 0, 1, 2, 3 ...). A character from the first half of the alphabet ends a number, one from the second half carries on.
# Small steps (-16 to 15) take one character. web/src/preview.ts reads it back.
ABC = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'


def pack_int(n, out):
    z = 2 * n if n >= 0 else -2 * n - 1
    while z >= 32: out.append(ABC[32 + (z & 31)]); z >>= 5
    out.append(ABC[z])


def unpack(s):
    out, z, sh = [], 0, 0
    for ch in s:
        v = ABC.index(ch)
        if v >= 32: z |= (v - 32) << sh; sh += 5; continue
        z |= v << sh; out.append(-((z + 1) >> 1) if z & 1 else z >> 1); z = sh = 0
    return out


def pack(lines):
    """Polylines as one string: per line its number of points, its first point as a step from the last line's first
    point, then a step per point. Lines are sorted by where they start, so those steps stay small."""
    out, px, py = [], 0, 0
    for line in sorted(lines, key=lambda l: (l[0][1], l[0][0])):
        pack_int(len(line), out); pack_int(line[0][0] - px, out); pack_int(line[0][1] - py, out); px, py = line[0]
        for a, b in zip(line, line[1:]): pack_int(b[0] - a[0], out); pack_int(b[1] - a[1], out)
    return ''.join(out)


def unpack_lines(s):
    v, i, px, py, out = unpack(s), 0, 0, 0, []
    while i < len(v):
        n = v[i]; x, y = px + v[i + 1], py + v[i + 2]; i += 3; line = [(x, y)]; px, py = x, y
        for _ in range(n - 1): x += v[i]; y += v[i + 1]; i += 2; line.append((x, y))
        out.append(line)
    return out


def steps(line):
    """[x0, y0, dx1, dy1, ...]."""
    out = [line[0][0], line[0][1]]
    for a, b in zip(line, line[1:]): out += [b[0] - a[0], b[1] - a[1]]
    return out


def hatched(b):
    """Copper fill stored as tracks: some boards (Chris's) draw a pour as a grid of short lines, one width, on a net.
    A net's lines on one layer at one width are hatching when there are at least 150, nearly all (94%) level or upright,
    with at least a fifth each way. Routed tracks also run at 45 degrees and are never that many on one net and layer.
    Returns {(net, layer, width)}."""
    g = defaultdict(lambda: [0, 0, 0])
    for t in b['tracks']:
        for L in (1, 2, 3, 4):
            s = t[L]
            for i in range(0, len(s), 5):
                v = g[(t[0], L, s[i + 4])]; dx, dy = s[i + 2] - s[i], s[i + 3] - s[i + 1]
                v[0] += 1; v[1] += dy == 0 and dx != 0; v[2] += dx == 0 and dy != 0
    return {k for k, (n, h, u) in g.items() if n >= 150 and h + u >= .94 * n and min(h, u) >= .2 * n}


def loose(b, fill, size=1000):
    """Copper lettering and logos drawn as tracks (board titles, copyright lines, the Commodore logo): pieces of track,
    joined end to end on one layer, that touch no pad or via and fit in a box size across (0.01 mm, so 10 mm).
    Returns {(track index, layer, segment offset)}."""
    G = 200   # grid for finding pads near a point
    near = defaultdict(list)
    def add(x, y, r):
        for gx in range((x - r) // G, (x + r) // G + 1):
            for gy in range((y - r) // G, (y + r) // G + 1): near[(gx, gy)].append((x, y, r))
    for p in b['parts']:
        for q in p[3]: add(q[1], q[2], max(q[3], q[4]) // 2 + 5)
    for v in b['vias']: add(v[0], v[1], v[2] // 2 + 5)
    touches = lambda x, y: any(abs(x - a) <= r and abs(y - c) <= r for a, c, r in near.get((x // G, y // G), ()))
    drop = set()
    for L in (1, 2):
        up = {}
        def root(k):
            while up.setdefault(k, k) != k: up[k] = up[up[k]]; k = up[k]
            return k
        segs = []
        for ti, t in enumerate(b['tracks']):
            s = t[L]
            for i in range(0, len(s), 5):
                if (t[0], L, s[i + 4]) in fill: continue
                a, c = (round(s[i] / 5), round(s[i + 1] / 5)), (round(s[i + 2] / 5), round(s[i + 3] / 5))
                up[root(a)] = root(c); segs.append((ti, i, s[i:i + 4], a))
        box, hit = {}, set()
        for ti, i, (x1, y1, x2, y2), a in segs:
            r = root(a); o = box.get(r)
            box[r] = (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)) if o is None else (min(o[0], x1, x2), min(o[1], y1, y2), max(o[2], x1, x2), max(o[3], y1, y2))
            if r not in hit and (touches(x1, y1) or touches(x2, y2)): hit.add(r)
        for ti, i, _, a in segs:
            r = root(a); o = box[r]
            if r not in hit and o[2] - o[0] <= size and o[3] - o[1] <= size: drop.add((ti, L, i))
    return drop


def width_class(w, s):
    """Track widths in whole preview pixels; everything under 1.5 px is one class, drawn as a hairline."""
    return 1 if w * s < 1.5 else round(w * s)


def outward(segs, start):
    """The net's route as polylines leading away from start: per connected piece, a walk from its point nearest start.
    Each polyline is [distance from start along the route, x0, y0, dx1, dy1, ...]."""
    edges = {tuple(sorted(s)) for s in segs if s[0] != s[1]}
    adj = defaultdict(list)
    for e in edges: adj[e[0]].append(e); adj[e[1]].append(e)
    seen, used, out = set(), set(), []
    d2 = lambda p: (p[0] - start[0]) ** 2 + (p[1] - start[1]) ** 2
    for root in sorted(adj, key=lambda p: (d2(p), p)):
        if root in seen: continue
        dist = {root: math.sqrt(d2(root))}; seen.add(root); todo = deque([root])
        while todo:
            u = todo.popleft()
            while True:
                e = next((e for e in adj[u] if e not in used), None)
                if e is None: break
                line, v = [u], u
                while e is not None:
                    used.add(e); w = e[1] if e[0] == v else e[0]
                    dist.setdefault(w, dist[v] + math.dist(v, w)); line.append(w)
                    if w not in seen: seen.add(w); todo.append(w)
                    v = w; e = next((e for e in adj[v] if e not in used), None) if len(adj[v]) == 2 else None
                out.append([round(dist[u])] + steps(straighten(line)))
    return out


def make_preview(b, long=LONG):
    """A board's preview from its exported data (data/<id>.json)."""
    f = Fit(box_of(b), long)
    outline = []
    segs = [(f(o[i], o[i + 1]), f(o[i + 2], o[i + 3])) for o in b['outline'] for i in range(0, len(o) - 2, 2)]
    for line in chains(segs):
        if len(line) > 1: outline.append(steps(line))
    layers, fill = [], hatched(b)
    words = loose(b, fill)
    for L in (1, 2):   # top, bottom
        by = defaultdict(list)
        for ti, t in enumerate(b['tracks']):
            s = t[L]
            for i in range(0, len(s), 5):
                if (t[0], L, s[i + 4]) not in fill and (ti, L, i) not in words: by[width_class(s[i + 4], f.s)].append((f(s[i], s[i + 1]), f(s[i + 2], s[i + 3])))
        layers.append([[w, pack([simplify(c, TOL) for c in chains(by[w])])] for w in sorted(by)])
    pads = defaultdict(set); per_net = defaultdict(int)
    for p in b['parts']:
        for q in p[3]:
            w, h = q[3], q[4]
            if round(q[5]) % 180 == 90: w, h = h, w
            if f.rot: w, h = h, w
            pads[(q[7], max(1, round(w * f.s)), max(1, round(h * f.s)), q[6])].add(f(q[1], q[2]))
            if q[8] >= 0: per_net[q[8]] += 1
    pad_groups = [[L, w, h, r, pack([[p] for p in pads[(L, w, h, r)]])] for (L, w, h, r) in sorted(pads)]
    out = {'format': 1, 'id': b['id'], 'w': f.w, 'h': f.h, 'turned': f.rot, 'parts': len(b['parts']), 'nets': len(b['nets']),
           'outline': outline, 'top': layers[0], 'bottom': layers[1], 'pads': pad_groups}
    n = pick_trace(b['nets'], per_net, b.get('power'))
    if n is not None:
        ref, q = start_pad(b['parts'], n)
        st = f(q[1], q[2])
        route = [(f(t[L][i], t[L][i + 1]), f(t[L][i + 2], t[L][i + 3])) for t in b['tracks'] if t[0] == n for L in (1, 2, 3, 4) for i in range(0, len(t[L]), 5) if (n, L, t[L][i + 4]) not in fill]
        on = sorted({f(x[1], x[2]) for p in b['parts'] for x in p[3] if x[8] == n} - {st}, key=lambda p: (p[1], p[0]))
        out['trace'] = {'net': b['nets'][n], 'ref': ref, 'pin': q[0], 'word': 'pad' if b.get('pin_names') == 'file-order' else 'pin',
                        'more': per_net[n] - 1, 'start': list(st), 'pads': [c for p in on for c in p], 'route': outward(route, st)}
    return out


def write_previews(data):
    """data/preview/<id>.json for every board in data/index.json. Returns {id: bytes}."""
    index = json.load(open(os.path.join(data, 'index.json'), encoding='utf8'))
    os.makedirs(os.path.join(data, 'preview'), exist_ok=True); sizes = {}
    for m in index:
        b = json.load(open(os.path.join(data, m['id'] + '.json'), encoding='utf8'))
        s = json.dumps(make_preview(b), separators=(',', ':'), ensure_ascii=False)
        with open(os.path.join(data, 'preview', m['id'] + '.json'), 'w', encoding='utf8') as h: h.write(s)
        sizes[m['id']] = len(s.encode())
    return sizes


if __name__ == '__main__':
    R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sizes = write_previews(sys.argv[1] if len(sys.argv) > 1 else os.path.join(R, 'web', 'public', 'data'))
    for k, v in sorted(sizes.items(), key=lambda x: -x[1]): print(f'{k:16} {v / 1000:6.1f} kB')
    print(f'total {sum(sizes.values()) / 1000:.1f} kB, largest {max(sizes.values()) / 1000:.1f} kB')
