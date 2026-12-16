"""Fetch every board's sources into sources/<name>: a git repository at the exact commit its manifest pins, or a zip file
checked against its sha256 and unpacked (zips inside it are unpacked into a folder of the same name).
Usage: fetch_sources.py [--private]   (--private also fetches sources of private boards)"""
import hashlib, io, os, shutil, subprocess, sys, urllib.request, zipfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from manifest import load_boards, ManifestError

def git(d, *a):
    subprocess.run(['git', '-C', d, *a], check=True, capture_output=True, text=True)

def download(url):
    with urllib.request.urlopen(url, timeout=300) as r: return r.read()

def unpack(data, d):
    """Unpack a zip into d, and every zip inside it into a folder named after it. Nothing may land outside d."""
    root = os.path.realpath(d)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            if info.is_dir(): continue
            out = os.path.realpath(os.path.join(d, info.filename))
            if not out.startswith(root + os.sep): raise ValueError(f'{info.filename} would be written outside the source folder')
            body = z.read(info)
            if info.filename.lower().endswith('.zip'): unpack(body, out[:-4])
            else:
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, 'wb') as f: f.write(body)

def fetch(s):
    d = os.path.join(R, 'sources', s['name'])
    if os.path.exists(d): print(s['name'], 'already present'); return
    if 'sha256' in s:
        data = download(s['url'])
        got = hashlib.sha256(data).hexdigest()
        if got != s['sha256']: sys.exit(f'{s["name"]}: {s["url"]} has sha256 {got}, the manifest pins {s["sha256"]}')
        part = d + '.part'   # unpacked beside it and renamed when whole, so a stopped unpack never looks fetched
        shutil.rmtree(part, ignore_errors=True)
        try: unpack(data, part)
        except (ValueError, zipfile.BadZipFile) as e: shutil.rmtree(part, ignore_errors=True); sys.exit(f'{s["name"]}: {e}')
        except BaseException: shutil.rmtree(part, ignore_errors=True); raise
        os.replace(part, d)
        print(s['name'], 'fetched'); return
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
