import glob, json, os, sys, pytest, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import packs
from packs import PacksError, check

PARTS = {'RP1': [str(i) for i in range(1, 11)], 'RP2': [str(i) for i in range(1, 9)], 'RP3': [str(i) for i in range(1, 10)], 'R1': ['1', '2']}
ok = lambda y, fo=False: check(y, PARTS, fo, 'boards/tb/packs.yaml')

def test_pairs():
    assert packs.pairs('adjacent', 8) == [('1', '2'), ('3', '4'), ('5', '6'), ('7', '8')]
    assert packs.pairs('opposite', 8) == [('1', '8'), ('2', '7'), ('3', '6'), ('4', '5')]
    assert packs.pairs('bussed', 9) == [] and packs.pairs('terminator', 8) == [] and packs.pairs('unfitted', 8) == []

def test_a_good_file_loads_sorted():
    y = [{'refs': ['RP2', 'RP1'], 'wiring': 'adjacent', 'src': 'symbol'}, {'refs': ['RP3'], 'wiring': 'bussed', 'src': 'value'}]
    assert ok(y) == [['RP1', 'adjacent', 'symbol'], ['RP2', 'adjacent', 'symbol'], ['RP3', 'bussed', 'value']]

@pytest.mark.parametrize('y, msg', [
    ({'RP1': 'adjacent'}, 'expected a list'),
    ([{'refs': ['RP1'], 'wiring': 'sideways', 'src': 'x'}], "wiring 'sideways'"),
    ([{'refs': ['RP1'], 'wiring': 'adjacent'}], 'src is required'),
    ([{'refs': ['RP1'], 'wiring': 'adjacent', 'src': ' '}], 'src is required'),
    ([{'refs': ['RP9'], 'wiring': 'adjacent', 'src': 'x'}], 'no part RP9'),
    ([{'refs': ['RP1', 'RP1'], 'wiring': 'adjacent', 'src': 'x'}], 'RP1 is listed twice'),
    ([{'refs': ['RP3'], 'wiring': 'opposite', 'src': 'x'}], 'pins numbered 1 to an even N'),   # 9 pins: no pin pairs
    ([{'refs': ['RP1'], 'wiring': 'adjacent', 'src': 'x', 'note': 'y'}], 'refs, wiring and src only'),
])
def test_bad_files_stop_the_build(y, msg):
    with pytest.raises(PacksError, match=msg.replace('(', r'\(').replace(')', r'\)')): ok(y)

def test_file_order_pads_cannot_pair():
    with pytest.raises(PacksError, match='file order'): ok([{'refs': ['RP1'], 'wiring': 'adjacent', 'src': 'x'}], True)
    assert ok([{'refs': ['RP3'], 'wiring': 'bussed', 'src': 'x'}], True)   # saying nothing passes needs no pin numbers

def test_odd_pin_names_cannot_pair():
    with pytest.raises(PacksError, match='even N'): check([{'refs': ['X'], 'wiring': 'adjacent', 'src': 's'}], {'X': ['1', '2', 'A', '4']}, False, 'w')

def test_names_and_places():
    assert packs._by_names([('1', 'common'), ('2', 'R1')]) == 'bussed'
    assert packs._by_names([('1', 'R1.1'), ('2', 'R1.2'), ('3', 'R2.1'), ('4', 'R2.2')]) == {frozenset({'1', '2'}), frozenset({'3', '4'})}
    split = [('1', 'R1.1')] + [(str(i + 1), f'R{i}.2') for i in range(1, 10)]
    assert packs._by_names(split) == 'bussed' and packs._by_names(split[:-1] + [('10', 'R9.1')]) is None
    assert packs._by_names([('1', 'R1.1'), ('2', 'X')]) is None and packs._by_names([('1', 'R1.1')]) is None
    assert packs._by_place([('1', -1, 5), ('8', 1, 5), ('2', -1, 2), ('7', 1, 2)]) == {frozenset({'1', '8'}), frozenset({'2', '7'})}
    assert packs._by_place([('1', -1, 5), ('8', 1, 4)]) is None

BUILT = os.path.exists(os.path.join(ROOT, 'build', 'boards.json'))

@pytest.mark.skipif(not BUILT, reason='needs build/boards.json')
def test_every_committed_file_loads():
    B = {b['id']: b for b in json.load(open(os.path.join(ROOT, 'build', 'boards.json'), encoding='utf8'))}
    files = glob.glob(os.path.join(ROOT, 'boards', '*', 'packs.yaml'))
    assert files
    for f in files:
        bid = os.path.basename(os.path.dirname(f)); b = B[bid]
        assert packs.load(ROOT, bid, {p[0]: [q[0] for q in p[3]] for p in b['parts']}, b.get('pin_names') == 'file-order')

@pytest.mark.parametrize('bid', sorted(packs.SOURCES))
def test_entries_agree_with_the_source(bid):
    """Every pack the source tells about is listed with the wiring the source gives, and no listed pack disagrees."""
    got = packs.source_wiring(ROOT, bid)
    if got is None: pytest.skip(f'{bid}: source not fetched')
    y = yaml.safe_load(open(os.path.join(ROOT, 'boards', bid, 'packs.yaml'), encoding='utf8'))
    listed = {r: e['wiring'] for e in y for r in e['refs']}
    told = {r: w for r, (_, w) in got.items() if w is not None and r[:2] in ('RP', 'RN')}
    assert set(told) == set(listed), f'{bid}: listed {sorted(set(listed) - set(told))}, not listed {sorted(set(told) - set(listed))}'
    for r, w in told.items():
        if isinstance(w, set):
            n = 2 * len(w)
            assert listed[r] in packs.PASS and {frozenset(p) for p in packs.pairs(listed[r], n)} == w, f'{bid} {r}: {listed[r]} but the source pairs {sorted(map(sorted, w))}'
        else: assert listed[r] == w, f'{bid} {r}: {listed[r]} but the source says {w}'
