"""Read connections from the AmigaWiki schematic PDFs (redrawn vector sheets). This part: each page's geometry.

pdftocairo -svg writes a page as paths in PDF points (the viewBox is the page's size in points, y down), the same frame
as the pdftotext -bbox word index in schematics.py. page_geometry() turns its stroked paths into straight segments
(x0, y0, x1, y1, colour, width, path) and its small green-filled circles into junction dots (x, y, r). Text glyphs (<defs>,
<symbol>, <g id="glyph...">, drawn with <use>) are skipped. STYLE says which (colour, width) pairs are wires, symbol
bodies on these sheets."""
import os, re, subprocess, tempfile
import xml.etree.ElementTree as ET

PathId = tuple[int, int]   # (index of the <path> element on the page, index of the subpath within it)
Seg = tuple[float, float, float, float, str, float, PathId]   # x0, y0, x1, y1 in points (y down), 'r,g,b' in percent
                                                             # with 1 decimal, stroke width, the path it came from
Dot = tuple[float, float, float]   # x, y, r in points

# Survey of 18 December 2026, pages 1-3 of A4000T_R4.pdf and A2000_R6.pdf, checked by eye on overlays of the parsed
# geometry on the rendered page. Counts are paths on pages 2 and 3 (page 1 of both is a cover with one thin black rule).
# Both PDFs come from the same redrawing and share one style, so STYLE is not keyed per schematic. Widths are the path's
# stroke-width attribute, in the drawing's own units: every path on a page sits under one matrix that scales the drawing
# to the page (0.43 to 0.84 on these pages), so the attribute is the same on every page while the width in points is not.
#   colour            width fill   A4000T p2/p3  A2000 p2/p3  what it is
#   0.0,26.7,0.0      1.2   none     155/142      136/131     wires: orthogonal runs; crossings without a dot stay apart
#   0.0,26.7,0.0      1.2   green     92/36        34/133     junction dots, radius 2 units (all found as dots)
#   0.0,26.7,0.0      2     none       3/3          5/3       buses: thick runs with 45-degree corners (BUS)
#   0.0,26.7,0.0      2     green      2/1        121/0       junction dots drawn heavier (A2000 p2: at capacitor pins)
#   33.3,6.7,0.0      1.2   none     307/274      239/228     symbols, one path per symbol: outline, pin stubs, gate
#                                                             arcs (curves), resistor zigzags, power and ground marks,
#                                                             off-sheet port pentagons
#   33.3,6.7,0.0      1.2   white      6/3          6/3       filled symbol bodies (IC power-unit boxes)
#   33.3,6.7,0.0      2     none      89/39       109/66      bus entries (45-degree ticks from a wire to a bus) and
#                                                             mounting-hole pin circles (MT9..: curves, the wire ends on
#                                                             the circle with no stub)
#   33.3,6.7,0.0      2     white      0/0          0/14      EMI filter bodies (A2000 p3)
#   0.0,0.0,0.0       2.4   none       1/1          1/1       the sheet frame (in no class)
#   100.0,100.0,100.0 0.8   white      2/2          2/2       page and title-block backgrounds (in no class)
# The title block and all text are glyphs (<use>), so they are never segments.
# Pin stubs share their colour, width and path with the symbol outline: they are not style-detectable on these
# sheets, so STYLE['pin'] is empty and the brown pairs are all 'body'. Task 3 tells pins by geometry and path id: a pin
# stub is an axis-aligned brown 1.2 segment that is a subpath of its own (a Seg whose PathId no other Seg shares), with
# one end touching the outline and the other end free or on a wire end, and a pin number word beside it. On A4000T p2, 394 of the 1440 brown 1.2 segments have an end on a wire end; 238 of them are
# 8.0 pt long (12 drawing units). Bus entries are brown but width 2 and diagonal, so they are never pins.
STYLE = {
    'wire': {('0.0,26.7,0.0', 1.2)},
    'body': {('33.3,6.7,0.0', 1.2), ('33.3,6.7,0.0', 2.0)},
    'pin': set(),   # not style-detectable: see above
}
BUS = {('0.0,26.7,0.0', 2.0)}   # bus runs: never joined into one net with the wires that enter them
# sheet frame, page and title-block backgrounds, and the one thin rule on each cover page. Every page of both PDFs uses
# only the pairs in STYLE, BUS and OTHER.
OTHER = {('0.0,0.0,0.0', 2.4), ('100.0,100.0,100.0', 0.8), ('0.0,0.0,0.0', 0.120146)}

NUM = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?')
TOKEN = re.compile(r'[A-Za-z]|' + NUM.pattern)
SVG = '{http://www.w3.org/2000/svg}'
DOT_MAX_R = 4.0  # points: a filled circle up to this radius is a junction dot, not a drawn symbol part
DOT_FILLS = {'0.0,26.7,0.0'}   # wire green: only circles filled in a wire colour are junction dots (not white or
                               # brown symbol parts such as inversion bubbles)
CLOSE = 1e-6   # drawing units: a subpath whose current point is this near its start is already closed

def _mul(a, b):
    """The product A.B of two SVG matrices (a, b, c, d, e, f): B applies first, so an inner transform is b."""
    a0, a1, a2, a3, a4, a5 = a; b0, b1, b2, b3, b4, b5 = b
    return (a0 * b0 + a2 * b1, a1 * b0 + a3 * b1, a0 * b2 + a2 * b3, a1 * b2 + a3 * b3,
            a0 * b4 + a2 * b5 + a4, a1 * b4 + a3 * b5 + a5)

def _transform(s):
    m = (1, 0, 0, 1, 0, 0)
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', s or ''):
        v = [float(x) for x in NUM.findall(args)]
        if name == 'matrix': t = tuple(v)
        elif name == 'translate': t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale': t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        else: raise ValueError('unsupported transform ' + name)
        m = _mul(m, t)
    return m

def _colour(s):
    """'rgb(33.332825%, 6.666565%, 0%)' or '#rrggbb' -> '33.3,6.7,0.0'; None for none or a missing paint."""
    if not s or s == 'none': return None
    if s.startswith('#'):
        h = s[1:]
        if len(h) == 3: h = ''.join(c * 2 for c in h)
        v = [int(h[i:i + 2], 16) / 2.55 for i in (0, 2, 4)]
    else:
        v = [float(x) / (1 if '%' in s else 2.55) for x in NUM.findall(s)][:3]
    return ','.join(f'{x:.1f}' for x in v)

def _subpaths(d):
    """Path data -> list of subpaths, each a list of ('L', p0, p1) or ('C', p0, p3) pieces in the path's own frame."""
    out, cur, pos, start, cmd = [], None, (0.0, 0.0), (0.0, 0.0), None
    toks = TOKEN.findall(d); i = 0
    def num():
        nonlocal i; i += 1; return float(toks[i - 1])
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]; i += 1
            if cmd.upper() not in 'MLHVCZ': raise ValueError('unsupported path command ' + cmd)
        if cmd is None: raise ValueError('path data without a command')
        rel = cmd.islower(); c = cmd.upper()
        ox, oy = pos if rel else (0.0, 0.0)
        if c == 'Z':
            if cur is not None and max(abs(pos[0] - start[0]), abs(pos[1] - start[1])) > CLOSE:
                cur.append(('L', pos, start))
            pos = start; cmd = None
            continue
        if c == 'M':
            pos = start = (ox + num(), oy + num()); cur = []; out.append(cur)
            cmd = 'l' if rel else 'L'  # further pairs after M are line-tos
        elif c == 'L':
            p = (ox + num(), oy + num()); cur.append(('L', pos, p)); pos = p
        elif c == 'H':
            p = ((pos[0] if rel else 0.0) + num(), pos[1]); cur.append(('L', pos, p)); pos = p
        elif c == 'V':
            p = (pos[0], (pos[1] if rel else 0.0) + num()); cur.append(('L', pos, p)); pos = p
        elif c == 'C':
            num(); num(); num(); num(); p = (ox + num(), oy + num()); cur.append(('C', pos, p)); pos = p
    return out

def _apply(m, p): return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])

def _dot(pieces, m):
    """A closed run of curves (cairo writes a circle as Beziers between its extreme points) small enough to be a
    junction dot -> (x, y, r) in points, else None."""
    if not pieces or any(k != 'C' for k, _, _ in pieces): return None
    pts = [_apply(m, p) for _, a, b in pieces for p in (a, b)]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if w <= 0 or abs(w - h) > 0.1 * max(w, h) or w / 2 > DOT_MAX_R: return None
    return (round((max(xs) + min(xs)) / 2, 2), round((max(ys) + min(ys)) / 2, 2), round((w + h) / 4, 2))

def page_geometry(svg):
    """One page's SVG (from pdftocairo -svg) -> (segments, dots) in points, y down. A segment is each straight piece of
    a stroked path; curves are never segments, only dot candidates (a filled, closed, small circle)."""
    segs, dots, n = [], [], [0]
    def walk(e, m, inh):
        tag = e.tag.replace(SVG, '')
        if tag in ('defs', 'symbol', 'clipPath', 'mask', 'pattern') or (tag == 'g' and (e.get('id') or '').startswith('glyph')):
            return
        m = _mul(m, _transform(e.get('transform')))
        a = dict(inh)
        for k in ('stroke', 'stroke-width', 'fill'):
            if e.get(k) is not None: a[k] = e.get(k)
        if tag == 'path':
            stroke, fill = _colour(a.get('stroke')), _colour(a.get('fill', 'rgb(0%,0%,0%)'))
            width = float(a.get('stroke-width', 1))
            pid = n[0]; n[0] += 1
            for si, sub in enumerate(_subpaths(e.get('d', ''))):
                dot = _dot(sub, m) if fill in DOT_FILLS else None
                if dot: dots.append(dot); continue
                if stroke is None: continue
                for k, p, q in sub:
                    if k != 'L': continue
                    (x0, y0), (x1, y1) = _apply(m, p), _apply(m, q)
                    if (x0, y0) != (x1, y1):
                        segs.append((round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3), stroke, width, (pid, si)))
        for c in e: walk(c, m, a)
    walk(ET.fromstring(svg.encode() if isinstance(svg, str) else svg), (1, 0, 0, 1, 0, 0), {})
    return segs, dots

def svg_pages(pdf):
    """Each page of the PDF as SVG text, from pdftocairo -svg (one run per page)."""
    info = subprocess.run(['pdfinfo', pdf], check=True, capture_output=True, text=True).stdout
    n = int(re.search(r'^Pages:\s+(\d+)', info, re.M).group(1))
    out = []
    with tempfile.TemporaryDirectory() as d:
        for p in range(1, n + 1):
            f = os.path.join(d, f'{p}.svg')
            subprocess.run(['pdftocairo', '-svg', '-f', str(p), '-l', str(p), pdf, f], check=True, capture_output=True)
            with open(f, encoding='utf8') as h: out.append(h.read())
    return out


# ---- wires into nets -------------------------------------------------------------------------------------------------
WNet = dict   # {'segs': list[int] (indexes into the segs given), 'names': set[str]}
POWER = {'GND', '+5V', '+12V', '-12V', '-5V', 'VCC'}
GRID = 5.0   # points: cell size of the segment index

def _pt_seg(px, py, s):
    """Distance from a point to a segment's line piece."""
    x0, y0, x1, y1 = s[:4]
    dx, dy = x1 - x0, y1 - y0
    t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)))
    return ((px - x0 - t * dx) ** 2 + (py - y0 - t * dy) ** 2) ** 0.5

def _box_seg(b, s):
    """Distance from a word box (x0, y0, x1, y1) to a segment: 0 if they touch. Samples the segment every 0.25 pt, so it is
    good to about that, which is enough for a label test."""
    bx0, by0, bx1, by1 = b
    x0, y0, x1, y1 = s[:4]
    n = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) / 0.25))
    best = 1e9
    for i in range(n + 1):
        px, py = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
        d = ((max(bx0 - px, 0, px - bx1)) ** 2 + (max(by0 - py, 0, py - by1)) ** 2) ** 0.5
        if d < best: best = d
    return best

def wire_nets(segs, dots, words, tol=0.3):
    """Join the wire segments of one page into nets, and name each net from the label words on it.
    Two wires are one net when they meet end to end, when an end of one lies on the other (a T), or when both pass
    through a junction dot. Wires that cross with no dot stay apart. Only STYLE['wire'] segments count, so a bus
    (BUS) never joins the wires that enter it. A word names a net only when it is clearly on one net: if it touches
    two nets about equally near, it names neither (never guess a connection)."""
    wi = [i for i, s in enumerate(segs) if (s[4], s[5]) in STYLE['wire']]
    parent = {i: i for i in wi}
    def find(a):
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def union(a, b):
        a, b = find(a), find(b)
        if a != b: parent[b] = a
    grid = {}
    def cells(x0, y0, x1, y1, pad):
        for cx in range(int((min(x0, x1) - pad) // GRID), int((max(x0, x1) + pad) // GRID) + 1):
            for cy in range(int((min(y0, y1) - pad) // GRID), int((max(y0, y1) + pad) // GRID) + 1):
                yield (cx, cy)
    for i in wi:
        for c in cells(*segs[i][:4], tol): grid.setdefault(c, []).append(i)
    def near(x, y, pad):
        seen = set()
        for c in cells(x, y, x, y, pad):
            seen.update(grid.get(c, ()))
        return seen
    for i in wi:
        s = segs[i]
        for x, y in ((s[0], s[1]), (s[2], s[3])):
            for j in near(x, y, tol):
                if j != i and _pt_seg(x, y, segs[j]) <= tol: union(i, j)
    for x, y, r in dots:
        hit = [j for j in near(x, y, r + tol) if _pt_seg(x, y, segs[j]) <= r + tol]
        for j in hit[1:]: union(hit[0], j)
    nets = {}
    for i in wi: nets.setdefault(find(i), []).append(i)
    out = {root: {'segs': members, 'names': set()} for root, members in nets.items()}
    for w in words:
        text, x0, y0, x1, y1 = w[:5]
        reach = tol + min(x1 - x0, y1 - y0) / 2   # half the text height, also for rotated text
        cand = {}   # net root -> nearest distance
        if text in POWER:
            for i in near((x0 + x1) / 2, (y0 + y1) / 2, reach + (x1 - x0) / 2 + GRID):
                s = segs[i]
                for x, y in ((s[0], s[1]), (s[2], s[3])):
                    d = ((max(x0 - x, 0, x - x1)) ** 2 + (max(y0 - y, 0, y - y1)) ** 2) ** 0.5
                    if d <= reach: r = find(i); cand[r] = min(cand.get(r, 1e9), d)
        else:
            for i in near((x0 + x1) / 2, (y0 + y1) / 2, reach + max(x1 - x0, y1 - y0)):
                d = _box_seg((x0, y0, x1, y1), segs[i])
                if d <= reach: r = find(i); cand[r] = min(cand.get(r, 1e9), d)
        if not cand: continue
        order = sorted(cand.items(), key=lambda kv: kv[1])
        if len(order) > 1 and order[1][1] - order[0][1] < 0.5: continue   # ambiguous: names neither
        out[order[0][0]]['names'].add(text)
    return list(out.values())
