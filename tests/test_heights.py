import json, math, os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from heights import estimate

def rows(n, pitch, gap, th=False):
    """Two rows of n/2 pads, like a DIP or SOIC."""
    h = n // 2
    return [(i * pitch, 0, th) for i in range(h)] + [(i * pitch, gap, th) for i in range(h)]

def square(n, pitch):
    """Pads on four sides, like a PLCC or QFP."""
    s = n // 4; L = (s + 1) * pitch
    return ([(i * pitch, 0, False) for i in range(s)] + [(L, i * pitch, False) for i in range(s)]
            + [(i * pitch, L, False) for i in range(s)] + [(0, i * pitch + pitch, False) for i in range(s)])

def test_kicad_footprint_names():
    assert estimate('U1', 'DIP-20_W7.62mm_Socket', rows(20, 2.54, 7.62, True), 6.4, 25) == ('socket', 6.0)
    assert estimate('U2', 'DIP-14_W7.62mm', rows(14, 2.54, 7.62, True), 6.4, 19) == ('ic', 4.5)
    assert estimate('C5', 'CP_Radial_D8.0mm_P5.00mm', [(0, 0, True), (5, 0, True)], 8, 8) == ('radial', 11.5)
    assert estimate('C7', 'CP_Radial_D12.5mm_P5.00mm', [(0, 0, True), (5, 0, True)], 12.5, 12.5) == ('radial', 20.0)
    assert estimate('R1', 'R_Axial_DIN0309_L9.0mm_D3.2mm_P12.70mm_Horizontal', [(0, 0, True), (12.7, 0, True)], 3.2, 9) == ('axial', 3.2)
    assert estimate('C9', 'C_Rect_L11.5mm_W2.0mm_P10.00mm_MKT', [(0, 0, True), (10, 0, True)], 2, 11.5) == ('film', 6.5)
    assert estimate('MH1', 'MountingHole_4mm_Pad', [(0, 0, True)], 4, 4)[1] == 0
    assert estimate('CN1', 'Zorro', rows(100, 2.54, 2.54, True), 10, 130) == ('conn', 10.0)
    assert estimate('RN1', 'R_Array_SIP10', [(i * 2.54, 0, True) for i in range(10)], 2.5, 25) == ('sip', 5.0)
    assert estimate('Q1', 'TO-92_Inline', [(0, 0, True), (1.27, 0, True), (2.54, 0, True)], 4, 5) == ('to92', 4.8)

def test_anonymous_packages_by_reference_and_pads():
    assert estimate('R70', 'PACKAGE_0002', [(0, 0, False), (1.9, 0, False)], 1.25, 2.0) == ('chip', 0.6)
    assert estimate('U300', 'PACKAGE_0045', rows(20, 1.27, 9.4), 7.5, 12.8) == ('ic', 1.75)
    assert estimate('U100', 'PACKAGE_0087', square(84, 1.27), 29, 29) == ('ic', 4.5)
    assert estimate('U200', 'PACKAGE_0090', square(160, 0.65), 28, 28) == ('ic', 2.5)
    assert estimate('U400', 'PACKAGE_0001', rows(28, 2.54, 15.24, True), 14, 36) == ('ic', 4.5)
    assert estimate('Q5', 'PACKAGE_0009', [(0, 0, False), (1.9, 0, False), (0.95, 2.2, False)], 1.3, 2.9) == ('ic', 1.1)
    assert estimate('TP1', 'PACKAGE_0099', [(0, 0, True)], 1, 1)[1] == 0
    # a long single row of pins (A4000 U850-U853: memory module sockets) is a socket, not a 14 x 115 mm chip
    assert estimate('U850', 'PACKAGE_0060', [(i * 1.27, 0, True) for i in range(72)], 8, 108) == ('socket', 9.0)
    # ...also with its pins in two staggered rows: a long thin through-hole 'chip' is a socket
    assert estimate('U851', 'PACKAGE_0060', [(i * 1.27, (i % 2) * 2.54, True) for i in range(75)], 14, 115) == ('socket', 9.0)
    assert estimate('ZZ9', 'PACKAGE_0123', [(0, 0, False), (3, 0, False), (6, 0, False), (9, 0, False)], 3, 9) == ('other', 2.0)

def test_solder_jumpers_alternatives_and_oscillators():
    # three surface pads in a row on a JP: a solder jumper (A500 JP2), bridged with solder, so nothing stands there
    assert estimate('JP2', '', [(0, 0, False), (1.93, 0, False), (3.86, 0, False)], 1.5, 5.4) == ('flat', 0)
    assert estimate('JP2', '', [(0, 0, True), (2.54, 0, True), (5.08, 0, True)], 2.5, 7.6)[0] == 'conn'   # pins: a header
    assert estimate('XU1', '', rows(14, 1.27, 5.4), 4, 8) == estimate('U1', '', rows(14, 1.27, 5.4), 4, 8)   # as its part
    assert estimate('OSC201', '', [(0, 0, True), (15.24, 0, True), (0, 7.62, True), (15.24, 7.62, True)], 7.6, 15.2) == ('xtal', 5.0)

BJ = os.path.join(ROOT, 'build', 'boards.json')
# The A4092 has few chips, so five boxes a little off-centre (all pads inside) fall under 95%: the SOT-223 regulator's tab
# pulls its pad centre aside, and the SOIC/TSSOP silkscreen reaches past one end of the body (0.6 to 1 mm).
FLOOR = {'a4092': 0.9}

@pytest.mark.skipif(not os.path.exists(BJ), reason='run tools/convert.py first')
def test_built_boards_have_bodies_around_their_pads():
    """The box sits on its pads: centred on them, every pad within 4 mm (a SOIC's gull-wing pads lie outside its body)."""
    for b in json.load(open(BJ, encoding='utf8')):
        good = total = 0
        for ref, val, side, pads, silk, body in b['parts']:
            x0, y0, x1, y1, x2, y2, h, cls = body[:8]
            assert h >= 0 and isinstance(cls, str) and len(body) in (8, 9, 10)   # a 9th element is the package kind (packages.py), a 10th a card slot's way to the edge
            if cls not in ('chip', 'ic', 'socket') or not pads: continue
            ux, uy, vx, vy = x1 - x0, y1 - y0, x2 - x1, y2 - y1
            lu, lv = math.hypot(ux, uy) or 1, math.hypot(vx, vy) or 1
            def local(x, y):
                dx, dy = x - x0, y - y0; return (dx * ux + dy * uy) / lu, (dx * vx + dy * vy) / lv
            cx, cy = local(sum(p[1] for p in pads) / len(pads), sum(p[2] for p in pads) / len(pads))
            near = all(-400 <= a <= lu + 400 and -400 <= c <= lv + 400 for a, c in (local(p[1], p[2]) for p in pads))
            total += 1; good += near and abs(cx - lu / 2) <= 60 and abs(cy - lv / 2) <= 60
        assert total and good / total >= FLOOR.get(b['id'], 0.95), (b['id'], good, total)

@pytest.mark.skipif(not os.path.exists(BJ), reason='run tools/convert.py first')
def test_a4000_chips_are_taller_than_resistors():
    b = {x['id']: x for x in json.load(open(BJ, encoding='utf8'))}['a4000']
    h = {p[0]: p[5][6] for p in b['parts']}
    assert h['U152'] > h['R70'] > 0
