import hashlib, json, os, sys, pytest, yaml
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from manifest import load_boards, load_sets, ManifestError
from schematics import parse_words, link_counts
from fetch_schematics import fetch
from test_manifest import board, write

BBOX = """<html><body><doc>
  <page width="1190.551000" height="841.890000">
    <word xMin="864.129183" yMin="74.333377" xMax="874.041730" yMax="80.722195">+5V</word>
    <word xMin="10.0" yMin="20.0" xMax="30.0" yMax="28.0">U152</word>
  </page>
  <page width="595.276000" height="841.890000">
    <word xMin="1" yMin="2" xMax="3" yMax="4">A&amp;B</word>
  </page>
</doc></body></html>"""

def a_set(**over):
    s = dict(id='S_R1', title='S Rev 1', revision='Rev 1', url='https://www.amigawiki.org/dnl/schematics/S_R1.pdf', sha256='a' * 64,
             licence='CC BY-NC-ND 3.0', credit='amigawiki.org', credit_url='https://www.amigawiki.org/', visibility='public')
    s.update(over)
    return {k: v for k, v in s.items() if v is not None}

def test_parse_words_pages_and_boxes():
    p = parse_words(BBOX)
    assert [(x['w'], x['h']) for x in p] == [(1190.6, 841.9), (595.3, 841.9)]
    assert p[0]['words'] == [['+5V', 864.1, 74.3, 874.0, 80.7], ['U152', 10.0, 20.0, 30.0, 28.0]]
    assert p[1]['words'] == [['A&B', 1.0, 2.0, 3.0, 4.0]]

def test_real_sets_load():
    ids = [s['id'] for s in load_sets(ROOT)]
    assert 'A4000_Rb' in ids and len(ids) == len(set(ids))

@pytest.mark.parametrize('field', ['id', 'title', 'url', 'sha256', 'licence', 'credit', 'credit_url', 'visibility'])
def test_set_manifest_requires_fields(tmp_path, field):
    (tmp_path / 'schematics.yaml').write_text(yaml.safe_dump([a_set(**{field: None})]))
    with pytest.raises(ManifestError, match=field):
        load_sets(str(tmp_path))

@pytest.mark.parametrize('field,value', [('sha256', 'abc'), ('url', 'http://x/y.pdf'), ('id', '../x'), ('visibility', 'secret')])
def test_set_manifest_checks_values(tmp_path, field, value):
    (tmp_path / 'schematics.yaml').write_text(yaml.safe_dump([a_set(**{field: value})]))
    with pytest.raises(ManifestError, match=field):
        load_sets(str(tmp_path))

def test_board_schematic_must_name_a_set(tmp_path):
    (tmp_path / 'schematics.yaml').write_text(yaml.safe_dump([a_set()]))
    write(tmp_path, 'x', board(schematic={'set': 'S_R1', 'same_revision': True}))
    assert load_boards(str(tmp_path))[0]['schematic']['set'] == 'S_R1'
    write(tmp_path, 'y', board(id='y', order=2, schematic={'set': 'NOPE', 'same_revision': True}))
    with pytest.raises(ManifestError, match='NOPE'):
        load_boards(str(tmp_path))

def test_other_revision_needs_a_note(tmp_path):
    (tmp_path / 'schematics.yaml').write_text(yaml.safe_dump([a_set()]))
    write(tmp_path, 'x', board(schematic={'set': 'S_R1', 'same_revision': False}))
    with pytest.raises(ManifestError, match='note'):
        load_boards(str(tmp_path))

def test_fetch_checks_hash(tmp_path):
    body = b'%PDF-1.4 test'
    s = a_set(sha256=hashlib.sha256(body).hexdigest())
    dest, local = tmp_path / 'dest', tmp_path / 'local'
    local.mkdir()
    assert fetch(s, str(dest), str(local), download=lambda url: body) == 'downloaded'
    assert (dest / 'S_R1.pdf').read_bytes() == body
    assert fetch(s, str(dest), str(local), download=lambda url: 1 / 0) == 'present'
    (dest / 'S_R1.pdf').unlink(); (local / 'S_R1.pdf').write_bytes(body)
    assert fetch(s, str(dest), str(local), download=lambda url: 1 / 0) == 'copied'

def test_fetch_refuses_wrong_hash(tmp_path):
    s = a_set(sha256='0' * 64)
    with pytest.raises(ValueError, match='SHA-256'):
        fetch(s, str(tmp_path / 'd'), str(tmp_path), download=lambda url: b'something else')
    assert not (tmp_path / 'd' / 'S_R1.pdf').exists()

def test_link_counts():
    pages = [{'w': 1, 'h': 1, 'words': [['U1', 0, 0, 1, 1], ['C3', 0, 0, 1, 1]]}, {'w': 1, 'h': 1, 'words': [['U1', 0, 0, 1, 1]]}]
    assert link_counts(['U1', 'C3', 'R9'], pages) == (2, 3)

DATA = os.path.join(ROOT, 'web', 'public', 'data')
# Measured 16 December 2026. The ReAmiga boards are linked to Commodore sheets that are not their revision: the remakes
# add parts, and the A1200 sheets do not label the E-numbered EMI filter parts one by one (184 of the clone's 601).
# Chris's original boards (measured the same day) are linked to the nearest revision's sheets, and his parts lists add
# board-level parts the sheets do not label (E-numbered filters, test points, a few with suffixed references).
FLOOR = {'a4000': 1, 'rea1200': 0.45, 'a1200': 0.55, 'recd32': 0.6, 'a500-r8a': 0.7, 'a600-r2a': 0.6, 'a4000-r2': 0.97,
         'a4000-rb-chris': 0.97, 'a4000t-r4': 0.95, 'cd32-r3': 0.7, 'cd32-r41': 0.7,
         'a4092': 0}   # the A4092 Rev A PDF has no text layer (KiCad drew the text as strokes): shown, not searchable

@pytest.mark.skipif(not os.path.exists(os.path.join(DATA, 'sch', 'A4000_Rb.json')), reason='schematics not built')
def test_built_boards_find_their_parts_on_the_sheets():
    """Every board with a schematic finds most of its part references on it; the A4000 Rev B finds all of them."""
    for b in load_boards(ROOT):
        if 'schematic' not in b: continue
        data = json.load(open(os.path.join(DATA, b['id'] + '.json'), encoding='utf8'))
        sch = json.load(open(os.path.join(DATA, 'sch', b['schematic']['set'] + '.json'), encoding='utf8'))
        found, total = link_counts([p[0] for p in data['parts']], sch['pages'])
        assert found / total >= FLOOR.get(b['id'], FLOOR.get(b['id'].split('-')[0], 0.8)), (b['id'], found, total)

def test_empty_info_fields_are_hidden_from_pdftotext_without_moving_any_byte():
    # Poppler 26 (pdftotext -bbox) aborts on an empty /Author or /Subject, as KiCad writes them; the A4770 schematic has both.
    from schematics import hide_empty_info
    pdf = b'%PDF-1.4\n1 0 obj\n<<\n/Title (Cheetah UW)\n/Author ()\n/Subject ()\n>>\nendobj\n/Title (C1)\n'
    out = hide_empty_info(pdf)
    assert len(out) == len(pdf)
    assert b'/Author ()' not in out and b'/Subject ()' not in out
    assert b'/Title (Cheetah UW)' in out and b'/Title (C1)' in out
    assert hide_empty_info(b'%PDF-1.4\n/Author (Someone)\n') == b'%PDF-1.4\n/Author (Someone)\n'
