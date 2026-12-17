"""tools/packages.py: a part's package, only when its name or its pads leave no doubt."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from packages import package

def dip(n, w=7.62, th=True, p=2.54):
    k = n // 2
    return [(i * p, 0, th) for i in range(k)] + [(i * p, w, th) for i in range(k)]

def ring(per, p=1.27, th=False):
    s = (per + 1) * p; out = []
    for i in range(per):
        c = (i + 1) * p
        out += [(c, 0, th), (c, s, th), (0, c, th), (s, c, th)]
    return out

def test_a_named_dip_with_two_rows_is_a_dip():
    assert package('U1', 'DIP-40_W15.24mm_Socket', dip(40, 15.24)) == 'dip'

def test_a_named_dip_whose_pads_are_not_two_rows_is_not_drawn_as_one():
    assert package('U1', 'DIP-14_W7.62mm', [(i * 2.54, 0, True) for i in range(14)]) is None

def test_two_through_hole_rows_on_a_chip_are_a_dip_without_a_name():
    assert package('U5', '', dip(20)) == 'dip'
    assert package('U5', 'PACKAGE_0042', dip(48, 15.24)) == 'dip'

def test_two_rows_on_a_connector_are_not_a_dip():
    assert package('J3', '', dip(20)) is None          # could be a header: not certain
    assert package('U5', '', dip(20, 5.08)) is None    # rows 5.08 apart: no DIP is that narrow

def test_surface_rows_on_a_chip_are_a_small_outline():
    assert package('U9', '', dip(14, 5.4, False, 1.27)) == 'so'
    assert package('U9', 'SOIC_20_W', dip(20, 9.4, False, 1.27)) == 'so'

def test_four_sides_at_1_27_are_a_plcc_and_finer_are_a_qfp():
    assert package('U1', '', ring(21)) == 'plcc'                 # 84 pads
    assert package('U1', 'PLCC_44', ring(11)) == 'plcc'
    assert package('U1', '', ring(25, 0.65)) == 'qfp'
    assert package('U1', '', ring(20)) is None                   # 80 pads at 1.27: no such PLCC

def test_three_pads_two_and_one_are_a_sot23():
    assert package('Q1', '', [(0, 0, False), (1.9, 0, False), (0.95, 2.2, False)]) == 'sot23'
    assert package('Q1', 'SOT_23', [(0, 0, False), (1.9, 0, False), (0.95, 2.2, False)]) == 'sot23'
    assert package('Q1', '', [(0, 0, False), (1.9, 0, False), (0.2, 2.2, False)]) is None   # third pad off centre

def test_round_and_lying_parts_come_only_from_their_names():
    two = [(0, 0, True), (5, 0, True)]
    assert package('C1', 'CP_Radial_D10.0mm_P5.00mm', two) == 'radial'
    assert package('C1', '', two) is None
    assert package('C1', 'CP_Radial_Tantal_D5.5mm_P5.00mm', two) is None   # a dipped bead, not a can
    assert package('R1', 'R_Axial_DIN0207_L6.3mm_D2.5mm_P10.16mm_Horizontal', two) == 'axial'
    assert package('L1', 'L_Axial_L7.0mm_D3.3mm_P5.08mm_Vertical_Fastron_MICC', two) is None
    assert package('R1', '0805', [(0, 0, False), (1.9, 0, False)]) == 'chip'
    assert package('R1', '0805', two) is None                               # through-hole pads: not a chip

def test_connectors_come_only_from_their_names():
    assert package('J1', 'DSUB-25_Female_Horizontal_P2.77x2.84mm', dip(25, 2.84, p=2.77)[:25]) == 'dsub'
    assert package('J1', 'DB_23M', dip(23, 2.84, p=2.77)[:23]) == 'dsub'
    assert package('J1', 'PinHeader_2x17_P2.54mm_Vertical', dip(34, 2.54)) == 'header'
    assert package('J1', 'PinSocket_1x22_P2.54mm_Vertical', [(i * 2.54, 0, True) for i in range(22)]) == 'socket'
    assert package('J1', 'IDC-Header_2x17_P2.54mm_Vertical', dip(34, 2.54)) == 'idc'
    assert package('Q1', 'TO-92_Inline', [(0, 0, True), (1.27, 0, True), (2.54, 0, True)]) == 'to92'

def test_mounting_holes_and_unknown_names_stay_boxes():
    assert package('MH1', 'MountingHole_4mm_Pad', [(0, 0, True)]) is None
    assert package('X1', 'VIDEOSLOT', dip(36, 2.54)) is None

def test_a_regulator_in_a_sot23_is_one_too():
    assert package('U3', '', [(0, 0, False), (1.9, 0, False), (0.95, 2.2, False)]) == 'sot23'

def test_a_plcc_socket_stays_a_box():
    assert package('U1', 'PLCC-84_THT-Socket', ring(21, th=True)) is None

def test_fiducial_dots_beside_a_plcc_do_not_hide_it():
    pads = [(x, y, t, 2.0, 0.6) for x, y, t in ring(21)] + [(1, 1, False, 0.76, 0.76), (27, 27, False, 0.76, 0.76)]
    assert package('U2', '', pads) == 'plcc'

def test_posts_beside_a_ring_keep_it_a_box():
    pads = [(x, y, t, 2.0, 0.6) for x, y, t in ring(21)] + [(1, 1, True, 1.9, 1.9), (27, 27, True, 1.9, 1.9)]
    assert package('U150', '', pads) is None

def test_a_battery_on_a_pin_socket_footprint_stays_a_box():
    assert package('BT800', 'PinSocket_2x01_P2.54mm_Vertical', dip(2, 2.54)) is None

def test_lying_headers_and_standing_dsubs_are_not_drawn_the_other_way():
    assert package('J1', 'PinHeader_1x04_P2.54mm_Horizontal', [(i * 2.54, 0, True) for i in range(4)]) is None
    assert package('Q1', 'TO-92_Horizontal1', [(0, 0, True), (1.27, 0, True), (2.54, 0, True)]) is None
    assert package('J1', 'DSUB-9_Male_Vertical_P2.77x2.84mm', dip(9, 2.84, p=2.77)[:9]) is None

def test_only_round_dots_count_as_fiducials():
    lead = [(x, y, t, 2.0, 0.6) for x, y, t in ring(21)] + [(1, 1, False, 0.9, 0.5)]   # small but not round: a pad
    assert package('U2', '', lead) is None

def test_a_named_so_package_with_slightly_crooked_rows_is_still_an_so():
    # ReA1200 U10 'SOIC_14': one row 0.12 mm along from the other, its last pad 0.12 mm short (as the Sprint file has it)
    top = [(117.83 + i * 1.27, 159.31, False) for i in range(6)] + [(125.33, 159.31, False)]
    bottom = [(117.71 + i * 1.27, 165.34, False) for i in range(6)] + [(125.33, 165.34, False)]
    assert package('U10', 'SOIC_14', top + bottom) == 'so'
    assert package('U10', '', top + bottom) is None          # without the name, not certain
    assert package('U10', 'SOIC_16', top + bottom) is None   # the name's pin count must match

def test_connector_pins_on_a_tenth_inch_grid_are_a_header_without_a_name():
    two = [(10 + i * 2.54, y, True) for i in range(5) for y in (20, 22.54)]
    assert package('CN900', '', two) == 'header'
    assert package('J600', '', [(10 + i * 2.54, 20, True) for i in range(3)]) == 'header'
    assert package('CN1', '', [(10 + i * 2.77, 20, True) for i in range(5)]) is None    # not 2.54: a D-sub row
    assert package('C5', '', [(10, 20, True), (12.54, 20, True)]) is None              # not a connector
    assert package('HY1', '', [(10 + i * 2.54, 20, True) for i in range(22)]) is None   # a hybrid module on pins
    assert package('J1', '', [(10, 20, True), (12.54, 20, True), (16, 25, True)]) is None   # off the grid

def test_a_resistor_network_in_one_through_hole_row_is_a_sip():
    assert package('RP176', '', [(10 + i * 2.54, 20, True) for i in range(8)]) == 'sip'
    assert package('RP1', '', [(10 + i * 2.54, 20, False) for i in range(8)]) is None   # surface pads: not a SIP
    assert package('R1', '', [(10 + i * 2.54, 20, True) for i in range(8)]) is None

def test_an_so_pad_pattern_under_a_diode_reference_is_an_so():
    so8 = [(10 + i * 1.27, y, False) for i in range(4) for y in (20, 25.4)]
    assert package('D507', '', so8) == 'so'
    assert package('D1', '', so8[:2]) is None
