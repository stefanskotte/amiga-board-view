"""The printed silkscreen: read from a board's silkscreen Gerbers, lined up with its pads, stored as items."""
import io, json, os, sys, zipfile, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gerber, silk

MM = '%FSLAX34Y34*%\n%MOMM*%\nG01*\n%ADD10C,0.150*%\n%ADD11C,1.000*%\n%ADD12R,2.000X1.000*%\n'
IN = '%FSLAX24Y24*%\n%MOIN*%\nG01*\n%ADD10C,0.0060*%\n'
flip = lambda x, y: (x * 100, -y * 100)   # gerber mm, y up -> board units, y down

def test_zip_member_with_folders(tmp_path):
    z = tmp_path / 'g.zip'
    with zipfile.ZipFile(z, 'w') as f: f.writestr('A4000-x/Gerber_TopSilkscreenLayer.GTO', 'hello')
    (tmp_path / 'plain.gto').write_text('plain')
    assert silk.open_member(str(tmp_path), 'g.zip:A4000-x/Gerber_TopSilkscreenLayer.GTO') == 'hello'
    assert silk.open_member(str(tmp_path), 'plain.gto') == 'plain'
    with pytest.raises(silk.SilkError, match='not found'): silk.open_member(str(tmp_path), 'g.zip:nope.gto')

def test_inch_gerber_comes_out_in_mm():
    L = gerber.read(IN + 'D10*\nX10000Y0D02*\nX20000Y0D01*\nM02*\n')
    [it] = silk.items(L, flip)
    assert it[:2] == [1, 15] and it[2:] == [2540, 0, 5080, 0]   # 1 inch long, 0.006 inch = 0.15 mm wide

def test_items_keep_order_and_polarity():
    body = ('D10*\nX0Y0D02*\nX100000Y0D01*\n%LPC*%\nG36*\nX10000Y10000D02*\nX20000Y10000D01*\nX20000Y20000D01*\nX10000Y10000D01*\nG37*\n'
            '%LPD*%\nD11*\nX50000Y50000D03*\nD12*\nX70000Y70000D03*\n')
    its = silk.items(gerber.read(MM + body + 'M02*\n'), flip)
    assert [i[0] for i in its] == [1, 0, 1, 1]
    assert its[1][1] == 0 and its[2] == [1, 100, 500, -500, 500, -500]   # a round flash: a dot of its diameter
    assert its[3][1] == 0 and len(its[3]) == 2 + 8                          # a rectangle flash: a filled ring

def test_strokes_that_continue_each_other_are_joined():
    its = silk.items(gerber.read(MM + 'D10*\nX0Y0D02*\nX10000Y0D01*\nX10000Y0D02*\nX10000Y10000D01*\nM02*\n'), flip)
    assert its == [[1, 15, 0, 0, 100, 0, 100, -100]]

def test_simplify_keeps_ends_and_drops_collinear():
    assert silk.simplify([0, 0, 50, 0, 100, 0, 100, 50, 100, 100], 1) == [0, 0, 100, 0, 100, 100]
    assert silk.simplify([0, 0, 50, 3, 100, 0], 1) == [0, 0, 50, 3, 100, 0]

def test_check_box_drops_far_items_and_counts():
    its = [[1, 15, 0, 0, 100, 100], [1, 15, 5000, 5000, 5100, 5100], [1, 0, 250, 250, 260, 250, 260, 260]]
    kept, n = silk.check_box(its, (0, 0, 1000, 1000))
    assert n == 1 and kept == [its[0], its[2]]

def test_mirrored_set_fails_box():
    """A bottom silkscreen written mirrored lands off a board that is not centred on x = 0."""
    its = [[1, 15, x, 500, x + 50, 500] for x in range(10000, 30000, 1000)]
    mirrored = [[1, 15, -i[2], i[3], -i[4], i[5]] for i in its]
    assert silk.check_box(its, (9000, 0, 31000, 1000))[1] == 0
    assert silk.check_box(mirrored, (9000, 0, 31000, 1000))[1] == len(its)

def _board(pads):
    """A board with one part holding these (x, y, layer) pads, in board units."""
    return {'parts': [['U1', '', 0, [[str(i), x, y, 100, 100, 0, 0, L, -1] for i, (x, y, L) in enumerate(pads)], [], None]]}

PADS = [(1000 + 37 * i % 900 * 7, 2000 + 53 * i % 700 * 9, (0, 2, 1)[i % 3]) for i in range(60)]

def _copper(pads, dx, dy):
    """A copper layer with a pad flash at each top or through-hole pad, moved by (dx, dy) mm, y up."""
    L = gerber.Layer(); L.apertures[10] = ('C', [1.0])
    for x, y, lay in pads:
        if lay != 1: L.ops.append((True, 'flash', (10, x / 100 + dx, -y / 100 + dy))); L.flashes.append((x / 100 + dx, -y / 100 + dy))
    return L

def test_align_finds_offset_and_flip():
    DX, DY, hits, n = silk.align(_board(PADS), _copper(PADS, 5.0, 7.0))
    assert (DX, DY) == (-500, 700) and hits == n == 40   # board x = gx*100 - 500, board y = -gy*100 + 700

def test_align_refuses_another_revision():
    moved = [(x + 2000 * (i % 5 < 2), y, L) for i, (x, y, L) in enumerate(PADS)]   # 40% of the pads elsewhere
    with pytest.raises(silk.SilkError, match=r'\d+ of 40'):
        silk.align(_board(PADS), _copper(moved, 5.0, 7.0))

BUILT = os.path.join(ROOT, 'build', 'boards.json')
def _built():
    if not os.path.isfile(BUILT): pytest.skip('run tools/convert.py first')
    return {d['id']: d for d in json.load(open(BUILT, encoding='utf8'))}

def test_every_gerber_board_has_a_silkscreen():
    from manifest import load_boards
    B = _built()
    for m in load_boards(ROOT):
        if 'silk' not in m: continue
        top, bottom = B[m['id']]['silkscreen']
        assert len(top) > 100 and isinstance(bottom, list), m['id']
        assert B[m['id']]['silkscreen_from'].endswith(m['layout']['source']), m['id']
    assert 'silkscreen' not in B['a500p']

def test_chris_boards_have_silkscreen():
    B = _built()
    assert len(B['a500-r8a']['silkscreen'][0]) > 100 and B['a500-r8a']['silkscreen'][1] == []   # his A500 has no SSB layer
    assert all(len(s) > 100 for s in B['a4000-r2']['silkscreen'])
    assert B['a4000-r2']['silkscreen_from'] == 'SST and SSB layers from amigapcb_data'

def test_pack_stores_each_point_as_a_step_from_the_last():
    assert silk.pack([[1, 15, 1000, 2000, 1010, 2000, 1010, 1990], [0, 0, 5, 5, 6, 5, 6, 6]]) == [[1, 15, 1000, 2000, 10, 0, 0, -10], [0, 0, 5, 5, 1, 0, 0, 1]]

def test_filled_rings_all_wind_one_way():
    """KiCad's RoundRect macro mixes windings; filled together under the nonzero rule, opposite ones cancel where they
    overlap and leave ink on the pads a clear part should erase (A4092, A4770). Every filled ring winds the same way."""
    MM_ = '%FSLAX34Y34*%\n%MOMM*%\nG01*\n'
    cw = 'G36*\nX0Y0D02*\nX0Y10000D01*\nX10000Y10000D01*\nX10000Y0D01*\nX0Y0D01*\nG37*\n'
    ccw = 'G36*\nX0Y0D02*\nX10000Y0D01*\nX10000Y10000D01*\nX0Y10000D01*\nX0Y0D01*\nG37*\n'
    its = silk.items(gerber.read(MM_ + cw + ccw + 'M02*\n'), flip)
    area = lambda p: sum(p[i] * p[i + 3] - p[i + 2] * p[i + 1] for i in range(0, len(p) - 2, 2))
    assert len(its) == 2 and area(its[0][2:]) > 0 and area(its[1][2:]) > 0

def test_align_settles_on_the_shift_most_pads_hit_not_one_pin_pitch_off():
    # a row of pads on a 2.54 mm pitch: a shift one pitch off lands most pads on a pad too; the true one lands them all
    pads = [(1000 + 254 * i, 2000, 0) for i in range(40)] + [(1000, 5000 + 300 * i, 0) for i in range(5)]
    DX, DY, hits, n = silk.align(_board(pads), _copper(pads, 3.333, 4.444))
    assert hits == n and (DX, DY) == (-333, 444)

# ---- exposed metal: the solder mask openings that are not just a pad's (silk.openings, silk.mask)
MASK = ('%FSLAX34Y34*%\n%MOMM*%\nG01*\n%ADD10R,1.100X0.700*%\n%ADD11C,1.800*%\n%ADD12C,1.000*%\n')
# pads in board units (0.01 mm; the y of Gerber mm through flip): [pin, x, y, w, h, angle, shape, layer, net]
MPADS = [['1', 1000, -1000, 100, 60, 0, 0, 0, 1],      # a 1.0 x 0.6 mm top pad: a 1.1 x 0.7 mm opening round it
         ['2', 3000, -1000, 160, 160, 0, 1, 2, 2],     # a 1.6 mm through-hole pad: a 1.8 mm opening (Sprint-Layout's 0.1 mm more)
         ['3', 5000, -1000, 100, 80, 90, 0, 0, 3],     # turned 90 degrees: its opening, a rounded 1.0 x 0.8 mm macro, lies along y
         ['4', 7000, -1000, 100, 100, 0, 1, 1, 4]]     # a bottom pad: an opening on the top over it is not its
def _mask_layer(body): return gerber.read(MASK + body + 'M02*\n')

def test_openings_on_pads_are_left_out_and_the_rest_kept():
    body = ('D10*\nX100000Y100000D03*\n'                       # on pad 1
            'D11*\nX300000Y100000D03*\n'                       # on pad 2
            'G04 the macro: corner circles, then the body; flashed at pad 3, so turned to lie along y*\n'
            '%AMRY*1,1,$1,$2,$3*1,1,$1,0-$2,0-$3*21,1,$4,$5,0,0,0*%\n%ADD14RY,0.4X0.2X0.3X0.8X1.0*%\nD14*\nX500000Y100000D03*\n'
            'D12*\nX700000Y100000D03*\n'                       # over a bottom pad: kept on the top
            'X100000Y130000D03*\n'                             # a test point 3 mm from pad 1: kept
            'D10*\nX107000Y100000D03*\n'                       # half off pad 1: kept
            'G36*\nX0Y200000D02*\nX800000Y200000D01*\nX800000Y250000D01*\nX0Y250000D01*\nX0Y200000D01*\nG37*\n'   # a strip along the edge
            '%LPC*%\nD12*\nX300000Y100000D03*\n%LPD*%\n')     # a clear part always stays
    its, left = silk.openings(_mask_layer(body), flip, [p for p in MPADS if p[7] in (0, 2)])
    assert left == 2 + 3   # pads 1 and 2, and the three pieces of pad 3's macro
    assert [(i[0], i[1]) for i in its] == [(1, 100), (1, 100), (1, 0), (1, 0), (0, 100)]
    assert its[0][2:4] == [7000, -1000] and its[1][2:4] == [1000, -1300]
    assert max(its[3][2::2]) - min(its[3][2::2]) == 8000   # the strip, whole

def test_an_opening_much_bigger_than_its_pad_is_kept():
    big = '%ADD15C,2.000*%\nD15*\nX100000Y100000D03*\n'   # 2 mm round on a 1.0 x 0.6 mm pad: metal round it, not just the pad
    its, left = silk.openings(_mask_layer(big), flip, MPADS[:1])
    assert left == 0 and len(its) == 1

def test_mask_lines_up_at_the_silkscreen_shift_and_reads_zips(tmp_path):
    board = {'parts': [['U1', '', 0, MPADS, [], None]], 'outline': [[-1000, -3000, 9000, -3000, 9000, 1000, -1000, 1000]]}
    top = MASK + 'D10*\nX100000Y100000D03*\nD12*\nX200000Y100000D03*\nM02*\n'
    bot = MASK + 'D12*\nX700000Y100000D03*\nX600000Y100000D03*\nM02*\n'
    with zipfile.ZipFile(tmp_path / 'g.zip', 'w') as f: f.writestr('set/b-F_Mask.gts', top); f.writestr('set/b-B_Mask.gbs', bot)
    cfg = {'top': 'g.zip:set/b-F_Mask.gts', 'bottom': 'g.zip:set/b-B_Mask.gbs'}
    shifted = {**board, 'parts': [['U1', '', 0, [[*p[:1], p[1] + 50, p[2] - 20, *p[3:]] for p in MPADS], [], None]]}
    r = silk.mask(shifted, cfg, {'top': 'x', 'bottom': 'y', 'copper': 'z'}, str(tmp_path / '..'), tmp_path.name, (50, -20))
    assert r['pads'] == 2 and r['dropped'] == 0   # pad 1 on the top, pad 4 on the bottom
    assert [i[2:4] for i in r['items'][0]] == [[2050, -1020]] and [i[2:4] for i in r['items'][1]] == [[6050, -1020]]
    assert r['from'] == f'b-F_Mask.gts and b-B_Mask.gbs from {tmp_path.name}'

def test_mask_off_the_board_stops_the_build(tmp_path):
    board = {'parts': [['U1', '', 0, MPADS[:1], [], None]], 'outline': [[0, -2000, 2000, -2000, 2000, 0, 0, 0]]}
    far = MASK + 'D12*\n' + ''.join(f'X{900000 + 10000 * i}Y100000D03*\n' for i in range(5)) + 'M02*\n'
    (tmp_path / 't.gts').write_text(far); (tmp_path / 'b.gbs').write_text(MASK + 'M02*\n')
    with pytest.raises(silk.SilkError, match='5 of 5 solder mask openings'):
        silk.mask(board, {'top': 't.gts', 'bottom': 'b.gbs'}, {}, str(tmp_path / '..'), tmp_path.name, (0, 0))

def test_every_board_with_mask_layers_has_exposed_metal_and_no_pads_in_it():
    from manifest import load_boards
    B = _built(); n = 0
    for m in load_boards(ROOT):
        if 'mask' not in m: continue
        d = B[m['id']]; top, bottom = d['exposed']; n += 1
        assert d['exposed_from'].endswith(m['silk'].get('source', m['layout']['source'])), m['id']
        pads = sum(len(p[3]) for p in d['parts'])
        assert len(top) + len(bottom) < 0.4 * pads, m['id']   # the pads' own openings are gone
    assert n == 18 and 'exposed' not in B['a500p'] and 'exposed' not in B['a4000-r2']

def test_a4770_edge_strip_is_exposed():
    """The A4770 Cheetah's bare strip along its left edge, beside U7, C70 and C3 (a card designer's report: the
    viewer drew it as plain board): 51.1 to 55.9 mm across, 114.3 to 140.7 mm down, one region on the top."""
    d = _built()['a4770']
    def box(it):
        p = it[2:]
        for i in range(2, len(p)): p[i] += p[i - 2]
        return min(p[0::2]), min(p[1::2]), max(p[0::2]), max(p[1::2])
    strips = [b for b in map(box, d['exposed'][0]) if abs(b[0] - 5114) < 20 and abs(b[2] - 5586) < 20 and abs(b[1] - 11430) < 20 and abs(b[3] - 14070) < 20]
    assert len(strips) == 1
    refs = {p[0]: p for p in d['parts']}
    assert all(strips[0][2] < min(q[1] for q in refs[r][3]) for r in ('U7', 'C70', 'C3'))   # beside them, on the edge side
