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

def test_loads_the_boards_in_order():
    assert [b['id'] for b in load_boards(ROOT)] == ['a4000', 'a500p', 'a2000', 'rea1200-r10', 'rea1200-r11', 'rea1200-r12', 'rea1200-r14', 'rea1200-r141', 'rea1200-r15', 'rea1200-r17', 'a1200-clone', 'rea3000', 'rea4000cr', 'recd32', 'a500-r8a', 'a600-r2a', 'a1200-r1d1', 'a1200-r2b', 'a4000-r2', 'a4000-rb-chris', 'a4000t-r4', 'cd32-r3', 'cd32-r41', 'a2386', 'a4092', 'rea4091-r4', 'rea4091-r3', 'rea4091-mini', 'a4770', 'a3000-daughterboard']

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

ZIP = {'name': 'src', 'url': 'https://example.org/x.zip', 'sha256': 'b' * 64, 'licence': 'open'}

def test_a_source_can_be_a_zip_pinned_by_sha256(tmp_path):
    write(tmp_path, 'x', board(sources=[ZIP]))
    assert load_boards(str(tmp_path))[0]['sources'][0]['sha256'] == 'b' * 64

@pytest.mark.parametrize('src', [{**ZIP, 'commit': 'a' * 40}, {k: v for k, v in ZIP.items() if k != 'sha256'}, {**ZIP, 'sha256': 'xyz'}])
def test_a_source_has_exactly_one_pin(tmp_path, src):
    write(tmp_path, 'x', board(sources=[src]))
    with pytest.raises(ManifestError, match='commit|sha256'):
        load_boards(str(tmp_path))

def test_a_zip_source_is_unpacked_with_nested_zips_after_its_checksum_matches(tmp_path, monkeypatch):
    import hashlib, io, zipfile, fetch_sources
    inner = io.BytesIO(); zipfile.ZipFile(inner, 'w').writestr('g/top.gtl', 'G04*')
    outer = io.BytesIO()
    with zipfile.ZipFile(outer, 'w') as z: z.writestr('B/board.lay6', 'L'); z.writestr('B/gerbers.zip', inner.getvalue())
    data = outer.getvalue()
    monkeypatch.setattr(fetch_sources, 'download', lambda url: data)
    monkeypatch.setattr(fetch_sources, 'R', str(tmp_path))
    fetch_sources.fetch({**ZIP, 'sha256': hashlib.sha256(data).hexdigest()})
    assert (tmp_path / 'sources/src/B/board.lay6').read_text() == 'L'
    assert (tmp_path / 'sources/src/B/gerbers/g/top.gtl').read_text() == 'G04*'
    with pytest.raises(SystemExit, match='sha256'):
        fetch_sources.fetch({**ZIP, 'name': 'bad', 'sha256': 'c' * 64})
    assert not (tmp_path / 'sources/bad').exists()

def test_an_unpack_that_stops_halfway_leaves_nothing_to_mistake_for_a_fetched_source(tmp_path, monkeypatch):
    import hashlib, io, zipfile, fetch_sources
    b = io.BytesIO(); zipfile.ZipFile(b, 'w').writestr('B/board.lay6', 'L'); data = b.getvalue()
    monkeypatch.setattr(fetch_sources, 'download', lambda url: data); monkeypatch.setattr(fetch_sources, 'R', str(tmp_path))
    real = fetch_sources.unpack
    def stops(body, d):   # writes one file, then the disk fills up (or Ctrl-C)
        os.makedirs(d, exist_ok=True); open(os.path.join(d, 'half'), 'w').write('x'); raise OSError('No space left on device')
    monkeypatch.setattr(fetch_sources, 'unpack', stops)
    src = {**ZIP, 'sha256': hashlib.sha256(data).hexdigest()}
    with pytest.raises(OSError): fetch_sources.fetch(src)
    assert not (tmp_path / 'sources/src').exists()
    monkeypatch.setattr(fetch_sources, 'unpack', real)
    fetch_sources.fetch(src)   # the next run fetches it again, not "already present"
    assert (tmp_path / 'sources/src/B/board.lay6').read_text() == 'L' and not (tmp_path / 'sources/src/half').exists()

def test_an_archive_cannot_write_outside_its_folder(tmp_path, monkeypatch):
    import hashlib, io, zipfile, fetch_sources
    b = io.BytesIO(); zipfile.ZipFile(b, 'w').writestr('../evil.txt', 'x'); data = b.getvalue()
    monkeypatch.setattr(fetch_sources, 'download', lambda url: data); monkeypatch.setattr(fetch_sources, 'R', str(tmp_path))
    with pytest.raises(SystemExit, match='outside'):
        fetch_sources.fetch({**ZIP, 'sha256': hashlib.sha256(data).hexdigest()})
    assert not (tmp_path / 'sources/evil.txt').exists()

SPRINT = {'source': 'src', 'path': 'B/b.lay6', 'reader': 'sprint', 'board': 'Main',
          'gerbers': {'top': 'G/t.gtl', 'bottom': 'G/b.gbl', 'inner1': 'G/1.gl2', 'inner2': 'G/2.gl3'}}

def test_a_sprint_layout_names_its_gerbers(tmp_path):
    write(tmp_path, 'x', board(layout=SPRINT))
    assert load_boards(str(tmp_path))[0]['layout']['gerbers']['top'] == 'G/t.gtl'

@pytest.mark.parametrize('layout', [
    {**SPRINT, 'gerbers': {'top': 'G/t.gtl'}},                       # no bottom
    {**SPRINT, 'gerbers': {'top': 'G/t.gtl', 'bottom': 'b', 'inner9': 'x'}},
    {k: v for k, v in SPRINT.items() if k != 'gerbers'},
    {**SPRINT, 'reader': 'eagle'},
    {**SPRINT, 'board': 3},
    {'source': 'src', 'path': 'x.kicad_pcb', 'reader': 'kicad', 'gerbers': {'top': 'a', 'bottom': 'b'}},
])
def test_layout_fields_are_checked(tmp_path, layout):
    write(tmp_path, 'x', board(layout=layout))
    with pytest.raises(ManifestError, match='layout'):
        load_boards(str(tmp_path))

def test_silk_field_paths(tmp_path):
    write(tmp_path, 'ok', board(id='ok', silk={'top': 'g.zip:f.gto', 'bottom': 'b.gbo', 'copper': 'c.gtl'}))
    assert load_boards(str(tmp_path))[0]['silk']['top'] == 'g.zip:f.gto'
    write(tmp_path, 'nt', board(id='nt', order=2, silk={'bottom': 'b.gbo', 'copper': 'c.gtl'}))
    with pytest.raises(ManifestError, match='"silk" needs'): load_boards(str(tmp_path))

def test_silk_source_must_be_listed(tmp_path):
    write(tmp_path, 'ns', board(id='ns', silk={'top': 't', 'bottom': 'b', 'copper': 'c', 'source': 'elsewhere'}))
    with pytest.raises(ManifestError, match='elsewhere'): load_boards(str(tmp_path))

def test_mask_field_needs_silk_and_both_faces(tmp_path):
    silk = {'top': 'g.zip:f.gto', 'bottom': 'b.gbo', 'copper': 'c.gtl'}
    write(tmp_path, 'ok', board(id='ok', silk=silk, mask={'top': 'g.zip:f.gts', 'bottom': 'b.gbs'}))
    assert load_boards(str(tmp_path))[0]['mask']['top'] == 'g.zip:f.gts'
    write(tmp_path, 'nb', board(id='nb', order=2, silk=silk, mask={'top': 'f.gts'}))
    with pytest.raises(ManifestError, match='"mask" needs "top" and "bottom"'): load_boards(str(tmp_path))
    import shutil; shutil.rmtree(tmp_path / 'boards' / 'nb')
    write(tmp_path, 'ns', board(id='ns', order=3, mask={'top': 'f.gts', 'bottom': 'b.gbs'}))
    with pytest.raises(ManifestError, match='needs a "silk"'): load_boards(str(tmp_path))
