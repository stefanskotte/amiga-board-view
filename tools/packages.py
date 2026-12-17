"""A part's package for the 3D view, only when it is certain.

package(ref, fp, pads) gives a short kind such as 'dip' or 'plcc', or None to keep the plain box. The kind comes from
the footprint or package name when the board names one, and the pads must agree with it; a chip with an anonymous
footprint gets a kind only from a pad pattern no other package has. The viewer draws the shape from the part's own
pads, so the kind only says which style to draw. pads: [(x, y, through_hole)] in mm, footprint or board coordinates."""
import math, re

E = 0.08                                   # mm: how far pads may sit off a line or a pitch
DIP_WIDTHS = (7.62, 10.16, 15.24, 22.86)
PLCC_PADS = (20, 28, 32, 44, 52, 68, 84)
CHIPS = ('U', 'IC', 'RP', 'RN', 'Z')
CONNECTORS = ('J', 'CN', 'P', 'CON', 'HY', 'JP', 'X')   # a header footprint elsewhere (a battery on BT800) is not a header
# body heights (mm) of packages whose height is standard, for the 3D view and its tooltip; others keep the estimate
HEIGHT = {'plcc': 4.4, 'qfp': 3.0}        # references that are integrated circuits or networks

def _groups(vals):
    """Values grouped where they lie within E of each other: [(centre, count)] in order."""
    out = []
    for v in sorted(vals):
        if out and v - out[-1][0] <= E: out[-1][1].append(v)
        else: out.append([v, [v]])
    return [(sum(g) / len(g), len(g)) for _, g in out]

def _even(vals, e=E):
    """The pitch when vals are evenly spaced (within e), else None."""
    v = sorted(vals)
    if len(v) < 2: return None
    p = (v[-1] - v[0]) / (len(v) - 1)
    return p if p > 0.2 and all(abs(b - a - p) <= e for a, b in zip(v, v[1:])) else None

def rows(pads, e=E):
    """Two parallel rows with the same count and an even pitch (within e): (pitch, rows apart, per row), else None."""
    for a, b in ((0, 1), (1, 0)):
        g = _groups([p[b] for p in pads])
        if len(g) != 2 or g[0][1] != g[1][1]: continue
        r0 = [p[a] for p in pads if abs(p[b] - g[0][0]) <= E]; r1 = [p[a] for p in pads if abs(p[b] - g[1][0]) <= E]
        p0, p1 = _even(r0, e), _even(r1, e)
        if p0 and p1 and abs(p0 - p1) <= e and abs(min(r0) - min(r1)) <= e:
            return p0, g[1][0] - g[0][0], g[0][1]
    return None

def _line(pads):
    """The pitch when all pads lie in one straight row along x or y, evenly spaced, else None."""
    for a, b in ((0, 1), (1, 0)):
        if len(_groups([p[b] for p in pads])) == 1: return _even([p[a] for p in pads])
    return None

def ring(pads):
    """Pads on the four sides of a box, every pad on one side, an even pitch on each side: the pitch, else None."""
    xs = [p[0] for p in pads]; ys = [p[1] for p in pads]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sides = ([p[0] for p in pads if abs(p[1] - y0) <= E], [p[0] for p in pads if abs(p[1] - y1) <= E],
             [p[1] for p in pads if abs(p[0] - x0) <= E], [p[1] for p in pads if abs(p[0] - x1) <= E])
    if sum(len(s) for s in sides) != len(pads) or any(len(s) < 3 for s in sides): return None
    ps = [_even(s) for s in sides]
    return ps[0] if all(ps) and max(ps) - min(ps) <= E else None

def sot3(pads):
    """Two pads on a line and the third opposite their middle, as SOT-23 and its kin."""
    if len(pads) != 3: return False
    for i in range(3):
        a, b = [p for j, p in enumerate(pads) if j != i]; c = pads[i]
        for u, v in ((0, 1), (1, 0)):
            if abs(a[v] - b[v]) <= E and 0.6 <= abs(a[u] - b[u]) <= 2.2 and abs(c[u] - (a[u] + b[u]) / 2) <= E \
                    and 1.4 <= abs(c[v] - a[v]) <= 3.2:
                return True
    return False

def _family(f):
    """The package family a footprint or package name names, or None."""
    if re.match(r'(dip|dil)[-_ ]?\d', f) or f.startswith(('dip-', 'dil')): return 'dip'
    if re.match(r'(soic|sop|soj|ssop|tssop|tsop|so)[-_]\d', f) or f.startswith(('soic', 'ssop', 'tssop', 'soj')): return 'so'
    if f.startswith('plcc'): return 'plcc'
    if re.match(r'(l|t)?qfp', f): return 'qfp'
    if re.match(r'sot[-_]?23(?![-_]?[56])', f): return 'sot23'
    if re.match(r'c[p]?_radial', f): return None if 'tantal' in f else 'radial'
    if re.match(r'(r_axial|c_axial|l_axial|ferrite_axial|d_do-)', f): return None if 'vertical' in f else 'axial'
    if re.fullmatch(r'([rcl]_)?(0402|0603|0805|1206|1210|1812|2010|2512)(_\d+metric)?', f): return 'chip'
    if re.match(r'(dsub|d-sub|db_?\d)', f): return None if 'vertical' in f else 'dsub'
    if 'horizontal' in f and f.startswith(('pinheader', 'pin_header', 'pinsocket', 'pin_socket', 'idc-header', 'to-92')): return None   # lying down
    if f.startswith(('pinheader', 'pin_header')): return 'header'
    if f.startswith(('pinsocket', 'pin_socket')): return 'socket'
    if f.startswith('idc-header'): return 'idc'
    if f.startswith('to-92'): return 'to92'
    return None

def package(ref, fp, pads):
    """pads may carry their size: (x, y, through_hole, w, h). Small round surface dots beside bigger pads are
    fiducials, alignment marks with no lead, and do not count."""
    if pads and all(len(p) >= 5 for p in pads):
        big = [p for p in pads if p[2] or max(p[3], p[4]) > 1.0 or abs(p[3] - p[4]) > 0.1 * max(p[3], p[4])]   # round dots only
        if big and len(pads) - len(big) <= 4 and all(max(p[3], p[4]) >= 1.4 for p in big): pads = big
    pads = [p[:3] for p in pads]
    f = (fp or '').lower(); pre = re.match(r'[A-Za-z]*', ref).group(0).upper()
    n = len(pads); th = all(p[2] for p in pads); smd = not any(p[2] for p in pads)
    fam = _family(f)
    if fam in ('plcc', 'qfp') and ('socket' in f or 'tht' in f): return None   # a socket for one: drawn as a box
    r = rows(pads) if n >= 4 else None
    if fam == 'dip' or fam is None and pre in CHIPS:
        if r and th and abs(r[0] - 2.54) <= E and any(abs(r[1] - w) <= 0.15 for w in DIP_WIDTHS): return 'dip'
        if fam: return None
    if fam == 'so' or fam is None and pre in CHIPS + ('D',):   # diodes and references in SO packages too
        if r and smd and 0.4 <= r[0] <= 1.3 and r[2] >= (2 if fam else 4): return 'so'
        # a footprint named with its pin count may be drawn a little crooked (Sprint files): 0.15 mm is still that package
        m = re.search(r'\d+', f) if fam else None
        if m and int(m.group(0)) == n and smd and (r := rows(pads, 0.15)) and 1.1 <= r[0] <= 1.4: return 'so'
        if fam: return None
    if fam in ('plcc', 'qfp') or fam is None and pre in CHIPS:
        p = ring(pads) if smd and n >= 12 else None
        if p and abs(p - 1.27) <= E and n in PLCC_PADS and fam != 'qfp': return 'plcc'
        if p and 0.3 <= p <= 0.85 and fam != 'plcc': return 'qfp'
        if fam: return None
    if fam == 'sot23' or fam is None and pre in ('Q', 'T', 'D', 'VR', 'U'):
        return 'sot23' if smd and sot3(pads) else None
    if fam in ('radial', 'axial'): return fam if n == 2 and th else None
    if fam == 'chip': return 'chip' if n == 2 and smd and 0.5 <= math.dist(pads[0][:2], pads[1][:2]) <= 7 else None
    if fam == 'to92': return 'to92' if n == 3 and th else None
    if not f and th and n >= 2 and pre in ('J', 'JP', 'CN', 'CON', 'RP', 'RN'):   # not P, X or HY: modules and crystals use those too   # no name at all: a tenth-inch pin grid
        one = _line(pads)
        if pre in ('RP', 'RN'): return 'sip' if one and abs(one - 2.54) <= E and n >= 4 else None
        if one and abs(one - 2.54) <= E or (r := rows(pads)) and abs(r[0] - 2.54) <= E and abs(abs(r[1]) - 2.54) <= E: return 'header'
        return None
    if fam in ('header', 'socket', 'idc') and pre not in CONNECTORS: return None
    if fam in ('dsub', 'header', 'socket', 'idc'): return fam if th and n >= 1 else None
    return None
