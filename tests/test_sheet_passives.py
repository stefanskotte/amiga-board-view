"""Resistor and capacitor values read from the schematics (tools/sheet_passives.py) and set at the build (part_values.py)."""
import json, os, sys, pytest, yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(R, 'tools'))
import part_values as pv, sheet_passives as sp
from part_values import PartValuesError

@pytest.mark.parametrize('text, value', [('4.7K', 4700), ('4K7', 4700), ('47', 47), ('47 ohm', 47), ('Resistor, Chip, 1/8W, 5%, 1.0K Ohm (1206)', 1000), ('1MOhm', 1e6),
    ('.22uF', .22e-6), ('0.1UF', 1e-7), ('330n', 330e-9), ('1000u', 1e-3), ('22uF-NP', 22e-6), ("Capacitor, SM, Elec. Alum. 47uF 16V 'D'", 47e-6), ('XX4256', None), ('', None)])
def test_amounts(text, value):
    got = pv.amount(text); assert got is None if value is None else got == pytest.approx(value)

def test_a_single_digit_is_never_a_value():   # a pin number as often as ohms
    assert not sp.is_value('1', False) and sp.is_value('10', False) and sp.is_value('0.22uF', True) and not sp.is_value('10', True)

BOX = [(0, 0, 8, 20)]
def word(t, x, y=0): return [t, x, y, x + 10, y + 5]
def test_the_nearest_word_is_taken_only_when_no_other_is_about_as_near():
    any_ = lambda i, j: True
    assert sp.settle(BOX, [word('a', 9), word('b', 20)], any_, 5, 3) == {0: 0}
    assert sp.settle(BOX, [word('a', 9), word('b', 11)], any_, 5, 3) == {}      # C239: 0.01uF and 100uF beside it
    assert sp.settle(BOX, [word('a', 14)], any_, 5, 3) == {}                    # too far
    assert sp.settle(BOX + [(20, 0, 28, 20)], [word('a', 9)], any_, 5, 3) == {}  # between two symbols

def pad(n, net): return [n, 0, 0, 10, 10, 0, 0, 0, net]
BOARD = {'nets': ['CLK', 'GND', 'N$1'], 'parts': [['R1', '', 0, [pad('1', 0), pad('2', 2)]], ['U1', 'x', 0, [pad('4', 2), pad('5', 1)]], ['R2', '10K', 0, [pad('1', 0), pad('2', 1)]]]}
def end(names=(), pins=(), parts=()): return {'names': {pv.key(n) for n in names}, 'pins': set(pins), 'parts': set(parts)}
def found(a, b, value='47', ref='R1'): return {'ref': ref, 'value': value, 'page': 3, 'ends': [a, b]}
def test_both_ends_must_connect_as_on_the_board():
    good = found(end(['CLK']), end(pins=[('U1', '4')]))
    assert sp.match([good], BOARD, {})[0] == {'R1': ['47', 3]}
    assert sp.match([found(good['ends'][1], good['ends'][0])], BOARD, {})[0] == {'R1': ['47', 3]}   # drawn the other way round
    assert sp.match([found(end(['CLK']), end())], BOARD, {})[0] == {}                                # one end not known
    assert sp.match([found(end(['CLK']), end(pins=[('U1', '5')]))], BOARD, {})[0] == {}              # the board has that pin elsewhere
    assert sp.match([found(end(['CLK']), end(['N$1'], pins=[('U1', '5')]))], BOARD, {})[0] == {}
def test_two_drawn_with_different_values_give_none_and_a_value_of_the_source_stays():
    a, b = end(['CLK']), end(pins=[('U1', '4')])
    assert sp.match([found(a, b), found(a, b, '470')], BOARD, {})[0] == {}
    assert sp.match([found(end(['CLK']), end(['GND']), '1K', 'R2')], BOARD, {})[0] == {}

MAN = {'id': 'x', 'schematic': {'set': 'S'}}
def put(y, words=({'words': [word('R1', 0), word('47', 0)]},), boards=None): return pv.passives(y, BOARD, MAN, boards or {}, list(words), {'sheet': 'Sheets', 'o': 'Other'})
def test_the_build_checks_every_line():
    assert put({'R1': ['47 ohm', 1]}) == [('R1', '47 ohm', 'Sheets, page 1: R1 drawn as 47 ohm', 'Checked against the schematic: both ends of the part drawn there connect as on this board.')]
    for y, why in (({'R9': ['47 ohm', 1]}, 'not a part'), ({'R2': ['47 ohm', 1]}, 'already has a value'), ({'R1': ['48 ohm', 1]}, 'not both on page'), ({'R1': ['47 ohm', 2]}, 'not both on page'), ({'R1': ['47', 'o']}, 'another value')):
        with pytest.raises(PartValuesError, match=why): put(y)
    o = {'o': {'parts': [['R1', '47Ohm']]}}
    assert put({'R1': ['47 ohm', 1, 'o']}, boards=o)[0][3].endswith('Other has the same value.')
    with pytest.raises(PartValuesError, match='another value'): put({'R1': ['47 ohm', 1, 'o']}, boards={'o': {'parts': [['R1', '10']]}})

@pytest.mark.parametrize('bid', ['cd32-r41', 'a500-r8a'])
def test_the_files_are_what_the_tool_reads(bid):
    import manifest
    man = next(m for m in manifest.load_boards(R) if m['id'] == bid)
    if not os.path.exists(f"{R}/sources/schematics/{man['schematic']['set']}.pdf"): pytest.skip('no schematics here')
    boards = {b['id']: b for b in json.load(open(f'{R}/build/boards.json', encoding='utf8'))}
    assert sp.values_for(bid, boards, man)[0] == yaml.safe_load(open(f'{R}/boards/{bid}/passives.yaml', encoding='utf8'))
