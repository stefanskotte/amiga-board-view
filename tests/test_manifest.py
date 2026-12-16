import os, sys, textwrap, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from manifest import load_boards, ManifestError

def board(**over):
    b = dict(id='x', order=1, name='X', kind='Remake', credit='github.com/x/x', licence='CC0',
             visibility='public', known_track_mismatches=0,
             layout={'source': 'src', 'path': 'x.kicad_pcb', 'reader': 'kicad'},
             sources=[{'name': 'src', 'url': 'https://github.com/x/x', 'commit': 'a' * 40, 'licence': 'CC0'}])
    b.update(over)
    return {k: v for k, v in b.items() if v is not None}

def write(root, folder, data):
    import yaml
    d = root / 'boards' / folder
    d.mkdir(parents=True)
    (d / 'board.yaml').write_text(yaml.safe_dump(data))

def test_loads_three_boards_in_order():
    assert [b['id'] for b in load_boards(ROOT)] == ['a4000', 'a500p', 'a2000']

def test_boards_sorted_by_order(tmp_path):
    write(tmp_path, 'a', board(id='a', order=2))
    write(tmp_path, 'b', board(id='b', order=1))
    assert [b['id'] for b in load_boards(str(tmp_path))] == ['b', 'a']

def test_private_excluded_by_default(tmp_path):
    write(tmp_path, 'pub', board(id='pub'))
    write(tmp_path, 'priv', board(id='priv', order=2, visibility='private'))
    assert [b['id'] for b in load_boards(str(tmp_path))] == ['pub']
    assert [b['id'] for b in load_boards(str(tmp_path), include_private=True)] == ['pub', 'priv']

def test_missing_field_names_file_and_field(tmp_path):
    write(tmp_path, 'bad', board(id='bad', licence=None))
    with pytest.raises(ManifestError) as e:
        load_boards(str(tmp_path))
    assert 'boards/bad/board.yaml' in str(e.value) and 'licence' in str(e.value)

def test_id_must_match_folder(tmp_path):
    write(tmp_path, 'x', board(id='other'))
    with pytest.raises(ManifestError, match='id'):
        load_boards(str(tmp_path))

def test_layout_source_must_exist(tmp_path):
    write(tmp_path, 'x', board(layout={'source': 'nope', 'path': 'x.kicad_pcb', 'reader': 'kicad'}))
    with pytest.raises(ManifestError, match='layout'):
        load_boards(str(tmp_path))

def test_visibility_values(tmp_path):
    write(tmp_path, 'x', board(visibility='secret'))
    with pytest.raises(ManifestError, match='visibility'):
        load_boards(str(tmp_path))

def test_duplicate_order_rejected(tmp_path):
    write(tmp_path, 'a', board(id='a', order=1))
    write(tmp_path, 'b', board(id='b', order=1))
    with pytest.raises(ManifestError, match='order'):
        load_boards(str(tmp_path))

def test_unknown_fix_role_rejected(tmp_path):
    write(tmp_path, 'x', board(fixes={'pad': 'scratje_a4000_pads'}))
    with pytest.raises(ManifestError) as e:
        load_boards(str(tmp_path))
    assert 'boards/x/board.yaml' in str(e.value) and 'fixes' in str(e.value) and 'pad' in str(e.value)

def test_layout_path_must_be_text(tmp_path):
    write(tmp_path, 'x', board(layout={'source': 'src', 'path': ['a', 'b'], 'reader': 'kicad'}))
    with pytest.raises(ManifestError, match='layout'):
        load_boards(str(tmp_path))

def test_duplicate_order_names_both_files(tmp_path):
    write(tmp_path, 'a', board(id='a', order=1))
    write(tmp_path, 'b', board(id='b', order=1))
    with pytest.raises(ManifestError) as e:
        load_boards(str(tmp_path))
    assert 'boards/a/board.yaml' in str(e.value) and 'boards/b/board.yaml' in str(e.value)

@pytest.mark.parametrize('commit', ['--upload-pack=touch /tmp/x', 'main', 'abc'])
def test_commit_must_be_full_sha(tmp_path, commit):
    write(tmp_path, 'x', board(sources=[{'name': 'src', 'url': 'https://github.com/x/x', 'commit': commit, 'licence': 'CC0'}]))
    with pytest.raises(ManifestError, match='commit'):
        load_boards(str(tmp_path))

@pytest.mark.parametrize('url', ['--upload-pack=x', 'ext::sh -c x', 'file:///etc', 'http://github.com/x/x'])
def test_url_must_be_https(tmp_path, url):
    write(tmp_path, 'x', board(sources=[{'name': 'src', 'url': url, 'commit': 'a' * 40, 'licence': 'CC0'}]))
    with pytest.raises(ManifestError, match='url'):
        load_boards(str(tmp_path))

def test_layout_file_must_exist(tmp_path):
    from manifest import layout_file
    b = board()
    with pytest.raises(ManifestError) as e:
        layout_file(b, str(tmp_path))
    assert 'boards/x/board.yaml' in str(e.value) and 'x.kicad_pcb' in str(e.value)
    (tmp_path / 'src').mkdir(); (tmp_path / 'src' / 'x.kicad_pcb').write_text('')
    assert layout_file(b, str(tmp_path)) == str(tmp_path / 'src' / 'x.kicad_pcb')

def test_power_nets_must_be_list_of_text(tmp_path):
    write(tmp_path, 'x', board(power_nets='GND'))
    with pytest.raises(ManifestError, match='"power_nets" must be a list of text'):
        load_boards(str(tmp_path))
    write(tmp_path, 'y', board(id='y', order=2, power_nets=['GND', 5]))
    with pytest.raises(ManifestError, match='"power_nets" must be a list of text'):
        load_boards(str(tmp_path))
