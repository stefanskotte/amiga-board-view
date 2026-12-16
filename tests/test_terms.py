"""Every board shows its licence: the terms quoted in a ReAmiga board's note are the words of its own files."""
import glob, os, re, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from manifest import load_boards

SRC = os.path.join(ROOT, 'sources')
squash = lambda t: re.sub(r'\s+', ' ', t).strip().lower()

def texts(folder):
    out = ''
    for f in glob.glob(os.path.join(SRC, folder, '**', '*.txt'), recursive=True):
        out += ' ' + open(f, encoding='latin-1').read()
    return squash(out)

@pytest.mark.skipif(not os.path.isdir(SRC), reason='sources/ missing: run tools/fetch_sources.py first')
def test_quoted_terms_are_in_the_boards_own_files():
    every = texts('reamiga_*')
    for b in load_boards(ROOT):
        if b['licence'] != 'ReAmiga terms': continue
        quotes = re.findall(r'"([^"]+)"', b['note'])
        assert quotes, b['id']
        own = texts(b['layout']['source'])
        for q in quotes:
            if 'state no terms' in b['note']: assert squash(q) in every, (b['id'], q)
            else: assert squash(q) in own, (b['id'], q)
