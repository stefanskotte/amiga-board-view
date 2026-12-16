"""Fetch every schematic PDF in schematics.yaml into sources/schematics/<id>.pdf and check its SHA-256.
A copy already in schematics/ (never committed) is used when its hash matches, so nothing is downloaded twice.
Usage: fetch_schematics.py [--private]"""
import hashlib, os, shutil, sys, urllib.request
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from manifest import load_sets, ManifestError

def _get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'amiga-board-view-build'})
    with urllib.request.urlopen(req, timeout=120) as r: return r.read()

def _sha(b): return hashlib.sha256(b).hexdigest()

def fetch(s, dest, local, download=_get):
    """Returns 'present', 'copied' or 'downloaded'. Raises ValueError when the file's SHA-256 is not the pinned one."""
    os.makedirs(dest, exist_ok=True)
    out = os.path.join(dest, s['id'] + '.pdf')
    if os.path.exists(out) and _sha(open(out, 'rb').read()) == s['sha256']: return 'present'
    mine = os.path.join(local, s['id'] + '.pdf')
    if os.path.exists(mine) and _sha(open(mine, 'rb').read()) == s['sha256']:
        shutil.copyfile(mine, out); return 'copied'
    body = download(s['url'])
    if _sha(body) != s['sha256']:
        raise ValueError(f'{s["id"]}: {s["url"]} does not have the SHA-256 pinned in schematics.yaml ({_sha(body)[:12]}… instead of {s["sha256"][:12]}…). The file changed: check it and update the pin.')
    with open(out + '.part', 'wb') as f: f.write(body)
    os.replace(out + '.part', out)
    return 'downloaded'

if __name__ == '__main__':
    try: sets = load_sets(R, include_private='--private' in sys.argv)
    except ManifestError as e: sys.exit(str(e))
    for s in sets:
        try: print(s['id'], fetch(s, os.path.join(R, 'sources', 'schematics'), os.path.join(R, 'schematics')))
        except (ValueError, OSError) as e: sys.exit(f'could not fetch {s["id"]}: {e}')
