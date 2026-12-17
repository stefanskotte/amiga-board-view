"""Read Gerber (RS-274X) copper layers and draw them into a bitmap.

Covers the subset Sprint-Layout writes: %FS (leading zeros omitted, absolute), %MO, apertures C, R and O, D01/D02/D03,
G01 linear, G02/G03 arcs with G75 (multi-quadrant), regions G36/G37 and polarity %LPD%/%LPC%. Anything else is refused,
so a file that uses more is never drawn half right. Coordinates come out in mm with y up, as in the file.
"""
import math, re
from dataclasses import dataclass, field

class GerberError(Exception): pass

@dataclass
class Layer:
    ops: list = field(default_factory=list)   # (dark: bool, kind, data): 'flash' (ap, x, y), 'stroke' (ap, pts), 'region' (pts)
    apertures: dict = field(default_factory=dict)
    flashes: list = field(default_factory=list)   # (x, y) of every flash, macros included: pad centres

    def box(self):
        xs, ys = [], []
        for _, kind, d in self.ops:
            pts = [(d[1], d[2])] if kind == 'flash' else (d[1] if kind == 'stroke' else [q for c in d for q in c])
            for x, y in pts: xs.append(x); ys.append(y)
        return (min(xs), min(ys), max(xs), max(ys)) if xs else None

COORD = re.compile(r'([XYIJ])([+-]?\d+)')
AP = re.compile(r'ADD(\d+)([A-Za-z_.$][\w.$]*),?(.*)')

def _expr(e, v):
    """A macro expression: numbers, $n variables, + - x / and brackets (as the Gerber standard allows)."""
    e = re.sub(r'\$(\d+)', lambda m: repr(v.get(int(m.group(1)), 0.0)), e).replace('x', '*').replace('X', '*')
    if not re.fullmatch(r'[0-9.+\-*/() ]*', e) or '**' in e: raise GerberError(f'unsupported macro expression {e}')
    try: return float(eval(e, {'__builtins__': {}}, {})) if e.strip() else 0.0
    except (ArithmeticError, SyntaxError, ValueError) as x: raise GerberError(f'macro expression {e}: {x}')

def _macro_parts(body, params, unit):
    """A macro aperture flashed at (0, 0): its primitives as (dark, rings) in mm. KiCad's primitives only:
    1 circle, 4 outline, 5 polygon, 20 vector line, 21 centre line."""
    v = {i + 1: p for i, p in enumerate(params)}; out = []
    def rot(pts, a):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        return [(x * c - y * s, x * s + y * c) for x, y in pts]
    for line in body:
        if line.startswith('0'): continue   # a comment
        if line.startswith('$'):
            k, e = line[1:].split('=', 1); v[int(k)] = _expr(e, v); continue
        f = [_expr(t, v) for t in line.split(',')]
        if len(f) < 2: raise GerberError(f'a macro part with too few numbers: {line}')
        code = int(f[0]); on = f[1] >= 0.5; q = f[2:]
        if not on: raise GerberError(f'a macro part with exposure off (primitive {code}) is not supported')
        if code == 1:
            d, cx, cy = q[0], q[1], q[2]; a = q[3] if len(q) > 3 else 0
            ring = [(cx + d / 2 * math.cos(2 * math.pi * k / 32), cy + d / 2 * math.sin(2 * math.pi * k / 32)) for k in range(32)]
        elif code == 4:
            n = int(q[0]); ring = [(q[1 + 2 * k], q[2 + 2 * k]) for k in range(n + 1)]; a = q[3 + 2 * n]
        elif code == 5:
            n, cx, cy, d, a = int(q[0]), q[1], q[2], q[3], q[4]
            ring = [(cx + d / 2 * math.cos(2 * math.pi * k / n), cy + d / 2 * math.sin(2 * math.pi * k / n)) for k in range(n)]
        elif code == 20:
            w, x1, y1, x2, y2, a = q[:6]; L = math.hypot(x2 - x1, y2 - y1) or 1.0
            nx, ny = -(y2 - y1) / L * w / 2, (x2 - x1) / L * w / 2
            ring = [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]
        elif code == 21:
            w, h, cx, cy, a = q[:5]
            ring = [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
        else: raise GerberError(f'unsupported macro primitive {code}')
        out.append((on, [(x * unit, y * unit) for x, y in rot(ring, a)]))
    return out

def _macro(body, params, unit):
    try: return _macro_parts(body, params, unit)
    except IndexError: raise GerberError('a macro part with too few numbers')

def _arc(sx, sy, ex, ey, cx, cy, cw):
    r = math.hypot(sx - cx, sy - cy)
    a0, a1 = math.atan2(sy - cy, sx - cx), math.atan2(ey - cy, ex - cx)
    if cw:
        while a1 >= a0: a1 -= 2 * math.pi
    else:
        while a1 <= a0: a1 += 2 * math.pi
    n = max(8, int(abs(a1 - a0) * max(r, 0.01) / 0.05))   # a point every 0.05 mm of arc
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(1, n + 1)]

def read(text):
    L = Layer(); scale = None; unit = None; dark = True; ap = None
    macros = {}; x = y = 0.0; interp = 'G01'; quadrant = None; region = None; contour = []; path = []
    def flush():
        nonlocal path
        if len(path) > 1: L.ops.append((dark, 'stroke', (ap, path)))
        path = []
    def close_contour():
        nonlocal contour
        if len(contour) > 2: region.append(contour)
        contour = []
    i, ended = 0, False
    def find(ch, at):
        k = text.find(ch, at)
        if k < 0: raise GerberError('the file ends before M02: it was cut short')
        return k
    while i < len(text):
        if text[i] in ' \r\n\t': i += 1; continue
        if text[i] == '%':
            j = find('%', i + 1)
            parts = [c for c in (re.sub(r'\s+', ' ', c).strip() for c in text[i + 1:j].split('*')) if c]
            if parts and parts[0].startswith('AM'):
                macros[parts[0][2:]] = [p.replace(' ', '') if not p.startswith('0') else p for p in parts[1:]]
                i = j + 1; continue
            for cmd in parts:
                if cmd.startswith('FS'):
                    m = re.fullmatch(r'FSLAX(\d)(\d)Y(\d)(\d)', cmd)
                    if not m: raise GerberError(f'unsupported format {cmd}')
                    scale = 10 ** int(m.group(2))
                elif cmd in ('MOMM', 'MOIN'): unit = 1.0 if cmd == 'MOMM' else 25.4
                elif cmd in ('LPD', 'LPC'): flush(); dark = cmd == 'LPD'
                elif cmd.startswith('LN') or cmd.startswith('TO') or cmd.startswith('TF') or cmd.startswith('TA') or cmd.startswith('TD') or cmd.startswith('IP'): pass
                elif cmd.startswith('AD'):
                    m = AP.fullmatch(cmd)
                    if m and m.group(2) in macros:   # kept as the macro's shapes, flashed as regions
                        L.apertures[int(m.group(1))] = ('M', _macro(macros[m.group(2)], [float(v) for v in m.group(3).split('X') if v], unit or 1.0))
                        continue
                    if not m or m.group(2) not in ('C', 'R', 'O'): raise GerberError(f'unsupported aperture {cmd}')
                    p = [float(v) * (unit or 1.0) for v in m.group(3).split('X') if v]
                    L.apertures[int(m.group(1))] = (m.group(2), p)
                else: raise GerberError(f'unsupported command %{cmd}%')
            i = j + 1; continue
        j = find('*', i); cmd = re.sub(r'\s+', '', text[i:j]); i = j + 1   # one command may span lines
        if not cmd or cmd.startswith('G04'): continue
        if cmd == 'M02': ended = True; break
        if cmd in ('G71', 'G70'): unit = unit or (1.0 if cmd == 'G71' else 25.4); continue
        if cmd in ('G74', 'G75'): quadrant = cmd; continue
        if cmd == 'G90': continue   # absolute coordinates, the only kind read here
        if cmd == 'G91': raise GerberError('incremental coordinates (G91) are not supported')
        if cmd == 'G36': flush(); region = []; contour = []; continue
        if cmd == 'G37':
            close_contour(); L.ops.append((dark, 'region', region)); region = None; continue
        m = re.fullmatch(r'G54D(\d+)|D(\d{2,})', cmd)
        if m and int(m.group(1) or m.group(2)) >= 10:
            flush(); ap = int(m.group(1) or m.group(2))
            if ap not in L.apertures: raise GerberError(f'aperture D{ap} used but not defined')
            continue
        m = re.fullmatch(r'(G0[123])?((?:[XYIJ][+-]?\d+)*)(D0[123])?', cmd)
        if not m or not (m.group(1) or m.group(2) or m.group(3)): raise GerberError(f'unsupported command {cmd}')
        if scale is None or unit is None: raise GerberError('coordinates before the format (%FS%) and unit (%MO%)')
        if m.group(1): interp = m.group(1)
        c = {k: int(v) / scale * unit for k, v in COORD.findall(m.group(2))}
        nx, ny = c.get('X', x), c.get('Y', y)
        d = m.group(3)
        if d is None:
            if 'X' in c or 'Y' in c: raise GerberError(f'coordinates without an operation (D01/D02/D03): {cmd}')
            continue
        if d == 'D02':
            if region is not None: close_contour(); contour = [(nx, ny)]
            else: flush()
        elif d == 'D03':
            if region is not None: raise GerberError('a flash inside a region')
            if ap is None: raise GerberError('a flash with no aperture selected')
            flush(); L.flashes.append((nx, ny))
            if L.apertures[ap][0] == 'M':   # a macro: its shapes as regions, each dark or clear within the layer's polarity
                for on, ring in L.apertures[ap][1]: L.ops.append((dark if on else not dark, 'region', [[(nx + a, ny + b) for a, b in ring]]))
            else: L.ops.append((dark, 'flash', (ap, nx, ny)))
        else:
            if interp == 'G01': seg = [(nx, ny)]
            else:
                if quadrant != 'G75': raise GerberError('an arc in single-quadrant mode (G74) is not supported')
                seg = _arc(x, y, nx, ny, x + c.get('I', 0.0), y + c.get('J', 0.0), interp == 'G02')
            if region is not None:
                if not contour: contour = [(x, y)]
                contour += seg
            else:
                if ap is None: raise GerberError('a stroke with no aperture selected')
                if L.apertures[ap][0] == 'M': raise GerberError('a stroke drawn with a macro aperture')
                if not path: path = [(x, y)]
                path += seg
        x, y = nx, ny
    if not ended: raise GerberError('the file ends before M02: it was cut short')
    flush()
    if region is not None: raise GerberError('a region (G36) is never closed (G37)')
    return L

def raster(layer, box, px):
    """The layer drawn as a numpy bool array over box (x0, y0, x1, y1) in mm, px mm per pixel; row 0 is the top (y1)."""
    import numpy as np
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = box
    W, H = int(math.ceil((x1 - x0) / px)), int(math.ceil((y1 - y0) / px))
    img = Image.new('1', (W, H), 0); dr = ImageDraw.Draw(img)
    P = lambda x, y: ((x - x0) / px, (y1 - y) / px)
    def disc(x, y, d, f):
        cx, cy = P(x, y); r = d / 2 / px
        dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=f)
    def rect(x, y, w, h, f):
        (ax, ay), (bx, by) = P(x - w / 2, y + h / 2), P(x + w / 2, y - h / 2)
        dr.rectangle((ax, ay, bx, by), fill=f)
    def shape(a, x, y, f):
        kind, p = layer.apertures[a]
        if kind == 'C': disc(x, y, p[0], f)
        elif kind == 'R': rect(x, y, p[0], p[1], f)
        else:   # obround: a rectangle with round ends
            w, h = p[0], p[1]; d = min(w, h)
            rect(x, y, w - d if w > h else w, h - d if h > w else h, f)
            disc(x - (w - d) / 2, y - (h - d) / 2, d, f); disc(x + (w - d) / 2, y + (h - d) / 2, d, f)
    for dark, kind, d in layer.ops:
        f = 1 if dark else 0
        if kind == 'flash': shape(d[0], d[1], d[2], f)
        elif kind == 'region':
            for c in d:
                if len(c) > 2: dr.polygon([P(*q) for q in c], fill=f)
        else:
            a, pts = d; k, p = layer.apertures[a]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                if k == 'C':
                    w = p[0] / px
                    dr.line([P(ax, ay), P(bx, by)], fill=f, width=max(1, int(round(w))))
                    disc(ax, ay, p[0], f); disc(bx, by, p[0], f)
                else:   # a rectangle dragged along the segment: the hull of its corners at both ends
                    w, h = p[0] / 2, p[1] / 2
                    pts8 = [(ax + sx * w, ay + sy * h) for sx in (-1, 1) for sy in (-1, 1)] + [(bx + sx * w, by + sy * h) for sx in (-1, 1) for sy in (-1, 1)]
                    dr.polygon([P(*q) for q in _hull(pts8)], fill=f)
    return np.array(img, dtype=bool)

def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3: return pts
    def half(seq):
        h = []
        for p in seq:
            while len(h) > 1 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0: h.pop()
            h.append(p)
        return h
    lo, hi = half(pts), half(pts[::-1])
    return lo[:-1] + hi[:-1]
