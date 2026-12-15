"""Build the site and the offline file into dist/.
Needs build/boards.json (tools/convert.py) and the web app's packages (npm --prefix web ci, once)."""
import json, os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from export_data import export
from make_offline import make_offline

data = os.path.join(R, 'web', 'public', 'data')
export(R, data)                                                               # one file per board, plus data/index.json
subprocess.run(['npm', '--prefix', os.path.join(R, 'web'), 'run', 'build'], check=True)   # dist/index.html, copies data/ beside it
dist = os.path.join(R, 'dist')
off = make_offline(dist, data)                                                # dist/Amiga-Board-View.html
with open(os.path.join(dist, 'vercel.json'), 'w') as f: f.write(json.dumps({'regions': ['fra1']}))
print('site', os.path.getsize(os.path.join(dist, 'index.html')) // 1000, 'kB; offline file', round(os.path.getsize(off) / 1e6, 1), 'MB')
