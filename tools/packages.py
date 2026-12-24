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
# part prefixes that an X may stand before: on Commodore's boards XU9, XC1 or XRP901 is a second or optional place for a
# part, which may be empty (X followed by a digit, X1, is a connector)
OWN = ('U', 'IC', 'C', 'R', 'RP', 'RN', 'D', 'Q', 'J', 'JP', 'TC', 'VC', 'Y', 'BT', 'CN', 'TP', 'MT', 'L', 'FB', 'E')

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
    if re.match(r'(r_axial|cp?_axial|l_axial|ferrite_axial|d_do-)', f): return None if 'vertical' in f else 'axial'
    if re.fullmatch(r'([rcl]_)?(0402|0603|0805|1206|1210|1812|2010|2512)(_\d+metric)?', f): return 'chip'
    if re.match(r'(dsub|d-sub|db_?\d)', f): return None if 'vertical' in f else 'dsub'
    if 'horizontal' in f and f.startswith(('pinheader', 'pin_header', 'pinsocket', 'pin_socket', 'idc-header', 'to-92')): return None   # lying down
    if f.startswith(('pinheader', 'pin_header')): return 'header'
    if f.startswith(('pinsocket', 'pin_socket')): return 'socket'
    if f.startswith('idc-header'): return 'idc'
    if f.startswith('to-92'): return 'to92'
    if f.startswith('oscillator_dip'): return 'osc'
    return None

def alternate(ref):
    """True for an alternative or optional place (XU9, XC1, XRP901): an X before a part's own prefix and number."""
    m = re.match(r'X([A-Z]+)\d', ref)
    return bool(m) and m.group(1) in OWN

def prefix(ref):
    """The reference's letters, without the X of an alternative place: 'XU9' -> 'U'."""
    pre = re.match(r'[A-Za-z]*', ref).group(0).upper()
    return pre[1:] if alternate(ref.upper()) else pre

def unfitted(parts, fitted):
    """Alternative places that the board's own parts list does not show as fitted lie flat, as an empty footprint: their
    body gets height 0, so the 3D view draws no box there. parts: boards.json parts (ref, ..., body); fitted: the board's
    list. Returns the references laid flat. A fitted entry that is not an alternative place on the board is an error."""
    alts = {p[0] for p in parts if alternate(p[0])}
    for r in fitted:
        if r not in alts: raise ValueError(f'fitted: {r} is not an alternative place (X before a part reference) on this board')
    out = []
    for p in parts:
        if p[0] in alts and p[0] not in fitted and len(p) > 5 and p[5]:
            p[5] = p[5][:6] + [0, 'flat']; out.append(p[0])
    return out

def fingers(parts):
    """References of card edge fingers: a connector whose surface contacts (10 spots or more, in one straight row) each
    share their spot with another contact, of the part itself or of a part on the other face. Two contacts in one spot
    can only be on the two faces of the board, so nothing stands there. parts: boards.json parts, pads
    [pin, x, y, w, h, angle, shape, layer, net]."""
    spot = {}
    for p in parts:
        for q in p[3]:
            if q[7] != 2: spot.setdefault((q[1], q[2]), []).append(p[0])
    out = []
    for p in parts:
        pre = re.match(r'[A-Za-z]*', p[0]).group(0).upper()
        if pre not in ('P', 'CN', 'J', 'CON', 'EDGE') or not p[3] or any(q[7] == 2 for q in p[3]): continue
        at = {(q[1], q[2]) for q in p[3]}
        if len(at) < 10 or any(len(spot[s]) < 2 for s in at): continue
        if any(len(_groups([c[k] / 100 for c in at])) == 1 for k in (0, 1)): out.append(p[0])   # one straight row (a key may break the pitch)
    return out

def package(ref, fp, pads):
    """pads may carry their size: (x, y, through_hole, w, h). Small round surface dots beside bigger pads are
    fiducials, alignment marks with no lead, and do not count."""
    if pads and all(len(p) >= 5 for p in pads):
        big = [p for p in pads if p[2] or max(p[3], p[4]) > 1.0 or abs(p[3] - p[4]) > 0.1 * max(p[3], p[4])]   # round dots only
        if big and len(pads) - len(big) <= 4 and all(max(p[3], p[4]) >= 1.4 for p in big): pads = big
    pads = [p[:3] for p in pads]
    f = (fp or '').lower(); pre = prefix(ref)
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
    if fam == 'sot23' or fam is None and pre in ('Q', 'T', 'D', 'VR', 'U') and n == 3:
        return 'sot23' if smd and sot3(pads) else None
    if fam in ('radial', 'axial'): return fam if n == 2 and th else None
    if fam == 'chip': return 'chip' if n == 2 and smd and 0.5 <= math.dist(pads[0][:2], pads[1][:2]) <= 7 else None
    if fam == 'to92': return 'to92' if n == 3 and th else None
    if fam == 'osc' or fam is None and pre == 'OSC':   # a crystal oscillator's metal can: four pins of a DIP-14 or DIP-8
        g = rows(pads) if n == 4 and th else None
        return 'osc' if g and abs(abs(g[1]) - 7.62) <= E and any(abs(g[0] - w) <= E for w in (7.62, 15.24)) else None
    if fam is None and pre in ('EMI', 'E') and n == 3 and th and (one := _line(pads)) and abs(one - 2.54) <= E: return 'emi'
    # a ferrite bead, a diode (CR, Commodore's name) or an EMI part on two leads 7.5 mm or more apart lies between them:
    # parts that stand up have their leads 5 mm apart or less. Not a fuse (polyfuses stand on 7.5 mm)
    if fam is None and pre in ('FB', 'CR', 'E') and n == 2 and th and math.dist(pads[0][:2], pads[1][:2]) >= 7.5: return 'axial'
    # resistors and diodes too (21 December 2026): on every board here a two-lead resistor or diode 7.5 mm or more apart
    # is a lying part (KiCad R_Axial, D_DO-35/41). A capacitor lies only on 12.7 mm leads: box and disc capacitors stand
    # on 5, 7.5, 10 (or 10.16 on an inch grid), 15 and 22.5 mm, and no box has a 12.7 mm pitch
    if fam is None and pre in ('R', 'D') and n == 2 and th and math.dist(pads[0][:2], pads[1][:2]) >= 7.5: return 'axial'
    if fam is None and pre == 'C' and n == 2 and th and abs(math.dist(pads[0][:2], pads[1][:2]) - 12.7) <= 0.1: return 'axial'
    if fam is None and pre in ('TC', 'VC') and n == 2 and th and 4.5 <= math.dist(pads[0][:2], pads[1][:2]) <= 5.6: return 'trimmer'
    if fam is None and pre == 'CP' and th and n >= 4 and (one := _line(pads)) and abs(one - 2.54) <= E: return 'sip'   # a capacitor pack
    if not f and th and n >= 2 and pre in ('J', 'JP', 'CN', 'CON', 'RP', 'RN'):   # not P, X or HY: modules and crystals use those too   # no name at all: a tenth-inch pin grid
        one = _line(pads)
        if pre in ('RP', 'RN'): return 'sip' if one and abs(one - 2.54) <= E and n >= 4 else None
        if one and abs(one - 2.54) <= E or (r := rows(pads)) and abs(r[0] - 2.54) <= E and abs(abs(r[1]) - 2.54) <= E: return 'header'
        return None
    if fam in ('header', 'socket', 'idc') and pre not in CONNECTORS: return None
    if fam in ('dsub', 'header', 'socket', 'idc'): return fam if th and n >= 1 else None
    return None

# --- places whose shape needs more than the pads: the part's value and nets, or the board's edge (21 December 2026) ---

GROUND = re.compile(r'(A|D)?(GND|GROUND)A?|VSS|0V', re.I)
CAP = re.compile(r'\d+(\.\d+)?\s*[pnu\u00b5]F?', re.I)                  # 270p, 10n, 0.1u, 470pF
OHMS = re.compile(r'\d+(\.\d+)?\s*([kKM]|R|\s*ohms?|\u03a9)?(\s+\d+/\d+\s*W|\s*\d+(\.\d+)?\s*W)?', re.I)
BARE = re.compile(r'\d+(\.\d+)?')

def _net_name(n):
    return (n or '').split('/')[-1].lstrip('~')

def bare_ohms(parts):
    """True when a bare number is a resistance on this board: every capacitor value on it carries a unit (p, n, u),
    at least ten of them, so a value such as '68' can only be ohms (the A500+: 84 capacitor values, all with a unit)."""
    vals = [p[1].strip() for p in parts if prefix(p[0]) == 'C' and p[1].strip()]
    return len(vals) >= 10 and all(CAP.fullmatch(v) for v in vals)

def four_pad(ref, value, pads, bare):
    """An EMI filter place with a second pad 1 (KiCad EMI_Filter_Long on the A500+): pads 1, 2, 3 in a row at 2.54 mm
    and pad 1 again further out on the same line. It takes a three-terminal filter on 1, 2, 3 or a two-lead part lying
    from the far pad 1 to pad 3. The part's own value tells which: a capacitance is a filter (and its middle pad must be
    on ground), a resistance a two-lead part; anything else ('FERR': a bead, which may stand) stays a box (None).
    pads: [(name, x, y, through_hole, net name)] in mm; bare: a bare number is ohms on this board (bare_ohms)."""
    if prefix(ref) not in ('E', 'EMI', 'FB') or len(pads) != 4 or not all(p[3] for p in pads): return None
    by = {}
    for p in pads: by.setdefault(p[0], []).append(p)
    if sorted(by) != ['1', '2', '3'] or len(by['1']) != 2: return None
    two, three = by['2'][0], by['3'][0]
    near, far = sorted(by['1'], key=lambda p: math.dist(p[1:3], two[1:3]))
    if not (abs(math.dist(near[1:3], two[1:3]) - 2.54) <= E and abs(math.dist(three[1:3], two[1:3]) - 2.54) <= E): return None
    row = [near, two, three, far]
    if _line([p[1:4] for p in row[:3]]) is None or len(_groups([p[2] for p in row])) != 1 and len(_groups([p[1] for p in row])) != 1: return None
    if math.dist(far[1:3], near[1:3]) < 5: return None
    v = (value or '').strip()
    if CAP.fullmatch(v): return 'emi' if GROUND.fullmatch(_net_name(two[4])) else None
    if OHMS.fullmatch(v) and (not BARE.fullmatch(v) or bare): return 'axial'
    return None

def _cross(o, d, s):
    """How far along the ray o + t d (d a unit vector) it crosses segment s, or None."""
    (x0, y0, x1, y1), ex, ey = s, s[2] - s[0], s[3] - s[1]
    den = d[0] * ey - d[1] * ex
    if abs(den) < 1e-9: return None
    t = ((x0 - o[0]) * ey - (y0 - o[1]) * ex) / den; u = ((x0 - o[0]) * d[1] - (y0 - o[1]) * d[0]) / den
    return t if t > 0 and 0 <= u <= 1 else None

def rca(pads, outline, reach=1200):
    """The way an RCA jack's opening faces, as a unit vector, or None. pads: [(x, y)] in 0.01 mm, outline: the board's
    edge polylines. The jack's pattern: two pins 7 to 8 mm apart and a third on their centre line 3 to 5.5 mm off
    (every such part on these boards is an RCA jack: audio and composite video). The opening faces the board edge: the
    nearest edge straight out from the pins must lie towards the third pin, within `reach` (12 mm), and nearer than
    the edge in any other of the four directions (a jack in a corner is not told)."""
    if len(pads) != 3: return None
    for i in range(3):
        a, b = [pads[j] for j in range(3) if j != i]; c = pads[i]
        ab = math.dist(a, b)
        if not 700 <= ab <= 800: continue
        ux, uy = (b[0] - a[0]) / ab, (b[1] - a[1]) / ab; mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        along = (c[0] - mx) * ux + (c[1] - my) * uy; off = (c[0] - mx) * -uy + (c[1] - my) * ux
        if abs(along) > 30 or not 300 <= abs(off) <= 550: continue
        v = (-uy * math.copysign(1, off), ux * math.copysign(1, off))      # towards the third pin
        o = ((a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3)
        segs = [(pl[k], pl[k + 1], pl[k + 2], pl[k + 3]) for pl in outline for k in range(0, len(pl) - 3, 2)]
        def hit(d):
            ts = [t for s in segs if (t := _cross(o, d, s)) is not None]
            return min(ts) if ts else math.inf
        out = hit(v)
        if out > reach or any(hit(d) <= out for d in ((-v[0], -v[1]), (ux, uy), (-ux, -uy))): return None
        return (round(v[0], 6) + 0.0, round(v[1], 6) + 0.0)
    return None

def _segs(outline):
    return [(pl[k], pl[k + 1], pl[k + 2], pl[k + 3]) for pl in outline for k in range(0, len(pl) - 3, 2)]

def pcmcia(pads, outline, reach=9000):
    """The way a PCMCIA card slot opens, as [dx, dy] from the middle of its pins to the board edge (0.01 mm), or None.
    pads: [(x, y, size)] in 0.01 mm. The pattern of the 68-pin header: 68 small pins in four parallel lines of 17,
    2.54 mm apart along each line, the lines 1.5 to 2.2 mm apart, and up to two bigger mounting holes. The card goes in
    across the lines, from the nearer of the two board edges straight out from them, within a card's length (86 mm)."""
    small = [p for p in pads if p[2] < 250]
    if len(small) != 68 or len(pads) - 68 > 2: return None
    for a, b in ((0, 1), (1, 0)):
        lines = _groups([p[a] / 100 for p in small])
        if len(lines) != 4 or any(n != 17 for _, n in lines): continue
        gaps = [lines[i + 1][0] - lines[i][0] for i in range(3)]
        if not all(1.5 <= g <= 2.2 for g in gaps): continue
        if not all((pt := _even([p[b] / 100 for p in small if abs(p[a] / 100 - c) <= E], 0.1)) and abs(pt - 2.54) <= 0.1 for c, _ in lines): continue
        o = (sum(p[0] for p in small) / 68, sum(p[1] for p in small) / 68); S = _segs(outline)
        def hit(d):
            ts = [t for sg in S if (t := _cross(o, d, sg)) is not None]
            return min(ts) if ts else math.inf
        d = (1.0, 0.0) if a == 0 else (0.0, 1.0)
        t1, t2 = hit(d), hit((-d[0], -d[1]))
        t, sgn = (t1, 1) if t1 < t2 else (t2, -1)
        if t > reach or t1 == t2: return None
        return [round(sgn * d[0] * t), round(sgn * d[1] * t)]
    return None

# --- electrolytic capacitors (23 December 2026) ---

# not the 5U of the dielectric Z5U; .22uF is 0.22
UF = re.compile(r'(?<![A-Z\d.])(\d*\.?\d+)\s*[u\u00b5]F?\b', re.I)
POS = re.compile(r'\+|(VCC|VDD)$|\d+V', re.I)
NEG = re.compile(r'-(\d|A?V)', re.I)
# an SMD can's case by the length over its two pads (mm): (up to, can diameter, base side, height). The lands of KiCad's
# CP_Elec footprints: 6.2 over the pads for a 4 mm can, 7.4 for 5, 8.9 for 6.3, 10 to 11.4 for 8, 12 for 10
CANS = ((6.8, 4, 4.3, 5.8), (8, 5, 5.3, 5.8), (10, 6.3, 6.6, 5.8), (11.8, 8, 8.3, 10.2), (99, 10, 10.3, 10.2))

def microfarads(value):
    """A capacitor's value in microfarads when it is written in them ('470uF 16V'), else None."""
    m = UF.search(value or ''); return float(m.group(1)) if m else None

def can_diameter(uf):
    """The usual diameter (mm) of a radial electrolytic of this many microfarads at 10 to 50 V, where the board prints none."""
    return 5 if uf <= 22 else 6.3 if uf <= 47 else 8 if uf <= 100 else 10

def _level(net):
    n = _net_name(net); return 0 if NEG.match(n) else 1 if re.fullmatch(r'(A|D)?(GND|GROUND)A?|GND_\w+|VSS|0V|EARTH', n, re.I) else 2 if POS.match(n) else None

def printed_plus(lines, a, b):
    """Which of an SMD electrolytic's two pads (0 or 1) its printed outline marks as plus: the outline is the can's square
    base, and the base has its two corners cut off at the plus end. None when no outline shows it. a, b: the pads' middles
    (0.01 mm), lines: the part's silkscreen polylines."""
    L = math.dist(a, b); ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L; mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2; best = (0, 0)
    for l in lines:
        pts = [((x - mx) * ux + (y - my) * uy, (y - my) * ux - (x - mx) * uy) for x, y in zip(l[0::2], l[1::2])]; n = [0, 0]
        for p, q in zip(pts, pts[1:]):
            du, dv = abs(p[0] - q[0]), abs(p[1] - q[1])
            if 60 <= du <= 300 and 60 <= dv <= 300 and 0.7 < du / dv < 1.4: n[p[0] + q[0] > 0] += 1
        if sum(n) > sum(best): best = tuple(n)
    return None if best[0] == best[1] else int(best[1] > best[0])

def printed_circle(lines, c):
    """The diameter (0.01 mm) of a circle printed round the point c, or None."""
    for l in lines:
        r = [math.dist(p, c) for p in zip(l[0::2], l[1::2])]
        if len(r) >= 12 and max(r) >= 200 and max(r) - min(r) <= 0.04 * max(r) + 8: return 2 * max(r)
    return None

def electrolytic(ref, value, pads, lines, nets, known=False):
    """(kind, diameter, base side, height, plus) of an aluminium electrolytic, mm, or None for any other part.
    'can': the surface mount can. Its two pads lie end to end, long and narrow, 4 mm or more apart; tantalums and trimmers
    have broad pads. 'radial': the standing can on two leads, told by a circle printed round it or a value of 4.7 uF or
    more (or CE, the A4000T's reference for electrolytics); a trimmer or a small value in a circle is not one.
    plus: the index of the plus pad, from the printed outline and the nets; None when neither tells or they disagree.
    known: the footprint's name already says it is a polarised radial can, whose pin 1 is plus (KiCad's CP_Radial)."""
    pre = prefix(ref)
    if pre not in ('C', 'CE', 'EC') or len(pads) != 2 or re.search(r'\bTAN', value or '', re.I): return None
    a, b = pads; A, B = a[1:3], b[1:3]; gap = math.dist(A, B); uf = microfarads(value)
    if gap <= 0 or (a[7] == 2) != (b[7] == 2): return None
    lv = [_level(nets[p[8]]) if p[8] is not None and p[8] >= 0 else None for p in pads]
    wired = None if None in lv or lv[0] == lv[1] else int(lv[1] > lv[0])
    if a[7] != 2:
        t = math.atan2(B[1] - A[1], B[0] - A[0]) - math.radians(a[5]); c, s = abs(math.cos(t)), abs(math.sin(t))
        along, across = a[3] * c + a[4] * s, a[3] * s + a[4] * c
        if gap < 390 or along < 1.6 * across and pre != 'CE' or uf is not None and uf < 1: return None
        _, d, side, h = next(k for k in CANS if (gap + along) / 100 <= k[0])
        plus = printed_plus(lines, A, B)
        return ('can', d, side, h, plus if wired is None else wired if plus in (None, wired) else None)
    if not 190 <= gap <= 770: return None
    ring = printed_circle(lines, ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2))
    small = bool((value or '').strip()) and CAP.match(value.strip()) and (uf is None or uf < 1)
    if not known and (small or not (ring and ring >= max(480, gap + 200) or uf is not None and uf >= 4.7 or pre == 'CE')): return None
    d = round(ring / 100, 2) if ring else can_diameter(uf) if uf else 10
    if wired is None and known: wired = next((i for i, p in enumerate(pads) if str(p[0]) == '1'), None)
    return ('radial', d, d, 16.0 if uf and uf >= 1000 and d >= 8 else 11.0 if d < 7 else 11.5 if d < 9 else 12.5 if d <= 11 else 20.0, wired)

def _set_can(p, e):
    """Put an electrolytic's shape on its part's body: a square over the can (kept when the footprint already drew one),
    the height, the kind, and where the plus lead is, as a vector from the can's middle to the plus pad."""
    kind, d, side, h, plus = e; P, body = p[3], p[5]
    a, b = P[0][1:3], P[1][1:3]; mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    if kind == 'can' or body[7] != 'radial':
        g = math.dist(a, b); ux, uy = (b[0] - a[0]) / g * side * 50, (b[1] - a[1]) / g * side * 50
        body = [round(v) for v in (mx - ux + uy, my - uy - ux, mx + ux + uy, my + uy - ux, mx + ux - uy, my + uy + ux)] + [round(h * 100)]
    p[5] = body[:7] + ['radial', kind] + ([[round(P[plus][1] - mx), round(P[plus][2] - my)]] if plus is not None else [])

# --- chip resistors, ceramic capacitors and ferrite beads (23 December 2026) ---

# the case by its two lands (mm): (middle to middle from, to, breadth from, to, case). The A4000's parts list prints the
# case of its parts, and each has its own lands; the other boards use the same ones, KiCad's 0603 lands are 1.55 to 1.75
CASES = ((1.4, 1.9, 0.7, 1.15, '0603'), (2.3, 2.7, 0.9, 1.6, '0805'), (3.1, 3.6, 0.9, 2.15, '1206'), (3.1, 3.6, 2.15, 2.6, '1210'),
         (4.3, 4.7, 2.4, 3.4, '1812'), (6.0, 6.7, 2.4, 3.3, '2512'))
SIZE = {'0603': (1.6, 0.8), '0805': (2.0, 1.25), '1206': (3.2, 1.6), '1210': (3.2, 2.5), '1812': (4.5, 3.2), '2512': (6.3, 3.2)}
THICK = {'res': {'0603': 0.45, '0805': 0.5, '1206': 0.55, '1210': 0.55, '1812': 0.55, '2512': 0.6},
         'ceramic': {'0603': 0.8, '0805': 0.9, '1206': 1.1, '1210': 1.5, '1812': 1.6, '2512': 1.8},
         'bead': {'0603': 0.8, '0805': 0.9, '1206': 1.1, '1210': 1.3, '1812': 1.5, '2512': 1.6}}
IS_CAP = re.compile(r'\d\s*[pnu\u00b5](F?\b|\d)|[pnu\u00b5]F|capacitor', re.I)
IS_OHM = re.compile(r'resistor|ohm|[\u03a9\u2126]|^\s*\d+([.,]\d+)?\s*([kKmMR].*)?$', re.I)
IS_BEAD = re.compile(r'ferrite|bead|^\s*FB', re.I)

def chip(ref, value, pads):
    """(kind, length, width, thickness) in mm of a two-pad surface mount chip, or None for any other part.
    kind: 'res', 'ceramic' or 'bead'. A value that says what the part is goes first, then the reference; Commodore's E
    parts come in pairs, E112R and E112C: the C is a capacitor on every board with values (758 of 758), the R a resistor or
    a bead, so an E or ER without a value is a plain 'chip'. A tantalum (tantalum) is
    not a chip: the owner, 23 December 2026: "There's only a few and tantalum's on cd32, no where else". The case comes from the lands (CASES)."""
    pre = prefix(ref)
    if pre not in ('R', 'RX', 'ER', 'E', 'EMI', 'C', 'EC', 'FB') or len(pads) != 2 or any(q[7] == 2 for q in pads): return None
    v = (value or '').strip(); a, b = pads; gap = math.dist(a[1:3], b[1:3]) / 100
    t = math.atan2(b[2] - a[2], b[1] - a[1]) - math.radians(a[5])
    broad = (a[3] * abs(math.sin(t)) + a[4] * abs(math.cos(t))) / 100
    case = next((c for g0, g1, w0, w1, c in CASES if g0 <= gap <= g1 and w0 <= broad <= w1), None)
    if not case or re.search(r'\bTAN', v, re.I): return None
    if pre == 'FB' or IS_BEAD.search(v): kind = 'bead'
    elif IS_CAP.search(v): kind = 'ceramic'
    elif IS_OHM.search(v) and not (BARE.fullmatch(v) and pre in ('C', 'EC')): kind = 'res'   # a bare number on a capacitor is not ohms
    elif v and not BARE.fullmatch(v): return None              # a value that says something else
    elif pre == 'E' and re.fullmatch(r'X?E\d+C', ref): kind = 'ceramic'
    else: kind = {'R': 'res', 'RX': 'res', 'C': 'ceramic', 'EC': 'ceramic'}.get(pre, 'chip')
    if kind == 'res' and case == '1210': case = '1206'          # the A4000 list has a 1206 resistor on the wide lands
    return (kind, *SIZE[case], THICK.get(kind, THICK['bead'])[case])

def set_chip(p):
    """Give a part its chip's true size and kind where chip() tells; True when it did. p: a boards.json part."""
    if len(p) < 6 or not p[5] or not p[5][6] > 0 or len(p[5]) > 8 and p[5][8] not in CHIP_KINDS: return False
    e = chip(p[0], p[1], p[3])
    if not e:
        if len(p[5]) > 8 and p[5][8] != 'chip': p[5] = p[5][:8] + ['chip']   # an added value took back what the reference said
        return False
    kind, L, W, h = e; a, b = p[3][0][1:3], p[3][1][1:3]; g = math.dist(a, b); mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    ux, uy, vx, vy = (b[0] - a[0]) / g * L * 50, (b[1] - a[1]) / g * L * 50, -(b[1] - a[1]) / g * W * 50, (b[0] - a[0]) / g * W * 50
    p[5] = [round(v) for v in (mx - ux - vx, my - uy - vy, mx + ux - vx, my + uy - vy, mx + ux + vx, my + uy + vy)] + [round(h * 100), 'chip', kind]
    return True

def tantalum(p, nets):
    """Put a moulded tantalum capacitor's shape on a part's body, True when its pads can take one: two broad surface pads
    5 to 7.2 mm apart. The C case, 6.0 x 3.2 mm: measured on a photo of a CD32 Rev 3 against the pads (2.5 mm high: usual). Plus, the end with the bar, comes from the nets, as a vector from
    the middle to the plus pad; left out when they do not tell."""
    if len(p) < 6 or not p[5] or len(p[3]) != 2 or any(q[7] == 2 for q in p[3]): return False
    a, b = p[3][0][1:3], p[3][1][1:3]; g = math.dist(a, b)
    if not 500 <= g <= 720: return False
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2; cx, cy = (b[0] - a[0]) / g, (b[1] - a[1]) / g
    ux, uy, vx, vy = cx * 300, cy * 300, -cy * 160, cx * 160
    lv = [_level(nets[q[8]]) if q[8] is not None and q[8] >= 0 else None for q in p[3]]
    plus = None if None in lv or lv[0] == lv[1] else p[3][int(lv[1] > lv[0])]
    p[5] = [round(v) for v in (mx - ux - vx, my - uy - vy, mx + ux - vx, my + uy - vy, mx + ux + vx, my + uy + vy)] + [250, 'chip', 'tantalum'] \
        + ([[round(plus[1] - mx), round(plus[2] - my)]] if plus else [])
    return True

CHIP_KINDS = ('chip', 'res', 'ceramic', 'bead')

# an axial multilayer ceramic capacitor: the small dipped bead lying between two leads that Commodore used for decoupling
# (24 December 2026, a tester: "they look like big square chunky things; some of them should probably be about the same
# as the resistor next to them"). Seen on photos of an A500 Rev 8A, an A2000 Rev 6 and an A3000T: tan to yellow beads
# about 4 mm long, lying between holes 7.5 to 10.2 mm apart, beside every chip. Size: Kemet's C410 to C430 axial MLCC,
# 3.8 to 4.3 mm long and 2.3 to 2.5 mm across.
AXCAP = (4.0, 2.4, 2.6)                    # mm: body length, diameter, height over the board (the bead sits on its leads)

def axial_ceramic(ref, value, pads, short):
    """True when a capacitor place takes an axial ceramic: two through-hole pads 7.5 to 10.3 mm apart, no printed outline
    wider than 3 mm round them (`short`, the body box's short side in mm; a box film capacitor at these pitches is 4 mm or
    more wide), and no value, or a value under 1 uF (electrolytics are told first, by electrolytic())."""
    if prefix(ref) != 'C' or len(pads) != 2 or not all(q[7] == 2 for q in pads) or short > 3.0: return False
    if not 750 <= math.dist(pads[0][1:3], pads[1][1:3]) <= 1030: return False
    v = (value or '').strip(); uf = microfarads(v)
    if not v: return True
    return bool(CAP.match(v)) and (uf is None or uf < 1) and not re.search(r'\bTAN|elec', v, re.I)

def set_axial_ceramic(p):
    """The body of an axial ceramic at its true size, between its two pads."""
    L, D, h = AXCAP; a, b = p[3][0][1:3], p[3][1][1:3]; g = math.dist(a, b); mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    ux, uy, vx, vy = (b[0] - a[0]) / g * L * 50, (b[1] - a[1]) / g * L * 50, -(b[1] - a[1]) / g * D * 50, (b[0] - a[0]) / g * D * 50
    p[5] = [round(v) for v in (mx - ux - vx, my - uy - vy, mx + ux - vx, my + uy - vy, mx + ux + vx, my + uy + vy)] + [round(h * 100), 'axial', 'axcap']

# a DIP's body: about 3.3 mm of moulding on a 0.5 mm standoff (JEDEC MS-001 and MS-011: A2 3.3 nominal, A1 0.38 or
# more), so 3.8 mm over the board. In a socket (about 3 mm) the chip sits on the socket: 6.8 mm in all.
DIP_TOP, DIP_IN_SOCKET = 3.8, 6.8

def _short(b):
    return min(math.dist(b[0:2], b[2:4]), math.dist(b[2:4], b[4:6])) / 100

def refine(parts, nets, outline, slots=(), tantalums=()):
    """Kinds that need the part's value and nets or the board's edge, set on the parts' bodies: four-pad filter places
    (four_pad), chip resistors, ceramic capacitors and beads (chip), axial ceramic capacitors (axial_ceramic), DIPs' heights, electrolytic capacitors (electrolytic: surface mount and standing cans), RCA jacks (rca: a connector reference, CN, J or P) and PCMCIA card slots (pcmcia: a part whose value says
    PCMCIA, or named in slots, the board's `card_slots:`; the 68-pin SCSI connector has the same pins, so the pads alone
    do not tell). Returns {reference: kind}; a name in slots that is not a card slot's pattern is an error."""
    bare = bare_ohms(parts); out = {}
    for p in parts:
        if len(p) < 6 or not p[5] or not p[5][6] > 0: continue
        if p[0] in tantalums or prefix(p[0]) == 'C' and re.search(r'\bTAN', p[1] or '', re.I):   # board.yaml `tantalums:`, or its value says so
            if tantalum(p, nets): out[p[0]] = 'tantalum'; continue
        known = len(p[5]) == 9 and p[5][8] == 'radial'
        if known or len(p[5]) == 8 or p[5][8] == 'chip':
            if e := electrolytic(p[0], p[1], p[3], p[4], nets, known): _set_can(p, e); out[p[0]] = e[0]; continue
        if set_chip(p): out[p[0]] = p[5][8]; continue
        if p[5][7:] == ['radial', 'axial'] and len(p[3]) == 2:   # an axial electrolytic (KiCad's CP_Axial): marked as one by its plus vector
            a, b = p[3]; lv = [_level(nets[q[8]]) if q[8] is not None and q[8] >= 0 else None for q in p[3]]
            wired = None if None in lv or lv[0] == lv[1] else int(lv[1] > lv[0]); at = wired if wired is not None else next((i for i, q in enumerate(p[3]) if str(q[0]) == '1'), None)
            if at is not None: plus = p[3][at]; p[5].append([round(plus[1] - (a[1] + b[1]) / 2), round(plus[2] - (a[2] + b[2]) / 2)])
            continue
        if len(p[5]) > 8:
            if p[5][8] == 'dip': p[5][6] = round((DIP_IN_SOCKET if p[5][7] == 'socket' else DIP_TOP) * 100)
            continue
        if axial_ceramic(p[0], p[1], p[3], _short(p[5])): set_axial_ceramic(p); out[p[0]] = 'axcap'; continue
        pre = prefix(p[0]); P = p[3]; k = None
        if pre in ('E', 'EMI', 'FB') and len(P) == 4:
            k = four_pad(p[0], p[1], [(q[0], q[1] / 100, q[2] / 100, q[7] == 2, nets[q[8]] if q[8] >= 0 else '') for q in P], bare)
        elif pre in ('CN', 'J', 'P') and len(P) == 3 and rca([(q[1], q[2]) for q in P], outline):
            k = 'rca'; p[5][6] = 1250; p[5][7] = 'conn'   # an RCA jack's housing stands about 12.5 mm
        elif (p[0] in slots or 'PCMCIA' in p[1].upper()) and (v := pcmcia([(q[1], q[2], max(q[3], q[4])) for q in P], outline)):
            # a PCMCIA card slot (the owner, 21 December 2026: "the CN15 on amiga 1200 and A600 are a pcmcia card adapter"):
            # its 10th body element is the way to the board edge, where the card goes in
            k = 'pcmcia'; p[5][6] = 700; p[5][7] = 'conn'; p[5] = p[5][:8] + [k, v]; out[p[0]] = k; continue
        if k: p[5] = p[5][:8] + [k]; out[p[0]] = k
    for r in tantalums:
        if out.get(r) != 'tantalum': raise ValueError(f'tantalums: {r} is not a part with two surface pads 5 to 7.2 mm apart on this board')
    for r in slots:
        if out.get(r) != 'pcmcia': raise ValueError(f'card_slots: {r} is not a PCMCIA slot (68 pins in four lines of 17, near an edge) on this board')
    return out
