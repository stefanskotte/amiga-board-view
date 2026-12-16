"""The Sprint-Layout 6 (.lay6) reader, against files written here byte by byte and, when fetched, KiCad's sample boards."""
import glob, os, struct, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import sprint

def var(t): b = t.encode('cp1251'); return struct.pack('<I', len(b)) + b
def fixed(t, n): b = t.encode('cp1251'); return bytes([len(b)]) + b.ljust(n, b'\0')

def obj(type, x=0., y=0., outer=0., inner=0., lw=0, layer=1, shape=0, comp=0, clear=0, plated=1, thermal=0,
        text='', ident='', groups=(), pts=None, kids=None, component=None, child=False):
    b = struct.pack('<B4fi', type, x, y, outer, inner, lw) + b'\0' + bytes([layer, shape])
    b += b'\0' * 4 + struct.pack('<H', comp) + b'\0' + struct.pack('<i', 0) + b'\0' * 5 + bytes([0]) + struct.pack('<i', clear)
    b += b'\0' * 5 + bytes([thermal, 0, 0]) + struct.pack('<i', 0) + bytes([plated, 1]) + b'\0' * 18
    if not child:
        b += var(text) + var(ident) + struct.pack('<I', len(groups)) + b''.join(struct.pack('<I', g) for g in groups)
    if type in (2, 4, 6, 8):
        b += struct.pack('<I', len(pts or [])) + b''.join(struct.pack('<ff', *p) for p in pts or [])
    elif type == 7:
        b += struct.pack('<I', len(kids or [])) + b''.join(kids or [])
        if shape == 1:
            c = component or {}
            b += struct.pack('<ffBd', c.get('offx', 0.), c.get('offy', 0.), 0, c.get('rot', 0.)) + var(c.get('package', '')) + var(c.get('comment', '')) + bytes([1])
    return b

def lay6(objs, conns, version=6, name='Main', size=(1000000, 500000), gp=(0, 0, 0, 0, 1, 1, 0)):
    b = bytes([version, 0x33, 0xaa, 0xff]) + struct.pack('<I', 1)
    b += fixed(name, 30) + b'\0' * 4 + struct.pack('<II', *size) + bytes(gp)
    b += struct.pack('<dd', 1.0, 1.0) + struct.pack('<II', 0, 0) + b'\0' * 4 + b'\0' * 9 + fixed('', 200) + fixed('', 200) + b'\0' * 32
    b += struct.pack('<ii', 0, 0) + bytes([1]) + struct.pack('<I', len(objs)) + b''.join(objs)
    b += b''.join(struct.pack('<I', len(c)) + b''.join(struct.pack('<I', x) for x in c) for c in conns)
    b += struct.pack('<I', 0) + fixed('Project', 100) + fixed('Author', 100) + fixed('', 100) + var('comment')
    return b

def sample():
    return lay6([
        obj(6, lw=2500, layer=1, pts=[(0., 0.), (100000., 0.)]),
        obj(2, 0., 0., 8000., 4000., layer=1, shape=1, comp=1, thermal=1, plated=1),
        obj(8, 100000., 0., 7000., 3000., layer=3, comp=1, ident='CCK'),
        obj(7, 50000., 20000., 15000., 1000., layer=2, shape=1, comp=1, text='U1',
            kids=[obj(6, layer=2, pts=[(1., 2.)], child=True)], component={'package': 'DIP_8', 'comment': '74F00', 'rot': 90.}),
    ], conns=[[], [2]])

def test_reads_a_board_field_for_field(tmp_path):
    p = tmp_path / 'b.lay6'; p.write_bytes(sample())
    f = sprint.read(str(p))
    assert f.version == 6 and f.project == {'name': 'Project', 'author': 'Author', 'company': '', 'comment': 'comment'}
    b = f.boards[0]
    assert b.name == 'Main' and b.size == (100.0, 50.0) and b.ground_plane == [0, 0, 0, 0, 1, 1, 0]
    line, tht, smd, text = b.objects
    assert line.type == sprint.LINE and line.points == [(0.0, 0.0), (100000.0, 0.0)] and line.line_width == 2500
    assert tht.type == sprint.THT_PAD and tht.outer == 8000 and tht.inner == 4000 and tht.component_id == 1 and tht.thermal and tht.plated
    assert smd.type == sprint.SMD_PAD and smd.layer == 3 and smd.identifier == 'CCK'
    assert text.type == sprint.TEXT and text.text == 'U1' and text.component['package'] == 'DIP_8' and text.component['comment'] == '74F00'
    assert len(text.children) == 1 and text.component['rotation'] == 90.0
    assert b.connections == [[], [2]]

def test_coordinates_are_in_tenths_of_a_micrometre():
    assert sprint.mm(100000.0) == 10.0

def test_only_version_6_is_read(tmp_path):
    p = tmp_path / 'old.lay6'; p.write_bytes(lay6([], [], version=5))
    with pytest.raises(sprint.SprintError, match='version 5'):
        sprint.read(str(p))

def test_not_a_sprint_file_and_a_truncated_file_fail_clearly(tmp_path):
    p = tmp_path / 'x.lay6'; p.write_bytes(b'PK\x03\x04 not this')
    with pytest.raises(sprint.SprintError, match='not a Sprint-Layout'):
        sprint.read(str(p))
    p.write_bytes(sample()[:300])
    with pytest.raises(sprint.SprintError, match='ends early'):
        sprint.read(str(p))

def test_bytes_after_the_trailer_are_refused(tmp_path):
    p = tmp_path / 'x.lay6'; p.write_bytes(sample() + b'extra')
    with pytest.raises(sprint.SprintError, match='5 bytes'):
        sprint.read(str(p))

KICAD = os.path.join(ROOT, 'sources', 'kicad_sprint')

@pytest.mark.skipif(not os.path.isdir(KICAD), reason='KiCad sample boards not fetched (tools/fetch_testdata.py)')
def test_kicad_sample_boards_read():
    files = sorted(glob.glob(os.path.join(KICAD, '*.lay6')))
    v6 = [f for f in files if open(f, 'rb').read(1) == b'\x06']
    for f in v6: sprint.read(f)
    a2000 = sprint.read(os.path.join(KICAD, 'amiga2000-remake.lay6')).boards[0]
    assert sum(1 for o in a2000.objects if o.component) > 50   # KiCad's own test expects more than 50 footprints
