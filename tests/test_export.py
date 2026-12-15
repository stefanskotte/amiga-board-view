import gzip, json, os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from licences import licence_url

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
    assert [b['id'] for b in idx] == ['a4000', 'a500p', 'a2000']
    assert json.load(open(d / 'index.json')) == idx

@need_build
def test_index_links(out):
    idx = {b['id']: b for b in out[1]}
    assert idx['a4000']['licence_url'] == GPL
    assert idx['a4000']['source_url'] == 'https://github.com/Acill/A4000RevB'
    assert idx['a500p']['schematic_url'] is None and idx['a500p']['note'] is None
    assert set(idx['a2000']) == {'id', 'name', 'kind', 'credit', 'licence', 'licence_url', 'source_url', 'schematic_url', 'note', 'bytes'}

@need_build
def test_board_file_matches_boards_json(out):
    d, idx = out
    for b in json.load(open(BJ, encoding='utf8')):
        f = json.load(open(d / (b['id'] + '.json'), encoding='utf8'))
        assert f.pop('format') == 1 and f.pop('id') == b['id']
        assert f == {k: v for k, v in b.items() if k not in ('id', 'name', 'kind', 'src', 'lic')}
        assert next(x for x in idx if x['id'] == b['id'])['bytes'] == os.path.getsize(d / (b['id'] + '.json'))

@need_build
def test_board_files_under_3mb_gzipped(out):
    d, idx = out
    for b in idx:
        assert len(gzip.compress((d / (b['id'] + '.json')).read_bytes())) < 3_000_000, b['id']

def test_unknown_licence_fails():
    with pytest.raises(KeyError, match='Mystery 1.0'):
        licence_url('Mystery 1.0')
