"""LCSC/EasyEDA 3D models for the parts whose board files name an LCSC part number (owner's decision, 18 December 2026).

  lcsc.py collect      which board part has which LCSC number (from the KiCad or EasyEDA layout itself)
  lcsc.py fetch        download each number's footprint and 3D model from EasyEDA's public component API, the way the
                       open-source easyeda2kicad.py does it, one request at a time, into sources/lcsc3d/<number>/ (never
                       committed; the files are data only, never run)
  lcsc.py make         turn them into meshes (models/mesh/lcsc-*.json, STEP, else EasyEDA's OBJ), list them in
                       models/models.yaml and models/lcsc.yaml, and write models/boards/<board>.yaml for each board with
                       the parts whose model fits their own pads. A model that does not fit is left out, with the reason.

The mesh frame: the model turned the way the footprint draws it (EasyEDA's c_rotation), its plan box centred at 0,
its bottom at EasyEDA's z above the board (z = 0 the board surface), y up. models/lcsc.yaml keeps each number's
footprint pads in that frame, so tools/models_place.py can fit the model to a part by its pin numbers."""
import json, os, re, sys, time, urllib.error, urllib.request
import yaml

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(R, 'tools'))
LCSC = re.compile(r'C\d{3,9}')
DL = os.path.join(R, 'sources', 'lcsc3d')
UA = 'board-viewer-model-fetch/1.0'
API = 'https://easyeda.com/api/products/{}/components'
OBJ = 'https://modules.easyeda.com/3dmodel/{}'
STEP = 'https://modules.easyeda.com/qAxj6KHrDKw4blvCG8QJPs7Y/{}'
MM = 0.254   # mm per EasyEDA unit

# ---- which part has which number

def from_kicad(text):
    """{ref: LCSC number} from a KiCad 6+ layout: a footprint's "LCSC Part #" (or "LCSC") property."""
    from convert import parse, kids
    out = {}
    for f in kids(parse(text), 'footprint'):
        pr = {p[1]: p[2] for p in kids(f, 'property') if len(p) > 2}
        n = (pr.get('LCSC Part #') or pr.get('LCSC') or '').strip()
        if pr.get('Reference') and LCSC.fullmatch(n): out[pr['Reference']] = n
    return out

def from_easyeda(d):
    """{ref: LCSC number} from an EasyEDA Standard layout: a footprint's BOM supplier part, where the supplier is LCSC."""
    out = {}
    for s in d['shape']:
        if not s.startswith('LIB~'): continue
        a = s.split('#@$')[0].split('~')[3].split('`'); a = dict(zip(a[0::2], a[1::2]))
        n = (a.get('BOM_Supplier Part') or a.get('Supplier Part') or '').strip()
        sup = a.get('BOM_Supplier') or a.get('Supplier') or 'LCSC'
        text = [x.split('~') for x in s.split('#@$')[1:] if x.startswith('TEXT~P~')]
        if text and sup == 'LCSC' and LCSC.fullmatch(n): out[text[0][10]] = n
    return out

def collect(root=R):
    """{board id: {ref: LCSC number}} for every board whose layout names LCSC numbers."""
    from manifest import load_boards
    out = {}
    for m in load_boards(root):
        L = m['layout']; p = os.path.join(root, 'sources', L['source'], L['path'])
        if not os.path.exists(p): continue
        if L['reader'] == 'kicad': got = from_kicad(open(p, encoding='utf8').read())
        elif L['reader'] == 'easyeda': got = from_easyeda(json.load(open(p, encoding='utf8')))
        else: continue
        if got: out[m['id']] = got
    return out

def mapping(board, refs):
    """The board's parts that carry an LCSC number: [(ref, number)], and the refs the board does not have."""
    parts = {p[0] for p in board['parts']}
    return sorted((r, n) for r, n in refs.items() if r in parts), sorted(r for r in refs if r not in parts)

# ---- the EasyEDA footprint and its 3D model

def footprint(component):
    """From the API's component answer: the footprint's pads {pin: (x, y)} in mm and the 3D model node (or None).
    Coordinates are EasyEDA's (y down), relative to the footprint's origin."""
    pk = component['result']['packageDetail']['dataStr']; ox, oy = float(pk['head']['x']), float(pk['head']['y'])
    pads, node = {}, None
    for s in pk['shape']:
        f = s.split('~')
        if f[0] == 'PAD' and f[6] in ('1', '2', '11'): pads.setdefault(f[8], ((float(f[2]) - ox) * MM, (float(f[3]) - oy) * MM))
        elif f[0] == 'SVGNODE' and node is None:
            try: node = json.loads(s.split('~', 1)[1])
            except ValueError: node = None
    return pads, node, (ox, oy)

def model_frame(node, origin):
    """The model's place in the footprint: the middle of the outline EasyEDA drew for it (mm, y down, from the
    footprint origin), its rotation (degrees about x, y, z) and its z (mm), and the outline itself."""
    a = node['attrs']; ox, oy = origin
    rings = []
    for c in node.get('childNodes', []):
        v = [float(t) for t in c.get('attrs', {}).get('points', '').split()]
        if len(v) >= 4: rings.append([((v[i] - ox) * MM, (v[i + 1] - oy) * MM) for i in range(0, len(v) - 1, 2)])
    if rings:
        xs = [x for r in rings for x, _ in r]; ys = [y for r in rings for _, y in r]; c = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
    else:
        o = [float(t) for t in a.get('c_origin', '0,0').split(',')]; c = ((o[0] - ox) * MM, (o[1] - oy) * MM)
    rot = [float(t or 0) for t in a.get('c_rotation', '0,0,0').split(',')]
    return {'centre': c, 'rot': rot, 'z': float(a.get('z') or 0) * MM, 'uuid': a['uuid'], 'title': a.get('title', ''), 'outline': rings}

# ---- downloads (one at a time, with a pause; the answers are kept as data, never run)

def _get(url, binary=False, pause=4):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*'})
    for wait in (90, 300, None):   # refused: wait and ask again, twice at most
        try:
            with urllib.request.urlopen(req, timeout=60) as r: b = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (403, 429) or wait is None: raise
            time.sleep(wait)
    time.sleep(pause)
    if b[:2] == b'\x1f\x8b':
        import gzip; b = gzip.decompress(b)
    return b

def fetch(numbers, log=print):
    for n in sorted(set(numbers)):
        d = os.path.join(DL, n); os.makedirs(d, exist_ok=True)
        cj = os.path.join(d, 'component.json')
        if not os.path.exists(cj):
            try: b = _get(API.format(n))
            except Exception as e: log(n, 'component failed:', e, flush=True); continue
            j = json.loads(b)
            if not j.get('success', True) or not j.get('result'): log(n, 'no component'); open(cj, 'wb').write(b); continue
            open(cj, 'wb').write(b)
        j = json.load(open(cj, encoding='utf8'))
        if not j.get('result'): continue
        try: pads, node, origin = footprint(j)
        except (KeyError, TypeError, ValueError): log(n, 'no footprint'); continue
        if not node: log(n, 'no 3D model'); continue
        u = node['attrs'].get('uuid', '')
        if not re.fullmatch(r'[0-9a-f]{32}', u): log(n, 'odd model id'); continue
        for name, url, binary in (('model.step', STEP, True), ('model.obj', OBJ, False)):
            p = os.path.join(d, name)
            if os.path.exists(p): continue
            try: open(p, 'wb').write(_get(url.format(u)))
            except Exception as e: log(n, name, 'failed:', e); open(p + '.missing', 'w').write(str(e))
        log(n, node['attrs'].get('title', ''), 'ok', flush=True)

# ---- meshes and maps

MATCH = 0.75   # a model turned a quarter (or any odd angle) is turned the way whose plan view covers EasyEDA's own outline for
               # it best; if neither covers this much, which way is unsure: it is left out

def model_file(n):
    """The STEP file if EasyEDA served one, else its OBJ, as a path under sources/; and which it is."""
    for name, kind in (('model.step', 'STEP'), ('model.obj', 'OBJ')):
        p = os.path.join(DL, n, name)
        if os.path.exists(p) and os.path.getsize(p) > 200:
            head = open(p, 'rb').read(64)
            if kind == 'OBJ' or head.startswith(b'ISO-10303'): return f'lcsc3d/{n}/{name}', kind
    return None, None

def models(numbers, log=print):
    """{number: model} for the numbers with a usable footprint and 3D model, and {number: why not} for the rest.
    A model: its mesh id (one per EasyEDA model, turn and height), the file, the turn and height, the footprint's pads in the
    mesh frame, the outline in that frame."""
    ok, why = {}, {}
    for n in sorted(set(numbers)):
        cj = os.path.join(DL, n, 'component.json')
        if not os.path.exists(cj): why[n] = 'not downloaded'; continue
        j = json.load(open(cj, encoding='utf8'))
        if not j.get('result'): why[n] = 'EasyEDA has no such component'; continue
        try: pads, node, origin = footprint(j)
        except (KeyError, TypeError, ValueError): why[n] = 'no footprint'; continue
        if not node: why[n] = 'no 3D model'; continue
        f, kind = model_file(n)
        if not f: why[n] = 'the 3D model could not be downloaded'; continue
        fr = model_frame(node, origin); cx, cy = fr['centre']
        ok[n] = dict(uuid=fr['uuid'], title=fr['title'], file=f, kind=kind, rot=fr['rot'], z=round(fr['z'], 3),
                     pads={k: [round((x - cx) * 100), round(-(y - cy) * 100)] for k, (x, y) in pads.items()},
                     outline=[[[round(x - cx, 3), round(-(y - cy), 3)] for x, y in r] for r in fr['outline']])
    ids = {}
    for n, m in ok.items():   # one mesh per EasyEDA model, turn and height
        key = (m['uuid'], tuple(m['rot']), m['z'])
        if key not in ids: ids[key] = 'lcsc-' + m['uuid'][:8] + ('' if not any(k[0] == m['uuid'] for k in ids) else f'-{len(ids)}')
        m['id'] = ids[key]
    return ok, why

def run_node(jobs):
    import subprocess
    r = subprocess.run(['node', os.path.join(R, 'tools', 'models.mjs'), '--lcsc'], input=json.dumps(jobs), text=True, capture_output=True, check=True)
    return json.loads(r.stdout.strip().splitlines()[-1])

def make(log=print):
    import models_place
    got = collect(); B = {b['id']: b for b in json.load(open(os.path.join(R, 'build', 'boards.json'), encoding='utf8'))}
    ok, why = models({n for refs in got.values() for n in refs.values()})
    first = {}
    for n, m in ok.items(): first.setdefault(m['id'], n)
    jobs = [dict(id=i, file=ok[n]['file'], rot=ok[n]['rot'], z=ok[n]['z'], outline=ok[n]['outline'], write=True) for i, n in first.items()]
    rep = run_node(jobs)
    meshes = {}
    for i, n in first.items():
        r = rep.get(i, {})
        if 'error' in r: bad = 'could not be read: ' + r['error']
        elif any(v % 180 for v in ok[n]['rot']) and (r.get('match') or 0) < MATCH:   # a quarter turn: which way, the outline says
            bad = f"its plan view matches EasyEDA's outline for it only {r.get('match') or 0:.2f} either way it is turned"
        else: bad = None
        if bad:
            for k, m in ok.items():
                if m['id'] == i: why[k] = bad
            p = os.path.join(R, 'models', 'mesh', i + '.json')
            if os.path.exists(p): os.remove(p)
            continue
        meshes[i] = json.load(open(os.path.join(R, 'models', 'mesh', i + '.json'), encoding='utf8'))
        log(f"{i:16} {ok[n]['kind']:4} {r['bytes'] // 1000:5} kB  match {r['match'] if r.get('match') is None else round(r['match'], 2)}  turn {r['conv']}{ok[n]['rot']}  {ok[n]['title']}")
    ok = {n: m for n, m in ok.items() if n not in why}
    # each board's parts whose model fits their own pads
    fit = {}
    for bid, refs in sorted(got.items()):
        have, missing = mapping(B[bid], refs); parts = {p[0]: p for p in B[bid]['parts']}; fits, drop = {}, {}
        for ref, n in have:
            if n not in ok: drop[ref] = f'{n}: {why.get(n, "?")}'; continue
            try: models_place.fit_pins(parts[ref], ok[n]['pads'], meshes[ok[n]['id']]); fits[ref] = n
            except ValueError as e: drop[ref] = f'{n} {ok[n]["title"]}: ' + str(e).split(': ', 1)[-1]
        fit[bid] = (have, fits, drop)
    used = {n for _, fits, _ in fit.values() for n in fits.values()}; live = {ok[n]['id'] for n in used}
    for i in set(meshes) - live: os.remove(os.path.join(R, 'models', 'mesh', i + '.json'))   # a model no part uses is not kept
    # the list of models, and each number's pads
    lines = [x for x in open(os.path.join(R, 'models', 'models.yaml'), encoding='utf8').read().splitlines() if not x.startswith('lcsc-')]
    for i in sorted(live):
        m = ok[min(n for n in used if ok[n]['id'] == i)]
        v = {'file': m['file'], 'by': 'LCSC/EasyEDA', 'what': m['title'], 'rot': m['rot'], 'conv': rep[i]['conv'], 'z': m['z']}
        lines.append(f'{i}: ' + yaml.safe_dump(v, default_flow_style=True, width=1000, allow_unicode=True, sort_keys=False).strip())
    open(os.path.join(R, 'models', 'models.yaml'), 'w', encoding='utf8').write('\n'.join(lines) + '\n')
    with open(os.path.join(R, 'models', 'lcsc.yaml'), 'w', encoding='utf8') as h:
        h.write('# Each LCSC number with a shipped LCSC/EasyEDA 3D model (tools/lcsc.py make): its mesh and its EasyEDA footprint\'s pads\n'
                '# in the mesh frame (0.01 mm, y up), which tools/models_place.py fits to a part\'s own pads by pin number.\n')
        for n in sorted(used): h.write(f'{n}: ' + yaml.safe_dump({'model': ok[n]['id'], 'pads': ok[n]['pads']}, default_flow_style=True, width=100000).strip() + '\n')
    report = {}
    for bid, (have, fits, drop) in fit.items():
        with open(os.path.join(R, 'models', 'boards', bid + '.yaml'), 'w', encoding='utf8') as h:
            h.write(f'# {bid}: the parts drawn with LCSC/EasyEDA 3D models (models/models.yaml), by the LCSC number its layout gives them.\n'
                    '# Written by tools/lcsc.py make: only the parts whose model fits their own pads by pin number. Left out:\n')
            for ref, r in sorted(drop.items()): h.write(f'#   {ref}: {r}\n')
            for ref, n in sorted(fits.items()): h.write(f"{ref}: {{model: {ok[n]['id']}, lcsc: {n}}}\n")
        report[bid] = (len(have), len(fits), drop)
        log(bid, len(fits), 'of', len(have), 'parts with an LCSC number drawn as models;', len(drop), 'left out')
        for ref, r in sorted(drop.items()): log('   ', ref, r)
    return report

if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'collect'
    got = collect()
    if cmd == 'collect':
        B = {b['id']: b for b in json.load(open(os.path.join(R, 'build', 'boards.json'), encoding='utf8'))}
        for bid, refs in got.items():
            have, missing = mapping(B[bid], refs)
            print(bid, len(have), 'parts,', len(set(n for _, n in have)), 'numbers', ('; not on the board: ' + ' '.join(missing)) if missing else '')
        print('distinct numbers:', len({n for refs in got.values() for n in refs.values()}))
    elif cmd == 'fetch':
        fetch({n for refs in got.values() for n in refs.values()})
    elif cmd == 'make':
        make()
