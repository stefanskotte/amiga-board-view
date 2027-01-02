"""tools/board_checks.py: places where a board from Chris's data looks wrong in itself."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools')); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import amigapcb_board, board_checks
from test_amigapcb import board, flash, trace, META

def rows(tmp_path, parts, wires, pads=None, **kw):
    at = [v[:2] for _, ps in parts.values() for v in ps.values()] if pads is None else pads
    probe = {}
    d = amigapcb_board.convert(board(tmp_path, parts, wires, [flash(*p) for p in at], **kw), META, probe=probe)
    return board_checks.find(probe, d)

GOOD = {'U1': ('TOP', {'1': (1, 1, 'A'), '2': (1, 2, 'B')}), 'U2': ('TOP', {'1': (2, 1, 'A'), '2': (2, 2, 'B')}),
        'U3': ('TOP', {'1': (3, 1, 'A'), '2': (3, 2, 'B')})}
ROWS = [trace((1, 1), (2, 1)), trace((2, 1), (3, 1)), trace((1, 2), (2, 2)), trace((2, 2), (3, 2))]

def test_a_board_that_agrees_with_itself_has_nothing(tmp_path):
    assert rows(tmp_path, GOOD, ROWS) == []

def direct(pins, groups, pads):
    """A probe written out: pins as the reader holds them, groups of pin indexes each on one piece of copper."""
    of = {i: g for g, ms in enumerate(groups) for i in ms}
    return dict(pins=pins, members={g: list(ms) for g, ms in enumerate(groups)}, root=lambda k: of.get(k[1]),
                pads_at={n: amigapcb_board._Grid([(x, y, 0) for x, y in pads]) for n in ('TOP', 'BOT')})
NONE = dict(nets=[], parts=[])

def test_a_pin_on_no_pad():
    pins = [('U1', '1', 0, 0, False, 0, 'A'), ('U2', '1', 1, 0, False, 0, 'A'), ('U3', '1', 2, 0, False, 0, 'A')]
    r = board_checks.find(direct(pins, [[0, 1, 2]], [(0, 0), (1, 0)]), NONE, {})
    assert r == [('pad', 'U3.1', 'A', "the copper there joins 2 pins {'A': 2}")]

def test_a_part_with_eight_pins_off_pads_is_one_line_and_a_nameless_mark_none():
    pins = [('P1', str(k), k, 0, False, 0, 'A') for k in range(1, 9)] + [('F1', '1', 0, 5, False, 0, ''), ('F2', '1', 1, 5, False, 0, 'A')]
    r = board_checks.find(direct(pins, [range(8)], []), NONE, {})
    assert r == [('pad', 'P1', '-', '8 of its 8 pins'), ('pad', 'F2.1', 'A', 'no copper there')]   # F1: a mark

def test_a_two_pin_part_with_both_pins_on_one_net(tmp_path):
    parts = dict(GOOD, R1=('TOP', {'1': (1, 3, ''), '2': (3, 3, '')}))   # one track from pin to pin
    assert rows(tmp_path, parts, ROWS + [trace((1, 3), (3, 3))]) == [('shorted', 'R1', 'Net-(R1-1)', 'pins 1 and 2')]

def test_exchanged_names_the_reader_left_alone_are_listed(tmp_path):
    # C1 pins 2 and 3 are both named A, each on a copper of B's, pin 1 named B on A's: the reader cannot tell the pair
    more = dict(W1=('TOP', {'1': (1, 3, 'B')}), W2=('TOP', {'1': (2, 3, 'B')}))
    parts = dict(GOOD, C1=('TOP', {'1': (4, 1, 'B'), '2': (4, 2, 'A'), '3': (4, 3, 'A')}), **more)
    wires = ROWS + [trace((3, 1), (4, 1)), trace((3, 2), (4, 2)), trace((1, 3), (2, 3)), trace((2, 3), (4, 3))]
    r = rows(tmp_path, parts, wires)
    assert [(c, w, n) for c, w, n, _ in r] == [('swapped', 'C1.1 / C1.2', 'B / A'), ('swapped', 'C1.1 / C1.3', 'B / A')]
    parts = dict(GOOD, C1=('TOP', {'1': (4, 1, 'B'), '2': (4, 2, 'A')}))   # one pair: the reader puts it right itself
    assert rows(tmp_path / 'b', parts, ROWS + [trace((3, 1), (4, 1)), trace((3, 2), (4, 2))]) == []

def test_a_named_pin_with_none_of_its_name_on_its_copper(tmp_path):
    parts = dict(GOOD, R1=('TOP', {'1': (4, 1, 'B'), '2': (4, 3, '')}))   # R1.1 is named B, on A's copper
    r = rows(tmp_path, parts, ROWS + [trace((3, 1), (4, 1))])
    assert [(c, w, n) for c, w, n, _ in r] == [('alone', 'R1.1', 'B')] and "{'A': 3}" in r[0][3]

def test_a_name_with_fewer_than_three_pins_is_not_judged(tmp_path):
    parts = dict(GOOD, R1=('TOP', {'1': (4, 1, 'X'), '2': (4, 3, 'X')}))   # X has two pins: too few to say where it is
    assert rows(tmp_path, parts, ROWS + [trace((3, 1), (4, 1))]) == []

def test_a_supply_pin_whose_copper_reaches_its_plane_is_not_alone():
    pins = [('U1', '1', 0, 0, True, 0, 'GND'), ('C1', '1', 1, 0, True, 0, ''), ('U2', '1', 5, 0, True, 0, 'GND'),
            ('U3', '1', 6, 0, True, 0, 'GND'), ('U3', '2', 7, 0, True, 0, 'X')]
    probe = direct(pins, [[0, 1], [2], [3], [4]], [p[2:4] for p in pins])
    assert [r[:3] for r in board_checks.find(probe, NONE, {})] == [('alone', 'U1.1', 'GND')]
    assert board_checks.find(probe, NONE, {0: {'GND'}}) == []   # a hole on that copper lies in the GND plane

def test_a_jumper_or_a_bead_on_one_net_is_a_link_and_goes_last(tmp_path):
    two = lambda y: {'1': (1, y, ''), '2': (3, y, '')}
    parts = dict(GOOD, JP1=('TOP', two(3)), FB402A=('TOP', two(4)), XJP1=('TOP', two(5)), J703=('TOP', two(6)), R1=('TOP', two(7)),
                 JACK=('TOP', two(8)))   # JACK: a name that only starts like a jumper's
    r = rows(tmp_path, parts, ROWS + [trace((1, y), (3, y)) for y in range(3, 9)])
    assert [(c, w) for c, w, _, _ in r] == [('shorted', 'R1'), ('shorted', 'JACK'), ('link', 'JP1'), ('link', 'FB402A'),
                                            ('link', 'XJP1'), ('link', 'J703')]

def test_a_lead_the_part_does_not_have():
    # U1: pins 1 and 2 on pads, pin 3 with no pad, name or copper. R1: both pins off their pads, so the part is what is wrong
    pins = [('U1', '1', 0, 0, False, 0, 'A'), ('U1', '2', 1, 0, False, 0, 'A'), ('U1', '3', 2, 0, False, 0, ''),
            ('R1', '1', 0, 5, False, 0, ''), ('R1', '2', 1, 5, False, 0, ''),
            ('U2', '1', 0, 9, False, 0, 'A'), ('U2', '2', 1, 9, False, 0, 'A'), ('U2', '3', 2, 9, False, 0, 'B'), ('U2', '4', 3, 9, False, 0, '')]
    r = board_checks.find(direct(pins, [[0, 1, 5, 6]], [(0, 0), (1, 0), (0, 9), (1, 9)]), NONE, {})
    assert r == [('pad', 'R1.1', '-', 'no copper there'), ('pad', 'R1.2', '-', 'no copper there'),
                 ('pad', 'U2.3', 'B', 'no copper there'), ('pad', 'U2.4', '-', 'no copper there'),   # U2.3 is named: both stay
                 ('nolead', 'U1.3', '-', '2 of its 3 pins lie on pads')]
