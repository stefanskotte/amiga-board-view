import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import easyeda_board as E

META = dict(id='t', name='t', kind='t', src='t', lic='t')
def lib(x, y, rot, attrs, *kids): return '#@$'.join([f'LIB~{x}~{y}~{attrs}~{rot}~~gge1~1~~~~'] + list(kids))
def pad(shape, x, y, w, h, layer, net, num, hole=0, rot=0): return f'PAD~{shape}~{x}~{y}~{w}~{h}~{layer}~{net}~{num}~{hole}~~{rot}~gge2~0~~Y~0'
def board(*shapes):
    outline = ['TRACK~1~10~~0 0 400 0 400 300 0 300 0 0~gge9~0']
    return {'head': {}, 'canvas': 'CA~1000', 'shape': outline + list(shapes), 'layers': []}

def conv(tmp_path, *shapes):
    p = tmp_path / 'b.json'; p.write_text(json.dumps(board(*shapes))); return E.convert(str(p), META)

def test_units_are_ten_mil_and_nets_are_named_on_pads_tracks_and_vias(tmp_path):
    d = conv(tmp_path,
             lib(100, 100, 0, 'package`R0805', pad('RECT', 96, 100, 4, 5, 1, 'A', 1), pad('RECT', 104, 100, 4, 5, 1, 'GND', 2), 'TEXT~P~100~95~0.6~0~0~3~~4~R1~M 0 0~~gge3~~0', 'TEXT~N~100~105~0.6~0~0~3~~4~10k~M 0 0~~gge4~~0'),
             'TRACK~1~1~A~96 100 50 100~gge5~0', 'VIA~50~100~2.4~A~0.6~gge6~0')
    assert d['outline'] == [[0, 0, 10160, 0, 10160, 7620, 0, 7620, 0, 0]]
    ref, val, side, pads, silk, body = d['parts'][0]
    assert (ref, val, side) == ('R1', '10k', 0)
    assert pads[0][:5] == ['1', 2438, 2540, 102, 127] and pads[0][7] == 0 and d['nets'][pads[0][8]] == 'A'
    assert d['vias'] == [[1270, 2540, 61, d['nets'].index('A')]]
    t = next(t for t in d['tracks'] if t[0] == d['nets'].index('A')); assert t[1] == [2438, 2540, 1270, 2540, 25]

def test_through_hole_pads_on_the_multilayer_and_a_part_on_the_bottom(tmp_path):
    d = conv(tmp_path,
             lib(200, 100, 0, 'package`DIP-8', *[pad('ELLIPSE', 200 + i * 10, 100, 6, 6, 11, '', i + 1, 1.6) for i in range(2)], 'TEXT~P~200~95~0.6~0~0~3~~4~U1~M 0 0~~g~~0'),
             lib(300, 100, 180, 'package`SOT-23', pad('RECT', 300, 100, 3, 4, 2, 'B', 1), 'TEXT~P~300~95~0.6~0~0~4~~4~Q1~M 0 0~~g~~0'))
    u1 = next(p for p in d['parts'] if p[0] == 'U1'); q1 = next(p for p in d['parts'] if p[0] == 'Q1')
    assert u1[3][0][7] == 2 and u1[3][0][6] == 1 and u1[3][0][8] == -1
    assert q1[2] == 1 and q1[3][0][7] == 1

def test_zone_fills_keep_their_holes_as_one_outline(tmp_path):
    fill = json.dumps([['M 10 10 L 110 10 110 110 10 110 Z', 'M 40 40 L 60 40 60 60 40 60 Z']])
    d = conv(tmp_path, f'COPPERAREA~1~2~GND~M 10 10 L 110 10 110 110 10 110 Z~3~solid~gge7~direct~none~{fill}~0~gge7~4~1~2~3~yes~0')
    L, n, ring = d['polys'][0]
    assert L == 1 and d['nets'][n] == 'GND'
    xy = list(zip(ring[0::2], ring[1::2]))
    assert (1016, 1016) in xy and (1524, 1524) in xy                       # the hole's corners are on the outline
    area = sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(xy, xy[1:] + xy[:1])) / 2
    assert abs(abs(area) - (2540 ** 2 - 508 ** 2)) < 2540                    # the outline less the hole

def test_unnamed_and_repeated_references_stay_apart(tmp_path):
    d = conv(tmp_path, lib(100, 100, 0, '', pad('RECT', 100, 100, 4, 4, 1, '', 1)),
             lib(150, 100, 0, '', pad('RECT', 150, 100, 4, 4, 1, '', 1), 'TEXT~P~1~1~1~0~0~3~~4~C1~M~~g~~0'),
             lib(200, 100, 0, '', pad('RECT', 200, 100, 4, 4, 1, '', 1), 'TEXT~P~1~1~1~0~0~3~~4~C1~M~~g~~0'))
    assert [p[0] for p in d['parts']] == ['(unnamed 1)', 'C1', 'C1 (2)']

def test_a_part_body_sits_over_its_pads(tmp_path):
    d = conv(tmp_path, lib(200, 100, 90, 'package`SOIC-8', *[pad('RECT', 200 + dx, 100 + dy, 2, 6, 1, '', i + 1, rot=90) for i, (dx, dy) in enumerate((x, y) for x in (-10, 10) for y in (-7.5, -2.5, 2.5, 7.5))]))
    b = d['parts'][0][5]; cx, cy = (b[0] + b[4]) / 2, (b[1] + b[5]) / 2
    assert abs(cx - 200 * 25.4) < 5 and abs(cy - 100 * 25.4) < 5
    assert 0 < b[6] < 1000 and max(abs(b[4] - b[0]), abs(b[5] - b[1])) <= 26 * 25.4 + 2
