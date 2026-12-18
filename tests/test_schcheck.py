"""The schematic reader measured against the answer-key boards (tools/schcheck.py)."""
import json, os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import schcheck

def board(pins, power=()):
    """A toy board in the boards.json form: {ref: {pin: net name or None}} -> parts and nets."""
    nets, parts = [], []
    for ref, ps in pins.items():
        pads = []
        for num, net in ps.items():
            if net is not None and net not in nets: nets.append(net)
            pads.append([num, 0, 0, 10, 10, 0, 1, 2, nets.index(net) if net is not None else -1])
        parts.append([ref, '', 0, pads, []])
    return {'id': 'toy', 'nets': nets, 'parts': parts, 'power_nets': list(power)}

def sheet(pins):
    return {ref: {num: [name, 0, 0.0, 0.0] for num, name in ps.items()} for ref, ps in pins.items()}

TOY = board({'U1': {'1': 'A', '2': 'B', '3': '_C', '4': 'D'}})
TOY_SHEET = sheet({'U1': {'1': 'A', '2': 'B', '3': '~C', '4': 'E'}})
WHY = 'page 3 at (120, 340): the remake moved D to pin 4 (amiga2000.kicad_pcb at commit 6942ca4)'

def test_measure_counts_agreement():
    m = schcheck.measure(TOY, TOY_SHEET, {})
    assert (m['named'], m['pins'], m['agree']) == (4, 4, 3)
    assert m['mismatch'] == [['U1', '4', 'E', 'D']]
    assert m['rate'] == 0.75

def test_a_known_difference_does_not_count_against():
    m = schcheck.measure(TOY, TOY_SHEET, {'U1.4': WHY})
    assert m['rate'] == 1.0
    assert m['mismatch'] == [['U1', '4', 'E', 'D']]   # still listed, explained

def test_a_known_entry_without_a_source_fails():
    for why in ('the board differs', 'page 3 at (120, 340): the board differs', 'see amiga2000.kicad_pcb'):
        with pytest.raises(ValueError, match='U1.4'):
            schcheck.measure(TOY, TOY_SHEET, {'U1.4': why})

def test_a_known_entry_with_nothing_to_explain_fails():
    with pytest.raises(ValueError, match='U1.1'):
        schcheck.measure(TOY, TOY_SHEET, {'U1.1': WHY})

def test_pins_the_sheet_does_not_name_are_not_counted():
    m = schcheck.measure(TOY, sheet({'U1': {'1': 'A', '2': '', '3': 'X'}, 'U9': {'1': 'A'}}), {})
    assert (m['named'], m['pins'], m['agree']) == (2, 4, 1)   # U1.2 unread; U9 is not on the board
    assert m['mismatch'] == [['U1', '3', 'X', '_C']]
    assert m['rate'] == 0.5

def test_ground_and_power_names_by_power_nets():
    b = board({'C1': {'1': 'GND', '2': '+5V_USER'}, 'C2': {'1': 'GND_AUDIO', '2': '/power/+12V'}},
              power=['GND', '+5V_USER', 'GND_AUDIO', '+12V'])
    m = schcheck.measure(b, sheet({'C1': {'1': 'GROUND', '2': '+5VUSER'}, 'C2': {'1': 'GND', '2': '+12V'}}), {})
    # GROUND is GND, +5VUSER is the board's +5V_USER; GND_AUDIO is another ground, not GND
    assert m['agree'] == 3 and m['mismatch'] == [['C2', '1', 'GND', 'GND_AUDIO']]

def test_a_net_the_board_leaves_unnamed_agrees_only_one_to_one():
    b = board({'U1': {'1': 'Net-(U1-Pad1)', '2': 'N$12', '3': 'N$12', '4': 'Net-(U1-Pad4)'},
               'U2': {'1': 'Net-(U1-Pad1)', '2': 'X', '3': 'Net-(U1-Pad4)'}})
    m = schcheck.measure(b, sheet({'U1': {'1': 'A', '2': 'B', '3': 'C', '4': 'D'}, 'U2': {'1': 'A', '2': 'X', '3': 'X'}}), {})
    # U1.1 and U2.1: sheet net A is board net Net-(U1-Pad1), one to one. U1.2 and U1.3: one board net, two sheet names.
    # U1.4: sheet D is on the board's unnamed net, but so is U2.3, which the sheet names X, a name the board gives
    # another net; U2.3 is itself a mismatch.
    assert m['agree'] == 3
    assert sorted(m['mismatch']) == [['U1', '2', 'B', 'N$12'], ['U1', '3', 'C', 'N$12'],
                                      ['U1', '4', 'D', 'Net-(U1-Pad4)'], ['U2', '3', 'X', 'Net-(U1-Pad4)']]

def test_a_sheet_name_the_board_gives_another_net_does_not_agree_with_an_unnamed_one():
    b = board({'R1': {'1': 'Net-(R1-Pad1)', '2': 'GND'}, 'U1': {'1': 'RAW'}})
    m = schcheck.measure(b, sheet({'R1': {'1': 'RAW'}}), {})
    assert m['mismatch'] == [['R1', '1', 'RAW', 'Net-(R1-Pad1)']]

def test_nc_agrees_with_a_pin_on_no_net():
    b = board({'U1': {'1': None, '2': 'Net-(U1-Pad2)', '3': 'A'}, 'U2': {'1': 'A'}})
    m = schcheck.measure(b, sheet({'U1': {'1': 'NC', '2': 'NC', '3': 'NC'}}), {})
    assert m['agree'] == 2 and m['mismatch'] == [['U1', '3', 'NC', 'A']]   # a net on one pad only is not connected

SETS = {'a2000': 'A2000_R6', 'a4000': 'A4000_Rb'}

@pytest.mark.skipif(not all(schcheck.pdf_path(s) for s in SETS.values())
                    or not os.path.exists(os.path.join(ROOT, 'build', 'boards.json')),
                    reason='needs the answer-key PDFs (tools/fetch_schematics.py) and build/boards.json')
def test_sheet_bar_matches_a_fresh_measure():
    with open(os.path.join(ROOT, 'sheet_bar.json'), encoding='utf8') as f: committed = json.load(f)
    assert schcheck.bar(schcheck.run(write=False)) == committed
