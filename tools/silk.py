"""The printed silkscreen of a board, from the Gerbers it was made from (see HANDOFF.md, "Silkscreen").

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
                if len(ring) > 2: add(pol, 0, pts(ring))
            continue
        k, p = layer.apertures[d[0]]
        if kind == 'flash':
            _, x, y = d
            if k == 'C':
                if p[0] > 0: add(pol, max(1, round(p[0] * 100)), pts([(x, y), (x, y)]))
            elif k == 'R':
                w, h = p[0] / 2, p[1] / 2
                add(pol, 0, pts([(x - w, y - h), (x + w, y - h), (x + w, y + h), (x - w, y + h)]))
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
                add(pol, 0, pts(gerber._hull(c)))
    return out

def check_box(its, box, grow=300):
    """The items that reach into box (x0, y0, x1, y1, board units) grown by grow, and how many did not."""
    x0, y0, x1, y1 = box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow; kept = []
    for it in its:
        xs, ys = it[2::2], it[3::2]
        if max(xs) >= x0 and min(xs) <= x1 and max(ys) >= y0 and min(ys) <= y1: kept.append(it)
    return kept, len(its) - len(kept)
