"""Human names for nets a tool named (Net-(D572-1), N$123), from boards/<id>/net_names.yaml.

Each entry maps a net's original name, as the board data has it, to a display name and where that name comes from:

    Net-(D572-1): {name: _ACK (U7 - D572), src: 'schematic A600 Rev 2, page 3'}

The original name stays the key everywhere (links, notes, pinouts, the golden data); the display name is only shown
beside it. A display name never joins nets: a signal split into two or more nets by a series part keeps one name per
net, each "[signal] ([from] - [to])" with the parts that bound that net (A600: "_ACK (U7 - D572)" on the CIA side,
"_ACK (D572 - CN7)" on the port side). The form itself marks the split: there is no separate flag. See HANDOFF.md."""
import os, re
import yaml
import pinouts

class NetNamesError(ValueError):
    pass

GENERATED = re.compile(r'^(N\$|Net-\(|unconnected-)')
def generated(name):
    """Names a tool made up rather than a signal name from the design: the same rule as generated() in web/src/panel.ts."""
    return bool(GENERATED.match(name))

def key(name):
    """Strictly the same signal, as sameName in web/src/panel.ts compares them: pinouts.norm (sheet path and case aside,
    ~X, _X and X* one polarity), and GND and GROUND the only alias."""
    k = pinouts.norm(name)
    return 'GND' if k == 'GROUND' else k

ENDS = re.compile(r'^(.*\S) \((\S+) - (\S+)\)$')   # '_ACK (U7 - D572)': a split signal, with the parts bounding this net
def base(name):
    """The signal part of a display name: '_ACK (U7 - D572)' -> '_ACK'."""
    m = ENDS.match(name.strip())
    return m.group(1) if m else name.strip()

# Where a name may come from: a schematic sheet, a datasheet, the board's own layout file (tools/layout_names.py), a
# measurement, a check by someone named by role only, or a naming issue on GitHub (tools/import_names.py: "issue #12
# (schematic)"), never a person's name or handle.
SRC = ('schematic', 'datasheet', 'layout', 'measured', 'checked by ', 'issue #')
FIELDS = {'name', 'src'}

def path(root, bid, suggested=False):
    return os.path.join(root, 'boards', bid, 'net_names.suggested.yaml' if suggested else 'net_names.yaml')

def check(entries, nets, rel, on=None):
    """entries: the parsed yaml (None or a mapping); on: {net index: references of the parts on it}, to check that the
    parts a split name gives as its ends are on that net. Returns {net index: (name, src)}; anything wrong raises
    NetNamesError naming the file."""
    def fail(msg): raise NetNamesError(f'{rel}: {msg}')
    if entries is None: return {}
    if not isinstance(entries, dict): fail('must map a net\'s original name to {name, src}')
    idx = {n: i for i, n in enumerate(nets)}; out = {}; by = {}
    for net, e in entries.items():
        if not isinstance(net, str) or net not in idx: fail(f'unknown net "{net}": not on this board')
        if not generated(net): fail(f'"{net}" is already a design name; only nets a tool named (Net-(...), N$...) take a display name')
        if not isinstance(e, dict): fail(f'"{net}" must be {{name, src}}')
        extra = set(e) - FIELDS
        if extra: fail(f'"{net}" has unknown field(s) {", ".join(sorted(map(str, extra)))} (allowed: name, src)')
        name, src = e.get('name'), e.get('src')
        if not isinstance(name, str) or not name.strip(): fail(f'"{net}" has no name')
        if generated(name): fail(f'"{net}": "{name}" is a tool-made name, not a signal name')
        check_src(src, f'"{net}"', fail)
        m = ENDS.match(name.strip())
        if m and on is not None:
            off = [r for r in m.group(2, 3) if r not in on.get(idx[net], ())]
            if off: fail(f'"{net}": "{name}" gives {" and ".join(off)} as an end, but {"it is" if len(off) == 1 else "they are"} not on this net')
        out[idx[net]] = (name.strip(), src.strip())
        by.setdefault(key(base(name)), []).append((net, name.strip(), True))
    for i, n in enumerate(nets):   # a design-named net with the same signal name: the display name would claim a connection
        if not generated(n) and key(n) in by: by[key(n)].append((n, n, None))
    for k, group in sorted(by.items()):
        if len(group) < 2: continue
        named = [g for g in group if g[2] is not None]
        for net, name, _ in named:
            if not ENDS.match(name):
                others = ', '.join(f'"{g[0]}"' for g in group if g[0] != net)
                fail(f'"{net}": "{name}" names the same signal as {others}. They stay separate nets: name each '
                     '"[signal] ([from] - [to])" with the parts that bound it, e.g. "_ACK (U7 - D572)" and "_ACK (D572 - CN7)"')
        full = [name.lower() for _, name, _ in group]
        if len(set(full)) < len(full): fail(f'the display name "{group[0][1]}" is used twice; each net of a split signal needs its own ([from] - [to])')
    return out

def nets_parts(parts):
    """{net index: {references of the parts with a pin on it}} from a board's parts."""
    on = {}
    for p in parts:
        for a in p[3]:
            if a[8] >= 0: on.setdefault(a[8], set()).add(p[0])
    return on

def load(root, bid, nets, parts=None):
    """{net index: (display name, src)} for a board, or {} when it has no net_names.yaml."""
    p = path(root, bid)
    if not os.path.exists(p): return {}
    try:
        with open(p, encoding='utf8') as f: y = yaml.safe_load(f)
    except yaml.YAMLError as e: raise NetNamesError(f'boards/{bid}/net_names.yaml: not valid YAML: {e}')
    return check(y, nets, f'boards/{bid}/net_names.yaml', None if parts is None else nets_parts(parts))

def load_suggested(root, bid, nets):
    """The agreed suggestions of boards/<id>/net_names.suggested.yaml (tools/net_suggest.py) as
    [[net index, name, page (0-based), x, y]], or []. A net the board no longer has stops the build: regenerate."""
    p = path(root, bid, True); rel = f'boards/{bid}/net_names.suggested.yaml'
    if not os.path.exists(p): return []
    with open(p, encoding='utf8') as f: y = yaml.safe_load(f) or {}
    idx = {n: i for i, n in enumerate(nets)}; out = []
    for net, e in y.items():
        if net not in idx: raise NetNamesError(f'{rel}: unknown net "{net}": run tools/net_suggest.py again')
        if e.get('status') != 'agreed': continue   # needs ends: the signal is agreed but not which side; not shown
        ev = next(x for x in e['evidence'] if x.get('name') and key(x['name']) == key(e['signal']))
        out.append([idx[net], e['suggest'], ev['page'] - 1, ev['x'], ev['y']])
    return sorted(out)

# ---- friendly part names: boards/<id>/part_names.yaml, ref: {name, src}. Only chips and connectors take one; the
# passives keep their plain references. The viewer shows them only with "Friendly names" on, the reference beside them.
CHIP = re.compile(r'^(U|IC|Q|XU)\d', re.I); CONN = re.compile(r'^(CN|J|P|JP|XCN|EDGE)\d', re.I)
def kind(ref):
    """0 chip, 1 connector, 2 the rest: the same rule as kindOf() in web/src/panel.ts."""
    return 0 if CHIP.match(ref) else 1 if CONN.match(ref) else 2

def check_src(src, what, fail):
    if not isinstance(src, str) or not src.strip(): fail(f'{what} has no src: say where the name comes from (a schematic sheet and page, a datasheet, the layout file, "measured", or "checked by <role>")')
    if not src.strip().lower().startswith(SRC): fail(f'{what}: src "{src}" must start with schematic, datasheet, layout, measured, "checked by <role>" or "issue #<number>"')
    if '@' in src or re.search(r'\w#\d{4}\b', src): fail(f'{what}: src must not hold a handle or an e-mail address; name a role instead')

def check_parts(entries, refs, rel):
    """entries: the parsed part_names.yaml. Returns {ref: (name, src)}; anything wrong raises NetNamesError."""
    def fail(msg): raise NetNamesError(f'{rel}: {msg}')
    if entries is None: return {}
    if not isinstance(entries, dict): fail('must map a part reference to {name, src}')
    out = {}; seen = {}
    for ref, e in entries.items():
        if not isinstance(ref, str) or ref not in refs: fail(f'unknown part "{ref}": not on this board')
        if kind(ref) == 2: fail(f'"{ref}" is not a chip or connector: passives keep their plain reference')
        if not isinstance(e, dict): fail(f'"{ref}" must be {{name, src}}')
        extra = set(e) - FIELDS
        if extra: fail(f'"{ref}" has unknown field(s) {", ".join(sorted(map(str, extra)))} (allowed: name, src)')
        name = e.get('name')
        if not isinstance(name, str) or not name.strip(): fail(f'"{ref}" has no name')
        if name.strip() in refs: fail(f'"{ref}": "{name}" is another part\'s reference')
        check_src(e.get('src'), f'"{ref}"', fail)
        if name.strip().lower() in seen: fail(f'"{ref}" and "{seen[name.strip().lower()]}" are both named "{name}": each needs its own name')
        seen[name.strip().lower()] = ref; out[ref] = (name.strip(), e['src'].strip())
    return out

def load_parts(root, bid, refs):
    """{ref: (friendly name, src)} for a board, or {} when it has no part_names.yaml."""
    p = os.path.join(root, 'boards', bid, 'part_names.yaml')
    if not os.path.exists(p): return {}
    try:
        with open(p, encoding='utf8') as f: y = yaml.safe_load(f)
    except yaml.YAMLError as e: raise NetNamesError(f'boards/{bid}/part_names.yaml: not valid YAML: {e}')
    return check_parts(y, set(refs), f'boards/{bid}/part_names.yaml')
