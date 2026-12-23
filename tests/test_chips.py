"""Pin roles (chips/*.yaml, tools/chips.py): right in themselves, and given only where the board bears them out."""
import copy, json, os, re, sys
import pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, 'tools'))
import chips, pinouts

DEFS, MATCH, SRC = chips.load(ROOT)
DIRS = {'in', 'out', 'both', 'tri', 'oc', 'oe', 'supply', 'passive', 'nc', 'unknown'}
BOARDS = {b['id']: b for b in json.load(open(os.path.join(ROOT, 'build', 'boards.json'), encoding='utf8'))}

def data(bid): return json.load(open(os.path.join(ROOT, 'web', 'public', 'data', bid + '.json'), encoding='utf8'))

def test_definitions():
    for k, c in DEFS.items():
        assert list(sorted(c['pins'])) == list(range(1, len(c['pins']) + 1)), k
        assert all(p[1] in DIRS for p in c['pins'].values()), k
        assert all(s in SRC for s in c['src']), k
        assert sum(p[1] == 'supply' for p in c['pins'].values()) >= 2, k
    assert {r['chip'] for r in MATCH} <= set(DEFS)

@pytest.mark.parametrize('value, key', [('74F245, SOIC package', '74245'), ('74LS74A', '7474'), ('7407, SOIC package', '7407'), ('FCT245T', '74245'), ('LS38', '7438'),
                                        ('74LS125A, SOIC package', '74125'), ('74LVC07APW_118', '7407'), ('SN74ABT16245ADGGR', None), ('8374 Alice', None), ('F0131', None), ('27C400', None), ('72F125', None)])
def test_family(value, key): assert chips.family(value) == key

@pytest.mark.parametrize('key, out, frm, by', [('7400', 3, [1, 2], []), ('74244', 18, [2], [1]), ('74244', 9, [11], [19]), ('74245', 18, [2], [1, 19]), ('74245', 2, [18], [1, 19]), ('74157', 4, [2, 3], [1, 15]),
                                               ('74258', 9, [11, 10], [1, 15]), ('74373', 19, [18], [1, 11]), ('74174', 2, [3], [1, 9]), ('1489', 3, [1], [2]), ('1488', 11, [12, 13], []), ('vidiot', 7, [3, 4, 5, 6], []),
                                               ('MAX232', 14, [11], []), ('LM358', 1, [2, 3], []), ('Bt101', 26, [8, 9, 10, 11, 35, 36, 37, 38], [7, 16, 30]), ('ADV7120', 39, [43, 44, 1, 2, 3, 4, 5, 6], [15, 26, 27]), ('4066', 1, [2], [13]),
                                               ('74521', 19, [2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13, 14, 15, 16, 17, 18], [1]), ('74841', 23, [2], [1, 13]), ('74543', 22, [3], [11, 13, 14]), ('74543', 3, [22], [1, 2, 23]),
                                               ('74646', 20, [4], [1, 2, 3, 21]), ('7416543', 52, [5], [1, 2, 3]), ('7416245', 47, [2], [1, 48]), ('pal-a4000d-u901', 14, [1, 3, 4, 5, 6], [3, 4, 5, 6, 15]),
                                               ('pal-a4000d-u902', 17, [5, 6, 13, 14, 15, 16, 18], [1, 11]), ('pal-a4000d-u212', 19, [3, 10, 11, 16, 2, 9], [13])])
def test_makes(key, out, frm, by):
    f, b = chips.makes(DEFS[key])[out]; assert (sorted(f), sorted(b)) == (sorted(frm), sorted(by))

@pytest.mark.parametrize('key, page, box', [('8520-44', 8, (330, 120, 480, 470)), ('8364-52', 6, (270, 300, 376, 595)), ('8373-52', 5, (260, 235, 372, 500))])
def test_plcc_pins_are_as_the_a600_sheet_prints_them(key, page, box):
    """The number stands outside the symbol, the name just inside it, on one line."""
    pdf = os.path.join(ROOT, 'sources', 'schematics', 'A600_R2.pdf')
    if not os.path.exists(pdf): pytest.skip('the schematic is not fetched')
    words = [w for w in pinouts.page_words(pdf, page) if box[0] <= w[0] <= box[2] and box[1] <= w[1] <= box[3]]
    seen = {}
    for n in words:
        if not re.fullmatch(r'\d+', n[4]): continue
        for w in words:
            if re.fullmatch(r'_?[A-Z][A-Za-z0-9]*', w[4]) and abs(w[1] - n[1] - 2) < 1.2 and (0 < w[0] - n[0] < 13 or 0 < n[0] - w[0] < 18.5): seen.setdefault(int(n[4]), set()).add(w[4])
    same = {'SP': 'S', 'CNT': 'C', '_FLAG': '_F', 'TOD': 'TICK', 'R/_W': '_W', '_CSYNC': 'BLANK'}   # the sheet calls Denise's sync input BLANK; its signal is _CSYNC
    pins = {n: same.get(p[0], p[0]).upper() for n, p in DEFS[key]['pins'].items() if p[1] not in ('nc', 'supply')}
    read = {n: {x.upper() for x in seen.get(n, ())} for n in pins}
    wrong = {n: (pins[n], read[n]) for n in pins if read[n] and pins[n] not in read[n]}
    assert not wrong; assert sum(bool(r) for r in read.values()) >= 0.9 * len(pins), {n for n in pins if not read[n]}

def test_alice_is_as_the_a1200_sheet_prints_it():
    """Beside a side pin its number stands on the name's line; under a bottom pin, in the name's column."""
    pdf = os.path.join(ROOT, 'sources', 'schematics', 'A1200_R2.pdf')
    if not os.path.exists(pdf): pytest.skip('the schematic is not fetched')
    words = [w for w in pinouts.page_words(pdf, 3) if 730 <= w[0] <= 870 and 55 <= w[1] <= 450]; read = {}
    for n in words:
        if re.fullmatch(r'\d+', n[4]): read.update({int(n[4]): w[4].upper() for w in words if not w[4].isdigit() and w[4] not in ('U2', '8374', 'ALICE') and
            (abs(w[1] - n[1] - 2) < 1.2 and -23 < w[0] - n[0] < 13 or abs(w[0] - n[0] - 2) < 1.2 and 0 < n[1] - w[1] < 25)})
    pins = {n: p[0].upper() for n, p in DEFS['8374']['pins'].items() if p[1] != 'supply'}
    assert {n: x for n, x in read.items() if pins.get(n) != x} == {}
    assert set(pins) - set(read) == {24, 53, 55}   # not used on the A1200, so not on its sheet

def test_locating_pegs_are_no_pins():
    """Some data numbers a PLCC's pegs after its last pin. A numbered pad on a net is a pin, and then it is another chip."""
    d = data('a600-r2a'); part = next(p for p in d['parts'] if p[0] == 'U5'); assert len(part[3]) == 87
    assert [n for _, n in chips.pins_of(part[3])] == [87, 86, 85, 84]
    wired = copy.deepcopy(part[3]); next(a for a in wired if a[0] == '86')[8] = 5
    assert [n for _, n in chips.pins_of(wired)] == [87, 86]
    small = [[str(i), 0, 0, 1, 1, 0, 1, 0, -1] for i in range(1, 17)]; assert [n for _, n in chips.pins_of(small)] == [16]

@pytest.mark.parametrize('value', ['AA-GAYLE', 'f023a AA Gayle', 'f0022x AA Gayle'])
def test_the_a1200s_gayle_is_not_the_a600s(value): assert chips.which(value, 84, DEFS, MATCH) == 'aa-gayle'   # other signals on some of its pins

@pytest.mark.parametrize('bid, ref, key', [('a4000', 'U460', 'ADV7120'), ('a4000t-r4', 'U460', 'Bt101'), ('a1200-r2b', 'U30', 'Bt101'), ('cd32-r3', 'U30', 'Bt101')])
def test_the_board_tells_the_two_video_dacs_apart(bid, ref, key):
    """The ADV7120 has another pin order than the Bt101 in the same package: named as the other one, it is refused."""
    d = data(bid)
    for k in ('Bt101', 'ADV7120'):
        on, refused = chips.roles({**d, 'parts': [[p[0], k, *p[2:]] if p[0] == ref else p for p in d['parts']]}, DEFS, MATCH, d['power'])
        assert (on.get(ref) == k) == (k == key) and (ref in refused) == (k != key)

def test_buster_sits_on_the_a2000s_own_nets():
    """Every pin's name is the net the board has it on, but for the supplies, the tests and the two through a resistor."""
    d = data('a2000'); on, _ = chips.roles(d, DEFS, MATCH, d['power']); assert on['U800'] == '5721'
    pads = {int(a[0]): d['nets'][a[8]] for p in d['parts'] if p[0] == 'U800' for a in p[3]}
    same = {n for n, v in DEFS['5721']['pins'].items() if re.sub('^_?B(?=A[S12]|[LU]DS|RST)', lambda m: m[0][:-1], pads[n]) == v[0]}
    assert set(range(1, 49)) - same == {22, 25, 43, 44, 47, 48}
    assert DEFS['5721']['pins'][44][1] == 'unknown'

@pytest.mark.parametrize('bid, ref, key, other', [
    ('a4000', 'U150', 'fat-gary', {8: '_INTENA', 36: '_KBRST', 43: 'CPUCLKB', 45: '_SCSI', 49: '_RAMSLOT', 50: '_RTCW', 52: '_RTCR', 53: '_ROMEN', 56: '_FAIL', 60: '_BLIT', 61: '_BLISS', 69: '+5V', 70: 'CLK90B'}),
    ('a4000', 'U890', 'ramsey', {7: '_WAIT', 8: 'SIZ0', 9: 'SIZ1', 10: 'CPUCLKA', 15: '_FAIL', 63: 'CLK90A'}),
    ('a4000', 'U700', 'fat-buster', {11: '_CCS', 29: '_IORST', 30: 'CPUCLKB', 31: 'E7M', 32: 'ECDAC', 41: 'EA_1', 47: '_CACHE', 58: 'CLK90B'})])
def test_the_big_chips_sit_on_the_a4000s_own_nets(bid, ref, key, other):
    """Every pin's name is the net the board has it on, but for the supplies, nets without a name and the ones listed, which the board calls something else."""
    d = data(bid); on, _ = chips.roles(d, DEFS, MATCH, d['power']); assert on[ref] == key
    pads = {int(a[0]): d['nets'][a[8]] for p in d['parts'] if p[0] == ref for a in p[3] if a[8] >= 0}; plain = lambda s: re.sub('[_/]', '', s)
    assert {n: pads[n] for n, v in DEFS[key]['pins'].items() if v[1] != 'supply' and n in pads and not re.match(r'N\$|Net-', pads[n]) and plain(pads[n]) != plain(v[0])} == other

def test_bridgette_moves_the_data_and_is_only_told_how():
    """Three data buses, each bit on its own net of the A4000; everything else is an input."""
    d = data('a4000'); pads = {int(a[0]): d['nets'][a[8]] for p in d['parts'] if p[0] == 'U250' for a in p[3] if a[8] >= 0}
    c = DEFS['bridgette']['pins']; bus = {'CD': 'DRD_', 'PD': 'D_'}
    assert sorted(v[0] for v in c.values() if v[1] == 'both') == sorted([f'{b}{i}' for b in ('CD', 'PD') for i in range(32)] + [f'XD{i}' for i in range(16)])
    for n, (name, way, _) in c.items():
        if way == 'both' and name[:2] in bus: assert pads[n] == bus[name[:2]] + name[2:]
        elif way not in ('both', 'supply'): assert way == 'in', name

def test_the_8375_is_not_wired_like_the_8372():
    """Commodore bonded the 8375 out in several ways: the A500+'s has its clocks and DRAM address a pin lower than the A2000's Agnus."""
    a, b = DEFS['8375']['pins'], DEFS['8372']['pins']; assert (a[42][0], b[43][0], a[35][0], b[35][0]) == ('MA0', 'DRA0', 'A20', 'XCLK')
    for bid in ('a500p', 'a600-r2a'):
        d = data(bid); on, _ = chips.roles(d, DEFS, MATCH, d['power']); assert on['U2'] == '8375'
    assert chips.which('AGNUS8372', 84, DEFS, MATCH) == '8372'

@pytest.mark.parametrize('ref, value', [('U110', 'fat-gary'), ('U700', 'fat-buster'), ('U890', 'ramsey'), ('U802', 'super-dmac')])
def test_pads_in_file_order_get_no_pin_roles(ref, value):
    d = data('rea3000'); on, refused = chips.roles(d, DEFS, MATCH, d['power']); assert ref not in on and refused[ref].startswith(value)

@pytest.mark.parametrize('value, pads, key', [('IC, LSI, FAT BUSTER, F0131', 84, 'fat-buster'), ('BUSTER5721', 48, '5721'), ('IC, LSI, FAT GARY, FOO8B', 84, 'fat-gary'), ('IC, FAT RAMSEY, F012G', 84, 'ramsey')])
def test_the_same_name_in_another_package_is_another_chip(value, pads, key): assert chips.which(value, pads, DEFS, MATCH) == key

def pads_of(d, ref): return {int(a[0]): d['nets'][a[8]] for p in d['parts'] if p[0] == ref for a in p[3] if a[8] >= 0}

@pytest.mark.parametrize('key', [k for k, c in DEFS.items() if 'places' in c])
def test_a_programmed_chip_fits_every_place_it_is_given(key):
    """Its place is all that says which PAL it is, so each must be there and bear it out; where the board names its nets, they are the chip's own names (ED_8 on EAD24_ED8)."""
    plain = lambda s: re.sub(r'^(PLD|Z)_|[_/]', '', s.rsplit('/', 1)[-1])
    for bid, ref in DEFS[key]['places'].items():
        d = data(bid); on, refused = chips.roles(d, DEFS, MATCH, d['power']); assert on.get(ref) == key, (bid, refused.get(ref))
        nets = pads_of(d, ref); named = {n: v[0] for n, v in DEFS[key]['pins'].items() if v[0] and v[1] != 'supply' and n in nets and not re.match(r'(.*/)?(N\$|Net-|FB\d)', nets[n])}
        if len(named) >= 8: assert sum(plain(nets[n]) in plain(v) for n, v in named.items()) >= len(named) / 2, (bid, ref)

@pytest.mark.parametrize('bid, ref, key, pins', [
    ('a4000', 'U212', 'pal-a4000d-u212', {3: '_CCCAS', 7: '_UUDS', 9: 'C3', 11: '_CDAC', 27: '_CCRAS'}), ('a4000', 'U902', 'pal-a4000d-u902', {17: '_IOR', 18: '_IOW', 9: '_IDE_INT'}),
    ('a4000t-r4', 'P652', 'pal-a4000t-p652', {3: '_ACCESS'}), ('a1200-r2b', 'XU1', 'pal-a1200-xu1', {3: '_ROMEN', 15: 'XRDY', 19: '_ROMOE'}), ('rea4091-r4', 'U300', '53C710', {})])
def test_named_pins_sit_on_their_nets(bid, ref, key, pins):
    d = data(bid); on, _ = chips.roles(d, DEFS, MATCH, d['power']); assert on[ref] == key; nets = pads_of(d, ref)
    for n, name in pins.items(): assert DEFS[key]['pins'][n][0] == name == nets[n]

def test_a_pal_is_known_by_its_place_only():
    assert chips.which('16L8', 20, DEFS, MATCH) is None and chips.which('16L8', 20, DEFS, MATCH, ('a500p', 'U901')) is None
    assert chips.which('', 20, DEFS, MATCH, ('a4000', 'U901')) == 'pal-a4000d-u901' and chips.which('', 24, DEFS, MATCH, ('a4000', 'U901')) is None

@pytest.mark.parametrize('bid, ref, key, agnd', [('rea1200-r14', 'U50', 'AD724', 2), ('cd32-r3', 'U31', 'LC78835', 22)])
def test_a_chip_on_its_own_analogue_ground(bid, ref, key, agnd):
    """Its supply is known by the capacitor to that ground; without the capacitors nothing says so, and the chip is refused."""
    d = data(bid); on, _ = chips.roles(d, DEFS, MATCH, d['power']); assert on[ref] == key
    bare = {**d, 'parts': [p for p in d['parts'] if not re.match(r'X?C\d', p[0])]}
    assert ref in chips.roles(bare, DEFS, MATCH, d['power'])[1]

# XU1 is an option Commodore added beside U37 on the A1200 Rev 2B: either one makes _CB_ENA (its sheet 11, and the PAL's own equations).
EITHER = {('a1200-r2b', '_CB_ENA'): ['U37.8', 'XU1.13']}

# Their supply pins lie the same turned round, so the supplies cannot tell. A turned 16543 is the same chip again; in a turned
# 16245 only the direction and enable pins change places, so where a board has one, its signals are looked at here.
ROUND = {'7416543', '7416245'}

def test_a_16_bit_chip_turned_round_has_the_same_ways():
    for k, half in (('7416543', 28), ('7416245', 24)):
        t = lambda n: (n + half - 1) % (2 * half) + 1; m = chips.makes(DEFS[k])
        assert {t(o): (sorted(map(t, a)), sorted(map(t, b))) for o, (a, b) in m.items()} == {o: (sorted(a), sorted(b)) for o, (a, b) in m.items()}
    have = {(b, r) for b in BOARDS for r, k in (data(b).get('chips') or {'on': {}})['on'].items() if k == '7416245'}; assert have == {('a4092', 'U6')}
    nets = pads_of(data('a4092'), 'U6'); assert (nets[1], nets[24], nets[25], nets[48]) == ('BMASTER', 'BMASTER', 'ABOEL', 'ABOEL')   # which way; address bus output enable

def turned(p, how):
    n = len(p[3]); q = copy.deepcopy(p); f = {'turned': lambda i: (i + n // 2 - 1) % n + 1, 'mirrored': lambda i: n + 1 - i}[how]
    for a in q[3]: a[0] = str(f(int(a[0])))
    return q

@pytest.mark.parametrize('bid', sorted(BOARDS))
def test_board(bid):
    d = data(bid); called = {r: n for r, n, _ in d.get('part_names', [])}; on, _ = chips.roles(d, DEFS, MATCH, d['power'], called); got = d.get('chips') or {'on': {}}
    assert got['on'] == dict(sorted(on.items()))
    two = {d['nets'][n]: v for n, v in chips.drivers(d, on, DEFS).items() if len(v) > 1 and EITHER.get((bid, d['nets'][n])) != sorted(v)}
    assert not two, 'two chips that always drive one signal: a definition or a value is wrong'
    for how in ('turned', 'mirrored'):   # the same chips numbered wrongly are refused
        logic = [r for r, k in on.items() if re.match(r'74', k) and not (how == 'turned' and k in ROUND)]
        if not logic: continue
        bad = {**d, 'parts': [turned(p, how) if p[0] in logic else p for p in d['parts']]}
        assert not set(chips.roles(bad, DEFS, MATCH, d['power'], called)[0]) & set(logic)
