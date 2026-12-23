"""Values of resistors and capacitors read from a board's own schematic, for boards whose source data gives none.

Usage: sheet_passives.py [board id ...]   (writes boards/<id>/passives.yaml; default: every board in BOARDS)

A value is taken only when every step is clear (tests/test_sheet_passives.py):
1. The drawn part: a small symbol with one lead at each end of its long middle line (a resistor or a capacitor).
2. Its reference and its value: the word nearest the symbol, when the symbol is also the nearest to that word, with no
   second one about as near. What is settled is set aside and the rest looked at again. A value must be printed within
   VALUE_FAR of the symbol, and no other free value within VALUE_MARGIN of being as near (C239 on A1200 page 5 has 0.01uF
   and 100uF beside it: neither is taken).
   Parts drawn in a tight stack (R1 to R92 on A4000T page 2) stay blank: telling the rows apart by the distance from the
   lead line was tried and gave 5 of 160 values that the A4000's parts list does not bear out (23 December 2026).
3. The connections: both ends of the drawn part must reach what the part's two pads reach on the board: a net of the
   same name, the same pin of a chip or connector, or the same neighbouring resistor or capacitor. A chip pin on the
   sheet that the board has on another net than that end stops it.
4. A part drawn more than once (or two parts with one reference) must come out with one value.
A board whose sheets are of another machine revision (`agrees`) also needs an open remake of the same revision to have
the same value. `list` adds the values of a parts list on another board here, for a part whose pads agree both.
Everything else stays blank. part_values.py reads the file at every build and checks each word is on its sheet."""
import json, math, os, re, sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
import part_values, pinouts, schematics, schread

BOARDS = {'a1200-r1d1': {}, 'a1200-r2b': {}, 'a600-r2a': {}, 'cd32-r3': {}, 'cd32-r41': {}, 'a4000t-r4': {},
          'a4000-r2': {'list': 'a4000'}, 'a500-r8a': {'agrees': 'a500p'}}
REF = re.compile(r'^(R|ER|C|CE|EC)\d{1,4}[A-Z]?$')
OHMS = re.compile(r'^(\d+(\.\d+)?|\.\d+)[KM]?$', re.I)
FARADS = re.compile(r'^(\d+(\.\d+)?|\.\d+)(UF|NF|PF)([-/].*)?$', re.I)
REF_FAR, REF_MARGIN, VALUE_FAR, VALUE_MARGIN, TOL = 6, 1.5, 5, 3, 0.3   # points

def capacitor(ref): return ref[0] == 'C' or ref.startswith('EC')
def is_value(text, cap):
    """Is the word a value? A single digit is a pin number as often as ohms: never taken."""
    return bool((FARADS if cap else OHMS).match(text)) and not re.fullmatch(r'\d', text)

amount, same = part_values.amount, part_values.same

def symbols(segs):
    """[(box, (end, end))]: symbols with one lead at each end of their long middle line."""
    paths, out = defaultdict(list), []
    for s in segs:
        if (s[4], s[5]) in schread.STYLE['body']: paths[s[6][0]].append(s)
    for ss in paths.values():
        pts = [p for s in ss for p in ((s[0], s[1]), (s[2], s[3]))]
        lo, hi = [min(p[i] for p in pts) for i in (0, 1)], [max(p[i] for p in pts) for i in (0, 1)]
        size = [hi[i] - lo[i] for i in (0, 1)]; a = 0 if size[0] > size[1] else 1
        if len(ss) < 4 or not 10 <= size[a] <= 34 or not 3 <= size[1 - a] <= 0.8 * size[a]: continue
        ends = [{(round(p[0], 1), round(p[1], 1)) for p in pts if abs(p[a] - e[a]) < 0.2} for e in (lo, hi)]
        if any(len(e) != 1 for e in ends): continue
        p, q = (next(iter(e)) for e in ends)
        if abs(p[1 - a] - q[1 - a]) <= 0.5: out.append(((*lo, *hi), (p, q)))
    return out

def gap(a, b): return math.hypot(max(0, a[0] - b[2], b[0] - a[2]), max(0, a[1] - b[3], b[1] - a[3]))

def settle(boxes, words, fits, far, margin):
    """{box index: word index}: each other's nearest with no second within `margin`, repeated on what is left."""
    got, left, free = {}, set(range(len(boxes))), set(range(len(words)))
    d = {(i, j): gap(boxes[i], words[j][1:5]) for i in left for j in free if fits(i, j)}
    def nearest(c): c = sorted(c)[:2]; return c[0] if c and (len(c) < 2 or c[1][0] - c[0][0] >= margin) else None
    while True:
        new = []
        for i in left:
            w = nearest((d[i, j], j) for j in free if (i, j) in d)
            if w and w[0] <= far:
                b = nearest((d[u, w[1]], u) for u in left if (u, w[1]) in d)
                if b and b[1] == i: new.append((i, w[1]))
        if not new: return got
        for i, j in new: got[i] = j; left.discard(i); free.discard(j)

def read_page(segs, dots, words, page):
    """[{ref, value, page, ends: [{names, pins, parts}] * 2}] for the resistors and capacitors drawn on one page."""
    syms = symbols(segs)
    refs = [w for w in words if REF.match(w[0])]
    vals = [w for w in words if is_value(w[0], True) or is_value(w[0], False)]
    named = settle([s[0] for s in syms], refs, lambda i, j: True, REF_FAR, REF_MARGIN)
    idx = sorted(named); ref = [refs[named[i]][0] for i in idx]
    valued = settle([syms[i][0] for i in idx], vals, lambda i, j: is_value(vals[j][0], capacitor(ref[i])), VALUE_FAR, VALUE_MARGIN)
    nets = schread.wire_nets(segs, dots, words)
    parts, _, _ = schread._page_parts(segs, dots, words, page, nets)
    pins = defaultdict(set)
    for r, ps in parts.items():
        for n, p in ps.items():
            if p['net'] is not None: pins[p['net']].add((r, n))
    term = schread._terminal_names(segs, nets, words)
    names = [{part_values.key(words[w][0]) for w in n['words'] if re.search('[A-Za-z]', words[w][0])} | {part_values.key(t[0]) for t in term.get(k, ())}
             for k, n in enumerate(nets)]
    def at(p): return {k for k, n in enumerate(nets) for i in n['segs'] if schread._pt_seg(*p, segs[i]) <= TOL}
    on = [[at(p) for p in syms[i][1]] for i in idx]
    near = defaultdict(set)
    for r, ends in zip(ref, on):
        for e in ends:
            if len(e) == 1: near[next(iter(e))].add(r)
    out = []
    for x, r in enumerate(ref):
        ends = []
        for e in on[x]:
            k = next(iter(e)) if len(e) == 1 else None
            ends.append({'names': names[k], 'pins': pins[k], 'parts': near[k] - {r}} if k is not None else {'names': set(), 'pins': set(), 'parts': set()})
        out.append({'ref': r, 'value': vals[valued[x]][0] if x in valued else None, 'page': page + 1, 'ends': ends})
    return out

def agrees(end, net, name, at, members):
    """True when the drawn end reaches what this board net reaches, False when it reaches something else, None unknown."""
    known = [at[p] for p in end['pins'] if p in at]
    if any(n != net for n in known): return False
    return True if known or name in end['names'] or end['parts'] & members else None

def match(found, board, alias):
    """{ref: [value, page]} for what is read on a schematic, against the board's parts; and why the others are left out."""
    at, members, why = {}, defaultdict(set), defaultdict(int)
    for p in board['parts']:
        for x in p[3]:
            if x[8] >= 0: at[p[0], x[0]] = x[8]; members[x[8]].add(p[0])
    parts, got = {p[0]: p for p in board['parts']}, defaultdict(list)
    for f in found:
        p = parts.get(f['ref'])
        if not p or p[1]: continue
        if not f['value']: why['no clear value'] += 1; continue
        nets = [x[8] for x in p[3]]
        if len(nets) != 2 or -1 in nets: why['pads'] += 1; continue
        key = [part_values.key(alias.get(board['nets'][n], board['nets'][n])) for n in nets]
        ways = [[agrees(f['ends'][i], nets[j], key[j], at, members[nets[j]] - {f['ref']}) for i, j in enumerate(o)] for o in ((0, 1), (1, 0))]
        if any(w == [True, True] for w in ways): got[f['ref']].append((f['value'], f['page']))
        else: why['connects elsewhere' if all(False in w for w in ways) else 'an end not known'] += 1
    out = {}
    for r, l in got.items():
        if all(same(l[0][0], v) for v, _ in l): out[r] = list(l[0])
        else: why['two values'] += 1
    return out, dict(why)

def shown(text, cap): return text if cap or re.search('[KM]$', text, re.I) else text + ' ohm'

def read_schematic(sid):
    pdf = os.path.join(R, 'sources', 'schematics', sid + '.pdf'); words = part_values.sheet_words(R, sid, pdf); out = []
    for p, svg in enumerate(schread.svg_pages(pdf)):
        out += read_page(*schread.page_geometry(svg), words[p]['words'], p)
    return out

def values_for(bid, boards, man):
    """(values, why) for one board: {ref: [value as shown, page or the other board's id]}."""
    opt = BOARDS[bid]; b = boards[bid]
    alias = {k: v['is'] for k, v in ((pinouts.load_board(R, bid) or {}).get('aliases') or {}).items()}
    got, why = match(read_schematic(man['schematic']['set']), b, alias)
    if 'agrees' in opt:
        other = {p[0]: p[1] for p in boards[opt['agrees']]['parts']}
        keep = {r: v for r, v in got.items() if same(v[0], other.get(r, ''))}
        why['the remake differs'] = len(got) - len(keep); got = keep
    out = {r: [shown(v, capacitor(r)), pg, *([opt['agrees']] if 'agrees' in opt else [])] for r, (v, pg) in got.items()}
    if 'list' in opt:
        src = boards[opt['list']]; theirs = {p[0]: p[1] for p in src['parts']}; power = set(man.get('power_nets') or []) | {'GND', 'GROUND'}
        out = {r: v for r, v in out.items() if not theirs.get(r) or same(v[0], theirs[r])}   # sheet and list differ: neither
        for p in b['parts']:
            r = p[0]
            if p[1] or r in got or not REF.match(r) or not theirs.get(r) or len(p[3]) != 2: continue
            res = part_values.compare_board(b, r, src, r, power)
            if res['agree'] == 2 and not res['conflict']: out[r] = [theirs[r], opt['list']]
    return dict(sorted(out.items(), key=lambda x: part_values._natural(x[0]))), why

HEADER = """# Resistor and capacitor values read from this board's schematic. Made by tools/sheet_passives.py: do not edit by hand.
# ref: [value, PDF page of the sheet it is printed on{extra}]
"""
def one(bid):
    import manifest
    boards = {b['id']: b for b in json.load(open(R + '/build/boards.json', encoding='utf8'))}
    man = next(m for m in manifest.load_boards(R) if m['id'] == bid)
    vals, why = values_for(bid, boards, man)
    with open(f'{R}/boards/{bid}/passives.yaml', 'w', encoding='utf8') as f:
        f.write(HEADER.format(extra=', or the board here whose parts list gives it' if 'list' in BOARDS[bid] else ', a board here that has the same value' if 'agrees' in BOARDS[bid] else ''))
        for r, v in vals.items(): f.write(f'{r}: {json.dumps(v, ensure_ascii=False)}\n')
    n = sum(bool(REF.match(p[0])) for p in boards[bid]['parts'])
    return f'{bid}: {len(vals)} of {n} resistors and capacitors; left out: {why}'

if __name__ == '__main__':
    with ProcessPoolExecutor(4) as ex:
        for line in ex.map(one, sys.argv[1:] or list(BOARDS)): print(line)
