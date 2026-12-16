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

def board(tmp_path, parts, top_paths, top_flashes, holes=()):
    """Write a board folder; parts: {ref: (layer, {pin: (x, y, netname)})} with x, y in inches."""
    d = tmp_path / 'b'; (d / 'layers').mkdir(parents=True)
    comp = {r: {'comp': r, 'layer': L, 'pins': {n: {'pin': n, 'netname': nm, 'x': str(x), 'y': str(y)} for n, (x, y, nm) in ps.items()}}
            for r, (L, ps) in parts.items()}
    (d / 'parts.json').write_text(json.dumps(wrap({'comp': comp})))
    (d / 'pcb-info.json').write_text(json.dumps(wrap({'layers': [{'layer': n} for n in ('TOP', 'BOT', 'DRL')]})))
    (d / 'layers' / 'TOP.json').write_text(json.dumps(wrap({'layer': {'name': 'TOP', 'paths': top_paths, 'flashes': top_flashes}})))
    (d / 'layers' / 'BOT.json').write_text(json.dumps(wrap({'layer': {'name': 'BOT', 'paths': [], 'flashes': [flash(*h, 'via') for h in holes]}})))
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
