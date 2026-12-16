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
