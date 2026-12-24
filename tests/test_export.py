import gzip, json, os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from licences import licence_url
from packages import CHIP_KINDS

BJ = os.path.join(ROOT, 'build', 'boards.json')
need_build = pytest.mark.skipif(not os.path.exists(BJ), reason='run tools/convert.py first')
GPL = 'https://www.gnu.org/licenses/gpl-3.0.html'

@pytest.fixture(scope='module')
def out(tmp_path_factory):
    from export_data import export
    d = tmp_path_factory.mktemp('data')
    return d, export(ROOT, str(d))

@need_build
def test_index_in_manifest_order(out):
    d, idx = out
    assert [b['id'] for b in idx] == ['a4000', 'a500p', 'a2000', 'rea1200-r10', 'rea1200-r11', 'rea1200-r12', 'rea1200-r14', 'rea1200-r141', 'rea1200-r15', 'rea1200-r17', 'a1200-clone', 'rea3000', 'rea4000cr', 'recd32', 'a500-r8a', 'a600-r2a', 'a1200-r1d1', 'a1200-r2b', 'a4000-r2', 'a4000-rb-chris', 'a4000t-r4', 'cd32-r3', 'cd32-r41', 'a2386', 'a4092', 'rea4091-r4', 'rea4091-r3', 'rea4091-mini', 'a4770', 'a3000-daughterboard']
    assert json.load(open(d / 'index.json')) == idx

@need_build
def test_index_links(out):
    idx = {b['id']: b for b in out[1]}
    assert idx['a4000']['licence_url'] == GPL
    assert idx['a4000']['source_url'] == 'https://github.com/Acill/A4000RevB'
    assert idx['a500p']['schematic_url'] is None and idx['a500p']['note'] is None
    assert set(idx['a2000']) == {'id', 'name', 'kind', 'credit', 'licence', 'licence_url', 'source_url', 'schematic_url', 'note', 'silkscreen', 'exposed', 'bytes', 'schematic', 'ports'}
    assert idx['a2000']['silkscreen'] == 'amiga2000-F_SilkS.gbr and amiga2000-B_SilkS.gbr from rhaamo_a2000' and idx['a500p']['silkscreen'] is None
    assert idx['a2000']['exposed'] == 'amiga2000-F_Mask.gbr and amiga2000-B_Mask.gbr from rhaamo_a2000' and idx['a500p']['exposed'] is None
    assert idx['a2000']['ports'] is True and idx['a500-r8a']['ports'] is False   # for the start page's badge
    assert idx['a4000']['schematic'] == {'set': 'A4000_Rb', 'same_revision': True}
    assert idx['a500p']['schematic']['same_revision'] is False and 'Rev 6' in idx['a500p']['schematic']['note']

@need_build
def test_board_file_matches_boards_json(out):
    d, idx = out
    for b in json.load(open(BJ, encoding='utf8')):
        f = json.load(open(d / (b['id'] + '.json'), encoding='utf8'))
        assert f.pop('format') == 1 and f.pop('id') == b['id']
        f.pop('power'); f.pop('pinouts', None); f.pop('models', None); f.pop('chips', None)
        for k in ('net_names', 'suggest', 'suggest_same_revision', 'part_names', 'packs', 'no_volts'): f.pop(k, None)   # from boards/<id>/*.yaml, not boards.json
        added = {r for r, _, _ in f.pop('added_values', [])}   # values.yaml: the only change to the parts
        was = {p[0]: p for p in b['parts']}
        for p in f['parts']:
            if p[0] not in added: continue
            p[1] = ''   # and the 3D shape of a chip whose added value says what it is (packages.set_chip)
            if len(p) > 5 and p[5] and p[5] != was[p[0]][5]:
                assert p[5][7] == 'chip' and p[5][8] in CHIP_KINDS, p; p[5] = was[p[0]][5]
        assert f == {k: v for k, v in b.items() if k not in ('id', 'name', 'kind', 'src', 'lic', 'silkscreen_from', 'exposed_from')}
        assert next(x for x in idx if x['id'] == b['id'])['bytes'] == os.path.getsize(d / (b['id'] + '.json'))

@need_build
def test_suggestions_go_to_the_board_file_not_boards_json(out):
    d, _ = out
    f = json.load(open(d / 'a1200-r2b.json', encoding='utf8'))
    assert f['suggest_same_revision'] is False and any(s[1] == '_DS' for s in f['suggest'])
    assert all('suggest' not in b for b in json.load(open(BJ, encoding='utf8')))

@need_build
def test_added_part_values_go_to_the_board_file_with_their_source(out):
    d, idx = out
    f = json.load(open(d / 'a1200-r2b.json', encoding='utf8'))
    parts = {p[0]: p for p in f['parts']}
    u2 = next(a for a in f['added_values'] if a[0] == 'U2')
    assert parts['U2'][1] == '8374 Alice (AA Agnus)' and 'Commodore schematic A1200 Rev 2' in u2[1] and 'none differ' in u2[2]
    assert parts['U49'][1] == ''   # no part with its three pads to compare with: left blank
    u4 = next(a for a in f['added_values'] if a[0] == 'U4'); assert parts['U4'][1] == '4203 Lisa (AA Denise)' and 'read by eye' in u4[2]
    assert all(p[1] == '' for p in next(b for b in json.load(open(BJ, encoding='utf8')) if b['id'] == 'a1200-r2b')['parts'] if p[0] == 'U2')
    i = {b['id']: b for b in idx}
    assert i['a1200-r2b']['values'] == {'count': len(f['added_values']), 'from': ['Commodore schematic A1200 Rev 2 (AmigaWiki)']}
    assert 'values' not in i['a4000'] and 'added_values' not in json.load(open(d / 'a4000.json', encoding='utf8'))

def test_a_bad_values_file_stops_the_export(tmp_path, monkeypatch):
    import part_values, export_data
    real = part_values.load
    monkeypatch.setattr(part_values, 'load', lambda r, i: {**real(r, i), 'values': {'U2': {'value': 'Lisa', 'from': 'sheet'}}} if i == 'a1200-r2b' else real(r, i))
    with pytest.raises(part_values.PartValuesError, match='a1200-r2b/values.yaml: U2'):
        export_data.export(ROOT, str(tmp_path))

@need_build
def test_board_files_under_3mb_gzipped(out):
    d, idx = out
    for b in idx:
        assert len(gzip.compress((d / (b['id'] + '.json')).read_bytes())) < 3_000_000, b['id']

def test_unknown_licence_fails():
    with pytest.raises(KeyError, match='Mystery 1.0'):
        licence_url('Mystery 1.0')

POWER = {'a4000': ['GND', '+5V', '+12V', '-5V', '-12V', '+5V_USER', '+12V_USER', '-12V_USER', 'AUDIO', '+AVID'],
         'a500p': ['GND', 'VCC', 'GNDA', '+12V', '-12V', 'VDDA'],
         'a2000': ['GND', '+5V', '+12V', '-5V', '-12V', 'GND_AUDIO', '+5V_USER', '+12V_USER', '-12V_USER']}

@need_build
def test_power_nets_exported(out):
    d, _ = out
    for bid, names in POWER.items():
        f = json.load(open(d / (bid + '.json'), encoding='utf8'))
        assert [f['nets'][i] for i in f['power']] == names, bid

@need_build
def test_a_copper_only_board_leaves_out_its_inner_plane_nets(out):
    d, _ = out
    for bid in ('rea1200-r17', 'rea3000', 'rea4000cr', 'recd32'):
        f = json.load(open(d / (bid + '.json'), encoding='utf8'))
        assert f['copper_only'] and f['power'] and f['power'] == f['plane_nets'], bid

@need_build
def test_unknown_power_net_fails(tmp_path, monkeypatch):
    import export_data, manifest
    real = manifest.load_boards
    def fake(root):
        bs = real(root); bs[0]['power_nets'] = ['GND', 'NO_SUCH_NET']; return bs
    monkeypatch.setattr(export_data, 'load_boards', fake)
    with pytest.raises(ValueError, match='a4000.*NO_SUCH_NET'):
        export_data.export(ROOT, str(tmp_path))

@need_build
def test_unknown_no_volts_signal_fails(tmp_path, monkeypatch):
    import export_data, manifest
    real = manifest.load_boards
    def fake(root):
        bs = real(root); bs[0]['no_volts'] = ['NO_SUCH_NET']; return bs
    monkeypatch.setattr(export_data, 'load_boards', fake)
    with pytest.raises(ValueError, match='a4000.*no_volts NO_SUCH_NET'):
        export_data.export(ROOT, str(tmp_path))

@need_build
def test_pinouts_exported_with_their_sources(out):
    d, _ = out
    f = json.load(open(d / 'a4000.json', encoding='utf8'))['pinouts']
    cn300 = next(p for p in f['ports'] if p['ref'] == 'CN300')
    assert cn300['port'] == 'serial-db25' and cn300['connector'] == {'type': 'dsub', 'pins': 25, 'gender': 'male'}
    assert cn300['pins'][1][:2] == ['2', 'TXD'] and cn300['pins'][1][6] == 'agree'
    assert all(s in f['sources'] for p in f['ports'] for pin in p['pins'] for s in pin[4])

@need_build
def test_a_port_names_the_schematic_its_pin_names_come_from(out):
    d, idx = out
    f = json.load(open(d / 'a600-r2a.json', encoding='utf8'))['pinouts']
    cn7 = next(p for p in f['ports'] if p['ref'] == 'CN7')
    assert cn7['sheet'] == {'page': 8, 'title': 'A600 Rev 2', 'same_revision': False}
    assert next(p for p in cn7['pins'] if p[0] == '14')[8] == '_AUTO'
    assert next(b for b in idx if b['id'] == 'a600-r2a')['ports']

def test_an_unexplained_pinout_mismatch_stops_the_export(tmp_path, monkeypatch):
    import pinouts, export_data
    real = pinouts.load_board
    monkeypatch.setattr(pinouts, 'load_board', lambda r, i: {**real(r, i), 'known': {}} if i == 'a4000' else real(r, i))
    with pytest.raises(ValueError, match='CN300 pin 9'):
        export_data.export(ROOT, str(tmp_path))

@need_build
def test_boards_with_3d_models_get_their_meshes_and_credits(out):
    d, idx = out
    meshes = json.load(open(d / 'models.json', encoding='utf8'))
    r17 = json.load(open(d / 'rea1200-r17.json', encoding='utf8'))
    assert {m[1] for m in r17['models']} <= set(meshes)
    assert {c['by'] for c in next(x for x in idx if x['id'] == 'rea1200-r17')['models']} == {'kavanoz', 'KiCad libraries'}
    assert 'models' not in next(x for x in idx if x['id'] == 'a500p')


@need_build
def test_settling_only_on_same_revision_boards():
    """Chris's boards get the schematic's answer on each disputed pin; only those on the schematic's own revision
    (schematic.same_revision in board.yaml) may settle any."""
    import yaml
    bar = os.path.join(ROOT, 'sheet_bar.json')
    met = os.path.exists(bar) and json.load(open(bar)).get('met') is True
    boards = {b['id']: b for b in json.load(open(BJ))}
    checked = 0; same = set()
    for bid, b in boards.items():
        m = yaml.safe_load(open(os.path.join(ROOT, 'boards', bid, 'board.yaml'), encoding='utf8'))
        sc = m.get('schematic')
        if m['layout']['reader'] != 'amigapcb': continue
        if sc and sc.get('same_revision') is True: same.add(bid)
        if not sc or not os.path.exists(os.path.join(ROOT, 'sources', 'schematics', sc['set'] + '.pdf')):
            # no schematic, or its PDF is not fetched here (run tools/fetch_schematics.py): the board is built without a sheet
            assert 'sheet_same_revision' not in b and 'from_sheet' not in b, bid
            assert all(len(e) == 5 for e in b.get('disputed', [])), bid
            continue
        checked += 1
        assert b['sheet_same_revision'] is sc['same_revision'], bid
        assert all(len(e) == 6 for e in b.get('disputed', [])), bid
        if 'from_sheet' in b: assert sc['same_revision'] is True and met, bid
    if checked == 0: pytest.skip('no schematic PDF fetched: run tools/fetch_schematics.py')
    assert {'a4000t-r4', 'cd32-r3', 'a4000-rb-chris'} <= same   # the yaml files as they stand (18 December 2026)
    assert same >= {k for k, b in boards.items() if 'from_sheet' in b}

@need_build
def test_pack_wiring_goes_to_the_board_file_not_boards_json(out):
    d, _ = out
    f = json.load(open(d / 'a2000.json', encoding='utf8'))
    assert ['RP500', 'adjacent'] in [p[:2] for p in f['packs']] and all(p[2] for p in f['packs'])
    assert all('packs' not in b for b in json.load(open(BJ, encoding='utf8')))
