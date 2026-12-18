import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
from preview import LONG, chains, hatched, make_preview, pack, pack_int, pick_trace, start_pad, unpack, unpack_lines


def pad(pin, x, y, net, w=100, h=100, layer=0):
    return [pin, x, y, w, h, 0, 0, layer, net]


def board(**kw):
    """A tiny board, 100 x 50 mm: U1 (three pads) and R1 (two), joined by tracks on _RESET and D0."""
    b = {'format': 1, 'id': 'tiny', 'nets': ['GND', '_RESET', 'D0', 'VCC'], 'power': [0, 3],
         'outline': [[0, 0, 10000, 0, 10000, 5000, 0, 5000, 0, 0]],
         'parts': [['U1', '', 0, [pad('1', 1000, 1000, 1), pad('2', 1000, 2000, 1), pad('3', 1000, 3000, 2)], []],
                   ['R1', '', 0, [pad('1', 8000, 1000, 1), pad('2', 8000, 3000, 2)], []]],
         'tracks': [[1, [1000, 1000, 4000, 1000, 25, 4000, 1000, 8000, 1000, 25, 8000, 1000, 4000, 1000, 25], [], [], []],
                    [2, [], [1000, 3000, 8000, 3000, 25], [], []]],
         'vias': [], 'polys': []}
    b.update(kw); return b


def test_packed_numbers_round_trip():
    ns = [0, -1, 1, 15, -16, 16, -17, 1000, -1000, 123456, -123456]
    out = []
    for n in ns: pack_int(n, out)
    assert unpack(''.join(out)) == ns
    assert ''.join(out).startswith('012UV')   # small steps are one character each


def test_lines_round_trip_and_sorted_starts():
    ls = [[(5, 9), (7, 9), (7, 3)], [(0, 0), (480, -2)], [(1, 1)]]
    back = unpack_lines(pack(ls))
    assert sorted(map(tuple, back)) == sorted(map(tuple, ls))


def test_chains_join_drop_repeats_and_straight_points():
    segs = [((0, 0), (5, 0)), ((5, 0), (9, 0)), ((9, 0), (5, 0)), ((9, 0), (9, 4)), ((3, 3), (3, 3))]
    assert chains(segs) == [[(0, 0), (9, 0), (9, 4)]] or chains(segs) == [[(9, 4), (9, 0), (0, 0)]]


def test_fitted_to_the_long_side_in_whole_pixels():
    p = make_preview(board())
    assert p['w'] == LONG and p['h'] == LONG // 2 and not p['turned']
    for side in ('top', 'bottom'):
        for w, s in p[side]:
            for line in unpack_lines(s):
                assert all(isinstance(v, int) and 0 <= x <= p['w'] and 0 <= y <= p['h'] for x, y in line for v in (x, y))
    top = [l for w, s in p['top'] for l in unpack_lines(s)]
    assert top == [[(48, 48), (384, 48)]]   # three segments, one of them repeated, are one line
    assert p['parts'] == 2 and p['nets'] == 4


def test_a_tall_board_is_turned_to_fill_the_box():
    b = board(outline=[[0, 0, 5000, 0, 5000, 10000, 0, 10000, 0, 0]])
    p = make_preview(b)
    assert p['turned'] and p['w'] == LONG and p['h'] == LONG // 2


def test_trace_rule_prefers_a_reset_over_a_bigger_signal():
    nets = ['GND', 'A0', '-RST', 'D0', '/RESET', 'KBRESET']
    per = {0: 90, 1: 30, 2: 4, 3: 12, 4: 7, 5: 9}
    assert pick_trace(nets, per, [0]) == 4            # /RESET has more pads than -RST; KBRESET is not a reset name
    assert pick_trace(nets, per, [0, 4]) == 2         # a power net never, even a reset
    assert pick_trace(['_RST', '~reset'], {0: 3, 1: 3}, []) == 0   # ties: the lower index; any case
    assert pick_trace(['RESET', 'D0'], {0: 2, 1: 30}, []) == 0     # the first net can be the one


def test_trace_rule_without_a_reset_takes_the_busiest_small_signal():
    nets = ['GND', 'A0', 'D0', 'CLK', 'N$1']
    per = {0: 300, 1: 41, 2: 12, 3: 40, 4: 1}
    assert pick_trace(nets, per, [0]) == 3            # 41 pads is over the limit; 40 is not
    assert pick_trace(['GND', 'N$1'], {0: 9, 1: 1}, [0]) is None   # nothing with two pads


def test_trace_starts_on_the_part_with_most_pins_and_says_pin_or_pad():
    p = make_preview(board())
    t = p['trace']
    assert (t['net'], t['ref'], t['pin'], t['word'], t['more']) == ('_RESET', 'U1', '1', 'pin', 2)
    assert t['start'] == [48, 48] and len(t['pads']) == 4
    first = t['route'][0]
    assert first[0] == 0 and first[1:3] == [48, 48]   # the route leads away from the start pad
    assert make_preview(board(pin_names='file-order'))['trace']['word'] == 'pad'
    assert start_pad(board()['parts'], 2) == ('U1', pad('3', 1000, 3000, 2))


def test_trace_starts_on_a_chip_before_a_connector_then_the_biggest_chip():
    conn = ['P1A', '', 0, [pad(str(i), 100 * i, 0, 7 if i == 53 else -1) for i in range(1, 87)], []]
    small = ['U9', '', 0, [pad('1', 0, 500, 7), pad('2', 0, 600, -1)], []]
    cpu = ['U1', '', 0, [pad(str(i), 50 * i, 900, 7 if i == 18 else -1) for i in range(1, 65)], []]
    assert start_pad([conn, small, cpu], 7)[0] == 'U1'   # a chip, not the connector; the 68000 before a small chip
    assert start_pad([conn], 7)[0] == 'P1A'               # no chip on the net: the connector will do


def test_hatched_fill_and_loose_lettering_are_left_out():
    grid = []
    for i in range(100): grid += [2000 + i * 50, 2000, 2000 + i * 50, 4000, 20]   # 100 upright lines
    for i in range(100): grid += [2000, 2000 + i * 20, 7000, 2000 + i * 20, 20]   # 100 level lines
    text = [9000, 4000, 9100, 4200, 15, 9100, 4200, 9200, 4000, 15]                # a letter, touching no pad
    b = board(tracks=board()['tracks'] + [[0, grid, [], [], []], [-1, text, [], [], []]])
    assert hatched(b) == {(0, 1, 20)}
    top = [l for w, s in make_preview(b)['top'] for l in unpack_lines(s)]
    assert top == [[(48, 48), (384, 48)]]


def test_previews_stay_small():
    """On the real boards, when they have been built: each preview well under 100 kB (most under 60)."""
    d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'web', 'public', 'data', 'preview')
    if not os.path.isdir(d): return
    sizes = {f: os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)}
    assert sizes and max(sizes.values()) < 100_000
    for f in sizes: json.load(open(os.path.join(d, f)))
