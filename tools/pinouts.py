"""Port pinouts: read pinouts/*.yaml (one file per port type) and boards/<id>/pinouts.yaml (which reference is which
port), and check every pin's signal against the net the board has on that pin.

Pin status:
  agree    the board's net has a name, and it is one the pinout lists for the pin
  differ   the board's net has a name the pinout does not list (or the pinout says not connected)
  noname   the board's net has only an automatic name (Net-(...), N$123): nothing to compare
  open     the pinout has a signal there, but the board's pad has no net
  nopad    the pinout has a signal there, but the footprint has no such pad
  nc       not connected on both
  unknown  the pinout's signal is not confirmed (`signal: null` with `why`)
  disputed the board's netlist and copper disagree at this pin (the board's `disputed` list): its net is not known
A port may give `sheet: {page, pins: {n: name}}`: the pin names its own board's schematic prints, on that PDF page. A board
net named as the sheet names the pin agrees too. tests/test_pinouts.py reads every such name again from the PDF.
Every differ, open and nopad must be explained in the board's `known` notes; a note with nothing to explain is reported too.
"""
import fnmatch, glob, html, os, re, subprocess
from collections import Counter
import yaml

class PinoutError(Exception): pass

AUTO = re.compile(r'^(?:.*/)?(?:Net-\(|N\$\d|unconnected-)')
NEEDS_NOTE = ('differ', 'open', 'nopad')

def norm(name):
    """Compare names without the sheet path or case, keeping polarity: the active-low marks ~X, _X and X* all become _X,
    so '/Paula & Audio Stuff/~fire1' -> '_FIRE1' and TXD stays apart from _TXD (the two sides of a line driver)."""
    n = name.rsplit('/', 1)[-1].strip()
    low = n.startswith(('~', '_')) or n.endswith('*')
    return ('_' if low else '') + n.lstrip('~_').rstrip('*').upper()

def matches(net, pattern, signal):
    """Does a board net match one of a pin's names? A name with no active-low mark takes the polarity of the pin's signal,
    so CHNG on _CHNG matches ~CHNG but not CHNG. '=NAME' means exactly NAME with no mark, for a board that names an
    active-low line without one (the A500+ joystick lines up1, fire1)."""
    if pattern.startswith('='): pat = norm(pattern[1:])
    else:
        pat = norm(pattern)
        if not pat.startswith('_') and norm(signal or '').startswith('_'): pat = '_' + pat
    g = lambda n: 'GND' if n == 'GROUND' else n   # GND = GROUND, the only alias (as the viewer's sameName has it); norm
    return fnmatch.fnmatchcase(g(norm(net)), g(pat))  # keeps them apart, as the sheet reader names nets with it

def load_defs(root):
    src = yaml.safe_load(open(os.path.join(root, 'pinouts', '_sources.yaml')))
    defs = {}
    for f in sorted(glob.glob(os.path.join(root, 'pinouts', '*.yaml'))):
        k = os.path.basename(f)[:-5]
        if k.startswith('_'): continue
        d = yaml.safe_load(open(f))
        d['pins'] = {int(n): p for n, p in d['pins'].items()}
        defs[k] = d
    return defs, src

def load_board(root, bid):
    f = os.path.join(root, 'boards', bid, 'pinouts.yaml')
    return yaml.safe_load(open(f)) if os.path.exists(f) else None

def _known(known):
    """'CN900.3-18' -> {('CN900', '3'), ..., ('CN900', '18')}; returns {key: (pins, note)}."""
    out = {}
    for key, note in known.items():
        ref, _, pins = key.partition('.')
        a, _, b = pins.partition('-')
        out[key] = ({(ref, str(i)) for i in range(int(a), int(b or a) + 1)}, note)
    return out

def check(board, bmap, defs, src):
    nets, parts = board['nets'], {p[0]: p for p in board['parts']}
    disputed = {(d[0], d[1]) for d in board.get('disputed') or []}
    on_net = Counter(a[8] for q in board['parts'] for a in q[3] if a[8] >= 0)   # pads per net
    model, known = bmap.get('model'), _known(bmap.get('known') or {})
    aliases = {norm(k): v for k, v in (bmap.get('aliases') or {}).items()}
    res = []
    for ref, use in (bmap.get('ports') or {}).items():
        if ref not in parts: raise PinoutError(f'{ref}: no such part on the board')
        if use['port'] not in defs: raise PinoutError(f'{ref}: no port definition "{use["port"]}" in pinouts/')
        d = defs[use['port']]
        pads, sheet = {}, use.get('sheet') or {}
        for k in (sheet.get('pins') or {}):
            if int(k) not in d['pins']: raise PinoutError(f'{ref}: sheet name for pin {k}, which {use["port"]} does not have')
        for a in parts[ref][3]: pads.setdefault(a[0], a)
        pins, used_alias = [], []
        for n, p in sorted(d['pins'].items()):
            p = {**p, **(p.get('models') or {}).get(model, {})}
            for s in p.get('src') or d.get('src') or []:
                if s not in src: raise PinoutError(f'{use["port"]} pin {n}: unknown source "{s}"')
            sig, pad = p['signal'], pads.get(str(n))
            net = nets[pad[8]] if pad is not None and pad[8] >= 0 else None
            lone = net is not None and AUTO.match(net) and on_net[pad[8]] == 1   # an unnamed net on this pad alone reaches nothing
            sname = (sheet.get('pins') or {}).get(n)
            if sname is not None: sname = str(sname)
            if sig is None: st = 'unknown'
            elif (ref, str(n)) in disputed: st, net = 'disputed', None   # netlist and copper disagree: never 'open' or 'nc'
            elif sig == 'NC': st = 'nc' if net is None or lone else 'differ'   # an unnamed net to other pads is still a connection
            elif pad is None: st = 'nopad'
            elif net is None or lone: st = 'open'
            elif AUTO.match(net): st = 'noname'
            else:
                al = aliases.get(norm(net))   # a board-wide name for a net, as `aliases` explains: compared as the name it stands for
                cmp = al['is'] if al else net
                st = 'agree' if any(matches(cmp, x, sig) for x in p.get('nets') or []) or (sname and matches(cmp, '=' + sname, sig)) else 'differ'
                if al and st == 'agree': used_alias.append(al['why'])
            note = next((t for pins_, t in known.values() if (ref, str(n)) in pins_), None)
            pins.append({'n': str(n), 'signal': sig, 'desc': p.get('desc'), 'why': p.get('why'), 'src': p.get('src') or d.get('src') or [],
                         'net': net, 'status': st, 'note': note, 'sheet': sname})
        res.append({'ref': ref, 'port': use['port'], 'name': use.get('name') or d['name'], 'connector': {**d['connector'], **(use.get('connector') or {})},
                    'note': ' '.join(([d['note']] if d.get('note') else []) + list(dict.fromkeys(used_alias))) or None, 'checked': use.get('checked'), 'sheet': {'page': sheet['page']} if sheet else None, 'pins': pins})
    return res

def problems(res, known):
    """Mismatches with no note, and notes with nothing to explain: both stop the build."""
    out, used = [], set()
    kn = _known(known or {})
    for r in res:
        for p in r['pins']:
            keys = [k for k, (pins, _) in kn.items() if (r['ref'], p['n']) in pins]
            if p['status'] in NEEDS_NOTE:
                if keys: used.update(keys); continue
                what = {'differ': f'board net {p["net"]}', 'open': 'no net on the board', 'nopad': 'no such pad on the board'}[p['status']]
                out.append(f'{r["ref"]} pin {p["n"]}: {what}, the pinout says {p["signal"]} (no note in pinouts.yaml)')
    out += [f'{k}: note in pinouts.yaml, but nothing there to explain' for k in kn if k not in used]
    return out

def export(res, src):
    """Compact form for the viewer: sources once, pins as lists."""
    used = sorted({s for r in res for p in r['pins'] for s in p['src']})
    return {'sources': {k: src[k] for k in used},
            'ports': [{k: r[k] for k in ('ref', 'port', 'name', 'connector', 'note', 'checked', 'sheet')} |
                      {'pins': [[p['n'], p['signal'], p['desc'], p['why'], p['src'], p['net'], p['status'], p['note'], p['sheet']] for p in r['pins']]} for r in res]}

# Reading a port's pin names again from its schematic page (for the tests; the build uses the names in pinouts.yaml).

WORD = re.compile(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', re.S)

def page_words(pdf, page):
    """The words of one PDF page as pdftotext -bbox gives them: (x0, y0, x1, y1, text), points, y down."""
    out = subprocess.run(['pdftotext', '-f', str(page), '-l', str(page), '-bbox', pdf, '-'], check=True, capture_output=True, text=True).stdout
    return [(float(a), float(b), float(c), float(d), html.unescape(t)) for a, b, c, d, t in WORD.findall(out)]

def sheet_pairs(words, ref, npins, reach=(160, 330, 330), gap=20):
    """{pin number: {names}}: on a connector symbol each pin's number and its name sit side by side on one line. A
    number word (1..npins) within reach (sideways, above, below, in points) of a label word equal to ref pairs with the
    words right next to it on its line (middles within 1.6 pt, or 30% of a taller word's height), one on each side,
    when they are no more than `gap` points away and are not numbers themselves. Several readings stay several (a filter's pin 2 beside the connector reads too): the test only
    asks that the recorded name is among them, so this confirms names read by eye; it does not find them."""
    out = {}
    for L in (w for w in words if w[4] == ref):
        box = [w for w in words if L[0] - reach[0] < w[0] < L[2] + reach[0] and L[1] - reach[1] < w[1] < L[3] + reach[2]]
        for n in box:
            if not re.fullmatch(r'\d+', n[4]) or not 1 <= int(n[4]) <= npins: continue
            cy = (n[1] + n[3]) / 2
            line = [m for m in box if m is not n and abs((m[1] + m[3]) / 2 - cy) <= max(1.6, 0.3 * (m[3] - m[1]))]   # a big name's middle may sit a little off its small number's
            left = [m for m in line if m[2] <= n[0] + 0.5]
            right = [m for m in line if m[0] >= n[2] - 0.5]
            for m, d in ((max(left, key=lambda m: m[2], default=None), lambda m: n[0] - m[2]),
                         (min(right, key=lambda m: m[0], default=None), lambda m: m[0] - n[2])):
                if m and d(m) < gap and not re.fullmatch(r'[\d.]+', m[4]): out.setdefault(int(n[4]), set()).add(m[4])
    return out

def sheet_pdf(root, bid):
    """The board's own schematic PDF, as tools/fetch_schematics.py puts it, or None for a board with none."""
    sc = (yaml.safe_load(open(os.path.join(root, 'boards', bid, 'board.yaml'))).get('schematic') or {}).get('set')
    return os.path.join(root, 'sources', 'schematics', sc + '.pdf') if sc else None
