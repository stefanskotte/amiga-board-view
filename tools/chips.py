"""What a chip's pins do: input, output, supply, and which inputs make which output. From chips/*.yaml, and only where the
board itself bears it out. A part gets pin roles when all of this holds:
  - its value names a chip we have (chips/_match.yaml, or the number of a standard logic family), with that many pins, or it
    is a programmed chip at a place chips/pals.yaml was compared with;
  - every ground pin of the chip is on the board's ground, every supply pin is on another supply, and none is disputed;
  - the numbers run once round the chip, anticlockwise from above, as pin numbers do.
Turned round, a chip fails the second; mirrored, or numbered in another order, the third. Where the pins stand in rows of
their own (a hybrid, a socket), eight signals with the pins' own names, and none on a wrong pin, do instead. A part that fails gets no roles, and the
reason is kept (`refused`), as for the rest of this project: unknown is shown as unknown."""
import glob, math, os, re
from collections import Counter
import yaml

FAMILY = re.compile(r'(?:^|[^0-9A-Z])(?:SN)?74(?:ACT|AC|AHCT|AHC|ALS|AS|FCT|F|HCT|HC|LS|S|LVC|ABT)?(\d{2,3})(?!\d)|^(?:ACT|ALS|FCT|HCT|HC|LS|F)(\d{2,3})(?!\d)|^(7406|7407)\b', re.I)
GROUND = re.compile(r'^(?:.*/)?_?(?:[DS]?GND|GROUND|VSS)$', re.I)
OUT = ('out', 'tri', 'oc', 'both')

def load(root):
    d = lambda f: yaml.safe_load(open(os.path.join(root, 'chips', f), encoding='utf8'))
    defs = {k: {**c, 'src': ['kicad']} for k, c in d('logic.yaml').items()} | d('custom.yaml') | d('pals.yaml')
    return defs, d('_match.yaml'), d('_sources.yaml')

def family(value):
    """'74F245, SOIC package' -> '74245'. None for anything that is not standard logic."""
    m = FAMILY.search(value or '')
    return None if not m else m[3] or '74' + (m[1] or m[2])

def which(value, pads, defs, match, at=None):
    """at: (board, part): a programmed chip is known by its place, as its value names only the empty chip."""
    placed = next((k for k, c in defs.items() if at and c.get('places', {}).get(at[0]) == at[1]), None)
    if placed: return placed if len(defs[placed]['pins']) == pads else None
    k = family(value)
    if k == '744066': k = '4066'   # the 74HC4066 has the 4066's pins
    if re.search(r'74HC4066|\bHC4066', value or '', re.I): k = '4066'
    if k in defs and len(defs[k]['pins']) == pads: return k
    return next((r['chip'] for r in match if r['pads'] == pads and re.search(r['value'], value or '', re.I)), None)

def pins_of(pads):
    """The part's pins without its locating pegs: some data numbers the one to three pegs of a PLCC after the last pin. A
    peg is on no net. [(pads, how many pins)], the whole part first; only for parts of 28 pins or more."""
    by = {}
    for a in pads: by.setdefault(a[0], []).append(a[8])
    n = len(by); out = [(pads, n)]
    if set(by) != {str(i) for i in range(1, n + 1)}: return out
    for k in (1, 2, 3):
        if n - k < 28 or any(x >= 0 for x in by[str(n - k + 1)]): break
        out.append(([a for a in pads if int(a[0]) <= n - k], n - k))
    return out

def ground(board):
    """The board's ground: the net on the most pads. Its name, where it has one, is not always a ground's (the A1200 Rev 2B's is VIDEO)."""
    c = Counter(a[8] for p in board['parts'] for a in p[3] if a[8] >= 0)
    return c.most_common(1)[0][0] if c else None

def goes_round(pads, side):
    """Do pads 1..N run once round the part, anticlockwise seen from its own side, as pin numbers do on any package here?"""
    cx, cy = (sum(p[i] for p in pads) / len(pads) for i in (1, 2))
    a = [math.atan2(-(p[2] - cy), (p[1] - cx) * (-1 if side else 1)) for p in pads]
    turns = [(b - c) % (2 * math.pi) for c, b in zip(a, a[1:] + a[:1])]
    return all(0 < t < math.pi * 1.01 for t in turns) and abs(sum(turns) - 2 * math.pi) < 0.01

def named(nets, by, chip):
    """How many pins are on a signal with the pin's own name: 0 when any is on another pin's. For a hybrid or a socket,
    whose pins stand in rows of their own."""
    k = lambda n: re.sub(r'[^A-Z0-9]', '', n.rsplit('/', 1)[-1].upper()); mine = {k(p[0]): n for n, p in chip['pins'].items() if p[1] != 'supply' and p[0]}
    at = {k(nets[a[8]]): int(n) for n, a in by.items() if a[8] >= 0}
    same = [mine[x] == n for x, n in at.items() if x in mine]
    return len(same) if all(same) else 0

def prove(board, part, chip, gnd, power, caps):
    """None when the part is that chip by the board's own connections, else why not."""
    by = {}
    for a in part[3]:
        if by.setdefault(a[0], a)[8] != a[8]: return f'pin {a[0]} is on two nets'
    if not goes_round([by[str(n)] for n in sorted(chip['pins'])], part[2]) and named(board['nets'], by, chip) < 8: return 'its pads do not run round as pin numbers do'
    nets = board['nets']; low, high = [], []
    own = {by[str(n)][8] for n, p in chip['pins'].items() if p[1] == 'supply' and p[0] in ('A_Gnd', 'AGND')} - {-1}   # an analogue ground is a net of its own on many boards
    own = {x for x in own if not re.search(r'\+|VCC|VDD', nets[x])}
    for n, (name, d, _) in chip['pins'].items():
        if d != 'supply': continue
        net = by[str(n)][8]
        if net < 0: return f'pin {n} ({name}) has no known net'
        is_gnd = net == gnd or net in own or bool(GROUND.match(nets[net]))
        if re.match(r'_?[AD]?_?(GND|Gnd|VSS|V_\{SS)|HS-GND', name):
            if not is_gnd: return f'pin {n} ({name}) is on {nets[net]}, not on ground'
        elif name in ('V-', 'VEE', 'VS-'): low.append(net)
        else:
            if is_gnd: return f'pin {n} ({name}) is on ground'
            if net not in power and not any((net, g) in caps for g in own | {gnd}): return f'pin {n} ({name}) is on {nets[net]}, which is no supply'
            high.append(net)
    for n, (name, d, _) in chip['pins'].items():   # an output tied to ground is not that chip's output; a video DAC's unused sync current is, by its datasheet
        if d == 'out' and by[str(n)][8] == gnd and name != 'ISYNC': return f'pin {n} ({name or "output"}) is an output, but is on ground'
    if low:   # an op amp turned round has its two supplies swapped: it must be plain from the names which is which
        neg = lambda x: x == gnd or bool(GROUND.match(nets[x]) or re.search(r'(^|/)-|-\d+V|-V|VEE', nets[x]))
        if not all(neg(x) for x in low) or any(neg(x) for x in high): return 'which of its supplies is the negative one cannot be told from the names'
    return None

def roles(board, defs, match, power=(), called=None):
    """({ref: chip}, {ref: why not}) for a board as build/boards.json has it. power: its supply nets, by number.
    called: {ref: name} from part_names.yaml, for a part the data gives no value."""
    gnd = ground(board); disputed = {(d[0], d[1]) for d in board.get('disputed') or []}
    power = set(power) | {i for i, n in enumerate(board['nets']) if re.match(r'^(?:.*/)?(?:[+-]\d|\+[A-Z]|VCC|VDD|VD$|(?:\w+_)?TERMPWR$)', n, re.I)}
    caps = set()   # (net, ground): nets with a capacitor to that ground and at least three pads: what a chip's supply behind a bead looks like
    size = Counter(a[8] for p in board['parts'] for a in p[3])
    for p in board['parts']:
        ns = {a[8] for a in p[3]}
        if re.match(r'X?C\d', p[0]) and len(ns) == 2 and -1 not in ns: caps |= {(n, g) for n in ns for g in ns if n != g and size[n] >= 3}
    on, refused = {}, {}
    for p in board['parts']:
        if not re.match(r'(U|IC|XU|HY|P)\d', p[0]): continue
        k, pads = next(((k, q) for q, n in pins_of(p[3]) if (k := which(p[1] or (called or {}).get(p[0], ''), n, defs, match, (board.get('id'), p[0])))), (None, None))
        if not k: continue
        p = [*p[:3], pads, *p[4:]]; names = {a[0] for a in pads}
        if names != {str(n) for n in defs[k]['pins']}: refused[p[0]] = f'{k}: its pads are not 1 to {len(names)}'; continue
        bad = next((f'pin {n} is disputed' for n in sorted(names, key=int) if (p[0], n) in disputed and defs[k]['pins'][int(n)][1] == 'supply'), None) or prove(board, p, defs[k], gnd, power, caps)
        if bad: refused[p[0]] = f'{k}: {bad}'
        else: on[p[0]] = k
    return on, refused

def makes(chip):
    """{output pin: ([the pins its signal comes from], [the pins that switch it])}, where the chip's kind says it."""
    if 'makes' in chip: return {n: tuple(v) for n, v in chip['makes'].items()}
    pins = chip['pins']; at = {v[0]: n for n, v in pins.items()}; out = {}
    for n, (name, d, gate) in pins.items():
        if d not in OUT: continue
        mates = [k for k, v in pins.items() if v[2] == gate and k != n and v[1] == 'in']
        if (m := re.fullmatch(r'([AB])(\d)', name)) and 'CE' in at and 'A->B' in at: out[n] = ([at['BA'[m[1] == 'B'] + m[2]]], [at['A->B'], at['CE']])
        elif (m := re.fullmatch(r'O(\d)([ab])', name)): out[n] = ([at[f'I{m[1]}{m[2]}']], [at['OE' + m[2]]])
        elif (m := re.fullmatch(r'[OQ](\d)', name)) and f'D{m[1]}' in at and 'CEP' not in at: out[n] = ([at['D' + m[1]]], [k for k in mates if not re.fullmatch(r'D\d', pins[k][0])])
        elif (m := re.fullmatch(r'Z([a-d])', name)): out[n] = ([at['I0' + m[1]], at['I1' + m[1]]], [at['S'], at.get('E') or at['OE']])
        elif (m := re.fullmatch(r'A([RGB])', name)) and f'{m[1]}3' in at: out[n] = ([at[f'{m[1]}{i}'] for i in (3, 2, 1, 0)], [])
        elif (m := re.fullmatch(r'IO([RGB])', name)) and f'{m[1]}7' in at: out[n] = ([at[f'{m[1]}{i}'] for i in range(7, -1, -1)], [at['CLOCK'], at['_BLANK'], at['REF_WHITE']])
        elif name == 'ISYNC': out[n] = ([at['_SYNC']], [at['CLOCK']])
        elif (m := re.fullmatch(r'OUT([A-D])', name)) and 'VCC' in at: out[n] = ([k for k, v in pins.items() if re.fullmatch(rf'IN{m[1]}\d?', v[0])], [k for k, v in pins.items() if v[0] == 'RC' + m[1]])
        elif (m := re.fullmatch(r'([RT]\d)OUT', name)): out[n] = ([at[m[1] + 'IN']], [])
        elif d == 'both' and not name and len(pins) == 14: out[n] = ([k for k, v in pins.items() if v[2] == gate and v[1] == 'both' and k != n], mates)   # an analogue switch
        elif d != 'both' and sum(v[2] == gate and v[1] in OUT for v in pins.values()) <= 2 and len({v[2] for v in pins.values()}) > 2: out[n] = (mates, [])
    return out

def drivers(board, on, defs):
    """{net: ['U1.3', ...]}: the pins that always drive it. More than one is a fault in a definition, or in a match.
    A video DAC's ISYNC is a current that may be joined to IOG, so it does not count."""
    out = {}
    for p in board['parts']:
        c = defs[on[p[0]]]['pins'] if p[0] in on else {}
        for a in {a[0]: a for a in p[3]}.values():
            if a[8] >= 0 and c.get(int(a[0]) if a[0].isdigit() else -1, ['', ''])[1] == 'out' and c[int(a[0])][0] != 'ISYNC': out.setdefault(a[8], []).append(f'{p[0]}.{a[0]}')
    return out

def export(on, defs, src, refused=None):
    """For the viewer and the agent: the chips this board has, once each, and which part is which."""
    used = {k: defs[k] for k in sorted(set(on.values()))}
    return {'sources': {s: src[s]['cite'] for c in used.values() for s in c['src']}, 'on': dict(sorted(on.items())), **({'refused': dict(sorted(refused.items()))} if refused else {}),
            'kinds': {k: {'about': c['about'], 'src': c['src'], 'pins': {str(n): v[:2] for n, v in c['pins'].items()},
                          'makes': {str(n): [[str(x) for x in xs] for xs in v] for n, v in makes(c).items()}} for k, c in used.items()}}
