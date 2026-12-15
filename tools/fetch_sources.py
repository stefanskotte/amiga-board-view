"""Fetch every board's sources into sources/<name> at the exact commit its manifest pins.
Usage: fetch_sources.py [--private]   (--private also fetches sources of private boards)"""
import os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from manifest import load_boards, ManifestError

def git(d, *a):
    subprocess.run(['git', '-C', d, *a], check=True, capture_output=True, text=True)

def fetch(s):
    d = os.path.join(R, 'sources', s['name'])
    if os.path.exists(d): print(s['name'], 'already present'); return
    try:
        os.makedirs(d); git(d, 'init', '-q'); git(d, 'remote', 'add', 'origin', s['url'])
        git(d, 'fetch', '-q', '--depth', '1', 'origin', s['commit']); git(d, 'checkout', '-q', 'FETCH_HEAD')
    except subprocess.CalledProcessError as e:
        subprocess.run(['rm', '-rf', d])
        sys.exit(f'could not fetch {s["name"]} from {s["url"]} at {s["commit"]}: {(e.stderr or "").strip()}')
    print(s['name'], 'fetched')

if __name__ == '__main__':
    try: boards = load_boards(R, include_private='--private' in sys.argv)
    except ManifestError as e: sys.exit(str(e))
    seen = set()
    for b in boards:
        for s in b['sources']:
            if s['name'] not in seen: seen.add(s['name']); fetch(s)
