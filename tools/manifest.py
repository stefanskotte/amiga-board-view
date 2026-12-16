"""Read and check the board manifests in boards/<id>/board.yaml. See docs/superpowers/specs for the fields."""
import glob, os, re
import yaml

class ManifestError(Exception):
    pass

REQUIRED = {'id': str, 'order': int, 'name': str, 'kind': str, 'credit': str, 'licence': str,
            'visibility': str, 'layout': dict, 'sources': list, 'known_track_mismatches': int}
OPTIONAL = {'fixes': dict, 'schematic_url': str, 'note': str, 'power_nets': list}
SOURCE = ('name', 'url', 'commit', 'licence')
LAYOUT = ('source', 'path', 'reader')
FIX_ROLES = ('pads', 'values', 'crosscheck')
SHA = re.compile(r'[0-9a-f]{40}')

def _check(rel, folder, b):
    def fail(msg): raise ManifestError(f'{rel}: {msg}')
    if not isinstance(b, dict): fail('not a mapping')
    for k, t in REQUIRED.items():
        if k not in b: fail(f'missing field "{k}"')
        if not isinstance(b[k], t) or (t is int and isinstance(b[k], bool)): fail(f'field "{k}" must be {t.__name__}')
    for k, t in OPTIONAL.items():
        if k in b and not isinstance(b[k], t): fail(f'field "{k}" must be ' + ('a list of text' if k == 'power_nets' else t.__name__))
    unknown = set(b) - set(REQUIRED) - set(OPTIONAL)
    if unknown: fail(f'unknown field(s) {", ".join(sorted(unknown))}')
    if b['id'] != folder: fail(f'field "id" is "{b["id"]}" but the folder is "{folder}"')
    if b['visibility'] not in ('public', 'private'): fail('field "visibility" must be public or private')
    if not b['sources']: fail('field "sources" needs at least one source')
    for i, s in enumerate(b['sources']):
        for k in SOURCE:
            if not isinstance(s, dict) or not s.get(k): fail(f'sources[{i}] is missing "{k}"')
            if not isinstance(s[k], str): fail(f'sources[{i}] field "{k}" must be text')
        # Both go to git on the machine that fetches: only full commit ids and https URLs.
        if not SHA.fullmatch(s['commit']): fail(f'sources[{i}] field "commit" must be the full 40-character commit id')
        if not s['url'].startswith('https://'): fail(f'sources[{i}] field "url" must start with https://')
    for k in LAYOUT:
        if not b['layout'].get(k): fail(f'field "layout" is missing "{k}"')
        if not isinstance(b['layout'][k], str): fail(f'field "layout" entry "{k}" must be text')
    if not all(isinstance(n, str) for n in b.get('power_nets', [])): fail('field "power_nets" must be a list of text')
    for role in b.get('fixes', {}):
        if role not in FIX_ROLES: fail(f'field "fixes" has unknown entry "{role}" (allowed: {", ".join(FIX_ROLES)})')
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
    seen = {}
    for b in boards:
        if b['order'] in seen: raise ManifestError(f'{seen[b["order"]]} and {b["_file"]}: both use "order: {b["order"]}"')
        seen[b['order']] = b['_file']
    return sorted((b for b in boards if include_private or b['visibility'] == 'public'), key=lambda b: b['order'])

def layout_file(b, src):
    """Path of the board's layout file under src (the sources/ folder); ManifestError if it isn't there."""
    p = os.path.join(src, b['layout']['source'], b['layout']['path'])
    if not os.path.isfile(p):
        raise ManifestError(f'{b.get("_file", "boards/" + b["id"] + "/board.yaml")}: layout file {b["layout"]["source"]}/{b["layout"]["path"]} not found (run tools/fetch_sources.py?)')
    return p
