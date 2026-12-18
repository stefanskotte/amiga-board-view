"""Suggest names for nets a tool named, from what the schematic reader (tools/schread.py) read at their pins.

Usage: net_suggest.py [board id ...]   (writes boards/<id>/net_names.suggested.yaml; default: every board it applies to)

A suggestion is never a name: it is shown as "the schematic suggests", and becomes a display name only when someone
copies it into boards/<id>/net_names.yaml with a src. The rules (pinned in tests/test_net_names.py):
- only nets whose name a tool made (net_names.generated), on boards whose pins are real pin numbers (not file order)
  and that link a schematic set the reader reads;
- every reading that names something at the net's pins must be the same signal (net_names.key: case and the active-low
  mark aside, GND = GROUND); a pin the sheet does not name does not count against it, but at least one reading is needed.
  NC, or a reading that is a part reference of this board or the stem of one (E520 for the filter E520R and E520C:
  the reader took a part's label for a net name), counts as a disagreeing reading;
- readings that disagree: every reading is listed and nothing is suggested;
- a signal agreed on two or more nets of one board (split by a series part), or on a tool net while a design-named net
  carries it too, is suggested per net as "NAME (A - B)": A and B the parts that bound that net, the series part(s) it
  shares with the sibling nets and, at the other end, the one chip or connector on it (passives only when there is
  neither). Chip first, connector last, else the series part first. Where the two ends cannot be told without guessing
  (more than two candidates, or none), it is "NAME (?)", status "needs ends", with the candidates listed."""
import collections, json, os, re, sys
import yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from net_names import generated, key, kind as KIND, path

HEADER = """# Names the schematic suggests for nets a tool named on this board ({name}).
# Made by tools/net_suggest.py from the schematic {set}{rev}: do not edit by hand, run it again.
# A suggestion is not a name. To confirm one, check it on the sheet (page, x, y: PDF points, y down), then copy it into
# boards/{id}/net_names.yaml with where it comes from, e.g.
#   Net-(D572-1): {{name: _ACK (U7 - D572), src: 'schematic A600 Rev 2, page 3'}}
# status: agreed (every reading at the net's pins names the same signal), needs ends (agreed, but a split signal whose
# two bounding parts cannot be told: candidates listed), disagree (readings differ: all listed, nothing suggested).
# A signal on two or more nets (split by a series part) is named per net "[signal] ([from] - [to])", the parts bounding
# that net: the series part shared with the other nets of that signal, and the chip or connector at the other end.
# Readings: {agreed} agreed, {ends} needs ends, {dis} disagree; {none} tool-named nets have no reading.
# Check of the sheet against this board: its readings agree with the board's own named nets at {ok} of {tot} pins.
"""

NATKEY = lambda s: [(0, int(t), '') if t.isdigit() else (1, 0, t) for t in re.split(r'(\d+)', s)]

def readings(nets, parts, sheet):
    """{net: [(ref, pin, reading or None)]} for every pin on a net."""
    on = collections.defaultdict(list)
    for p in parts:
        for a in p[3]:
            if a[8] >= 0: on[a[8]].append((p[0], a[0], (sheet.get(p[0]) or {}).get(a[0])))
    return on

def ends(n, sibs, on):
    """The two parts bounding net n of a split signal, ordered, or (None, candidates)."""
    mine = {r for r, _, _ in on[n]}
    series = sorted({r for s in sibs for r, _, _ in on[s]} & mine, key=NATKEY)
    other = sorted(mine - set(series), key=NATKEY)
    pref = [r for r in other if KIND(r) < 2] or other
    if len(series) == 1 and len(pref) == 1:
        s, o = series[0], pref[0]
        return (o, s) if KIND(o) == 0 else (s, o)
    if len(series) == 2 and not [r for r in other if KIND(r) < 2]: return tuple(series)
    return None, sorted(set(series) | set(pref), key=NATKEY)

def part_refs(parts):
    """Every reference on the board, and each one's stem without a letter suffix (E520 for E520R and E520C, an RC
    filter the sheet draws as one part): a reading equal to one is a part's label the reader took for a net name."""
    refs = {p[0] for p in parts}
    return refs | {m.group(1) for r in refs for m in [re.match(r'^(.*\d)[A-Z]+$', r)] if m}

def suggest(nets, parts, sheet):
    """(entries, counts): entries {net name: {...}} for tool-named nets with at least one reading, sorted by net."""
    on = readings(nets, parts, sheet); refs = part_refs(parts)
    out = {}; agreed = {}; cnt = collections.Counter()
    for n in sorted(on, key=lambda i: NATKEY(nets[i])):
        if not generated(nets[n]): continue
        ev = [dict(pin=f'{r}.{pin}', name=x[0], page=x[1] + 1, x=x[2], y=x[3]) for r, pin, x in on[n] if x and x[0].strip()]
        if not ev: cnt['none'] += 1; continue
        ks = {'NC' if e['name'].upper() == 'NC' else ('REF ' + e['name']) if e['name'] in refs else key(e['name']) for e in ev}
        e = {'status': 'disagree'}
        if len(ks) == 1 and not next(iter(ks)).startswith(('NC', 'REF ')):
            sig = collections.Counter(x['name'] for x in ev).most_common()
            sig = sorted(sig, key=lambda t: (-t[1], t[0]))[0][0]   # the spelling most pins have
            e = {'status': 'agreed', 'signal': sig, 'suggest': sig, 'pages': sorted({x['page'] for x in ev})}
            agreed[n] = key(sig)
        e['evidence'] = sorted(ev, key=lambda x: (x['page'], NATKEY(x['pin'])))
        out[nets[n]] = e
    by = collections.defaultdict(list)
    for n, k in agreed.items(): by[k].append(n)
    for i, nm in enumerate(nets):   # a design-named net carrying the same signal: a split too
        if not generated(nm) and key(nm) in by: by[key(nm)].append(i)
    for k, group in by.items():
        if len(group) < 2: continue
        for n in group:
            if n not in agreed: continue
            e = out[nets[n]]; a, b = ends(n, [s for s in group if s != n], on)
            e['split_with'] = sorted((nets[s] for s in group if s != n), key=NATKEY)
            if a: e['suggest'] = f"{e['signal']} ({a} - {b})"
            else: e['suggest'] = f"{e['signal']} (?)"; e['status'] = 'needs ends'; e['candidates'] = b
    for e in out.values(): cnt[e['status']] += 1
    return out, cnt

def check_named(nets, parts, sheet):
    """(agree, total) over pins on design-named nets that the sheet names: how far this sheet describes this board."""
    ok = tot = 0
    for p in parts:
        for a in p[3]:
            x = (sheet.get(p[0]) or {}).get(a[0])
            if a[8] < 0 or not x or not x[0].strip() or x[0].upper() == 'NC' or generated(nets[a[8]]): continue
            tot += 1; ok += key(x[0]) == key(nets[a[8]])
    return ok, tot

def applies(m, b):
    sc = m.get('schematic')
    return bool(sc) and b.get('pin_names') != 'file-order' and os.path.exists(os.path.join(R, 'sources', 'schematics', sc['set'] + '.pdf'))

def render(m, entries, cnt, ok, tot):
    sc = m['schematic']
    h = HEADER.format(name=m['name'], set=sc['set'], id=m['id'], rev='' if sc['same_revision'] else ' (another revision than this board)',
                      agreed=cnt['agreed'], ends=cnt['needs ends'], dis=cnt['disagree'], none=cnt['none'], ok=ok, tot=tot)
    return h + yaml.safe_dump(entries, sort_keys=False, allow_unicode=True, width=200)

def run(ids=None, write=True):
    """{board id: (text of the file or None, counts)}; writes the files unless write is False."""
    import schread
    from manifest import load_boards
    B = {b['id']: b for b in json.load(open(os.path.join(R, 'build', 'boards.json'), encoding='utf8'))}
    res = {}
    for m in load_boards(R):
        if ids and m['id'] not in ids: continue
        b = B[m['id']]
        if not applies(m, b): continue
        sc = m['schematic']
        sheet = schread.read_pdf(os.path.join(R, 'sources', 'schematics', sc['set'] + '.pdf'), sc['set'], os.path.join(R, 'build', 'sch'))
        entries, cnt = suggest(b['nets'], b['parts'], sheet)
        text = render(m, entries, cnt, *check_named(b['nets'], b['parts'], sheet)) if entries else None
        p = path(R, m['id'], True)
        if write:
            if text:
                with open(p, 'w', encoding='utf8') as f: f.write(text)
            elif os.path.exists(p): os.remove(p)
        res[m['id']] = (text, cnt)
    return res

if __name__ == '__main__':
    for bid, (text, c) in run(sys.argv[1:] or None).items():
        print(bid, f"agreed {c['agreed']}, needs ends {c['needs ends']}, disagree {c['disagree']}, no reading {c['none']}", '' if text else '(no file)')
