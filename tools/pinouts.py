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
Every differ, open and nopad must be explained in the board's `known` notes; a note with nothing to explain is reported too.
"""
import fnmatch, glob, os, re
import yaml

class PinoutError(Exception): pass

AUTO = re.compile(r'^(?:.*/)?(?:Net-\(|N\$\d|unconnected-)')
NEEDS_NOTE = ('differ', 'open', 'nopad')

def norm(name):
    """Compare names without the sheet path, the active-low marks and case: '/Paula & Audio Stuff/~fire1' -> 'FIRE1'."""
    return name.rsplit('/', 1)[-1].strip().lstrip('~_').rstrip('*').upper()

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
    model, known = bmap.get('model'), _known(bmap.get('known') or {})
    res = []
    for ref, use in (bmap.get('ports') or {}).items():
        if ref not in parts: raise PinoutError(f'{ref}: no such part on the board')
        if use['port'] not in defs: raise PinoutError(f'{ref}: no port definition "{use["port"]}" in pinouts/')
        d = defs[use['port']]
        pads = {}
        for a in parts[ref][3]: pads.setdefault(a[0], a)
        pins = []
        for n, p in sorted(d['pins'].items()):
            p = {**p, **(p.get('models') or {}).get(model, {})}
            for s in p.get('src') or d.get('src') or []:
                if s not in src: raise PinoutError(f'{use["port"]} pin {n}: unknown source "{s}"')
            sig, pad = p['signal'], pads.get(str(n))
            net = nets[pad[8]] if pad is not None and pad[8] >= 0 else None
            if sig is None: st = 'unknown'
            elif sig == 'NC': st = 'nc' if net is None else 'noname' if AUTO.match(net) else 'differ'
            elif pad is None: st = 'nopad'
            elif net is None: st = 'open'
            elif AUTO.match(net): st = 'noname'
            else: st = 'agree' if any(fnmatch.fnmatchcase(norm(net), norm(x)) for x in p.get('nets') or []) else 'differ'
            note = next((t for pins_, t in known.values() if (ref, str(n)) in pins_), None)
            pins.append({'n': str(n), 'signal': sig, 'desc': p.get('desc'), 'why': p.get('why'), 'src': p.get('src') or d.get('src') or [],
                         'net': net, 'status': st, 'note': note})
        res.append({'ref': ref, 'port': use['port'], 'name': use.get('name') or d['name'], 'connector': {**d['connector'], **(use.get('connector') or {})},
                    'note': d.get('note'), 'checked': use.get('checked'), 'pins': pins})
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
            'ports': [{k: r[k] for k in ('ref', 'port', 'name', 'connector', 'note', 'checked')} |
                      {'pins': [[p['n'], p['signal'], p['desc'], p['why'], p['src'], p['net'], p['status'], p['note']] for p in r['pins']]} for r in res]}
