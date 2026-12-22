"""Build the site and the offline file into dist/.
Needs build/boards.json (tools/convert.py) and the web app's packages (npm --prefix web ci, once)."""
import json, os, shutil, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from export_data import export
from preview import write_previews
from make_offline import make_offline
from manifest import load_sets
from licences import licence_url
from schematics import convert
from mcp_data import write_mcp, vercel

data = os.path.join(R, 'web', 'public', 'data')
export(R, data)                                                               # one file per board, plus data/index.json
sizes = write_previews(data)                                                  # data/preview/<id>.json, the start page's drawings
# Schematics: site only (too large for the offline file). PDFs come from tools/fetch_schematics.py.
sch = os.path.join(data, 'sch'); os.makedirs(sch, exist_ok=True); sets = []
for s in load_sets(R):
    pdf = os.path.join(R, 'sources', 'schematics', s['id'] + '.pdf')
    if not os.path.exists(pdf): sys.exit(f'{s["id"]}: {pdf} is missing: run tools/fetch_schematics.py')
    n = convert(s, pdf, sch, os.path.join(R, 'build', 'sch'))
    sets.append({k: s[k] for k in ('id', 'title', 'revision', 'licence', 'credit', 'credit_url')} | {'licence_url': licence_url(s['licence']), 'pdf_url': s['url'], 'pages': n})
with open(os.path.join(sch, 'index.json'), 'w', encoding='utf8') as f: json.dump(sets, f, separators=(',', ':'), ensure_ascii=False)
# pdf.js draws the sheets; loaded only when a schematic is opened. Apache-2.0, its licence goes with it.
pj, src = os.path.join(R, 'web', 'public', 'pdfjs'), os.path.join(R, 'web', 'node_modules', 'pdfjs-dist')
shutil.rmtree(pj, ignore_errors=True); os.makedirs(pj)
for f in ('build/pdf.min.mjs', 'build/pdf.worker.min.mjs', 'LICENSE'): shutil.copyfile(os.path.join(src, f), os.path.join(pj, os.path.basename(f)))
shutil.copytree(os.path.join(src, 'standard_fonts'), os.path.join(pj, 'standard_fonts'))
subprocess.run(['npm', '--prefix', os.path.join(R, 'web'), 'run', 'build'], check=True)   # dist/index.html, copies data/ beside it
dist = os.path.join(R, 'dist')
off = make_offline(dist, data)                                                # dist/Amiga-Board-View.html
mcp = write_mcp(dist)                                                         # dist/api/_data/, read by dist/api/mcp.mjs (the MCP server)
with open(os.path.join(dist, 'vercel.json'), 'w') as f: f.write(json.dumps(vercel(open(os.path.join(dist, 'index.html'), encoding='utf8').read())))
# The chat's packages keep their licences beside chat.js, which has them inside.
with open(os.path.join(dist, 'chat.LICENSES.txt'), 'w', encoding='utf8') as f:
    for p in ('@anthropic-ai/sdk', 'zod'): f.write(p + '\n\n' + open(os.path.join(R, 'web', 'node_modules', p, 'LICENSE'), encoding='utf8').read() + '\n\n')
print('MCP server data', round(mcp / 1e6, 1), 'MB')
print('previews', round(sum(sizes.values()) / 1000), 'kB, largest', max(sizes, key=sizes.get), round(max(sizes.values()) / 1000), 'kB')
print('site', os.path.getsize(os.path.join(dist, 'index.html')) // 1000, 'kB; offline file', round(os.path.getsize(off) / 1e6, 1), 'MB')
