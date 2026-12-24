"""tools/packages.py: a part's package, only when its name or its pads leave no doubt."""
import sys, os, math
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

# ---- 3D coverage (21 December 2026): fewer plain boxes, every shape certain from the part's own pads and reference
from packages import alternate, fingers, unfitted

def line(n, p=2.54, th=True, y=20):
    return [(10 + i * p, y, th) for i in range(n)]

def test_three_leads_in_a_row_on_an_emi_reference_are_a_three_terminal_filter():
    assert package('EMI201', '', line(3)) == 'emi'
    assert package('E101', '', line(3)) == 'emi'
    assert package('E101', '', line(3, th=False)) is None          # surface pads: not this part
    assert package('E101', '', line(3, 5.08)) is None              # not 2.54
    assert package('C101', '', line(3)) is None                    # not an EMI reference
    four = line(3) + [(10 - 10.16, 20, True)]                      # the A500's 4-pad place: a filter or a 2-lead part
    assert package('E403', '', four) is None

def test_a_capacitor_pack_in_one_through_hole_row_is_a_sip():
    assert package('CP501', '', line(9)) == 'sip'
    assert package('CP501', '', line(9, th=False)) is None

def test_four_pins_on_a_dip_14_or_dip_8_grid_on_an_oscillator_are_its_can():
    full = [(0, 0, True), (15.24, 0, True), (0, 7.62, True), (15.24, 7.62, True)]
    half = [(0, 0, True), (7.62, 0, True), (0, 7.62, True), (7.62, 7.62, True)]
    assert package('OSC201', '', full) == 'osc'
    assert package('OSC1', '', half) == 'osc'
    assert package('X1', 'Oscillator_DIP-14', full) == 'osc'
    assert package('OSC1', '', [(0, 0, True), (12, 0, True), (0, 7.62, True), (12, 7.62, True)]) is None
    assert package('U5', '', full) is None                          # four pins on a chip: not certain

def test_two_pins_on_a_trimmer_reference_are_a_trimmer():
    two = [(0, 0, True), (5.08, 0, True)]
    assert package('TC9', '', two) == 'trimmer'
    assert package('VC190', '', two) == 'trimmer'
    assert package('VC190', '', [(0, 0, True), (5.08, 0, True), (2.54, 3, True)]) is None   # three pins: another kind
    assert package('C9', '', two) is None

def test_an_x_before_a_reference_is_an_alternative_place_and_keeps_the_kind_of_its_part():
    assert alternate('XU9') and alternate('XC1') and alternate('XRP901') and alternate('XJP2A') and alternate('XTC9')
    assert not alternate('X1') and not alternate('X913') and not alternate('U9') and not alternate('XYZ')
    assert package('XU1', '', dip(14, 5.4, False, 1.27)) == 'so'    # drawn as its part when the board's BOM says it is fitted

def test_alternative_places_the_board_does_not_list_as_fitted_lie_flat():
    body = [0, 0, 100, 0, 100, 50, 300, 'other']
    parts = [['XU1', '', 0, [], [], list(body)], ['XC1', '', 0, [], [], list(body)], ['U1', '', 0, [], [], list(body)], ['X1', '', 0, [], [], list(body)]]
    assert unfitted(parts, ['XC1']) == ['XU1']
    assert parts[0][5][6:] == [0, 'flat'] and parts[1][5] == body and parts[2][5] == body and parts[3][5] == body
    import pytest
    with pytest.raises(ValueError): unfitted(parts, ['XC2'])        # a fitted list names only alternatives on the board
    with pytest.raises(ValueError): unfitted(parts, ['U1'])

def pad9(pin, x, y, layer, net=-1):
    return [str(pin), x, y, 100, 100, 0, 0, layer, net]

def test_contacts_on_both_faces_in_one_row_are_card_edge_fingers():
    two = [pad9(i, 1000 + (i // 2) * 254, 500, 0) for i in range(24)]
    top = [pad9(i, 1000 + i * 254, 500, 0) for i in range(12)]; bot = [pad9(i, 1000 + i * 254, 500, 1) for i in range(12)]
    smd = [pad9(i, 1000 + i * 254, 500, 0) for i in range(12)]
    th = [pad9(i, 1000 + (i // 2) * 254, 500, 2) for i in range(24)]
    parts = [['P1', '', 0, two, []], ['P1A', '', 0, top, []], ['P1B', '', 1, bot, []], ['CN5', '', 0, [pad9(i, 1000 + i * 254, 900, 0) for i in range(12)], []],
             ['J2', '', 0, th, []], ['U3', '', 0, [pad9(i, 1000 + (i // 2) * 254, 1300, 0) for i in range(24)], []]]
    assert fingers(parts) == ['P1', 'P1A', 'P1B']
    keyed = [pad9(i, 1000 + (i // 2) * 254 + (300 if i >= 20 else 0), 500, 0) for i in range(40)]   # a key in the row
    assert fingers([['P1', '', 0, keyed, []]]) == ['P1']
    assert fingers([['EDGE1', '', 0, two, []]]) == ['EDGE1']   # the A3000 daughterboard's name for its edges

def test_an_axial_electrolytic_is_marked_by_its_plus_end():
    from packages import refine
    from heights import estimate
    fp = 'CP_Axial_L21.0mm_D8.0mm_P28.00mm_Horizontal'; two = [(0, 0, True), (28, 0, True)]
    assert package('C600', fp, two) == 'axial' and estimate('C600', fp, two, 8, 21) == ('radial', 8.0)
    pads = lambda n1, n2: [['1', 0, 0, 160, 160, 0, 0, 2, n1], ['2', 2800, 0, 160, 160, 0, 0, 2, n2]]
    part = lambda *n: ['C600', '220uF 16V', 0, pads(*n), [], [0, 0, 2800, 0, 2800, 800, 800, 'radial', 'axial']]
    nets, box = ['+5V', 'Earth', 'N1'], [[0, 0, 9000, 0, 9000, 9000, 0, 9000, 0, 0]]
    for n, plus in (((0, 1), -1400), ((1, 0), 1400), ((2, 2), -1400)):   # by the supplies; else pin 1, plus in KiCad's CP footprints
        p = part(*n); refine([p], nets, box); assert p[5][9] == [plus, 0]
    r = ['R1', '1K', 0, pads(0, 1), [], [0, 0, 2800, 0, 2800, 250, 250, 'axial', 'axial']]; refine([r], nets, box); assert len(r[5]) == 9

def test_a_bead_a_diode_or_an_emi_part_on_two_leads_far_apart_lies_between_them():
    far = [(0, 0, True), (10.16, 0, True)]
    for ref in ('FB201', 'CR501', 'E102'): assert package(ref, '', far) == 'axial'
    assert package('FB216', '', [(0, 0, True), (5.08, 0, True)]) is None       # 5 mm: may stand up
    assert package('F501', '', far) is None                                    # a fuse may be a standing polyfuse
    assert package('C1', '', far) is None                                      # film boxes stand on 10 mm
    assert package('FB1', '', [(0, 0, False), (10.16, 0, False)]) is None

def test_a_resistor_or_a_diode_on_two_leads_far_apart_lies_between_them():
    for d in (7.62, 10.16, 12.7, 15.24): assert package('R101', '', [(0, 0, True), (d, 0, True)]) == 'axial'
    assert package('D501', '', [(0, 0, True), (0, 12.7, True)]) == 'axial'
    assert package('R1', '', [(0, 0, True), (5.08, 0, True)]) is None           # 5 mm: may stand
    assert package('R1', '', [(0, 0, False), (10.16, 0, False)]) is None        # surface pads: a chip, not leads
    assert package('R1', '', [(0, 0, True), (10.16, 0, True), (5, 3, True)]) is None

def test_a_capacitor_lies_down_only_on_half_inch_leads():
    assert package('C301', '', [(0, 0, True), (12.7, 0, True)]) == 'axial'     # no box capacitor has a 12.7 mm pitch
    for d in (5.0, 7.5, 10.0, 10.16, 15.0, 15.24, 22.5):                        # box and disc capacitors stand on these
        assert package('C1', '', [(0, 0, True), (d, 0, True)]) is None, d
    assert package('C1', '', [(0, 0, False), (12.7, 0, False)]) is None
    assert package('C1', 'C_Rect_L11.5mm_W2.0mm_P10.00mm_MKT', [(0, 0, True), (10.0, 0, True)]) is None

from packages import four_pad, bare_ohms, rca, refine

def e4(n1='1', far=-10.16, nets=('right', 'GNDA', 'out', 'right')):
    """The A500+ EMI_Filter_Long place: pads 1, 2, 3 at 2.54 mm and a second pad 1 further out, (name, x, y, th, net)."""
    return [(n1, -2.54, 0, True, nets[0]), ('2', 0, 0, True, nets[1]), ('3', 2.54, 0, True, nets[2]), (n1, far, 0, True, nets[3])]

def test_a_four_pad_filter_place_with_a_capacitance_and_a_grounded_middle_is_a_filter():
    for v in ('270p', '10n', '6800p', '0.1u', '470pF', '1nF'): assert four_pad('E305', v, e4(), False) == 'emi', v
    assert four_pad('E305', '270p', e4(nets=('right', 'out2', 'out', 'right')), False) is None   # middle pad not grounded
    assert four_pad('E305', '270p', e4(nets=('right', '', 'out', 'right')), False) is None       # middle pad on no net

def test_a_four_pad_filter_place_with_a_resistance_takes_a_two_lead_part_lying_on_the_outer_pads():
    assert four_pad('E502', '47 1/2W', e4(far=-12.83), False) == 'axial'
    for v in ('4.7k', '68R', '1M', '220 Ohm', '68\u03a9'): assert four_pad('E1', v, e4(), False) == 'axial', v
    assert four_pad('FB101', '68', e4(), True) == 'axial'      # a bare number, on a board whose capacitors all carry a unit
    assert four_pad('FB101', '68', e4(), False) is None        # elsewhere a bare number may be picofarads

def test_a_four_pad_filter_place_that_the_data_cannot_tell_stays_a_box():
    for v in ('FERR', '', 'FB', '?'): assert four_pad('E431', v, e4(), True) is None, v
    assert four_pad('E104', '270p', [(p[0] if i < 3 else '4',) + p[1:] for i, p in enumerate(e4())], False) is None   # the far pad is not pad 1 again
    assert four_pad('E104', '270p', [p if i < 3 else (p[0], -10.16, 2.0, True, p[4]) for i, p in enumerate(e4())], False) is None   # not in the row
    assert four_pad('C1', '270p', e4(), False) is None         # only filter places (E, EMI, FB)
    assert four_pad('E1', '270p', e4()[:3], False) is None

def test_bare_numbers_are_ohms_only_where_every_capacitor_value_carries_a_unit():
    parts = lambda *vals: [[f'C{i}', v, 0, [], []] for i, v in enumerate(vals)] + [['R1', '68', 0, [], []]]
    assert bare_ohms(parts('330n', '10n', '100u', '47p', '1000p', '22u', '4.7u', '0.1uF', '1nF', '22p'))
    assert not bare_ohms(parts('330n', '10n', '100u', '47p', '1000p', '22u', '4.7u', '0.1uF', '1nF', '22'))   # one bare capacitor value
    assert not bare_ohms(parts('330n', '10n'))                                                           # too few to tell
    assert not bare_ohms(parts(*[''] * 12))

RECT = [[0, 0, 10000, 0, 10000, 8000, 0, 8000, 0, 0]]   # a board 100 x 80 mm, in 0.01 mm

def jack(x, y, toward=(0, -1)):
    """An RCA jack's pads: two 7.5 mm apart and a third 4 mm off their middle, towards `toward` (0.01 mm)."""
    ux, uy = -toward[1], toward[0]
    return [(x - 375 * ux, y - 375 * uy), (x + 375 * ux, y + 375 * uy), (x + 400 * toward[0], y + 400 * toward[1])]

def test_an_rca_jack_faces_the_board_edge_its_third_pad_points_at():
    assert rca(jack(3000, 700), RECT) == (0, -1)                     # 7 mm from the top edge, third pad towards it
    assert rca(jack(9300, 4000, (1, 0)), RECT) == (1, 0)             # at the right edge
    assert rca(jack(3000, 700, (0, 1)), RECT) is None                # third pad away from the nearest edge: the pads disagree
    assert rca(jack(3000, 3000), RECT) is None                       # 30 mm from any edge: no edge to face
    assert rca(jack(600, 900), RECT) is None                         # in a corner, the side edge is nearer: not told
    assert rca(jack(3000, 700)[:2], RECT) is None
    assert rca([(2625, 700), (3375, 700), (3000, 100)], RECT) is None   # third pad 6 mm off: not the jack's pattern
    assert rca([(2500, 700), (3500, 700), (3000, 300)], RECT) is None   # pair 10 mm apart

def body8(): return [0, 0, 100, 0, 100, 50, 300, 'other']

def test_refine_draws_jacks_and_filter_places_and_leaves_the_rest():
    def p9(pin, x, y, net, layer=2): return [pin, x, y, 160, 160, 0, 0, layer, net]
    nets = ['right', 'GNDA', 'out', 'sig', 'GND']
    ef = [p9('1', 1000, 5000, 0), p9('2', 1254, 5000, 1), p9('3', 1508, 5000, 2), p9('1', -16, 5000, 0)]
    cn = [p9(str(i + 1), x, y, 3) for i, (x, y) in enumerate(jack(3000, 700))]
    parts = [['E305', '270p', 0, ef, [], body8()], ['E431', 'FERR', 0, ef, [], body8()], ['CN3', '', 0, cn, [], body8()],
             ['U1', '', 0, cn, [], body8()], ['CN4', '', 0, [p9(str(i + 1), x, y, 3) for i, (x, y) in enumerate(jack(3000, 3000))], [], body8()]]
    got = refine(parts, nets, RECT)
    assert got == {'E305': 'emi', 'CN3': 'rca'}
    assert parts[0][5][8] == 'emi' and len(parts[1][5]) == 8 and parts[2][5][8] == 'rca' and len(parts[3][5]) == 8
    assert parts[2][5][7] == 'conn' and parts[2][5][6] >= 1000   # a jack stands about 12 mm tall

from packages import pcmcia

def card_pads(x0=3442, y0=12177, mount=True):
    """A1200 CN15: 68 pins in four lines of 17, 2.54 mm along each line, the lines 1.9 mm apart and staggered, and two
    mounting holes at the ends (0.01 mm, (x, y, size))."""
    out = [(x0 + c * 190, y0 + (c % 2) * 127 + i * 254, 137) for c in range(4) for i in range(17)]
    return out + ([(x0 + 285, y0 - 445, 381), (x0 + 285, y0 + 4635, 381)] if mount else [])

def test_a_pcmcia_slot_opens_towards_the_nearer_board_edge_across_its_pin_lines():
    rect = [[887, 1400, 39184, 1400, 39184, 19758, 887, 19758, 887, 1400]]   # the A1200 Rev 2B's edge
    v = pcmcia(card_pads(), rect)
    assert v is not None and v[0] < 0 and v[1] == 0 and 2400 <= -v[0] <= 2900     # the left edge, about 26 mm out
    assert pcmcia(card_pads(mount=False), rect) is not None
    far = [[-20000, -20000, 60000, -20000, 60000, 40000, -20000, 40000, -20000, -20000]]
    assert pcmcia(card_pads(), far) is None                                       # no edge within a card's length
    assert pcmcia(card_pads()[:60], rect) is None
    assert pcmcia([(x, y * 1.2, s) for x, y, s in card_pads()], rect) is None      # not 2.54 mm along the lines

def test_refine_draws_cn15_as_a_card_slot_with_the_way_to_the_edge():
    rect = [[887, 1400, 39184, 1400, 39184, 19758, 887, 19758, 887, 1400]]
    pads = [[str(i + 1), x, y, s, s, 0, 0, 2, -1] for i, (x, y, s) in enumerate(card_pads())]
    parts = [['CN15', '', 0, pads, [], body8()]]
    assert refine(parts, [], rect) == {}                         # the 68-pin SCSI connector has the same pins
    assert refine(parts, [], rect, ['CN15']) == {'CN15': 'pcmcia'}
    b = parts[0][5]
    assert b[8] == 'pcmcia' and b[7] == 'conn' and b[:6] == body8()[:6] and b[9][0] < -2000 and b[9][1] == 0
    parts = [['CN15', 'PCMCIA', 0, [list(q) for q in pads], [], body8()]]
    assert refine(parts, [], rect) == {'CN15': 'pcmcia'}          # or its value says so
    import pytest
    with pytest.raises(ValueError): refine([['CN14', '', 0, pads[:40], [], body8()]], [], rect, ['CN14'])

# --- electrolytic capacitors (23 December 2026) ---
from packages import electrolytic, printed_plus

E_NETS = ['GND', '+5V', '-12V', 'AUDIN', 'AUDOUT']
def two_lands(gap, w, h, n1=3, n2=4): return [['1', 0, 0, w, h, 0, 0, 0, n1], ['2', gap, 0, w, h, 0, 0, 0, n2]]
def two_leads(gap, n1=3, n2=4): return [['1', 0, 0, 160, 160, 0, 1, 2, n1], ['2', gap, 0, 160, 160, 0, 1, 2, n2]]
def can_base(cx, s, end):   # the printed square of a can, its corners cut at the end given (+1 or -1 along x)
    c = lambda x, y: [cx + end * x, y]
    return [sum((c(*p) for p in ((-s, -s), (s - 180, -s), (s, -s + 180), (s, s - 180), (s - 180, s), (-s, s), (-s, -s))), [])]
def circle_at(cx, r):
    import math
    return [[v for k in range(25) for v in (round(cx + r * math.cos(k * math.pi / 12)), round(r * math.sin(k * math.pi / 12)))]]

def test_long_narrow_pads_are_a_surface_mount_can_sized_by_its_lands():
    assert electrolytic('C235', '', two_lands(550, 370, 130), [], E_NETS)[:4] == ('can', 6.3, 6.6, 5.8)
    assert electrolytic('C214', '', two_lands(420, 290, 130), [], E_NETS)[:4] == ('can', 5, 5.3, 5.8)
    assert electrolytic('C51', '220uF', two_lands(710, 430, 180), [], E_NETS)[1] == 8
    assert electrolytic('C408', '', two_lands(820, 380, 130), [], E_NETS)[1] == 10

def test_other_capacitors_are_not_cans():
    assert electrolytic('C407', '10uF TAN', two_lands(580, 350, 130), [], E_NETS) is None
    assert electrolytic('C913', '', two_lands(680, 260, 290), [], E_NETS) is None       # a tantalum's broad pads
    assert electrolytic('C102', '', two_lands(340, 190, 130), [], E_NETS) is None       # a 1206
    assert electrolytic('C58', '3-10pF', two_lands(460, 220, 160), [], E_NETS) is None  # a trimmer
    assert electrolytic('R1', '', two_lands(550, 370, 130), [], E_NETS) is None

def test_the_cut_corners_and_the_nets_tell_the_plus_end():
    p = two_lands(550, 370, 130)
    assert printed_plus(can_base(275, 330, -1), (0, 0), (550, 0)) == 0 and printed_plus(can_base(275, 330, 1), (0, 0), (550, 0)) == 1
    assert electrolytic('C1', '', p, can_base(275, 330, 1), E_NETS)[4] == 1
    assert electrolytic('C1', '', p, [], E_NETS)[4] is None                       # nothing says: no plus shown
    assert electrolytic('C1', '', two_lands(550, 370, 130, 0, 1), [], E_NETS)[4] == 1
    assert electrolytic('C1', '', two_lands(550, 370, 130, 0, 2), [], E_NETS)[4] == 0   # ground is plus of a negative supply
    assert electrolytic('C1', '', two_lands(550, 370, 130, 1, 0), can_base(275, 330, 1), E_NETS)[4] is None   # they disagree

def test_a_printed_circle_or_a_big_value_is_a_standing_can():
    assert electrolytic('C307', '', two_leads(500), circle_at(250, 440), E_NETS)[:2] == ('radial', 8.8)
    assert electrolytic('C307', '470uF', two_leads(508), [], E_NETS)[:2] == ('radial', 10)
    assert electrolytic('C113', '22uF', two_leads(508), [], E_NETS)[1] == 5
    assert electrolytic('CE160A', '', two_leads(498), [], E_NETS)[0] == 'radial'
    assert electrolytic('C201', '', two_leads(508), [], E_NETS) is None                # neither: unknown
    assert electrolytic('C403', '47p', two_leads(500), circle_at(250, 305), E_NETS) is None # a small value in a circle
    assert electrolytic('TC9', '', two_leads(500), circle_at(250, 305), E_NETS) is None
    assert electrolytic('C310', '1000pF', two_leads(500), circle_at(250, 305), E_NETS) is None

def test_refine_puts_the_can_and_its_plus_on_the_body():
    p = ['C1', '', 0, two_lands(550, 370, 130, 0, 1), [], [0, -60, 550, -60, 550, 60, 200, 'chip']]
    assert refine([p], E_NETS, []) == {'C1': 'can'}
    b = p[5]; assert b[6:9] == [580, 'radial', 'can'] and b[9] == [275, 0]
    assert sorted({b[0], b[2], b[4]}) == [-55, 605] and sorted({b[1], b[3], b[5]}) == [-330, 330]

# --- chip resistors, ceramic capacitors and ferrite beads (23 December 2026) ---

def lands(gap, along, across, turned=False):
    a = 90 if turned else 0
    return [['1', 0, 0, along, across, a, 0, 0, 0], ['2', 0 if turned else gap, gap if turned else 0, along, across, a, 0, 0, 1]]

def test_chip_takes_the_case_from_the_lands_and_the_kind_from_the_value():
    from packages import chip
    assert chip('R1', '1K', lands(340, 190, 130)) == ('res', 3.2, 1.6, 0.55)           # the A4000's 1206
    assert chip('R1', '', lands(250, 150, 130)) == ('res', 2.0, 1.25, 0.5)             # its 0805
    assert chip('R1', '', lands(170, 110, 100)) == ('res', 1.6, 0.8, 0.45)             # KiCad's 0603
    assert chip('R1', '', lands(640, 240, 320))[:3] == ('res', 6.3, 3.2)               # 2512
    assert chip('C1', 'Capacitor, SM, Ceramic, Z5U, .22uF (1210)', lands(340, 190, 230))[:3] == ('ceramic', 3.2, 2.5)
    assert chip('FB1', '', lands(440, 190, 320))[:3] == ('bead', 4.5, 3.2)
    assert chip('R1', '1K', lands(340, 190, 130, turned=True)) == chip('R1', '1K', lands(340, 190, 130))

def test_chip_reads_what_an_e_reference_is_from_its_value_only():
    from packages import chip
    k = lambda ref, v: (chip(ref, v, lands(250, 150, 150)) or [None])[0]
    assert [k('E1', v) for v in ('68Ohm', '100pF', '3n9', 'FB200', 'FB 1K', '47R_BIG', '68', '')] == \
        ['res', 'ceramic', 'ceramic', 'bead', 'bead', 'res', 'res', 'chip']
    assert k('E112C', '') == 'ceramic' and k('E112R', '') == 'chip'                     # E112R: a resistor or a bead
    assert k('C1', '100') == 'ceramic'                                                 # a bare number on a capacitor is not ohms
    assert k('R1', '22pF') == 'ceramic' and k('C1', '4.7KOhm') == 'res'                 # the value wins over the reference

def test_microfarads_reads_a_leading_point_and_skips_the_dielectric():
    from packages import microfarads
    assert microfarads('Capacitor, SM, Ceramic, Z5U, .22uF (1210)') == 0.22 and microfarads('470uF 16V') == 470 and microfarads('4.7u') == 4.7

def test_chip_leaves_what_it_cannot_tell():
    from packages import chip
    assert chip('C1', '10uF', lands(340, 230, 180))[0] == 'ceramic'                    # tantalums are only on the CD32 (owner)
    assert chip('C1', '0.1uF TANTALUM', lands(340, 230, 180)) is None
    assert chip('D1', '', lands(250, 150, 150)) is None and chip('L1', '', lands(340, 190, 230)) is None
    assert chip('R1', '1K', lands(500, 190, 130)) is None                              # no case has these lands
    assert chip('R1', '1K', [[*p[:7], 2, p[8]] for p in lands(340, 190, 130)]) is None  # through-hole

def test_refine_puts_the_chips_true_size_on_the_body():
    p = ['R1', '1K', 0, lands(340, 190, 130, turned=True), [], [0, 0, 0, 340, -60, 340, 60, 'chip']]
    assert refine([p], ['A', 'B'], []) == {'R1': 'res'}
    b = p[5]; assert b[6:] == [55, 'chip', 'res']
    assert sorted({b[1], b[3], b[5]}) == [10, 330] and sorted({b[0], b[2], b[4]}) == [-80, 80]
    flat = ['XR1', '1K', 0, lands(340, 190, 130), [], [0, 0, 340, 0, 340, 60, 0, 'flat']]
    assert refine([flat], ['A', 'B'], []) == {} and flat[5][7] == 'flat'                # an empty place stays empty

def test_a_tantalum_is_named_by_the_board_or_its_value_and_its_plus_by_the_nets():
    import pytest
    new = lambda v: ['C407', v, 0, lands(676, 259, 292), [], [0, 0, 676, 0, 676, 292, 200, 'chip']]
    p = new(''); assert refine([p], ['+VID', 'GROUND'], [], tantalums=['C407']) == {'C407': 'tantalum'}
    assert p[5][6:] == [250, 'chip', 'tantalum', [-338, 0]]
    p = new('10uF TAN'); assert refine([p], ['A', 'B'], []) == {'C407': 'tantalum'} and len(p[5]) == 9   # no net tells plus: no bar
    p = new(''); assert refine([p], ['+VID', 'GROUND'], []) == {}
    with pytest.raises(ValueError): refine([['C1', '', 0, lands(340, 190, 130), [], [0, 0, 340, 0, 340, 60, 60, 'chip']]], ['A', 'B'], [], tantalums=['C1'])

def test_an_added_value_corrects_what_the_reference_said():
    from packages import set_chip
    p = ['C1', '', 0, lands(340, 230, 180), [], [0, 0, 340, 0, 340, 60, 100, 'chip']]
    assert set_chip(p) and p[5][8] == 'ceramic'
    p[1] = '10uF TAN'; assert not set_chip(p) and p[5][8] == 'chip'

from packages import axial_ceramic, AXCAP, DIP_TOP, DIP_IN_SOCKET

def th2(d, layer=2): return [['1', 0, 0, 140, 140, 0, 0, layer, 0], ['2', d, 0, 140, 140, 0, 0, layer, 1]]

def test_a_thin_capacitor_place_on_seven_and_a_half_to_ten_mm_leads_is_an_axial_ceramic():
    # A500 Rev 8A, A2000, A3000: the decoupling capacitors are small axial ceramics lying beside the chips (photos)
    for d in (762, 1000, 1016): assert axial_ceramic('C1', '', th2(d), 1.4), d
    for v in ('0.1uF', '100nF', '270pF', '1000p', '0.33u'): assert axial_ceramic('C100', v, th2(1000), 2.8), v
    assert not axial_ceramic('C1', '', th2(500), 1.4)            # 5 mm: may be a disc or a box standing up
    assert not axial_ceramic('C1', '', th2(1270), 1.4)           # 12.7 mm: an axial part of another size (package())
    assert not axial_ceramic('C501', '0.33uF', th2(1000), 4.2)   # a printed outline 4 mm wide: a box film capacitor
    assert not axial_ceramic('C1', '10uF', th2(1000), 2.0)       # an electrolytic
    assert not axial_ceramic('C1', '1uF TAN', th2(1000), 2.0)
    assert not axial_ceramic('R1', '', th2(1000), 1.4)
    assert not axial_ceramic('C1', '', th2(1000, layer=0), 1.4)  # surface pads

def test_refine_gives_axial_ceramics_their_true_size_and_dips_their_height():
    nets = ['GND', 'VCC']
    c = ['C1', '', 0, th2(1016), [], [0, -70, 1016, -70, 1016, 70, 500, 'film']]
    u = ['U1', '74LS245', 0, [], [], [0, 0, 100, 0, 100, 50, 450, 'ic', 'dip']]
    s = ['U2', '74LS245', 0, [], [], [0, 0, 100, 0, 100, 50, 600, 'socket', 'dip']]
    k = refine([c, u, s], nets, RECT)
    assert k['C1'] == 'axcap'
    b = c[5]; L = math.dist(b[0:2], b[2:4]) / 100; D = math.dist(b[2:4], b[4:6]) / 100
    assert (round(L, 2), round(D, 2), b[6], b[7], b[8]) == (AXCAP[0], AXCAP[1], round(AXCAP[2] * 100), 'axial', 'axcap')
    assert abs((b[0] + b[4]) / 2 - 508) < 1 and abs((b[1] + b[5]) / 2) < 1   # between the pads
    assert u[5][6] == round(DIP_TOP * 100) and s[5][6] == round(DIP_IN_SOCKET * 100)
