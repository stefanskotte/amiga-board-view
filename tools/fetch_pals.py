"""Write chips/pals.yaml: what each pin of Commodore's programmed logic chips (PAL, GAL) does, read from the equations in
https://github.com/reinauer/Amiga-GALs. Run by hand on a clone at COMMIT; the build uses the written file:
`python tools/fetch_pals.py <clone>`. That project has no licence, so only facts per pin are taken (number, name, direction,
which pins make an output), and none of its files are in this repository.
A PAL's type says nothing about its pins, so each entry lists the places it was compared with: `places: {board: part}`."""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMIT = '4aabef13c4dd96a2fabe185c38b32ebd1ce0692d'
A4000, REA1200 = ['a4000', 'a4000-r2', 'a4000-rb-chris'], ['a1200-r1d1', 'a1200-clone', *('rea1200-r' + r for r in ('10', '11', '12', '14', '141', '15', '17'))]
REA4091 = ['rea4091-r3', 'rea4091-r4', 'rea4091-mini']
# file: (what it does, its places, pins of the part where the file has the numbers of the 24-pin DIP and the board a PLCC)
WANT = {
    'A4000D/u212': ('A4000 chip RAM strobes (RAS and CAS)', {b: 'U212' for b in A4000}, 28),
    'A4000D/u213': ('A4000 chip RAM control and bridge', {b: 'U213' for b in [*A4000, 'rea4000cr']}, 0),
    'A4000D/u701': ('A4000 interrupt priority and bus grant', {b: 'U701' for b in [*A4000, 'rea4000cr']}, 0),
    'A4000D/u714': ('A4000 Zorro address decoder', {b: 'U714' for b in [*A4000, 'rea4000cr']}, 0),
    'A4000D/u901': ('A4000 IDE decoder', {b: 'U901' for b in [*A4000, 'rea4000cr']}, 0),
    'A4000D/u902': ('A4000 IDE cycles', {b: 'U902' for b in [*A4000, 'rea4000cr']}, 0),
    'A4000T/p212': ('A4000T chip RAM strobes', {'a4000t-r4': 'P212'}, 0),
    'A4000T/p213': ('A4000T chip RAM control and bridge', {'a4000t-r4': 'P213'}, 0),
    'A4000T/p651': ('A4000T SCSI and IDE decoder', {'a4000t-r4': 'P651'}, 28),
    'A4000T/p652': ('A4000T SCSI and IDE cycles', {'a4000t-r4': 'P652'}, 28),
    'A4000T/p701': ('A4000T interrupt priority and bus grant', {'a4000t-r4': 'P701'}, 0),
    'A4000T/p702': ('A4000T Zorro address decoder', {'a4000t-r4': 'P702'}, 0),
    'A3000/u202': ('A3000 chip RAM strobes, one half', {'rea3000': 'U202'}, 0),
    'A3000/u203': ('A3000 chip RAM strobes, other half, and bridge', {'rea3000': 'U203'}, 0),
    'A3000/u701': ('A3000 interrupt priority and bus grant', {'rea3000': 'U701'}, 0),
    'A3000/u714': ('A3000 Zorro address decoder', {'rea3000': 'U714'}, 0),
    'A1200/xu1': ('A1200 Rev 2B ROM fixes (XU1 is an option, not fitted on every board; its _CB_ENA is the same signal U37 makes)', {'a1200-r2b': 'XU1'}, 0),
    'A1200/xu9': ('A1200 ROM wait states (XU9 is an option, not fitted on every board)', {b: 'XU9' for b in REA1200}, 0),
    **{f'A4091/u{n}': (what, {b: f'U{n}' for b in REA4091}, 28) for n, what in (
        (202, 'A4091 slave decoder and autoconfig'), (203, 'A4091 address decoder'), (205, 'A4091 slave cycles'), (207, 'A4091 slave cycles, data strobes'),
        (303, 'A4091 bus arbiter'), (304, 'A4091 master cycles'), (305, 'A4091 master cycles'), (306, 'A4091 master cycles'))},
    **{f'A2386SX/u{n}': (f'A2386SX logic at U{n}', {'a2386': f'U{n}'}, 0) for n in (414, 415, 417, 502, 503, 505, 506, 602)},
}

RENAME = {('A4091/u202', 'A1'): 'A8'}   # its comment: "A1 is really A8"

def plcc28(n): return n + 1 + (n >= 7) + (n >= 13) + (n >= 19)   # the 24-pin DIP's pin in the 28-pin PLCC, whose 1, 8, 15 and 22 are unused

def names(text):
    """'[A6..1]' -> ['A6', 'A5' ... 'A1']; '[2..4]' -> ['2', '3', '4']; 'AS' -> ['AS']."""
    out = []
    for x in re.split(r'[,\s]+', text.strip(' []')):
        m = re.fullmatch(r'([A-Za-z_]*)(\d+)\.\.[A-Za-z_]*(\d+)', x)
        if m: a, b = int(m[2]), int(m[3]); out += [m[1] + str(i) for i in range(a, b + (1 if b >= a else -1), 1 if b >= a else -1)]
        elif x: out.append(x)
    return out

def read(text):
    """(device, part number, {pin: (active low, name)}, {left side in capitals: right side in capitals})."""
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.S); key = lambda k: (re.search(rf'(?im)^\s*{k}\s+([^;\s]+)', text) or ['', ''])[1]
    pins, eqs, body = {}, {}, []
    for s in text.split(';'):
        if m := re.search(r'(?is)^\s*PIN\s+(\[[^\]]*\]|\d+)\s*=\s*(!?)\s*(\[[^\]]*\]|\w+)\s*$', s):
            nums, sig = names(m[1]), names(m[3]); assert len(nums) == len(sig), s
            pins.update({int(n): (bool(m[2]), x) for n, x in zip(nums, sig)})
        elif re.search(r'(?i)^\s*PIN\b', s): raise SystemExit(f'cannot read {s!r}')
        else: body.append(s)
    for s in body:
        if '=' not in s: continue
        left, right = s.split('=', 1); right = re.sub(r':\s*\[[^\]]*\]', ' ', right)   # the values of an address range are no signals
        m = re.search(r'(\[[^\]]*\]|\w+)\s*(\.\w+)?\s*$', left); many = names(m[1])
        for i, one in enumerate(many):   # [DS3..0].OE = X: one line each; a list as long as the left side goes pin for pin
            pick = lambda x: (names(x[0])[i] if len(names(x[0])) == len(many) > 1 else ' '.join(names(x[0])))
            k = (one + (m[2] or '')).upper(); eqs[k] = eqs.get(k, '') + ' ' + ' '.join(re.sub(r'\[[^\]]*\]', pick, right).upper().split())
    return (key('Device') or 'p16l8').lower(), key('PartNo'), pins, eqs

def roles(device, pins, eqs):
    """{pin: (name, direction, [pins its signal comes from], [pins that switch it])} and the number of pins."""
    n = 24 if re.search(r'22v10|20[lr]', device) else 20; io = range(14, 24) if n == 24 else range(12, 20)
    if device.startswith('p20l10'): io = range(14, 24)
    at = {name.upper(): k for k, (_, name) in pins.items()}; base = lambda x: x.split('.')[0]
    def deps(right, seen=()):
        out = []
        for x in re.findall(r"[A-Z_]\w*", re.sub(r"'[BHOD]'\w+", ' ', right)):
            if x in at: out.append(at[x])
            elif x in eqs and x not in seen: out += deps(eqs[x], (*seen, x))
        return list(dict.fromkeys(out))
    read_by = {k: [l for l, r in eqs.items() if base(l) in at and at[base(l)] != k and k in deps(r)] for k in at.values()}
    out = {}
    for k in range(1, n + 1):
        if k in (n // 2, n): out[k] = ('GND' if k < n else 'VCC', 'supply', [], []); continue
        low, name = pins.get(k, (False, '')); u = name.upper(); shown = '' if re.fullmatch(r'(o|io|ro|f|i|nc)\d*', name, re.I) else ('_' if low else '') + name
        if k not in io: out[k] = (shown, 'in', [], []); continue
        mine = [l for l in eqs if u and base(l) == u]; drive = [l for l in mine if l in (u, u + '.D', u + '.T')]
        oe = eqs.get(u + '.OE', '').replace(' ', '')
        if not drive or oe == "'B'0": out[k] = (shown, 'in' if u and read_by[k] else 'unknown', [], []); continue
        clocked = u + '.D' in mine; pin_oe = clocked and n == 20   # a 16R or 16V8 switches its registers' outputs with pin 11
        always = oe in ('', "'B'1") and not pin_oe
        src = [x for l in drive for x in deps(eqs[l]) if x != k]
        by = ([1] if clocked else []) + ([11] if pin_oe else []) + [x for l in mine if l not in drive for x in deps(eqs[l]) if x != k]
        out[k] = (shown, 'out' if always else 'both' if read_by[k] and not pin_oe else 'tri', list(dict.fromkeys(src)), list(dict.fromkeys(by)))
    return out, n

def main():
    if len(sys.argv) != 2: raise SystemExit(__doc__)
    folder = os.path.join(sys.argv[1], 'Commodore')
    out = ['# What the pins of Commodore\'s programmed logic chips do. Written by tools/fetch_pals.py from the equations in',
           f'# https://github.com/reinauer/Amiga-GALs ({COMMIT[:12]}): facts per pin only. Do not edit.',
           '# places: the places the pins were compared with. makes: output: [[pins its signal comes from], [pins that switch it]].']
    for path, (what, on, package) in WANT.items():
        device, part, pins, eqs = read(open(os.path.join(folder, path + '.pld'), encoding='latin1').read()); got, n = roles(device, pins, eqs)
        got = {k: (RENAME.get((path, v[0]), v[0]), *v[1:]) for k, v in got.items()}
        f = plcc28 if package == 28 and n == 24 else lambda k: k; got = {f(k): (a, d, [f(x) for x in s], [f(x) for x in b]) for k, (a, d, s, b) in got.items()}
        if package == 28: got = {**{k: ('', 'nc', [], []) for k in (1, 8, 15, 22)}, **got}
        number = f', {part}' if re.match(r'\d{6}', part) else ''
        out += [f'"pal-{path.lower().replace("/", "-")}":', f'  about: "{what}, a programmed logic chip{number}"', '  src: [amiga-gals]',
                '  places: {' + ', '.join(f'{b}: {r}' for b, r in on.items()) + '}', '  pins:', *(f'    {k}: ["{v[0]}", {v[1]}, 1]' for k, v in sorted(got.items())),
                '  makes:', *(f'    {k}: [{v[2]}, {v[3]}]' for k, v in sorted(got.items()) if v[2] or v[3])]
    open(os.path.join(ROOT, 'chips', 'pals.yaml'), 'w', encoding='utf8').write('\n'.join(out) + '\n')

if __name__ == '__main__': main()
