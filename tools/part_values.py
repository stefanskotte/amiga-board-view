"""Part values this project adds to boards whose source data gives none (Chris's boards), from boards/<id>/values.yaml,
and resistor and capacitor values from boards/<id>/passives.yaml, which tools/sheet_passives.py makes.

Two more kinds of entry (24 December 2026, for chips the reader cannot settle):

      U21: {value: 74LS245, from: sheet, label: [3, 74LS245], pages: [3], pins: {11: D_15, 9: DRD_15, 19: U22.19}}
      U99: {value: 74LS244, from: issues, issue: 118, how: printed on the chip}

- `pins`: what a person read at the pins on those sheets, a signal name or another part's pin (R221.1), for sheets the
  reader cannot follow (numbered bus lines, unnamed nets). The build compares each with the board, as strictly.
- `issues` (`issues: {issues: true, cite: ...}`): a part number suggested in a "Part number:" issue (tools/import_names.py).
  Where chips/ has that chip's pins, its supplies and pin order must fit the board; else the text says it is not checked.

The file names its sources, then one entry per part:

    sources:
      sheet: {set: A1200_R2, cite: 'Commodore schematic A1200 Rev 2 (AmigaWiki)'}
      a4000: {board: a4000, cite: 'A4000 Rev B parts list (Acill replica), as on the A4000 Rev B board here'}
    values:
      U2: {value: 8374 Alice (AA Agnus), from: sheet, row: [2, 'U2 8374 Alice (AA Agnus)'], pages: [3], package: a1200-clone U2}
      U20: {value: BUDGIE, from: sheet, label: [4, BUDGIE], pages: [4], package: a1200-clone U20, note: '...'}
      U211: {value: 'IC, CSG, 8374, ALICE', from: a4000}

A value is added only where every check holds, else the build stops with the file and the reason:
- its source names that reference on the same machine: the board's own schematic set (a Key Components `row`, read
  again from that page, or a `label` printed within 150 pt of the part's reference on its sheet; the value may only use
  words the cited row or label has), or another board's part of the same reference, whose value is taken unchanged;
- the package agrees: the same number of leads, mount (surface or through-hole) and pitch as `package` (a part on
  another board, "<board> <ref>"; for a board source the same part by default). Without a `package`, chips/ must have the
  chip: as many pins, its supplies on supplies, its ground on ground, its numbers running round the part (chips.prove);
- the connections agree: the part's pins are compared with the schematic's names on `pages` (PDF page numbers) or with
  the other board's part, pin by pin, by name, or where a tool named the net, by the other pins the net reaches. Any pin
  that differs stops it. Enough must agree: two signal pins (not power or ground), or every pin of the part, or for a
  part of four pins or fewer at least two and all but one (an oscillator can has one signal pin and one not connected).
Pages are PDF page numbers, as the viewer's sheet numbers and the src texts count them. See HANDOFF.md."""
import json, math, os, re
from collections import Counter
import yaml

class PartValuesError(ValueError):
    pass

class SheetMissing(Exception):
    pass

GENERATED = re.compile(r'^(N\$|Net-\(|unconnected-)')   # as net_names.GENERATED and the viewer's generated()

def key(name):
    """One signal however a source writes it: the sheet path dropped, the active-low marks (~X, _X, -X, X*) one, case and
    the separators inside a name (D-4, DRD_29, R~W) ignored, GND and GROUND one."""
    n = name.rsplit('/', 1)[-1].strip()
    low = n[:1] in ('~', '_', '-') or n.endswith('*')
    body = re.sub(r'[^A-Z0-9+]', '', n.lstrip('~_-').rstrip('*').upper())
    if body == 'GROUND': body = 'GND'
    return ('_' if low else '') + body

def _num(p):
    return (0, int(p)) if p.isdigit() else (1, p)

def leads(part):
    """(leads, mount, pitch in mm) of a part's pads: round marks of another size numbered after the leads (a PLCC's
    locating marks in Chris's data) are left out; pitch is the most common distance from a lead to its nearest one."""
    ps = sorted(part[3], key=lambda x: _num(x[0]))
    size = lambda x: tuple(sorted((x[3], x[4])))
    common = Counter(size(x) for x in ps).most_common(1)[0][0]
    while len(ps) > 1 and ps[-1][6] == 1 and size(ps[-1]) != common: ps = ps[:-1]
    mount = 'through-hole' if sum(x[7] == 2 for x in ps) * 2 > len(ps) else 'surface'
    if len(ps) < 2: return (len(ps), mount, 0.0)
    near = [round(min(math.hypot(a[1] - b[1], a[2] - b[2]) for b in ps if b is not a)) for a in ps]
    return (len(ps), mount, Counter(near).most_common(1)[0][0] / 100)

def _members(b):
    M = {}
    for p in b['parts']:
        for x in p[3]:
            if x[8] >= 0: M.setdefault(x[8], set()).add((p[0], x[0]))
    return M

def _result(agree, signal, conflict): return {'agree': agree, 'signal': signal, 'conflict': conflict, 'compared': agree + len(conflict)}

def compare_board(t, tref, s, sref, power):
    """The part's pins against the same part on another board: a pin agrees when its net has the same name there, or,
    where a name differs or a tool made it, when the two nets reach at least one other pin in common; it differs when
    both reach other pins and none in common (or both are design names that differ and nothing else tells). A pin with
    no known net on either side, or a tool-named net reaching nothing else, is not counted."""
    P = lambda b, r: next(p for p in b['parts'] if p[0] == r)
    mt, ms = _members(t), _members(s); other = {x[0]: x for x in P(s, sref)[3]}
    pw = {key(n) for n in power}; agree = signal = 0; bad = []
    for x in P(t, tref)[3]:
        y = other.get(x[0])
        if not y or x[8] < 0 or y[8] < 0: continue
        a, c = t['nets'][x[8]], s['nets'][y[8]]
        named = not GENERATED.match(a) and not GENERATED.match(c)
        ma, mc = mt[x[8]] - {(tref, x[0])}, ms[y[8]] - {(sref, y[0])}
        if (named and key(a) == key(c)) or (ma & mc):
            agree += 1; signal += key(a) not in pw and key(c) not in pw
        elif (ma and mc) or named: bad.append([x[0], a, c])
    return _result(agree, signal, bad)

def compare_sheet(t, ref, sheet, pages, power, alias):
    """The part's pins against the names its schematic reads at them (schread.read_pdf), on the given pages only (0-based;
    another page can hold another part with the same reference). Only design names on both sides count: a pin with no
    known net, a tool-named net or a pin the sheet leaves unnamed is not compared. `alias` maps a board net name to the
    name it is compared as (the A1200 Rev 2B's ground net is VIDEO, from its pinouts.yaml)."""
    part = next(p for p in t['parts'] if p[0] == ref); read = sheet.get(ref, {})
    pw = {key(n) for n in power}; agree = signal = 0; bad = []
    for x in part[3]:
        r = read.get(x[0])
        if not r or not r[0] or r[1] not in pages or x[8] < 0: continue
        n = t['nets'][x[8]]
        if GENERATED.match(n): continue
        if key(alias.get(n, n)) == key(r[0]): agree += 1; signal += key(r[0]) not in pw
        else: bad.append([x[0], n, r[0]])
    return _result(agree, signal, bad)

PIN = re.compile(r'^([A-Z]+\d+[A-Z]?)\.(\w+)$')
def compare_read(t, ref, pins, power):
    """The part's pins against what a person read on the sheet: {pin: signal name, or "REF.pin" it is drawn joined to}. Every
    pin read must be on a known net here; one that is not, or is on another, is a conflict."""
    mine = {x[0]: x[8] for x in next(p for p in t['parts'] if p[0] == ref)[3]}; M = _members(t)
    pw = {key(n) for n in power}; agree = signal = 0; bad = []
    for pin, said in pins.items():
        pin, said = str(pin), str(said); n = mine.get(pin, -1); name = t['nets'][n] if n >= 0 else 'no known net'; m = PIN.match(said)
        if n >= 0 and ((m[1], m[2]) in M[n] if m else key(name) == key(said)): agree += 1; signal += key(name) not in pw
        else: bad.append([pin, name, said])
    return _result(agree, signal, bad)

def _lines(page, first):
    for w in page['words']:
        if w[0] != first: continue
        yc = (w[2] + w[4]) / 2
        yield [v[0] for v in sorted((v for v in page['words'] if abs((v[2] + v[4]) / 2 - yc) < 2.5 and v[1] >= w[1]), key=lambda v: v[1])]

def row_on_page(page, row):
    """Is `row` (words separated by spaces) printed as one line on the page, left to right, word after word?"""
    t = row.split()
    return any(line[:len(t)] == t for line in _lines(page, t[0]))

REF = re.compile(r'^[A-Z]{1,3}\d+[A-Z]?$')
def label_near(page, ref, text, dist=150, nearest=True):
    """Is the word `text` printed within `dist` pt of the part's reference as its symbol shows it (8.5 pt or taller; the Key Components table prints 7.5),
    with no other such reference nearer to it (nearest=False: a person read which part it is by, so only the distance counts, and a transistor's smaller reference will do)? A page of gates (four 74F32s and three 7407s) puts each label by its own."""
    c = lambda w: ((w[1] + w[3]) / 2, (w[2] + w[4]) / 2)
    refs = [w for w in page["words"] if REF.match(w[0]) and (w[4] - w[2] >= 8.5 or not nearest)]
    for w in page['words']:
        if w[0] != text or not refs: continue
        near = min((x for x in refs if nearest or x[0] == ref), key=lambda r: math.dist(c(r), c(w)), default=None)
        if near is None: return False
        if near[0] == ref and math.dist(c(near), c(w)) <= dist: return True
    return False

def _words(s): return {w.strip(',()').upper() for w in s.split()} - {''}

FIELDS = {'value', 'from', 'row', 'label', 'pages', 'package', 'note', 'pins', 'issue', 'how'}
ISSUES = {'issues': True, 'cite': 'a part number suggested on GitHub'}

def _natural(r): return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', r)]

def _pkg(l): return f'{l[0]} pins, {l[1]}, {l[2]:g} mm'

def fits(board, man, vals):
    """(ref -> the chip of chips/ it is by the board's own connections, ref -> why it is not that chip), with the values given."""
    import chips
    defs, match, _ = chips.load(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    names = {r: str(e.get('value') or '') for r, e in vals.items() if isinstance(e, dict)}
    b = {**board, 'parts': [[p[0], names.get(p[0]) or p[1], *p[2:]] for p in board['parts']]}
    supply = {key(n) for n in man.get('power_nets') or []}
    return chips.roles(b, defs, match, {i for i, n in enumerate(board['nets']) if key(n) in supply})

def check(y, board, man, boards, sheet, words, rel, alias=None):
    """[(ref, value, src, evidence)] for a values.yaml, or PartValuesError naming the file and the reason."""
    def fail(msg): raise PartValuesError(f'{rel}: {msg}')
    if not isinstance(y, dict) or set(y) - {'sources', 'values'}: fail('must map "sources" and "values"')
    srcs, vals = y.get('sources') or {}, y.get('values') or {}
    own = (man.get('schematic') or {}).get('set')
    for n, s in srcs.items():
        if not isinstance(s, dict) or not str(s.get('cite') or '').strip(): fail(f'source "{n}" has no cite')
        if s.get('issues') is True and set(s) == {'issues', 'cite'}: continue
        if ('set' in s) == ('board' in s): fail(f'source "{n}" needs a schematic set or a board')
        if 'set' in s and s['set'] != own: fail(f"source \"{n}\": {s['set']} is not this board's schematic ({own})")
        if 'board' in s and s['board'] not in boards: fail(f"source \"{n}\": no board {s['board']}")
    parts = {p[0]: p for p in board['parts']}
    power = set(man.get('power_nets') or []) | {'GND', 'GROUND'}
    out = []; fit = None
    for ref, e in vals.items():
        def bad(msg): fail(f'{ref}: {msg}')
        if ref not in parts: bad(f'{ref} is not a part of this board')
        if not isinstance(e, dict): bad('must be a mapping')
        if set(e) - FIELDS: bad(f'unknown field(s) {", ".join(sorted(set(e) - FIELDS))}')
        if parts[ref][1]: bad(f'already has a value in the source data ("{parts[ref][1]}")')
        val = e.get('value')
        if not isinstance(val, str) or not val.strip(): bad('has no value')
        if e.get('from') not in srcs: bad(f'unknown source "{e.get("from")}"')
        s = srcs[e['from']]
        if 'issues' in s:
            if set(e) - {'value', 'from', 'issue', 'how', 'note'}: bad('a suggestion takes only issue, how and note')
            if not isinstance(e.get('issue'), int) or e['issue'] < 1: bad('needs the number of the issue it was suggested in')
            if not re.match(r'(U|IC|Q|XU)\d', ref, re.I): bad('only a chip or transistor takes a suggested part number')
            fit = fit or fits(board, man, vals)
            if ref in fit[1]: bad(f'does not fit the connections here as {fit[1][ref]}')
            ev = ('It fits the connections here: its supplies, its ground and the order of its pins.' if ref in fit[0] else
                  'Not checked against the connections: the pins of this chip are not in this project.') + (f" {e['note']}" if e.get('note') else '')
            out.append((ref, val, f"{s['cite']}, issue #{e['issue']}" + (f" ({e['how']})" if e.get('how') else ''), ev)); continue
        if {'issue', 'how'} & set(e): bad('issue and how belong to a suggestion')
        if 'set' in s:
            if not e.get('pages'): bad('needs pages: the sheets whose pin names it is compared with')
            if not e.get('package'):
                fit = fit or fits(board, man, vals)
                if ref in fit[1]: bad(f'does not fit the connections here as {fit[1][ref]}')
                if ref not in fit[0]: bad('needs a package: a part on another board to compare the pads with, as "<board> <ref>"')
            if not e.get('row') and not e.get('label'): bad('needs a row or a label to take the value from')
            cited, said = set(), []
            if e.get('row'):
                pg, text = e['row']
                if not row_on_page(words[pg - 1], text): bad(f'row "{text}" not found on page {pg}')
                cited |= _words(text) - {ref.upper()}; said.append(f'{s["cite"]}, page {pg}: "{text}"')
            if e.get('label'):
                pg, text = e['label']
                if not label_near(words[pg - 1], ref, text, nearest=not e.get('pins')): bad(f'label "{text}" not found near {ref} on page {pg}')
                cited |= _words(text); said.append(f'{s["cite"]}, page {pg}: {ref} drawn as {text}')
            if not _words(val) <= cited: bad(f'value "{val}" is not in the words it cites')
            pages = [int(p) for p in e['pages']]
            res = compare_read(board, ref, e['pins'], power) if e.get('pins') else compare_sheet(board, ref, sheet, {p - 1 for p in pages}, power, alias or {})
            what, other = f'the schematic, page{"s" if len(pages) > 1 else ""} {", ".join(map(str, pages))}' + (', read by eye' if e.get('pins') else ''), 'sheet'
            pkg = e.get('package')
        else:
            if {'row', 'label', 'pages', 'pins'} & set(e): bad('a board source takes no row, label, pages or pins')
            sb = boards[s['board']]; sp = {p[0]: p for p in sb['parts']}
            if ref not in sp: bad(f"{s['board']} has no {ref}")
            if sp[ref][1] != val: bad(f"{s['board']} {ref} is \"{sp[ref][1]}\", not \"{val}\"")
            said = [f"{s['cite']}: {s['board']} {ref}"]
            res, what, other = compare_board(board, ref, sb, ref, power), f"{s['board']} {ref}", s['board']
            pkg = e.get('package') or f"{s['board']} {ref}"
        mine = leads(parts[ref])
        if pkg:
            pb, _, pr = str(pkg).partition(' ')
            q = next((p for p in boards.get(pb, {}).get('parts', []) if p[0] == pr), None)
            if not q: bad(f'package: {pkg} is not a part on a board here')
            if not q[1]: bad(f'package: {pkg} has no value, so it cannot show the part is of the same kind')
            theirs = leads(q)
            slack = 1.0 if mine[0] <= 3 else 0.05   # two or three pads: footprints of one package differ in spacing (MELF 5.3 or 6.25 mm)
            if mine[:2] != theirs[:2] or abs(mine[2] - theirs[2]) > slack: bad(f'package differs: this part has {_pkg(mine)}; {pkg} has {_pkg(theirs)}')
        if res['conflict']:
            bad(f"{len(res['conflict'])} pin(s) differ from {what}: " + '; '.join(f'pin {p}: board {a}, {other} {c}' for p, a, c in res['conflict']))
        n, a = mine[0], res['agree']
        if not (res['signal'] >= 2 or a == n >= 2 or (n <= 4 and a >= 2 and a >= n - 1)):
            bad(f"too few pins to compare: {a} agree ({res['signal']} on signals) with {what}; it needs two signal pins, "
                'every pin, or for a part of four pins or fewer at least two and all but one')
        ev = (f"Checked against {what}: {res['agree']} of {res['compared']} pins compared agree ({res['signal']} of them signals), none differ. "
              + (f"Package as {pkg}: {_pkg(mine)}." if pkg else f"Its supplies, its ground and the order of its {mine[0]} pins fit that chip."))
        src = '; '.join(said) + (f". {e['note']}" if e.get('note') else '')
        out.append((ref, val, src, ev))
    return sorted(out, key=lambda o: _natural(o[0]))

def load(root, bid):
    """The board's values.yaml as YAML, or None when it has none."""
    p = os.path.join(root, 'boards', bid, 'values.yaml')
    if not os.path.exists(p): return None
    try:
        with open(p, encoding='utf8') as f: return yaml.safe_load(f)
    except yaml.YAMLError as e: raise PartValuesError(f'boards/{bid}/values.yaml: not valid YAML: {e}')

def sheet_words(root, sid, pdf):
    """The schematic's word index (pdftotext -bbox), from build/sch as tools/schematics.py caches it."""
    import hashlib, schematics
    sha = hashlib.sha256(open(pdf, 'rb').read()).hexdigest()
    c = os.path.join(root, 'build', 'sch', f'{sid}-{sha[:12]}.json')
    if not os.path.exists(c):
        os.makedirs(os.path.dirname(c), exist_ok=True)
        with open(c + '.part', 'w', encoding='utf8') as f: json.dump(schematics.parse_words(schematics._words(pdf)), f, separators=(',', ':'))
        os.replace(c + '.part', c)
    return json.load(open(c, encoding='utf8'))

def amount(text):
    """A value in ohms or farads from how a sheet or a parts list writes it (4.7K, 47Ohm, .22uF, 330n, 1000u), or None."""
    t = text.replace('µ', 'u').replace('Ω', 'Ohm')
    m = re.fullmatch(r'(\d+)([KMR])(\d+)', t.strip(), re.I)
    if m: t = f'{m[1]}.{m[3]}{m[2]}'   # 4K7
    m = re.search(r'(?<![\w.])(\d*\.?\d+) ?([unp])F?(?![A-Za-z])', t, re.I)
    if m: return float(m[1]) * {'u': 1e-6, 'n': 1e-9, 'p': 1e-12}[m[2].lower()]
    m = re.search(r'(?<![\w.])(\d*\.?\d+) ?([KM]?) ?Ohm', t, re.I) or re.fullmatch(r'(\d*\.?\d+)([KMR]?)', t.strip(), re.I)
    return float(m[1]) * {'K': 1e3, 'M': 1e6}.get(m[2].upper(), 1) if m else None

def same(a, b):
    a, b = amount(a), amount(b)
    return a is not None and b is not None and abs(a - b) <= 0.01 * max(a, b)

def load_passives(root, bid):
    """{ref: [value, page or board id, a second board with the same value]} from the board's passives.yaml (made by tools/sheet_passives.py), {} without one."""
    p = os.path.join(root, 'boards', bid, 'passives.yaml')
    if not os.path.exists(p): return {}
    with open(p, encoding='utf8') as f: return yaml.safe_load(f) or {}

def passives(y, board, man, boards, words, cites):
    """[(ref, value, src, evidence)] for a passives.yaml: each part must be on the board with no value of its own, and both
    its reference and its value printed on the page named (or be that part's value on the board named)."""
    parts = {p[0]: p for p in board['parts']}; out = []
    for ref, (val, at, *also) in y.items():
        def bad(msg): raise PartValuesError(f"boards/{man['id']}/passives.yaml: {ref}: {msg}")
        if ref not in parts: bad('is not a part of this board')
        if parts[ref][1]: bad(f'already has a value in the source data ("{parts[ref][1]}")')
        if isinstance(at, int):
            on = {w[0] for w in words[at - 1]['words']} if 0 < at <= len(words) else set()
            if ref not in on or val.removesuffix(' ohm') not in on: bad(f'{ref} and {val} are not both on page {at}')
            src = f"{cites['sheet']}, page {at}: {ref} drawn as {val}"
            ev = 'Checked against the schematic: both ends of the part drawn there connect as on this board.'
            for o in also:   # the sheets are of another revision: a second source has the same value
                if not same(val, next((p[1] for p in boards.get(o, {}).get('parts', []) if p[0] == ref), '')): bad(f'{o} has another value')
                ev += f' {cites[o]} has the same value.'
        else:
            if val != next((p[1] for p in boards.get(at, {}).get('parts', []) if p[0] == ref), None): bad(f'{at} has another value')
            src, ev = f'{cites[at]}: {at} {ref}', f'Checked against {at} {ref}: both pins connect to the same.'
        out.append((ref, val, src, ev))
    return out

def for_board(root, man, boards):
    """[(ref, value, src, evidence)] for a board, checked: values.yaml and passives.yaml; [] with neither. SheetMissing when
    a schematic they cite is not downloaded (tools/fetch_schematics.py)."""
    bid = man['id']; y = load(root, bid)
    if y is None: return []
    sheet, words, alias = {}, [], {}
    if any('set' in s for s in (y.get('sources') or {}).values() if isinstance(s, dict)):
        sid = man['schematic']['set']; pdf = os.path.join(root, 'sources', 'schematics', sid + '.pdf')
        if not os.path.exists(pdf): raise SheetMissing(f'{sid}.pdf is not here: run tools/fetch_schematics.py')
        import schread, pinouts
        sheet, words = schread.read_pdf(pdf, sid, os.path.join(root, 'build', 'sch')), sheet_words(root, sid, pdf)
        alias = {k: v['is'] for k, v in ((pinouts.load_board(root, bid) or {}).get('aliases') or {}).items()}
    got = check(y, boards[bid], man, boards, sheet, words, f'boards/{bid}/values.yaml', alias)
    more = load_passives(root, bid); twice = {g[0] for g in got} & set(more)
    if twice: raise PartValuesError(f"boards/{bid}: {', '.join(sorted(twice))} in both values.yaml and passives.yaml")
    if more and not words:
        pdf = os.path.join(root, 'sources', 'schematics', man['schematic']['set'] + '.pdf')
        if not os.path.exists(pdf): raise SheetMissing(f"{man['schematic']['set']}.pdf is not here: run tools/fetch_schematics.py")
        words = sheet_words(root, man['schematic']['set'], pdf)
    cites = passive_cites(root, man, y) if more else {}
    return sorted(got + passives(more, boards[bid], man, boards, words, cites), key=lambda o: _natural(o[0]))

def passive_cites(root, man, y):
    """How the sources of a passives.yaml are named: 'sheet' for the schematic, else a board's id. As in values.yaml where it
    names them."""
    s = (y or {}).get('sources') or {}; own = man['schematic']['set']
    import manifest
    out = {v['board']: v['cite'] for v in s.values() if 'board' in v}
    out['sheet'] = next((v['cite'] for v in s.values() if v.get('set') == own),
                        next((f"Commodore schematic {x['title']} (AmigaWiki)" for x in manifest.load_sets(root, include_private=True) if x['id'] == own), own))
    return out

def cited(root, man):
    """The sources the added values of a board come from, for the board list."""
    y = load(root, man['id']) or {}; more = load_passives(root, man['id'])
    out = [s['cite'] for s in (y.get('sources') or {}).values()]
    if more:
        c = passive_cites(root, man, y)
        for k in dict.fromkeys('sheet' if isinstance(at, int) else at for v in more.values() for at in v[1:]):
            if c[k] not in out: out.append(c[k])
    return out
