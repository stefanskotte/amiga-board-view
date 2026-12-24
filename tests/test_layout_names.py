"""Names for a Sprint-Layout board's nets from its own design file and from datasheets (tools/layout_names.py).

The Sprint boards' nets come from the Gerbers' copper and are named Net-(REF-PadN). Some .lay6 files name their pads
(the ReAmiga 4000CR and A3000), and every board prints rail names beside some pins; the supply pins of standard chips
come from their datasheets, with the pin numbers taken from where the pads lie, since the file numbers pads in its own
order. A name is given only where these agree; anything in doubt stays unnamed."""
import os, sys, pytest, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import layout_names as ln
import net_names

def pad(n, x, y, net, layer=0): return [str(n), x, y, 100, 100, 0, 0, layer, net]

def dip(ref, value, nets, x0=0, y0=0, side=0, layer=0, shuffle=None, pitch=254, width=762):
    """A dual-row part with pins numbered counter-clockwise from the top (clockwise when it sits on the bottom): pins 1..n/2
    down the left column, the rest up the right. nets: {pin: net index}, -1 elsewhere. The pads are stored in file order
    `shuffle` (a list of pin numbers), not by pin, as Sprint files do."""
    n = len(shuffle) if shuffle else max(nets) if nets else 14
    half = n // 2; at = {}
    for k in range(1, n + 1):
        if k <= half: x, y = 0, (k - 1) * pitch
        else: x, y = width, (n - k) * pitch
        if side == 1: x = width - x          # seen from the top, a part on the bottom is mirrored
        at[k] = (x0 + x, y0 + y)
    order = shuffle or list(range(1, n + 1))
    return [ref, value, side, [pad(i + 1, *at[k], nets.get(k, -1), layer) for i, k in enumerate(order)], []]

# ---- pin numbers from the pads' places
def test_a_dual_row_part_gets_both_ways_round_and_nothing_else():
    p = dip('U1', '74LS00', {7: 0, 14: 1}, shuffle=[3, 1, 2, 4, 5, 6, 7, 14, 13, 12, 11, 10, 9, 8])
    c = ln.numbering(p)
    assert len(c) == 2
    assert {c[0][7][8], c[0][14][8]} == {0, 1} and c[0][7][8] == c[1][14][8] and c[0][14][8] == c[1][7][8]
    assert ln.numbering(['U2', '', 0, [pad(1, 0, 0, 0), pad(2, 100, 50, 0), pad(3, 300, 0, 0)], []]) == []   # not two rows

def test_a_part_on_the_bottom_is_numbered_the_other_way():
    top, bot = dip('U1', '1488', {1: 5, 7: 0, 14: 1}), dip('U2', '1488', {1: 5, 7: 0, 14: 1}, side=1)
    for p in (top, bot):
        assert any(c[1][8] == 5 and c[7][8] == 0 and c[14][8] == 1 for c in ln.numbering(p))
    # read as if on top, the bottom part's pin 7 would be where pin 8 is
    flipped = [bot[0], bot[1], 0, bot[3], []]
    assert not any(c[1][8] == 5 and c[7][8] == 0 for c in ln.numbering(flipped))

# ---- supply pins from datasheets
@pytest.mark.parametrize('value, n, want', [
    ('74LS245', 20, {'GND': [10], '+5V': [20]}), ('F08', 14, {'GND': [7], '+5V': [14]}), ('74F646', 24, {'GND': [12], '+5V': [24]}),
    ('74HCT244', 20, {'GND': [10], '+5V': [20]}), ('1488', 14, {'GND': [7]}), ('1489', 14, {'GND': [7]}),
    ('MAX232', 16, {'GND': [15], '+5V': [16]}),
    ('74HC4066', 14, None), ('74LS00', 16, None), ('7490', 14, None), ('LF347', 14, None), ('', 14, None), ('72F125', 14, None)])
def test_supply_pins(value, n, want):
    assert ln.supply(value, n) == want

# ---- ground and +5V from the chips
NETS = ['Net-(U1-Pad1)', 'Net-(U1-Pad2)', 'Net-(U9-Pad1)', 'Net-(U9-Pad14)', 'Net-(X-Pad1)']
def logic(ref, g=0, v=1, **kw): return dip(ref, '74LS08', {7: g, 14: v}, **kw)

def test_symmetric_chips_alone_cannot_tell_ground_from_5v():
    b = {'nets': NETS, 'parts': [logic('U1'), logic('U2', x0=2000), logic('U3', x0=4000)]}
    r = ln.rails(b, [])
    assert r['GND'] is None and r['+5V'] is None and 'cannot tell' in r['why']

def test_an_asymmetric_chip_tells_them_apart():
    parts = [logic('U1'), logic('U2', x0=2000), logic('U3', x0=4000), dip('U9', '1488', {1: 2, 7: 0, 14: 3}, x0=6000)]
    r = ln.rails({'nets': NETS, 'parts': parts}, [])
    assert r['GND'] == 0 and r['+5V'] == 1 and r['chips']['GND'] == ['U1', 'U2', 'U3', 'U9'] and r['chips']['+5V'] == ['U1', 'U2', 'U3']

def test_printed_labels_tell_them_apart():
    b = {'nets': NETS, 'parts': [logic('U1'), logic('U2', x0=2000), logic('U3', x0=4000)]}
    r = ln.rails(b, [('GND', 'CN1', '2', 0), ('GND', 'CN2', '1', 0)])
    assert r['GND'] == 0 and r['+5V'] == 1
    r = ln.rails(b, [('GND', 'CN1', '2', 0), ('GND', 'CN2', '1', 1)])   # labels that disagree settle nothing
    assert r['GND'] is None and r['+5V'] is None

def test_too_few_chips_or_chips_that_disagree_name_nothing():
    two = [logic('U1'), dip('U9', '1488', {1: 2, 7: 0, 14: 3}, x0=6000)]
    assert ln.rails({'nets': NETS, 'parts': two}, [])['GND'] is None
    # one chip's supply on a net of its own is listed, and does not stop the others
    parts = [logic('U1'), logic('U2', x0=2000), logic('U3', x0=4000), logic('U4', v=4, x0=8000), dip('U9', '1488', {1: 2, 7: 0, 14: 3}, x0=6000)]
    r = ln.rails({'nets': NETS, 'parts': parts}, [])
    assert r['GND'] == 0 and r['+5V'] == 1 and r['odd'] == ['U4']
    # but a chip with its ground pin on the +5V net (either way round) stops it
    parts[3] = logic('U4', g=1, v=0, x0=8000, shuffle=None)
    parts[3][3][6][8], parts[3][3][13][8] = 1, 1
    assert ln.rails({'nets': NETS, 'parts': parts}, [])['GND'] is None

# ---- printed labels
def test_a_label_names_the_pad_it_sits_beside_only_when_that_is_clear():
    parts = [['CN1', '', 0, [pad(1, 0, 0, 7), pad(2, 254, 0, 8), pad(3, 508, 0, 8)], []]]
    assert ln.attach([('+5V', 0, -150, 2)], parts) == [('+5V', 'CN1', '1', 7)]
    assert ln.attach([('+5V', 127, -150, 2)], parts) == []        # halfway between two nets
    assert ln.attach([('GND', 381, -150, 2)], parts) == [('GND', 'CN1', '2', 8)]   # between two pads of one net
    assert ln.attach([('+5V', 0, -600, 2)], parts) == []          # too far from any pad
    assert ln.attach([('+5V', 0, -150, 4)], parts) == []          # bottom silkscreen over a top pad
    assert ln.attach([('+5V', 0, -150, 4)], [['CN1', '', 0, [pad(1, 0, 0, 7, layer=2)], []]]) == [('+5V', 'CN1', '1', 7)]   # through-hole

def test_rail_labels_name_a_net_only_when_they_agree():
    L = [('+12V', 'CN20', '4', 5), ('+12V', 'CN12', '4', 5), ('+12V', 'CN18', '4', 6)]
    assert ln.label_rails(L) == {'+12V': (5, ['CN20 pad 4', 'CN12 pad 4'])}
    assert ln.label_rails(L[:1] + L[2:]) == {}                     # one each on two nets
    assert ln.label_rails([('-12V', 'LF1', '1', 5), ('+12V', 'CN1', '1', 5)]) == {}   # two rails on one net

# ---- pad names in the layout
def test_pad_names_name_a_net_when_every_named_pad_agrees():
    nets = ['Net-(U1-Pad1)', 'Net-(U1-Pad2)', 'Net-(U1-Pad3)', 'Net-(U1-Pad4)', 'Net-(U1-Pad5)']
    named = {0: {'pads': 3, 'names': {'_AS': 4}}, 1: {'pads': 1, 'names': {'A4': 1}}, 2: {'pads': 2, 'names': {'D0': 1, 'D1': 1}},
             3: {'pads': 2, 'names': {'XCLK': 2}}, 4: {'pads': 2, 'names': {'xclk': 2}}}
    got, why = ln.ident_names(nets, named)
    assert got == {0: ('_AS', 3)}
    assert 'one named pad' in why[1] and 'D0' in why[2] and 'D1' in why[2] and 'on 2 nets' in why[3] and 'on 2 nets' in why[4]

# ---- the file the tool writes
def test_entries_check_as_net_names():
    nets = ['Net-(U1-Pad1)', 'Net-(U1-Pad2)', 'Net-(U9-Pad1)']
    e = ln.entries(nets, {0: ('GND', 'datasheet: ground pin of U1 (74LS08)'), 1: ('_AS', 'layout B.lay6: the pad name on 3 pads')})
    assert list(e) == ['Net-(U1-Pad1)', 'Net-(U1-Pad2)']
    assert net_names.check(e, nets, 'x') == {0: ('GND', 'datasheet: ground pin of U1 (74LS08)'), 1: ('_AS', 'layout B.lay6: the pad name on 3 pads')}

def test_layout_is_a_source_a_name_may_come_from():
    assert net_names.check({'Net-(A-1)': {'name': 'X', 'src': 'layout A.lay6: the pad name on 2 pads'}}, ['Net-(A-1)'], 'x')

SKIP = not os.path.exists(os.path.join(ROOT, 'build', 'boards.json')) or not os.path.exists(os.path.join(ROOT, 'sources', 'reamiga_reamiga4000cr'))
@pytest.mark.skipif(SKIP, reason='needs build/boards.json and the ReAmiga sources')
def test_committed_names_are_up_to_date():
    for bid, (text, _) in ln.run(write=False).items():
        p = net_names.path(ROOT, bid)
        have = open(p, encoding='utf8').read() if os.path.exists(p) else None
        assert have == text, f'boards/{bid}/net_names.yaml is out of date: run tools/layout_names.py'

def test_labels_alone_name_ground_only_with_no_chip_in_doubt():
    att = [('GND', 'CN1', '2', 0), ('GND', 'CN2', '1', 0)]
    assert ln.rails({'nets': NETS, 'parts': []}, att)['why'] == ln.NO_CHIPS
    # with chips that cannot settle it, the labels do (and say so); with chips that disagree, nothing is named
    b = {'nets': NETS, 'parts': [logic('U1'), logic('U2', x0=2000), logic('U3', x0=4000)]}
    assert ln.rails(b, [('GND', 'CN1', '2', 1), ('+5V', 'CN2', '1', 1)])['GND'] is None

# ---- +12V and -12V: the board's own word and a chip's supply pin
def two(ref, value, a, b, x=0, y=9000): return [ref, value, 0, [pad(1, x, y, a), pad(2, x, y + 300, b)], []]
G, P, M, VP, VM, S, T, IN = range(8)   # ground, +12V, -12V, the 1488's two supply pins, two signals, the connector side of -12V
N12 = [f'Net-(X{i}-Pad1)' for i in range(8)]
def board12(*more, u28=None):
    """A 1488 fed from both rails through a diode each, as on the A1200, with a capacitor on each supply pin."""
    return {'nets': N12, 'parts': [u28 or dip('U28', '1488', {1: VM, 2: S, 3: T, 7: G, 14: VP}), two('D1', '1N4001', VP, P), two('D2', '1N4001', M, VM, 500),
                                   two('C1', '47nF', VP, G, 1000), two('C2', '47nF', VM, G, 1500), *more]}
W12 = [('+12V', P, 'printed +12V beside CN1 pad 4'), ('-12V', M, 'printed -12V beside LF1C pad 1')]

def test_a_word_and_a_supply_pin_name_a_rail():
    r = ln.rails12(board12(), W12, G, {G: 'GND'})
    assert r == {'+12V': (P, [W12[0][2]], ['U28 (1488 pin 14, through D1)']), '-12V': (M, [W12[1][2]], ['U28 (1488 pin 1, through D2)'])}

def test_one_kind_of_evidence_names_nothing():
    known = {G: 'GND'}
    assert ln.rails12(board12(), [], G, known) == {}                                        # the chip alone: a supply, but not which voltage
    assert ln.rails12({'nets': N12, 'parts': board12()['parts'][1:]}, W12, G, known) == {}   # the labels alone
    assert ln.rails12(board12(), W12, None, known) == {}                                    # the 1488's way round is not known
    assert set(ln.rails12(board12(), W12[1:], G, known)) == {'-12V'}

def test_evidence_that_disagrees_names_nothing():
    known = {G: 'GND'}; swapped = [('+12V', M, 'a'), ('-12V', P, 'b')]
    assert ln.rails12(board12(), swapped, G, known) == {}                                   # words on the pins of the other polarity
    assert '-12V' not in ln.rails12(board12(), W12 + [('+5V', M, 'c')], G, known)           # another rail's word on the net
    assert '-12V' not in ln.rails12(board12(), W12 + [('-12V', S, 'c')], G, known)          # the same word on an unrelated net
    other = dip('U29', '1488', {1: S, 2: T, 3: T, 7: G, 14: VP}, x0=3000)                   # a second chip with its supply from elsewhere
    assert '-12V' not in ln.rails12(board12(other), W12, G, known)
    assert '-12V' not in ln.rails12(board12(), W12, G, {**known, M: 'AUDIO'})               # the net has a name already

def test_the_other_side_of_a_filter_may_carry_the_same_word():
    b = board12(two('LF1C', '', M, IN, 2000)); ws = W12 + [('-12V', IN, 'printed -12V beside CN18 pad 1')]
    assert ln.rails12(b, ws, G, {G: 'GND'})['-12V'][0] == M
    assert ln.inputs(b, ws, {G: 'GND', M: '-12V'}) == {IN: ('-12V', ['printed -12V beside CN18 pad 1'], 'LF1C')}

def test_the_connector_side_needs_its_own_label_and_a_named_rail():
    b = board12(two('LF1C', '', M, IN, 2000)); lab = ('-12V', IN, 'x')
    assert ln.inputs(b, [lab], {G: 'GND'}) == {}                                            # the rail itself is not proven
    assert ln.inputs(b, W12, {M: '-12V'}) == {}                                             # no label on this side
    assert ln.inputs(b, [lab, ('+12V', IN, 'y')], {M: '-12V'}) == {}                        # two rails' labels
    assert ln.inputs(b, [('+12V', IN, 'y')], {M: '-12V'}) == {}                             # another rail's label
    assert ln.inputs(board12(two('LF1C', '', M, M, 2000)), [lab], {M: '-12V'}) == {}        # bridged: one net, one name
    one = board12(['LF1C', 'FILTER', 0, [pad(1, 2000, 9000, IN)], []])
    assert ln.inputs(one, [lab], {M: '-12V'}) == {}                                         # the filter's second pad is not in the data (ReCD32)

def test_an_op_amp_counts_only_beside_a_proven_rail():
    amp = dip('U15', 'LF347', {4: P, 11: M, 1: S, 14: S}, x0=3000)
    assert ln.rails12({'nets': N12, 'parts': [amp]}, W12, G, {}) == {}                      # its supply pins swap when it is turned
    r = ln.rails12(board12(amp), W12, G, {G: 'GND'})
    assert r['-12V'][2] == ['U28 (1488 pin 1, through D2)', 'U15 (LF347 pin 11)']

def test_a_regulators_input_is_a_positive_supply():
    pins = {1: S, 2: G, 3: G, 6: G, 7: G, 8: P}; used = [two('C1', '1uF', S, G), two('C2', '1uF', P, G, 500)]
    for u in (dip('U32', '78L05', pins, shuffle=[5, 6, 7, 8, 4, 3, 2, 1]), dip('U32', '78L05', pins, shuffle=[1, 2, 3, 4, 5, 6, 7, 8], side=1)):
        r = ln.rails12({'nets': N12, 'parts': [u, *used]}, [('+12V', P, 'printed 12V OUT beside SW1 pad 2')], None, {})
        assert r['+12V'][2] == ['U32 (78L05 pin 8)']
        assert ln.rails12({'nets': N12, 'parts': [u, *used]}, [('+12V', S, 'x')], None, {}) == {}   # its output is not

def test_a_label_between_two_parts_names_neither():
    parts = [['R952A', '', 0, [pad(2, 0, 0, 5)], []], ['CN5', '', 0, [pad(4, 330, 60, 6)], []]]
    assert ln.tie(('+12V', 100, 160, 2, (100, 70, 200, 160)), parts) is None
    assert ln.tie(('+12V', 100, 160, 2, (100, 70, 200, 160)), parts[:1]) == ('R952A pad 2', 5)
    # the anchor and the text's box say different nets: neither counts
    far = [['A', '', 0, [pad(1, 0, 0, 5)], []], ['B', '', 0, [pad(1, 700, 0, 6)], []]]
    assert ln.tie(('GND', 160, 0, 2, (160, -80, 650, 0)), far) is None

@pytest.mark.skipif(SKIP, reason='needs build/boards.json and the ReAmiga sources')
def test_the_12_volt_rails_again_from_the_raw_pads():
    """Each new rail name held against the board's own pads, without the tool: the 1488's negative supply comes from -12V
    and its positive one from +12V, through at most a diode, and the two sides of a filter never share a net."""
    import json
    with open(os.path.join(ROOT, 'build', 'boards.json'), encoding='utf8') as f: B = {b['id']: b for b in json.load(f)}
    seen = 0
    for bid in sorted(b for b in B if b.startswith(('rea1200', 'a1200-clone', 'rea3000'))):
        b = B[bid]; name = {n: v[0] for n, v in net_names.load(ROOT, bid, b['nets'], b['parts']).items()}
        u = next(p for p in b['parts'] if p[1] == '1488'); at = {a[0]: a for a in u[3]}   # here the file order is the pin order: pin 7 is on ground
        assert name[at['7'][8]] == 'GND', bid
        for pin, rail in (('14', '+12V'), ('1', '-12V')):
            n = at[pin][8]; far = {a[8] for p in b['parts'] if p[1] == '1N4001' and n in {x[8] for x in p[3]} for a in p[3]} | {n}
            assert rail in {name.get(x) for x in far}, f'{bid} {rail}'
            assert {'+12V': '-12V', '-12V': '+12V'}[rail] not in {name.get(x) for x in far}; seen += 1
        for p in b['parts']:
            if p[0].startswith('LF1') and p[3][0][8] != p[3][1][8]:
                a, c = sorted((name[x[8]] for x in p[3]), key=len); assert c == a + ' IN', f'{bid} {p[0]}'
    assert seen == 18
    assert not [v for v in net_names.load(ROOT, 'recd32', B['recd32']['nets']).values() if v[0].endswith(' IN')]   # its filters have one pad each in the data
