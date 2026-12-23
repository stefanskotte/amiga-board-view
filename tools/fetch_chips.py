"""Write chips/logic.yaml: what each pin of a standard chip does, read from KiCad's own symbol library.
Run by hand where KiCad is installed; the build uses the written file. `python tools/fetch_chips.py [symbols folder]`
Only the kinds listed in WANT are taken: the ones the boards here carry."""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYMBOLS = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols'
WANT = {'74xx': {k: v for v in ('74LS00 74LS04 74LS05 74LS06 74LS07 74LS08 74LS14 74LS32 74LS38 74LS74 74LS86 74LS125 74LS138 74LS139 74LS148 74LS157 74LS163 '
                                '74LS166 74LS174 74LS240 74LS244 74LS245 74LS258 74LS373 74LS374').split() for k in [v.replace('LS', '')]},
        'Analog_Switch': {'4066': 'CD4066BE'}, 'Amplifier_Operational': {'LM358': 'LM358'}, 'Comparator': {'LM339': 'LM339'},
        'Timer': {'NE555': 'NE555P'}, 'Interface_UART': {'MAX232': 'MAX232'}, 'Video': {'CXA1145': 'CXA1145P'}, 'Memory_EPROM': {'27C256': '27C256', '27C512': '27C512'},
        'CPU_NXP_68000': {'68000-68': 'MC68000FN'}, 'Memory_Flash': {'W25X40': 'W25X40CLSN'}, 'Memory_EEPROM': {'24C08': '24LC08'}}
DIR = {'input': 'in', 'output': 'out', 'bidirectional': 'both', 'tri_state': 'tri', 'open_collector': 'oc', 'open_emitter': 'oe',
       'power_in': 'supply', 'power_out': 'supply', 'passive': 'passive', 'no_connect': 'nc', 'free': 'nc'}

def sexp(text):
    """An s-expression file as nested lists."""
    stack = [[]]
    for q, a, b in re.findall(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', text):
        if a == '(': stack.append([])
        elif a == ')': x = stack.pop(); stack[-1].append(x)
        else: stack[-1].append(b or q)
    return stack[0][0]

def kids(x, name): return [k for k in x if isinstance(k, list) and k and k[0] == name]

def symbol(lib, name):
    """The pins of a symbol, through the ones it extends: {number: (name, direction, unit)}, and what it is."""
    by = {s[1]: s for s in kids(lib, 'symbol')}
    s = by[name]; about = next((p[2] for p in kids(s, 'property') if p[1] == 'Description'), '')
    while (e := kids(s, 'extends')): s = by[e[0][1]]
    pins = {}
    for u in kids(s, 'symbol'):
        unit, style = map(int, u[1].rsplit('_', 2)[1:])
        if style > 1: continue   # the same gate drawn the other way
        for p in kids(u, 'pin'):
            n = re.sub(r'~\{([^}]*)\}', r'_\1', kids(p, 'name')[0][1]).replace('~', '')
            hidden = p[1] == 'passive' and re.fullmatch(r'GND|V_\{(CC|SS|DD)\}|V(CC|SS|DD)', n)   # a second supply pin, drawn on top of the first
            pins[int(kids(p, 'number')[0][1])] = (n, 'supply' if hidden else DIR.get(p[1], 'unknown'), unit)
    return pins, about

def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else SYMBOLS
    out = ['# What the pins of standard chips do. Written by tools/fetch_chips.py from the KiCad symbol library (CC BY-SA 4.0, with',
           '# its exception for designs): https://gitlab.com/kicad/libraries/kicad-symbols. Do not edit: chips/custom.yaml adds to it.',
           '# pins: number: [name, direction, gate]. Pins with the same gate number belong to one gate.']
    for lib, want in WANT.items():
        tree = sexp(open(os.path.join(folder, lib + '.kicad_sym'), encoding='utf8').read())
        for key, name in want.items():
            pins, about = symbol(tree, name)
            out += [f'"{key}":', f'  about: {about!r}'.replace("\\'", "''"), f'  symbol: "{lib}:{name}"', '  pins:']
            out += [f'    {n}: ["{p[0]}", {p[1]}, {p[2]}]' for n, p in sorted(pins.items())]
    open(os.path.join(ROOT, 'chips', 'logic.yaml'), 'w', encoding='utf8').write('\n'.join(out) + '\n')

if __name__ == '__main__': main()
