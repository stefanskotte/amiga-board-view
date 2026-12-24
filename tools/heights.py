"""Estimate a part's body height for the 3D view.

No board in sources/ carries measured heights (the A4000's footprints are anonymous PACKAGE_nnnn), so every height
here is an estimate from the footprint name, the reference prefix and the pad layout. The viewer says so.
Returns (class, height in mm). Height 0 means nothing stands on the board (mounting holes, test points)."""
import math, re
from packages import prefix

def _num(fp, key):
    m = re.search(key + r'(\d+(?:\.\d+)?)mm', fp)
    return float(m.group(1)) if m else None

def _radial(d):
    """Typical height of a radial electrolytic of diameter d mm."""
    if d is None: return 11.0
    for dia, h in ((6.3, 11.0), (8, 11.5), (10, 12.5), (13, 20.0), (16, 25.0)):
        if d <= dia: return h
    return 31.5

def _pitch(pads):
    best = 1e9
    for i, (x, y, _) in enumerate(pads):
        for (u, v, _) in pads[i + 1:]:
            d = math.hypot(x - u, y - v)
            if 0.05 < d < best: best = d
    return best if best < 1e9 else 0

def _sides(pads):
    """How many sides of the pad box have pads on them: 2 for a DIP/SOIC, 4 for a PLCC/QFP."""
    xs = [p[0] for p in pads]; ys = [p[1] for p in pads]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys); e = 0.2
    return sum(any(abs(c - lim) < e for c in cs) and sum(abs(c - lim) < e for c in cs) >= 3
               for cs, lim in ((xs, x0), (xs, x1), (ys, y0), (ys, y1)))

def estimate(ref, fp, pads, w, l):
    """ref: reference (U152), fp: footprint name, pads: [(x, y, through_hole)] in mm, w and l: the body box in mm."""
    f = fp.lower(); pre = prefix(ref)   # an alternative place (XU9) is estimated as its part (U9)
    n = len(pads); th = any(p[2] for p in pads)
    if any(k in f for k in ('mountinghole', 'fiducial', 'testpoint', 'mth-')) or pre in ('MH', 'FID', 'TP', 'H'): return ('flat', 0)
    if 'jumper' in f and not th: return ('flat', 0)
    if pre == 'JP' and n == 3 and not th and _pitch(pads) < 2.5 \
            and (len({round(p[1], 1) for p in pads}) == 1 or len({round(p[0], 1) for p in pads}) == 1): return ('flat', 0)   # three surface pads in a row: a solder jumper, nothing stands on it
    # KiCad library names say what the part is
    if 'dip-' in f or f.startswith('dip'): return ('socket', 6.0) if 'socket' in f else ('ic', 4.5)
    if 'plcc' in f: return ('ic', 4.5)
    if 'qfp' in f: return ('ic', 2.5)
    if 'tsop' in f or 'ssop' in f or 'msop' in f: return ('ic', 1.2)
    if 'soic' in f or re.match(r'so-?\d', f): return ('ic', 1.75)
    if 'sot-23' in f or 'sot23' in f: return ('ic', 1.1)
    if 'tantal' in f: return ('radial', 8.0)
    if 'cp_radial' in f or 'c_radial' in f: return ('radial', _radial(_num(fp, '_D')))
    if 'c_disc' in f: return ('film', 5.0)
    if 'c_rect' in f: return ('film', 6.5 if (_num(fp, '_L') or 0) >= 10 else 6.0)
    if 'cp_axial' in f: return ('radial', _num(fp, '_D') or 8.0)   # an electrolytic lying down
    if any(k in f for k in ('r_axial', 'c_axial', 'l_axial', 'd_do-', 'd_a-405')): return ('axial', _num(fp, '_D') or 2.5)
    if 'sip' in f: return ('sip', 5.0)
    if 'to-92' in f: return ('to92', 4.8)
    if 'to-220' in f: return ('to92', 16.0)
    if any(k in f for k in ('zorro', 'isa', 'pci', 'slot', 'edge')): return ('conn', 10.0)
    if any(k in f for k in ('dsub', 'd-sub', 'db9', 'db15', 'db23', 'db25')): return ('conn', 12.5)
    if any(k in f for k in ('rca', 'jack', 'din', 'switchcraft')): return ('conn', 12.0)
    if any(k in f for k in ('pinheader', 'pin_header', 'pinsocket', 'idc', 'header')): return ('conn', 8.5)
    if any(k in f for k in ('crystal', 'hc49', 'xtal')): return ('xtal', 4.0)
    if 'oscillator' in f: return ('xtal', 5.0)
    if any(k in f for k in ('emi', 'ferrite', 'bead')): return ('other', 3.0)
    # anonymous packages: go by the reference and the pads
    if n <= 1: return ('flat', 0)
    if not th:
        if n == 2:
            big = max(w, l)
            return ('chip', 0.6 if big <= 2.6 else 1.0 if big <= 4 else 2.0)
        if n == 3 and pre in ('Q', 'T', 'U', 'D', 'VR'): return ('ic', 1.1)
        if pre in ('U', 'IC'):
            p = _pitch(pads)
            if _sides(pads) >= 4: return ('ic', 4.5 if p >= 1.2 else 2.5)
            return ('ic', 1.75 if p >= 1.2 else 1.2)
        if pre in ('Y', 'X', 'XTAL'): return ('xtal', 1.5)
        return ('other', 2.0)
    ys = {round(p[1], 1) for p in pads}; xs = {round(p[0], 1) for p in pads}
    if n >= 20 and (len(ys) == 1 or len(xs) == 1 or max(w, l) >= 5 * min(w, l)): return ('socket', 9.0)   # a long thin row of pins: a module socket
    if pre in ('U', 'IC'): return ('ic', 4.5)
    if pre in ('R',) and n == 2: return ('axial', 2.5)
    if pre in ('D',) and n == 2: return ('axial', 2.0)
    if pre in ('C', 'CP', 'CE') and n == 2:
        if min(w, l) >= 5 and abs(w - l) < 1: return ('radial', _radial(min(w, l)))
        return ('film', 5.0)
    if pre in ('L',): return ('other', 6.0)
    if pre in ('FB', 'E', 'FL'): return ('other', 3.0)
    if pre in ('Q', 'T') and n == 3: return ('to92', 4.8)
    if pre in ('Y', 'X', 'XTAL'): return ('xtal', 4.0 if n <= 2 else 5.0)
    if pre == 'OSC': return ('xtal', 5.0)
    if pre in ('RN', 'RP', 'RA', 'RR') : return ('sip', 5.0)
    if pre in ('CN', 'J', 'P', 'JP', 'CON', 'K'): return ('conn', 10.0 if max(w, l) >= 50 else 8.5)
    if pre in ('S', 'SW'): return ('other', 6.0)
    if pre in ('BT', 'BAT', 'B'): return ('other', 8.0)
    return ('other', 3.0)
