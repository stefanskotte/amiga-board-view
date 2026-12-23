import json, os, sys, pytest, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import net_names, net_suggest, import_names
from net_names import NetNamesError, check, check_parts, generated, nets_parts

def pad(pin, net): return [pin, 0, 0, 10, 10, 0, 0, 0, net]
# U1.3 -> Net-(D1-1) -> D1 -> _ACK -> CN1.10: one signal split by a series part. R1 sits alone on Net-(R1-1).
NETS = ['_ACK', 'Net-(D1-1)', 'Net-(R1-1)', 'GND', 'Net-(C1-1)']
PARTS = [['U1', 'CIA', 0, [pad('3', 1), pad('4', 2), pad('7', 3)], []], ['D1', '', 0, [pad('1', 1), pad('2', 0)], []],
         ['CN1', 'DB25', 0, [pad('10', 0), pad('18', 3)], []], ['R1', '1K', 0, [pad('1', 2), pad('2', 3)], []], ['C1', '', 0, [pad('1', 4)], []]]
REL = 'boards/tb/net_names.yaml'
ok = lambda e: check(e, NETS, REL, nets_parts(PARTS))

def test_generated_matches_the_viewer():
    ex = json.load(open(os.path.join(ROOT, 'tests', 'generated_names.json'), encoding='utf8'))
    assert all(generated(n) for n in ex['generated']) and not any(generated(n) for n in ex['named'])
    ts = open(os.path.join(ROOT, 'web', 'src', 'names.ts'), encoding='utf8').read()
    assert r"/^(N\$|Net-\(|unconnected-)/" in ts and net_names.GENERATED.pattern == r'^(N\$|Net-\(|unconnected-)'

def test_a_good_file_loads():
    assert ok({'Net-(R1-1)': {'name': 'XCLK', 'src': 'schematic A600 Rev 2, page 8'}}) == {2: ('XCLK', 'schematic A600 Rev 2, page 8')}
    assert ok(None) == {} and ok({}) == {}

@pytest.mark.parametrize('entries, msg', [
    ({'Net-(Z9-1)': {'name': 'X', 'src': 'measured'}}, 'unknown net "Net-(Z9-1)"'),
    ({'GND': {'name': 'X', 'src': 'measured'}}, 'already a design name'),
    ({'Net-(R1-1)': {'name': 'XCLK'}}, 'has no src'),
    ({'Net-(R1-1)': {'name': 'XCLK', 'src': ' '}}, 'has no src'),
    ({'Net-(R1-1)': {'name': 'XCLK', 'src': 'my friend'}}, 'must start with'),
    ({'Net-(R1-1)': {'name': 'XCLK', 'src': 'checked by someone' + chr(64) + 'example.org'}}, 'handle or an e-mail'),
    ({'Net-(R1-1)': {'name': 'XCLK', 'src': 'checked by bob#1234'}}, 'handle or an e-mail'),
    ({'Net-(R1-1)': {'name': '', 'src': 'measured'}}, 'has no name'),
    ({'Net-(R1-1)': {'name': 'Net-(X)', 'src': 'measured'}}, 'tool-made name'),
    ({'Net-(R1-1)': {'name': 'X', 'src': 'measured', 'split': True}}, 'unknown field'),
    ({'Net-(R1-1)': {'name': 'X', 'src': 'measured'}, 'Net-(C1-1)': {'name': 'x', 'src': 'measured'}}, 'names the same signal'),
    ({'Net-(D1-1)': {'name': '_ACK', 'src': 'measured'}}, 'names the same signal as "_ACK"'),
    ({'Net-(D1-1)': {'name': '~ACK', 'src': 'measured'}}, 'names the same signal'),          # one polarity, however it is marked
    ({'Net-(D1-1)': {'name': '_ACK (U1 - CN1)', 'src': 'measured'}}, 'CN1 as an end, but it is not on this net'),
    (['x'], 'must map'),
])
def test_a_bad_file_stops_with_its_name(entries, msg):
    with pytest.raises(NetNamesError, match=None) as e: ok(entries)
    assert str(e.value).startswith(REL + ': ') and msg in str(e.value)

def test_one_split_name_on_two_nets_stops():
    with pytest.raises(NetNamesError, match='used twice'):
        check({'Net-(R1-1)': {'name': 'X (U1 - R1)', 'src': 'measured'}, 'Net-(C1-1)': {'name': 'X (U1 - R1)', 'src': 'measured'}}, NETS, REL)

def test_a_split_signal_takes_from_to_names_and_stays_two_nets():
    got = ok({'Net-(D1-1)': {'name': '_ACK (U1 - D1)', 'src': 'schematic A600 Rev 2, page 8'}})
    assert got == {1: ('_ACK (U1 - D1)', 'schematic A600 Rev 2, page 8')}   # beside the design-named _ACK, still its own net
    assert ok({'Net-(D1-1)': {'name': 'ACK (U1 - D1)', 'src': 'measured'}})   # the other polarity is another signal
    assert ok({'Net-(R1-1)': {'name': 'STERM', 'src': 'measured'}, 'Net-(C1-1)': {'name': '_STERM', 'src': 'measured'}})

def test_part_names():
    refs = {p[0] for p in PARTS}; rel = 'boards/tb/part_names.yaml'
    assert check_parts({'U1': {'name': 'Odd CIA', 'src': 'datasheet 8520'}, 'CN1': {'name': 'Parallel port', 'src': 'schematic page 8'}}, refs, rel) == \
        {'U1': ('Odd CIA', 'datasheet 8520'), 'CN1': ('Parallel port', 'schematic page 8')}
    for e, msg in [({'R1': {'name': 'Pull-up', 'src': 'measured'}}, 'passives keep'), ({'U9': {'name': 'X', 'src': 'measured'}}, 'unknown part'),
                   ({'U1': {'name': 'X'}}, 'has no src'), ({'U1': {'name': 'CN1', 'src': 'measured'}}, "another part's reference"),
                   ({'U1': {'name': 'X', 'src': 'measured'}, 'CN1': {'name': 'x', 'src': 'measured'}}, 'both named')]:
        with pytest.raises(NetNamesError) as x: check_parts(e, refs, rel)
        assert str(x.value).startswith(rel + ': ') and msg in str(x.value)

# ---- suggestions from the schematic reader's {ref: {pin: [name, page, x, y]}}
def at(name, page=2, x=1.0, y=2.0): return [name, page, x, y]

def test_agreeing_readings_suggest_with_their_pages():
    e, c = net_suggest.suggest(NETS, PARTS, {'R1': {'1': at('XCLK')}, 'U1': {'4': at('XCLK', 5)}})
    assert e['Net-(R1-1)']['status'] == 'agreed' and e['Net-(R1-1)']['suggest'] == 'XCLK' and e['Net-(R1-1)']['pages'] == [3, 6]
    assert [x['pin'] for x in e['Net-(R1-1)']['evidence']] == ['R1.1', 'U1.4'] and c['agreed'] == 1

def test_polarity_marks_agree_and_a_pin_with_no_reading_does_not_count_against():
    e, _ = net_suggest.suggest(NETS, PARTS, {'R1': {'1': at('~XCLK')}, 'U1': {'4': at('_XCLK')}, 'C1': {'1': at('')}})
    assert e['Net-(R1-1)']['status'] == 'agreed' and e['Net-(R1-1)']['suggest'] in ('~XCLK', '_XCLK')
    e, c = net_suggest.suggest(NETS, PARTS, {})
    assert e == {} and c['none'] == 3   # every tool-named net: Net-(D1-1), Net-(R1-1), Net-(C1-1)
    e, _ = net_suggest.suggest(NETS, PARTS, {'C1': {'1': at('')}})
    assert 'Net-(C1-1)' not in e

def test_disagreeing_readings_list_all_and_suggest_nothing():
    for other in ('XCLK', 'NC', 'R1', 'E520'):   # another signal, not connected, a part's label (E520 for E520R/E520C)
        parts = PARTS + [['E520R', '', 0, [], []]]
        e, c = net_suggest.suggest(NETS, parts, {'R1': {'1': at('_XCLK')}, 'U1': {'4': at(other)}})
        assert e['Net-(R1-1)']['status'] == 'disagree' and 'suggest' not in e['Net-(R1-1)'] and len(e['Net-(R1-1)']['evidence']) == 2, other

def test_a_split_signal_is_suggested_per_net_from_to():
    # _ACK on both sides of D1: the tool net is named with its ends, the chip first; the design net keeps its name
    e, _ = net_suggest.suggest(NETS, PARTS, {'U1': {'3': at('_ACK')}, 'D1': {'1': at('_ACK')}})
    x = e['Net-(D1-1)']; assert x['status'] == 'agreed' and x['suggest'] == '_ACK (U1 - D1)' and x['split_with'] == ['_ACK']
    # two tool nets with one signal: each its own name, connector last
    nets = ['Net-(U1-3)', 'Net-(D1-2)']
    parts = [['U1', '', 0, [pad('3', 0)], []], ['D1', '', 0, [pad('1', 0), pad('2', 1)], []], ['CN7', '', 0, [pad('10', 1)], []], ['R5', '', 0, [pad('1', 1)], []]]
    e, _ = net_suggest.suggest(nets, parts, {'U1': {'3': at('_ACK')}, 'CN7': {'10': at('_ACK')}})
    assert e['Net-(U1-3)']['suggest'] == '_ACK (U1 - D1)' and e['Net-(D1-2)']['suggest'] == '_ACK (D1 - CN7)'   # R5, a passive, gives way to CN7

def test_a_split_signal_with_ends_that_cannot_be_told_is_left_open():
    nets = ['Net-(U1-3)', 'Net-(D1-2)']
    parts = [['U1', '', 0, [pad('3', 0)], []], ['D1', '', 0, [pad('1', 0), pad('2', 1)], []], ['CN7', '', 0, [pad('10', 1)], []], ['U9', '', 0, [pad('1', 1)], []]]
    e, c = net_suggest.suggest(nets, parts, {'U1': {'3': at('_ACK')}, 'CN7': {'10': at('_ACK')}})
    x = e['Net-(D1-2)']; assert x['status'] == 'needs ends' and x['suggest'] == '_ACK (?)' and x['candidates'] == ['CN7', 'D1', 'U9']
    assert e['Net-(U1-3)']['suggest'] == '_ACK (U1 - D1)' and c['needs ends'] == 1

SKIP = not os.path.exists(os.path.join(ROOT, 'build', 'boards.json')) or not os.path.exists(os.path.join(ROOT, 'sources', 'schematics', 'A600_R2.pdf'))

@pytest.mark.skipif(SKIP, reason='needs build/boards.json and the schematics')
def test_committed_suggestions_are_up_to_date():
    for bid, (text, _) in net_suggest.run(write=False).items():
        p = net_names.path(ROOT, bid, True)
        assert (open(p, encoding='utf8').read() if os.path.exists(p) else None) == text, f'{bid}: run tools/net_suggest.py'

@pytest.mark.skipif(SKIP, reason='needs build/boards.json and the schematics')
def test_a600_ack_is_not_named_from_a_filter_label():
    # On the A600 sheet the only word on the _ACK line on the CIA side (D572.1, U7.26) is the filter E520's label. Until
    # 19 December 2026 the reader took it for the net's name (a disagreeing reading here); now it never reads a part's
    # label, so that net has no reading at all, like the port side, Net-(CN7-10). Nothing is suggested on either.
    y = yaml.safe_load(open(net_names.path(ROOT, 'a600-r2a', True), encoding='utf8'))
    assert 'Net-(D572-1)' not in y and 'Net-(CN7-10)' not in y
    assert not [k for k, e in y.items() for x in e['evidence'] if x['name'].startswith('E5')]

# ---- tools/import_names.py, against a saved `gh issue list --json` answer
def test_import_names_from_issues(tmp_path):
    issues = json.load(open(os.path.join(ROOT, 'tests', 'naming_issues.json'), encoding='utf8'))
    (tmp_path / 'boards' / 'tb').mkdir(parents=True)
    (tmp_path / 'boards' / 'tb' / 'net_names.yaml').write_text('# kept as it is\nNet-(C1-1): {name: FOO, src: measured}\n')
    data = {'tb': {'id': 'tb', 'nets': NETS, 'parts': PARTS}}
    add, skip = import_names.plan(issues, str(tmp_path), [{'id': 'tb', 'name': 'Test board'}], data)
    assert [(a[2], a[3]['name'], a[3]['src']) for a in add] == [
        ('Net-(R1-1)', 'XCLK', 'issue #3 (schematic)'), ('U1', 'Odd CIA', 'issue #4 (datasheet)'), ('Net-(D1-1)', '_ACK (U1 - D1)', 'issue #7 (just know it)')]
    why = dict(skip)
    assert 'passives keep' in why[5] and 'names the same signal' in why[6] and 'neither a net nor a part' in why[8]
    assert 'unknown board' in why[9] and why[10] == 'no suggested name' and 'already has a name' in why[11]
    import_names.write(add, str(tmp_path))
    t = (tmp_path / 'boards' / 'tb' / 'net_names.yaml').read_text()
    assert t.startswith('# kept as it is\nNet-(C1-1): {name: FOO, src: measured}\n')
    assert check(yaml.safe_load(t), NETS, 'x', nets_parts(PARTS))[2] == ('XCLK', 'issue #3 (schematic)')
    assert check_parts(yaml.safe_load((tmp_path / 'boards' / 'tb' / 'part_names.yaml').read_text()), {p[0] for p in PARTS}, 'x') == {'U1': ('Odd CIA', 'issue #4 (datasheet)')}

def part_issue(n, ref, number, how='printed on the chip'):
    return {'number': n, 'title': f'Part number: Test board {ref}', 'body': f'### Board\n\nTest board (tb)\n\n### Part (its reference)\n\n{ref}\n\n### Part number\n\n{number}\n\n### How do you know? (optional)\n\n{how}\n\n### Note (optional)\n\n_No response_\n'}

@pytest.mark.parametrize('before', [None, "# kept\nsources:\n  sheet: {set: X, cite: Y}\nvalues:\n  U2: {value: 'A', from: sheet}\n"])
def test_import_part_numbers(tmp_path, before):
    (tmp_path / 'boards' / 'tb').mkdir(parents=True); f = tmp_path / 'boards' / 'tb' / 'values.yaml'
    if before: f.write_text(before)
    parts = [['U1', '', 0, [pad('1', 0)], []], ['U2', '', 0, [], []], ['U3', '74F00', 0, [], []], ['R1', '', 0, [], []]]
    data = {'tb': {'id': 'tb', 'nets': ['A'], 'parts': parts}}
    add, skip = import_names.plan([part_issue(1, 'U1', '6570'), part_issue(2, 'U1', '6571'), part_issue(3, 'U3', '74F02'), part_issue(4, 'R1', '10K'), part_issue(5, 'U9', 'X')],
                                  str(tmp_path), [{'id': 'tb', 'name': 'Test board'}], data)
    assert [(a[1], a[2], a[3]) for a in add] == [('values.yaml', 'U1', {'value': '6570', 'from': 'issues', 'issue': 1, 'how': 'printed on the chip'})]
    why = dict(skip); assert 'already has a value' in why[2] and 'already has a value' in why[3] and 'only a chip' in why[4] and 'not a part' in why[5]
    import_names.write(add, str(tmp_path)); y = yaml.safe_load(f.read_text())
    assert y['values']['U1']['value'] == '6570' and y['sources']['issues'] == {'issues': True, 'cite': 'a part number suggested on GitHub'}
    if before: assert f.read_text().startswith('# kept\n') and y['values']['U2'] == {'value': 'A', 'from': 'sheet'} and 'sheet' in y['sources']

def test_the_forms_ask_what_the_importer_reads():
    for f, want in (('name.yml', {'board', 'net', 'name', 'how', 'note'}), ('part.yml', {'board', 'net', 'number', 'how', 'note'})):
        y = yaml.safe_load(open(os.path.join(ROOT, '.github', 'ISSUE_TEMPLATE', f), encoding='utf8'))
        assert {import_names.FIELDS[b['attributes']['label']] for b in y['body'] if b['type'] != 'markdown'} == want, f
        assert y['title'].startswith(import_names.TITLES)

def test_parse_reads_the_form():
    a = import_names.parse('### Board\n\nA600 (a600-r2a)\n\n### Suggested name\n\n_ACK\n\n### How do you know? (optional)\n\n_No response_\n')
    assert a == {'board': 'A600 (a600-r2a)', 'name': '_ACK'}
