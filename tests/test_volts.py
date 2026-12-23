"""The expected voltages (web/src/volts.ts) on every real board, checked again here from the raw pads."""
import json, os, re, shutil, subprocess, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'dist', 'api', '_data')

@pytest.fixture(scope='module')
def boards():
    if not os.path.isdir(API) or not shutil.which('node'): pytest.skip('run tools/build.py first')
    out = json.loads(subprocess.run(['node', os.path.join(ROOT, 'web', 'eval', 'run.mjs'), '--volts', 'all'], cwd=ROOT, check=True, capture_output=True, text=True).stdout)
    return {b: (json.load(open(os.path.join(API, b + '.json'), encoding='utf8')), {v['net']: v for v in vs}) for b, vs in out.items()}

def pins(d):
    on = {}
    for p in d['parts']:
        for a in p[3]: on.setdefault(a[2], []).append((p, a[0]))
    return on
def role(d, ref, pin):
    c = d.get('chips') or {}
    return (c['kinds'][c['on'][ref]]['pins'].get(pin) or [None, None])[1] if ref in c.get('on', {}) else None

def test_the_audio_reference_is_half_the_supply(boards):
    """Two equal resistors from Paula's supply to ground, on the op amp's inputs: the owner's own example of what this is for."""
    for b, n in (('a2000', '/paula/Vref'), ('a4000', 'VREF'), ('a4000-rb-chris', 'VREF'), ('a4000-r2', 'VREF')):
        assert (boards[b][1][n]['v'], boards[b][1][n]['kind']) == (2.5, 'set'), b

def test_every_board_has_its_ground_and_5_volts(boards):
    for b, (d, v) in boards.items():
        on = pins(d); big = max((n for n in on if n >= 0), key=lambda n: len(on[n]))
        assert v[d['nets'][big]]['v'] == 0, b
        assert any(x['v'] == 5 and x['kind'] == 'supply' for x in v.values()), b

def test_every_chips_supply_pin_agrees(boards):
    """5 V logic whose pins are proven: ground at 0 V, and VCC at 5 V wherever it has a voltage."""
    seen = 0
    for b, (d, v) in boards.items():
        for p in d['parts']:
            if not re.search(r'74(F|LS|ALS|HCT)\d', p[1]): continue
            for a in p[3]:
                if role(d, p[0], a[0]) == 'supply' and d['nets'][a[2]] in v:
                    seen += 1; assert v[d['nets'][a[2]]]['v'] in (0, 5), f'{b} {p[0]}.{a[0]}'
    assert seen > 400

def test_none_beyond_the_supplies_or_on_a_disputed_signal(boards):
    for b, (d, v) in boards.items():
        rails = [x['v'] for x in v.values() if x['kind'] == 'supply']; bad = {x[2] for x in d.get('disputed', [])} | {d['nets'][n] for n in d.get('no_volts', [])}
        for n, x in v.items():
            assert min(rails) <= x['v'] <= max(rails), f'{b} {n}'
            assert x['kind'] == 'supply' or n not in bad, f'{b} {n}'

def test_set_means_nothing_on_it_can_drive(boards):
    """No chip pin but a proven input, no connector, transistor or diode on a signal whose voltage is called set."""
    for b, (d, v) in boards.items():
        on = pins(d)
        for n, x in v.items():
            if x['kind'] == 'supply': continue
            for p, pin in on[d['nets'].index(n)]:
                r = role(d, p[0], pin)
                assert r != 'out', f'{b} {n}: {p[0]}.{pin} drives it'
                if x['kind'] == 'set': assert r in ('in', 'nc') or not re.match(r'X?(U|IC|CN|J|P|JP|Q|D|X|Y)\d', p[0]), f'{b} {n}: {p[0]}.{pin}'
                elif re.match(r'(U|IC|CN)\d', p[0]) and r not in ('in', 'nc'): assert f'{p[0]}.{pin}' in x['others'], f'{b} {n}: {p[0]}.{pin} is not named'

def test_the_rev_1d1_audio_outputs_have_none(boards):
    """Its source puts them on +12V and -12V, which is not settled (board.yaml, no_volts)."""
    d, v = boards['a1200-r1d1']
    assert len(d['no_volts']) == 4 and not {d['nets'][n] for n in d['no_volts']} & set(v)
