import json, os, subprocess, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'dist')

@pytest.fixture(scope='module', autouse=True)
def built():
    if not os.path.exists(os.path.join(ROOT, 'build', 'boards.json')): pytest.skip('run tools/convert.py first')
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'build.py')], check=True, capture_output=True)

def test_site_and_download_are_the_same_file():
    a = open(os.path.join(D, 'index.html'), 'rb').read()
    assert a == open(os.path.join(D, 'Amiga-Board-View.html'), 'rb').read()

def test_named_amiga_board_view():
    h = open(os.path.join(D, 'index.html'), encoding='utf8').read()
    assert '<title>Amiga Board View</title>' in h and '<h1>Amiga Board View</h1>' in h and 'Board Tracer' not in h

def test_vercel_config_pins_frankfurt():
    assert json.load(open(os.path.join(D, 'vercel.json'))) == {'regions': ['fra1']}
