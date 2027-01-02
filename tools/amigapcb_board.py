"""Read a board from Chris's Amiga PCB Explorer data (github.com/stefanskotte/amigapcb-data, CC BY-SA 4.0).

A board folder has parts.json (each part's pins: position in inches and net name from Chris's netlist), pcb-info.json
(size) and layers/<NAME>.json: the artwork in pixels at 200 dpi, as stroked paths and flashes. TOP, BOT, IN1 and IN2
are signal copper. VCC and GND are negative power planes: copper everywhere inside the border they draw, except what
is drawn (clearances round holes, the gaps of thermal reliefs, plane splits). Every layer also carries film corner
marks (an L of two thin 0.1 inch legs at the same place on TOP and BOT): they are left out of the signal copper.

Planes: on a board whose pins carry netlist names, the netlist names the supply pins and the planes are not traced (a
check against those names is in tests/test_amigapcb_planes.py). On a board with no netlist names (the A2386SX) each
plane is drawn into a bitmap, its copper is the board inside the drawn border minus the drawing, and its regions are
labelled (a split plane gives several; copper touching the frame round the artwork lies outside the border and is not
board, so a plane with no closed border joins nothing). A through-hole pin or via joins a plane region only when its
whole drilled hole lies in that one region; a hole in a clearance, or partly in one, is not joined. A thermal relief
leaves its spokes, so the pad's middle is joined to the plane through them. Naming, from facts only: the region that is
more than half of a plane's copper takes the plane layer's own name (VCC or GND, from Chris's data); a smaller island
gets a Net-(part-pin) name like other copper; copper joining both planes' main regions gets no net. When the VCC and
GND layers draw the same artwork (the A4000T Rev 4's VCC layer is a copy of its GND layer), neither is traced.

Connections: each signal layer is drawn into a bitmap and its copper regions labelled; plated holes join the layers.
A region takes the net name its pins carry in the netlist. When a region's pins carry two different names, the copper
and the netlist disagree there: the pins keep their netlist names and the region's copper gets no net, so nothing is
shown as connected that the two sources do not agree on. A pin with no name in the netlist takes the name of its
region only when that region carries exactly one name; otherwise it has no known connection.
"""
import collections, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gerber
from sprint_board import _UF, _body, q

class BoardError(Exception): pass

DPI, INCH = 200, 25.4
SIGNAL = ('TOP', 'BOT', 'IN1', 'IN2')   # index = the boards.json copper layer

def _mm(px, py): return px / DPI * INCH, -py / DPI * INCH   # layer pixels -> mm, y up (as gerber.py works)

def _load(folder, name):
    p = os.path.join(folder, name)
    with open(p, encoding='utf8') as f: d = json.load(f)
    if not isinstance(d, dict) or d.get('code') != 'OK' or 'data' not in d: raise BoardError(f'{p}: not a board data file')
    return d['data']

def _legs(js):
    """The film corner marks on a layer: {corner point: [path, ...]}. A mark is an L of two thin (at most 2 px)
    single-segment legs, each exactly 20 px (0.1 inch) long, one level and one upright, meeting at their ends. The
    boards draw them 1, 1.6 or 2 px wide (2 px on the A1200 Rev 1D.1 and the A4000 Rev B)."""
    ends = collections.defaultdict(list)
    for p in js.get('paths', []):
        if len(p['points']) != 1 or not p['ap_w'] or p['ap_w'] > 2: continue
        a = (round(p['start']['x'], 2), round(p['start']['y'], 2)); b = (round(p['points'][0]['x'], 2), round(p['points'][0]['y'], 2))
        if (a[0] != b[0]) == (a[1] != b[1]) or abs(math.dist(a, b) - 20) > 0.05: continue
        ends[a].append((p, a[1] == b[1])); ends[b].append((p, a[1] == b[1]))
    return {pt: [p for p, _ in v] for pt, v in ends.items() if any(h for _, h in v) and any(not h for _, h in v)}

def _layer(js, drop=frozenset(), resize=None):
    """A layer's paths and flashes as a gerber.Layer (mm, y up), plus its flashes as (kind, x, y, w, h). drop: ids of
    paths left out (film marks). resize: {id of a flash: (ap_w, ap_h)}, pads drawn at another size (tools/pads.py)."""
    L = gerber.Layer(); codes = {}; fl = []
    def ap(w, h):
        k = (w, h)
        if k not in codes:
            codes[k] = len(codes) + 10
            L.apertures[codes[k]] = ('C', (w / DPI * INCH,)) if not h else ('R', (w / DPI * INCH, h / DPI * INCH))
        return codes[k]
    for p in js.get('paths', []):
        if not p['ap_w'] or id(p) in drop: continue
        pts = [_mm(p['start']['x'], p['start']['y'])] + [_mm(t['x'], t['y']) for t in p['points']]
        if len(pts) == 1: pts.append(pts[0])
        L.ops.append((True, 'stroke', (ap(p['ap_w'], p['ap_h']), pts)))
    # A flash that opens a run of a new pad size on the very spot of the flash before it is left over from the
    # conversion, not a pad: the A4000T's copper and mask layers start every run that way (all 36 size changes of its
    # TOP layer; none of the 49 on the A4000D's), each a pad of the next size laid over a pad of the last. Such a
    # stray pad joins its neighbours (U156 pins 8 and 9; the power connector's pins) and is left out, and counted.
    last = None   # the size and spot of the flash before
    for f in js.get('flashes', []):
        if not f['ap_w']: continue
        size, spot = (f['ap_w'], f['ap_h']), (f['x'], f['y'])
        stray = last is not None and size != last[0] and spot == last[1]
        last = (size, spot)
        if stray: L.strays = getattr(L, 'strays', 0) + 1; continue
        x, y = _mm(f['x'], f['y'])
        aw, ah = (resize or {}).get(id(f), size)
        L.ops.append((True, 'flash', (ap(aw, ah), x, y)))
        w = aw / DPI * INCH; fl.append((f['ftype'], x, y, w, ah / DPI * INCH if ah else w, not ah))
    return L, fl

def _align(pins, flashes):
    """The shift (mm) that puts the parts list's pins (inches) on the layers' flashed pads: every sampled pin votes for
    each offset to a nearby flash, in 0.005 inch steps, and the most common one wins. It differs from board to board."""
    import numpy as np
    P = np.array(pins) * INCH; F = np.unique(np.round(np.array(flashes), 3), axis=0)   # a through-hole pad is on both layers: one vote
    S = P[np.random.default_rng(0).choice(len(P), min(400, len(P)), replace=False)]
    k = np.round((F[None, :, :] - S[:, None, :]).reshape(-1, 2) / (0.005 * INCH)).astype(np.int64)
    vals, cnt = np.unique(k, axis=0, return_counts=True)
    ox, oy = vals[cnt.argmax()] * 0.005 * INCH
    return float(ox), float(oy)

class _Grid:
    """Points by 1 mm cell, for 'what is within r mm of here'."""
    def __init__(self, items): # items: (x, y, value)
        self.g = collections.defaultdict(list)
        for it in items: self.g[int(math.floor(it[0])), int(math.floor(it[1]))].append(it)
    def near(self, x, y, r):
        best, bd = None, r
        for gx in range(int(math.floor(x - r)), int(math.floor(x + r)) + 1):
            for gy in range(int(math.floor(y - r)), int(math.floor(y + r)) + 1):
                for it in self.g.get((gx, gy), ()):
                    d = math.hypot(it[0] - x, it[1] - y)
                    if d <= bd: best, bd = it, d
        return best

PLANES = ('VCC', 'GND')

def trace_plane(L, px, holes):
    """A negative power plane traced: the copper is everything the artwork does not draw, inside the board border the
    artwork draws itself. holes: [(key, x, y, r)], the drilled holes (mm). Returns {at, size, main, outside, unsure}: at maps
    the key of each hole whose whole drill lies in one copper region to that region's label; size is each label's
    area in pixels; main is the largest region's label (None when there is no copper); outside is how much of the
    raster is copper connected to its frame (outside the drawn border, not board); unsure lists the holes partly in
    copper (on the edge of a clearance or a gap), joined to nothing.

    Copper touching only at a corner is not joined (4-connected), so a gap drawn one pixel wide still separates.
    A hole partly in a clearance or on a gap's edge is not joined to anything: that cannot be told for sure."""
    import numpy as np, scipy.ndimage as nd
    b = L.box()
    if not b: return dict(at={}, size={}, main=None, outside=0.0, unsure=[])
    x0, y0, x1, y1 = box = (b[0] - 1, b[1] - 1, b[2] + 1, b[3] + 1)   # the frame of 1 mm round the artwork is not board
    cu = ~gerber.raster(L, box, px)
    lab, n = nd.label(cu, structure=np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]], bool)); del cu
    frame = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    size = np.bincount(lab.ravel(), minlength=n + 1)
    outside = float(size[frame[frame > 0]].sum()) / lab.size
    keep = np.ones(n + 1, bool); keep[0] = False; keep[frame] = False
    sizes = {int(k): int(size[k]) for k in np.nonzero(keep)[0]}
    main = max(sizes, key=sizes.get) if sizes else None
    H, W = lab.shape; at, unsure = {}, []
    for key, x, y, r in holes:
        cx, cy, rr = (x - x0) / px, (y1 - y) / px, max(r / px, 1.0)
        c0, c1, r0, r1 = int(cx - rr), int(cx + rr) + 1, int(cy - rr), int(cy + rr) + 1
        if c0 < 0 or r0 < 0 or c1 > W or r1 > H: continue
        win = lab[r0:r1, c0:c1]
        yy, xx = np.mgrid[r0:r1, c0:c1]
        got = np.unique(win[(xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= rr * rr])
        if len(got) == 1 and keep[got[0]]: at[key] = int(got[0])
        elif len(got) > 1 or keep[got[0]]: unsure.append(key)
    return dict(at=at, size=sizes, main=main, outside=outside, unsure=unsure)

def _node_names(rows):
    """{node: net name} on a board that copies its names down, or None where the nodes already carry one name each.

    On the A500 Rev 8A every row with no name of its own shows the name of the row before it, whatever its node: U33 pin
    15 is GROUND on node 2, and pin 16, on node 188 with E407 and C33, says GROUND too. 213 nodes carry several names that
    way. The nodes themselves are sound (511 of its 525 joined copper regions hold one node, most of the others a jumper),
    so the node says what is connected and a name belongs to one node only: the one with most rows that did not copy it. A node
    left without a name is still a net, named by its first pin. A name with no clear owner is given to no node."""
    named, nodes = collections.defaultdict(set), collections.defaultdict(set)
    for r in rows:
        n, nm = str(r.get('node') or '').strip(), str(r.get('netname') or '').strip()
        if n not in ('', '0') and nm not in ('', '0'): named[n].add(nm); nodes[nm].add(n)
    if not any(len(v) > 1 for v in [*named.values(), *nodes.values()]): return None
    own = collections.defaultdict(collections.Counter); last = (None, None)
    for r in rows:
        n, nm = str(r.get('node') or '').strip(), str(r.get('netname') or '').strip()
        if n not in ('', '0') and nm not in ('', '0') and not (nm == last[0] and n != last[1]): own[nm][n] += 1
        last = (nm, n)
    out, taken = {}, set()
    for nm, c in own.items():
        top = c.most_common(2)
        if len(top) > 1 and top[0][1] == top[1][1]: continue
        n = top[0][0]
        if n in taken: out.pop(n, None); continue   # two names for one node: neither
        out[n] = nm; taken.add(n)
    return out

def _read(parts_path, bid, fix=None, pads=None):
    """The board's layers, pins (lined up with the copper) and netlist nodes. fix: the board's corrections
    (tools/corrections.py), {(ref, pin): {'was', 'src'}}: the name is taken off the pin, and its node with it.
    pads: the board's pad sizes put right (tools/pads.py), [{'layer', 'parts', 'drawn', 'as', 'why'}]."""
    folder = os.path.dirname(parts_path)
    info = _load(folder, 'pcb-info.json'); comps = _load(folder, 'parts.json').get('comp') or {}
    have = {l['layer'] for l in info.get('layers', [])}
    js = {name: _load(os.path.join(folder, 'layers'), name + '.json')['layer'] for name in [*SIGNAL, *PLANES, 'DRL', 'SST', 'SSB'] if name in have}
    # Film corner marks are drawn at the same places on both outer layers (and the inner ones): an L found at the same
    # corner on TOP and BOT is a mark, not copper, and is left out of the signal layers. On the A600 Rev 2A two lay
    # across edge-connector fingers and joined GROUND, VCC, +12V and -12V (21 December 2026); on the A1200 Rev 1D.1 the
    # four at the key notch of P1 lay across the fingers beside it and joined D_20 to D_22, D_21 to D_23, D_25 to
    # GROUND and D_24 to VCC (28 December 2026). An L on one side only is
    # kept as copper. On the planes a mark is drawn as a gap and kept: a gap can only split copper, never join it.
    marks = set(_legs(js['TOP'])) & set(_legs(js['BOT'])) if 'TOP' in js and 'BOT' in js else set()
    layers, flashes, drops = {}, {}, {}
    for name, j in js.items():
        drops[name] = {id(p) for pt, ps in _legs(j).items() if pt in marks for p in ps} if name in SIGNAL else set()
        layers[name], flashes[name] = _layer(j, drops[name])
    if 'TOP' not in layers or 'BOT' not in layers: raise BoardError('the TOP and BOT copper layers are needed')
    raw = [(float(p['x']), float(p['y'])) for c in comps.values() for p in (c.get('pins') or {}).values()]
    if not raw: raise BoardError('the parts list has no pins')
    ox, oy = _align(raw, [(x, y) for n in ('TOP', 'BOT') for _, x, y, *_ in flashes[n]])
    pin_mm = lambda x, y: (float(x) * INCH + ox, float(y) * INCH + oy)   # parts.json has y up, as gerber.py does
    # Pads the artwork draws at a wrong size (boards/<id>/pads.yaml; the A4000D Rev 2's four lying diodes, whose
    # pads are 3.81 mm squares that cover the tracks between them). A pad is only ever drawn smaller, so the change
    # can part copper and never join it, and only at a size the layer flashes elsewhere, as it stands or turned a
    # quarter. convert() then wants every pin of those parts undisputed.
    resized = []   # (layer, parts, pads changed)
    for e in pads or []:
        name = e['layer']; mm = lambda a: (round(a[0] / DPI * INCH, 2), round((a[1] or a[0]) / DPI * INCH, 2))
        if name not in js or name not in ('TOP', 'BOT'): raise BoardError(f'pads: the board has no {name} copper layer')
        drawn, to = tuple(e['drawn']), tuple(e['as'])
        if not (to[0] <= drawn[0] and to[1] <= drawn[1] and to != drawn): raise BoardError(f'pads: {to[0]} x {to[1]} mm is not smaller than {drawn[0]} x {drawn[1]} mm: a pad may only be drawn smaller')
        used = {mm((f['ap_w'], f['ap_h'])): (f['ap_w'], f['ap_h']) for f in js[name].get('flashes', []) if f['ap_w'] and f['ap_h']}
        ap = used.get(to) or tuple(reversed(used.get(to[::-1], ()))) or None
        if ap is None: raise BoardError(f'pads: the {name} layer flashes no pad of {to[0]} x {to[1]} mm, as it stands or turned a quarter')
        change = {}
        for ref in e['parts']:
            if ref not in comps: raise BoardError(f'pads: the board has no part {ref}')
            at = [pin_mm(p['x'], p['y']) for p in (comps[ref].get('pins') or {}).values()]
            hit = [f for f in js[name].get('flashes', []) if f['ap_h'] and mm((f['ap_w'], f['ap_h'])) == drawn
                   and any(math.dist(_mm(f['x'], f['y']), a) <= max(drawn) / 2 for a in at)]
            if not hit: raise BoardError(f'pads: {ref} has no pad of {drawn[0]} x {drawn[1]} mm on {name}: the entry is out of date')
            change.update((id(f), ap) for f in hit)
        layers[name], flashes[name] = _layer(js[name], drops[name], change)
        resized.append((name, list(e['parts']), len(change)))
    holes = _Grid([(x, y, w) for _, x, y, w, _, _ in flashes.get('DRL', [])])
    pads_at = {n: _Grid([(x, y, (k, w, h, rnd)) for k, x, y, w, h, rnd in flashes[n]]) for n in ('TOP', 'BOT')}
    # A part placed one pin step off its own holes (A4000T CN450: 38 of its 40 pins on a hole, the two past the end of
    # the row on none, every pin on its neighbour's copper). It is moved only when its holes say where it belongs: at
    # least half its pins on a hole where it stands, not all of them, and exactly one step between neighbouring pins
    # that puts every pin on a hole. Anything less clear stays where the data has it.
    moved = {}
    for ref, c in comps.items():
        at = [pin_mm(p['x'], p['y']) for p in (c.get('pins') or {}).values()]
        on_hole = lambda dx, dy: sum(1 for x, y in at if holes.near(x + dx, y + dy, 0.2) is not None)
        if len(at) < 4 or not len(at) / 2 <= on_hole(0, 0) < len(at): continue
        steps = set()
        for x, y in at:
            nx, ny = min((o for o in at if o != (x, y)), key=lambda o: math.dist(o, (x, y)))
            steps |= {(round(nx - x, 3), round(ny - y, 3)), (round(x - nx, 3), round(y - ny, 3))}
        fit = [s for s in steps if on_hole(*s) == len(at)]
        if len(fit) == 1: moved[ref] = fit[0]
    # Pins, in the order the file lists them; a pin on a drill hole goes through the board.
    pins, node = [], []   # (ref, pin, x, y, through, side, netname); the netlist node of each
    fixed = []   # corrected pins: (index, the name taken off, src)
    put = []   # pins put on their pad by a correction: (index, (x, y), src)
    # On some boards (the A500 Rev 8A) a pin on node 0, no connection, carries the name of the row listed before it:
    # the name was copied down, not given. Such a name is no evidence and is left out; a node-0 pin whose name differs
    # from the row before keeps it. Rows run in the file's 'id' order where it has one.
    rows = [p for c in comps.values() for p in (c.get('pins') or {}).values()]
    rows.sort(key=lambda p: int(p['id']) if str(p.get('id') or '').isdigit() else 0)
    named0 = [(a, b) for a, b in zip(rows, rows[1:]) if str(b.get('node') or '').strip() == '0' and str(b.get('netname') or '').strip() not in ('', '0')]
    copies = {id(b) for a, b in named0 if str(b.get('netname')).strip() == str(a.get('netname') or '').strip()}
    copied = copies if len(copies) > 0.8 * len(named0) else set()   # only where the board copies down its names (A500 Rev 8A: all 43)
    owner = _node_names(rows) if copied else None   # there the copying does not stop at node 0
    for ref, c in comps.items():
        side = 1 if c.get('layer') == 'BOT' else 0
        for pn, p in (c.get('pins') or {}).items():
            x, y = pin_mm(p['x'], p['y'])
            if ref in moved: x, y = x + moved[ref][0], y + moved[ref][1]
            nm = '' if id(p) in copied else str(p.get('netname') or '').strip() if owner is None else owner.get(str(p.get('node') or '').strip(), '')   # '0' is the data's placeholder for no name (the A2386 has only that)
            nm = '' if nm == '0' else nm
            f = (fix or {}).get((ref, str(pn)))
            if f is not None and 'at' in f: put.append((len(pins), pin_mm(*f['at']), f['src'])); f = None
            if f is not None:   # a correction: only against the name it was written for
                if nm != f['was']: raise BoardError(f'correction {ref}.{pn}: the data names the pin {nm or "nothing"}, not {f["was"]}: the correction is out of date')
                fixed.append((len(pins), f['was'], f['src'])); nm = ''
            pins.append((ref, str(pn), x, y, holes.near(x, y, 0.2) is not None, side, nm))
            node.append('' if f is not None else str(p.get('node') or '').strip())
    # A pin listed beside its pad, put on it by a correction (A4000T R180F pin 2: 1.2 mm from pin 1, on the battery's
    # track, where its pad is 3.4 mm away). It must lie on no pad now, and at the place given there must be a pad that
    # no pin uses, the same as the pad under another pin of the part.
    placed = []
    for i, (x, y), src in put:
        ref, pn, px_, py_, t, s, nm = pins[i]; own = pads_at['BOT' if s else 'TOP']; who = f'correction {ref}.{pn}'
        if t or own.near(px_, py_, 0.15): raise BoardError(f'{who}: the pin is on a pad already: the correction is out of date')
        like = [own.near(p[2], p[3], 0.05) for j, p in enumerate(pins) if j != i and p[0] == ref]
        h = own.near(x, y, 0.05)
        if h is None or h[2] not in [l[2] for l in like if l] or any((p[4] or p[5] == s) and math.dist(p[2:4], h[:2]) < max(h[2][1:3]) / 2 for j, p in enumerate(pins) if j != i):
            raise BoardError(f"{who}: the copper does not bear it out: a pad that no pin uses, like the one under the part's other pin, must be there")
        pins[i] = (ref, pn, x, y, t, s, nm); placed.append([ref, pn, src])
    # A part listed on the wrong side of the board (A1200 Rev 2B: C2A, C16B, C211B, C211C, C248, R247, R901, R954C;
    # A4000 Rev 2: C211B): no pin of it lies on a pad of the side it is listed on, and every pin lies exactly on a pad of
    # the other side that no other part stands on. It was read against whatever copper happened to run under it. Two
    # surface pins or more, each on a pad of its own; anything less clear stays where the data has it.
    across = []
    by_ref = collections.defaultdict(list)
    for i, p in enumerate(pins): by_ref[p[0]].append(i)
    stands = {s: _Grid([(p[2], p[3], p[0]) for p in pins if p[4] or p[5] == s]) for s in (0, 1)}
    for ref, L in by_ref.items():
        s = pins[L[0]][5]; own, far = (pads_at['BOT'], pads_at['TOP']) if s else (pads_at['TOP'], pads_at['BOT'])
        # A side read from the schematic, for one of two parts listed on the same pads (A1200 Rev 2B: C211A and R205).
        told = (fix or {}).get((ref, None))
        if told and told['side'] == ('BOT' if s else 'TOP'): raise BoardError(f'correction {ref}: the data has it on {told["side"]} already: the correction is out of date')
        shared = told and all(any(pins[j][0] != ref and (pins[j][4] or pins[j][5] == s) and math.dist(pins[i][2:4], pins[j][2:4]) < 0.05 for j in range(len(pins))) for i in L)
        if len(L) < 2 or any(pins[i][4] or own.near(pins[i][2], pins[i][3], 0.15) and not shared for i in L): continue
        hit = [far.near(pins[i][2], pins[i][3], 0.05) for i in L]
        if None in hit or len({(h[0], h[1]) for h in hit}) < len(L) or any(stands[1 - s].near(h[0], h[1], max(h[2][1:3]) / 2) for h in hit): continue
        for i in L: pins[i] = pins[i][:5] + (1 - s,) + pins[i][6:]
        comps[ref] = dict(comps[ref], layer='TOP' if s else 'BOT'); across.append(ref)
    sides = {r for r, n in fix or {} if n is None}
    if sides - set(by_ref): raise BoardError(f'corrections for parts the board does not have: {", ".join(sorted(sides - set(by_ref)))}')
    if sides - set(across): raise BoardError(f'correction {", ".join(sorted(sides - set(across)))}: the copper does not bear it out: another part must stand on its pads, and pads of its own be free on the other side')
    gone = sorted(f'{r}.{n}' for r, n in {k for k in fix or {} if k[1] is not None} - {(pins[i][0], pins[i][1]) for i, _, _ in fixed + put})
    if gone: raise BoardError(f'corrections for pins the board does not have: {", ".join(gone)}')
    # Card-edge connectors (the A600's P9, the A1200 Rev 1D.1's and CD32's P1): the parts list puts two pins at every
    # place, one for each face of the board edge, and says for neither which face it is on. Such a part is every pin
    # of it sharing its place with exactly one other, none on a hole, four places or more. The faces are told in
    # convert(), from the copper.
    edge = {}   # ref -> [(i, j)]: the two pins at each place, in pin order
    spots = collections.defaultdict(lambda: collections.defaultdict(list))
    for i, (ref, _, x, y, t, _, _) in enumerate(pins): spots[ref][(round(x, 4), round(y, 4))].append(i)
    num = lambda i: (0, int(pins[i][1])) if pins[i][1].isdigit() else (1, i)
    for ref, at in spots.items():
        if len(at) >= 4 and all(len(v) == 2 for v in at.values()) and not any(pins[i][4] for v in at.values() for i in v):
            edge[ref] = [tuple(sorted(v, key=num)) for v in at.values()]
    on = sum(1 for _, _, x, y, t, s, _ in pins if pads_at['BOT' if s and not t else 'TOP'].near(x, y, 0.15))
    if on < 0.85 * len(pins):
        raise BoardError(f'only {on} of {len(pins)} pins lie on a pad in the copper: the parts and layers do not line up')
    print(bid, f'pins lined up with the copper at ({ox:.2f}, {oy:.2f}) mm: {on} of {len(pins)} on a flashed pad')
    return comps, layers, flashes, pins, node, holes, pads_at, on, moved, edge, fixed, across, placed, resized

def _holes(pins, flashes):
    """The drilled holes the planes can reach: through-hole pins ('pin', i) and the vias no pin uses ('via', i), as
    (key, x, y, drill radius) in mm, and the vias as (x, y, drill)."""
    tpins = _Grid([(x, y, i) for i, (_, _, x, y, t, _, _) in enumerate(pins) if t])
    drl = _Grid([(x, y, w) for _, x, y, w, _, _ in flashes.get('DRL', [])])
    vias = [(x, y, w) for _, x, y, w, _, _ in flashes.get('DRL', []) if tpins.near(x, y, 0.2) is None]
    out = [(('pin', i), x, y, drl.near(x, y, 0.2)[2] / 2) for i, (_, _, x, y, t, _, _) in enumerate(pins) if t]
    return out + [(('via', i), x, y, w / 2) for i, (x, y, w) in enumerate(vias)], vias

def _art(L):
    """A layer's drawing, for telling two layers drawn the same apart."""
    return sorted((k, str(d)) for _, k, d in L.ops)

def planes(layers, holes, px=0.03175):
    """{plane name: trace_plane(...)} for the VCC and GND layers the board has."""
    return {n: trace_plane(layers[n], px, holes) for n in PLANES if n in layers}

def plane_check(parts_path, px=0.03175):
    """The planes traced on a board with a netlist, against its pin names: {plane: {name: [pins joined to the main
    region carrying it], 'missed': {name: {reason: count}}, 'same_art': bool}}. Pins are 'REF.PIN'; '' is no name.
    The missed counts are for the through-hole pins carrying the main region's most common name that the tracing does
    not join to it: 'clearance' (the hole lies in one), 'edge' (partly in one), 'island' (in another region)."""
    comps, layers, flashes, pins, node, holes, pads_at, on, *_ = _read(parts_path, os.path.basename(os.path.dirname(parts_path)))
    hl = _holes(pins, flashes)[0]
    same = all(n in layers for n in PLANES) and _art(layers['VCC']) == _art(layers['GND'])
    out = {}
    for name, T in planes(layers, hl, px).items():
        got = collections.defaultdict(list)
        for k, v in T['at'].items():
            if k[0] == 'pin' and v == T['main']: got[pins[k[1]][6]].append(f'{pins[k[1]][0]}.{pins[k[1]][1]}')
        top = max((n for n in got if n), key=lambda n: len(got[n]), default=None)
        unsure = set(T['unsure']); missed = collections.Counter()
        for k, *_ in hl:
            if k[0] == 'pin' and pins[k[1]][6] == top and T['at'].get(k) != T['main']:
                missed['edge' if k in unsure else 'island' if k in T['at'] else 'clearance'] += 1
        out[name] = dict(got, missed={top: dict(missed)}, same_art=same)
    return out

def convert(parts_path, meta, px=0.03175, sheet=None, settle=False, fix=None, probe=None, pads=None):
    """sheet: the schematic's pins, {ref: {pin: [name, page, x, y]}} (schread.read_pdf), or None. With a sheet each
    disputed pin gains what the sheet calls it ([name, page, x, y], or None where the sheet names it nothing); with
    settle=True a disputed pin takes the net the schematic confirms as the only one on its copper (rule (c), see sheet_net below).
    fix: the board's corrections (tools/corrections.py): each takes a wrong netlist name off a pin, where the copper bears it out.
    probe: a dict that takes the pins and the copper joining them as read here (tools/board_checks.py).
    pads: the board's pad sizes put right (tools/pads.py): pads the artwork draws too big, drawn at their own size."""
    import numpy as np, scipy.ndimage as nd
    folder = os.path.dirname(parts_path)
    comps, layers, flashes, pins, node, holes, pads_at, on, moved, edge, fixed, across, placed, resized = _read(parts_path, meta['id'], fix, pads)
    # The area to draw: every layer's artwork, plus a margin.
    bx = [L.box() for n, L in layers.items() if n in SIGNAL and L.box()]
    box = (min(b[0] for b in bx) - 1, min(b[1] for b in bx) - 1, max(b[2] for b in bx) + 1, max(b[3] for b in bx) + 1)
    tpins = _Grid([(x, y, i) for i, (_, _, x, y, t, _, _) in enumerate(pins) if t])
    vias = [(x, y, w) for _, x, y, w, _, _ in flashes.get('DRL', []) if tpins.near(x, y, 0.2) is None]   # holes no pin uses
    want = collections.defaultdict(list)   # layer index -> [(key, x, y)]
    paired = {i for ps in edge.values() for pr in ps for i in pr}
    for i, (_, _, x, y, t, s, _) in enumerate(pins):
        if i in paired:   # a card-edge pin: the copper under it on each face, kept apart until its face is told
            for li in (0, 1): want[li].append((('face', i, li), x, y))
            continue
        for li in (range(len(SIGNAL)) if t else (s,)): want[li].append((('pin', i), x, y))
    for i, (x, y, _) in enumerate(vias):
        for li in range(len(SIGNAL)): want[li].append((('via', i), x, y))
    for li, name in enumerate(SIGNAL):
        if name not in layers: continue
        for k, (dark, kind, d) in enumerate(layers[name].ops):
            if kind == 'stroke': want[li].append((('stroke', li, k), *d[1][0]))
    uf = _UF(); region_of = {}
    x0, y0, x1, y1 = box
    for li, name in enumerate(SIGNAL):
        if name not in layers: continue
        img = gerber.raster(layers[name], box, px)
        lab, _ = nd.label(img, structure=np.ones((3, 3), bool)); del img
        Hh, W = lab.shape
        for key, x, y in want[li]:
            c, r = int((x - x0) / px), int((y1 - y) / px)
            if not (0 <= r < Hh and 0 <= c < W): continue
            v = int(lab[r, c])   # no copper right there: not joined (never borrowed from a neighbouring track)
            if v: region_of.setdefault(key, []).append((li, v)); uf.find((li, v))
        del lab
    netlist = any(p[6] for p in pins)
    # The VCC and GND planes, on a board with no netlist names only (the netlist names the supply pins elsewhere, and
    # stays the authority there). Not traced when the two layers draw the same artwork (the A4000T Rev 4's VCC layer
    # is a copy of its GND layer), as then neither layer's name can be trusted.
    plane_main = {}   # plane name -> its main region's key, where the region is most of the plane's copper
    if not netlist and all(n in layers for n in PLANES) and _art(layers['VCC']) == _art(layers['GND']):
        print(meta['id'], 'the VCC and GND layers draw the same artwork: the planes are not traced')
    elif not netlist:
        for name, T in planes(layers, _holes(pins, flashes)[0], px).items():
            for key, v in T['at'].items(): region_of.setdefault(key, []).append((name, v)); uf.find((name, v))
            tot = sum(T['size'].values())
            if T['main'] is not None and T['size'][T['main']] > 0.5 * tot: plane_main[name] = (name, T['main'])
            print(meta['id'], f'{name} plane: {len(T["size"])} copper regions, the largest {T["size"][T["main"]] / tot:.1%} of it' if tot else f'{name} plane: no copper inside a drawn border',
                  f'joins {sum(1 for k in T["at"] if k[0] == "pin")} pins and {sum(1 for k in T["at"] if k[0] == "via")} vias; {len(T["unsure"])} holes on a clearance edge left unjoined')
    for key, rs in region_of.items():   # plated holes join their copper on every layer
        if key[0] == 'via' or (key[0] == 'pin' and pins[key[1]][4]):
            for r in rs[1:]: uf.union(rs[0], r)
    def root(key):
        rs = region_of.get(key)
        return uf.find(rs[0]) if rs else None
    # Card-edge parts: the two pins at a place are on opposite faces, and the netlist says which way round: by a pin's
    # name, or where the board has no names (the A2386SX) by its node number. One way is taken only where at least
    # eight of the part's pins find their own name or node on the copper of that face and not on the other face's, and
    # no pin of the part says the same for the other way. A pin then takes the copper of its face alone. Where the
    # netlist does not say, neither pin of a place takes any copper, as either could be on either face.
    faces = {}   # ref -> 0 (the first pin of each place on top, the second on the bottom), 1 (the other way) or None
    if edge:
        mark = lambda i: pins[i][6] if netlist else ('node', node[i]) if node[i] not in ('', '0') else None
        named = collections.defaultdict(set)   # a region's names (or nodes), from the pins that are not card-edge pins
        for i in range(len(pins)):
            if i not in paired and mark(i) and root(('pin', i)) is not None: named[root(('pin', i))].add(mark(i))
        has = lambda i, li: mark(i) in named.get(root(('face', i, li)), ())
        for ref, prs in edge.items():
            score = [0, 0]   # pins that find their name only this way
            for a, b in prs:
                for way, (i, li) in ((0, (a, 0)), (0, (b, 1)), (1, (a, 1)), (1, (b, 0))):
                    if mark(i) and has(i, li) and not has(i, 1 - li): score[way] += 1
            faces[ref] = 0 if score[0] >= 8 and not score[1] else 1 if score[1] >= 8 and not score[0] else None
            for a, b in prs:
                for i, li in (((a, 0), (b, 1)) if faces[ref] == 0 else ((a, 1), (b, 0)) if faces[ref] == 1 else ()):
                    if ('face', i, li) in region_of: region_of[('pin', i)] = region_of[('face', i, li)]
                    pins[i] = pins[i][:5] + (li,) + pins[i][6:]
        for k in [k for k in region_of if k[0] == 'face']: del region_of[k]
    # Names per joined region, from the netlist.
    members = collections.defaultdict(list)
    for i, p in enumerate(pins):
        r = root(('pin', i))
        if r is not None: members[r].append(i)
    # Two pins of a part with their names exchanged (a part drawn turned round, or a slip in the netlist; A4000T C163B,
    # C165A, CN450 pins 6 and 16): each lies on copper that carries the other's name on some other pin and its own on
    # none. Both sides must say so, and a pin that could pair with two others is left alone. The two exchange their
    # names and nodes; the copper is not changed.
    swapped = []
    if netlist:
        other = lambda i: {pins[o][6] for o in members.get(root(('pin', i)), ()) if o != i and pins[o][6]}
        by_ref = collections.defaultdict(list)
        for i, p in enumerate(pins):
            if p[6]: by_ref[p[0]].append(i)
        pairs = []
        for L in by_ref.values():
            cu = {i: other(i) for i in L}
            pairs += [(a, b) for k, a in enumerate(L) for b in L[k + 1:] if pins[a][6] != pins[b][6]
                      and pins[b][6] in cu[a] and pins[a][6] not in cu[a] and pins[a][6] in cu[b] and pins[b][6] not in cu[b]]
        times = collections.Counter(i for pr in pairs for i in pr)
        for a, b in pairs:
            if times[a] > 1 or times[b] > 1: continue
            pins[a], pins[b] = pins[a][:6] + (pins[b][6],), pins[b][:6] + (pins[a][6],)
            node[a], node[b] = node[b], node[a]
            swapped.append([pins[a][0], pins[a][1], pins[b][1]])
    # Corrections (tools/corrections.py): a name taken off a pin must be borne out by the copper, or the build stops.
    # The pin's copper may join no other pin the netlist gives that name. And where the name is a plane's supply (the
    # name most pins in the plane's main region carry), no hole on the pin's copper, pin or via, may lie in that region
    # or on the edge of a clearance in it: a pin grounded through a via looks alone on its copper too.
    corrected = []
    if fixed:
        P = planes(layers, _holes(pins, flashes)[0], px); supply = {}
        for n, T in P.items():
            c = collections.Counter(pins[k[1]][6] for k, v in T['at'].items() if k[0] == 'pin' and v == T['main'] and pins[k[1]][6])
            if c: supply[n] = c.most_common(1)[0][0]
        on_root = collections.defaultdict(list)
        for key in region_of:
            if key[0] in ('pin', 'via'): on_root[root(key)].append(key)
        for i, was, src in fixed:
            who = f'{pins[i][0]}.{pins[i][1]}'; r = root(('pin', i))
            if r is None: raise BoardError(f'correction {who}: the pin lies on no copper, so the copper cannot bear it out')
            same = [f'{pins[o][0]}.{pins[o][1]}' for o in members[r] if o != i and pins[o][6] == was]
            if same: raise BoardError(f'correction {who}: its copper joins {same[0]}, which the netlist names {was} too: the copper does not bear the correction out')
            for n, T in P.items():
                if supply.get(n) != was: continue
                unsure = set(T['unsure'])
                if any(T['at'].get(k) == T['main'] or k in unsure for k in on_root[r]):
                    raise BoardError(f'correction {who}: a hole on its copper lies in the {n} plane, which carries {was}: the copper does not bear the correction out')
            corrected.append([pins[i][0], pins[i][1], was, src])
    if probe is not None:   # tools/board_checks.py: the copper as read here, before any net is named from it
        probe.update(pins=pins, members=members, root=root, keys=[k for k in region_of if k[0] in ('pin', 'via')],
                     layers=layers, flashes=flashes, pads_at=pads_at, px=px)
    nets, idx = [], {}
    def nid(name):
        if name not in idx: idx[name] = len(nets); nets.append(name)
        return idx[name]
    for p in pins:   # every netlist name, in file order
        if p[6] and netlist: nid(p[6])
    # A region's name: the one name its pins agree on. Where its pins carry several names, the one that at least two of
    # them share (the copper confirms it); if none or several do, the region's copper gets no net.
    region_net, conflicts, contradicted, from_copper, shorted = {}, 0, 0, 0, 0
    count = {r: collections.Counter(pins[i][6] for i in ms if pins[i][6] and netlist) for r, ms in members.items()}
    for r, ms in members.items():
        c = count[r]; sure = [n for n, k in c.items() if k >= 2]
        if len(c) == 1: region_net[r] = nid(next(iter(c)))
        elif len(c) > 1:
            conflicts += 1
            if len(sure) == 1: region_net[r] = nid(sure[0])
        elif len(ms) > 1:   # copper joins pins the netlist names nothing (or there is no netlist): a generated name,
            on = [n for n, k in plane_main.items() if uf.find(k) == r]   # or the plane's own name for its main region
            if len(on) > 1: shorted += 1; continue   # copper joining both planes: a short in the data, no name
            a = pins[ms[0]]; region_net[r] = nid(on[0] if on else f'Net-({a[0]}-{a[1]})')
    def pin_net(i):
        """The netlist name where the copper agrees with it; unknown where the copper joins the pin to pins named
        otherwise (so a pad never shows a name its own copper does not carry). A pin alone on its copper (a plane pin)
        keeps its name; a pin the netlist names nothing takes its copper's name."""
        nm, r = pins[i][6] if netlist else '', root(('pin', i))
        if nm:
            if r is None or len(members[r]) == 1: return nid(nm)
            return region_net[r] if region_net.get(r, -1) >= 0 and region_net[r] == nid(nm) else -1
        return region_net.get(r, -1)
    net = lambda key: region_net.get(root(key), -1)
    # The netlist's unnamed nodes (CD32 U30 pin 12 is on node 420 with other pins, but the node has no name). They
    # only ever fill in pins that are otherwise unknown, never change a pin that has a net: when none of a node's pins
    # has a net, they share a generated one; when those that have one all agree, the rest join it; else nothing.
    # Node 0 is no connection.
    final = {i: pin_net(i) for i in range(len(pins))}
    on_node, named = collections.defaultdict(list), collections.defaultdict(set)
    for i, n_ in enumerate(node):
        if n_ in ('', '0'): continue
        if pins[i][6]: named[n_].add(pins[i][6])
        else: on_node[n_].append(i)
    # a board where one node still carries several names has no netlist in its node numbers: nothing is filled from them
    # (the A500 Rev 8A did until _node_names settled whose each name is)
    if any(len(v) > 1 for v in named.values()): on_node = {}
    by_node = 0
    for n_, ms in on_node.items():
        if (len(ms) < 2 and not named[n_]) or all(final[i] >= 0 for i in ms): continue
        have = {final[i] for i in ms if final[i] >= 0}
        if named[n_]: have |= {nid(next(iter(named[n_])))}   # the node's own name: its unnamed pins are that signal
        if len(have) > 1: continue
        mine = set(ms)
        def clear(i, to):   # its copper joins only this node's pins, or pins already on the net it would take
            r = root(('pin', i))
            return r is None or all(o in mine or final[o] == to for o in members[r] if o != i)
        to = have.pop() if have else -2   # -2: a new net, named below only if some pin takes it
        fill = [i for i in ms if final[i] < 0 and clear(i, to)]
        if not fill or (to == -2 and len(fill) + sum(1 for i in ms if final[i] >= 0) < 2): continue
        if to == -2: to = nid(f'Net-({pins[fill[0]][0]}-{pins[fill[0]][1]})')
        for i in fill: final[i] = to; by_node += 1
    for r, ms in members.items():   # copper no name reached, whose pins now all share one net, carries it
        if region_net.get(r, -1) < 0:
            got = {final[i] for i in ms}
            if len(got) == 1 and min(got) >= 0: region_net[r] = got.pop()
    # The board edge: the data has none, so a rectangle round the flashed pads and vias of the outer copper, plus 2 mm.
    # (Silk and stray artwork reach far outside the board on some of the boards.)
    # film targets: a round flash at each corner of the film with no other flash within 10 mm, on one side or both
    at = sorted({(round(x, 2), round(y, 2)) for n in ('TOP', 'BOT') for _, x, y, *_ in flashes[n]})
    near = collections.defaultdict(list)
    for p in at: near[int(p[0] // 10), int(p[1] // 10)].append(p)
    def alone(p):
        cx, cy = int(p[0] // 10), int(p[1] // 10)
        return not any(q != p and math.dist(p, q) <= 10 for i in (-1, 0, 1) for j in (-1, 0, 1) for q in near[cx + i, cy + j])
    kept = [p for p in at if not alone(p)]
    if len(kept) < 0.9 * len(at): kept = at   # a sparse board (a test's): keep them all
    fx = [x for x, _ in kept]; fy = [y for _, y in kept]
    def span(v):   # registration marks and stray artwork lie apart from the board: keep the group of flashes that holds
        v = sorted(v); groups = [[v[0]]]   # nearly all of them, split wherever no flash lies within 15 mm
        for x in v[1:]:
            if x - groups[-1][-1] > 15: groups.append([x])
            else: groups[-1].append(x)
        g = max(groups, key=len)
        if len(g) >= 0.8 * len(v): return g[0], g[-1]
        i, j = 0, len(v) - 1   # no group stands out (a sparse board): drop lone ends more than 10 mm from the next flash
        while j - i > 1 and v[i + 1] - v[i] > 10: i += 1
        while j - i > 1 and v[j] - v[j - 1] > 10: j -= 1
        return v[i], v[j]
    (l, r_), (b0, t0) = span(fx), span(fy); l, b0, r_, t0 = l - 2, b0 - 2, r_ + 2, t0 + 2
    outline = [[q(l), q(-t0), q(r_), q(-t0), q(r_), q(-b0), q(l), q(-b0), q(l), q(-t0)]]
    # Parts; a part whose pins all lie off the board (a few are parked beside it in the data) is left out and counted.
    parts = []; off_board = []; stray = []; by_ref = collections.defaultdict(list)
    for i, p in enumerate(pins):
        if l <= p[2] <= r_ and b0 <= p[3] <= t0: by_ref[p[0]].append(i)
        else: stray.append(f'{p[0]}-{p[1]}')   # a pin placed off the board (a slip in the data): left out, counted
    off_board = sorted({ref for ref in comps if ref not in by_ref and any(s.split('-')[0] == ref for s in stray)})
    disputed = []
    def joined(i, nm):   # every netlist name the pin's copper joins, as [name, pins, up to 8 of them]: its own name first
        by = collections.defaultdict(list)
        for o in members.get(root(('pin', i)), []):
            if o != i: by[pins[o][6]].append(f'{pins[o][0]}.{pins[o][1]}')
        order = sorted(by, key=lambda n: (n != nm, -len(by[n]), n))
        return [[n, len(by[n]), sorted(by[n])[:8]] for n in order]
    # Rule (c): a disputed pin is settled only on a three-way agreement: its own netlist name is S, the sheet calls it
    # S, and its copper joins another pin whose netlist name is S that the sheet calls S too. And the copper must
    # decide (the owner's strict rule, 18 December 2026): among the region's pins whose own netlist name the sheet also
    # gives them, S must be the only name so confirmed. A region where the sheet confirms S and another name as well
    # (A4000T: R_W beside _DSACK1, +12V beside GROUND) settles nothing. The pin then takes that net. A sheet name that contradicts the pin's own netlist name never settles it: in a disputed region the copper
    # joins several names, so it cannot single one out, and the sheet must not override the netlist on its own.
    # 'NC' and '' (the sheet does not know) settle nothing. A part of two or three pins may be numbered the other way
    # round on the sheet than on the board (about half of them on one board), so its pins settle only when every pin
    # the sheet names agrees with the copper in the same orientation.
    import pinouts
    def no_name(n): return n.strip().upper() in ('NC', 'N/C', 'N.C.') or pinouts.norm(n) == 'NC'
    def on_sheet(i):   # [name, page, x, y] where the sheet names the pin, else None
        e = (sheet or {}).get(pins[i][0], {}).get(pins[i][1])
        return list(e) if e and str(e[0]).strip() else None
    def same_way(o):   # a witness on a part of two or three pins counts only if the sheet names each of its pins as the netlist does
        ps = by_ref.get(pins[o][0], [])
        return len(ps) > 3 or all(not on_sheet(k) or (pins[k][6] and pinouts.norm(on_sheet(k)[0]) == pinouts.norm(pins[k][6])) for k in ps)
    def sheet_net(i):   # the net the sheet and the copper agree the pin is on, or None
        e = on_sheet(i)
        if not e or no_name(e[0]): return None
        s_ = pinouts.norm(e[0])
        if not pins[i][6] or pinouts.norm(pins[i][6]) != s_: return None   # the sheet contradicts the pin's own netlist name
        region = members.get(root(('pin', i)), [])
        confirmed = {pinouts.norm(pins[o][6]) for o in region if pins[o][6] and on_sheet(o) and not no_name(on_sheet(o)[0])
                     and pinouts.norm(on_sheet(o)[0]) == pinouts.norm(pins[o][6])}
        if confirmed != {s_}: return None   # the sheet confirms another name on this copper too: the copper does not decide
        got = {pins[o][6] for o in region if o != i and pins[o][6] and pinouts.norm(pins[o][6]) == s_
               and on_sheet(o) and pinouts.norm(on_sheet(o)[0]) == s_ and same_way(o)}
        return nid(got.pop()) if len(got) == 1 else None
    def oriented(ps):   # every pin of the part the sheet names, the sheet names as the netlist does
        return all(not on_sheet(i) or (not no_name(on_sheet(i)[0]) and pins[i][6] and pinouts.norm(on_sheet(i)[0]) == pinouts.norm(pins[i][6])) for i in ps)
    from_sheet = []
    for ref, c in comps.items():
        ps = by_ref.get(ref)
        if not ps: continue
        side = 1 if c.get('layer') == 'BOT' else 0
        out, loc = [], []
        if netlist and settle and sheet:
            small_ok = len(ps) > 3 or oriented(ps)
            for i in ps:
                if pins[i][6] and pin_net(i) < 0 and final[i] < 0 and small_ok:
                    to = sheet_net(i)
                    if to is not None:
                        final[i] = to; e = on_sheet(i); from_sheet.append([ref, pins[i][1], *e[1:]])
        for i in ps:
            _, pn, x, y, t, s, nm = pins[i]
            if netlist and not nm and pin_net(i) >= 0: from_copper += 1
            if netlist and nm and pin_net(i) < 0:   # the netlist and the copper disagree: keep both for the viewer to show
                contradicted += 1
                if final[i] < 0:
                    disputed.append([ref, pn, nm, region_net.get(root(('pin', i)), -1), joined(i, nm)] + ([on_sheet(i)] if sheet is not None else []))
            f = pads_at['BOT' if s and not t else 'TOP'].near(x, y, 0.15)
            if f: _, w, h, rnd = f[2]; x, y = f[0], f[1]
            else: w = h = 1.0; rnd = True
            out.append([pn, q(x), q(-y), q(w), q(h), 0, int(rnd), 2 if t else s, final[i]])
            loc.append((x, -y, w, h, t))
        parts.append([ref, '', side, out, [], _body(ref, '', loc)])
    # Silk: each line goes to the part on its side whose pads, widened by 1.5 mm, hold its middle (the smallest such part).
    boxes = []
    for k, p in enumerate(parts):
        xs = [a[1] for a in p[3]]; ys = [a[2] for a in p[3]]
        boxes.append((min(xs) - 150, min(ys) - 150, max(xs) + 150, max(ys) + 150, p[2], k))
    cell = collections.defaultdict(list)
    for b in boxes:
        for gx in range(b[0] // 1000, b[2] // 1000 + 1):
            for gy in range(b[1] // 1000, b[3] // 1000 + 1): cell[gx, gy].append(b)
    silk = []   # silkscreen no part claims: [side, x, y, x, y, ...]
    for name, side in (('SST', 0), ('SSB', 1)):
        if name not in layers: continue
        for _, kind, d in layers[name].ops:
            if kind != 'stroke': continue
            pts = [(q(x), q(-y)) for x, y in d[1]]
            xs_, ys_ = [x for x, _ in pts], [y for _, y in pts]
            sx0, sy0, sx1, sy1 = min(xs_), min(ys_), max(xs_), max(ys_)
            mx, my = (sx0 + sx1) // 2, (sy0 + sy1) // 2   # the middle of the whole stroke: a closed outline's ends sit on a corner
            def fits(b):   # its middle on the part, and all of it close round the part (outlines sit a little outside the pads)
                m = 300 + (max(b[2] - b[0], b[3] - b[1]) - 300) // 10
                return b[4] == side and b[0] <= mx <= b[2] and b[1] <= my <= b[3] and sx0 >= b[0] - m and sx1 <= b[2] + m and sy0 >= b[1] - m and sy1 <= b[3] + m
            hit = [b for b in cell.get((mx // 1000, my // 1000), ()) if fits(b)]
            flat = [v for pt in pts for v in pt]
            if hit:
                b = min(hit, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
                parts[b[5]][4].append(flat)
            else: silk.append([side, *flat])   # board markings and anything no part claims: still drawn, as printed
    # Copper for drawing
    tr = collections.defaultdict(lambda: [[], [], [], []])
    for li, name in enumerate(SIGNAL):
        if name not in layers: continue
        G = layers[name]
        for k, (dark, kind, d) in enumerate(G.ops):
            if kind != 'stroke': continue
            _, prm = G.apertures[d[0]]; w = prm[0] if len(prm) == 1 else min(prm)
            s = tr[net(('stroke', li, k))][li]
            for (ax, ay), (bx2, by2) in zip(d[1], d[1][1:]):
                s += [q(ax), q(-ay), q(bx2), q(-by2), q(w)]
    vlist = []
    for i, (x, y, w) in enumerate(vias):
        f = pads_at['TOP'].near(x, y, 0.15)
        vlist.append([q(x), q(-y), q(f[2][1] if f else w), net(('via', i))])
    d = dict(meta, nets=nets, tracks=[[k, *v] for k, v in tr.items()], vias=vlist, polys=[], parts=parts, outline=outline, **({'silk': silk} if silk else {}))
    import silk as _silk   # the printed silkscreen: the SST and SSB layers as they are, in the copper's frame
    ox_, oy_ = outline[0][0::2], outline[0][1::2]; obox = (min(ox_), min(oy_), max(ox_), max(oy_))
    screen = [_silk.check_box(_silk.items(layers[n], lambda x, y: (x * 100, -y * 100)), obox)[0] if n in layers else [] for n in ('SST', 'SSB')]
    if screen[0] or screen[1]: d['silkscreen'] = [_silk.pack(x) for x in screen]; d['silkscreen_from'] = ' and '.join(n for n in ('SST', 'SSB') if n in layers) + ' layers from amigapcb_data'
    if moved: d['moved'] = [[ref, q(dx), q(-dy)] for ref, (dx, dy) in sorted(moved.items())]   # parts put back on their holes
    if across: d['other_side'] = sorted(across)   # parts listed on the wrong side, put on the side their pads are on
    if placed: d['placed'] = placed   # pins put on the pad a correction names: [ref, pin, src]
    if swapped: d['swapped'] = swapped   # pins whose netlist names were exchanged: [ref, pin, pin]
    if corrected: d['corrected'] = corrected   # pins a wrong netlist name was taken off: [ref, pin, the name, src]
    if disputed: d['disputed'] = disputed
    still = sorted({f'{x[0]}.{x[1]}' for x in disputed} & {f'{p[0]}.{p[1]}' for p in pins if any(p[0] in parts_ for _, parts_, _ in resized)})
    if still: raise BoardError(f'pads: {", ".join(still)} are still disputed with the pads drawn smaller: the entry does not put the copper right')
    if from_sheet: d['from_sheet'] = from_sheet
    if not netlist: d['copper_only'] = True
    print(meta['id'], f'{len(pins)} pins ({on} on a pad), {len(parts)} parts, {len(nets)} nets, {len(vlist)} vias;',
          f'{len(off_board)} parts and {len(stray)} pins off the board left out {stray[:8]}; {conflicts} copper regions whose pins carry different netlist names; {contradicted} pins whose netlist name the copper contradicts '
          f'(shown as unknown); {from_copper} pins the netlist names nothing, named by their copper; '
          f'{by_node} pins connected by an unnamed netlist node; '
          f'{sum(getattr(layers[n], "strays", 0) for n in SIGNAL if n in layers)} stray pads on a size change left out of the copper; '
          f'{len(moved)} parts moved one pin step onto their holes {sorted(moved)}; '
          f'{len(across)} parts put on the side their pads are on {sorted(across)}; '
          f'{len(placed)} pins put on their pad {[f"{a}.{b}" for a, b, _ in placed]}; '
          f'{len(corrected)} wrong netlist names taken off their pins {[f"{a}.{b}" for a, b, *_ in corrected]}'
          f'; {len(swapped)} pairs of pins given each other\'s netlist names {[f"{r}.{a}/{b}" for r, a, b in swapped]}'
          f'; {sum(k for _, _, k in resized)} pads drawn at their own size {[r for _, ps, _ in resized for r in ps]}'
          + ''.join(f'; card-edge {ref}: ' + ('the faces of its pins not told by the netlist, no copper taken' if w is None else f'pin {pins[edge[ref][0][w]][1]} and its like on top, pin {pins[edge[ref][0][1 - w]][1]} and its like on the bottom') for ref, w in sorted(faces.items()))
          + (f'; {shorted} copper regions joining both planes, left without a net' if shorted else '')
          + (f'; {len(from_sheet)} disputed pins settled where the schematic confirms only their name on the copper' if sheet else ''))
    return d
