"""Named corrections that a board manifest can apply (its `fixes` field). `src` is the sources/ folder, ending in a slash."""
import re
import defusedxml.ElementTree as ET   # board files come from contributors: refuse XML entity tricks

def _scratje(src):
    return ET.parse(src + 'scratje_a4000/a4k.brd').getroot()

def scratje_a4000_pads(src):
    """Pad size and side per (ref, pin) from scratje's EAGLE board: the A4000 KiCad file has 0.001 mm pads, all on top."""
    r = _scratje(src); pk = {}
    for p in r.iter('package'):
        pk[p.get('name')] = {s.get('name'): (float(s.get('dx')), float(s.get('dy')), s.get('layer')) for s in p.iter('smd')}
    fix = {}
    for e in r.iter('element'):
        rt = e.get('rot') or ''; a = int(float(re.sub(r'\D', '', rt) or 0))
        for n, (dx, dy, l) in pk[e.get('package')].items():
            if a % 180: dx, dy = dy, dx
            L = 0 if l == '1' else 1
            if 'M' in rt: L = 1 - L
            fix[e.get('name'), n] = (dx, dy, L)
    return fix

def acill_bom_values(src):
    """Part values per reference from Acill's A4000 parts list."""
    import xlrd
    vals = {}
    sh = xlrd.open_workbook(src + 'Acill_A4000RevB/A4000B_BOM.xls').sheet_by_index(0)
    for i in range(8, sh.nrows):
        pn, desc, refs = [str(v) for v in sh.row_values(i)[:3]]
        if not pn or not desc or desc.startswith('Socket') or 'Short' in desc or refs.startswith('Sub'): continue
        if 'Varistor' in desc: refs = 'F175'
        desc = re.sub(r'\s+', ' ', desc).strip()
        for m in re.finditer(r'([A-Z]+)(\d+)([A-Z]?)(?:-([A-Z]+)(\d+))?(?![\w])', refs.split(' Set ')[0]):
            R = [m[1] + str(n) for n in range(int(m[2]), int(m[5]) + 1)] if m[5] and m[4] == m[1] else [m[1] + m[2] + m[3]]
            for r in R:
                if r in vals and vals[r] != desc: vals[r] += ' / or: ' + desc
                else: vals[r] = desc
    return vals

def scratje_net_crosscheck(board, src):
    """Print how many A4000 pin nets agree with scratje's board. Report only; it changes nothing."""
    enet = {}
    for s in _scratje(src).iter('signal'):
        for c in s.iter('contactref'): enet[c.get('element'), c.get('pad')] = s.get('name')
    same = diff = 0; D = []
    for p in board['parts']:
        for x in p[3]:
            o = enet.get((p[0], x[0])); n = board['nets'][x[8]] if x[8] >= 0 else None
            if o and n:
                if o == n: same += 1
                else: diff += 1; D.append((p[0], x[0], o, n))
    print('A4000 vs scratje nets: same', same, 'diff', diff, D[:12])

FIXES = {f.__name__: f for f in (scratje_a4000_pads, acill_bom_values, scratje_net_crosscheck)}
