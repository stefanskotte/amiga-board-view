"""Resistor packs whose inside wiring the board's own source states: boards/<id>/packs.yaml.

The viewer follows a signal through a resistor pack only where this file says how the pack's pins pair up, and says why
not everywhere else. Each entry names packs, their wiring and where that comes from (`src`, required):

    - refs: [RP500, RP501]
      wiring: adjacent        # resistors between pins 1-2, 3-4, 5-6 ...
      src: 'symbol R_Pack05_SIP in the KiCad netlist: pins R1.1, R1.2 ...'

wiring:
  adjacent    an isolated pack whose resistors sit between pins 1-2, 3-4, ... (a SIP of separate resistors)
  opposite    an isolated pack whose resistors sit between pin i and pin N + 1 - i (a DIP or chip array)
  bussed      every resistor shares one common pin: nothing passes from one signal pin to another
  terminator  each pin goes to power and to ground through its own resistors: nothing passes either
  unfitted    not fitted on this design (do not populate): nothing passes

`source_wiring` reads the wiring again from the source files the boards are built from (KiCad netlists and symbols), so
tests/test_packs.py can check every entry it can read against the source."""
import glob, os, re, yaml

WIRING = ('adjacent', 'opposite', 'bussed', 'terminator', 'unfitted')
PASS = ('adjacent', 'opposite')

class PacksError(ValueError): pass

def pairs(wiring, n):
    """The pin pairs a passing wiring makes on a pack of n pins, as (a, b) with pin numbers as strings."""
    if wiring == 'adjacent': return [(str(i), str(i + 1)) for i in range(1, n, 2)]
    if wiring == 'opposite': return [(str(i), str(n + 1 - i)) for i in range(1, n // 2 + 1)]
    return []

def check(y, parts, file_order, where):
    """[[ref, wiring, src]] sorted by reference, or PacksError naming every problem. parts: {ref: [pin names]}."""
    if not isinstance(y, list): raise PacksError(f'{where}: expected a list of entries')
    bad, out, seen = [], {}, set()
    for i, e in enumerate(y):
        at = f'{where} entry {i + 1}'
        if not isinstance(e, dict) or set(e) - {'refs', 'wiring', 'src'}: bad.append(f'{at}: needs refs, wiring and src only'); continue
        refs, w, src = e.get('refs'), e.get('wiring'), e.get('src')
        if w not in WIRING: bad.append(f'{at}: wiring {w!r} is not one of {", ".join(WIRING)}')
        if not isinstance(src, str) or not src.strip(): bad.append(f'{at}: src is required (where the wiring comes from)')
        if not isinstance(refs, list) or not refs: bad.append(f'{at}: refs must be a list of references'); continue
        for r in refs:
            if r in seen: bad.append(f'{at}: {r} is listed twice'); continue
            seen.add(r)
            if r not in parts: bad.append(f'{at}: no part {r} on this board'); continue
            if w in PASS:
                pins, n = parts[r], len(parts[r])
                if file_order: bad.append(f'{at}: {r}: this board numbers pads in file order, so pin pairs cannot be told')
                elif n < 2 or n % 2 or sorted(pins, key=lambda p: (len(p), p)) != [str(k) for k in range(1, n + 1)]:
                    bad.append(f'{at}: {r}: {w} needs pins numbered 1 to an even N, it has {", ".join(pins)}')
            out[r] = [r, w, src.strip() if isinstance(src, str) else '']
    if bad: raise PacksError('\n  '.join(bad))
    key = lambda r: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', r)]
    return [out[r] for r in sorted(out, key=key)]

def load(root, bid, parts, file_order=False):
    """The board's packs.yaml, checked against its parts ({ref: [pin names]}); [] when it has none."""
    p = os.path.join(root, 'boards', bid, 'packs.yaml')
    if not os.path.exists(p): return []
    try:
        with open(p, encoding='utf8') as f: y = yaml.safe_load(f)
    except yaml.YAMLError as e: raise PacksError(f'boards/{bid}/packs.yaml: not valid YAML: {e}')
    return check(y, parts, file_order, f'boards/{bid}/packs.yaml')

# ---- reading the wiring again from the sources

def _by_names(pins):
    """pins: [(number, name)]. Names R1.1/R1.2 ... pair the pins; a pin named common makes the pack bussed. None: neither."""
    names = {n.lower() for _, n in pins}
    if 'common' in names: return 'bussed'
    g = {}
    for num, name in pins:
        m = re.fullmatch(r'R(\d+)\.([12])', name)
        if not m: return None
        g.setdefault(m.group(1), []).append(num)
    if len(pins) > 3 and [n for _, n in pins if n.endswith('.1')] == ['R1.1'] and len(g) == len(pins) - 1: return 'bussed'   # KiCad's _Split: one shared pin, then R1.2, R2.2 ...
    if any(len(v) != 2 for v in g.values()): return None
    return {frozenset(v) for v in g.values()}

def _by_place(pins):
    """pins: [(number, x, y)] of a symbol drawn with its resistors across: a pin on the left pairs with the pin on the right
    at the same height. None unless every pin pairs exactly once."""
    left = {round(y, 3): n for n, x, y in pins if x < 0}; right = {round(y, 3): n for n, x, y in pins if x > 0}
    if len(left) + len(right) != len(pins) or set(left) != set(right): return None
    return {frozenset((left[y], right[y])) for y in left}

def _kicad_xml(path):
    x = open(path, encoding='utf8').read()
    lib = {p: re.findall(r'<pin num="([^"]+)" name="([^"]+)"', body) for p, body in re.findall(r'<libpart lib="[^"]*" part="([^"]+)">(.*?)</libpart>', x, re.S)}
    out = {}
    for ref, body in re.findall(r'<comp ref="([^"]+)">(.*?)</comp>', x, re.S):
        part = re.search(r'<libsource lib="[^"]*" part="([^"]+)"', body)
        if part and part.group(1) in lib: out[ref] = (part.group(1), _by_names(lib[part.group(1)]))
    return out

def _kicad5(folder):
    libs = {}
    for f in glob.glob(os.path.join(folder, '*-cache.lib')) + glob.glob(os.path.join(folder, 'libs', '*.lib')):
        for name, body in re.findall(r'^DEF (\S+) .*?\n(.*?)^ENDDEF', open(f, encoding='utf8', errors='replace').read(), re.S | re.M):
            libs.setdefault(name, re.findall(r'^X (\S+) (\S+) ', body, re.M))
    out = {}
    for f in glob.glob(os.path.join(folder, '*.sch')):
        for lib, ref in re.findall(r'^L (\S+) (\S+)$', open(f, encoding='utf8', errors='replace').read(), re.M):
            pins = libs.get(lib.replace(':', '_')) or libs.get(lib.split(':')[-1])
            w = _by_names([(num, name) for name, num in pins]) if pins is not None else None
            if w == 'bussed' and 'terminated' in lib.lower(): w = 'terminator'   # two supplies: its common pin and its last
            if pins is not None: out[ref] = (lib, w)
    return out

def _kicad6(folder):
    out = {}
    for f in glob.glob(os.path.join(folder, '*.kicad_sch')):
        x = open(f, encoding='utf8').read()
        syms = {}
        for name, body in re.findall(r'\n\t\t\(symbol "([^"]+)"(.*?)\n\t\t\)', x, re.S):
            pins = [(num, float(px), float(py)) for px, py, num in re.findall(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) [-\d.]+\).*?\(number "([^"]+)"', body, re.S)]
            syms[name] = pins
        for lib, body in re.findall(r'\n\t\(symbol\n\t\t\(lib_id "([^"]+)"(.*?)\n\t\)', x, re.S):
            ref = re.search(r'\(property "Reference" "([^"]+)"', body).group(1)
            dnp = re.search(r'\(dnp (\w+)\)', body)
            if lib in syms and ref[:2] in ('RN', 'RP'):
                out[ref] = (lib, 'unfitted' if dnp and dnp.group(1) == 'yes' else _by_place(syms[lib]))
    return out

SOURCES = {   # board: how to read its packs' wiring from its source
    'a2000': lambda root: _kicad_xml(os.path.join(root, 'sources', 'rhaamo_a2000', 'amiga2000.xml')),
    'a500p': lambda root: _kicad5(os.path.join(root, 'sources', 'SukkoPera_Raemixx500')),
    'a3000-daughterboard': lambda root: _kicad5(os.path.join(root, 'sources', 'iansbremner_a3000db')),
    'a4092': lambda root: _kicad6(os.path.join(root, 'sources', 'a4091_a4092', 'Kicad', 'A4092')),
}

def source_wiring(root, bid):
    """{ref: (symbol, wiring)} read from the board's source, wiring a set of pin pairs, 'bussed', 'terminator', 'unfitted' or None (not
    told by the source); None when this board's source cannot be read here (or is not fetched)."""
    f = SOURCES.get(bid)
    try: return f(root) if f else None
    except FileNotFoundError: return None
