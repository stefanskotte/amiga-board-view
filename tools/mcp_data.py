"""The MCP server's boards (web/mcp/): each board's parts, pins, nets and names without its geometry, about 100 kB each, in
dist/api/_data/ beside the function that reads them; and the Vercel config that serves the function at /mcp."""
import json, os

DRAWING = ('tracks', 'vias', 'polys', 'outline', 'silk', 'silkscreen', 'exposed', 'models')   # nothing the server answers from

def sheets(refs, pages):
    """{ref: [sheet numbers its reference is printed on]}. A parts table ("Key Components") counts only when nothing else has it."""
    out = {}; table = set()
    for i, pg in enumerate(pages):
        words = {w[0] for w in pg['words']}
        if {'Key', 'Components'} <= words: table.add(i + 1)
        for r in words & refs: out.setdefault(r, []).append(i + 1)
    return {r: ([p for p in ps if p not in table] or ps)[:8] for r, ps in sorted(out.items())}

def slim(board, meta, schematic=None):
    d = {k: v for k, v in board.items() if k not in DRAWING}
    d['parts'] = [[p[0], p[1], p[2], [[a[0], a[7], a[8]] for a in p[3]]] for p in board['parts']]
    if schematic: d['sheets'] = {'title': schematic['title'], 'same_revision': bool(meta['schematic']['same_revision']), 'on': sheets({p[0] for p in board['parts']}, schematic['pages'])}
    return d

def write_mcp(dist):
    """Reads dist/data/, writes dist/api/_data/. Returns the total size in bytes."""
    data, out = os.path.join(dist, 'data'), os.path.join(dist, 'api', '_data'); os.makedirs(out, exist_ok=True)
    read = lambda p: json.load(open(os.path.join(data, p), encoding='utf8'))
    index = read('index.json'); size = 0
    def put(name, o):
        with open(os.path.join(out, name), 'w', encoding='utf8') as f: s = json.dumps(o, separators=(',', ':'), ensure_ascii=False); f.write(s)
        return len(s.encode())
    for b in index:
        s = b.get('schematic'); size += put(b['id'] + '.json', slim(read(b['id'] + '.json'), b, read(f'sch/{s["set"]}.json') if s else None))
    return size + put('index.json', index)

VERCEL = {'regions': ['fra1'], 'functions': {'api/mcp.mjs': {'includeFiles': 'api/_data/**', 'maxDuration': 15}},
          'rewrites': [{'source': '/mcp', 'destination': '/api/mcp'}]}
