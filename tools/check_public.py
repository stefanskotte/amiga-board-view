"""Fail if a tracked file would put private details on the public repo: home paths, the old browser-cache folder, email addresses.
Usage: check_public.py   (checks every file in `git ls-files`)"""
import os, re, subprocess, sys

# Patterns are built up so this file doesn't match itself.
RULES = [
    (re.compile('/' + 'Users/'), 'home folder path'),
    (re.compile('amigapcb-' + 'browser-cache'), 'private browser-cache folder'),
    (re.compile(r'\b[\w.+-]+' + '@' + r'[\w-]+\.[A-Za-z][\w.-]*'), 'email address'),
]
SKIP = ('sources/', 'schematics/', 'private/', '.venv/', 'dist/')
NOREPLY = re.compile(r'@users\.noreply\.github\.com\b')

def check_lines(name, lines):
    return [f'{name}:{i}: {why}' for i, line in enumerate(lines, 1) for rx, why in RULES if rx.search(NOREPLY.sub('', line))]

def check_public(paths):
    hits = []
    for p in paths:
        if p.replace(os.sep, '/').startswith(SKIP) or not os.path.isfile(p): continue
        try: text = open(p, encoding='utf8').read()
        except UnicodeDecodeError: continue
        hits += check_lines(p, text.splitlines())
    return hits

if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    hits = check_public(subprocess.run(['git', 'ls-files'], capture_output=True, text=True, check=True).stdout.splitlines())
    print('\n'.join(hits) or 'no private details found')
    sys.exit(1 if hits else 0)
