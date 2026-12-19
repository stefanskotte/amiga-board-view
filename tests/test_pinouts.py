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

# The board's own schematic: each port's pin names as its sheet prints them, compared with the board's nets.

def runs(pads, sheet, disputed=(), known=None):
    b = board(pads); b['disputed'] = [list(d) for d in disputed]
    r = P.check(b, {'model': 'x', 'ports': {'J1': {'port': 't', 'sheet': {'page': 8, 'pins': sheet}}}, 'known': known or {}}, {'t': DEF}, SRC)
    return r[0], {p['n']: p for p in r[0]['pins']}

def test_each_pin_carries_the_name_its_own_sheet_gives_it():
    port, r = runs([('1', 'UP1'), ('2', 'GND')], {1: '_FWD', 3: 'sCD'})
    assert r['1']['sheet'] == '_FWD' and r['3']['sheet'] == 'sCD' and r['2']['sheet'] is None
    assert port['sheet'] == {'page': 8}

def test_a_board_net_named_as_the_sheet_names_the_pin_agrees():
    _, r = runs([('1', 'JOYUP')], {1: 'JOYUP'})
    assert r['1']['status'] == 'agree'
    _, r = runs([('1', 'JOYUP')], {1: 'OTHER'})
    assert r['1']['status'] == 'differ'

def test_ground_is_gnd():
    assert run([('2', 'GROUND')])['2']['status'] == 'agree'
    assert P.matches('/x/GROUND', 'GND', 'GND')

def test_a_pin_whose_netlist_and_copper_disagree_is_disputed_not_open():
    _, r = runs([('2', None)], {}, disputed=[('J1', '2', 'GROUND', -1, [])])
    assert r['2']['status'] == 'disputed' and r['2']['net'] is None
    _, r = runs([('3', None)], {}, disputed=[('J1', '3', 'RI', -1, [])])
    assert r['3']['status'] == 'disputed'   # an NC pin the netlist puts on a net is no 'not connected' either

def test_the_export_has_the_sheet_name_as_the_ninth_field():
    port, _ = runs([('1', 'UP1')], {1: '_FWD'})
    e = P.export([port], SRC)
    assert e['ports'][0]['sheet'] == {'page': 8} and e['ports'][0]['pins'][0][8] == '_FWD'

def test_sheet_name_pairs_are_read_from_a_page_text_layer():
    # words as pdftotext -bbox gives them: (x0, y0, x1, y1, text); a pin number and its name on one line, side by side
    words = [(900, 150, 918, 161, 'CN7'), (944, 170.8, 948, 174.9, '1'), (920.8, 170.6, 942, 175, '_STROBE'),
             (948.5, 175.4, 952.6, 179.5, '14'), (958.5, 175.4, 970, 179.8, '_AUTO'), (944.2, 180.3, 948, 184.4, '2'), (932.2, 180.1, 940, 184.5, 'D0'),
             (901.9, 171.7, 903.6, 175, '2'), (1500, 170.8, 1504, 174.9, '1'), (1505, 170.6, 1520, 175, 'FAR')]
    got = P.sheet_pairs(words, 'CN7', 25)
    assert got[1] == {'_STROBE'} and got[14] == {'_AUTO'} and 'D0' in got[2] and 'FAR' not in got.get(1, set())
    assert '_STROBE' in got[2]   # the filter's pin 2 beside it reads too: the test only confirms names read by eye

BOARDS = sorted(os.path.basename(os.path.dirname(f)) for f in __import__('glob').glob(os.path.join(ROOT, 'boards', '*', 'pinouts.yaml')))

@pytest.mark.parametrize('bid', BOARDS)
def test_every_sheet_name_is_on_the_cited_page_beside_its_pin_number(bid):
    """Each board's sheet names, read again from its own schematic PDF (skipped where the PDF is not here)."""
    m = P.load_board(ROOT, bid)
    pdf = P.sheet_pdf(ROOT, bid)
    if not any('sheet' in u for u in m['ports'].values()): pytest.skip('no sheet names')
    if not pdf or not os.path.exists(pdf): pytest.skip('schematic PDF not here')
    defs, _ = P.load_defs(ROOT)
    for ref, use in m['ports'].items():
        if 'sheet' not in use: continue
        got = P.sheet_pairs(P.page_words(pdf, use['sheet']['page']), ref, max(defs[use['port']]['pins']))
        for n, name in use['sheet']['pins'].items():
            assert name in got.get(int(n), set()), f'{bid} {ref} pin {n}: {name} not beside pin {n} on page {use["sheet"]["page"]} (read {sorted(got.get(int(n), []))})'

@pytest.mark.skipif(not os.path.exists(BUILT), reason='needs tools/convert.py')
@pytest.mark.parametrize('bid', BOARDS)
def test_every_port_pin_agrees_with_its_sheet_or_says_why(bid):
    """Per board: a pin agrees (its board net is the sheet's or the pinout's name), is not connected on both, is unknown
    (no name to compare: unconfirmed, a net with no name, or netlist and copper disagree), or has a note saying why."""
    defs, src = P.load_defs(ROOT)
    b = next(x for x in json.load(open(BUILT)) if x['id'] == bid)
    m = P.load_board(ROOT, bid)
    for r in P.check(b, m, defs, src):
        assert r['checked'] or r.get('sheet'), f'{bid} {r["ref"]}: not checked against a schematic'
        for p in r['pins']:
            assert p['status'] in ('agree', 'nc', 'unknown', 'noname', 'disputed') or p['note'], (bid, r['ref'], p)
            if p['status'] == 'differ' and p['signal'] != 'NC' and p['sheet'] and P.matches(p['net'], '=' + p['sheet'], p['signal']):
                raise AssertionError((bid, r['ref'], p['n'], 'agrees with the sheet but marked differ'))

def test_a_board_wide_alias_compares_a_net_as_another_name_and_says_why_once_per_port():
    why = 'The data names the ground net VIDEO.'
    r = P.check(board([('2', 'VIDEO'), ('1', 'VIDEO')]), {'model': 'x', 'ports': {'J1': {'port': 't'}}, 'aliases': {'VIDEO': {'is': 'GND', 'why': why}}}, {'t': DEF}, SRC)[0]
    pins = {p['n']: p for p in r['pins']}
    assert pins['2']['status'] == 'agree' and pins['1']['status'] == 'differ'   # an alias is only ever the name it stands for
    assert r['note'].endswith(why)
    r = P.check(board([('2', 'GND')]), {'model': 'x', 'ports': {'J1': {'port': 't'}}, 'aliases': {'VIDEO': {'is': 'GND', 'why': why}}}, {'t': DEF}, SRC)[0]
    assert why not in (r['note'] or '')   # said only where it is used
