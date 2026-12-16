"""Port pinouts: definitions, board maps and the check against the board's nets."""
import json, os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pinouts as P
DEF = {'name': 'Test port', 'connector': {'type': 'dsub', 'pins': 9, 'gender': 'male'}, 'src': ['hrm'],
       'pins': {1: {'signal': 'FORWARD*', 'nets': ['=UP?']}, 2: {'signal': 'GND', 'nets': ['GND']}, 3: {'signal': 'NC'},
                4: {'signal': None, 'why': 'not read yet'}, 5: {'signal': '-5V', 'nets': ['-5V'], 'models': {'a500': {'signal': '-12V', 'nets': ['-12V']}}}}}
SRC = {'hrm': {'cite': 'Manual', 'url': 'https://example.org'}}

def board(pads):
    """A board with one part J1 whose pads are [(name, net)]."""
    nets = sorted({n for _, n in pads if n})
    return {'nets': nets, 'parts': [['J1', '', 0, [[p, 0, 0, 1, 1, 0, 0, 2, nets.index(n) if n else -1] for p, n in pads], [], []]]}

def run(pads, model='a4000', known=None):
    r = P.check(board(pads), {'model': model, 'ports': {'J1': {'port': 't'}}, 'known': known or {}}, {'t': DEF}, SRC)
    return {p['n']: p for p in r[0]['pins']}

def test_a_named_net_in_the_list_agrees_and_wildcards_match():
    r = run([('1', '/Paula & Audio Stuff/up1'), ('2', 'GND')])
    assert r['1']['status'] == 'agree' and r['2']['status'] == 'agree'

def test_auto_named_nets_are_no_name_never_a_match_or_a_mismatch():
    for n in ('Net-(CN9-Pad14)', 'N$39615', '/sheet/Net-(R1-Pad2)', 'unconnected-(J1-Pad1)'):
        assert run2([('1', n)], others=[n])['1']['status'] == 'noname', n

def board2(pads, others=()):
    """J1 with pads [(name, net)], plus a part U1 with pads on the nets in `others`."""
    nets = sorted({n for _, n in pads if n} | set(others))
    j = [[p, 0, 0, 1, 1, 0, 0, 2, nets.index(n) if n else -1] for p, n in pads]
    u = [[str(i + 1), 0, 0, 1, 1, 0, 0, 2, nets.index(n)] for i, n in enumerate(others)]
    return {'nets': nets, 'parts': [['J1', '', 0, j, [], []], ['U1', '', 0, u, [], []]]}

def run2(pads, others=()):
    r = P.check(board2(pads, others), {'model': 'x', 'ports': {'J1': {'port': 't'}}, 'known': {}}, {'t': DEF}, SRC)
    return {p['n']: p for p in r[0]['pins']}

def test_an_nc_pin_whose_unnamed_net_reaches_another_part_differs():
    # the pinout says not connected, but the board wires the pin to logic: never pass that as fine
    assert run2([('3', 'Net-(J1-Pad3)')], others=['Net-(J1-Pad3)'])['3']['status'] == 'differ'

def test_an_unnamed_net_on_one_pad_only_is_no_connection():
    r = run2([('2', 'Net-(J1-Pad2)'), ('3', 'Net-(J1-Pad3)')])
    assert r['2']['status'] == 'open'   # GND per the pinout, but the pad reaches nothing
    assert r['3']['status'] == 'nc'
    assert run2([('2', 'Net-(J1-Pad2)')], others=['Net-(J1-Pad2)'])['2']['status'] == 'noname'

def test_active_low_and_active_high_names_are_different_nets():
    # TXD and _TXD sit on opposite sides of a line driver; ~X, _X and X* are the same mark
    assert P.norm('_TXD') != P.norm('TXD')
    assert P.norm('/Paula/~fire1') == P.norm('_FIRE1') == P.norm('FIRE1*')

def test_a_pattern_takes_the_polarity_of_its_signal_unless_it_says_otherwise():
    assert P.matches('~CHNG', 'CHNG', '_CHNG') and P.matches('/sheet/_TXD', 'TXD', '_TXD')
    assert not P.matches('TXD', 'TXD', '_TXD') and not P.matches('_TXD', 'TXD', 'TXD')
    assert P.matches('/Paula/up1', '=UP?', 'FORWARD*') and not P.matches('~up1', '=UP?', 'FORWARD*')

def test_an_unlisted_name_differs():
    assert run([('1', 'TXD')])['1']['status'] == 'differ'

def test_a_signal_pin_with_no_net_on_the_board_is_open():
    assert run([('1', None)])['1']['status'] == 'open'

def test_a_pin_the_board_lacks_is_missing():
    assert run([('2', 'GND')])['1']['status'] == 'nopad'

def test_not_connected_on_both_is_fine_and_a_named_net_on_an_nc_pin_differs():
    assert run([('3', None)])['3']['status'] == 'nc'
    assert run([('3', 'RI')])['3']['status'] == 'differ'
    assert run([])['3']['status'] == 'nc'   # no pad at all for an NC pin is fine too

def test_an_unconfirmed_pin_says_so_and_keeps_its_reason():
    p = run([('4', 'GND')])['4']
    assert p['status'] == 'unknown' and p['signal'] is None and p['why'] == 'not read yet' and p['net'] == 'GND'

def test_a_model_override_replaces_the_signal():
    assert run([('5', '-12V')], model='a500')['5']['status'] == 'agree'
    assert run([('5', '-12V')], model='a4000')['5']['status'] == 'differ'

def test_shell_and_mounting_pads_are_not_pins():
    r = P.check(board([('0', 'GND'), ('1', 'UP1'), ('10', 'GND'), ('', 'GND')]), {'model': 'x', 'ports': {'J1': {'port': 't'}}, 'known': {}}, {'t': DEF}, SRC)
    assert [p['n'] for p in r[0]['pins']] == ['1', '2', '3', '4', '5']

def test_known_notes_cover_ranges_and_mark_pins_explained():
    r = run([('1', 'TXD'), ('2', 'RXD')], known={'J1.1-2': 'swapped on purpose'})
    assert r['1']['note'] == r['2']['note'] == 'swapped on purpose'

def test_unexplained_and_stale_known_notes_are_reported():
    res = P.check(board([('1', 'TXD'), ('2', 'GND'), ('5', '-5V')]), {'model': 'x', 'ports': {'J1': {'port': 't'}}, 'known': {'J1.2': 'stale'}}, {'t': DEF}, SRC)
    assert P.problems(res, {'J1.2': 'stale'}) == ['J1 pin 1: board net TXD, the pinout says FORWARD* (no note in pinouts.yaml)', 'J1.2: note in pinouts.yaml, but nothing there to explain']

def test_sources_are_resolved_and_checked():
    r = run([('1', 'UP1')])
    assert r['1']['src'] == ['hrm']
    with pytest.raises(P.PinoutError, match='unknown source'):
        P.check(board([]), {'model': 'x', 'ports': {'J1': {'port': 't'}}, 'known': {}}, {'t': {**DEF, 'src': ['nope']}}, SRC)

def test_definitions_load_and_every_pin_is_numbered_from_1():
    defs, src = P.load_defs(ROOT)
    assert {'game-db9', 'video-db23', 'serial-db25', 'parallel-db25', 'floppy-db23'} <= set(defs)
    for k, d in defs.items():
        assert sorted(d['pins']) == list(range(1, len(d['pins']) + 1)), k
        for n, p in d['pins'].items():
            assert 'signal' in p, (k, n)
            if p['signal'] is None: assert p.get('why'), (k, n)   # unconfirmed pins always say why

BUILT = os.path.join(ROOT, 'build', 'boards.json')

@pytest.mark.skipif(not os.path.exists(BUILT), reason='needs tools/convert.py')
def test_built_boards_have_no_unexplained_mismatch_and_no_stale_note():
    defs, src = P.load_defs(ROOT)
    for b in json.load(open(BUILT)):
        m = P.load_board(ROOT, b['id'])
        if not m: continue
        res = P.check(b, m, defs, src)
        assert P.problems(res, m.get('known', {})) == [], b['id']

@pytest.mark.skipif(not os.path.exists(BUILT), reason='needs tools/convert.py')
def test_the_a500p_game_ports_agree_pin_for_pin():
    defs, src = P.load_defs(ROOT)
    b = next(x for x in json.load(open(BUILT)) if x['id'] == 'a500p')
    res = P.check(b, P.load_board(ROOT, 'a500p'), defs, src)
    cn1 = next(p for p in res if p['ref'] == 'CN1')
    assert [p['status'] for p in cn1['pins']] == ['agree'] * 9
