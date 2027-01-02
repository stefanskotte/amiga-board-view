"""A board from Chris's Amiga PCB Explorer data: pins and netlist from parts.json, connections from the copper artwork."""
import json, os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import amigapcb_board

def px(x, y): return 200 * x - 100, 1000 - 200 * y   # pin inches -> layer pixels in this fixture: a shift of (-12.7, -127) mm
def flash(x, y, kind='pad'): X, Y = px(x, y); return {'ap_w': 10, 'ap_h': 10, 'ftype': kind, 'x': X, 'y': Y}
def trace(a, b, w=2):
    (ax, ay), (bx, by) = px(*a), px(*b)
    return {'ap_w': w, 'ap_h': 0, 'start': {'x': ax, 'y': ay}, 'points': [{'x': bx, 'y': by}]}
def wrap(d): return {'code': 'OK', 'message': '', 'data': d}

def board(tmp_path, parts, top_paths, top_flashes, holes=(), silk=(), bot_paths=(), extra=None):
    """Write a board folder; parts: {ref: (layer, {pin: (x, y, netname[, node])})} with x, y in inches."""
    d = tmp_path / 'b'; (d / 'layers').mkdir(parents=True)
    comp = {r: {'comp': r, 'layer': L, 'pins': {n: {'pin': n, 'netname': v[2], 'x': str(v[0]), 'y': str(v[1]), **({'node': v[3]} if len(v) > 3 else {})}
                                                for n, v in ps.items()}} for r, (L, ps) in parts.items()}
    (d / 'parts.json').write_text(json.dumps(wrap({'comp': comp})))
    (d / 'pcb-info.json').write_text(json.dumps(wrap({'layers': [{'layer': n} for n in ('TOP', 'BOT', 'DRL') + (('SST',) if silk else ())]})))
    if silk: (d / 'layers' / 'SST.json').write_text(json.dumps(wrap({'layer': {'name': 'SST', 'paths': list(silk), 'flashes': []}})))
    (d / 'layers' / 'TOP.json').write_text(json.dumps(wrap({'layer': {'name': 'TOP', 'paths': top_paths, 'flashes': top_flashes}})))
    (d / 'layers' / 'BOT.json').write_text(json.dumps(wrap({'layer': {'name': 'BOT', 'paths': list(bot_paths), 'flashes': [flash(*h, 'via') for h in holes]}})))
    for name, layer in (extra or {}).items():   # more layers, such as the VCC and GND planes: {name: {paths, flashes}}
        (d / 'layers' / f'{name}.json').write_text(json.dumps(wrap({'layer': {'name': name, **layer}})))
    if extra:
        (d / 'pcb-info.json').write_text(json.dumps(wrap({'layers': [{'layer': n} for n in ('TOP', 'BOT', 'DRL', *extra)]})))
    (d / 'layers' / 'DRL.json').write_text(json.dumps(wrap({'layer': {'name': 'DRL', 'paths': [], 'flashes': [
        {'ap_w': 6, 'ap_h': 6, 'ftype': 'hole', 'x': px(*h)[0], 'y': px(*h)[1]} for h in holes]}})))
    return str(d / 'parts.json')

META = dict(id='t', name='T', kind='', src='', lic='')
PARTS = {'U1': ('TOP', {'1': (1, 1, 'A'), '2': (1, 2, 'B')}),
         'U2': ('TOP', {'1': (2, 1, 'A'), '2': (2, 2, 'B')}),
         'R1': ('TOP', {'1': (3, 1, ''), '2': (3, 2, 'C')})}
PINS = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 2)]
WIRES = [trace((1, 1), (2, 1)), trace((2, 1), (3, 1)), trace((1, 2), (2, 2)), trace((2, 2), (3, 2))]

def nets(d):
    return {(p[0], a[0]): (d['nets'][a[8]] if a[8] >= 0 else None) for p in d['parts'] for a in p[3]}

def test_pins_line_up_with_the_copper_wherever_the_layers_start(tmp_path):
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS]), META)
    u1 = next(p for p in d['parts'] if p[0] == 'U1')
    assert u1[3][0][1:3] == [round((25.4 - 12.7) * 100), round(-(25.4 - 127) * 100)]   # 0.01 mm, y down

def test_names_come_from_the_netlist_where_the_copper_agrees(tmp_path):
    n = nets(amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS]), META))
    assert n['U1', '1'] == n['U2', '1'] == 'A' and n['U1', '2'] == n['U2', '2'] == 'B'

def test_a_pin_the_copper_contradicts_is_unknown_not_guessed(tmp_path):
    # R1 pin 2 is named C, but its copper joins two pins named B: it is shown as unknown, and the track keeps B.
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS]), META)
    assert nets(d)['R1', '2'] is None
    assert {d['nets'][t[0]] for t in d['tracks'] if t[0] >= 0} == {'A', 'B'}

def test_an_unnamed_pin_takes_the_one_name_its_copper_carries(tmp_path):
    assert nets(amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS]), META))['R1', '1'] == 'A'

def test_two_names_with_no_majority_leave_the_copper_without_a_net(tmp_path):
    parts = {'U1': ('TOP', {'1': (1, 1, 'A')}), 'U2': ('TOP', {'1': (2, 1, 'B')}), 'U3': ('TOP', {'1': (3, 1, 'C')})}
    d = amigapcb_board.convert(board(tmp_path, parts, WIRES[:2], [flash(x, 1) for x in (1, 2, 3)]), META)
    assert set(nets(d).values()) == {None} and all(t[0] == -1 for t in d['tracks'])

def test_a_pin_alone_on_its_copper_keeps_its_name(tmp_path):
    # GND pins reach the inner planes, which are not traced: their netlist name stands.
    parts = {'U1': ('TOP', {'1': (1, 1, 'GND'), '2': (1, 2, 'X')}), 'U2': ('TOP', {'1': (2, 1, 'GND'), '2': (2, 2, 'X')})}
    d = amigapcb_board.convert(board(tmp_path, parts, [WIRES[2]], [flash(*p) for p in PINS[:4]]), META)
    assert nets(d)['U1', '1'] == nets(d)['U2', '1'] == 'GND'

def test_without_a_netlist_the_copper_names_the_nets(tmp_path):
    parts = {r: (L, {n: (x, y, '') for n, (x, y, _) in ps.items()}) for r, (L, ps) in PARTS.items()}
    d = amigapcb_board.convert(board(tmp_path, parts, WIRES, [flash(*p) for p in PINS]), META)
    assert d['copper_only'] and sorted(set(nets(d).values())) == ['Net-(U1-1)', 'Net-(U1-2)']

def test_a_plated_hole_joins_top_and_bottom(tmp_path):
    parts = {'U1': ('TOP', {'1': (1, 1, 'A')}), 'U2': ('BOT', {'1': (3, 1, 'A')})}
    p = board(tmp_path, parts, [trace((1, 1), (2, 1))], [flash(1, 1), flash(2, 1, 'via')], holes=[(2, 1)])
    bot = os.path.join(os.path.dirname(p), 'layers', 'BOT.json')   # the bottom: the hole's pad, a trace on to U2's pad
    js = json.load(open(bot)); js['data']['layer']['paths'] = [trace((2, 1), (3, 1))]; js['data']['layer']['flashes'] += [flash(3, 1)]
    json.dump(js, open(bot, 'w'))
    d = amigapcb_board.convert(p, META)
    assert d['vias'] and d['nets'][d['vias'][0][3]] == 'A'

def test_parts_that_do_not_line_up_stop_the_build(tmp_path):
    flashes = [flash(x + 0.37, y + 0.53) for x, y in PINS[:2]] + [flash(5, 5)]   # most pins nowhere near a pad
    with pytest.raises(amigapcb_board.BoardError, match='do not line up'):
        amigapcb_board.convert(board(tmp_path, PARTS, [], flashes), META)

def test_a_pin_placed_off_the_board_is_left_out(tmp_path):
    parts = dict(PARTS); parts['U3'] = ('TOP', {'1': (2, 2, 'B'), '2': (90, 2, 'B')})   # pin 2 is 2 m away: a slip
    d = amigapcb_board.convert(board(tmp_path, parts, WIRES, [flash(*p) for p in PINS]), META)
    u3 = next(p for p in d['parts'] if p[0] == 'U3')
    assert [a[0] for a in u3[3]] == ['1'] and d['outline'][0][2] < 10000   # the edge stays round the board (0.01 mm)

def test_registration_marks_do_not_widen_the_edge(tmp_path):
    marks = [flash(-5, -5), flash(30, 20)]   # alone at the film's corners
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS] + marks), META)
    xs = d['outline'][0][0::2]
    assert min(xs) > 0 and max(xs) < 10000

def test_a_group_of_stray_flashes_far_off_the_board_does_not_widen_the_edge(tmp_path):
    # Chris's CD32 data: a cluster of flashes some 150 mm beyond the board drew a frame far round it (Stefan's bug)
    vias = [flash(1 + i / 10, 1 + j / 10, 'via') for i in range(21) for j in range(11)]   # a board dense with flashes
    stray = [flash(8 + i / 50, 1.5) for i in range(3)]                                    # a small group about 125 mm away
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS] + vias + stray), META)
    assert max(d['outline'][0][0::2]) < 10000

def test_film_targets_close_to_the_board_do_not_widen_the_edge(tmp_path):
    # Chris's boards: a round target at each film corner some 14 mm from the board, drawn on both sides
    marks = [flash(0.45, 0.4), flash(0.45, 0.4), flash(0.45, 3.6)]
    vias = [flash(1 + i / 10, 1 + j / 10, 'via') for i in range(21) for j in range(11)]   # a board dense with flashes
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS] + vias + marks), META)
    xs, ys = d['outline'][0][0::2], d['outline'][0][1::2]
    assert min(xs) > 1270 - 300 and max(ys) - min(ys) < 3 * 2540   # the pins start at 12.7 mm in this fixture

def test_pins_on_one_unnamed_netlist_node_are_connected_without_copper(tmp_path):
    # CD32 U30 pin 12: the netlist puts it on node 420 with other pins but gives the node no name, and the copper
    # does not reach (or was not traced). The netlist's node is a connection, so the pins share a generated name.
    parts = {'U1': ('TOP', {'1': (1, 1, '', '420'), '2': (1, 2, 'B', '7')}), 'U2': ('TOP', {'1': (2, 1, '', '420'), '2': (2, 2, 'B', '7')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [WIRES[2]], [flash(*p) for p in PINS[:4]]), META))
    assert n['U1', '1'] == n['U2', '1'] == 'Net-(U1-1)' and n['U1', '2'] == 'B'

def test_node_zero_is_no_connection(tmp_path):
    parts = {'U1': ('TOP', {'1': (1, 1, '', '0'), '2': (1, 2, 'B', '7')}), 'U2': ('TOP', {'1': (2, 1, '', '0'), '2': (2, 2, 'B', '7')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [WIRES[2]], [flash(*p) for p in PINS[:4]]), META))
    assert n['U1', '1'] is None and n['U2', '1'] is None

def test_an_unnamed_node_never_takes_a_net_from_pins_the_netlist_and_copper_agree_on(tmp_path):
    # A1200 Rev 2B: VIDEO pins agree in netlist and copper; an unnamed node the copper also joins there must not
    # make them unknown. The node's pins only ever gain a connection, and only where nothing contradicts it.
    parts = {'U1': ('TOP', {'1': (1, 1, 'V', '1')}), 'U2': ('TOP', {'1': (1.2, 1, 'V', '1')}),
             'U3': ('TOP', {'1': (1.4, 1, '', '5')}), 'U4': ('TOP', {'1': (1.6, 1, '', '5')})}
    w = [trace((1, 1), (1.2, 1)), trace((1.2, 1), (1.4, 1)), trace((1.4, 1), (1.6, 1))]
    n = nets(amigapcb_board.convert(board(tmp_path, parts, w, [flash(x, 1) for x in (1, 1.2, 1.4, 1.6)]), META))
    assert n['U1', '1'] == n['U2', '1'] == 'V'

def test_unknown_pins_of_a_node_join_the_one_net_its_other_pins_have(tmp_path):
    # U3.1 has no copper of its own; its node's other pin U2.1 is on net A: netlist and copper together say A.
    parts = {'U1': ('TOP', {'1': (1, 1, 'A', '9')}), 'U2': ('TOP', {'1': (1.2, 1, '', '5')}), 'U3': ('TOP', {'1': (1.5, 1, '', '5')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [trace((1, 1), (1.2, 1))], [flash(x, 1) for x in (1, 1.2, 1.5)]), META))
    assert n['U2', '1'] == n['U3', '1'] == 'A'

def test_a_node_part_on_named_copper_brings_its_other_pins_along(tmp_path):
    # Copper joins U1.1 (node 5, unnamed) to U2.1 and R1.1 (named A); U3.1, also node 5, has no copper: it joins A.
    parts = {'U1': ('TOP', {'1': (1, 1, '', '5')}), 'U3': ('TOP', {'1': (1.6, 1, '', '5')}),
             'U2': ('TOP', {'1': (1.2, 1, 'A', '9')}), 'R1': ('TOP', {'1': (1.4, 1, 'A', '9')})}
    flashes = [flash(x, 1) for x in (1, 1.2, 1.4, 1.6)]
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [trace((1, 1), (1.2, 1)), trace((1.2, 1), (1.4, 1))], flashes), META))
    assert n['U2', '1'] == n['R1', '1'] == 'A' and n['U1', '1'] == n['U3', '1'] == 'A'   # node 5 = U1.1 + U3.1; copper says A

def test_copper_whose_pins_all_end_on_one_node_net_carries_it(tmp_path):
    # Each pin of node 420 has its own stub of copper that reaches nothing else traced: the stubs take the node's net,
    # so following the signal lights its copper too. Copper with pins on different nets stays without one.
    parts = {'U1': ('TOP', {'1': (1, 1, '', '420')}), 'U2': ('TOP', {'1': (1.3, 1, '', '420')})}
    w = [trace((1, 1), (1.1, 1)), trace((1.3, 1), (1.4, 1))]
    d = amigapcb_board.convert(board(tmp_path, parts, w, [flash(1, 1), flash(1.3, 1)]), META)
    assert nets(d)['U1', '1'] == 'Net-(U1-1)' and {d['nets'][t[0]] if t[0] >= 0 else None for t in d['tracks']} == {'Net-(U1-1)'}

def box_path(x0, y0, x1, y1):   # a closed outline, as Chris's silkscreen draws an IC: ends where it starts
    (ax, ay), (bx, by) = px(x0, y0), px(x1, y1)
    pts = [(bx, ay), (bx, by), (ax, by), (ax, ay)]
    return {'ap_w': 2, 'ap_h': 0, 'start': {'x': ax, 'y': ay}, 'points': [{'x': x, 'y': y} for x, y in pts]}

def test_a_closed_outline_round_a_chip_belongs_to_it(tmp_path):
    # A1200 U20: its outline is a square a little outside its pads; its ends meet at a corner, outside the pads.
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS], silk=[box_path(0.9, 0.9, 1.1, 2.1)]), META)
    assert len(next(p for p in d['parts'] if p[0] == 'U1')[4]) == 1 and not d.get('silk')

def test_silkscreen_near_no_part_is_still_drawn(tmp_path):
    far = trace((2.5, 3), (3, 3))   # a board marking: no part's pads near it
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS], silk=[far]), META)
    assert not any(p[4] for p in d['parts']) and len(d['silk']) == 1 and d['silk'][0][0] == 0 and len(d['silk'][0]) == 5

def test_a_node_pin_whose_copper_reaches_other_nets_stays_unknown(tmp_path):
    # A4000 Rev 2 ER303.2: node with U305.1, but its copper also joins pins named B and C (a conflict): unknown.
    parts = {'U1': ('TOP', {'1': (1, 1, '', '5')}), 'U2': ('TOP', {'1': (1.2, 1, 'B', '8')}), 'U3': ('TOP', {'1': (1.4, 1, 'C', '9')}),
             'U4': ('TOP', {'1': (1, 1.3, '', '5')})}
    w = [trace((1, 1), (1.2, 1)), trace((1.2, 1), (1.4, 1))]
    n = nets(amigapcb_board.convert(board(tmp_path, parts, w, [flash(1, 1), flash(1.2, 1), flash(1.4, 1), flash(1, 1.3)]), META))
    assert n['U1', '1'] is None

def test_a_board_whose_nodes_mix_net_names_is_not_a_netlist(tmp_path):
    # A500 Rev 8A: node 2011 holds GROUND, VCC and +12V, so its node numbers say nothing about connections.
    parts = {'U1': ('TOP', {'1': (1, 1, '', '420'), '2': (1, 2, 'B', '7')}), 'U2': ('TOP', {'1': (2, 1, '', '420'), '2': (2, 2, 'C', '7')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [WIRES[2]], [flash(*p) for p in PINS[:4]]), META))
    assert n['U1', '1'] is None and n['U2', '1'] is None

def test_unnamed_pins_on_a_named_node_take_its_name(tmp_path):
    # A1200 Rev 2B node 650: CC_A_7 on one pin, CN15.20 and U46.3 unnamed. One signal, not a new one beside it.
    parts = {'U1': ('TOP', {'1': (1, 1, '', '650'), '2': (1, 2, 'B', '7')}), 'U2': ('TOP', {'1': (2, 1, '', '650'), '2': (2, 2, 'B', '7')}),
             'U3': ('TOP', {'1': (2.5, 3, 'CC_A_7', '650')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [WIRES[2]], [flash(*p) for p in PINS[:4]] + [flash(2.5, 3)]), META))
    assert n['U1', '1'] == n['U2', '1'] == 'CC_A_7'

def test_a_name_copied_down_from_the_row_above_onto_a_node_zero_pin_is_not_used(tmp_path):
    # A500 Rev 8A U39: pin 5 is on node 0 but carries pin 4's "-RXD", as the row before it; every node-0 pin there does.
    # Taken at its word it joined pin 5 to pin 3's track. Applied where most of a board's node-0 names are such copies.
    parts = {'U1': ('TOP', {'1': (1, 1, 'A', '5'), '2': (1, 2, 'A', '0')}), 'U2': ('TOP', {'1': (2, 1, 'GND', '9'), '2': (2, 2, 'GND', '0')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [], [flash(*p) for p in PINS[:4]]), META))
    assert n['U1', '2'] is None and n['U2', '2'] is None and n['U1', '1'] == 'A' and n['U2', '1'] == 'GND'

def test_names_copied_down_onto_other_nodes_are_not_connections(tmp_path):
    # A500 Rev 8A U33: pin 15 is GROUND on node 2; pin 16 says GROUND too but is on node 188, with C33 and E407 (its
    # supply behind a bead). The name was copied from the row above. The node says what is joined, and the copper agrees.
    parts = {'U1': ('TOP', {'1': (1, 1, 'GND', '2'), '2': (1, 2, 'GND', '188')}), 'U2': ('TOP', {'1': (2, 1, 'GND', '2'), '2': (2, 2, 'GND', '188')}),
             'U3': ('TOP', {'1': (3, 1, 'A', '9'), '2': (3, 2, 'A', '0')}), 'U4': ('TOP', {'1': (1.5, 1, 'GND', '2')})}
    d = amigapcb_board.convert(board(tmp_path, parts, [WIRES[2]], [flash(x, y) for x in (1, 2, 3) for y in (1, 2)] + [flash(1.5, 1)]), META)
    n = nets(d)
    assert n['U1', '1'] == n['U2', '1'] == n['U4', '1'] == 'GND' and n['U3', '1'] == 'A' and n['U3', '2'] is None
    assert n['U1', '2'] == n['U2', '2'] == 'Net-(U1-2)' and not d.get('disputed')

def test_the_a500_rev_8a_pins_that_said_ground():
    # The three pins chips.py refused as outputs or a supply on ground, joined as the A500+ remake's own netlist joins them.
    bj = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build', 'boards.json')
    if not os.path.exists(bj): pytest.skip('run tools/convert.py first')
    b = next(b for b in json.load(open(bj)) if b['id'] == 'a500-r8a'); on = lambda r, p: next(a[8] for q in b['parts'] if q[0] == r for a in q[3] if a[0] == p)
    for one, other in ((('U33', '16'), ('E407', '1')), (('U38', '8'), ('E532', '1')), (('U32', '11'), ('P9', '36'))):
        assert on(*one) == on(*other) >= 0 and b['nets'][on(*one)] != 'GROUND'
    assert b['nets'][on('U33', '8')] == b['nets'][on('U38', '7')] == 'GROUND'

def test_a_disputed_pin_records_what_the_netlist_and_the_copper_each_say(tmp_path):
    # A500 Rev 8A R503 pin 2 showed "no known connection" where copper plainly reaches it: the netlist and the copper
    # disagree. Both are kept, so the viewer can say so instead of claiming nothing is known.
    d = amigapcb_board.convert(board(tmp_path, PARTS, WIRES, [flash(*p) for p in PINS]), META)
    assert [[r, p, nm, d['nets'][c]] for r, p, nm, c, _ in d['disputed']] == [['R1', '2', 'C', 'B']]

def test_a_board_that_mostly_names_its_node_zero_pins_keeps_a_name_that_repeats_the_row_before(tmp_path):
    # A1200 Rev 2B: R632 pin 1 is on node 0 as _IDE_LED, the same as the row before, but the board's other node-0
    # names are its own: there the repeat is a real name, kept.
    parts = {'U1': ('TOP', {'1': (1, 1, 'A', '5'), '2': (1, 2, 'A', '0')}), 'U2': ('TOP', {'1': (2, 1, 'B', '0'), '2': (2, 2, 'C', '0')}),
             'U3': ('TOP', {'1': (3, 1, 'D', '0'), '2': (3, 2, 'E', '0')})}
    n = nets(amigapcb_board.convert(board(tmp_path, parts, [], [flash(x, y) for x in (1, 2, 3) for y in (1, 2)]), META))
    assert n['U1', '2'] == 'A'

def test_a_disputed_pin_records_every_name_its_copper_joins(tmp_path):
    # A4000T Rev 4 _STERM: seven pins named _STERM share copper with P652.21 (_IOW), U156.9 (GROUND) and U156.8 (no
    # name), so no name wins and every pin is unknown. Each disputed pin keeps what else its copper joins, so the viewer
    # can say where the rest of the signal goes: [name, count, pins (up to 8)], its own name first, then the most pins.
    xs = [1 + 0.3 * k for k in range(6)]   # close together, as on a board: lone flashes far apart are taken for film marks
    parts = {f'U{k + 1}': ('TOP', {'1': (x, 1, nm)}) for k, (x, nm) in enumerate(zip(xs, ('S', 'S', 'G', 'G', '', 'X')))}
    d = amigapcb_board.convert(board(tmp_path, parts, [trace((a, 1), (b, 1)) for a, b in zip(xs, xs[1:])], [flash(x, 1) for x in xs]), META)
    got = {(r, p): (nm, c, j) for r, p, nm, c, j in d['disputed']}
    assert got['U1', '1'] == ('S', -1, [['S', 1, ['U2.1']], ['G', 2, ['U3.1', 'U4.1']], ['', 1, ['U5.1']], ['X', 1, ['U6.1']]])
    assert got['U6', '1'][2][0] == ['G', 2, ['U3.1', 'U4.1']]

# two signals side by side: A along y = 1, B from U1 pin 2, just above U1 pin 1, round to U2 pin 2
STRAY = ({'U1': ('TOP', {'1': (1, 1, 'A'), '2': (1, 1.1, 'B')}), 'U2': ('TOP', {'1': (2, 1, 'A'), '2': (2, 1.3, 'B')})},
         [trace((1, 1), (2, 1)), trace((1, 1.1), (1.5, 1.1)), trace((1.5, 1.1), (1.5, 1.3)), trace((1.5, 1.3), (2, 1.3))])
def small(x, y): return {'ap_w': 10, 'ap_h': 10, 'ftype': 'pad', 'x': px(x, y)[0], 'y': px(x, y)[1]}
def tall(x, y): return {'ap_w': 10, 'ap_h': 50, 'ftype': 'pad', 'x': px(x, y)[0], 'y': px(x, y)[1]}

def test_a_pad_of_the_next_size_on_the_spot_of_the_pad_before_is_left_out(tmp_path):
    # A4000T Rev 4: every run of a new pad size starts with one more flash on the spot of the pad before it. At U156
    # pin 8 a wide pad lay over the narrow one and reached pin 9, joining _STERM to ground. Such a flash is not a pad.
    parts, wires = STRAY
    flashes = [small(1, 1.1), small(2, 1), small(1, 1), tall(1, 1), tall(2, 1.3)]   # the first tall one lies on U1.1 and reaches U1.2
    d = amigapcb_board.convert(board(tmp_path, parts, wires, flashes), META)
    assert nets(d) == {('U1', '1'): 'A', ('U1', '2'): 'B', ('U2', '1'): 'A', ('U2', '2'): 'B'} and 'disputed' not in d

def test_two_pads_of_different_sizes_on_one_spot_stay_when_no_size_change_lies_between_them(tmp_path):
    # only the flash that opens a run on the spot of the flash before it is left out: the same wide pad listed
    # after another pad of its own size is a pad, and joins what it covers
    parts, wires = STRAY
    d = amigapcb_board.convert(board(tmp_path, parts, wires, [small(1, 1.1), small(2, 1), small(1, 1), tall(2, 1.3), tall(1, 1)]), META)
    assert nets(d)['U1', '1'] is None and nets(d)['U1', '2'] is None

ROW = [(1 + 0.1 * k, 1) for k in range(6)]   # six holes in a row, 0.1 inch apart
def header(at, names='ABCDEF'):
    return {'J1': ('TOP', {str(k + 1): (x, y, nm) for k, ((x, y), nm) in enumerate(zip(at, names))}),
            'U1': ('TOP', {str(k + 1): (x, 2, nm) for k, ((x, _), nm) in enumerate(zip(ROW, names))}),
            'U2': ('TOP', {str(k + 1): (x, 3, '') for k, (x, _) in enumerate(ROW)})}   # more parts in place than out of it
def row_board(tmp_path, at, holes=ROW):
    wires = [trace((x, 1), (x, 2)) for x, _ in ROW]
    return amigapcb_board.convert(board(tmp_path, header(at), wires, [flash(x, y) for x, _ in ROW for y in (1, 2, 3)], holes=holes), META)

def test_a_part_one_pin_step_off_its_holes_is_moved_onto_them(tmp_path):
    # A4000T Rev 4 CN450: the parts list has it one pin step along its own rows, so 38 of its 40 pins sat on a
    # neighbour's hole and the last two on none, and every pin took its neighbour's copper
    d = row_board(tmp_path, [(x + 0.1, y) for x, y in ROW])
    assert d['moved'] == [['J1', -254, 0]] and all(nets(d)['J1', str(k + 1)] == nm for k, nm in enumerate('ABCDEF')) and 'disputed' not in d

def test_a_part_on_its_holes_is_not_moved(tmp_path):
    assert 'moved' not in row_board(tmp_path, ROW)

def test_a_part_that_no_single_step_puts_on_its_holes_is_not_moved(tmp_path):
    # one step would put it on five holes of six (the sixth is not drilled): the holes do not say where it belongs
    d = row_board(tmp_path, [(x + 0.1, y) for x, y in ROW], holes=ROW[:5])
    assert 'moved' not in d

def test_a_part_with_few_pins_on_holes_is_not_moved(tmp_path):
    # a socket with two fixing holes under 86 surface pins is not a part off its holes
    d = row_board(tmp_path, [(x + 0.1, y) for x, y in ROW], holes=ROW[:2])
    assert 'moved' not in d

# Rule (c): a disputed pin is settled only where the schematic agrees with the copper. The six-pin fixture above:
# U1..U6 pin 1 on one copper region, named S S G G '' X, so no name wins and every named pin is disputed.
XS = [1 + 0.3 * k for k in range(6)]
def six(tmp_path):
    parts = {f'U{k + 1}': ('TOP', {'1': (x, 1, nm)}) for k, (x, nm) in enumerate(zip(XS, ('S', 'S', 'G', 'G', '', 'X')))}
    return board(tmp_path, parts, [trace((a, 1), (b, 1)) for a, b in zip(XS, XS[1:])], [flash(x, 1) for x in XS])
def at(name, page=2): return [name, page, 10.5, 20.25]
def by_pin(d): return {(e[0], e[1]): e for e in d.get('disputed', [])}

def test_the_sheet_settles_a_pin_where_it_agrees_with_the_copper(tmp_path):
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('S')}, 'U2': {'1': at('S', 3)}}, settle=True)
    assert nets(d)['U1', '1'] == 'S' and nets(d)['U2', '1'] == 'S'
    assert ('U1', '1') not in by_pin(d) and ['U1', '1', 2, 10.5, 20.25] in d['from_sheet']
    assert by_pin(d)['U3', '1'][5] is None   # the sheet does not name it

def test_the_sheet_agreeing_with_the_netlist_only_does_not_settle(tmp_path):
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U6': {'1': at('X')}}, settle=True)
    assert nets(d)['U6', '1'] is None and by_pin(d)['U6', '1'][5] == at('X') and 'from_sheet' not in d

def test_one_pin_named_on_the_sheet_is_no_agreement(tmp_path):
    # the sheet names U1.1 S, and U2.1 is S in the netlist, but the sheet says nothing of U2.1: not settled
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('S')}}, settle=True)
    assert nets(d)['U1', '1'] is None and by_pin(d)['U1', '1'][5] == at('S')

def test_without_settle_the_sheet_only_annotates(tmp_path):
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('S')}, 'U2': {'1': at('S')}})
    assert nets(d)['U1', '1'] is None and nets(d)['U2', '1'] is None and 'from_sheet' not in d
    assert by_pin(d)['U1', '1'][5] == at('S') and by_pin(d)['U2', '1'][5] == at('S')

def test_a_pin_missing_from_the_sheet_is_null(tmp_path):
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('S')}, 'U2': {'1': at('S')}, 'U3': {'1': at('')}}, settle=True)
    assert all(by_pin(d)[f'U{k}', '1'][5] is None for k in (3, 4, 6))   # '' is the sheet not knowing: no name
    assert len(by_pin(d)['U3', '1']) == 6

def test_nc_on_the_sheet_settles_nothing(tmp_path):
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('NC')}, 'U2': {'1': at('NC')}}, settle=True)
    assert nets(d)['U1', '1'] is None and by_pin(d)['U1', '1'][5] == at('NC')

def test_without_a_sheet_the_disputed_entries_are_unchanged(tmp_path):
    assert all(len(e) == 5 for e in amigapcb_board.convert(six(tmp_path), META)['disputed'])

# A two-pin part: R1.1 on the disputed copper, netlist name S; R1.2 alone on its own pad, netlist name B. A sheet can
# number a two- or three-pin part the other way round from the board, so it settles only when every pin the sheet
# names agrees with the copper in the same orientation.
R1 = {'R1': ('TOP', {'1': (XS[0], 1.3, 'S'), '2': (XS[1], 1.3, 'B')})}
R1_PADS = [(XS[0], 1.3), (XS[1], 1.3)]
def six_r1(tmp_path):
    parts = {f'U{k + 1}': ('TOP', {'1': (x, 1, nm)}) for k, (x, nm) in enumerate(zip(XS, ('S', 'S', 'G', 'G', '', 'X')))}
    parts.update(R1)
    paths = [trace((a, 1), (b, 1)) for a, b in zip(XS, XS[1:])] + [trace((XS[0], 1), (XS[0], 1.3))]
    return board(tmp_path, parts, paths, [flash(x, 1) for x in XS] + [flash(*p) for p in R1_PADS])

def test_a_two_pin_part_the_sheet_numbers_the_same_way_settles(tmp_path):
    d = amigapcb_board.convert(six_r1(tmp_path), META, sheet={'R1': {'1': at('S'), '2': at('B')}, 'U1': {'1': at('S')}}, settle=True)
    assert nets(d)['R1', '1'] == 'S' and nets(d)['R1', '2'] == 'B' and ('R1', '1') not in by_pin(d)

def test_a_two_pin_part_the_sheet_numbers_the_other_way_does_not_settle(tmp_path):
    # the sheet's R1.1 is G (as U3.1, which the copper joins), but its R1.2 is S where the board's R1.2 is B: the
    # sheet numbers R1 the other way round, so its pin 1 says nothing sure of the board's pin 1
    d = amigapcb_board.convert(six_r1(tmp_path), META, sheet={'R1': {'1': at('G'), '2': at('S')}, 'U3': {'1': at('G')}}, settle=True)
    assert nets(d)['R1', '1'] is None and by_pin(d)['R1', '1'][5] == at('G')
    assert nets(d)['R1', '2'] == 'B'   # a pin not in dispute is never changed

def test_a_witness_on_a_two_pin_part_the_sheet_numbers_the_other_way_does_not_count(tmp_path):
    # R1.1 (netlist S, sheet S) would vouch for U1.1, but the sheet calls R1.2 G where the board has B: R1 may be
    # numbered the other way round on the sheet, so its pin 1 is no witness
    d = amigapcb_board.convert(six_r1(tmp_path), META, sheet={'R1': {'1': at('S'), '2': at('G')}, 'U1': {'1': at('S')}}, settle=True)
    assert nets(d)['U1', '1'] is None and nets(d)['R1', '1'] is None

def test_a_sheet_name_that_contradicts_the_pins_own_netlist_name_never_settles(tmp_path):
    # U6.1 is X in the netlist; the sheet says S, and the copper joins U1.1 and U2.1, S in both: still the sheet alone
    # would be overriding the netlist (a misread, say), so it stays disputed and only says what the sheet calls it
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U6': {'1': at('S')}, 'U1': {'1': at('S')}, 'U2': {'1': at('S')}}, settle=True)
    assert nets(d)['U6', '1'] is None and by_pin(d)['U6', '1'][5] == at('S')
    assert nets(d)['U1', '1'] == 'S'

def test_a_two_pin_part_on_one_copper_numbered_the_other_way_round_does_not_swap(tmp_path):
    # R1 (netlist 1=S, 2=G) with both pins on the merged copper; the sheet numbers it the other way: R1.1=G, R1.2=S.
    # Each pin's sheet name has witnesses in the copper, but neither is the pin's own netlist name: nothing settles.
    parts = {f'U{k + 1}': ('TOP', {'1': (x, 1, nm)}) for k, (x, nm) in enumerate(zip(XS, ('S', 'S', 'G', 'G', '', 'X')))}
    parts['R1'] = ('TOP', {'1': (XS[0], 1.3, 'S'), '2': (XS[1], 1.3, 'G')})
    paths = [trace((a, 1), (b, 1)) for a, b in zip(XS, XS[1:])] + [trace((XS[0], 1), (XS[0], 1.3)), trace((XS[1], 1), (XS[1], 1.3))]
    p = board(tmp_path, parts, paths, [flash(x, 1) for x in XS] + [flash(*q) for q in R1_PADS])
    d = amigapcb_board.convert(p, META, sheet={'R1': {'1': at('G'), '2': at('S')}, 'U1': {'1': at('S')}, 'U3': {'1': at('G')}}, settle=True)
    assert nets(d)['R1', '1'] is None and nets(d)['R1', '2'] is None
    assert by_pin(d)['R1', '1'][5] == at('G') and by_pin(d)['R1', '2'][5] == at('S')

def test_n_slash_c_on_the_sheet_settles_nothing(tmp_path):
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('N/C')}, 'U2': {'1': at('N/C')}}, settle=True)
    assert nets(d)['U1', '1'] is None

# The owner's strict rule (18 December 2026): the copper decides only where the sheet confirms one name on it. Among
# the region's pins whose own netlist name the sheet also gives them, the confirmed names must be exactly {S}. On the
# A4000T every candidate's copper also carried other names the sheet confirmed (R_W with _DSACK1, +12V with GROUND).
def test_a_region_where_the_sheet_confirms_a_second_name_settles_nothing(tmp_path):
    # U1.1 and U2.1 are S on the netlist and the sheet, but U3.1 is G on both: the copper carries two confirmed names
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('S')}, 'U2': {'1': at('S')}, 'U3': {'1': at('G')}}, settle=True)
    assert nets(d)['U1', '1'] is None and nets(d)['U2', '1'] is None and 'from_sheet' not in d
    assert by_pin(d)['U1', '1'][5] == at('S') and by_pin(d)['U3', '1'][5] == at('G')

def test_a_region_where_only_s_is_confirmed_settles_though_other_names_sit_on_it(tmp_path):
    # G, '' and X pins share the copper, but the sheet confirms none of them: U3.1 it does not know, U4.1 it calls NC,
    # U6.1 (X on the netlist) it calls Y. Only S is confirmed, so U1.1 and U2.1 settle on S.
    d = amigapcb_board.convert(six(tmp_path), META, sheet={'U1': {'1': at('S')}, 'U2': {'1': at('S')}, 'U3': {'1': at('')},
                                                          'U4': {'1': at('NC')}, 'U6': {'1': at('Y')}}, settle=True)
    assert nets(d)['U1', '1'] == 'S' and nets(d)['U2', '1'] == 'S'
    assert nets(d)['U3', '1'] is None and nets(d)['U4', '1'] is None and nets(d)['U6', '1'] is None

# Film corner marks: an L of two thin legs 0.1 inch long, drawn at the same place on every layer of Chris's boards. On
# the A600 Rev 2A two of them lie across edge-connector fingers and joined GROUND, VCC, +12V and -12V into one copper.
SHORT = {'R2': ('TOP', {'1': (5, 1, 'X'), '2': (5.1, 1, 'Y')})}
def corner(w=1.6): return [trace((5, 1), (5.1, 1), w), trace((5, 1), (5, 1.1), w)]

def test_a_corner_mark_drawn_on_both_sides_is_not_copper(tmp_path):
    d = amigapcb_board.convert(board(tmp_path, {**PARTS, **SHORT}, WIRES + corner(), [flash(*p) for p in PINS + [(5, 1), (5.1, 1)]], bot_paths=corner()), META)
    n = nets(d)
    assert n['R2', '1'] == 'X' and n['R2', '2'] == 'Y' and not [x for x in d.get('disputed', []) if x[0] == 'R2']

def test_a_corner_mark_two_pixels_wide_is_not_copper_either(tmp_path):   # the A1200 Rev 1D.1 and A4000 Rev B draw them so
    d = amigapcb_board.convert(board(tmp_path, {**PARTS, **SHORT}, WIRES + corner(2), [flash(*p) for p in PINS + [(5, 1), (5.1, 1)]], bot_paths=corner(2)), META)
    assert nets(d)['R2', '1'] == 'X' and nets(d)['R2', '2'] == 'Y'

def test_a_wider_l_on_both_sides_is_copper(tmp_path):
    d = amigapcb_board.convert(board(tmp_path, {**PARTS, **SHORT}, WIRES + corner(3), [flash(*p) for p in PINS + [(5, 1), (5.1, 1)]], bot_paths=corner(3)), META)
    assert nets(d)['R2', '1'] is None

def test_the_same_l_on_one_side_only_is_copper(tmp_path):
    d = amigapcb_board.convert(board(tmp_path, {**PARTS, **SHORT}, WIRES + corner(), [flash(*p) for p in PINS + [(5, 1), (5.1, 1)]]), META)
    assert nets(d)['R2', '1'] is None   # X and Y on one copper: the netlist and the copper disagree

# The VCC and GND layers are negative planes: copper everywhere inside the drawn border except what is drawn.
def path(*pts, w=20):
    P = [px(*p) for p in pts]
    return {'ap_w': w, 'ap_h': 0, 'start': {'x': P[0][0], 'y': P[0][1]}, 'points': [{'x': x, 'y': y} for x, y in P[1:]]}
BORDER = path((0.5, 0.5), (3.5, 0.5), (3.5, 2.5), (0.5, 2.5), (0.5, 0.5))
def clear(x, y, w=18): X, Y = px(x, y); return {'ap_w': w, 'ap_h': 0, 'ftype': 'via', 'x': X, 'y': Y}
def thermal(x, y):   # four bars round the hole with gaps at the corners, as Chris's planes draw a thermal relief
    d = 0.01
    return [path((x - d, y + 0.03), (x + d, y + 0.03), w=3), path((x - d, y - 0.03), (x + d, y - 0.03), w=3),
            path((x - 0.03, y - d), (x - 0.03, y + d), w=3), path((x + 0.03, y - d), (x + 0.03, y + d), w=3)]
TH = {'U1': ('TOP', {'1': (1, 1, ''), '2': (1, 2, '')}), 'U2': ('TOP', {'1': (2, 1, ''), '2': (2, 2, '')}),
      'U3': ('TOP', {'1': (3, 1, ''), '2': (3, 2, '')})}
THP = [(1, 1), (1, 2), (2, 1), (2, 2), (3, 1), (3, 2)]
def plane_board(tmp_path, vcc, gnd=None, parts=TH):
    extra = {'VCC': {'paths': vcc[0], 'flashes': vcc[1], 'type': 'power'}}
    if gnd: extra['GND'] = {'paths': gnd[0], 'flashes': gnd[1], 'type': 'power'}
    return board(tmp_path, parts, [], [flash(*p) for p in THP], holes=THP, extra=extra)

def test_holes_in_the_plane_copper_join_it_and_take_the_layers_name(tmp_path):
    vcc = ([BORDER], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc), META))
    assert n['U1', '1'] == n['U2', '1'] == 'VCC'
    assert n['U1', '2'] is None and n['U2', '2'] is None and n['U3', '1'] is None   # in a clearance: not joined

def test_a_thermal_relief_joins_through_its_spokes(tmp_path):
    vcc = ([BORDER, *thermal(2, 1)], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    assert nets(amigapcb_board.convert(plane_board(tmp_path, vcc), META))['U2', '1'] == 'VCC'

def test_a_closed_ring_round_a_hole_does_not_join(tmp_path):
    ring = path((1.97, 0.97), (2.03, 0.97), (2.03, 1.03), (1.97, 1.03), (1.97, 0.97), w=3)
    vcc = ([BORDER, ring], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc), META))
    assert n['U1', '1'] is None and n['U2', '1'] is None   # U1.1 alone on the plane: no pin to join it to

def test_a_hole_partly_in_a_clearance_is_not_joined(tmp_path):
    vcc = ([BORDER], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2), clear(2.035, 1, 10)])
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc), META))
    assert n['U2', '1'] is None

def test_a_split_island_gets_a_copper_name_not_the_layers(tmp_path):
    split = path((2.5, 0.5), (2.5, 2.5), w=4)   # cuts off x > 2.5: U3's pins on a small island
    vcc = ([BORDER, split], [clear(1, 2), clear(2, 2)])
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc), META))
    assert n['U1', '1'] == n['U2', '1'] == 'VCC' and n['U3', '1'] == n['U3', '2'] == 'Net-(U3-1)'

def test_without_a_drawn_border_the_plane_joins_nothing(tmp_path):
    vcc = ([], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc), META))
    assert n['U1', '1'] is None and n['U2', '1'] is None

def test_vcc_and_gnd_drawn_the_same_are_not_traced(tmp_path):
    # Chris's A4000T Rev 4: its VCC layer is a copy of the GND artwork, so neither layer's name can be trusted
    vcc = ([BORDER], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc, gnd=vcc), META))
    assert n['U1', '1'] is None

def test_a_pin_on_both_planes_shorts_nothing_and_takes_no_name(tmp_path):
    vcc = ([BORDER], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    gnd = ([BORDER], [clear(1, 1), clear(2, 2), clear(3, 1), clear(3, 2)])   # U1.2 on GND, U2.1 on both
    n = nets(amigapcb_board.convert(plane_board(tmp_path, vcc, gnd), META))
    assert n['U2', '1'] is None and n['U1', '1'] is None and n['U1', '2'] is None

def test_with_a_netlist_the_planes_change_nothing(tmp_path):
    parts = {r: (L, {k: (*v[:2], 'A' if k == '1' else 'B') for k, v in ps.items()}) for r, (L, ps) in TH.items()}
    vcc = ([BORDER], [clear(1, 2), clear(2, 2), clear(3, 1), clear(3, 2)])
    with_plane = amigapcb_board.convert(plane_board(tmp_path, vcc, parts=parts), META)
    assert nets(with_plane)['U1', '1'] == 'A' and 'VCC' not in with_plane['nets']

# Card-edge connectors: two pins at every place, one for each face of the board edge.
def edge_board(tmp_path, places=8, top='T', bot='B', swap=(), names=True, unnamed=()):
    """P1 has pins 2k-1 and 2k at place k. The top copper under place k runs to U1 pin k (named T<k>), the bottom copper
    to the through-hole U2 pin k (named B<k>). Pin 2k-1 is named <bot><k> and pin 2k <top><k>, the other way at the
    places in swap; with names=False every name is empty and the node numbers say the same."""
    ks = range(1, places + 1); nm = lambda s, k: f'{s}{k}' if names else ''
    node = lambda s, k: str((100 if s == 'T' else 200) + k)
    p1 = {}
    for k in ks:
        a, b = (top, bot) if k in swap else (bot, top)
        for pin, s in ((2 * k - 1, a), (2 * k, b)):
            p1[str(pin)] = (k, 1, '' if pin in unnamed else nm(s, k), '0' if pin in unnamed else node(s, k))
    parts = {'P1': (None, p1),
             'U1': ('TOP', {str(k): (k, 2, nm('T', k), node('T', k)) for k in ks}),
             'U2': ('TOP', {str(k): (k, 3, nm('B', k), node('B', k)) for k in ks})}
    return board(tmp_path, parts, [trace((k, 1), (k, 2)) for k in ks], [flash(k, y) for k in ks for y in (1, 2, 3)],
                 holes=[(k, 3) for k in ks], bot_paths=[trace((k, 1), (k, 3)) for k in ks])

def test_the_two_pins_at_a_card_edge_place_take_the_copper_of_their_own_face(tmp_path):
    d = amigapcb_board.convert(edge_board(tmp_path), META); n = nets(d)
    assert all(n['P1', str(2 * k)] == f'T{k}' and n['P1', str(2 * k - 1)] == f'B{k}' for k in range(1, 9))
    assert 'disputed' not in d
    p1 = next(p for p in d['parts'] if p[0] == 'P1')
    assert {a[0]: a[7] for a in p1[3]} == {str(i): i % 2 for i in range(1, 17)}   # odd pins on the bottom, even on top

def test_the_netlist_names_say_which_pin_is_on_which_face(tmp_path):
    d = amigapcb_board.convert(edge_board(tmp_path, top='B', bot='T'), META); n = nets(d)
    assert all(n['P1', str(2 * k - 1)] == f'T{k}' and n['P1', str(2 * k)] == f'B{k}' for k in range(1, 9))
    p1 = next(p for p in d['parts'] if p[0] == 'P1')
    assert {a[0]: a[7] for a in p1[3]} == {str(i): 1 - i % 2 for i in range(1, 17)}

def test_one_card_edge_place_saying_the_other_way_leaves_the_faces_untold(tmp_path):
    # Place 3 has its two names the other way round: no way is free of contradiction, so no pin of P1 takes copper.
    # A named pin keeps its netlist name; the pin the netlist names nothing stays unknown.
    n = nets(amigapcb_board.convert(edge_board(tmp_path, swap={3}, unnamed={1}), META))
    assert n['P1', '1'] is None and n['P1', '2'] == 'T1' and n['P1', '5'] == 'T3'

def test_too_few_card_edge_pins_bearing_it_out_leaves_the_faces_untold(tmp_path):
    n = nets(amigapcb_board.convert(edge_board(tmp_path, places=4, unnamed={1, 2}), META))   # six pins say so: under eight
    assert n['P1', '1'] is None and n['P1', '2'] is None

def test_an_unnamed_card_edge_pin_takes_the_name_of_its_own_face(tmp_path):
    n = nets(amigapcb_board.convert(edge_board(tmp_path, unnamed={1, 2}), META))
    assert n['P1', '1'] == 'B1' and n['P1', '2'] == 'T1'

def test_without_names_the_node_numbers_say_which_face(tmp_path):
    n = nets(amigapcb_board.convert(edge_board(tmp_path, names=False), META))
    assert all(n['P1', str(2 * k)] == n['U1', str(k)] and n['P1', str(2 * k - 1)] == n['U2', str(k)] for k in range(1, 9))
    assert n['P1', '1'] != n['P1', '2'] and n['P1', '1'] is not None

# Corrections (tools/corrections.py): a wrong netlist name taken off a pin, only where the copper bears it out.
SRC = 'schematic T, page 1'
def fixed(tmp_path, fix, parts=PARTS):
    return amigapcb_board.convert(board(tmp_path, parts, WIRES, [flash(*p) for p in PINS]), META, fix=fix)

def test_a_corrected_pin_loses_its_name_and_takes_its_coppers(tmp_path):
    # R1.2 is C on the netlist and lies on B's copper with no other C pin: disputed as the data has it
    assert nets(fixed(tmp_path / 'a', None))['R1', '2'] is None
    d = fixed(tmp_path / 'b', {('R1', '2'): {'was': 'C', 'src': SRC}})
    assert nets(d)['R1', '2'] == 'B' and d['corrected'] == [['R1', '2', 'C', SRC]] and 'disputed' not in d

def test_a_correction_for_another_name_than_the_data_has_stops_the_build(tmp_path):
    with pytest.raises(amigapcb_board.BoardError, match='R1.2.*names the pin C, not X.*out of date'):
        fixed(tmp_path, {('R1', '2'): {'was': 'X', 'src': SRC}})

def test_a_correction_for_a_pin_the_board_lacks_stops_the_build(tmp_path):
    with pytest.raises(amigapcb_board.BoardError, match='pins the board does not have: R9.1'):
        fixed(tmp_path, {('R9', '1'): {'was': 'C', 'src': SRC}})

def test_a_correction_the_copper_contradicts_stops_the_build(tmp_path):
    # U1.1 is A and its copper joins U2.1, A too: the copper says the name is right
    with pytest.raises(amigapcb_board.BoardError, match='U1.1: its copper joins U2.1.*does not bear'):
        fixed(tmp_path, {('U1', '1'): {'was': 'A', 'src': SRC}})

def test_a_corrected_pins_node_goes_with_its_name(tmp_path):
    # R1.2 and R2.1 share node 7, named C: with the name off R1.2 the node must not hand it back
    parts = {**PARTS, 'R1': ('TOP', {'1': (3, 1, ''), '2': (3, 2, 'C', '7')}), 'R2': ('TOP', {'1': (5, 1, 'C', '7')})}
    d = amigapcb_board.convert(board(tmp_path, parts, WIRES, [flash(*p) for p in PINS + [(5, 1)]]), META, fix={('R1', '2'): {'was': 'C', 'src': SRC}})
    assert nets(d)['R1', '2'] == 'B'

def test_a_supply_name_is_not_taken_off_a_pin_whose_hole_is_in_that_plane(tmp_path):
    parts = {r: (L, {k: (*v[:2], 'G' if k == '1' else '') for k, v in ps.items()}) for r, (L, ps) in TH.items()}
    low = [clear(1, 2), clear(2, 2), clear(3, 2)]   # the pins 2 are cleared: the plane carries the pins 1, named G
    fix = {('U1', '1'): {'was': 'G', 'src': SRC}}
    with pytest.raises(amigapcb_board.BoardError, match='U1.1: a hole on its copper lies in the VCC plane, which carries G'):
        amigapcb_board.convert(plane_board(tmp_path / 'a', ([BORDER], low), parts=parts), META, fix=fix)
    d = amigapcb_board.convert(plane_board(tmp_path / 'b', ([BORDER], low + [clear(1, 1)]), parts=parts), META, fix=fix)
    assert d['corrected'] == [['U1', '1', 'G', SRC]] and nets(d)['U1', '1'] is None and nets(d)['U2', '1'] == 'G'

def test_a_hole_on_the_edge_of_a_clearance_does_not_bear_a_correction_out(tmp_path):
    parts = {r: (L, {k: (*v[:2], 'G' if k == '1' else '') for k, v in ps.items()}) for r, (L, ps) in TH.items()}
    vcc = ([BORDER], [clear(1, 2), clear(2, 2), clear(3, 2), clear(1.035, 1, 10)])
    with pytest.raises(amigapcb_board.BoardError, match='U1.1: a hole on its copper'):
        amigapcb_board.convert(plane_board(tmp_path, vcc, parts=parts), META, fix={('U1', '1'): {'was': 'G', 'src': SRC}})

# A part listed on the wrong side of the board (A1200 Rev 2B C2A, C16B, R247 ...; A4000 Rev 2 C211B): C1 is listed on
# top, where its pin 1 lies on a B track and pin 2 on nothing; on the bottom each pin is exactly on a pad of its own.
def two_sided(tmp_path, parts, bot_pads, top_pads=(), fix=None):
    more = {f'U{k}': ('TOP', {'1': (k, 4, ''), '2': (k, 5, '')}) for k in range(3, 10)}   # enough parts in place to line the board up
    p = board(tmp_path, dict(PARTS, **more, **parts), WIRES, [flash(*q) for q in PINS] + [flash(k, y) for k in range(3, 10) for y in (4, 5)] + [flash(*q) for q in top_pads])
    f = os.path.join(os.path.dirname(p), 'layers', 'BOT.json'); d = json.load(open(f))
    d['data']['layer']['flashes'] += [flash(*q) for q in bot_pads]; open(f, 'w').write(json.dumps(d))
    return amigapcb_board.convert(p, META, fix=fix)
C1 = {'C1': ('TOP', {'1': (1.5, 2, 'A'), '2': (1.5, 3, '')})}   # pin 1 crosses the B track on top

def test_a_part_whose_pads_are_all_on_the_other_side_is_put_there(tmp_path):
    d = two_sided(tmp_path, C1, [(1.5, 2), (1.5, 3)])
    assert d['other_side'] == ['C1'] and next(p for p in d['parts'] if p[0] == 'C1')[2] == 1
    assert nets(d)['C1', '1'] == 'A' and nets(d)['U1', '2'] == 'B'   # off the B track, its own name stands

def test_a_part_with_one_pin_on_a_pad_of_its_own_side_stays(tmp_path):
    d = two_sided(tmp_path, C1, [(1.5, 2), (1.5, 3)], top_pads=[(1.5, 3)])
    assert 'other_side' not in d and nets(d)['C1', '1'] is None

def test_a_part_with_a_pin_on_no_pad_of_the_other_side_stays(tmp_path):
    assert 'other_side' not in two_sided(tmp_path, C1, [(1.5, 2)])

def test_pads_that_another_part_stands_on_are_not_taken(tmp_path):
    parts = dict(C1, C2=('BOT', {'1': (1.5, 2, 'A'), '2': (1.5, 3, '')}))
    assert 'other_side' not in two_sided(tmp_path, parts, [(1.5, 2), (1.5, 3)])

def test_a_one_pin_mark_is_not_moved_across(tmp_path):
    assert 'other_side' not in two_sided(tmp_path, {'F1': ('TOP', {'1': (1.5, 3, '')})}, [(1.5, 3)])

# Two parts listed on the same pads, one of them really on the other side (A1200 Rev 2B: C211A and R205): only a
# correction read from the schematic can say which.
def pair(tmp_path, fix, **kw):
    parts = dict(C1, R1=('TOP', {'1': (1.5, 2, ''), '2': (1.5, 3, '')}))
    return two_sided(tmp_path, kw.pop('parts', parts), kw.pop('bot', [(1.5, 2), (1.5, 3)]), top_pads=[(1.5, 2), (1.5, 3)], fix=fix)
SIDE = {('C1', None): {'side': 'BOT', 'src': 'schematic x, page 5'}}

def test_a_side_correction_moves_the_one_of_two_parts_on_the_same_pads(tmp_path):
    (tmp_path / 'without').mkdir(); (tmp_path / 'with').mkdir()
    assert 'other_side' not in pair(tmp_path / 'without', None)
    d = pair(tmp_path / 'with', SIDE)
    side = {p[0]: p[2] for p in d['parts']}
    assert d['other_side'] == ['C1'] and (side['C1'], side['R1']) == (1, 0) and nets(d)['C1', '1'] == 'A'

@pytest.mark.parametrize('fix, kw, say', [
    ({('C1', None): {'side': 'TOP', 'src': 'schematic x'}}, {}, 'out of date'),
    (SIDE, {'bot': [(1.5, 2)]}, 'not bear it out'),                                   # no pad for pin 2 there
    (SIDE, {'parts': C1}, 'not bear it out'),                                         # its pads on the listed side are its own
    ({('C9', None): {'side': 'BOT', 'src': 'schematic x'}}, {}, 'does not have')])
def test_a_side_correction_the_copper_does_not_bear_out_stops_the_build(tmp_path, fix, kw, say):
    with pytest.raises(amigapcb_board.BoardError, match=say): pair(tmp_path, fix, **kw)

# A pin listed beside its pad (A4000T R180F pin 2, 1.2 mm from pin 1 where the pads are 3.4 mm apart): C1 pin 2 is listed on
# the B track, and the pad it belongs on waits beyond it. Only a correction read from the schematic says so.
def beside(tmp_path, fix, pads=((1.5, 3), (2.5, 3)), more={}, c1=None):
    parts = dict({'C1': ('BOT', c1 or {'1': (1.5, 3, ''), '2': (1.8, 3, '')})}, **more)
    return two_sided(tmp_path, parts, pads, fix=fix)
AT = {('C1', '2'): {'at': (2.5, 3.0), 'src': 'schematic x, page 4'}}

def test_a_pin_correction_puts_a_pin_on_its_pad(tmp_path):
    (tmp_path / 'without').mkdir(); (tmp_path / 'with').mkdir()
    a, b = beside(tmp_path / 'with', AT), beside(tmp_path / 'without', None)
    at = lambda d: {q[0]: q[1:3] for p in d['parts'] if p[0] == 'C1' for q in p[3]}
    assert a['placed'] == [['C1', '2', 'schematic x, page 4']] and 'placed' not in b
    assert at(a)['1'] == at(b)['1'] and at(a)['2'] == [at(a)['1'][0] + 2540, at(a)['1'][1]] and at(b)['2'][0] == at(b)['1'][0] + 762

@pytest.mark.parametrize('kw, say', [
    ({'pads': [(1.5, 3)]}, 'not bear it out'),                                               # no pad there
    ({'more': {'R1': ('BOT', {'1': (2.5, 3, ''), '2': (2.5, 3.5, '')})}}, 'not bear it out'),   # another part's pad
    ({'c1': {'1': (1.5, 3, ''), '2': (2.5, 3, '')}}, 'out of date'),                          # on its pad already
    ({'c1': {'1': (1.5, 3, '')}}, 'does not have')])
def test_a_pin_correction_the_copper_does_not_bear_out_stops_the_build(tmp_path, kw, say):
    with pytest.raises(amigapcb_board.BoardError, match=say): beside(tmp_path, AT, **kw)

# Two pins of a part whose netlist names are exchanged against the copper.
def turned(tmp_path, c1, wires=WIRES, more=()):
    parts = dict(PARTS, R1=('TOP', c1))
    return amigapcb_board.convert(board(tmp_path, parts, wires, [flash(*p) for p in [*PINS, *more]]), META)

def test_two_pins_on_each_others_copper_exchange_their_names(tmp_path):
    # R1 pin 1 is named B and lies on A's copper, pin 2 is named A and lies on B's: as the data has it both are disputed
    d = turned(tmp_path, {'1': (3, 1, 'B'), '2': (3, 2, 'A')})
    assert nets(d)['R1', '1'] == 'A' and nets(d)['R1', '2'] == 'B' and d['swapped'] == [['R1', '1', '2']] and 'disputed' not in d

def test_one_side_alone_exchanges_nothing(tmp_path):
    # pin 2 lies on no other pin's copper: only pin 1 speaks, so nothing is exchanged and pin 1 stays unknown
    d = turned(tmp_path, {'1': (3, 1, 'B'), '2': (3, 2, 'A')}, WIRES[:3])
    assert 'swapped' not in d and nets(d)['R1', '1'] is None and nets(d)['R1', '2'] == 'A'

def test_a_pin_that_could_pair_with_two_is_left_alone(tmp_path):
    # pins 2 and 3 are both named A, each on a copper of B's: which of them pin 1 changed places with cannot be told
    parts = dict(PARTS, R1=('TOP', {'1': (3, 1, 'B'), '2': (3, 2, 'A'), '3': (3, 3, 'A')}),
                 W1=('TOP', {'1': (1, 3, 'B')}), W2=('TOP', {'1': (2, 3, 'B')}))
    wires = WIRES + [trace((1, 3), (2, 3)), trace((2, 3), (3, 3))]
    d = amigapcb_board.convert(board(tmp_path, parts, wires, [flash(*p) for p in [*PINS, (1, 3), (2, 3), (3, 3)]]), META)
    assert 'swapped' not in d and nets(d)['R1', '1'] is None and nets(d)['R1', '2'] is None and nets(d)['R1', '3'] is None

def test_the_same_name_on_both_pins_is_no_exchange(tmp_path):
    d = turned(tmp_path, {'1': (3, 1, 'B'), '2': (3, 2, 'B')})
    assert 'swapped' not in d and nets(d)['R1', '1'] is None and nets(d)['R1', '2'] == 'B'
# Pads the artwork draws too big (boards/<id>/pads.yaml).
def big(x, y, s=90): return {**flash(x, y), 'ap_w': s, 'ap_h': s}
WIDE = {'layer': 'TOP', 'parts': ['D1'], 'drawn': [11.43, 11.43], 'as': [1.27, 1.27], 'why': 'x'}
def diode(tmp_path, entry=WIDE, more=()):
    # D1's two pads are 90 px squares; a track from U1 ends on U2 between them, and both pads cover it
    parts = {'D1': ('TOP', {'1': (1, 1, 'A'), '2': (1.4, 1, 'B')}), 'U1': ('TOP', {'1': (1.2, 2, 'C')}), 'U2': ('TOP', {'1': (1.2, 1, 'C')}),
             'U3': ('TOP', {'1': (3, 1, 'A'), '2': (3, 2, 'B')})}
    fl = [big(1, 1), big(1.4, 1), flash(1.2, 2), flash(1.2, 1), flash(3, 1), flash(3, 2)]
    return amigapcb_board.convert(board(tmp_path, parts, [trace((1.2, 2), (1.2, 1)), *more], fl), META, pads=[entry] if entry else None)

def test_pads_drawn_too_big_join_the_track_between_them(tmp_path):
    d = diode(tmp_path, None)
    assert {(x[0], x[1]) for x in d['disputed']} == {('D1', '1'), ('D1', '2')}   # both lie on the copper of C

def test_pads_drawn_at_their_own_size_leave_the_track_between_them_alone(tmp_path):
    # A4000D Rev 2: D305, D306, D307 and D502 have 3.81 mm square pads where the Rev B has 1.78 x 1.24 mm
    d = diode(tmp_path); n = nets(d)
    assert (n['D1', '1'], n['D1', '2'], n['U1', '1'], n['U2', '1']) == ('A', 'B', 'C', 'C') and 'disputed' not in d
    assert [(a[3], a[4]) for p in d['parts'] if p[0] == 'D1' for a in p[3]] == [(127, 127)] * 2   # the pad shown is the smaller one

@pytest.mark.parametrize('change, say', [
    ({'as': [12.7, 12.7]}, 'only be drawn smaller'), ({'as': [2.0, 2.0]}, 'flashes no pad of'), ({'parts': ['U1']}, 'out of date'),
    ({'parts': ['D9']}, 'no part D9'), ({'layer': 'BOT'}, 'flashes no pad of')])
def test_a_pad_entry_the_artwork_does_not_bear_out_stops_the_build(tmp_path, change, say):
    with pytest.raises(amigapcb_board.BoardError, match=say): diode(tmp_path, {**WIDE, **change})

def test_a_pad_entry_that_leaves_its_part_disputed_stops_the_build(tmp_path):
    # the smaller pad of D1 pin 1 (A) still sits on a track to U1 (C): the entry does not put the copper right
    with pytest.raises(amigapcb_board.BoardError, match='still disputed'): diode(tmp_path, more=[trace((1, 1), (1.2, 2))])
