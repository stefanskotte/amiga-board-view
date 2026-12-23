"""Split build/boards.json into one file per board plus an index, for the viewer to load on demand.
Usage: export_data.py   (writes web/public/data/)"""
import json, os, re, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from manifest import load_boards, load_sets
from licences import licence_url
import chips
import pinouts
import models_place, yaml
import net_names, packages, packs, part_values

# who made the 3D models, as the board's Source and licence says it
CREDIT = {'kavanoz': {'by': 'kavanoz', 'licence': 'free to use, says their author'},
          'KiCad': {'by': 'KiCad libraries', 'licence': 'CC BY-SA 4.0', 'url': 'https://gitlab.com/kicad/libraries/kicad-packages3D'},
          # the owner's decision (18 December 2026): shipped though EasyEDA's terms do not clearly allow it; dropped if they object.
          # 'parts': the credit names the parts drawn with these models
          'LCSC/EasyEDA': {'by': 'LCSC/EasyEDA', 'licence': 'EasyEDA terms of use', 'licence_url': 'https://easyeda.com/legal', 'parts': True}}

def credits(placed, authors):
    """The board index's `models`: who made the models placed on the board, and for some, which parts they are."""
    out = []
    for a in sorted({authors[x[1]] for x in placed}):
        c = {k: v for k, v in CREDIT[a].items() if k != 'parts'}
        if CREDIT[a].get('parts'):
            key = lambda r: [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', r)]
            c['parts'] = sorted((x[0] for x in placed if authors[x[1]] == a), key=key)
        out.append(c)
    return out

META = ('id', 'name', 'kind', 'src', 'lic', 'silkscreen_from', 'exposed_from')

def export(root, out):
    B = {b['id']: b for b in json.load(open(os.path.join(root, 'build', 'boards.json'), encoding='utf8'))}
    os.makedirs(out, exist_ok=True)
    index = []; used = set()
    meshes = {f[:-5]: json.load(open(os.path.join(root, 'models', 'mesh', f), encoding='utf8')) for f in os.listdir(os.path.join(root, 'models', 'mesh'))}
    authors = {k: v['by'] for k, v in yaml.safe_load(open(os.path.join(root, 'models', 'models.yaml'), encoding='utf8')).items()}
    defs, srcs = pinouts.load_defs(root)
    kinds, match, chip_src = chips.load(root)
    titles = {s['id']: s['title'] for s in load_sets(root, include_private=True)}
    for m in load_boards(root):
        b = B[m['id']]
        f = os.path.join(out, m['id'] + '.json')
        missing = [n for n in m.get('power_nets', []) if n not in b['nets']]
        if missing: raise ValueError(f"{m['id']}: power_nets {', '.join(missing)} not on the board")
        power = [b['nets'].index(n) for n in m.get('power_nets', [])]   # named by hand in board.yaml; the star view leaves them out by default
        missing = [n for n in m.get('no_volts', []) if n not in b['nets']]
        if missing: raise ValueError(f"{m['id']}: no_volts {', '.join(missing)} not on the board")
        quiet = [b['nets'].index(n) for n in m.get('no_volts', [])]   # signals the source data cannot be right about: no expected voltage
        if not power and b.get('copper_only'): power = b.get('plane_nets', [])   # unnamed: the nets filling an inner plane layer
        placed = []
        if m.get('models'):   # 3D models in place of some parts' boxes
            placed, missing = models_place.place_all(b, models_place.load_map(root, m['models']), meshes)
            used.update(x[1] for x in placed)
        pm, ports = pinouts.load_board(root, m['id']), None
        if pm:   # port pinouts, checked against this board's nets; an unexplained mismatch stops the build
            res = pinouts.check(b, pm, defs, srcs)
            bad = pinouts.problems(res, pm.get('known') or {})
            if bad: raise ValueError(f"boards/{m['id']}/pinouts.yaml:\n  " + '\n  '.join(bad))
            ports = pinouts.export(res, srcs)
            for p in ports['ports']:   # which schematic the pin names were read from, and whether it is this board's own revision
                if p['sheet'] and m.get('schematic'): p['sheet'] |= {'title': titles[m['schematic']['set']], 'same_revision': bool(m['schematic']['same_revision'])}
        # human names beside tool-made net names (net_names.yaml), the schematic's suggestions for them, and friendly
        # part names (part_names.yaml): checked here, so a bad file stops the build; never in build/boards.json
        named = net_names.load(root, m['id'], b['nets'], b['parts'])
        sugg = net_names.load_suggested(root, m['id'], b['nets'])
        friendly = net_names.load_parts(root, m['id'], [p[0] for p in b['parts']])
        # how resistor packs are wired inside (packs.yaml): only these are followed through, pin to pin
        pk = packs.load(root, m['id'], {p[0]: [q[0] for q in p[3]] for p in b['parts']}, b.get('pin_names') == 'file-order')
        # part values this project adds where the source data has none (values.yaml), each checked against its source's
        # pins and package: set in the parts, with the source and evidence beside them; never in build/boards.json
        added = part_values.for_board(root, m, B)
        if added:
            vals = {r: v for r, v, _, _ in added}
            b = {**b, 'parts': [[p[0], vals.get(p[0], p[1]), *p[2:]] for p in b['parts']]}
            for p in b['parts']:   # the added value may tell a resistor from a capacitor or a bead (3D)
                if p[0] in vals: packages.set_chip(p)
        # what the pins of its chips do (chips/*.yaml), for the chips this board's own supplies and pin order bear out
        on, refused = chips.roles(b, kinds, match, power, {r: n for r, (n, _) in friendly.items()})
        extra = {**({'no_volts': quiet} if quiet else {}), **({'packs': pk} if pk else {}),
                 **({'chips': chips.export(on, kinds, chip_src, refused)} if on or refused else {}),
                 **({'added_values': [[r, s, e] for r, _, s, e in added]} if added else {}),
                 **({'net_names': [[i, n, s] for i, (n, s) in sorted(named.items())]} if named else {}),
                 **({'suggest': sugg, 'suggest_same_revision': bool(m['schematic']['same_revision'])} if sugg else {}),
                 **({'part_names': [[r, n, s] for r, (n, s) in sorted(friendly.items())]} if friendly else {})}
        with open(f, 'w', encoding='utf8') as h:
            json.dump({'format': 1, 'id': m['id'], 'power': power, **({'pinouts': ports} if ports else {}), **extra, **({'models': placed} if placed else {}), **{k: v for k, v in b.items() if k not in META}}, h, separators=(',', ':'), ensure_ascii=False)
        src = next(s for s in m['sources'] if s['name'] == m['layout']['source'])
        index.append(dict(id=m['id'], name=m['name'], kind=m['kind'], credit=m['credit'], licence=m['licence'],
                          licence_url=licence_url(m['licence']), source_url=src['url'],
                          schematic_url=m.get('schematic_url'), note=m.get('note'), silkscreen=b.get('silkscreen_from'), exposed=b.get('exposed_from'), bytes=os.path.getsize(f),
                          schematic=m.get('schematic'), ports=bool(ports),
                          **({'values': {'count': len(added), 'from': part_values.cited(root, m)}} if added else {}),
                          **({'models': credits(placed, authors)} if placed else {})))
    with open(os.path.join(out, 'models.json'), 'w', encoding='utf8') as h:   # the meshes the boards use, loaded with the 3D view
        json.dump({k: meshes[k] for k in sorted(used)}, h, separators=(',', ':'))
    with open(os.path.join(out, 'index.json'), 'w', encoding='utf8') as h:
        json.dump(index, h, separators=(',', ':'), ensure_ascii=False)
    return index

if __name__ == '__main__':
    for b in export(R, os.path.join(R, 'web', 'public', 'data')): print(b['id'], round(b['bytes'] / 1e6, 2), 'MB')
