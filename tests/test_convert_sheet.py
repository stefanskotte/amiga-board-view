# convert.py reads a board's schematic PDF with schread.read_pdf. A missing pdftocairo (FileNotFoundError) or a damaged
# PDF (CalledProcessError) stops the build with the board's yaml named, as the other readers' errors do: no traceback,
# and no quiet build without the sheet (that would change the output).
import os, subprocess, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import convert, schread

SC = {'set': 'a4000t', 'same_revision': True}

def test_a_missing_pdftocairo_stops_with_the_boards_yaml_named(tmp_path, monkeypatch):
    def gone(*a, **k): raise FileNotFoundError(2, 'No such file or directory', 'pdftocairo')
    monkeypatch.setattr(schread, 'read_pdf', gone)
    with pytest.raises(SystemExit) as e: convert.read_sheet('a4000t-r4', SC, str(tmp_path / 'a4000t.pdf'), str(tmp_path))
    assert str(e.value.code).startswith('boards/a4000t-r4/board.yaml: schematic a4000t.pdf could not be read:')
    assert 'pdftocairo' in str(e.value.code)

def test_a_damaged_pdf_stops_with_the_boards_yaml_named(tmp_path, monkeypatch):
    def bad(*a, **k): raise subprocess.CalledProcessError(1, ['pdfinfo', 'a4000t.pdf'])
    monkeypatch.setattr(schread, 'read_pdf', bad)
    with pytest.raises(SystemExit) as e: convert.read_sheet('a4000t-r4', SC, str(tmp_path / 'a4000t.pdf'), str(tmp_path))
    assert str(e.value.code).startswith('boards/a4000t-r4/board.yaml: schematic a4000t.pdf could not be read:')

@pytest.mark.skipif(not all(any(os.access(os.path.join(d, t), os.X_OK) for d in os.environ.get('PATH', '').split(os.pathsep))
                            for t in ('pdfinfo', 'pdftocairo', 'pdftotext')), reason='needs poppler')
def test_a_real_damaged_pdf_stops_with_the_boards_yaml_named(tmp_path):
    pdf = tmp_path / 'a4000t.pdf'; pdf.write_bytes(b'%PDF-1.4\nnot a pdf at all\n')
    with pytest.raises(SystemExit) as e: convert.read_sheet('a4000t-r4', SC, str(pdf), str(tmp_path / 'sch'))
    assert str(e.value.code).startswith('boards/a4000t-r4/board.yaml: schematic a4000t.pdf could not be read:')

def test_a_good_read_returns_the_pins(tmp_path, monkeypatch):
    monkeypatch.setattr(schread, 'read_pdf', lambda pdf, sid, cache: {'U1': {'1': ['S', 0, 1.0, 2.0]}})
    assert convert.read_sheet('a4000t-r4', SC, 'x.pdf', str(tmp_path)) == {'U1': {'1': ['S', 0, 1.0, 2.0]}}
