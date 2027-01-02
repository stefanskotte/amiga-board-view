"""Pads the copper artwork draws at a wrong size, from boards/<id>/pads.yaml (Chris's Amiga PCB Explorer boards).

Each entry names the parts, the layer, the size their pads are drawn at and the size they are, in mm, and says why:

    - layer: TOP
      parts: [D305, D306, D307, D502]
      drawn: [3.81, 3.81]
      as: [1.78, 1.24]
      why: 'the Rev B has them at this size; D503 to D505 have it turned a quarter'

tools/amigapcb_board.py draws those pads at the size given. It only ever draws a pad smaller, so an entry can part
copper and never join it; the size must be one the layer flashes elsewhere, as it stands or turned a quarter; every
part must have such a pad; and no pin of those parts may be disputed afterwards. Otherwise the build stops. See
HANDOFF.md, "Pads drawn at a wrong size"."""
import os
import yaml

class PadsError(ValueError):
    pass

def check(doc, where):
    """[{'layer', 'parts', 'drawn', 'as', 'why'}] from the file's list, or PadsError naming the entry."""
    if doc is None: return []
    if not isinstance(doc, list): raise PadsError(f'{where}: a list of entries is expected')
    out = []
    for n, e in enumerate(doc, 1):
        if not isinstance(e, dict) or set(e) != {'layer', 'parts', 'drawn', 'as', 'why'}: raise PadsError(f'{where}: entry {n} needs exactly layer, parts, drawn, as and why')
        if e['layer'] not in ('TOP', 'BOT'): raise PadsError(f'{where}: entry {n}: layer must be TOP or BOT')
        if not isinstance(e['parts'], list) or not e['parts'] or not all(isinstance(r, str) and r for r in e['parts']): raise PadsError(f'{where}: entry {n}: parts must be a list of references')
        size = {}
        for k in ('drawn', 'as'):
            v = e[k]
            if not isinstance(v, list) or len(v) != 2 or not all(isinstance(a, (int, float)) and not isinstance(a, bool) and a > 0 for a in v): raise PadsError(f'{where}: entry {n}: {k} must be two sizes in mm')
            size[k] = [round(float(a), 2) for a in v]
        if not str(e['why']).strip(): raise PadsError(f'{where}: entry {n} does not say why')
        out.append({'layer': e['layer'], 'parts': list(e['parts']), 'drawn': size['drawn'], 'as': size['as'], 'why': str(e['why']).strip()})
    return out

def load(root, bid):
    """The board's pad sizes put right, [] where it has no file."""
    path = os.path.join(root, 'boards', bid, 'pads.yaml')
    if not os.path.exists(path): return []
    with open(path) as f: return check(yaml.safe_load(f), f'boards/{bid}/pads.yaml')
