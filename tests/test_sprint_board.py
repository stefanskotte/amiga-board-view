"""A Sprint-Layout board's parts from its .lay6, its copper and connections from its Gerbers."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sprint_board
from test_sprint import obj, lay6

U = 10000   # .lay6 units per mm
HEAD = '%FSLAX34Y34*%\n%MOMM*%\nG71*\nG01*\n%ADD10C,1.600*%\n%ADD11R,1.000X1.000*%\n%ADD12C,0.200*%\n%ADD13C,0.010*%\n'
def g(x, y): return f'X{round(x * 10000)}Y{round(y * 10000)}'
def gerber(body, dx=0, dy=0):
    """body: (kind, ...) items in mm; flash 'C'/'R' at (x, y), 'T' a track, 'PLANE' a region, 'CLEAR' a clear disc."""
    out = [HEAD]
    for it in body:
        k = it[0]
        if k == 'C': out.append(f'G54D10*\n{g(it[1] + dx, it[2] + dy)}D03*\n')
        elif k == 'R': out.append(f'G54D11*\n{g(it[1] + dx, it[2] + dy)}D03*\n')
        elif k == 'HAIR': out.append(f'G54D13*\n{g(it[1] + dx, it[2] + dy)}D02*\n{g(it[3] + dx, it[4] + dy)}D01*\n')
        elif k == 'T': out.append(f'G54D12*\n{g(it[1] + dx, it[2] + dy)}D02*\n{g(it[3] + dx, it[4] + dy)}D01*\n')
        elif k == 'PLANE':
            x0, y0, x1, y1 = it[1:]
            out.append(f'G36*\n{g(x0 + dx, y0 + dy)}D02*\n{g(x1 + dx, y0 + dy)}D01*\n{g(x1 + dx, y1 + dy)}D01*\n{g(x0 + dx, y1 + dy)}D01*\n{g(x0 + dx, y0 + dy)}D01*\nG37*\n')
        elif k == 'CLEAR': out.append(f'%LPC*%\nG54D10*\n{g(it[1] + dx, it[2] + dy)}D03*\n%LPD*%\n')
    return ''.join(out) + 'M02*\n'

def tht(x, y, comp, plated=1): return obj(2, x * U, y * U, 0.8 * U, 0.4 * U, layer=1, shape=1, comp=comp, plated=plated)
def smd(x, y, comp, layer=1): return obj(8, x * U, y * U, 1.0 * U, 1.0 * U, layer=layer, comp=comp)
def ref(name, comp, value=''):
    o = [obj(7, 0, 0, U, 0, layer=2, shape=1, comp=comp, text=name, component={'package': 'PKG', 'comment': ''})]
    if value: o.append(obj(7, 0, 0, U, 0, layer=2, shape=2, comp=comp, text=value))
    return o
def outline(): return [obj(6, layer=7, pts=[(0, 0), (60 * U, 0), (60 * U, -30 * U), (0, -30 * U), (0, 0)])]

def board(tmp_path, objs, top=(), bottom=(), inner1=(), inner2=(), dx=0, dy=0):
    p = tmp_path / 'b.lay6'; p.write_bytes(lay6(objs, conns=[[] for o in objs if o[0] in (2, 8)]))
    gs = {}
    for name, body in (('top', top), ('bottom', bottom), ('inner1', inner1), ('inner2', inner2)):
        f = tmp_path / f'{name}.gbr'; f.write_text(gerber(body, dx, dy)); gs[name] = str(f)
    return sprint_board.convert(str(p), gs, dict(id='t', name='T', kind='k', src='s', lic='l'), px=0.02)

def nets_of(d):
    return {f'{p[0]}.{a[0]}': (d['nets'][a[8]] if a[8] >= 0 else None) for p in d['parts'] for a in p[3]}

def smd_board(tmp_path, **kw):
    objs = ref('R1', 1, '10k') + ref('R2', 2) + [smd(10, -10, 1), smd(30, -10, 1), smd(30, -20, 2)] + outline()
    top = [('R', 10, -10), ('R', 30, -10), ('R', 30, -20), ('T', 10, -10, 30, -10)]
    return board(tmp_path, objs, top=top, **kw)

def test_pads_joined_by_copper_share_a_generated_net(tmp_path):
    d = smd_board(tmp_path)
    n = nets_of(d)
    assert n['R1.1'] == n['R1.2'] == 'Net-(R1-Pad1)' and n['R2.1'] == 'Net-(R2-Pad1)'
    assert d['pin_names'] == 'file-order' and d['copper_only'] is True
    r1 = next(p for p in d['parts'] if p[0] == 'R1')
    assert r1[1] == '10k' and r1[2] == 0 and [a[1:3] for a in r1[3]] == [[1000, 1000], [3000, 1000]]   # 0.01 mm, y down

def test_gerbers_offset_from_the_layout_are_lined_up(tmp_path):
    n = nets_of(smd_board(tmp_path, dx=5.5, dy=-3.25))
    assert n['R1.1'] == n['R1.2'] != n['R2.1']

def test_gerbers_that_do_not_match_the_layout_are_refused(tmp_path):
    objs = ref('R1', 1) + [smd(10, -10, 1), smd(30, -10, 1), smd(30, -20, 1)] + outline()
    with pytest.raises(sprint_board.BoardError, match='line up'):
        board(tmp_path, objs, top=[('R', 11, -15), ('R', 37, -12), ('R', 2, -29)])

def test_a_plated_hole_joins_the_inner_plane_and_a_cleared_one_does_not(tmp_path):
    objs = ref('J1', 1) + [tht(10, -10, 1), tht(30, -10, 1), tht(50, -10, 1)] + outline()
    pads = [('C', 10, -10), ('C', 30, -10), ('C', 50, -10)]
    d = board(tmp_path, objs, top=pads, bottom=pads,
              inner1=[('PLANE', 1, -29, 59, -1), ('CLEAR', 50, -10)])
    n = nets_of(d)
    assert n['J1.1'] == n['J1.2'] != n['J1.3']

def test_an_unplated_hole_does_not_join_top_and_bottom(tmp_path):
    for plated in (1, 0):
        objs = ref('H1', 1) + ref('R1', 2) + ref('R2', 3) + [tht(30, -10, 1, plated), smd(10, -10, 2), smd(50, -10, 3, layer=3)] + outline()
        d = board(tmp_path, objs, top=[('C', 30, -10), ('R', 10, -10), ('T', 10, -10, 30, -10)],
                  bottom=[('C', 30, -10), ('R', 50, -10), ('T', 30, -10, 50, -10)])
        n = nets_of(d)
        assert (n['R1.1'] == n['R2.1']) == bool(plated)

def test_tracks_a_tenth_of_a_millimetre_apart_stay_separate(tmp_path):
    objs = ref('A', 1) + ref('B', 2) + [smd(5, -10, 1), smd(55, -10, 1), smd(10, -15, 2), smd(50, -15, 2)] + outline()
    top = [('R', 5, -10), ('R', 55, -10), ('R', 10, -15), ('R', 50, -15),
           ('T', 5, -10, 55, -10),                                                  # A: edges at y -9.9 and -10.1
           ('T', 10, -10.3, 50, -10.3), ('T', 10, -10.3, 10, -15), ('T', 50, -10.3, 50, -15)]   # B: edge at -10.2
    n = nets_of(board(tmp_path, objs, top=top))
    assert n['A.1'] == n['A.2'] and n['B.1'] == n['B.2'] and n['A.1'] != n['B.1']

def test_a_layout_track_missing_from_the_gerbers_is_reported(tmp_path):
    objs = ref('R1', 1) + [smd(10, -10, 1), smd(30, -10, 1), obj(6, lw=2000, layer=1, pts=[(10 * U, -10 * U), (30 * U, -10 * U)])] + outline()
    with pytest.raises(sprint_board.BoardError, match='R1'):
        board(tmp_path, objs, top=[('R', 10, -10), ('R', 30, -10)])

def test_a_hole_without_a_copper_ring_is_a_bare_hole(tmp_path):
    bare = obj(2, 40 * U, -20 * U, 1.75 * U, 1.75 * U, layer=3, shape=1, plated=1)
    objs = ref('R1', 1) + ref('R2', 2) + [smd(10, -10, 1), smd(30, -10, 1), smd(30, -20, 2), bare] + outline()
    d = board(tmp_path, objs, top=[('R', 10, -10), ('R', 30, -10), ('R', 30, -20), ('T', 10, -10, 30, -10)])
    assert d['vias'] == []

def test_a_through_hole_pad_without_a_drill_is_a_pad_on_its_own_layer(tmp_path):
    centre = obj(2, 20 * U, -20 * U, 1.0 * U, 0, layer=1, shape=1, comp=2)
    objs = ref('R1', 1) + ref('U1', 2) + [smd(10, -10, 1), smd(30, -10, 1), centre] + outline()
    d = board(tmp_path, objs, top=[('R', 10, -10), ('R', 30, -10), ('C', 20, -20), ('T', 10, -10, 30, -10)])
    u1 = next(p for p in d['parts'] if p[0] == 'U1')
    assert u1[3][0][7] == 0 and nets_of(d)['U1.1'] == 'Net-(U1-Pad1)'

def test_parts_with_no_reference_or_a_repeated_one_get_names_that_say_so(tmp_path):
    objs = ref('', 1) + ref('C1', 2) + ref('C1', 3) + ref('', 4) + [smd(10, -10, 1), smd(20, -10, 2), smd(30, -10, 3), smd(40, -10, 4)] + outline()
    d = board(tmp_path, objs, top=[('R', 10, -10), ('R', 20, -10), ('R', 30, -10), ('R', 40, -10)])
    assert sorted(p[0] for p in d['parts']) == ['(unnamed 1)', '(unnamed 2)', 'C1', 'C1 (2)']
    assert set(d['nets']) == {'Net-((unnamed 1)-Pad1)', 'Net-(C1-Pad1)', 'Net-(C1 (2)-Pad1)', 'Net-((unnamed 2)-Pad1)'}

def test_the_net_filling_an_inner_layer_is_a_plane_net(tmp_path):
    objs = ref('J1', 1) + [tht(10, -10, 1), tht(30, -10, 1), tht(50, -10, 1)] + outline()
    pads = [('C', 10, -10), ('C', 30, -10), ('C', 50, -10)]
    d = board(tmp_path, objs, top=pads, bottom=pads, inner1=[('PLANE', 1, -29, 59, -1), ('CLEAR', 50, -10)])
    assert [d['nets'][i] for i in d['plane_nets']] == ['Net-(J1-Pad1)']
    d = smd_board(tmp_path)
    assert d['plane_nets'] == []

def test_copper_joined_only_by_a_hairline_narrower_than_a_pixel_stops_the_build(tmp_path):
    # Drawn into pixels, a sub-pixel sliver would join two signals: a connection that is not there.
    objs = ref('R1', 1) + ref('R2', 2) + [smd(10, -10, 1), smd(30, -20, 2)] + outline()
    with pytest.raises(sprint_board.BoardError, match='narrower than'):
        board(tmp_path, objs, top=[('R', 10, -10), ('R', 30, -20), ('HAIR', 10, -10, 30, -20)])
