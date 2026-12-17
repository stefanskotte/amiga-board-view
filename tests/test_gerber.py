"""The Gerber copper reader: the RS-274X subset Sprint-Layout writes, drawn into a bitmap."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import gerber

HEAD = '%FSLAX34Y34*%\n%MOMM*%\nG71*\nG01*\n%ADD10C,1.000*%\n%ADD11R,2.000X1.000*%\n%ADD12C,0.200*%\n'
def at(img, box, px, x, y):
    """The bitmap at (x, y) mm: rows count down from the top (box y1)."""
    x0, y0, x1, y1 = box
    return bool(img[int((y1 - y) / px), int((x - x0) / px)])

BOX, PX = (0, 0, 10, 10), 0.02

def draw(body): return gerber.raster(gerber.read(HEAD + body + 'M02*\n'), BOX, PX)

def test_a_circle_flash_and_a_rectangle_flash():
    img = draw('G54D10*\nX20000Y20000D03*\nG54D11*\nX70000Y70000D03*\n')
    assert at(img, BOX, PX, 2, 2) and at(img, BOX, PX, 2.4, 2) and not at(img, BOX, PX, 2.6, 2)
    assert at(img, BOX, PX, 7.9, 7.4) and not at(img, BOX, PX, 7, 7.6)   # 2 mm wide, 1 mm high

def test_a_stroked_line_has_its_width():
    img = draw('G54D12*\nX10000Y50000D02*\nX90000Y50000D01*\n')
    assert at(img, BOX, PX, 5, 5) and at(img, BOX, PX, 5, 5.08) and not at(img, BOX, PX, 5, 5.15)

def test_a_region_and_a_clear_polarity_hole():
    img = draw('G36*\nX0Y0D02*\nX100000Y0D01*\nX100000Y100000D01*\nX0Y100000D01*\nX0Y0D01*\nG37*\n%LPC*%\nG54D10*\nX50000Y50000D03*\n%LPD*%\n')
    assert at(img, BOX, PX, 1, 1) and not at(img, BOX, PX, 5, 5) and at(img, BOX, PX, 5, 5.7)

def test_an_arc_is_drawn_along_its_circle():
    img = draw('G54D12*\nG75*\nG01X60000Y50000D02*\nG03X60000Y50000I-10000J0D01*\nG01*\n')   # full circle, radius 1 mm, centre (5, 5)
    assert at(img, BOX, PX, 4, 5) and at(img, BOX, PX, 5, 6) and not at(img, BOX, PX, 5, 5)

def test_tracks_a_tenth_of_a_millimetre_apart_stay_apart():
    img = draw('G54D12*\nX10000Y50000D02*\nX90000Y50000D01*\nX10000Y53000D02*\nX90000Y53000D01*\n')   # edges 0.1 mm apart
    import scipy.ndimage as nd
    assert nd.label(img)[1] == 2

def test_an_unknown_command_is_refused():
    with pytest.raises(gerber.GerberError, match='G99'):
        gerber.read(HEAD + 'G04 a comment*\nG99*\nM02*\n')
    with pytest.raises(gerber.GerberError, match='aperture'):
        gerber.read(HEAD + '%ADD20P,1.0X6*%\nM02*\n')

def test_the_box_covers_flashes_strokes_and_regions():
    L = gerber.read(HEAD + 'G36*\nX0Y0D02*\nX100000Y0D01*\nX0Y20000D01*\nX0Y0D01*\nG37*\nG54D10*\nX-10000Y50000D03*\nM02*\n')
    assert L.box() == (-1.0, 0.0, 10.0, 5.0)

def test_a_file_cut_short_is_refused():
    # A cut-off inner layer loses the clearances drawn after its plane, joining every pad there to the plane.
    with pytest.raises(gerber.GerberError, match='ends before M02'):
        gerber.read(HEAD + 'G54D10*\nX10000Y10000D03*\n')
    with pytest.raises(gerber.GerberError, match='ends before M02'):
        gerber.read(HEAD + 'G54D10*\nX10000Y100')
    with pytest.raises(gerber.GerberError, match='ends before M02'):
        gerber.read(HEAD + '%ADD20C,0.5')

ROUNDRECT = ('%AMRoundRect*\n0 Rectangle with rounded corners*\n4,1,4,$2,$3,$4,$5,$6,$7,$8,$9,$2,$3,0*\n'
             '1,1,$1+$1,$2,$3*\n1,1,$1+$1,$4,$5*\n1,1,$1+$1,$6,$7*\n1,1,$1+$1,$8,$9*\n'
             '20,1,$1+$1,$2,$3,$4,$5,0*\n20,1,$1+$1,$4,$5,$6,$7,0*\n20,1,$1+$1,$6,$7,$8,$9,0*\n20,1,$1+$1,$8,$9,$2,$3,0*%\n')

def test_macro_roundrect_flash_is_a_region():
    """KiCad's RoundRect macro (the A4092 and A4770 silkscreens use it), flashed once: a 2 x 1 mm body, 0.25 mm corners."""
    L = gerber.read(HEAD + ROUNDRECT + '%ADD20RoundRect,0.25X-1X-0.5X1X-0.5X1X0.5X-1X0.5X0*%\nD20*\nX50000Y50000D03*\nM02*\n')
    assert all(k == 'region' for _, k, _ in L.ops)
    assert gerber.Layer.box(L) == pytest.approx((3.75, 4.25, 6.25, 5.75), abs=0.01)
    img = gerber.raster(L, BOX, PX)
    assert at(img, BOX, PX, 5, 5) and at(img, BOX, PX, 6.2, 5) and not at(img, BOX, PX, 6.3, 5)

def test_unknown_macro_primitive_is_refused():
    with pytest.raises(gerber.GerberError, match='primitive 7'):
        gerber.read(HEAD + '%AMThermal*\n7,0,0,1,0.8,0.1,0*%\n%ADD20Thermal*%\nD20*\nX50000Y50000D03*\nM02*\n')

def test_a_command_split_over_two_lines():
    """EasyEDA writes 'G01' and the coordinates of one command on two lines (the ReA4091's top silkscreen)."""
    L = gerber.read(HEAD + 'G54D12*\nG01\nX10000Y50000D02*\nX90000Y50000D01*\nM02*\n')
    assert [k for _, k, _ in L.ops] == ['stroke']

def test_a_macro_part_with_too_few_numbers_is_a_gerber_error():
    # '*' ends a Gerber block, so 9**9 arrives cut into pieces: '1,1,9' is a circle with no centre
    with pytest.raises(gerber.GerberError):
        gerber.read(HEAD + '%AMBig*\n1,1,9**9**9,0,0*%\n%ADD20Big*%\nD20*\nX50000Y50000D03*\nM02*\n')

def test_a_macro_expression_dividing_by_zero_is_a_gerber_error():
    with pytest.raises(gerber.GerberError):
        gerber.read(HEAD + '%AMZ*\n1,1,1/0,0,0*%\n%ADD20Z*%\nD20*\nX50000Y50000D03*\nM02*\n')

def test_a_macro_part_with_exposure_off_is_refused():
    with pytest.raises(gerber.GerberError, match='exposure off'):
        gerber.read(HEAD + '%AMH*\n1,1,1,0,0*\n1,0,0.5,0,0*%\n%ADD20H*%\nD20*\nX50000Y50000D03*\nM02*\n')
