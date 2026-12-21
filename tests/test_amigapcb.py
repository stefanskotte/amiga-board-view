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
