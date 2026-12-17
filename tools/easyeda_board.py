"""Read an EasyEDA Standard PCB file (the JSON the editor saves) into a board, like convert.convert does for KiCad.

Written from the file format, for the ReA4091 (github.com/a4091/a4091-hardware). Every shape is a string of fields
joined by '~'; a part (LIB) carries its pads, texts and silkscreen after '#@$', in board coordinates. Units are 10 mil
(0.254 mm), y down. Nets are named on pads, tracks, vias and zones, so connections come from the file, not guessed.
Zones carry their computed fill: per polygon an outline and its holes, joined here into one outline as KiCad stores
fills, since the viewer draws each fill as one outline."""
import collections, json, math, re
from convert import body, rot

U = 25.4                                   # board units (0.01 mm) per EasyEDA unit (10 mil)
MM = 0.254                                 # millimetres per EasyEDA unit: convert.body works in mm
CU = {'1': 0, '2': 1, '21': 2, '22': 3}    # top, bottom, inner 1, inner 2
q = lambda v: round(float(v) * U)

def _arc(x0, y0, rx, ry, phi, large, sweep, x1, y1, n=16):
    """Points along an SVG arc from (x0, y0) to (x1, y1), without the start point."""
    if rx == 0 or ry == 0 or (x0, y0) == (x1, y1): return [(x1, y1)]
    p = math.radians(phi); c, s = math.cos(p), math.sin(p)
    dx, dy = (x0 - x1) / 2, (y0 - y1) / 2; x_, y_ = c * dx + s * dy, -s * dx + c * dy
    lam = x_ ** 2 / rx ** 2 + y_ ** 2 / ry ** 2
    if lam > 1: rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    k = math.sqrt(max(0, (rx * rx * ry * ry - rx * rx * y_ * y_ - ry * ry * x_ * x_) / (rx * rx * y_ * y_ + ry * ry * x_ * x_)))
    if large == sweep: k = -k
    cx_, cy_ = k * rx * y_ / ry, -k * ry * x_ / rx
    cx, cy = c * cx_ - s * cy_ + (x0 + x1) / 2, s * cx_ + c * cy_ + (y0 + y1) / 2
    a0 = math.atan2((y_ - cy_) / ry, (x_ - cx_) / rx); a1 = math.atan2((-y_ - cy_) / ry, (-x_ - cx_) / rx); da = a1 - a0
    if sweep and da < 0: da += 2 * math.pi
    if not sweep and da > 0: da -= 2 * math.pi
    return [(cx + rx * math.cos(a0 + da * i / n) * c - ry * math.sin(a0 + da * i / n) * s, cy + rx * math.cos(a0 + da * i / n) * s + ry * math.sin(a0 + da * i / n) * c) for i in range(1, n + 1)]

def path(s):
    """An SVG path of M, L, A and Z into rings of (x, y) in EasyEDA units."""
    t = re.findall(r'[MLAZmlaz]|-?\d*\.?\d+(?:e-?\d+)?', s); rings, cur, cmd, i = [], None, 'L', 0
    while i < len(t):
        if t[i] in 'MLAZ':
            cmd = t[i]; i += 1
            if cmd == 'Z':
                if cur: rings.append(cur); cur = None
                continue
        if cmd == 'M': cur = [(float(t[i]), float(t[i + 1]))]; i += 2; cmd = 'L'; continue
        if cmd == 'L': cur.append((float(t[i]), float(t[i + 1]))); i += 2; continue
        if cmd == 'A':
            rx, ry, phi, la, sw, x, y = map(float, t[i:i + 7]); i += 7
            cur += _arc(*cur[-1], rx, ry, phi, int(la), int(sw), x, y); continue
        i += 1
    if cur: rings.append(cur)
    return rings

def _area(r): return sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1])) / 2

def fracture(rings):
    """An outline and its holes as one outline: each hole cut in along a seam from the nearest outline point, wound
    against the outline, so a nonzero fill leaves the holes empty."""
    out = list(rings[0])
    if _area(out) < 0: out.reverse()
    for h in rings[1:]:
        h = list(h)
        if _area(h) > 0: h.reverse()
        j = min(range(len(h)), key=lambda j: h[j])          # the hole's leftmost point, to the nearest point so far
        i = min(range(len(out)), key=lambda i: (out[i][0] - h[j][0]) ** 2 + (out[i][1] - h[j][1]) ** 2)
        out = out[:i + 1] + h[j:] + h[:j] + [h[j], out[i]] + out[i + 1:]
    return out

def _pairs(s):
    v = [float(x) for x in re.findall(r'-?\d*\.?\d+', s)]; return list(zip(v[0::2], v[1::2]))

def convert(p, meta):
    d = json.load(open(p, encoding='utf8')); nets, idx = [], {}
    def net(n):
        if not n: return -1
        if n not in idx: idx[n] = len(nets); nets.append(n)
        return idx[n]
    tr = collections.defaultdict(lambda: [[], [], [], []]); vias, polys, parts, outline = [], [], [], []
    def line(L, n, pts, w):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]): tr[net(n)][L] += [q(x0), q(y0), q(x1), q(y1), q(w)]
    seen = collections.Counter(); unnamed = 0
    for s in d['shape']:
        f = s.split('~'); k = f[0]
        if k == 'TRACK':
            if f[2] in CU: line(CU[f[2]], f[3], _pairs(f[4]), f[1])
            elif f[2] == '10': outline.append([q(c) for xy in _pairs(f[4]) for c in xy])
        elif k == 'ARC':
            pts = [pt for r in path(f[4]) for pt in r]
            if f[2] in CU: line(CU[f[2]], f[3], pts, f[1])
            elif f[2] == '10': outline.append([q(c) for xy in pts for c in xy])
        elif k == 'CIRCLE' and f[5] == '10':
            cx, cy, r = map(float, f[1:4]); outline.append([q(c) for i in range(33) for c in (cx + r * math.cos(i * math.pi / 16), cy + r * math.sin(i * math.pi / 16))])
        elif k == 'VIA': vias.append([q(f[1]), q(f[2]), q(f[3]), net(f[4])])
        elif k == 'COPPERAREA' and f[2] in CU and len(f) > 10 and f[10]:
            for poly in json.loads(f[10]):
                rings = [r for x in ([poly] if isinstance(poly, str) else poly) for r in path(x)]
                if rings: polys.append([CU[f[2]], net(f[3]), [q(c) for xy in fracture(rings) for c in xy]])
        elif k == 'SOLIDREGION' and f[1] in CU and f[4] == 'solid':
            rings = path(f[3])
            if rings: polys.append([CU[f[1]], net(f[2]), [q(c) for xy in fracture(rings) for c in xy]])
        elif k == 'LIB':
            kids = [x.split('~') for x in s.split('#@$')[1:]]
            X, Y, r = float(f[1]), float(f[2]), float(f[4] or 0); A = -r   # EasyEDA turns clockwise on screen, convert.rot the other way
            attrs = f[3].split('`'); attrs = dict(zip(attrs[0::2], attrs[1::2])); pkg = attrs.get('package', '')
            text = {g[1]: g for g in kids if g[0] == 'TEXT'}
            ref = text['P'][10] if 'P' in text else ''; val = text['N'][10] if 'N' in text else ''
            if not ref: unnamed += 1; ref = f'(unnamed {unnamed})'
            seen[ref] += 1
            if seen[ref] > 1: ref = f'{ref} ({seen[ref]})'
            pads, loc, silk, sl = [], [], [], []
            for g in kids:
                if g[0] == 'PAD':
                    x, y, w, h, L, pr = float(g[2]), float(g[3]), float(g[4]), float(g[5]), g[6], float(g[11] or 0)
                    if L not in ('1', '2', '11'): continue
                    lx, ly = rot((x - X) * MM, (y - Y) * MM, -A)
                    lw, lh = (h, w) if round((pr - r) / 90) % 2 else (w, h)
                    loc.append((lx, ly, lw * MM, lh * MM, L == '11'))
                    pads.append([g[8], q(x), q(y), q(w), q(h), round((-pr) % 180, 1), 0 if g[1] == 'RECT' else 1, {'1': 0, '2': 1, '11': 2}[L], net(g[7])])
                elif g[0] in ('TRACK', 'ARC') and g[2] in ('3', '4'):
                    pts = _pairs(g[4]) if g[0] == 'TRACK' else [pt for rr in path(g[4]) for pt in rr]
                    silk.append([q(c) for xy in pts for c in xy]); sl += [rot((x - X) * MM, (y - Y) * MM, -A) for x, y in pts]
            if not pads: continue
            sm = [p[7] for p in pads if p[7] < 2]
            side = (1 if sm.count(1) > sm.count(0) else 0) if sm else (1 if 'P' in text and text['P'][7] == '4' else 0)
            parts.append([ref, val, side, pads, silk, body(ref, pkg, loc, sl, X * MM, Y * MM, A)])
    out = dict(meta, nets=nets, tracks=[[k, *v] for k, v in tr.items()], vias=vias, polys=polys, parts=parts, outline=outline)
    print(meta['id'], dict(parts=len(parts), nets=len(nets), vias=len(vias), polys=len(polys), outline=len(outline)))
    return out
