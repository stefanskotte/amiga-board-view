"""The MCP server's boards (web/mcp/): each board's parts, pins, nets and names without its geometry, about 100 kB each, in
dist/api/_data/ beside the function that reads them; and the Vercel config that serves the function at /mcp."""
import base64, hashlib, json, os, re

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

# The addresses the page may contact: this site, and the four model providers a visitor can bring a key for (web/src/chat/).
# And the visit counter of web/src/stats.ts, this project's own Plausible: that one script and the one address it reports to.
PROVIDERS = ['https://openrouter.ai', 'https://api.anthropic.com', 'https://api.openai.com', 'https://generativelanguage.googleapis.com']
STATS = ['https://plausible.kostmemo.dk/js/pa-3Vk7UgI9D772fn0Rr_yut.js', 'https://plausible.kostmemo.dk/api/event']

def csp(html):
    """The page's Content-Security-Policy: only its own inline scripts, by their hashes, files from this site, and the visit counter."""
    code = [m[1] for m in re.finditer(r'<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>', html, re.S)]
    hashes = ' '.join("'sha256-" + base64.b64encode(hashlib.sha256(c.encode()).digest()).decode() + "'" for c in code)
    return '; '.join(["default-src 'self'", f"script-src 'self' {hashes} {STATS[0]}", "style-src 'self' 'unsafe-inline'", "img-src 'self' data: blob:", "font-src 'self' data: blob:", "worker-src 'self' blob:",
                      "connect-src 'self' blob: data: " + ' '.join(PROVIDERS + STATS[1:]), "object-src 'none'", "base-uri 'none'", "form-action 'none'"])

def vercel(html):
    """vercel.json for the built site. The offline file is a download and keeps its own rules."""
    page = [{'key': 'Content-Security-Policy', 'value': csp(html)}, {'key': 'Referrer-Policy', 'value': 'strict-origin-when-cross-origin'}]
    return VERCEL | {'headers': [{'source': s, 'headers': page} for s in ('/', '/index.html')]}

VERCEL = {'regions': ['fra1'], 'functions': {'api/mcp.mjs': {'includeFiles': 'api/_data/**', 'maxDuration': 15}},
          'rewrites': [{'source': '/mcp', 'destination': '/api/mcp'}]}
