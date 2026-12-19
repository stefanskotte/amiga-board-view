"""Read connections from the AmigaWiki schematic PDFs (redrawn vector sheets): each page's geometry, its wires joined
into nets, the part pins on them (page_pins), and a whole PDF's pins with their nets' names, joined across sheets by
name and cached (read_pdf).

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

PIN_COLOUR = '33.3,0.0,0.0'   # pin numbers and pin text (CN175's _KBCLK past its pin box) are drawn in this dark red on
                               # both PDFs; net labels, references and values in black (A4000_Rb page 4, by glyph fill)
GLYPH_REACH = 0.5   # points: a glyph whose origin is this near a word's box is part of that word

def word_colours(svg, words):
    """The fill colour of each word's glyphs (<use> elements, origin in points), or None when it has none or more
    than one (overlapping words, a word mixed with another's glyphs)."""
    found = []
    def walk(e, m, fill):
        tag = e.tag.replace(SVG, '')
        if tag in ('defs', 'symbol', 'clipPath', 'mask', 'pattern'): return
        m = _mul(m, _transform(e.get('transform')))
        fill = e.get('fill', fill)
        if tag == 'use':
            found.append((*_apply(m, (float(e.get('x', 0)), float(e.get('y', 0)))), _colour(fill)))
        for c in e: walk(c, m, fill)
    walk(ET.fromstring(svg.encode() if isinstance(svg, str) else svg), (1, 0, 0, 1, 0, 0), 'rgb(0%,0%,0%)')
    grid = {}
    for x, y, c in found: grid.setdefault((int(x // GRID), int(y // GRID)), []).append((x, y, c))
    out = []
    for w in words:
        x0, y0, x1, y1 = w[1] - GLYPH_REACH, w[2] - GLYPH_REACH, w[3] + GLYPH_REACH, w[4] + GLYPH_REACH
        cs = {c for cx in range(int(x0 // GRID), int(x1 // GRID) + 1) for cy in range(int(y0 // GRID), int(y1 // GRID) + 1)
              for x, y, c in grid.get((cx, cy), ()) if x0 <= x <= x1 and y0 <= y <= y1}
        out.append(cs.pop() if len(cs) == 1 else None)
    return out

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
WNet = dict   # {'segs': list[int] (indexes into the segs given), 'names': set[str], 'words': list[int] (the words naming it)}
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
    out = {root: {'segs': members, 'names': set(), 'words': []} for root, members in nets.items()}
    for wi, w in enumerate(words):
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
        out[order[0][0]]['words'].append(wi)
    return list(out.values())


# ---- parts and pins --------------------------------------------------------------------------------------------------
PinAt = dict   # {'at': (x, y) the stub's outer end, 'page': int, 'net': index into the page's wire_nets or None, 'nc': bool}
REF = re.compile(r'^([A-Z]{1,3})\d{1,4}[A-Z]?$')   # a part reference: U156, R150A, CN602
# The reference prefixes these sheets use, each with the highest pin number such a part can have (None: any). A word
# with another prefix is a type or a signal (MC1488, LF347, A12, GND1), never a reference, and a reference whose limit
# a unit's pin numbers pass is not that unit's (R371 beside an IC's pins 1 and 19).
REF_PREFIX = {'U': None, 'RP': None, 'CN': None, 'J': None, 'P': None, 'XU': None, 'S': None, 'SW': None, 'JP': None,
              'EMI': 4, 'Y': 14, 'X': 4, 'Q': 3, 'D': 3, 'BT': 3, 'Z': 3,
              'R': 2, 'C': 2, 'CE': 2, 'EC': 2, 'ER': 2, 'L': 2, 'FB': 2, 'F': 2, 'VC': 2, 'XC': 2, 'XR': 2}
PIN_NUM = re.compile(r'^\d{1,3}$')   # a pin number as these sheets write it beside a stub
STUB = {('33.3,6.7,0.0', 1.2)}   # the body style a pin stub is drawn in (bus entries, width 2, never are)
REF_GROW = 10.0   # points: a reference belongs to the nearest unit whose box, grown by this, takes in the word
NUM_REACH = 6.0   # points: a pin number belongs to the nearest stub within this of it
NC_REACH = 8.0    # points: an NC word marks the nearest free stub end or free wire end within this of it
BUBBLE = 2.5      # stub lengths: how far past a stub's inner end its body may be, across an inversion bubble
NUM_TIE = 1.0     # points: stubs this much farther from a number than the nearest are about as near to it
MARGIN = 0.5      # points: a word (or stub end) nearly as near to a second candidate is ambiguous and claims neither

def _box_pt(b, x, y):
    """Distance from a box (x0, y0, x1, y1) to a point: 0 inside."""
    return ((max(b[0] - x, 0, x - b[2])) ** 2 + (max(b[1] - y, 0, y - b[3])) ** 2) ** 0.5

def _nearest(cands):
    """[(distance, key)] -> the key of the clearly nearest, or None when there is none or a second is about as near."""
    best = {}
    for d, k in cands: best[k] = min(best.get(k, 1e9), d)
    order = sorted(best.items(), key=lambda kv: kv[1])
    if not order or (len(order) > 1 and order[1][1] - order[0][1] < MARGIN): return None
    return order[0][0]

def _nearest_pin(cands, centre):
    """[(distance to the line, distance to the body end, key, the line's point nearest the word)] and the word's
    centre -> (the key nearest the line, or None, and the keys about as near). When others are within NUM_TIE of the
    nearest: None if any two of those lie on opposite sides of the word (a number between two stubs, one touching its
    box and the next a hair away: U200's rotated top-edge numbers), else the one clearly nearest the body end, else
    None."""
    best = {}
    for d, e, k, p in cands:
        if k not in best or (d, e) < best[k][:2]: best[k] = (d, e, p)
    if not best: return None, []
    top = min(v[0] for v in best.values())
    close = sorted(((e, k, p) for k, (d, e, p) in best.items() if d - top < NUM_TIE), key=lambda c: c[0])
    cx, cy = centre
    for a in close:
        for b in close:
            if (a[2][0] - cx) * (b[2][0] - cx) + (a[2][1] - cy) * (b[2][1] - cy) < 0: return None, [c[1] for c in close]
    if len(close) > 1 and close[1][0] - close[0][0] < MARGIN: return None, [c[1] for c in close]
    return close[0][1], [c[1] for c in close]

def _seg_pt(s, x, y):
    """The point of a segment nearest (x, y)."""
    x0, y0, x1, y1 = s[:4]
    dx, dy = x1 - x0, y1 - y0
    t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
    return (x0 + t * dx, y0 + t * dy)

BARE_STUB = 8.0   # points: the stub these sheets draw (12 drawing units); a pin drawn with no stub gets one this long
BARE_EDGE = 20.0  # points: a pin with no stub ends on an outline side at least this long (a chip's side, not a port,
                  # a resistor's zigzag, a capacitor's plate or a ground symbol's bar)
BARE_CORNER = 2.0 # points: and at least this far from the side's ends (a wire on a corner could belong to either side)

def _bare_stub(segs, j, e, on, tol=0.3):
    """A pin drawn with no stub (A4000 Paula's LEFT, A4000 U102's taps): wire j's end e lies on the side of a symbol
    outline. -> the stub such a pin would have, as a Seg: from the outline along the wire for BARE_STUB (or the wire's
    length, if shorter), in the stub style, its own path; or None when it is not clearly such a pin: the wire is not
    straight across one outline side (on is the body segments at the end), the side is short (a port, a resistor, a
    capacitor plate), or the end is on or by a corner."""
    if len(on) != 1: return None
    w, b = segs[j], segs[on[0]]
    if (w[0] != w[2] and w[1] != w[3]) or (b[0] != b[2] and b[1] != b[3]): return None
    if (w[1] == w[3]) == (b[1] == b[3]): return None   # not across the side
    if abs(b[2] - b[0]) + abs(b[3] - b[1]) < BARE_EDGE: return None
    p, q = ((w[0], w[1]), (w[2], w[3])) if e == 0 else ((w[2], w[3]), (w[0], w[1]))
    if min(abs(p[0] - b[0]) + abs(p[1] - b[1]), abs(p[0] - b[2]) + abs(p[1] - b[3])) < BARE_CORNER: return None
    n = abs(q[0] - p[0]) + abs(q[1] - p[1])
    if n <= 2 * tol: return None
    t = min(BARE_STUB, n) / n
    o = (round(p[0] + (q[0] - p[0]) * t, 3), round(p[1] + (q[1] - p[1]) * t, 3))
    st = next(iter(STUB))
    return (p[0], p[1], o[0], o[1], st[0], st[1], (-1 - 2 * j - e, 0))   # a path of its own (one per symbol: no join)

def page_pins(segs, dots, words, page, nets=None, tol=0.3):
    """The part pins drawn on one page: {ref: {pin number: PinAt}}. net is an index into nets, the page's
    wire_nets(segs, dots, words), worked out here when not given. See _page_parts."""
    if nets is None: nets = wire_nets(segs, dots, words, tol)
    return _page_parts(segs, dots, words, page, nets, tol)[0]

def _page_parts(segs, dots, words, page, nets, tol=0.3):
    """-> (pins as page_pins gives them, indexes of the words claimed as pin numbers, counts of what was left out).

    Stubs. A stub candidate is a STUB-style, axis-aligned segment that is a subpath of its own (its path id is shared by
    no other segment), that no other body segment ends on the middle of (a capacitor plate is not a stub), and that is
    not on the body at both ends nor on wires at both ends. Its inner (body) end is the end on another body segment.
    When neither end is (curves are not segments), it is the end away from a wire, as for a gate output after an
    inversion bubble: such a candidate needs a body segment straight on past its inner end within BUBBLE stub lengths,
    or one in its own path, else it is the tail of a power port's circle and no stub. A candidate free at both ends (the
    straight edge of an OR gate between two curves) counts only when an NC word is by one end, its outer end. A
    candidate free at its outer end and touching only slanted lines at its inner end is a transistor's arrowhead.

    Numbers. A pin number word belongs to the candidate nearest it within NUM_REACH whose line does not run through
    the word's middle (a value printed over a stub is no number). When others are within NUM_TIE of the nearest, the
    number is read as neither if two of them lie on opposite sides of it (a rotated number touching the next stub's
    line, a hair from its own: U200's top edge), else it goes to the one whose body end is clearly nearer, else to
    none. A number read as neither still blocks every candidate it is about as near: those take no number at all, so
    the next number along (U101's 22, whose own pin has no stub) cannot fall to them. A pin drawn with no stub (a wire
    straight across a long outline side, away from its corners: _bare_stub) is given the stub it would have had, the
    wire's first BARE_STUB, and takes part like any stub (A4000 Paula, since 19 December 2026); other wire ends on a
    body outline compete too, so their numbers are not handed to a neighbouring stub, but they give no pins.
    A candidate that two numbers pick (R800C's pin 2, with its value 47 beside it) takes neither, and a candidate
    with no number is not a pin. On these sheets every stub of a symbol is a subpath of one path, so a path with a
    numbered candidate and an unnumbered one whose outer end is on a wire or by an NC word is not trusted at all: a
    resistor has no pin numbers drawn but can have its value ('680') over a stub. (An unnumbered candidate with a
    free outer end, such as the lead into a curved capacitor plate, does not count.)

    Units. The numbered stubs, the body segments their inner ends touch, everything joined to those (body segments
    that end on one another) and every other segment of the same paths (one path per symbol) are one unit: a gate,
    an IC's power unit, a whole IC. A stub on a bubble with no body in its path joins the body past its bubble.

    References. A reference word (REF, with a prefix in REF_PREFIX) is matched against every body group, whether or
    not any of its pin numbers were read: it belongs to the group whose box (body and stubs), grown by REF_GROW,
    takes in the word and is nearest the word's centre, unless a second is about as near. Only a unit (a group with
    read pins) takes it, so a reference by its own capacitor (C242) or by a unit whose numbers were not read
    (EMI240) never drifts to the numbered unit beside it. A pin name is never a reference: a word in line with a pin
    (a stub, or a wire ending on a body) and within NUM_REACH of where it meets the body, on the body side (A7,
    GND1). Nor is a word lying on a wire (a net label: D8). A reference whose REF_PREFIX limit the unit's highest
    pin number passes is not the unit's (R371 beside an IC's pins 1 and 19; a capacitor's reference on an op-amp's
    three pins). A unit with no fitting reference or two different ones (C155 and P155) gives no pins. Units of one
    part merge by reference; a pin number found twice in one part is left out.

    Nets. A pin's net is the wire net at its outer end, and None if two nets meet there. An NC word outside every
    body marks the nearest free end: a stub's outer end on no wire, or a wire end on no other wire, no stub and no
    body (a wire ending on a body outline is a pin drawn with no stub, and an NC inside a body is a pin name). A pin
    is not connected (nc True, net None) when its outer end is marked, or when it is the only pin on its net and a
    free end of that net is marked (these sheets draw NC as a small circle at the end of a short wire). Nothing
    ambiguous is guessed."""
    left = {}
    def count(k, n=1): left[k] = left.get(k, 0) + n
    segs = list(segs)   # pins drawn with no stub get a stub of their own, appended (see _bare_stub)
    wire_net = {}
    for k, n in enumerate(nets):
        for i in n['segs']: wire_net[i] = k
    shared = {}
    for s in segs: shared[s[6]] = shared.get(s[6], 0) + 1
    body = [i for i, s in enumerate(segs) if (s[4], s[5]) in STYLE['body']]
    grid = {}
    def cells(x0, y0, x1, y1, pad):
        for cx in range(int((min(x0, x1) - pad) // GRID), int((max(x0, x1) + pad) // GRID) + 1):
            for cy in range(int((min(y0, y1) - pad) // GRID), int((max(y0, y1) + pad) // GRID) + 1):
                yield (cx, cy)
    for i in body + list(wire_net):
        for c in cells(*segs[i][:4], tol): grid.setdefault(c, []).append(i)
    def near(x, y, pad=tol):
        seen = set()
        for c in cells(x, y, x, y, pad): seen.update(grid.get(c, ()))
        return seen
    def on_body(p, me):
        return [j for j in near(*p) if j != me and j not in wire_net and _pt_seg(*p, segs[j]) <= tol]
    def nets_at(p):
        return {wire_net[j] for j in near(*p) if j in wire_net and _pt_seg(*p, segs[j]) <= tol}
    def ends(i): s = segs[i]; return (s[0], s[1]), (s[2], s[3])
    def far(p, q): return abs(p[0] - q[0]) > tol or abs(p[1] - q[1]) > tol

    # stub candidates: {seg: [which end is the inner (body) end, 0 or 1; the body segments at that end]}
    tee = set()   # body segments with another body segment ending on their middle
    for i in body:
        for p in ends(i):
            for j in on_body(p, i):
                if all(far(p, q) for q in ends(j)): tee.add(j)
    nc_words = [w[1:5] for w in words if w[0] == 'NC']
    def nc_at(p): return any(_box_pt(b, *p) <= NC_REACH for b in nc_words)
    cand = {}
    for i in body:
        s = segs[i]
        if (s[4], s[5]) not in STUB or shared[s[6]] != 1 or (s[0] != s[2] and s[1] != s[3]) or i in tee: continue
        a, b = ends(i)
        ta, tb = on_body(a, i), on_body(b, i)
        if ta and tb: continue
        na, nb = nets_at(a), nets_at(b)
        if na and nb: continue
        if ta or tb:
            touch, outer = (ta, nb) if ta else (tb, na)
            if not outer and all(segs[j][0] != segs[j][2] and segs[j][1] != segs[j][3] for j in touch):
                continue   # free, and off a slanted line only: a transistor's arrowhead, not a pin
            cand[i] = [0 if ta else 1, touch]
        elif na or nb: cand[i] = [1 if na else 0, []]
        else:   # free at both ends: a stub only when an NC word is by one end, else a curved body's straight edge
            ka, kb = nc_at(a), nc_at(b)
            if ka != kb: cand[i] = [1 if ka else 0, []]

    # a candidate whose inner end is off the body (on an inversion bubble) meets the body straight on past it, within
    # BUBBLE stub lengths; with no body there and none in its own path (the tail of a power port's circle), it is no stub
    fixed = [i for i in body if i not in cand]
    fixed_set = set(fixed)
    across = {}   # candidate -> (the point where it meets the body, the body segments there)
    for i, (k, touch) in cand.items():
        if touch: continue
        (px, py), (qx, qy) = ends(i)[k], ends(i)[1 - k]
        n = abs(px - qx) + abs(py - qy)
        dx, dy = (px - qx) / n, (py - qy) / n
        for t in range(1, int(BUBBLE * n / 0.25) + 1):
            x, y = px + dx * t * 0.25, py + dy * t * 0.25
            hit = [j for j in near(x, y) if j in fixed_set and _pt_seg(x, y, segs[j]) <= tol]
            if hit: across[i] = ((x, y), hit); break
    path_has_body = {segs[i][6][0] for i in fixed} | {segs[i][6][0] for i, (k, touch) in cand.items() if touch}
    for i in [i for i, (k, touch) in cand.items() if not touch and i not in across and segs[i][6][0] not in path_has_body]:
        del cand[i]

    # pin numbers onto candidates. A number belongs to the candidate nearest it, within NUM_REACH, among those whose line
    # does not run through the word's middle, and when two are about as near, to the one whose body end is clearly
    # nearer. Pins drawn with no stub (a wire ending on a body outline) take part: as stubs of their own where
    # _bare_stub gives one, else only so that their numbers are not handed to the stub next to them.
    def runs_through(b, j):
        """The stub's line crosses the word's middle half: a value printed over the stub (47), not a number by it."""
        x0, y0, x1, y1 = segs[j][:4]
        if y0 == y1: return abs(y0 - (b[1] + b[3]) / 2) < (b[3] - b[1]) / 4 and min(x0, x1) < b[2] and max(x0, x1) > b[0]
        return abs(x0 - (b[0] + b[2]) / 2) < (b[2] - b[0]) / 4 and min(y0, y1) < b[3] and max(y0, y1) > b[1]
    bare, vgrid = {}, {}   # cell -> wire ends on a body outline that are no pin (they still compete for numbers); cell
                           # -> the stubs given to pins drawn with none
    for j in list(wire_net):
        for e, p in enumerate(ends(j)):
            on = [o for o in on_body(p, j) if o in fixed_set]
            if not on: continue
            v = _bare_stub(segs, j, e, on, tol)
            if v is None:
                for c in cells(*p, *p, 0): bare.setdefault(c, []).append(p)
                continue
            i = len(segs); segs.append(v); shared[v[6]] = 1   # the pin's stub, as if drawn: the wire's first BARE_STUB
            cand[i] = [0, on]   # indexed for numbers only: no symbol line may join a unit through it
            for c in cells(*v[:4], tol): vgrid.setdefault(c, []).append(i)
    claims = {}
    for wi, w in enumerate(words):
        if not PIN_NUM.match(w[0]): continue
        b = w[1:5]
        found = []
        centre = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        for c in cells(b[0], b[1], b[2], b[3], NUM_REACH):
            for j in [*grid.get(c, ()), *vgrid.get(c, ())]:
                if j in cand and not runs_through(b, j):
                    d = _box_seg(b, segs[j])
                    if d <= NUM_REACH: found.append((d, _box_pt(b, *ends(j)[cand[j][0]]), j, _seg_pt(segs[j], *centre)))
            for p in bare.get(c, ()):
                d = _box_pt(b, *p)
                if d <= NUM_REACH: found.append((d, d, p, p))
        j, close = _nearest_pin(found, centre)
        if j is None:   # ambiguous: it still blocks every stub it is about as near, which then takes no number
            if found: count('numbers between two stubs')
            for k in close:
                if k in cand: claims.setdefault(k, []).append(None)
            continue
        if j in cand: claims.setdefault(j, []).append(wi)
    number = {}   # a stub that two numbers pick, or that an ambiguous number is by, has one too many: it takes none
    for j, cl in claims.items():
        if len(cl) > 1 or cl[0] is None:
            if len(cl) > 1: count('stubs between two numbers')
            continue
        number[j] = cl[0]
    by_path = {}
    for i in cand: by_path.setdefault(segs[i][6][0], []).append(i)
    for pid, members in by_path.items():
        got = [i for i in members if i in number]
        if got and any(i not in number and (nets_at(ends(i)[1 - cand[i][0]]) or nc_at(ends(i)[1 - cand[i][0]])) for i in members):
            count('paths numbered in part'); count('stubs in paths numbered in part', len(got))
            for i in got: del number[i]
    claimed = sorted(number.values())

    # units: the numbered stubs, the body segments their inner ends touch and everything joined to those, where body
    # segments join when one ends on another, and any two segments of one path join (one path per symbol)
    rest = [i for i in body if i not in number]
    parent = {i: i for i in rest + list(number)}
    def find(a):
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    def union(a, b):
        a, b = find(a), find(b)
        if a != b: parent[b] = a
    first = {}
    for i in parent:
        touch = cand[i][1] if i in number else [j for p in ends(i) for j in on_body(p, i)]
        for j in touch:
            if j in parent: union(i, j)
        pid = segs[i][6][0]
        if pid in first: union(first[pid], i)
        else: first[pid] = i
    # a stub whose inner end is on an inversion bubble and whose path has no body (a 68000 pin, each its own path):
    # its body is the first body segment straight on past the inner end, within the bubble (shorter than BUBBLE stub
    # lengths)
    bodied = {find(i) for i in rest}
    for i in number:
        if i in across and find(i) not in bodied:
            roots = {find(j) for j in across[i][1]}
            if len(roots) == 1: union(roots.pop(), i)
    units = {}
    for i in number: units.setdefault(find(i), []).append(i)
    box = {}   # every body group, a unit or not (a capacitor, a part whose numbers were not read) -> its box
    for i in list(rest) + list(number):
        r = find(i)
        s = segs[i]; b = box.get(r, (1e9, 1e9, -1e9, -1e9))
        box[r] = (min(b[0], s[0], s[2]), min(b[1], s[1], s[3]), max(b[2], s[0], s[2]), max(b[3], s[1], s[3]))
    inner = {i: cand[i][0] for i in number}   # which end of each pin stub is on the body

    # references onto units
    # where pins meet a body: stub inner ends, and wire ends on a body segment (a pin drawn with no stub), each with
    # the point it leads out to
    pin_at = {}
    def add_pin_at(p, q):
        for c in cells(*p, *p, 0): pin_at.setdefault(c, []).append((p, q))
    for i, (k, _) in cand.items():
        add_pin_at(across[i][0] if i in across else ends(i)[k], ends(i)[1 - k])
    body_seg = set(rest)
    for j in wire_net:
        s = segs[j]
        if s[0] != s[2] and s[1] != s[3]: continue
        for p, q in (((s[0], s[1]), (s[2], s[3])), ((s[2], s[3]), (s[0], s[1]))):
            if any(b in body_seg for b in on_body(p, j)): add_pin_at(p, q)
    def pin_name(wb):
        """A word in line with a pin and by its body end, on the body side: the pin's name (A7, D8, GND1)."""
        for c in cells(*wb, NUM_REACH):
            for p, q in pin_at.get(c, ()):
                in_line = wb[1] <= p[1] <= wb[3] if p[1] == q[1] else wb[0] <= p[0] <= wb[2]
                if in_line and _box_pt(wb, *p) <= NUM_REACH and _box_pt(wb, *p) < _box_pt(wb, *q): return True
        return False
    refs = {}
    for w in words:
        m = REF.match(w[0])
        if not m or m.group(1) not in REF_PREFIX: continue
        wb = w[1:5]
        if pin_name(wb): continue
        if any(j in wire_net and _box_seg(wb, segs[j]) <= tol for c in cells(*wb, tol) for j in grid.get(c, ())):
            continue   # lying on a wire: a net label (D8), not a reference
        cx, cy = (wb[0] + wb[2]) / 2, (wb[1] + wb[3]) / 2
        found = [(_box_pt(b, cx, cy), key) for key, b in box.items()
                 if b[0] - REF_GROW <= wb[2] and wb[0] <= b[2] + REF_GROW and b[1] - REF_GROW <= wb[3] and wb[1] <= b[3] + REF_GROW]
        key = _nearest(found)   # over every body: a word nearer another body, or as near, names no unit
        if key is not None and key in units: refs.setdefault(key, set()).add(w[0])

    # pins, their nets and NC marks. An NC word marks the nearest free end within NC_REACH (a stub's outer end on no
    # wire, or a wire end on no other wire and no stub), and marks nothing when two are about as near.
    outers = {i: ends(i)[1 - k] for i, k in inner.items()}
    cand_ends = [p for i in cand for p in ends(i)]
    free_ends = [p for i in number if not nets_at(outers[i]) for p in [outers[i]]]
    for j in wire_net:
        for p in ends(j):
            if (not any(o != j and o in wire_net and _pt_seg(*p, segs[o]) <= tol for o in near(*p))
                    and not on_body(p, j) and all(far(p, q) for q in cand_ends)): free_ends.append(p)
    body_box = {}   # every body's box: an NC word inside one is a pin name, and marks nothing
    for i in rest:
        r = find(i); s = segs[i]; b = body_box.get(r, (1e9, 1e9, -1e9, -1e9))
        body_box[r] = (min(b[0], s[0], s[2]), min(b[1], s[1], s[3]), max(b[2], s[0], s[2]), max(b[3], s[1], s[3]))
    def inside(b):
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        return any(bb[0] < cx < bb[2] and bb[1] < cy < bb[3] for bb in body_box.values())
    marked = set()
    for b in nc_words:
        if inside(b): continue
        k = _nearest([(_box_pt(b, *p), p) for p in free_ends if _box_pt(b, *p) <= NC_REACH])
        if k is not None: marked.add(k)
    pins_on = {}
    for i in inner:
        for n in nets_at(outers[i]): pins_on[n] = pins_on.get(n, 0) + 1
    out = {}
    for key, members in units.items():
        top = max(int(words[number[i]][0]) for i in members)
        r = {t for t in refs.get(key, set()) if (REF_PREFIX[REF.match(t).group(1)] or top) >= top}
        if len(r) != 1:
            count('pins of units with no reference' if not r else 'pins of units with two references', len(members))
            continue
        part = out.setdefault(next(iter(r)), {})
        for i in members:
            outer = outers[i]
            ns = nets_at(outer)
            net = next(iter(ns)) if len(ns) == 1 else None
            if len(ns) > 1: count('pins on two nets')
            if not ns: nc = outer in marked
            elif net is not None and pins_on[net] == 1: nc = any(p in marked for j in nets[net]['segs'] for p in ends(j))
            else: nc = False
            num = words[number[i]][0]
            if num in part:
                count('pin numbers twice in one part')
                part[num] = None
            else:
                part[num] = {'at': outer, 'page': page, 'net': None if nc else net, 'nc': nc}
    for ref in list(out):
        out[ref] = {k: v for k, v in out[ref].items() if v is not None}
        if not out[ref]: del out[ref]
    return out, claimed, left


# ---- a whole schematic: nets named, joined across sheets by name, cached ---------------------------------------------
Pin = list   # [name, page, x, y]: the net's name (pinouts.norm), 'NC', or '' (unnamed or unclear); page is the index
             # into the PDF's pages (0 is the first, as in the word index); x, y the stub's outer end in points, y down
# Words that touch a wire but never name its net. Being strict here only loses names; a wrong name is a wrong read.
VALUE = re.compile(r'^\d+(?:[.,]\d+)?[PNUµΜMKGR]?\d*(?:F|H|HZ|A|V|W|OHM|Ω)?$')   # 47, 2.7K, 4K7, 0.1UF, 22PF, 14MHZ
                                                                              # (and the clocks 7M, 28M: lost, safe)
TYPE = re.compile(r'^(?:\d+[A-Z]+\d+[A-Z0-9-]*'           # 74F00, 74HCT174, 1N4148, 2N3904
                  r'|[A-Z]{2,4}\d{3,}[A-Z0-9-]*'          # LF347, MC1488, LM385, MC68030
                  r'|[A-Z]{1,4}\d+[A-Z]+\d+(?:-\d+)?'     # P16R4-15 (a PAL)
                  r'|(?:SO|SOJ|SOG|SOIC|DIP|PLCC|QFP|PGA)\d*)$')   # packages: SO14, SOJ28
LETTER = re.compile(r'[A-Za-z]')
# Reference prefixes a word on a wire is never a net name with, beyond REF_PREFIX (the parts whose pins are read): the
# other prefixes the boards' own references use. E is an RC or EMI filter (A600 E520: its label sits on the line from
# U7 pin 26 to D572, and was read as that net's name), TP a test point, RN a resistor network, MT and MH mounting holes.
# Survey of 19 December 2026 over every sheet read: the only names lost are the E filters'; signals with a longer
# prefix (PE12, PAD11, BFC0, SIZ0, POT0X) and the E clock (no digits) stay.
LABEL_REF = set(REF_PREFIX) | {'E', 'TP', 'RN', 'MT', 'MH', 'FD', 'FS', 'FR', 'FU', 'H', 'V', 'VR', 'HY', 'MK', 'TC', 'CL',
                                'CP', 'CR', 'LF', 'OSC', 'BAT', 'FID'}
SOURCES = ('schread.py', 'pinouts.py', 'schematics.py')   # the reader's own code (the words come from schematics.py): a cache written by other code is read again

def _not_label(text):
    """Why a word on a wire is not its net's name, or None when it may be. Active-low names (~X, _X, X*) are never a
    reference, value or type, so they are only checked for being an NC mark."""
    t = text.upper()
    if t == 'NC': return 'NC'
    if not LETTER.search(t): return 'no letter'                    # pin numbers (claimed or not), '+', '-'
    if '(' in t or ':' in t: return 'bus or note'                  # A(31:0), MS(2:0), (X)
    if t.startswith(('~', '_')) or t.endswith('*'): return None
    m = REF.match(t)
    if m and m.group(1) in LABEL_REF: return 'reference'           # R67, C154A, E520 (and so D0..D31, C1..C4: lost, safe)
    if VALUE.match(t) or (t.count('/') == 1 and all(VALUE.match(v) for v in t.split('/'))): return 'value'   # 10UF/16V
    if TYPE.match(t): return 'type'
    return None

STUB_MAX = 20.0   # points: a body line with a free end and shorter than this is a pin stub or a symbol's lead, not
                  # part of an outline (pin stubs here are 8 pt; a connector's sides are long and open at one end)

def _outline_boxes(segs, tol=0.3):
    """The box of each symbol's outline: body segments joined where one ends on another (a slot's sides and ends can be
    paths of their own), leaving out short ones with a free end (pin stubs, leads, a capacitor's plates, a ground
    symbol's bars), so a label at a stub's end is outside. A word whose middle is inside a box is a pin's name (A0,
    GND1, SIZE1 inside a chip; A24, B24 inside a slot) or a note on the symbol, never a net label."""
    body = [i for i, s in enumerate(segs) if (s[4], s[5]) in STYLE['body']]
    grid = {}
    for i in body:
        s = segs[i]
        for cx in range(int((min(s[0], s[2]) - tol) // GRID), int((max(s[0], s[2]) + tol) // GRID) + 1):
            for cy in range(int((min(s[1], s[3]) - tol) // GRID), int((max(s[1], s[3]) + tol) // GRID) + 1):
                grid.setdefault((cx, cy), []).append(i)
    def at(x, y, me): return [j for j in grid.get((int(x // GRID), int(y // GRID)), ()) if j != me and _pt_seg(x, y, segs[j]) <= tol]
    parent = {i: i for i in body}
    def find(a):
        while parent[a] != a: parent[a] = parent[parent[a]]; a = parent[a]
        return a
    keep = []
    for i in body:
        s = segs[i]
        hits = [at(s[0], s[1], i), at(s[2], s[3], i)]
        if abs(s[2] - s[0]) + abs(s[3] - s[1]) < STUB_MAX and not (hits[0] and hits[1]): continue
        keep.append(i)
    kept = set(keep)
    for i in keep:
        s = segs[i]
        for x, y in ((s[0], s[1]), (s[2], s[3])):
            for j in at(x, y, i):
                if j in kept: parent[find(j)] = find(i)
    box = {}
    for i in keep:
        s = segs[i]; r = find(i); b = box.get(r, (1e9, 1e9, -1e9, -1e9))
        box[r] = (min(b[0], s[0], s[2]), min(b[1], s[1], s[3]), max(b[2], s[0], s[2]), max(b[3], s[1], s[3]))
    return list(box.values())

PORT_GAP = 8.5     # points: an off-sheet port's name starts this near the port's far end (measured on both PDFs: 0
                   # to 8, most 1 to 3; the larger gaps are names with an overbar drawn as a leading '_')
PORT_LONG = 25.0   # points: the longest port drawn (10 to 20 on these sheets)
POWER_REACH = 2.5  # text heights: a power word (+5V) is this near the free wire end under its circle (a curve, so no
                   # segment); measured 1.2 to 2 heights, as the sheets are drawn at different scales
GROUND_NOTE = 3.0  # points: a word this near a ground symbol's bars names another ground (AUDIO under C232 on the
                   # A2000): such a symbol names nothing
POWER_WORD = re.compile(r'^(?:[+-]\d+(?:\.\d+)?V[A-Z0-9_]*|VCC|GND|VDD|VSS|VEE)$', re.I)

def _paths(segs, style):
    """{path id: [segment indexes]} for the segments in style."""
    out = {}
    for i, s in enumerate(segs):
        if (s[4], s[5]) in style: out.setdefault(s[6][0], []).append(i)
    return out

def _ground(ss, tol=0.3):
    """The free end of a ground symbol's stem, or None: four straight lines, a stem and three bars across it, centred
    on it, getting shorter away from it (the longest on the stem's end, the shortest under half of it)."""
    if len(ss) != 4 or any(s[0] != s[2] and s[1] != s[3] for s in ss): return None
    for stem in ss:
        bars = [s for s in ss if s is not stem]
        v = stem[0] == stem[2]   # a vertical stem has horizontal bars
        if any((s[1] == s[3]) != v or (s[0] == s[2]) == v for s in bars): continue
        if v and not all(abs((s[0] + s[2]) / 2 - stem[0]) <= tol for s in bars): continue
        if not v and not all(abs((s[1] + s[3]) / 2 - stem[1]) <= tol for s in bars): continue
        a, b = (stem[0], stem[1]), (stem[2], stem[3])
        ln = lambda s: abs(s[2] - s[0]) + abs(s[3] - s[1])
        bars.sort(key=ln, reverse=True)
        for top, free in ((a, b), (b, a)):
            dist = [_pt_seg(*top, s) for s in bars]
            if dist[0] <= tol and dist == sorted(dist) and dist[1] > tol and ln(bars[2]) < ln(bars[0]) / 2:
                return free
    return None

def _ground_notes(segs, words, tol=0.3):
    """The words within GROUND_NOTE of a ground symbol's bars (AUDIO under a ground on the A2000 and A4000): they name
    the ground, so never a wire beside them (A4000_Rb page 9: AUDIO 2.3 pt above the wire from U402 pin 7)."""
    out = set()
    for ii in _paths(segs, STYLE['body']).values():
        ss = [segs[i] for i in ii]
        if _ground(ss, tol) is None: continue
        bx = [v for s in ss for v in (s[0], s[2])]; by = [v for s in ss for v in (s[1], s[3])]
        b = (min(bx), min(by), max(bx), max(by))
        out |= {wi for wi, w in enumerate(words) if max(b[0] - w[3], w[1] - b[2], b[1] - w[4], w[2] - b[3]) <= GROUND_NOTE}
    return out

def _port(ss):
    """The box of an off-sheet port (a pentagon or a diamond, about twice as long as it is high), or None."""
    slanted = sum(1 for s in ss if s[0] != s[2] and s[1] != s[3])
    if not ((len(ss) == 4 and slanted == 4) or (len(ss) == 5 and slanted == 2)): return None
    ends = {}
    for s in ss:
        for p in ((round(s[0], 1), round(s[1], 1)), (round(s[2], 1), round(s[3], 1))): ends[p] = ends.get(p, 0) + 1
    if any(v < 2 for v in ends.values()): return None   # not closed
    xs = [v for s in ss for v in (s[0], s[2])]; ys = [v for s in ss for v in (s[1], s[3])]
    b = (min(xs), min(ys), max(xs), max(ys))
    lo, hi = sorted((b[2] - b[0], b[3] - b[1]))
    return b if hi <= PORT_LONG and lo > 0 and 1.5 <= hi / lo <= 2.6 else None

PIN_TEXT = 3.0   # points: a word this near a symbol's outline (FIRE just past a joystick connector's side) or past a
                 # pin's read number, in line with it, is the pin's function text, never a net label

def _inside(w, boxes):
    cx, cy = (w[1] + w[3]) / 2, (w[2] + w[4]) / 2
    return any(b[0] < cx < b[2] and b[1] < cy < b[3] for b in boxes)

def _pin_text(w, boxes, numbers):
    """A word inside or within PIN_TEXT of a symbol outline, or within PIN_TEXT of a read pin number and in line with
    it: text belonging to a pin (its name or function), never a net label."""
    if any(max(b[0] - w[3], w[1] - b[2], b[1] - w[4], w[2] - b[3]) <= PIN_TEXT for b in boxes): return True
    for n in numbers:
        gap = max(n[1] - w[3], w[1] - n[3], n[2] - w[4], w[2] - n[4])
        cx, cy = (n[1] + n[3]) / 2, (n[2] + n[4]) / 2
        if gap <= PIN_TEXT and (w[2] <= cy <= w[4] or w[1] <= cx <= w[3]): return True
    return False

def _sideways_stem(t, q, p, d, tol=0.3):
    """Segment t, from the wire's free end p to q, is short, straight and at a right angle to the wire (direction d
    into p): a power symbol's stem turned at the wire's end."""
    if t[0] != t[2] and t[1] != t[3]: return False
    m = abs(q[0] - p[0]) + abs(q[1] - p[1])
    return tol < m < STUB_MAX and abs((q[0] - p[0]) * d[0] + (q[1] - p[1]) * d[1]) <= tol

def _terminal_names(segs, nets, words, tol=0.3, boxes=None):
    """Names that reach a net through a symbol at a wire's end: {net index: [(name, x, y, word index or None)]}.
    - A ground symbol (_ground) whose stem ends on a wire end: 'GND', unless a word is by it (GROUND_NOTE).
    - An off-sheet port (_port) that one net's wire ends on and nothing else touches: the word in line with it past its
      far end (away from the wire), within PORT_GAP, when that word is clearly the nearest such and a label
      (_not_label). Same-named ports join nets across sheets.
    - A power word (POWER_WORD) by a free wire end (no other wire, no symbol line there, or only a power symbol's stem
      straight on, or turned at a right angle with its far end on no other symbol line (_sideways_stem: the symbol and
      its rotated name drawn sideways), measured from the stem's end along it) pointing at it, within
      POWER_REACH text heights, when that end is clearly the nearest such: the +5V symbol is a small circle, which is a curve."""
    wire_net = {i: k for k, n in enumerate(nets) for i in n['segs']}
    body = _paths(segs, STYLE['body'])
    grid = {}
    for pid, ii in body.items():
        for i in ii:
            s = segs[i]
            for cx in range(int((min(s[0], s[2]) - tol) // GRID), int((max(s[0], s[2]) + tol) // GRID) + 1):
                for cy in range(int((min(s[1], s[3]) - tol) // GRID), int((max(s[1], s[3]) + tol) // GRID) + 1):
                    grid.setdefault((cx, cy), []).append(i)
    wgrid = {}
    for i in wire_net:
        s = segs[i]
        for cx in range(int((min(s[0], s[2]) - tol) // GRID), int((max(s[0], s[2]) + tol) // GRID) + 1):
            for cy in range(int((min(s[1], s[3]) - tol) // GRID), int((max(s[1], s[3]) + tol) // GRID) + 1):
                wgrid.setdefault((cx, cy), []).append(i)
    def at(g, x, y): return [i for i in g.get((int(x // GRID), int(y // GRID)), ()) if _pt_seg(x, y, segs[i]) <= tol]
    touch, free = {}, []   # path id -> {(net, end)}; free wire ends: (end, the wire's direction into the end)
    for i in wire_net:
        s = segs[i]
        for (x, y), (ox, oy) in (((s[0], s[1]), (s[2], s[3])), ((s[2], s[3]), (s[0], s[1]))):
            hit = at(grid, x, y)
            for j in hit: touch.setdefault(segs[j][6][0], set()).add((wire_net[i], (x, y)))
            if [j for j in at(wgrid, x, y) if j != i]: continue
            n = abs(x - ox) + abs(y - oy)
            d = ((x - ox) / n, (y - oy) / n)
            if not hit: free.append(((x, y), d, wire_net[i]))
            elif len(hit) == 1 and len(body[segs[hit[0]][6][0]]) == 1:   # a power symbol's stem: a path of one short
                t = segs[hit[0]]                                         # line on, and in line with, the wire's end
                q = (t[2], t[3]) if abs(t[0] - x) + abs(t[1] - y) <= tol else (t[0], t[1]) if abs(t[2] - x) + abs(t[3] - y) <= tol else None
                if q and abs(t[2] - t[0]) + abs(t[3] - t[1]) < STUB_MAX and abs((q[0] - x) * d[1] - (q[1] - y) * d[0]) <= tol \
                        and (q[0] - x) * d[0] + (q[1] - y) * d[1] > 0:
                    free.append((q, d, wire_net[i]))
                elif q and _sideways_stem(t, q, (x, y), d, tol) and not [j for j in at(grid, *q) if j != hit[0]]:
                    # a power symbol turned sideways at the wire's corner (A4000 page 11: -12V and -5V, their names
                    # rotated): measured from the stem's end, along the stem; its end touches no other symbol line, so
                    # it is not a pin stub off a chip's outline
                    m = abs(q[0] - x) + abs(q[1] - y)
                    free.append((q, ((q[0] - x) / m, (q[1] - y) / m), wire_net[i]))
    if boxes is None: boxes = _outline_boxes(segs)
    def inside(w): return _inside(w, boxes)
    out = {}
    for pid, got in touch.items():
        if len({k for k, _ in got}) != 1: continue   # a symbol between two nets (a resistor) names neither
        (k, p), = list(got)[:1]
        ss = [segs[i] for i in body[pid]]
        g = _ground(ss, tol)
        if g is not None:
            bx = [v for s in ss for v in (s[0], s[2])]; by = [v for s in ss for v in (s[1], s[3])]
            bars = (min(bx), min(by), max(bx), max(by))
            note = any(max(bars[0] - w[3], w[1] - bars[2], bars[1] - w[4], w[2] - bars[3]) <= GROUND_NOTE
                       and w[0].upper() != 'GND' and not _not_label(w[0]) for w in words)
            if not note and all(abs(p[0] - g[0]) <= tol and abs(p[1] - g[1]) <= tol for _, p in got):
                out.setdefault(k, []).append(('GND', *g, None))
            continue
        b = _port(ss)
        if b is None or len(got) != 1: continue
        horiz = b[2] - b[0] > b[3] - b[1]
        c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        ax = 0 if horiz else 1
        far = 1 if p[ax] < c[ax] else -1   # the name is on the side away from the wire
        cands = []
        for wi, w in enumerate(words):
            if not (w[2 - ax] <= c[1 - ax] <= w[4 - ax]): continue   # in line across the port
            gap = (w[1 + ax] - b[2 + ax]) if far > 0 else (b[ax] - w[3 + ax])
            if -tol <= gap <= PORT_GAP: cands.append((gap, wi))
        cands.sort()
        if not cands or (len(cands) > 1 and cands[1][0] - cands[0][0] < MARGIN): continue
        wi = cands[0][1]; w = words[wi]
        if _not_label(w[0]) or inside(w): continue
        out.setdefault(k, []).append((w[0], w[1], w[2], wi))
    for wi, w in enumerate(words):
        if not POWER_WORD.match(w[0]) or inside(w): continue
        cands = []
        for p, (dx, dy), k in free:
            d = _box_pt(w[1:5], *p)
            if d > POWER_REACH * min(w[3] - w[1], w[4] - w[2]): continue
            cx, cy = (w[1] + w[3]) / 2, (w[2] + w[4]) / 2
            ahead = (cx - p[0]) * dx + (cy - p[1]) * dy > 0
            in_line = w[1] <= p[0] <= w[3] if dx == 0 else w[2] <= p[1] <= w[4]
            if ahead and in_line: cands.append((d, k))
        k = _nearest(cands)
        if k is not None: out.setdefault(k, []).append((w[0], w[1], w[2], wi))
    return out

def read_pages(pages, report=None):
    """pages: [(segs, dots, words[, colours])], one per PDF page (colours: word_colours) -> ({ref: {pin: Pin}},
    problems). A net's name is the one normalised name (pinouts.norm) left among the words on it once pin numbers, NC
    marks, references, values, part types, pin text (_pin_text: inside or at a symbol's outline, or by a pin's number;
    or drawn in PIN_COLOUR) and ground notes (_ground_notes) are dropped, together with
    the names its ground, port and power symbols give it (_terminal_names). Same-named nets are one net, on one sheet
    or across sheets (off-sheet ports name their nets): that is the only join between sheets. A net with two
    different names is named '' and reported, never one of the two. A name that only label words give, which no
    symbol gives anywhere in the PDF, and that lands on two or more nets, is named '' on all of them and reported: a
    connector's pin text on two connectors (FIRE on both joysticks) must not join their lines. A pin marked not
    connected is 'NC'; a pin on no net or an unnamed net is ''. A pin number read on two pages for one part is left
    out. problems: one line per thing left unnamed or out, also passed to report (e.g. print to stderr) as found."""
    import pinouts
    out, problems, twice = {}, [], set()
    def say(line):
        problems.append(line)
        if report: report(line)
    read = []   # per page: (parts, the name of each net)
    from_symbol, from_label = set(), {}   # names any symbol gives; name -> [(page, x, y)] of each net only labels name
    for p, (segs, dots, words, *more) in enumerate(pages):
        colours = more[0] if more else [None] * len(words)
        nets = wire_nets(segs, dots, words)
        parts, claimed, _ = _page_parts(segs, dots, words, p, nets)
        numbers = [words[i] for i in claimed]
        claimed = set(claimed)
        boxes = _outline_boxes(segs)
        terminal = _terminal_names(segs, nets, words, boxes=boxes)
        notes = _ground_notes(segs, words)
        # a port's or power symbol's name names only that symbol's net, though it may touch the end of another wire
        # (SCSTATE by the end of the wire to the _STERM port above it)
        by_symbol = {t[3] for ts in terminal.values() for t in ts if t[3] is not None}
        names = []
        for k, n in enumerate(nets):
            got = {}
            for wi in n['words']:
                w = words[wi]
                if wi in claimed or wi in by_symbol or wi in notes or colours[wi] == PIN_COLOUR or _not_label(w[0]) \
                        or _pin_text(w, boxes, numbers): continue
                got.setdefault(pinouts.norm(w[0]), (w[1], w[2]))
            sym = set()
            for name, x, y, _ in terminal.get(k, ()):
                sym.add(pinouts.norm(name)); got.setdefault(pinouts.norm(name), (x, y))
            from_symbol |= sym
            if len(got) > 1:
                say(f'page {p + 1}: a net has {len(got)} names, left unnamed: '
                    + ', '.join(f'{k} at ({x:.0f}, {y:.0f})' for k, (x, y) in sorted(got.items())))
            name = next(iter(got)) if len(got) == 1 else ''
            if name and not sym: from_label.setdefault(name, []).append((p, *got[name]))
            names.append(name)
        read.append((parts, names))
    unsure = {n for n, at in from_label.items() if len(at) > 1 and n not in from_symbol}
    for n in sorted(unsure):
        say(f'{n} is only a label, on {len(from_label[n])} nets not joined by a port, power or ground symbol: '
            + ', '.join(f'page {p + 1} at ({x:.0f}, {y:.0f})' for p, x, y in from_label[n]) + '; left unnamed')
    for p, (parts, names) in enumerate(read):
        for ref, ps in parts.items():
            part = out.setdefault(ref, {})
            for num, pin in ps.items():
                name = 'NC' if pin['nc'] else '' if pin['net'] is None else names[pin['net']]
                if name in unsure: name = ''
                x, y = pin['at']
                if num in part or (ref, num) in twice:
                    if (ref, num) not in twice:
                        say(f'page {p + 1}: {ref} pin {num} is read on pages {part[num][1] + 1} and {p + 1}, left out')
                    twice.add((ref, num)); part.pop(num, None)
                    continue
                part[num] = [name, p, round(x, 2), round(y, 2)]
    return {r: v for r, v in out.items() if v}, problems

def read_pdf(pdf, sid, cache):
    """{ref: {pin: [name, page, x, y]}} for a schematic PDF (see read_pages), cached as <cache>/<sid>-<sha12>-pins.json
    where sha12 starts the PDF's SHA-256. The cache also holds a hash of the reader's own code, and is read again
    only when that matches. Problems found are written to stderr (only when the PDF is read, not from the cache)."""
    import hashlib, json, sys
    import schematics
    with open(pdf, 'rb') as f: sha = hashlib.sha256(f.read()).hexdigest()
    here = os.path.dirname(os.path.abspath(__file__))
    code = hashlib.sha256(b''.join(open(os.path.join(here, n), 'rb').read() for n in SOURCES)).hexdigest()[:12]
    c = os.path.join(cache, f'{sid}-{sha[:12]}-pins.json')
    if os.path.exists(c):
        with open(c, encoding='utf8') as f: got = json.load(f)
        if got.get('reader') == code: return got['pins']
    words = schematics.parse_words(schematics._words(pdf))
    pages = []
    for p, svg in enumerate(svg_pages(pdf)):
        segs, dots = page_geometry(svg)
        ws = words[p]['words'] if p < len(words) else []
        pages.append((segs, dots, ws, word_colours(svg, ws)))
    pins, problems = read_pages(pages, lambda line: print(f'{sid}: {line}', file=sys.stderr))
    os.makedirs(cache, exist_ok=True)
    with open(c + '.part', 'w', encoding='utf8') as f:
        json.dump({'reader': code, 'pins': pins, 'problems': problems}, f, separators=(',', ':'), ensure_ascii=False)
    os.replace(c + '.part', c)
    return pins
