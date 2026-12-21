"""How the 3D view draws each board's parts, from dist/data (run tools/build.py first).

model: a real 3D model (models/boards/*.yaml); shape: a package drawn from its pads (tools/packages.py, web/src/packages.ts);
box: a box in its class's colour (a capacitor, a chip) with no certain package; plain: a plain grey box, the class 'other';
flat: nothing stands there (mounting holes, test points, card edge fingers, alternative places not shown as fitted).
  .venv/bin/python tools/coverage3d.py            the table
  .venv/bin/python tools/coverage3d.py --plain    and every plain box by board"""
import glob, json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLS = ('model', 'shape', 'box', 'plain', 'flat')
HEAD = ('models', 'shapes', 'boxes', 'plain', 'flat')

def _edge(pads):
    """Card edge fingers as web/src/packages.ts edgeFingers sees them: surface pads only, on both faces, ten or more."""
    return len(pads) >= 10 and all(p[7] in (0, 1) for p in pads) and any(p[7] == 0 for p in pads) and any(p[7] == 1 for p in pads)

def count(d):
    """One board's parts by how the 3D view draws them, and the plain boxes' references."""
    models = {m[0] for m in d.get('models', [])}
    c = dict.fromkeys(COLS, 0); c['plain_refs'] = []
    for p in d['parts']:
        b = p[5] if len(p) > 5 else None
        if p[0] in models: k = 'model'
        elif not b or not b[6] > 0 or _edge(p[3]): k = 'flat'
        elif len(b) > 8 and b[8]: k = 'shape'
        elif b[7] == 'other': k = 'plain'; c['plain_refs'].append(p[0])
        else: k = 'box'
        c[k] += 1
    return c

def table(boards):
    rows = [('board', 'parts') + HEAD]; tot = dict.fromkeys(COLS, 0)
    for d in boards:
        c = count(d); rows.append((d['id'], len(d['parts'])) + tuple(c[k] for k in COLS))
        for k in COLS: tot[k] += c[k]
    rows.append(('total', sum(len(d['parts']) for d in boards)) + tuple(tot[k] for k in COLS))
    return '\n'.join(f'{r[0]:<16}' + ''.join(f'{x:>8}' for x in r[1:]) for r in rows)

def load(folder=os.path.join(ROOT, 'dist', 'data')):
    out = []
    for f in sorted(glob.glob(os.path.join(folder, '*.json'))):
        if os.path.basename(f) in ('index.json', 'models.json'): continue
        with open(f, encoding='utf8') as h: out.append(json.load(h))
    return out

if __name__ == '__main__':
    B = load()
    if not B: sys.exit('no boards in dist/data: run tools/build.py first')
    print(table(B))
    if '--plain' in sys.argv:
        for d in B:
            r = count(d)['plain_refs']
            if r: print(f'\n{d["id"]} ({len(r)}): ' + ' '.join(r))
