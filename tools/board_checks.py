#!/usr/bin/env python3
"""Places where a board from Chris's Amiga PCB Explorer data looks wrong in itself: the parts list and the netlist's
names against the copper, with no second source. Nothing is changed and nothing is decided: every line is a place to
look at on the schematic. The copper is the reader's own (amigapcb_board.convert), corrections applied.

  pad      a pin that lies on no pad (a part with eight or more is one line; a one-pin mark with no name is none)
  shorted  a two-pin part with both pins on one net, but for a jumper or a bead
  swapped  two pins of a part, each on copper that carries the other's name and not its own, where the reader did
           not exchange them itself (a pin that could pair with two others)
  alone    a named pin whose copper joins other pins, none of its name, though the name has pins elsewhere
           (three or more; not a pin of a swapped pair; not a supply pin whose copper reaches that supply's plane)

Two more are counted and listed after those. They are what the data looks like where it is right, so a place to look
at only when the part itself is in doubt:

  link     a jumper or a ferrite bead with both pins on one net: a jumper closed by a track, or a bead the netlist
           does not part the net at (by the reference: JP, J or FB, with Chris's X before it or not)
  nolead   a pin with no pad, no name and no copper on a part of three or more pins, all of whose other pins lie
           on pads: a lead the part does not have (six of U102's on the A4000D Rev B)

Usage: board_checks.py            a count for every board
       board_checks.py <id>...    the places on those boards, tab-separated: check, where, name, what
"""
import collections, os, re, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
import amigapcb_board as A

CHECKS = ('pad', 'shorted', 'swapped', 'alone', 'link', 'nolead')
LINK = re.compile(r'X?(JP?|FB)\d')

def supplies(probe):
    """{copper: {names}}: the supply of each plane (the name most pins in its main region carry) that a hole on that
    copper reaches. A pin joined to its supply through the plane has no pin of its name on its own copper."""
    pins, layers, root = probe['pins'], probe['layers'], probe['root']
    if not all(n in layers for n in A.PLANES): return {}
    same = A._art(layers['VCC']) == A._art(layers['GND'])   # one artwork under both names: read it once
    out = collections.defaultdict(set)
    for name, T in A.planes(layers, A._holes(pins, probe['flashes'])[0], probe['px']).items():
        if same and name == 'VCC': continue
        c = collections.Counter(pins[k[1]][6] for k, v in T['at'].items() if k[0] == 'pin' and v == T['main'] and pins[k[1]][6])
        if not c: continue
        unsure = set(T['unsure'])
        for k in probe['keys']:
            if T['at'].get(k) == T['main'] or k in unsure: out[root(k)].add(c.most_common(1)[0][0])
    return out

def find(probe, board, on_plane=None):
    """[(check, where, name, what)] for a board: probe as amigapcb_board.convert fills it, board as it returns."""
    pins, members, root, pads_at = probe['pins'], probe['members'], probe['root'], probe['pads_at']
    if on_plane is None: on_plane = supplies(probe)
    nm = lambda i: pins[i][6]; pid = lambda i: f'{pins[i][0]}.{pins[i][1]}'
    def others(i):
        r = root(('pin', i))
        return [m for m in members[r] if m != i] if r is not None else []
    def carries(o): return dict(collections.Counter(nm(m) or '-' for m in o).most_common(3))
    rows = []; size = collections.Counter(p[0] for p in pins); off = collections.defaultdict(list)
    for i, (ref, _, x, y, t, s, _) in enumerate(pins):
        if pads_at['BOT' if s and not t else 'TOP'].near(x, y, 0.15) is None: off[ref].append(i)
    for ref, L in off.items():
        if len(L) >= 8:   # a part drawn without pads (the fingers of a card edge), or one that stands off all of them
            rows.append(('pad', ref, '-', f'{len(L)} of its {size[ref]} pins')); continue
        for i in L:
            o = others(i)
            if size[ref] == 1 and not nm(i) and not o: continue   # a mark on the board, not a pin
            bare = lambda j: not nm(j) and not others(j)
            if size[ref] >= 3 and len(L) < size[ref] and all(bare(j) for j in L):   # the part sits on its pads without them
                rows.append(('nolead', pid(i), '-', f'{size[ref] - len(L)} of its {size[ref]} pins lie on pads')); continue
            rows.append(('pad', pid(i), nm(i) or '-', f'the copper there joins {len(o)} pins {carries(o)}' if o else 'no copper there'))
    N = board['nets']
    for p in board['parts']:
        a = p[3]
        if len(a) == 2 and a[0][8] >= 0 and a[0][8] == a[1][8]:
            rows.append(('link' if LINK.match(p[0]) else 'shorted', p[0], N[a[0][8]], f'pins {a[0][0]} and {a[1][0]}'))
    by = collections.defaultdict(list)
    for i, p in enumerate(pins):
        if nm(i): by[p[0]].append(i)
    paired = set()
    for ref, L in by.items():
        cu = {i: {nm(m) for m in others(i) if nm(m)} for i in L}
        for k, a in enumerate(L):
            for b in L[k + 1:]:
                if nm(a) != nm(b) and nm(b) in cu[a] and nm(a) not in cu[a] and nm(a) in cu[b] and nm(b) not in cu[b]:
                    paired |= {a, b}
                    rows.append(('swapped', f'{pid(a)} / {pid(b)}', f'{nm(a)} / {nm(b)}',
                                 f'the copper at pin {pins[a][1]} carries {nm(b)}, at pin {pins[b][1]} {nm(a)}'))
    count = collections.Counter(nm(i) for i in range(len(pins)) if nm(i))
    for i in range(len(pins)):
        n = nm(i); o = others(i)
        if i in paired or not n or count[n] < 3 or not o or any(nm(m) == n for m in o) or n in on_plane.get(root(('pin', i)), ()): continue
        rows.append(('alone', pid(i), n, f'its copper joins {len(o)} pins {carries(o)}, such as {", ".join(pid(m) for m in o[:4])}'))
    return sorted(rows, key=lambda r: CHECKS.index(r[0]) >= 4)   # the two kinds that are no fault go last

def run(ids=None):
    """{board id: rows} for the boards read from Chris's data (those named, or all)."""
    import corrections
    from manifest import load_boards, layout_file
    S = os.path.join(R, 'sources'); res = {}
    for m in load_boards(R):
        if m['layout']['reader'] != 'amigapcb' or (ids and m['id'] not in ids): continue
        probe = {}; meta = dict(id=m['id'], name=m['name'], kind=m['kind'], src=m['credit'], lic=m['licence'])
        res[m['id']] = find(probe, A.convert(layout_file(m, S), meta, fix=corrections.load(R, m['id']), probe=probe))
    return res

if __name__ == '__main__':
    import contextlib, io
    ids = sys.argv[1:]
    with contextlib.redirect_stdout(io.StringIO()): res = run(ids)   # the reader's own report is convert.py's to print
    if ids and set(ids) - set(res): sys.exit('not a board read from Chris\'s data: ' + ', '.join(sorted(set(ids) - set(res))))
    for bid, rows in res.items():
        c = collections.Counter(r[0] for r in rows)
        if ids: print(*('\t'.join((bid, *r)) for r in rows), sep='\n')
        print(bid, ', '.join(f'{k} {c[k]}' for k in CHECKS), file=sys.stderr if ids else sys.stdout)
