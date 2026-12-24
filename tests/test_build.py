import json, os, subprocess, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'dist')
read = lambda f: open(os.path.join(D, f), encoding='utf8').read()

@pytest.fixture(scope='module', autouse=True)
def built():
    if not os.path.exists(os.path.join(ROOT, 'build', 'boards.json')): pytest.skip('run tools/convert.py first')
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'build.py')], check=True, capture_output=True)

def ids():
    return [b['id'] for b in json.load(open(os.path.join(D, 'data', 'index.json')))]

def test_site_has_per_board_data():
    assert ids() == ['a4000', 'a500p', 'a2000', 'rea1200-r10', 'rea1200-r11', 'rea1200-r12', 'rea1200-r14', 'rea1200-r141', 'rea1200-r15', 'rea1200-r17', 'a1200-clone', 'rea3000', 'rea4000cr', 'recd32', 'a500-r8a', 'a600-r2a', 'a1200-r1d1', 'a1200-r2b', 'a4000-r2', 'a4000-rb-chris', 'a4000t-r4', 'cd32-r3', 'cd32-r41', 'a2386', 'a4092', 'rea4091-r4', 'rea4091-r3', 'rea4091-mini', 'a4770', 'a3000-daughterboard']
    for f in ['index.html', 'Amiga-Board-View.html', 'vercel.json'] + [f'data/{i}.json' for i in ids()]:
        assert os.path.isfile(os.path.join(D, f)), f

def test_index_html_has_no_embedded_data():
    h = read('index.html')
    # the app alone is about 300 KB; embedded board data would add megabytes
    assert 'ABV_DATA=' not in h
    assert len(h.encode()) < 400_000

def test_offline_file_embeds_every_board():
    h = read('Amiga-Board-View.html')
    head, _, rest = h.partition('<script>window.ABV_DATA=')
    assert rest, 'no embedded data'
    assert '<script' not in head, 'data must come before the app script'
    data = json.loads(rest.partition(';</script>')[0].replace('<\\/', '</'))
    assert [b['id'] for b in data['index']] == ids() and sorted(data['boards']) == sorted(ids())
    assert '</script' not in rest.partition(';</script>')[0]

def test_named_amiga_board_view():
    for f in ('index.html', 'Amiga-Board-View.html'):
        h = read(f)
        assert '<title>Amiga Board View</title>' in h and '<h1>Amiga Board View</h1>' in h and 'Board Tracer' not in h

def test_vercel_config_pins_frankfurt_and_serves_mcp():
    v = json.load(open(os.path.join(D, 'vercel.json')))
    assert v['regions'] == ['fra1'] and v['rewrites'] == [{'source': '/mcp', 'destination': '/api/mcp'}]
    assert list(v['functions']) == ['api/mcp.mjs'] and os.path.isfile(os.path.join(D, 'api', 'mcp.mjs'))

def test_the_page_may_run_only_its_own_scripts_and_reach_only_the_model_providers():
    import base64, hashlib, re
    v = json.load(open(os.path.join(D, 'vercel.json')))
    assert [h['source'] for h in v['headers']] == ['/', '/index.html']
    csp = dict(x.split(' ', 1) for x in v['headers'][0]['headers'][0]['value'].split('; '))
    for c in re.findall(r'<script(?![^>]*src=)[^>]*>(.*?)</script>', read('index.html'), re.S):
        assert 'sha256-' + base64.b64encode(hashlib.sha256(c.encode()).digest()).decode() in csp['script-src']
    assert 'unsafe' not in csp['script-src'] and csp['connect-src'].split() == ["'self'", 'blob:', 'data:', 'https://openrouter.ai', 'https://api.anthropic.com', 'https://api.openai.com', 'https://generativelanguage.googleapis.com', 'https://plausible.kostmemo.dk/api/event']
    # the visit counter does nothing on a test server, so only this notices when the policy would block it
    script = re.search(r"SCRIPT = '([^']+)'", open(os.path.join(ROOT, 'web', 'src', 'stats.ts'), encoding='utf8').read())[1]
    assert [x for x in csp['script-src'].split() if x.startswith('http')] == [script]

def test_chat_is_a_file_of_its_own_and_not_in_the_offline_file():
    assert 'compare_paths' in read('chat.js') and 'Apache License' in read('chat.LICENSES.txt')
    assert 'compare_paths' not in read('index.html') and 'compare_paths' not in read('Amiga-Board-View.html')

def test_mcp_boards_have_every_pin_and_no_geometry():
    api = os.path.join(D, 'api', '_data')
    assert sorted(os.listdir(api)) == sorted([i + '.json' for i in ids()] + ['index.json'])
    for i in ids():
        full, s = json.loads(read(f'data/{i}.json')), json.loads(read(f'api/_data/{i}.json'))
        assert s['nets'] == full['nets'] and s.get('disputed') == full.get('disputed') and 'tracks' not in s
        assert [[p[0], [[a[0], a[2]] for a in p[3]]] for p in s['parts']] == [[p[0], [[a[0], a[8]] for a in p[3]]] for p in full['parts']]
    a600 = json.loads(read('api/_data/a600-r2a.json'))
    # sheet 5 has the video encoder, sheet 7 its power pins
    assert a600['sheets']['on']['U12'] == [5, 7] and a600['sheets']['same_revision'] is False

def test_mcp_bundle_needs_no_packages():
    import re
    outside = set(re.findall(r'^import .*?from ["\']([^"\']+)["\']', read('api/mcp.mjs'), re.M))
    assert all(m.startswith('node:') for m in outside), outside

def test_site_loads_3d_only_when_asked():
    """three.js is about 600 kB: the site fetches it the first time 3D is opened, so the board view never waits for it."""
    assert os.path.isfile(os.path.join(D, '3d.js')) and 'WebGLRenderer' in read('3d.js')
    assert 'WebGLRenderer' not in read('index.html')

def test_offline_file_has_3d_inside():
    h = read('Amiga-Board-View.html')
    head, _, rest = h.partition('<script>/* 3D */')
    assert rest and 'WebGLRenderer' in rest.partition('</script>')[0], 'the offline file needs no 3d.js beside it'

def test_start_page_previews_on_the_site_and_in_the_offline_file():
    """Each board has a small drawing for the start page: data/preview/<id>.json on the site, embedded in the offline file."""
    for i in ids():
        p = json.load(open(os.path.join(D, 'data', 'preview', i + '.json'), encoding='utf8'))
        assert p['id'] == i and p['w'] <= 480 and p['h'] <= 480 and max(p['w'], p['h']) >= 470
        assert os.path.getsize(os.path.join(D, 'data', 'preview', i + '.json')) < 100_000
        assert p.get('trace'), f'{i}: no signal to trace'
    data = json.loads(read('Amiga-Board-View.html').partition('<script>window.ABV_DATA=')[2].partition(';</script>')[0].replace('<\\/', '</'))
    assert sorted(data['previews']) == sorted(ids())
