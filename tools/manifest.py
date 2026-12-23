"""Read and check the board manifests in boards/<id>/board.yaml. See docs/superpowers/specs for the fields."""
import glob, os, re
import yaml

class ManifestError(Exception):
    pass

REQUIRED = {'id': str, 'order': int, 'name': str, 'kind': str, 'credit': str, 'licence': str,
            'visibility': str, 'layout': dict, 'sources': list, 'known_track_mismatches': int}
OPTIONAL = {'fixes': dict, 'schematic_url': str, 'note': str, 'power_nets': list, 'schematic': dict, 'models': str, 'silk': dict, 'mask': dict, 'fitted': list, 'card_slots': list, 'tantalums': list, 'no_volts': list}
SOURCE = ('name', 'url', 'licence')   # plus exactly one pin: a git 'commit', or the 'sha256' of a zip at the url
LAYOUT = ('source', 'path', 'reader')
READERS = ('kicad', 'sprint', 'amigapcb', 'easyeda')
GERBERS = ('top', 'bottom', 'inner1', 'inner2')
FIX_ROLES = ('pads', 'values', 'crosscheck')
SHA = re.compile(r'[0-9a-f]{40}')
SHA256 = re.compile(r'[0-9a-f]{64}')

def _check(rel, folder, b):
    def fail(msg): raise ManifestError(f'{rel}: {msg}')
    if not isinstance(b, dict): fail('not a mapping')
    for k, t in REQUIRED.items():
        if k not in b: fail(f'missing field "{k}"')
        if not isinstance(b[k], t) or (t is int and isinstance(b[k], bool)): fail(f'field "{k}" must be {t.__name__}')
    for k, t in OPTIONAL.items():
        if k in b and not isinstance(b[k], t): fail(f'field "{k}" must be ' + ('a list of text' if k in ('power_nets', 'no_volts') else t.__name__))
    unknown = set(b) - set(REQUIRED) - set(OPTIONAL)
    if unknown: fail(f'unknown field(s) {", ".join(sorted(unknown))}')
    if b['id'] != folder: fail(f'field "id" is "{b["id"]}" but the folder is "{folder}"')
    if b['visibility'] not in ('public', 'private'): fail('field "visibility" must be public or private')
    if not b['sources']: fail('field "sources" needs at least one source')
    for i, s in enumerate(b['sources']):
        for k in SOURCE:
            if not isinstance(s, dict) or not s.get(k): fail(f'sources[{i}] is missing "{k}"')
            if not isinstance(s[k], str): fail(f'sources[{i}] field "{k}" must be text')
        # Both go to git or the downloader on the machine that fetches: only full commit ids or checksums, and https URLs.
        if ('commit' in s) == ('sha256' in s): fail(f'sources[{i}] needs exactly one of "commit" (a git repository) or "sha256" (a zip file)')
        if 'commit' in s and not (isinstance(s['commit'], str) and SHA.fullmatch(s['commit'])): fail(f'sources[{i}] field "commit" must be the full 40-character commit id')
        if 'sha256' in s and not (isinstance(s['sha256'], str) and SHA256.fullmatch(s['sha256'])): fail(f'sources[{i}] field "sha256" must be 64 hex digits')
        if not s['url'].startswith('https://'): fail(f'sources[{i}] field "url" must start with https://')
    for k in LAYOUT:
        if not b['layout'].get(k): fail(f'field "layout" is missing "{k}"')
        if not isinstance(b['layout'][k], str): fail(f'field "layout" entry "{k}" must be text')
    L = b['layout']
    if L['reader'] not in READERS: fail(f'field "layout" has reader "{L["reader"]}" (allowed: {", ".join(READERS)})')
    extra = set(L) - set(LAYOUT) - ({'gerbers', 'board'} if L['reader'] == 'sprint' else set())
    if extra: fail(f'field "layout" has unknown entries {", ".join(sorted(extra))}')
    if L['reader'] == 'sprint':   # the Gerbers are the copper the board was made from; the .lay6 adds the parts
        g = L.get('gerbers')
        if not isinstance(g, dict) or not {'top', 'bottom'} <= set(g) or not set(g) <= set(GERBERS) or not all(isinstance(v, str) and v for v in g.values()):
            fail(f'field "layout" needs "gerbers" with "top" and "bottom" (and "inner1", "inner2" on a four-layer board) as file paths')
        if 'board' in L and not isinstance(L['board'], str): fail('field "layout" entry "board" must be text')
    if 'silk' in b:   # the printed silkscreen: its Gerbers, and the top copper of the same set to line them up
        s = b['silk']
        if not {'top', 'bottom', 'copper'} <= set(s) or not set(s) <= {'top', 'bottom', 'copper', 'source'} or not all(isinstance(v, str) and v for v in s.values()):
            fail('field "silk" needs "top", "bottom" and "copper" as file paths (a.zip:inside/f.gto for a file in a zip), and may name a "source"')
        if s.get('source', L['source']) not in [x.get('name') for x in b['sources']]: fail(f'field "silk" names source "{s["source"]}", which "sources" does not list')
    if 'mask' in b:   # the solder mask openings: of the silkscreen's Gerber set, lined up as it is
        k = b['mask']
        if 'silk' not in b: fail('field "mask" needs a "silk" field: the openings are lined up as its Gerber set is')
        if set(k) != {'top', 'bottom'} or not all(isinstance(v, str) and v for v in k.values()):
            fail('field "mask" needs "top" and "bottom" as file paths in the silkscreen\'s source (a.zip:inside/f.gts for a file in a zip)')
    if not all(isinstance(n, str) for n in b.get('power_nets', [])): fail('field "power_nets" must be a list of text')
    for role in b.get('fixes', {}):
        if role not in FIX_ROLES: fail(f'field "fixes" has unknown entry "{role}" (allowed: {", ".join(FIX_ROLES)})')
    if 'schematic' in b:
        sc = b['schematic']
        if not isinstance(sc.get('set'), str) or not isinstance(sc.get('same_revision'), bool):
            fail('field "schematic" needs "set" (text) and "same_revision" (true or false)')
        if not sc['same_revision'] and not isinstance(sc.get('note'), str): fail('field "schematic" needs a "note" saying how the revisions differ')
        if set(sc) - {'set', 'same_revision', 'note'}: fail('field "schematic" has unknown entries')
    if b['layout']['source'] not in {s['name'] for s in b['sources']}:
        fail(f'field "layout" names source "{b["layout"]["source"]}", which is not in "sources"')

def load_boards(root, include_private=False):
    boards = []
    for path in sorted(glob.glob(os.path.join(root, 'boards', '*', 'board.yaml'))):
        rel = os.path.relpath(path, root).replace(os.sep, '/')
        try:
            with open(path, encoding='utf8') as f: b = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise ManifestError(f'{rel}: not valid YAML: {e}')
        _check(rel, os.path.basename(os.path.dirname(path)), b)
        b['_file'] = rel
        boards.append(b)
    sets = {x['id'] for x in load_sets(root, include_private=True)}
    for b in boards:
        if 'schematic' in b and b['schematic']['set'] not in sets:
            raise ManifestError(f'{b["_file"]}: field "schematic" names set "{b["schematic"]["set"]}", which is not in schematics.yaml')
    seen = {}
    for b in boards:
        if b['order'] in seen: raise ManifestError(f'{seen[b["order"]]} and {b["_file"]}: both use "order: {b["order"]}"')
        seen[b['order']] = b['_file']
    return sorted((b for b in boards if include_private or b['visibility'] == 'public'), key=lambda b: b['order'])

def gerber_files(b, src):
    """The Sprint layout's Gerber paths under src, by layer; ManifestError if one isn't there."""
    out = {}
    for k, v in b['layout']['gerbers'].items():
        p = os.path.join(src, b['layout']['source'], v)
        if not os.path.isfile(p): raise ManifestError(f'{b.get("_file", "boards/" + b["id"] + "/board.yaml")}: Gerber {b["layout"]["source"]}/{v} not found (run tools/fetch_sources.py?)')
        out[k] = p
    return out

def layout_file(b, src):
    """Path of the board's layout file under src (the sources/ folder); ManifestError if it isn't there."""
    p = os.path.join(src, b['layout']['source'], b['layout']['path'])
    if not os.path.isfile(p):
        raise ManifestError(f'{b.get("_file", "boards/" + b["id"] + "/board.yaml")}: layout file {b["layout"]["source"]}/{b["layout"]["path"]} not found (run tools/fetch_sources.py?)')
    return p

SET_REQUIRED = ('id', 'title', 'revision', 'url', 'sha256', 'licence', 'credit', 'credit_url', 'visibility')
SET_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*')
SHA256 = re.compile(r'[0-9a-f]{64}')

def load_sets(root, include_private=False):
    """The schematic sets in schematics.yaml (none when the file is missing)."""
    path = os.path.join(root, 'schematics.yaml')
    if not os.path.exists(path): return []
    try:
        with open(path, encoding='utf8') as f: sets = yaml.safe_load(f) or []
    except yaml.YAMLError as e:
        raise ManifestError(f'schematics.yaml: not valid YAML: {e}')
    if not isinstance(sets, list): raise ManifestError('schematics.yaml: must be a list of sets')
    seen = set()
    for i, s in enumerate(sets):
        def fail(msg): raise ManifestError(f'schematics.yaml set {i + 1}: {msg}')
        if not isinstance(s, dict): fail('not a mapping')
        for k in SET_REQUIRED:
            if k not in s or not isinstance(s[k], str) or (not s[k] and k != 'revision'): fail(f'field "{k}" is missing or not text')
        if set(s) - set(SET_REQUIRED): fail(f'unknown field(s) {", ".join(sorted(set(s) - set(SET_REQUIRED)))}')
        if not SET_ID.fullmatch(s['id']): fail('field "id" may only hold letters, digits, _ . and -')
        if not SHA256.fullmatch(s['sha256']): fail('field "sha256" must be 64 hex digits')
        if not s['url'].startswith('https://') or not s['credit_url'].startswith('https://'): fail('field "url" and "credit_url" must start with https://')
        if s['visibility'] not in ('public', 'private'): fail('field "visibility" must be public or private')
        if s['id'] in seen: fail(f'id "{s["id"]}" is used twice')
        seen.add(s['id'])
    return [s for s in sets if include_private or s['visibility'] == 'public']
