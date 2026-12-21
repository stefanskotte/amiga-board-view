"""Display names for a Sprint-Layout board's nets, from its own design file and from datasheets.

The Sprint boards' connections come from the Gerbers' copper, and each net is named after its first pad, Net-(REF-PadN)
(tools/sprint_board.py). Three things can name such a net, and a name is given only where they leave no doubt:

1. Pad names in the .lay6 (the ReAmiga 4000CR and A3000 files name most pads after their signal). A net takes the name
   when at least two of its part pads are named, every named pad and via on it carries that same name, and no other net
   carries it (compared as tools/net_names.key does). A name on two nets (a signal split by a series part, or a label
   copied onto a part's other pins) names neither.
2. Ground and +5V from the supply pins of standard chips (datasheets: the 74 logic families' corner supply pins, the 1488
   and 1489 line driver and receiver, the MAX232). The file numbers pads in its own order, so a chip's pin numbers come from
   where its pads lie: two straight rows, numbered counter-clockwise seen from the top (clockwise for a part on the
   bottom), starting at either end, so every chip has two ways round. Most chips are symmetric (their two supply pins
   swap when the chip is turned), so they give the pair {ground, +5V}; a chip that is not (the 1488, the MAX232), or
   printed GND or +5V labels, tells which is which. At least three chips must agree for each, and none may put a
   ground pin on the +5V net or the other way round (either way round); a chip whose supply pin is on some third net is
   listed, not counted.
3. Rail names printed on the board (a silkscreen text in the .lay6 that is exactly +5V, GND, +12V, -12V or -5V), each
   tied to the pad it sits beside: the nearest pad on the same face, within 3.5 mm, with every pad of another net at
   least 1.5 times as far. A rail's labels name the net holding at least two of them and more than all other nets
   together, and only if no other rail's label lands there. Ground and +5V from labels must agree with the chips.

The names go into boards/<id>/net_names.yaml (tools/net_names.py checks them like any other) with a src that says which
of these it rests on. Entries this tool did not write (another src) are kept. Run it after tools/convert.py; a test
checks the committed files are current. See HANDOFF.md."""
import collections, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yaml
from net_names import key, path as names_path

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- pin numbers from the pads' places
def numbering(part):
    """The ways a dual-row part's pads can be numbered as a DIP or SO is: [{pin: pad}], two (one per end pin 1 can be
    at), or [] when the pads are not two equal straight rows."""
    pads = part[3]; n = len(pads)
    if n < 4 or n % 2: return []
    for ax in (0, 1):   # rows along x (same y) or along y (same x)
        rows = collections.defaultdict(list)
        for p in pads: rows[round(p[2 - ax] / 10)].append(p)
        if len(rows) == 2 and all(len(v) == n // 2 for v in rows.values()): break
    else: return []
    k = 2 - ax
    cx = sum(p[1] for p in pads) / n; cy = sum(p[2] for p in pads) / n
    ring = sorted(pads, key=lambda p: math.atan2(-(p[2] - cy), p[1] - cx))   # counter-clockwise on screen (y down)
    if part[2] == 1: ring = ring[::-1]
    out = []
    for s in range(n):
        o = ring[s:] + ring[:s]
        if len({round(p[k] / 10) for p in o[:n // 2]}) == 1 and len({round(p[k] / 10) for p in o[n // 2:]}) == 1:
            out.append({i + 1: p for i, p in enumerate(o)})
    return out

# ---- supply pins from datasheets
# 74 logic whose supply pins are the corners: ground at pin n/2, VCC at pin n. The families listed run on 5 V only
# (absolute maximum 7 V), so their VCC is the +5V rail; HC and AC also run on 2 to 6 V and are left out.
CORNER = {**dict.fromkeys(('00', '02', '04', '07', '08', '10', '14', '32', '74', '86', '125', '126'), 14),
          **dict.fromkeys(('138', '139', '157', '158', '161', '163', '166', '174', '175', '257'), 16),
          **dict.fromkeys(('240', '244', '245', '273', '373', '374', '377', '541', '573', '574'), 20),
          **dict.fromkeys(('646', '652'), 24)}   # part number: pin count
LOGIC = re.compile(r'^(?:74)?(LS|S|F|ALS|AS|HCT|ACT)(\d+)$|^74(\d+)$')
def supply(value, n):
    """{'GND': [pins], '+5V': [pins]} for a part, or None when its datasheet supply pins are not known here."""
    v = value.strip().upper()
    m = LOGIC.match(v)
    if m:
        num = m.group(2) or m.group(3)
        return {'GND': [n // 2], '+5V': [n]} if CORNER.get(num) == n else None
    if v in ('1488', 'MC1488') and n == 14: return {'GND': [7]}           # pin 1 VEE, 7 GND, 14 VCC (both about 12 V)
    if v in ('1489', 'MC1489') and n == 14: return {'GND': [7]}           # pin 7 GND, 14 VCC
    if v == 'MAX232' and n == 16: return {'GND': [15], '+5V': [16]}       # pin 15 GND, 16 VCC (5 V)
    return None

def _ways(part, pins):
    """For each way round: {role: set of nets at its pins}."""
    return [{r: {num[k][8] for k in ks} for r, ks in pins.items()} for num in numbering(part)]

NO_CHIPS = 'no chip with known supply pins'
def rails(board, labels):
    """Ground and +5V nets from the chips' supply pins, told apart by an asymmetric chip or by labels (attached
    (text, ref, pad, net)). Returns {'GND', '+5V': net or None, 'chips': {role: [refs]}, 'odd': [refs], 'why': text}."""
    chips = []
    for p in board['parts']:
        s = supply(p[1], len(p[3]))
        if s:
            w = _ways(p, s)
            if w: chips.append((p[0], p[1], s, w))
    none = {'GND': None, '+5V': None, 'chips': {}, 'odd': [], 'why': ''}
    def agrees(w, g, v): return w['GND'] == {g} and ('+5V' not in w or w['+5V'] == {v})
    def clashes(w, g, v): return v in w['GND'] or g in w.get('+5V', ())
    cand = {(g, v) for _, _, s, ws in chips for w in ws for g in w['GND'] for v in w.get('+5V', ()) if g != v and g >= 0 and v >= 0}
    score = {c: sum(any(agrees(w, *c) for w in ws) for _, _, _, ws in chips) for c in cand}
    if not score: return dict(none, why=NO_CHIPS)
    best = max(score.values()); top = sorted(c for c in score if score[c] == best)
    lab = collections.defaultdict(set)
    for t, _, _, net in labels:
        if t in ('GND', '+5V'): lab[t].add(net)
    def by_labels(c):
        g, v = c
        if g in lab['+5V'] or v in lab['GND']: return False
        return bool(lab['GND'] & {g} or lab['+5V'] & {v})
    told_by = None
    if len(top) > 1:
        told = [c for c in top if by_labels(c)]
        if len(told) != 1: return dict(none, why='the chips cannot tell ground from +5V (their supply pins swap when turned), and no printed label settles it')
        pick = told[0]
        told_by = [x for x in labels if (x[0], x[3]) in (('GND', pick[0]), ('+5V', pick[1]))]
    else:
        pick = top[0]
        if pick[0] in lab['+5V'] or pick[1] in lab['GND']: return dict(none, why='a printed label disagrees with the chips')
    g, v = pick
    bad = [r for r, _, _, ws in chips if all(clashes(w, g, v) for w in ws)]
    if bad: return dict(none, why=f'{", ".join(bad)} would have a ground pin on +5V or the other way round')
    ok = {'GND': [], '+5V': []}; odd = []
    for r, val, s, ws in chips:
        if any(agrees(w, g, v) for w in ws):
            for role in s: ok[role].append(r)
        else: odd.append(r)
    out = {'GND': g if len(ok['GND']) >= 3 else None, '+5V': v if len(ok['+5V']) >= 3 else None,
           'chips': {k: sorted(x, key=_natural) for k, x in ok.items()}, 'odd': sorted(odd, key=_natural), 'why': ''}
    if out['GND'] is None or out['+5V'] is None: out = dict(out, GND=None, **{'+5V': None}, why='fewer than three chips agree')
    if out['GND'] is not None:   # what told ground from +5V: an asymmetric chip, or the labels
        out['split_by'] = told_by if told_by is not None else \
            sorted(((r, val) for r, val, s, ws in chips if any(agrees(w, g, v) for w in ws) and not any(agrees(w, v, g) for w in ws)), key=lambda x: _natural(x[0]))
    return out

def _natural(ref): return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', ref)]

# ---- printed labels
RAILS = ('+5V', 'GND', '+12V', '-12V', '-5V')
NEAR, APART = 350, 1.5   # 0.01 mm; how much farther every pad of another net must be
def attach(labels, parts):
    """labels: [(text, x, y, silk layer)] in board units (0.01 mm, y down), silk layer 2 top, 4 bottom. Returns
    [(text, ref, pad, net)] for those that sit clearly beside one net's pad on their face."""
    out = []
    for t, x, y, layer in labels:
        face = 0 if layer == 2 else 1
        d = sorted((math.hypot(a[1] - x, a[2] - y), p[0], a[0], a[8]) for p in parts for a in p[3] if a[7] in (face, 2))
        if not d or d[0][0] > NEAR or d[0][3] < 0: continue
        if any(o[3] != d[0][3] and o[0] < APART * d[0][0] for o in d[1:]): continue
        out.append((t, d[0][1], d[0][2], d[0][3]))
    return out

def label_rails(att):
    """{rail: (net, ['REF pad N', ...])} for rails whose labels clearly name one net."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for t, ref, pad, net in att: by[t][net].append(f'{ref} pad {pad}')
    on = collections.defaultdict(set)
    for t, nets in by.items():
        for n in nets: on[n].add(t)
    out = {}
    for t, nets in by.items():
        n, where = max(nets.items(), key=lambda kv: len(kv[1]))
        if len(where) >= 2 and len(where) > sum(len(w) for m, w in nets.items() if m != n) and on[n] == {t}: out[t] = (n, where)
    return out

# ---- pad names in the layout
def ident_names(nets, named):
    """named: {net: {'pads': named part pads, 'names': {name: count over named pads and vias}}}. Returns
    ({net: (name, named part pads)}, {net: why not})."""
    got, why = {}, {}
    for n, e in named.items():
        names = e['names']
        if len(names) > 1: why[n] = 'the layout names its pads ' + ', '.join(f'{k} ({c})' for k, c in sorted(names.items(), key=lambda kv: -kv[1])); continue
        if e['pads'] < 2: why[n] = 'one named pad'; continue
        got[n] = (next(iter(names)), e['pads'])
    by = collections.defaultdict(list)
    for n, (name, _) in got.items(): by[key(name)].append(n)
    for k, ns in by.items():
        if len(ns) > 1:
            for n in ns: why[n] = f'{got[n][0]} is on {len(ns)} nets'; del got[n]
    return got, why

# ---- reading the .lay6 and the board together
def _layout(m):
    import sprint
    L = m['layout']; f = sprint.read(os.path.join(R, 'sources', L['source'], L['path']))
    b = f.boards[0] if not L.get('board') else next(x for x in f.boards if x.name == L['board'])
    return b

def read(m, board):
    """(named, labels) for a Sprint board: the pad names per net, and the rail labels attached to pads. Every .lay6 pad is
    matched to the board's pad at the same place (part pads by reference and file order, vias by place), or this stops."""
    import sprint, sprint_board
    b = _layout(m); objs = b.objects
    refs = sprint_board.references(objs)
    q = lambda v: int(round(v * 100))
    where = {(p[0], a[0]): a for p in board['parts'] for a in p[3]}
    vias = collections.defaultdict(set)
    for v in board['vias']: vias[v[0], v[1]].add(v[3])
    named = collections.defaultdict(lambda: {'pads': 0, 'names': collections.Counter()}); order = collections.Counter()
    for o in objs:
        if not (o.type == sprint.SMD_PAD or (o.type == sprint.THT_PAD and o.outer > o.inner)): continue
        x, y = sprint_board._pad(o)[:2]; name = o.identifier.strip()
        if o.component_id in refs:
            order[o.component_id] += 1
            a = where.get((refs[o.component_id], str(order[o.component_id])))
            if a is None or (a[1], a[2]) != (q(x), q(-y)): raise ValueError(f'{m["id"]}: {refs[o.component_id]} pad {order[o.component_id]} is not where the board data has it')
            net, part = a[8], True
        elif sprint_board._through(o) and not o.component_id:
            ns = vias.get((q(x), q(-y)), set())
            if len(ns) != 1: raise ValueError(f'{m["id"]}: no single via at ({x:.2f}, {y:.2f})')
            net, part = next(iter(ns)), False
        else: continue
        if name and net >= 0:
            named[net]['names'][name] += 1; named[net]['pads'] += part
    labels = [(o.text.strip().upper(), q(sprint.mm(o.x)), -q(sprint.mm(o.y)), o.layer) for o in objs
              if o.type == sprint.TEXT and o.shape not in (1, 2) and o.layer in (sprint.S1, sprint.S2) and o.text.strip().upper() in RAILS]
    return dict(named), attach(labels, board['parts'])

GEN = re.compile(r'^(layout \S+\.lay6: |datasheet: supply pins? of )')
def _list(xs, n=4): return ', '.join(xs[:n]) + (f' and {len(xs) - n} more' if len(xs) > n else '')

def names(m, board):
    """{net: (name, src)} and {net: why not} for one Sprint board."""
    f = os.path.basename(m['layout']['path'])
    named, att = read(m, board)
    vals = {p[0]: p[1] for p in board['parts']}
    lr = label_rails(att)
    # The layout's own pad names can tell ground from +5V too, where nearly all of a net's named pads say one of them.
    pn = [(t, None, k, n) for n, e in named.items() for t, k in e['names'].most_common(1)
          if t in ('GND', '+5V') and k >= 10 and k >= 0.9 * sum(e['names'].values())]
    rl = rails(board, att + pn)
    out, why = {}, {}
    for role in ('GND', '+5V'):
        n = rl[role]
        if n is None: continue
        refs = rl['chips'][role]
        src = f'datasheet: supply pins of {len(refs)} chips ({_list([f"{r} {vals[r]}" for r in refs])}), pin numbers from where their pads lie'
        sb = rl.get('split_by') or []
        if sb and len(sb[0]) == 2: src += f'; {_list([f"{r} ({val})" for r, val in sb], 2)} tells ground from +5V'
        elif sb:
            pads = [x for x in sb if x[1] is None]; printed = [f'{x[1]} pad {x[2]}' for x in sb if x[1] is not None]
            told = ([f'printed {"/".join(sorted({x[0] for x in sb if x[1] is not None}))} beside {_list(printed, 3)}'] if printed else []) + \
                   ([f'the pad names ({", ".join(f"{x[0]} on {x[2]} pads" for x in pads)})'] if pads else [])
            src += f'; {" and ".join(told)} in {f} tell ground from +5V'
        if role in lr and lr[role][0] == n and not (sb and len(sb[0]) == 4): src += f'; printed {role} beside {_list(lr[role][1], 3)} in {f}'
        out[n] = (role, src)
    for role in ('+12V', '-12V', '-5V', 'GND', '+5V'):
        if role not in lr: continue
        n, where = lr[role]
        if role in ('GND', '+5V'):
            # ground and +5V from labels alone only where no chip with known supply pins is on the board at all
            if rl['why'] == NO_CHIPS: out[n] = (role, f'layout {f}: printed {role} beside {_list(where, 4)}')
            continue
        if n in out: continue
        out[n] = (role, f'layout {f}: printed {role} beside {_list(where, 4)}')
    got, why = ident_names(board['nets'], named)
    taken = {key(nm) for nm, _ in out.values()}
    for n, (nm, cnt) in got.items():
        if n in out:
            if key(out[n][0]) != key(nm): why[n] = f'the layout names it {nm}, the supply pins {out[n][0]}'; del out[n]
            continue
        if key(nm) in taken: why[n] = f'{nm} names another net'; continue
        out[n] = (nm, f'layout {f}: the pad name on {cnt} pads')
    for n, (nm, src) in list(out.items()):   # a power net the layout's pad names also name: what they say, odd ones too
        if n in named and src.startswith('datasheet'):
            c = named[n]['names'].most_common(); more = sum(k for _, k in c[4:])
            out[n] = (nm, src + '; the pad names on it in the layout: ' + ', '.join(f'{x} {k}' for x, k in c[:4]) + (f', {more} others' if more else ''))
    return out, why, rl

def entries(nets, got):
    return {nets[n]: {'name': nm, 'src': src} for n, (nm, src) in sorted(got.items())}

HEADER = '''# Display names for this board's nets (tools/net_names.py checks them; see HANDOFF.md, "Net names").
# Entries whose src starts with "layout <file>.lay6:" or "datasheet: supply pins" are written by tools/layout_names.py from
# the board's own layout file and from datasheets: do not edit those, run it again. Other entries are kept as they are.
'''

def run(ids=None, write=True):
    """{board id: (text of net_names.yaml or None, (names, why, rails))} for the Sprint boards."""
    import json
    from manifest import load_boards
    B = {b['id']: b for b in json.load(open(os.path.join(R, 'build', 'boards.json'), encoding='utf8'))}
    res = {}
    for m in load_boards(R):
        if m['layout'].get('reader') != 'sprint' or (ids and m['id'] not in ids): continue
        b = B[m['id']]
        got, why, rl = names(m, b)
        p = names_path(R, m['id'])
        keep = {}
        if os.path.exists(p):
            with open(p, encoding='utf8') as fh: keep = {k: v for k, v in (yaml.safe_load(fh) or {}).items() if not GEN.match(str(v.get('src', '')))}
        idx = {n: i for i, n in enumerate(b['nets'])}
        got = {n: v for n, v in got.items() if b['nets'][n] not in keep}
        e = entries(b['nets'], got); e.update(dict(sorted(keep.items(), key=lambda kv: idx.get(kv[0], 0))))
        text = HEADER + yaml.safe_dump(e, sort_keys=False, allow_unicode=True, width=200) if e else None
        if write:
            if text:
                with open(p, 'w', encoding='utf8') as fh: fh.write(text)
            elif os.path.exists(p): os.remove(p)
        res[m['id']] = (text, (got, why, rl))
    return res

if __name__ == '__main__':
    for bid, (text, (got, why, rl)) in run(sys.argv[1:] or None).items():
        print(bid, f'{len(got)} named;', f"ground {'yes' if rl['GND'] is not None else 'no'}, +5V {'yes' if rl['+5V'] is not None else 'no'}",
              f"({rl['why']})" if rl['why'] else '', f"odd chips: {', '.join(rl['odd'])}" if rl['odd'] else '')
