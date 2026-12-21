"""Turn a Sprint-Layout board into the boards.json format: parts and pads from its .lay6, copper and connections from
its Gerbers.

The Gerbers are what the board was made from, so they decide what is connected: each copper layer is drawn into a
bitmap, touching copper is one region, and plated holes (from the .lay6) join the regions of every layer they pass
through. A group of joined regions with pads on it is one net, named after its first pad. Nothing else is inferred:
copper that is missing from the Gerbers means no connection is shown, never that there is none.

The .lay6 has no pin numbers, so a part's pads are numbered in the order the file lists them ("file-order").
"""
import collections, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gerber, sprint
from heights import estimate
from packages import package as kind_of, HEIGHT

class BoardError(Exception): pass

LAYERS = ('top', 'bottom', 'inner1', 'inner2')   # index = the boards.json copper layer
SPRINT_LAYER = {sprint.C1: 0, sprint.C2: 1, sprint.I1: 2, sprint.I2: 3}
q = lambda v: int(round(v * 100))

def _through(o):
    """A through-hole pad with a drill: it reaches every copper layer. One without a drill is a pad on its own layer."""
    return o.type == sprint.THT_PAD and o.inner > 0

def _pad(o):
    """(x, y, w, h, angle, round) in mm, y up, for a .lay6 pad. Sizes and angles as KiCad's importer reads them."""
    pts = o.points
    cx, cy = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts and o.type == sprint.SMD_PAD else (o.x, o.y)
    ang = 0.0
    if len(pts) in (2, 4, 8):
        a, b = (pts[1], pts[2]) if len(pts) == 8 else (pts[0], pts[1])
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        if len(pts) == 2 and o.type == sprint.THT_PAD and o.shape == 5: ang -= 90   # V_ROUND
    if o.type == sprint.THT_PAD:
        d = 2 * o.outer; w = h = d
        if o.shape in (4, 6, 8): w *= 2          # H_ROUND, H_CHAMFER, H_RECT
        if o.shape in (5, 7, 9): h *= 2          # V_ROUND, V_CHAMFER, V_RECT
        rnd = o.shape in (1, 4, 5)
    else:
        w, h, rnd = o.outer, o.inner if o.inner > 0 else o.outer, False
    return sprint.mm(cx), sprint.mm(cy), sprint.mm(w), sprint.mm(h), ang, rnd

def _align(pads, flashes):
    """The (dx, dy) in mm to add to .lay6 positions to land on the Gerber's flashes, found by vote and then checked."""
    if not pads or not flashes: raise BoardError('the top copper Gerber and the layout have no pads to line up')
    grid = collections.defaultdict(list)
    for fx, fy in flashes: grid[int(fx // 1), int(fy // 1)].append((fx, fy))
    votes = collections.Counter()
    step = max(1, len(pads) // 400)
    for x, y in pads[::step]:
        for fx, fy in flashes: votes[round(fx - x, 2), round(fy - y, 2)] += 1
    (dx, dy), n = votes.most_common(1)[0]
    def near(x, y):
        best = None
        for gx in (-1, 0, 1):
            for gy in (-1, 0, 1):
                for fx, fy in grid.get((int((x + dx) // 1) + gx, int((y + dy) // 1) + gy), ()):
                    dd = math.hypot(fx - x - dx, fy - y - dy)
                    if dd < 0.05 and (best is None or dd < best[0]): best = (dd, fx - x, fy - y)
        return best
    hits = [h for h in (near(x, y) for x, y in pads) if h]
    if len(hits) < 0.5 * len(pads):
        raise BoardError(f'the Gerbers do not line up with the layout: {len(hits)} of {len(pads)} top pads land on a pad flash')
    hits.sort(key=lambda h: h[1]); dx = hits[len(hits) // 2][1]
    hits.sort(key=lambda h: h[2]); dy = hits[len(hits) // 2][2]
    return dx, dy, len(hits), len(pads)

class _UF:
    def __init__(self): self.p = {}
    def find(self, a):
        self.p.setdefault(a, a)
        while self.p[a] != a: self.p[a] = self.p[self.p[a]]; a = self.p[a]
        return a
    def union(self, a, b): self.p[self.find(a)] = self.find(b)

def convert(lay6_path, gerbers, meta, board=None, px=0.025):
    import numpy as np, scipy.ndimage as nd
    f = sprint.read(lay6_path)
    if board is None: b = f.boards[0]
    else:
        b = next((x for x in f.boards if x.name == board), None)
        if b is None: raise BoardError(f'{lay6_path} has no board named {board!r} (it has {", ".join(repr(x.name) for x in f.boards)})')
    objs = b.objects
    # Parts: a component's reference text (shape 1) and value text (shape 2); its pads in file order.
    refs = {o.component_id: o for o in objs if o.type == sprint.TEXT and o.shape == 1 and o.component_id}
    vals = {o.component_id: o.text for o in objs if o.type == sprint.TEXT and o.shape == 2 and o.component_id}
    for cid, r in references(objs).items(): refs[cid].text = r
    # A through-hole pad whose ring is no wider than its hole has no copper: a bare (mounting) hole, left out.
    pads = [o for o in objs if o.type == sprint.SMD_PAD or (o.type == sprint.THT_PAD and o.outer > o.inner)]
    L = {k: gerber.read(open(p, encoding='latin-1').read()) for k, p in gerbers.items() if p}
    if 'top' not in L or 'bottom' not in L: raise BoardError('the top and bottom copper Gerbers are needed')
    top_pads = [_pad(o)[:2] for o in pads if _through(o) or o.layer == sprint.C1]
    flashes = [(d[1], d[2]) for dark, k, d in L['top'].ops if k == 'flash' and dark]
    dx, dy, hit, tot = _align(top_pads, flashes)
    # The area to draw: the board's outline (or all its objects), plus a margin, in Gerber coordinates.
    pts = [p for o in objs if o.layer == sprint.OUTLINE for p in o.points] or [p for o in objs for p in o.points] + [(o.x, o.y) for o in pads]
    xs, ys = [sprint.mm(p[0]) for p in pts], [sprint.mm(p[1]) for p in pts]
    box = (min(xs) + dx - 1, min(ys) + dy - 1, max(xs) + dx + 1, max(ys) + dy + 1)
    # Every point whose copper region is needed, per layer.
    want = collections.defaultdict(list)    # layer -> [(key, x, y)] in .lay6 mm
    for i, o in enumerate(pads):
        x, y = _pad(o)[:2]
        if _through(o):
            for li in range(4): want[li].append((('pad', i), x, y))
        elif o.layer in SPRINT_LAYER: want[SPRINT_LAYER[o.layer]].append((('pad', i), x, y))
    for li, name in enumerate(LAYERS):
        if name not in L: continue
        clear = max((k for k, (dark, _, _) in enumerate(L[name].ops) if not dark), default=-1)
        for k, (dark, kind, d) in enumerate(L[name].ops):
            if not dark: continue
            if kind == 'stroke': want[li].append((('stroke', li, k), d[1][0][0] - dx, d[1][0][1] - dy))
            elif kind == 'region' and k > clear:
                for c in d:
                    for vx, vy in c[:3]: want[li].append((('region', li, k), vx - dx, vy - dy))
    uf = _UF(); region_of = {}; empty = []; planes = []
    x0, y0, x1, y1 = box
    for li, name in enumerate(LAYERS):
        if name not in L: continue
        img = gerber.raster(L[name], box, px)
        lab, _ = nd.label(img, structure=np.ones((3, 3), bool))
        # Copper one pixel thinner: a sliver of up to two pixels between pads falls apart, real tracks don't.
        thin, _ = nd.label(nd.binary_erosion(img, structure=np.ones((3, 3), bool)), structure=np.ones((3, 3), bool)); del img
        apart = {}   # region -> {thinned region: first pad in it}
        if li >= 2:   # an inner layer's plane: the one copper region covering at least a fifth of the drawn area
            area = np.bincount(lab.ravel()); area[0] = 0
            if area.size > 1 and area.max() >= 0.2 * lab.size: planes.append((li, int(area.argmax())))
        H, W = lab.shape
        for key, x, y in want[li]:
            c, r = int((x + dx - x0) / px), int((y1 - y - dy) / px)
            v = 0
            if 0 <= r < H and 0 <= c < W:
                v = int(lab[r, c])
                if not v:   # on an edge: the most common region among the neighbouring pixels
                    win = lab[max(0, r - 2):r + 3, max(0, c - 2):c + 3].ravel(); win = win[win > 0]
                    v = int(np.bincount(win).argmax()) if win.size else 0
            if v: region_of.setdefault(key, []).append((li, v)); uf.find((li, v))
            if v and key[0] == 'pad' and 0 <= r < H and 0 <= c < W and thin[r, c]:
                apart.setdefault(v, {}).setdefault(int(thin[r, c]), key[1])
            elif key[0] == 'pad' and (not _through(pads[key[1]]) or li < 2): empty.append((key[1], li))
        for v, ps in apart.items():
            if len(ps) > 1:
                a, b = list(ps.values())[:2]
                raise BoardError(f'on {LAYERS[li]}, {_name(pads[a], refs, pads)} and {_name(pads[b], refs, pads)} are joined only by copper '
                                 f'narrower than {2 * px:.3f} mm: too thin to be a real track at this resolution, so it may be two signals drawn together')
        del lab, thin
    for i, o in enumerate(pads):   # plated holes join their copper on every layer
        if _through(o) and o.plated:
            rs = region_of.get(('pad', i), [])
            for r in rs[1:]: uf.union(rs[0], r)
    if empty:
        i, li = empty[0]
        raise BoardError(f'{len(empty)} pads have no copper under them in the Gerbers, the first {_name(pads[i], refs, pads)} on {LAYERS[li]}: '
                         'the Gerbers and the layout differ')
    def root(key):
        rs = region_of.get(key)
        return uf.find(rs[0]) if rs else None
    # Nets: the joined regions that reach a pad, named after the first such pad.
    nets, idx = [], {}
    for i, o in enumerate(pads):
        if not o.component_id or o.component_id not in refs: continue
        r = root(('pad', i))
        if r is not None and r not in idx: idx[r] = len(nets); nets.append(f'Net-({_name(o, refs, pads)})')
    net = lambda key: idx.get(root(key), -1)
    plane_nets = sorted({idx[uf.find(p)] for p in planes if uf.find(p) in idx})
    _vector_check(objs, pads, refs, lambda i: root(('pad', i)))
    # Parts
    parts = []; order = collections.defaultdict(list)
    for i, o in enumerate(pads):
        if o.component_id in refs: order[o.component_id].append(i)
    for cid, t in refs.items():
        ps = order.get(cid)
        if not ps: continue
        out, loc, sides = [], [], []
        for n, i in enumerate(ps, 1):
            o = pads[i]; x, y, w, h, ang, rnd = _pad(o)
            layer = 2 if _through(o) else (1 if o.layer == sprint.C2 else 0)
            sides.append(layer)
            out.append([str(n), q(x), q(-y), q(w), q(h), round(ang % 180, 1), int(rnd), layer, net(('pad', i))])
            lw, lh = (h, w) if round(ang / 90) % 2 else (w, h)
            loc.append((x, -y, lw, lh, _through(o)))
        sm = [s for s in sides if s < 2]
        side = max(set(sm), key=sm.count) if sm else (1 if t.layer == sprint.S2 else 0)
        silk = [[c for (sx, sy) in s.points for c in (q(sprint.mm(sx)), q(-sprint.mm(sy)))]
                for s in objs if s.component_id == cid and s.layer in (sprint.S1, sprint.S2) and s.type in (sprint.LINE, sprint.POLY) and len(s.points) > 1]
        parts.append([t.text, vals.get(cid, ''), side, out, silk, _body(t.text, t.component.get('package', '') if t.component else '', loc)])
    # Copper for drawing: the Gerbers' tracks, and their filled areas except planes cut by clear polarity.
    tr = collections.defaultdict(lambda: [[], [], [], []]); polys = []
    for li, name in enumerate(LAYERS):
        if name not in L: continue
        G = L[name]; clear = max((k for k, (dark, _, _) in enumerate(G.ops) if not dark), default=-1)
        for k, (dark, kind, d) in enumerate(G.ops):
            if not dark: continue
            if kind == 'stroke':
                kind_ap, p = G.apertures[d[0]]; w = p[0] if kind_ap == 'C' else min(p[:2])
                n = net(('stroke', li, k)); s = tr[n][li]
                for (ax, ay), (bx, by) in zip(d[1], d[1][1:]):
                    s += [q(ax - dx), q(-(ay - dy)), q(bx - dx), q(-(by - dy)), q(w)]
            elif kind == 'region' and k > clear:
                for c in d:
                    polys.append([li, net(('region', li, k)), [v for (vx, vy) in c for v in (q(vx - dx), q(-(vy - dy)))]])
    outline = [[c for (sx, sy) in o.points for c in (q(sprint.mm(sx)), q(-sprint.mm(sy)))] for o in objs if o.layer == sprint.OUTLINE and len(o.points) > 1]
    vias = []
    for i, o in enumerate(pads):
        if _through(o) and not o.component_id:
            x, y, w = _pad(o)[:3]; vias.append([q(x), q(-y), q(w), net(('pad', i))])
    d = dict(meta, nets=nets, tracks=[[k, *v] for k, v in tr.items()], vias=vias, polys=polys, parts=parts, outline=outline,
             pin_names='file-order', copper_only=True, plane_nets=plane_nets)
    print(meta['id'], f'Gerbers lined up at ({dx:.3f}, {dy:.3f}) mm by {hit} of {tot} top pads;', len(parts), 'parts,', len(nets), 'nets,', len(vias), 'vias')
    return d

def references(objs):
    """{component id: reference} as the board data names parts. A part with no reference is "(unnamed k)"; a reference
    the file repeats is "C13 (2)" from its second use on, so every part can be found, linked and noted on its own. The
    file's own text is never otherwise changed."""
    refs = {o.component_id: o.text for o in objs if o.type == sprint.TEXT and o.shape == 1 and o.component_id}
    seen, unnamed, out = collections.Counter(), 0, {}
    for cid in sorted(refs):
        r = refs[cid].strip()
        if not r: unnamed += 1; out[cid] = f'(unnamed {unnamed})'; continue
        seen[r] += 1
        out[cid] = r if seen[r] == 1 else f'{r} ({seen[r]})'
    return out

def _name(o, refs, pads):
    t = refs.get(o.component_id)
    if t is None: return f'pad at ({sprint.mm(o.x):.2f}, {sprint.mm(o.y):.2f})'
    n = [p for p in pads if p.component_id == o.component_id].index(o) + 1
    return f'{t.text}-Pad{n}'

def _vector_check(objs, pads, refs, root):
    """Pads at both ends of a .lay6 copper track must be connected in the Gerbers too; a difference means the Gerbers
    and the layout are not the same board revision, and nothing is published."""
    where = collections.defaultdict(list)
    for i, o in enumerate(pads):
        x, y, w, h = _pad(o)[:4]; where[int(x), int(y)].append((i, x, y, min(w, h) / 2, o))
    def at(x, y, layer):
        for gx in (-1, 0, 1):
            for gy in (-1, 0, 1):
                for i, px_, py_, r, o in where.get((int(x) + gx, int(y) + gy), ()):
                    if (_through(o) or o.layer == layer) and math.hypot(px_ - x, py_ - y) < r: return i
        return None
    bad = []
    for o in objs:
        if o.type != sprint.LINE or o.layer not in (sprint.C1, sprint.C2) or len(o.points) < 2: continue
        ends = [at(sprint.mm(p[0]), sprint.mm(p[1]), o.layer) for p in (o.points[0], o.points[-1])]
        if None in ends or ends[0] == ends[1]: continue
        if root(ends[0]) is None or root(ends[0]) != root(ends[1]):
            bad.append((_name(pads[ends[0]], refs, pads), _name(pads[ends[1]], refs, pads)))
    if bad:
        raise BoardError(f'{len(bad)} tracks in the layout join pads the Gerbers leave apart, e.g. {bad[:3]}: '
                         'the Gerbers and the layout are not the same revision')

def _body(ref, package, loc):
    """Three corners of the part's body box (0.01 mm), its estimated height and class, as convert.body gives them."""
    xs = [c for x, y, w, h, _ in loc for c in (x - w / 2, x + w / 2)]; ys = [c for x, y, w, h, _ in loc for c in (y - h / 2, y + h / 2)]
    b = [min(xs), min(ys), max(xs), max(ys)]
    cls, h = estimate(ref, package, [(x, y, t) for x, y, _, _, t in loc], min(b[2] - b[0], b[3] - b[1]), max(b[2] - b[0], b[3] - b[1]))
    k = kind_of(ref, package, [(x, y, t, w, h) for x, y, w, h, t in loc]); h = HEIGHT.get(k, h)
    return [q(b[0]), q(b[1]), q(b[2]), q(b[1]), q(b[2]), q(b[3]), q(h), cls] + ([k] if k else [])
