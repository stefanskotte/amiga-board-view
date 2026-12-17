"""Place 3D models on a board's parts: models/boards/<name>.yaml says which part gets which model, this finds where.

A model (models/mesh/<id>.json, from tools/models.mjs) is centred on its pins with the board's surface at z = 0;
`pins` is their size seen from above (or the whole model's, for one with no pins through the board). In the viewer a
model is turned so its y runs down like the board's, then turned by the angle found here, then moved to the part.
The angle is the quarter turn whose pins match the part's pads; of two that match equally (a turn apart), the one
that points a model's overhang (a connector's face) to the nearest board edge. A model that matches no turn is an
error: the map names the wrong model for that part."""
import collections, math, os, yaml

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_map(root, name):
    p = os.path.join(root, 'models', 'boards', name + '.yaml')
    m = yaml.safe_load(open(p, encoding='utf8')) or {}
    return {ref: (v if isinstance(v, dict) else {'model': v}) for ref, v in m.items()}

def _turn(v, a):   # a model vector (its y up) into board axes (y down), turned by a degrees
    x, y = v[0], -v[1]; c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return x * c - y * s, x * s + y * c

def place(part, mesh, outline, entry):
    """[x, y, angle, lift] for one part (board units, degrees), or raise ValueError saying why not."""
    pads = part[3]
    xs = [c for d in pads for c in (d[1] - d[3] / 2, d[1] + d[3] / 2)]; ys = [c for d in pads for c in (d[2] - d[4] / 2, d[2] + d[4] / 2)]
    # what the model's pins should cover: through-hole pads' centres for a model with pins, else every pad's extent
    th = [d for d in pads if d[7] == 2] if mesh['bb'][2] < -50 else []
    if th:   # the signal pins: the pads of the most common size (a connector's mounting holes are bigger)
        size = collections.Counter((d[3], d[4]) for d in th).most_common(1)[0][0]; th = [d for d in th if (d[3], d[4]) == size]
    if th: px, py = [d[1] for d in th], [d[2] for d in th]; W, L = max(px) - min(px), max(py) - min(py)
    else: px, py = xs, ys; W, L = max(xs) - min(xs), max(ys) - min(ys)
    cx, cy = (min(px) + max(px)) / 2, (min(py) + max(py)) / 2
    pw, pl = mesh['pins']
    if th: pw, pl = max(pw - 100, 0), max(pl - 100, 0)   # pins are about 1 mm thick: compare centre to centre
    err = {a: abs((pw if a % 180 == 0 else pl) - W) + abs((pl if a % 180 == 0 else pw) - L) for a in (0, 90, 180, 270)}
    if 'turn' in entry: best = [entry['turn'] * 90 % 360]
    else:
        e0 = min(err.values()); best = [a for a in (0, 90, 180, 270) if err[a] <= e0 + 50]
    a = best[0]
    tol = max(400, 0.15 * max(W, L))
    if not th and mesh['bb'][2] >= -50 and 'turn' in entry:   # a model with no pins drawn, over pads it covers
        mw, ml = (pw, pl) if a % 180 == 0 else (pl, pw)
        if mw < W - 100 or ml < L - 100 or mw > 3 * W + 500 or ml > 3 * L + 500:
            raise ValueError(f"{part[0]}: model {entry['model']} ({mw / 100:.1f} x {ml / 100:.1f} mm) does not cover its pads ({W / 100:.1f} x {L / 100:.1f} mm)")
    elif err[a] > tol: raise ValueError(f"{part[0]}: model {entry['model']} ({pw / 100:.1f} x {pl / 100:.1f} mm) does not fit its pads ({W / 100:.1f} x {L / 100:.1f} mm)")
    bb = mesh['bb']; over = ((bb[0] + bb[3]) / 2, (bb[1] + bb[4]) / 2)
    if len(best) > 1 and math.hypot(*over) > 100 and outline:   # a connector: its face to the nearest board edge
        ox = [c for o in outline for c in o[0::2]]; oy = [c for o in outline for c in o[1::2]]
        edges = [(-1, 0, cx - min(ox)), (1, 0, max(ox) - cx), (0, -1, cy - min(oy)), (0, 1, max(oy) - cy)]
        ex, ey, _ = min(edges, key=lambda e: e[2])
        a = max(best, key=lambda t: (lambda v: v[0] * ex + v[1] * ey)(_turn(over, t)))
    dx, dy = entry.get('dx', 0) * 100, entry.get('dy', 0) * 100
    return [round(cx + dx), round(cy + dy), a, round(entry.get('lift', 0) * 100)]

def place_all(board, mapping, meshes):
    """[[ref, model, x, y, angle, lift]...] for every mapped part on this board, and the refs the map has but the board not."""
    parts = {p[0]: p for p in board['parts']}; out, missing = [], []
    for ref, e in mapping.items():
        if ref not in parts: missing.append(ref); continue
        if e['model'] not in meshes: raise ValueError(f"{ref}: no model {e['model']} in models/models.yaml")
        out.append([ref, e['model'], *place(parts[ref], meshes[e['model']], board.get('outline'), e)])
    return out, missing
