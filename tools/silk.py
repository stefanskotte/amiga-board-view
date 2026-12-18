"""The printed silkscreen of a board, and its exposed metal (solder mask openings that are not just pads), from the
Gerbers it was made from (see HANDOFF.md, "Silkscreen").

A silkscreen is a list of items in drawing order, in board units (0.01 mm, y down as the rest of the board data):
[pol, w, x0, y0, x1, y1, ...]. pol is 1 for ink and 0 for a clear (knocked-out) part that erases what came before;
w > 0 is a stroke of that width through the points, w == 0 a filled ring. A round flash is a stroke of its
diameter from a point to itself. The set is lined up with the board by its top copper Gerber: the board's pads
vote for the shift to that copper's pad flashes, and too few pads landing on one stops the build."""
import math, os, zipfile
import gerber

class SilkError(Exception): pass

def open_member(root, path):
    """The text of root/path, where 'a.zip:inner/f.gto' names a file inside a zip."""
    z, _, member = path.partition(':') if '.zip:' in path else (path, '', '')
    full = os.path.join(root, z)
    if not os.path.isfile(full): raise SilkError(f'{z} not found (run tools/fetch_sources.py?)')
    if not member: return open(full, encoding='latin-1').read()
    with zipfile.ZipFile(full) as f:
        if member not in f.namelist(): raise SilkError(f'{member} not found in {z}')
        return f.read(member).decode('latin-1')

def simplify(pts, tol):
    """Douglas-Peucker on a flat [x0, y0, x1, y1, ...] list; the ends always stay."""
    P = list(zip(pts[0::2], pts[1::2]))
    if len(P) < 3: return list(pts)
    keep = [False] * len(P); keep[0] = keep[-1] = True; stack = [(0, len(P) - 1)]
    while stack:
        a, b = stack.pop(); (ax, ay), (bx, by) = P[a], P[b]; L = math.hypot(bx - ax, by - ay); far, k = -1.0, -1
        for i in range(a + 1, b):
            x, y = P[i]
            d = abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / L if L else math.hypot(x - ax, y - ay)
            if d > far: far, k = d, i
        if far > tol: keep[k] = True; stack += [(a, k), (k, b)]
    return [c for p, kp in zip(P, keep) if kp for c in p]

def items(layer, tf, tol=1):
    """The layer's ink and clear parts as items, in order; tf maps Gerber mm to board units."""
    out = []
    def wind(flat):   # every filled ring one way round: neighbouring fills are drawn as one path, and opposite windings would cancel where they overlap
        a = sum(flat[i] * flat[i + 3] - flat[i + 2] * flat[i + 1] for i in range(0, len(flat) - 2, 2)) + flat[-2] * flat[1] - flat[0] * flat[-1]
        return flat if a >= 0 else [c for k in range(len(flat) - 2, -1, -2) for c in flat[k:k + 2]]
    def pts(seq): return [c for x, y in seq for c in (round(v) for v in tf(x, y))]
    def add(pol, w, flat):
        flat = simplify(flat, tol)
        last = out[-1] if out else None
        if w and last and last[0] == pol and last[1] == w and last[-2:] == flat[:2] and len(flat) > 2:
            last += flat[2:]; return   # a stroke that carries on from the last one
        out.append([pol, w, *flat])
    for dark, kind, d in layer.ops:
        pol = 1 if dark else 0
        if kind == 'region':
            for ring in d:
                if len(ring) > 2: add(pol, 0, wind(pts(ring)))
            continue
        k, p = layer.apertures[d[0]]
        if kind == 'flash':
            _, x, y = d
            if k == 'C':
                if p[0] > 0: add(pol, max(1, round(p[0] * 100)), pts([(x, y), (x, y)]))
            elif k == 'R':
                w, h = p[0] / 2, p[1] / 2
                add(pol, 0, wind(pts([(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)])))
            else:   # obround: a stroke as wide as its short side, between the centres of its round ends
                w, h = p[0], p[1]; r = min(w, h); dx, dy = (w - r) / 2, (h - r) / 2
                add(pol, max(1, round(r * 100)), pts([(x - dx, y - dy), (x + dx, y + dy)]))
            continue
        _, line = d
        if k == 'C':
            if p[0] > 0: add(pol, max(1, round(p[0] * 100)), pts(line))
        else:   # a rectangle dragged along each segment: the hull of its corners at both ends
            w, h = p[0] / 2, p[1] / 2
            for (ax, ay), (bx, by) in zip(line, line[1:]):
                c = [(ax + sx * w, ay + sy * h) for sx in (-1, 1) for sy in (-1, 1)] + [(bx + sx * w, by + sy * h) for sx in (-1, 1) for sy in (-1, 1)]
                add(pol, 0, wind(pts(gerber._hull(c))))
    return out

def check_box(its, box, grow=300):
    """The items that reach into box (x0, y0, x1, y1, board units) grown by grow, and how many did not."""
    x0, y0, x1, y1 = box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow; kept = []
    for it in its:
        xs, ys = it[2::2], it[3::2]
        if max(xs) >= x0 and min(xs) <= x1 and max(ys) >= y0 and min(ys) <= y1: kept.append(it)
    return kept, len(its) - len(kept)

def _pads(board):
    """The centres (board units) of the board's top surface and through-hole pads: those on the top copper."""
    return [(p[1], p[2]) for part in board['parts'] for p in part[3] if p[7] in (0, 2)]

def align(board, copper, need=0.9, near=5):
    """(DX, DY, hits, pads) such that board x = round(gx*100) + DX and board y = round(-gy*100) + DY for Gerber mm
    (gx, gy): the shift most pads vote for, then the median over the pads within near units of a flash. Fewer
    than need of the pads on a flash means the set is from another revision or frame: SilkError."""
    import numpy as np
    from scipy.spatial import cKDTree
    P = np.array(_pads(board), dtype=np.int64)
    F = np.unique(np.round(np.array(copper.flashes) * [100, -100]).astype(np.int64), axis=0)
    if not len(P) or not len(F): raise SilkError('no pads to line the silkscreen up with')
    S = P[np.random.default_rng(0).choice(len(P), min(300, len(P)), replace=False)]
    k = ((S[:, None, :] - F[None, :, :]).reshape(-1, 2) + near) // (2 * near)   # bins of the near distance
    vals, cnt = np.unique(k, axis=0, return_counts=True)
    T = cKDTree(F); best = None
    for b in vals[np.argsort(-cnt)[:3]]:   # the three best bins: a true shift on a bin corner splits its votes
        off = b * 2 * near
        for _ in range(2):   # the vote's bin is 2*near wide: settle on the median shift of the pads near a flash
            d, j = T.query(P - off, distance_upper_bound=3 * near); m = d <= 3 * near
            if m.any(): off = np.median(P[m] - F[j[m]], axis=0).round().astype(np.int64)
        d, j = T.query(P - off, distance_upper_bound=2 * near); ok = d <= near
        if best is None or ok.sum() > best[0].sum(): best = (ok, j, off)
    ok, j, off = best
    if ok.sum() < need * len(P):
        raise SilkError(f'the silkscreen set does not line up with the board: {int(ok.sum())} of {len(P)} pads land on a pad of its copper')
    D = P[ok] - F[j[ok]]
    return int(np.median(D[:, 0])), int(np.median(D[:, 1])), int(ok.sum()), len(P)

def attach(board, cfg, src, layout_source, limit=0.05):
    """The board's silkscreen from cfg (the manifest's "silk") under src: {'items': [top, bottom], 'from': text,
    'dropped': n, 'aligned': (hits, pads), 'shift': (DX, DY)}, the shift being the set's, which mask() reuses. Items
    beyond the board outline's box grown by 3 mm are dropped; more than limit of them dropped means a wrong frame, and
    stops the build (SilkError)."""
    root = os.path.join(src, cfg.get('source', layout_source))
    try: copper = gerber.read(open_member(root, cfg['copper']))
    except gerber.GerberError as e: raise SilkError(f'{cfg["copper"]}: {e}')
    DX, DY, hits, n = align(board, copper)
    tf = lambda x, y: (x * 100 + DX, -y * 100 + DY)
    box = _box(board)
    out, dropped, total = [], 0, 0
    for side in ('top', 'bottom'):
        try: its = items(gerber.read(open_member(root, cfg[side])), tf)
        except gerber.GerberError as e: raise SilkError(f'{cfg[side]}: {e}')
        kept, k = check_box(its, box); out.append(kept); dropped += k; total += len(its)
    if total and dropped > limit * total:
        raise SilkError(f'{dropped} of {total} silkscreen items lie off the board: a wrong offset, unit or mirror')
    name = lambda p: p.split(':')[-1].split('/')[-1]
    return {'items': out, 'from': f'{name(cfg["top"])} and {name(cfg["bottom"])} from {cfg.get("source", layout_source)}',
            'dropped': dropped, 'aligned': (hits, n), 'shift': (DX, DY)}

def _box(board):
    pts = [c for o in board.get('outline') or [] for c in o] or [c for part in board['parts'] for p in part[3] for c in p[1:3]]
    return (min(pts[0::2]), min(pts[1::2]), max(pts[0::2]), max(pts[1::2]))

def _outside(pad, pts, rw):
    """How far (board units) the farthest of pts, with a stroke's half width rw, reaches outside the pad's copper:
    pad = [pin, x, y, w, h, angle, shape (0 rect, 1 round/oval), ...], drawn as the viewer draws it (render.ts)."""
    _, x, y, w, h, a, shape = pad[:7]; r = -a * math.pi / 180; C, S = math.cos(r), math.sin(r); worst = -math.inf
    for px, py in pts:
        dx, dy = px - x, py - y; u, v = C * dx + S * dy, -S * dx + C * dy
        if shape == 0: d = max(abs(u) - w / 2, abs(v) - h / 2)
        else:   # a stadium: the distance to its middle line less its radius
            L = abs(w - h) / 2; d = (math.hypot(max(abs(u) - L, 0), v) if w >= h else math.hypot(u, max(abs(v) - L, 0))) - min(w, h) / 2
        worst = max(worst, d + rw)
    return worst

def openings(layer, tf, pads, grow=35, near=10):
    """The solder mask layer's openings that are not just a pad's, as items (see items()), and how many were left out.
    An opening is left out only when it sits on one pad of pads (that face's surface pads and the through-hole ones):
    the middle of its box on the pad's copper (or within near of it: EasyEDA rounds a pad's opening with a circle on
    each corner of the pad) and all of it within the pad grown by grow (0.35 mm: KiCad and EasyEDA open 0.05 to 0.1 mm
    round a pad, Sprint-Layout 0.1 mm round surface pads and 0.3 mm round through-hole ones). One flash of a macro
    (KiCad's and EasyEDA's rounded pads) is several regions, each tested on its own. Clear parts always stay."""
    import numpy as np
    from scipy.spatial import cKDTree
    keep, left = [], 0
    T = cKDTree(np.array([(p[1], p[2]) for p in pads])) if pads else None
    R = max((math.hypot(p[3], p[4]) / 2 for p in pads), default=0) + grow
    for op in layer.ops:
        if op[0] and T is not None:
            its = items(gerber.Layer(ops=[op], apertures=layer.apertures), tf)
            pts = [(it[i], it[i + 1]) for it in its for i in range(2, len(it), 2)]
            if pts:
                rw = max(it[1] for it in its) / 2; xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                mid = ((min(xs) - rw + max(xs) + rw) / 2, (min(ys) - rw + max(ys) + rw) / 2)
                if any(_outside(pads[j], [mid], 0) <= near and _outside(pads[j], pts, rw) <= grow for j in T.query_ball_point(mid, R)):
                    left += 1; continue
        keep.append(op)
    return items(gerber.Layer(ops=keep, apertures=layer.apertures), tf), left

def mask(board, cfg, silk_cfg, src, layout_source, shift, limit=0.05):
    """The board's exposed metal from cfg (the manifest's "mask": top and bottom solder mask Gerbers of the silkscreen's
    set, under its source) at the silkscreen's shift: {'items': [top, bottom], 'from': text, 'pads': n left out,
    'dropped': n off the board}. Openings beyond the outline's box grown by 3 mm are dropped; more than limit of them
    stops the build (SilkError). Drawing only: nothing here touches a connection."""
    root = os.path.join(src, silk_cfg.get('source', layout_source))
    DX, DY = shift; tf = lambda x, y: (x * 100 + DX, -y * 100 + DY)
    box = _box(board); out, left, dropped, total = [], 0, 0, 0
    for side, key in enumerate(('top', 'bottom')):
        try: layer = gerber.read(open_member(root, cfg[key]))
        except gerber.GerberError as e: raise SilkError(f'{cfg[key]}: {e}')
        pads = [p for part in board['parts'] for p in part[3] if p[7] in (side, 2)]
        its, n = openings(layer, tf, pads); left += n
        kept, k = check_box(its, box); out.append(kept); dropped += k; total += len(its)
    if total and dropped > limit * total:
        raise SilkError(f'{dropped} of {total} solder mask openings lie off the board: a wrong offset, unit or mirror')
    name = lambda p: p.split(':')[-1].split('/')[-1]
    return {'items': out, 'from': f'{name(cfg["top"])} and {name(cfg["bottom"])} from {silk_cfg.get("source", layout_source)}',
            'pads': left, 'dropped': dropped}

def pack(its):
    """Items as stored in the board data: each point after an item's first as a step from the one before (smaller)."""
    return [[*it[:4], *(it[i] - it[i - 2] for i in range(4, len(it)))] for it in its]
