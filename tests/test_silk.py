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
