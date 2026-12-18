"""Place 3D models on a board's parts: models/boards/<name>.yaml says which part gets which model, this finds where.

A model (models/mesh/<id>.json, from tools/models.mjs) is centred on its pins with the board's surface at z = 0;
`pins` is their size seen from above (or the whole model's, for one with no pins through the board). In the viewer a
model is turned so its y runs down like the board's, then turned by the angle found here, then moved to the part.
An LCSC/EasyEDA model (tools/lcsc.py) carries its footprint's pads and is fitted to the part's pads by pin number.
Otherwise the angle is the quarter turn whose pins match the part's pads; of two that match equally (a turn apart), the one
that points a model's overhang (a connector's face) to the nearest board edge. A model that matches no turn is an
error: the map names the wrong model for that part."""
import collections, math, os, re, yaml

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def load_map(root, name):
    p = os.path.join(root, 'models', 'boards', name + '.yaml')
    m = yaml.safe_load(open(p, encoding='utf8')) or {}
    out = {ref: (v if isinstance(v, dict) else {'model': v}) for ref, v in m.items()}
    if any('lcsc' in e for e in out.values()):   # an LCSC/EasyEDA model: its footprint's pads, to fit it by pin number
        pads = yaml.safe_load(open(os.path.join(root, 'models', 'lcsc.yaml'), encoding='utf8')) or {}
        for ref, e in out.items():
            if 'lcsc' in e:
                if pads.get(e['lcsc'], {}).get('model') != e['model']: raise ValueError(f"{ref}: models/lcsc.yaml has no {e['model']} for {e['lcsc']}")
                e['pads'] = pads[e['lcsc']]['pads']
    return out

def _on_pad(p, d, grow=10):
    """Whether a point lies on pad d (board units), grown a little: its rectangle when square to the board, else the
    circle inside it."""
    dx, dy = p[0] - d[1], p[1] - d[2]; ang = d[5] % 90
    if ang < 0.5 or ang > 89.5:
        w, h = (d[4], d[3]) if round(d[5] / 90) % 2 else (d[3], d[4])
        return abs(dx) <= w / 2 + grow and abs(dy) <= h / 2 + grow
    return math.hypot(dx, dy) <= min(d[3], d[4]) / 2 + grow

def fit_pins(part, pads, mesh=None):
    """[x, y, angle] that puts a model's footprint pads (pads: {pin: [x, y]}, 0.01 mm, y up, the model's frame) on the part's
    own pads with the same pin numbers: a turn and a shift, never a stretch. A part on the bottom is turned over (the viewer
    mirrors its x as well as z). It fits when every pad of the model's footprint lands on a pad of the part (its own pin's,
    where the part has that pin) and every pad of the part has one on it, the two pad patterns are about one size
    (hand-soldering pads are longer; another package is not), and with the mesh given, a model with pins through the board
    has holes to go in and a surface model is not on holes only. ValueError, saying why, when they do not fit."""
    side, own = part[2], {}
    if mesh is not None:   # pins through the board want holes, and a surface part wants surface pads
        th, through = any(d[7] == 2 for d in part[3]), mesh['bb'][2] < -50
        if through and not th: raise ValueError(f"{part[0]}: a through-hole model on surface pads")
        if th and not through and all(d[7] == 2 for d in part[3]): raise ValueError(f"{part[0]}: a surface model on through-hole pads")
    for d in part[3]: own.setdefault(str(d[0]), d)
    common = [n for n in own if n in pads]
    if len(common) < 2 or len(common) < 0.5 * max(len(own), len(pads)):
        raise ValueError(f"{part[0]}: pins differ (the part has {len(own)}, the model's footprint {len(pads)}, {len(common)} in common)")
    flip = lambda v: ((-1 if side else 1) * v[0], -v[1])
    u = [flip(pads[n]) for n in common]; b = [(own[n][1], own[n][2]) for n in common]
    ux, uy = sum(p[0] for p in u) / len(u), sum(p[1] for p in u) / len(u); bx, by = sum(p[0] for p in b) / len(b), sum(p[1] for p in b) / len(b)
    sc = sum((p[0] - ux) * (q[0] - bx) + (p[1] - uy) * (q[1] - by) for p, q in zip(u, b))
    sn = sum((p[0] - ux) * (q[1] - by) - (p[1] - uy) * (q[0] - bx) for p, q in zip(u, b))
    a = math.atan2(sn, sc); c, s = math.cos(a), math.sin(a)
    tx, ty = bx - (ux * c - uy * s), by - (ux * s + uy * c)
    k = math.sqrt(sum((q[0] - bx) ** 2 + (q[1] - by) ** 2 for q in b) / max(1e-9, sum((p[0] - ux) ** 2 + (p[1] - uy) ** 2 for p in u)))
    if not 0.75 <= k <= 1.33:
        raise ValueError(f"{part[0]}: its pads are {k:.2f} times the size of the model's footprint")
    at = {n: (lambda v: (v[0] * c - v[1] * s + tx, v[0] * s + v[1] * c + ty))(flip(v)) for n, v in pads.items()}
    for n, p in at.items():
        if not (_on_pad(p, own[n]) if n in own else any(_on_pad(p, d) for d in part[3])):
            q = own.get(n); far = math.hypot(p[0] - q[1], p[1] - q[2]) / 100 if q else None
            raise ValueError(f"{part[0]}: the model's pin {n} lands off " + (f"its pad ({far:.2f} mm from its middle)" if q else "every pad"))
    for d in part[3]:   # a shield or mounting lug the model's footprint draws as a plain hole is no pin of it
        if re.fullmatch(r'(SH|MH|MP)\d*', str(d[0])) and str(d[0]) not in pads: continue
        if not any(_on_pad(p, d) for p in at.values()): raise ValueError(f"{part[0]}: its pin {d[0]} has no pad of the model's footprint on it")
    return [round(tx), round(ty), round(math.degrees(a) % 360, 1)]

def _turn(v, a):   # a model vector (its y up) into board axes (y down), turned by a degrees
    x, y = v[0], -v[1]; c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return x * c - y * s, x * s + y * c

def place(part, mesh, outline, entry):
    """[x, y, angle, lift] for one part (board units, degrees), or raise ValueError saying why not."""
    if 'pads' in entry: return [*fit_pins(part, entry['pads'], mesh), round(entry.get('lift', 0) * 100)]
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
