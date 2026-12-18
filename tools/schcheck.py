"""Measure the schematic reader (schread.read_pdf) on the answer-key boards: boards whose own design files name their
nets, against the AmigaWiki sheet of the same design. For each pin the sheet names (not '', which is unread), the name
is compared with the board's net, both through pinouts.norm (no sheet path, case or polarity spelling):
- GROUND is GND, and a name that differs from one of the board's power_nets only by underscores matches it, either
  way (+5VUSER and +5V_USER); GND_AUDIO stays apart from GND.
- 'NC' agrees with a pad on no net, or on a net that reaches no other pad.
- A net the board's tool named itself (Net-(R1-Pad2), N$123) has no name to compare. A sheet name S agrees with it
  only one to one: no board net is named S, every pin the sheet names on that board net reads S, and every board pin
  the sheet names S is on that net.
A pin the board does not have (a part the board leaves out, a pin numbered otherwise) is listed, never counted.

boards/<id>/sheet_check.yaml sorts mismatches by hand into two kinds, both left out of the rate:
- numbering: ['C505.1', ...]: a two- or three-terminal part the board numbers otherwise than the sheet. The same
  connection, only the drawings number it differently; checked here: the sheet's name must be on exactly one other
  pin of that part on the board.
- known: {'U5.3': why}: the board differs from the sheet. Each why names the sheet place (page N) and a source a
  reader can check (a URL, a file, a commit).
An entry that fails its check, or has no mismatch to explain, fails. rate = agree / (agree + mismatches in neither).

The rate is only what was seen on these pins: sheet_bar.json also carries, per schematic, the counts and the one-sided
95% Clopper-Pearson lower bound on the rate, for all pins, signal pins (not NC, ground or a power net) and pins of
parts with more than three pins, and how many two- and three-pin parts the board numbers like the sheet.

Usage: schcheck.py   (writes build/sch/check-<id>.txt and sheet_bar.json, committed: convert.py reads it)"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pinouts

BOARDS = ('a2000', 'a4000')   # the answer key: open design files with real pin numbers and net names
BAR = 0.995
AUTO = re.compile(r'^(?:Net-\(.*\)|N\$\d+)$')   # a net name the design tool made up
PAGE = re.compile(r'\bpage \d+\b')
SOURCE = re.compile(r'https?://\S+|\b[\w.-]+\.(?:kicad_pcb|kicad_sch|sch|brd|md|txt|yaml|pdf)\b|\bcommit [0-9a-f]{7,40}\b')

def pdf_path(sid):
    for d in (os.path.join(ROOT, 'sources', 'schematics'), os.path.join(ROOT, 'schematics')):
        p = os.path.join(d, sid + '.pdf')
        if os.path.exists(p): return p
    return None

def board_pins(b):
    """{ref: {pin: net name or None}} from a boards.json board; unnumbered pads (mounting holes) are left out."""
    nets = b['nets']
    return {p[0]: {pad[0]: nets[pad[8]] if pad[8] >= 0 else None for pad in p[3] if pad[0] != ''} for p in b['parts']}

def lower_bound(agree, n, level=0.95):
    """One-sided Clopper-Pearson lower bound on a rate seen as agree of n."""
    if agree <= 0 or n <= 0: return 0.0
    from scipy.stats import beta
    return float(beta.ppf(1 - level, agree, n - agree + 1))

def measure(board, sheet, known, numbering=()):
    """board: a boards.json board with its power_nets; sheet: read_pdf's {ref: {pin: [name, page, x, y]}};
    known: {'REF.PIN': why}, numbering: ['REF.PIN'] (see above). -> {'named', 'pins', 'agree', 'mismatch': [[ref,
    pin, sheet name, board net]], 'rate', 'absent': [[ref, pin, sheet name]] (pins the board does not have),
    'unnamed_agree': how many of agree are on a board net with a made-up name, 'numbering': the entries, checked,
    'groups': {'all' | 'signal' | 'multi_pin': {'named', 'agree', 'unsorted', 'lb95'}}, 'orientation': two- and
    three-pin parts with a pin read, {'same': all agree, 'renumbered': the rest each on another pin of the part,
    'other'}}. Raises ValueError on an entry that fails its check or has no mismatch to explain."""
    bad = [f'{k}: needs the sheet place (page N) and a source (a URL, a file or a commit)' for k, why in known.items()
           if not (PAGE.search(why) and SOURCE.search(why))]
    bad += [f'{k}: in both known and numbering' for k in numbering if k in known]
    pins = board_pins(board)
    power = {pinouts.norm(n).replace('_', '') for n in board.get('power_nets', [])}
    def key(net):
        n = pinouts.norm(net)
        if n in ('GND', 'GROUND'): return 'GND'
        return n.replace('_', '') if n.replace('_', '') in power and not n.startswith('_') else n
    pads = {}   # board net -> its pads
    for ref, ps in pins.items():
        for num, net in ps.items():
            if net is not None: pads.setdefault(net, []).append((ref, num))
    named = {key(n) for n in pads if not AUTO.match(n)}
    read = [(ref, num, v[0]) for ref, ps in sheet.items() for num, v in ps.items() if v[0]]
    absent = [[ref, num, s] for ref, num, s in read if num not in pins.get(ref, {})]
    read = [(ref, num, s) for ref, num, s in read if num in pins.get(ref, {})]
    on, names = {}, {}   # sheet name -> the board nets its pins are on; board net -> the sheet names its pins read
    for ref, num, s in read:
        if s == 'NC': continue
        on.setdefault(s, set()).add(pins[ref][num]); names.setdefault(pins[ref][num], set()).add(s)
    def agrees(s, net):
        if s == 'NC': return net is None or len(pads[net]) == 1
        if net is None: return False
        if not AUTO.match(net): return key(s) == key(net)
        return key(s) not in named and names[net] == {s} and on[s] == {net}
    def elsewhere(ref, num, s):
        """The sheet's name is on exactly one other pin of a two- or three-pin part, by name."""
        ps = pins[ref]
        return 2 <= len(ps) <= 3 and s != 'NC' and sum(1 for k, v in ps.items()
                                                       if k != num and v is not None and not AUTO.match(v) and key(v) == key(s)) == 1
    agree, unnamed, mismatch, ok = 0, 0, [], {}
    for ref, num, s in read:
        net = pins[ref][num]
        ok[ref, num] = agrees(s, net)
        if ok[ref, num]:
            agree += 1; unnamed += s != 'NC' and net is not None and bool(AUTO.match(net))
        else: mismatch.append([ref, num, s, net])
    keys = {f'{r}.{n}': (r, n, s) for r, n, s, _ in mismatch}
    bad += [f'{k}: no mismatch to explain' for k in list(known) + list(numbering) if k not in keys]
    bad += [f'{k}: the sheet\'s name is not on one other pin of this two- or three-pin part on the board'
            for k in numbering if k in keys and not elsewhere(*keys[k])]
    if bad: raise ValueError('sheet_check.yaml:\n  ' + '\n  '.join(bad))
    sorted_ = set(known) | set(numbering)
    groups = {g: {'named': 0, 'agree': 0, 'unsorted': 0} for g in ('all', 'signal', 'multi_pin')}
    for ref, num, s in read:
        gs = ['all'] + (['signal'] if s != 'NC' and key(s) != 'GND' and key(s) not in power else []) \
             + (['multi_pin'] if len(pins[ref]) > 3 else [])
        for g in gs:
            groups[g]['named'] += 1
            groups[g]['agree'] += ok[ref, num]
            groups[g]['unsorted'] += not ok[ref, num] and f'{ref}.{num}' not in sorted_
    for c in groups.values(): c['lb95'] = lower_bound(c['agree'], c['agree'] + c['unsorted'])
    orientation = {'same': 0, 'renumbered': 0, 'other': 0}
    parts = {}
    for ref, num, s in read:
        if 2 <= len(pins[ref]) <= 3: parts.setdefault(ref, []).append((num, s))
    for ref, rs in parts.items():
        if all(ok[ref, n] for n, _ in rs): orientation['same'] += 1
        elif all(ok[ref, n] or elsewhere(ref, n, s) for n, s in rs): orientation['renumbered'] += 1
        else: orientation['other'] += 1
    left = groups['all']['unsorted']
    return {'named': len(read), 'pins': sum(len(ps) for ps in pins.values()), 'agree': agree, 'mismatch': mismatch,
            'rate': agree / (agree + left) if agree + left else 0.0, 'absent': absent, 'unnamed_agree': unnamed,
            'numbering': list(numbering), 'groups': groups, 'orientation': orientation}

def run(write=True):
    """Measure each answer-key board -> {board id: (schematic set, measure result, sheet pins, known)}; with write,
    write build/sch/check-<id>.txt and sheet_bar.json."""
    import yaml, schread
    with open(os.path.join(ROOT, 'build', 'boards.json'), encoding='utf8') as f:
        boards = {b['id']: b for b in json.load(f) if b['id'] in BOARDS}
    out = {}
    for bid in BOARDS:
        with open(os.path.join(ROOT, 'boards', bid, 'board.yaml'), encoding='utf8') as f: m = yaml.safe_load(f)
        sid = m['schematic']['set']
        p = os.path.join(ROOT, 'boards', bid, 'sheet_check.yaml')
        y = {}
        if os.path.exists(p):
            with open(p, encoding='utf8') as f: y = yaml.safe_load(f) or {}
        known = y.get('known') or {}
        sheet = schread.read_pdf(pdf_path(sid), sid, os.path.join(ROOT, 'build', 'sch'))
        res = measure(dict(boards[bid], power_nets=m.get('power_nets', [])), sheet, known, y.get('numbering') or [])
        out[bid] = (sid, res, sheet, known)
        if write: _report(bid, sid, res, sheet, known)
    if write:
        with open(os.path.join(ROOT, 'sheet_bar.json'), 'w', encoding='utf8') as f:
            json.dump(bar(out), f, indent=1); f.write('\n')
    return out

def bar(out):
    """{set: rate, 'met': both rates at least BAR, 'evidence': {set: {'pins', 'rate', 'groups', 'orientation'},
    'pooled': {group: counts and lb95 over both}}}. met says no remaining error was seen on the pins read; the lower
    bounds say how far that sample can vouch for the rate."""
    b = {sid: round(res['rate'], 4) for sid, res, _, _ in out.values()}
    b['met'] = all(res['rate'] >= BAR for _, res, _, _ in out.values())
    ev = {}
    for sid, res, _, _ in out.values():
        ev[sid] = {'pins': res['pins'], 'rate': round(res['rate'], 4),
                   'groups': {g: dict(c, lb95=round(c['lb95'], 4)) for g, c in res['groups'].items()},
                   'orientation': res['orientation'], 'numbering': len(res['numbering'])}
    pooled = {}
    for g in ('all', 'signal', 'multi_pin'):
        c = {k: sum(res['groups'][g][k] for _, res, _, _ in out.values()) for k in ('named', 'agree', 'unsorted')}
        pooled[g] = dict(c, lb95=round(lower_bound(c['agree'], c['agree'] + c['unsorted']), 4))
    ev['pooled'] = pooled
    b['evidence'] = ev
    return b

def _report(bid, sid, res, sheet, known):
    def at(ref, num):
        _, p, x, y = sheet[ref][num]
        return f'page {p + 1} at ({x:.0f}, {y:.0f})'
    num = set(res['numbering'])
    left = [m for m in res['mismatch'] if f'{m[0]}.{m[1]}' not in known and f'{m[0]}.{m[1]}' not in num]
    lines = [f'{bid} against {sid}', f"board pins {res['pins']}, named by the sheet {res['named']} "
             f"(coverage {res['named'] / res['pins']:.1%}), agree {res['agree']} ({res['unnamed_agree']} on nets the board leaves unnamed), "
             f"mismatches {len(res['mismatch'])} ({len(num)} numbering, {len(res['mismatch']) - len(num) - len(left)} board "
             f"differences, {len(left)} unsorted), rate {res['rate']:.4f}"]
    for g, c in res['groups'].items():
        lines.append(f"  {g}: named {c['named']}, agree {c['agree']}, unsorted {c['unsorted']}, "
                     f"one-sided 95% lower bound {c['lb95']:.4f}")
    o = res['orientation']
    lines += [f"  two- and three-pin parts read: {o['same']} numbered like the sheet, {o['renumbered']} numbered "
              f"otherwise, {o['other']} neither", '', 'Unsorted mismatches (ref.pin: sheet name / board net, sheet place):']
    lines += [f'  {r}.{n}: {s} / {b}, {at(r, n)}' for r, n, s, b in left] or ['  none']
    lines += ['', 'Numbered otherwise (sheet_check.yaml numbering: the name is on another pin of the part):']
    lines += [f'  {r}.{n}: {s} / {b}, {at(r, n)}' for r, n, s, b in res['mismatch'] if f'{r}.{n}' in num] or ['  none']
    lines += ['', 'Board differences (sheet_check.yaml known):']
    lines += [f'  {r}.{n}: {s} / {b}: {known[f"{r}.{n}"]}' for r, n, s, b in res['mismatch'] if f'{r}.{n}' in known] or ['  none']
    lines += ['', 'Named on the sheet, not on the board (not counted):']
    lines += [f'  {r}.{n}: {s}, {at(r, n)}' for r, n, s in res['absent']] or ['  none']
    os.makedirs(os.path.join(ROOT, 'build', 'sch'), exist_ok=True)
    with open(os.path.join(ROOT, 'build', 'sch', f'check-{bid}.txt'), 'w', encoding='utf8') as f: f.write('\n'.join(lines) + '\n')

if __name__ == '__main__':
    for bid, (sid, res, _, known) in run().items():
        left = res['groups']['all']['unsorted']
        print(f"{bid} ({sid}): {res['agree']} agree of {res['named']} named ({res['pins']} board pins), "
              f"{len(res['mismatch'])} mismatches, {left} unsorted, rate {res['rate']:.4f}")
