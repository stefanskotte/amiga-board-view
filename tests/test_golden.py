"""The converter must give byte-identical board data unless golden.json is updated on purpose."""
import hashlib, json, os, subprocess, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G = json.load(open(os.path.join(ROOT, 'tests', 'golden.json')))

def sha(rel):
    return hashlib.sha256(open(os.path.join(ROOT, rel), 'rb').read()).hexdigest()

@pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, 'sources')), reason='sources/ missing: run tools/fetch_sources.py first')
def test_outputs_unchanged():
    subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'convert.py')], cwd=ROOT, check=True, capture_output=True)
    assert sha('build/boards.json') == G['boards_json_sha256']
