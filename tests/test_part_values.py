import json, os, sys, pytest, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import part_values as pv
from part_values import PartValuesError

def pad(pin, net, x=0, y=0, w=60, h=200, layer=0): return [pin, x, y, w, h, 0, 0, layer, net]

def plcc(n, nets, extra=2):
    """A PLCC-like ring: n leads 1.27 mm apart in a row, and `extra` round marks numbered after them."""
    ps = [pad(str(i + 1), nets[i] if i < len(nets) else -1, x=127 * i) for i in range(n)]
    return ps + [[str(n + k + 1), 5000 + k, 5000, 120, 120, 0, 1, 0, -1] for k in range(extra)]

def board(parts, nets, bid='t'): return {'id': bid, 'nets': nets, 'parts': parts}

# ---- package: lead count, mount and pitch, extra marks left out
def test_leads_leave_out_trailing_marks():
    assert pv.leads(['U2', '', 0, plcc(84, []), []]) == (84, 'surface', 1.27)
    dip = [pad(str(i + 1), -1, x=254 * (i % 10), y=760 * (i // 10), w=150, h=150, layer=2) for i in range(20)]
    assert pv.leads(['U9', '', 0, dip, []]) == (20, 'through-hole', 2.54)

def test_leads_keep_a_first_pin_of_another_shape():
    dip = [pad(str(i + 1), -1, x=254 * i, w=150, h=150, layer=2) for i in range(8)]
    dip[0][3] = 180   # a square pin 1, bigger
    assert pv.leads(['U1', '', 0, dip, []])[0] == 8

# ---- names
@pytest.mark.parametrize('a, b', [('-AS', '_AS'), ('D-4', 'D4'), ('R-W', 'R~W'), ('/RAM/~cas', '_CAS'), ('GROUND', 'GND'), ('DRD_29', 'DRD29')])
def test_same_signal(a, b): assert pv.key(a) == pv.key(b)

@pytest.mark.parametrize('a, b', [('AS', '_AS'), ('TXD', '_TXD'), ('D4', 'D5'), ('VIDEO', 'GND')])
def test_other_signal(a, b): assert pv.key(a) != pv.key(b)

# ---- connectivity against another board: by name, else by the pins the net reaches
NETS_T = ['GND', 'D_0', 'Net-(R1-1)', 'A_1', 'Net-(R2-1)']
NETS_S = ['GROUND', 'D0', 'N$7', 'A1', 'N$9', 'A2']
def pair(t_nets_of_u1, s_nets_of_u1, extra_t=(), extra_s=()):
    t = board([['U1', '', 0, [pad(str(i + 1), n) for i, n in enumerate(t_nets_of_u1)], []], *extra_t], NETS_T)
    s = board([['U1', '74F08', 0, [pad(str(i + 1), n) for i, n in enumerate(s_nets_of_u1)], []], *extra_s], NETS_S, 's')
    return t, s

def test_board_names_and_neighbours_agree():
    r1t = ['R1', '', 0, [pad('1', 2), pad('2', 0)], []]; r1s = ['R1', '1K', 0, [pad('1', 2), pad('2', 0)], []]
    t, s = pair([0, 1, 2, 3], [0, 1, 2, 3], [r1t], [r1s])
    e = pv.compare_board(t, 'U1', s, 'U1', power={'GND'})
    assert (e['agree'], e['signal'], e['conflict']) == (4, 3, [])

def test_board_conflicts_are_listed():
    t, s = pair([0, 1, 3], [0, 3, 1])
    assert [c[0] for c in pv.compare_board(t, 'U1', s, 'U1', power={'GND'})['conflict']] == ['2', '3']
    # a tool-named net that reaches other pins, none of them the same: a conflict, not a guess
    r1t = ['R1', '', 0, [pad('1', 2)], []]; r2s = ['R2', '', 0, [pad('1', 4)], []]
    t, s = pair([2], [4], [r1t], [r2s])
    assert pv.compare_board(t, 'U1', s, 'U1', power=set())['conflict'] == [['1', 'Net-(R1-1)', 'N$9']]

def test_board_unknown_pins_are_not_counted():
    t, s = pair([-1, 2], [1, 2])   # an unknown pin, and a tool-named net that reaches nothing else on either board
    e = pv.compare_board(t, 'U1', s, 'U1', power=set())
    assert (e['agree'], e['conflict'], e['compared']) == (0, [], 0)

# ---- connectivity against the board's own schematic, on the pages given only
def test_sheet_compares_names_on_the_given_pages_only():
    t = board([['U2', '', 0, [pad('1', 1), pad('2', 0), pad('3', 3), pad('4', 2), pad('5', -1)], []]], NETS_T)
    sheet = {'U2': {'1': ['D0', 2, 0, 0], '2': ['GND', 2, 0, 0], '3': ['A2', 12, 0, 0], '4': ['XCLK', 2, 0, 0], '5': ['A3', 2, 0, 0]}}
    e = pv.compare_sheet(t, 'U2', sheet, pages={2}, power={'GND'}, alias={})
    assert (e['agree'], e['signal'], e['conflict'], e['compared']) == (2, 1, [], 2)   # pin 3 is on another page; 4 tool-named; 5 unknown
    sheet['U2']['3'][1] = 2
    assert pv.compare_sheet(t, 'U2', sheet, pages={2}, power={'GND'}, alias={})['conflict'] == [['3', 'A_1', 'A2']]

def test_sheet_alias_from_the_board():
    t = board([['U1', '', 0, [pad('1', 0)], []]], ['VIDEO'])
    sheet = {'U1': {'1': ['GND', 2, 0, 0]}}
    assert pv.compare_sheet(t, 'U1', sheet, {2}, set(), {})['conflict']
    assert pv.compare_sheet(t, 'U1', sheet, {2}, set(), {'VIDEO': 'GND'})['agree'] == 1

# ---- the words a value is taken from
PAGE = {'words': [['U2', 908, 442, 915, 450], ['8374', 941, 442, 956, 450], ['Alice', 974, 442, 993, 450], ['(AA', 997, 442, 1010, 450],
                  ['Agnus)', 1012, 442, 1030, 450], ['U3', 908, 449.8, 915, 457.3], ['Paula', 974, 449.7, 993, 457.2]]}
LABEL = {'words': [['U20', 350, 313, 379, 332], ['BUDGIE', 324, 462, 372, 478], ['FAR', 900, 900, 950, 910],
                   ['U140', 600, 100, 630, 115], ['74F32', 600, 120, 630, 130], ['U141', 600, 200, 630, 215], ['7407', 600, 180, 630, 190]]}
def test_row_on_page():
    assert pv.row_on_page(PAGE, 'U2 8374 Alice (AA Agnus)')
    assert not pv.row_on_page(PAGE, 'U2 8374 Paula')      # Paula is on the next line
    assert not pv.row_on_page(PAGE, 'U3 8374')

def test_label_near_its_reference():
    assert pv.label_near(LABEL, 'U20', 'BUDGIE')
    assert not pv.label_near(LABEL, 'U20', 'FAR')
    assert not pv.label_near(LABEL, 'U21', 'BUDGIE')
    assert pv.label_near(LABEL, 'U140', '74F32') and pv.label_near(LABEL, 'U141', '7407')
    assert not pv.label_near(LABEL, 'U141', '74F32') and not pv.label_near(LABEL, 'U140', '7407')   # each label is its nearest reference's

# ---- the file, checked as a whole
NETS_C = ['GND', 'D_0', 'D_1', 'D_2', 'A_1']
def chris():
    return board([['U2', '', 0, plcc(6, [0, 1, 2, 3, 4]), []], ['C1', '', 0, [pad('1', 0), pad('2', 1)], []]], NETS_C, 'tc')
def clone(): return board([['U2', 'ALICE', 0, plcc(6, [], extra=0), []]], ['x'], 'clone')
SHEET = {'U2': {'1': ['GND', 2, 0, 0], '2': ['D_0', 2, 0, 0], '3': ['D_1', 2, 0, 0], '4': ['D_2', 2, 0, 0]}}
WORDS = [{'words': []}, PAGE, {'words': [['U2', 800, 72, 825, 95], ['ALICE', 773, 192, 812, 207]]}]
MAN = {'id': 'tc', 'schematic': {'set': 'A1200_R2', 'same_revision': False}, 'power_nets': ['VCC']}
def run(y, boards=None, man=MAN, sheet=SHEET, words=WORDS):
    return pv.check(y, chris(), man, boards or {'clone': clone()}, sheet, words, 'boards/tc/values.yaml')

GOOD = {'sources': {'sheet': {'set': 'A1200_R2', 'cite': 'Commodore schematic A1200 Rev 2'}},
        'values': {'U2': {'value': '8374 Alice (AA Agnus)', 'from': 'sheet', 'row': [2, 'U2 8374 Alice (AA Agnus)'], 'pages': [3], 'package': 'clone U2'}}}

def test_a_good_entry_gives_its_value_source_and_evidence():
    [(ref, val, src, ev)] = run(GOOD)
    assert (ref, val) == ('U2', '8374 Alice (AA Agnus)')
    assert 'Commodore schematic A1200 Rev 2' in src and 'page 2' in src
    assert '4 of 4 pins' in ev and 'none differ' in ev and 'clone U2' in ev and '6 pins' in ev

def bad(path, value):
    y = json.loads(json.dumps(GOOD)); d = y
    for k in path[:-1]: d = d[k]
    if value is None: del d[path[-1]]
    else: d[path[-1]] = value
    return y

@pytest.mark.parametrize('y, msg', [
    (bad(['values', 'U2', 'from'], 'nope'), 'unknown source "nope"'),
    (bad(['values', 'U2', 'value'], ''), 'has no value'),
    (bad(['values', 'U2', 'value'], '8375 Alice'), 'not in the words it cites'),
    (bad(['values', 'U2', 'row'], [2, 'U2 8375 Alice']), 'not found on page 2'),
    (bad(['values', 'U2', 'package'], 'clone U9'), 'clone U9 is not a part'),
    (bad(['values', 'U2', 'package'], None), 'needs a package'),
    (bad(['values', 'U2', 'pages'], None), 'needs pages'),
    (bad(['values', 'U2', 'extra'], 1), 'unknown field'),
    (bad(['sources', 'sheet', 'set'], 'A600_R2'), "not this board's schematic"),
    (bad(['sources', 'sheet', 'cite'], None), 'has no cite'),
    (bad(['values', 'U9'], {'value': 'X', 'from': 'sheet'}), 'U9 is not a part of this board'),
])
def test_bad_entries_stop_the_build(y, msg):
    with pytest.raises(PartValuesError, match=msg.replace('(', r'\(').replace(')', r'\)')): run(y)

def test_a_package_that_differs_stops_the_build():
    small = board([['U2', 'ALICE', 0, plcc(5, [], extra=0), []]], ['x'], 'clone')
    with pytest.raises(PartValuesError, match='package differs'): run(GOOD, {'clone': small})

def test_a_conflict_stops_the_build():
    with pytest.raises(PartValuesError, match='pin 4: board D_2, sheet D_9'): run(GOOD, sheet={'U2': {**SHEET['U2'], '4': ['D_9', 2, 0, 0]}})

def test_too_few_signal_pins_stop_the_build():
    with pytest.raises(PartValuesError, match='too few'): run(GOOD, sheet={'U2': {'1': ['GND', 2, 0, 0], '2': ['D_0', 2, 0, 0]}})

def test_a_package_reference_needs_a_value():
    with pytest.raises(PartValuesError, match='clone U2 has no value'): run(GOOD, {'clone': board([['U2', '', 0, plcc(6, [], extra=0), []]], ['x'], 'clone')})

def test_small_parts_need_all_but_one_pin():
    osc = lambda nets, v='': ['Y1', v, 0, [pad(str(i + 1), n, x=200 * i) for i, n in enumerate(nets)], []]
    t = board([osc([-1, 0, 1, 2])], ['GND', 'CLK', 'VCC'], 'tc'); s = board([osc([3, 0, 1, 2], 'OSC 28 MHz')], ['GND', 'CLK', 'VCC', 'NC'], 'a4000')
    y = {'sources': {'a4000': {'board': 'a4000', 'cite': 'parts list'}}, 'values': {'Y1': {'value': 'OSC 28 MHz', 'from': 'a4000'}}}
    chk = lambda: pv.check(y, t, MAN, {'a4000': s}, {}, [], 'x')
    assert chk()[0][1] == 'OSC 28 MHz'            # three of four, one of them a signal
    t['parts'][0][3][1][8] = -1                   # two of four: not enough
    with pytest.raises(PartValuesError, match='too few'): chk()

def test_two_pad_parts_may_differ_in_spacing():
    two = lambda gap, v='': ['D1', v, 0, [pad('1', 0), pad('2', 1, x=gap)], []]
    t = board([two(625)], ['A', 'B'], 'tc'); s = board([two(534, '1N4001')], ['A', 'B'], 'a4000')
    y = {'sources': {'a4000': {'board': 'a4000', 'cite': 'parts list'}}, 'values': {'D1': {'value': '1N4001', 'from': 'a4000'}}}
    assert pv.check(y, t, MAN, {'a4000': s}, {}, [], 'x')[0][1] == '1N4001'

def test_a_label_source():
    y = bad(['values', 'U2'], {'value': 'ALICE', 'from': 'sheet', 'label': [3, 'ALICE'], 'pages': [3], 'package': 'clone U2'})
    [(_, val, src, _)] = run(y)
    assert val == 'ALICE' and 'drawn as ALICE' in src and 'page 3' in src

def test_a_board_source_takes_the_value_as_it_is():
    src = board([['U2', 'IC, CSG, 8374, ALICE', 0, plcc(6, [0, 1, 2, 3, 4]), []], ['C1', '0.1uF', 0, [pad('1', 0), pad('2', 1)], []]], NETS_C, 'a4000')
    y = {'sources': {'a4000': {'board': 'a4000', 'cite': 'A4000 Rev B parts list'}},
         'values': {'U2': {'value': 'IC, CSG, 8374, ALICE', 'from': 'a4000'}, 'C1': {'value': '0.1uF', 'from': 'a4000'}}}
    out = run(y, {'a4000': src})
    assert [o[:2] for o in out] == [('C1', '0.1uF'), ('U2', 'IC, CSG, 8374, ALICE')]
    assert '2 of 2 pins compared agree' in out[0][3]
    y['values']['U2']['value'] = 'ALICE'
    with pytest.raises(PartValuesError, match='a4000 U2 is "IC, CSG, 8374, ALICE"'): run(y, {'a4000': src})

def test_a_board_without_a_file_has_none(tmp_path):
    assert pv.load(str(tmp_path), 'nope') is None

# ---- the real files, against the real build
BUILT = os.path.join(ROOT, 'build', 'boards.json')
FILES = sorted(d for d in os.listdir(os.path.join(ROOT, 'boards')) if os.path.exists(os.path.join(ROOT, 'boards', d, 'values.yaml')))

@pytest.mark.skipif(not os.path.exists(BUILT), reason='needs tools/convert.py')
@pytest.mark.parametrize('bid', FILES)
def test_every_added_value_passes_on_the_build(bid):
    from manifest import load_boards
    B = {b['id']: b for b in json.load(open(BUILT, encoding='utf8'))}
    man = next(m for m in load_boards(ROOT) if m['id'] == bid)
    try: out = pv.for_board(ROOT, man, B)
    except pv.SheetMissing as e: pytest.skip(str(e))
    assert out and all(v and s and e for _, v, s, e in out)
    assert all(B[bid]['parts'][i][1] == '' for i, p in enumerate(B[bid]['parts']) if p[0] in {o[0] for o in out})   # only where the data has none

# ---- pins read by eye on the sheet, and part numbers suggested in an issue (24 December 2026)
def logic(nets=None):
    """A 74F00 (pin 7 ground, 14 supply) in two rows, numbered anticlockwise, with two resistors on its first gate; many pads on ground."""
    n = {1: 2, 2: 3, 3: 4, 7: 0, 14: 1, **(nets or {})}
    u = [pad(str(i), n.get(i, -1), x=127 * (i - 1) if i < 8 else 127 * (14 - i), y=0 if i < 8 else -600) for i in range(1, 15)]
    return board([['U5', '', 0, u, []], ['R1', '', 0, [pad('1', 2), pad('2', 0)], []], ['R2', '', 0, [pad('1', 4), pad('2', 0)], []],
                  ['C1', '', 0, [pad('1', 1), pad('2', 0)], []], ['C2', '', 0, [pad('1', 1), pad('2', 0)], []]], ['GND', 'VCC', 'Net-(R1-1)', 'CLK', 'Net-(R2-1)'], 'tl')
LMAN = {'id': 'tl', 'schematic': {'set': 'X1', 'same_revision': True}, 'power_nets': ['VCC']}
LWORDS = [{'words': [['U5', 100, 100, 120, 112], ['U6', 100, 130, 120, 142], ['74F00', 100, 122, 130, 128]]}]
def eye(b=None, **e):
    y = {'sources': {'sheet': {'set': 'X1', 'cite': 'Sheet'}}, 'values': {'U5': {'value': '74F00', 'from': 'sheet', 'label': [1, '74F00'], 'pages': [1], 'pins': {1: 'R1.1', 2: 'CLK', 3: 'R2.1', 7: 'GND'}, **e}}}
    return pv.check(y, b or logic(), LMAN, {}, {}, LWORDS, 'v')
def suggested(b=None, val='74F00', ref='U5', **e):
    return pv.check({'sources': {'issues': pv.ISSUES}, 'values': {ref: {'value': val, 'from': 'issues', 'issue': 7, **e}}}, b or logic(), LMAN, {}, {}, [], 'v')

def test_pins_read_by_eye_are_compared_with_the_board():
    [(_, val, src, ev)] = eye()
    assert val == '74F00' and '4 of 4 pins' in ev and '3 of them signals' in ev and 'read by eye' in ev and '14 pins fit that chip' in ev

@pytest.mark.parametrize('pins, msg', [({1: 'R2.1', 2: 'CLK', 3: 'R2.1'}, 'pin 1: board Net-'), ({1: 'R1.1', 2: 'DATA'}, 'pin 2: board CLK, sheet DATA'),
                                       ({1: 'R1.1', 2: 'CLK', 4: 'CLK'}, 'pin 4: board no known net'), ({7: 'GND', 14: 'VCC'}, 'too few pins')])
def test_a_pin_read_that_differs_or_is_unknown_stops_the_build(pins, msg):
    with pytest.raises(PartValuesError, match=msg): eye(pins=pins)

def test_without_a_package_the_chip_must_fit_the_board():
    with pytest.raises(PartValuesError, match='does not fit the connections here'): eye(logic({7: 1, 14: 0}), pins={1: 'R1.1', 2: 'CLK', 3: 'R2.1'})

def test_a_suggested_part_number_says_whether_it_was_checked():
    [(_, val, src, ev)] = suggested(how='printed on the chip')
    assert val == '74F00' and 'issue #7 (printed on the chip)' in src and ev.startswith('It fits the connections here')
    assert suggested(val='XYZ123')[0][3].startswith('Not checked against the connections')

def test_a_suggested_part_number_that_cannot_be_is_refused():
    with pytest.raises(PartValuesError, match='does not fit the connections here'): suggested(logic({7: 1, 14: 0}))
    with pytest.raises(PartValuesError, match='number of the issue'): suggested(issue=None)
    with pytest.raises(PartValuesError, match='only a chip or transistor'): suggested(ref='R1', val='10K')

def test_a_transistors_smaller_reference_will_do_when_the_pins_were_read():
    page = {'words': [['Q1', 100, 100, 112, 107], ['2N3904', 100, 112, 130, 118], ['U5', 100, 119, 120, 131]]}
    assert not pv.label_near(page, 'Q1', '2N3904')                       # the U5 beside it is the only reference of a chip's size
    assert pv.label_near(page, 'Q1', '2N3904', nearest=False)
    assert not pv.label_near(page, 'Q2', '2N3904', nearest=False)        # not on the page at all
