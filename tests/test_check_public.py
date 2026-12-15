import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from check_public import check_public

HOME = '/' + 'Users/someone/x'             # built up so this file doesn't trip the check itself
CACHE = 'amigapcb-' + 'browser-cache'
MAIL = 'someone' + '@' + 'example.com'

def run(tmp_path, name, text):
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    old = os.getcwd(); os.chdir(tmp_path)
    try: return check_public([name])
    finally: os.chdir(old)

def test_flags_home_path(tmp_path):
    hits = run(tmp_path, 'a.md', 'ok\nsee ' + HOME + '\n')
    assert len(hits) == 1 and hits[0].startswith('a.md:2:')

def test_flags_browser_cache_folder(tmp_path):
    assert len(run(tmp_path, 'a.md', 'files in ~/Amiga/' + CACHE)) == 1

def test_flags_email(tmp_path):
    assert len(run(tmp_path, 'a.md', 'contact ' + MAIL)) == 1

def test_naming_the_retired_site_is_fine(tmp_path):
    assert run(tmp_path, 'README.md', 'amigapcb.org was retired in December 2026.') == []

def test_ignored_folders(tmp_path):
    for f in ('sources/x.md', 'schematics/x.md', 'private/x.md', '.venv/x.md', 'dist/x.md'):
        assert run(tmp_path, f, HOME) == [], f

def test_design_docs_are_checked(tmp_path):
    assert len(run(tmp_path, 'docs/superpowers/plans/x.md', HOME)) == 1

def test_github_noreply_address_is_fine(tmp_path):
    assert run(tmp_path, 'a.md', 'author 123+someone' + '@users.noreply.github.com') == []

def test_version_pins_are_not_emails(tmp_path):
    assert run(tmp_path, 'ci.yml', 'run: npm i -g vercel@69.2.0\nuses: x/y@v5.1') == []
