"""Turn open "Name: ..." issues (the Name form, .github/ISSUE_TEMPLATE/name.yml) into proposed entries in
boards/<id>/net_names.yaml and part_names.yaml, and "Part number: ..." issues (part.yml) into entries in values.yaml, for
the owner to review and commit.

Usage: import_names.py              (reads open issues with gh titled "Name: " or "Part number: ", as the forms fill it in)
       import_names.py --from F     (reads that JSON instead, as gh writes it)
       import_names.py --dry-run    (says what it would add, writes nothing)

Each entry gets src "issue #N (how they know)". Anything that fails validation (net_names.check / check_parts: an
unknown net or part, a passive, a split signal without "(from - to)", a name used twice ...) is skipped and the reason
printed. A part number is refused for a part that has a value, and where chips/ has that chip and it does not fit the
board (part_values.check). It only adds entries to those three files; it never changes anything else and never closes an issue."""
import json, os, re, subprocess, sys
import yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
import net_names, part_values
from net_names import NetNamesError

REPO = 'stefanskotte/amiga-board-view'
TITLES = ('Name: ', 'Part number: ')
FIELDS = {'Part (its reference)': 'net', 'Part number': 'number', 'Board': 'board', 'Net or part (its current name)': 'net', 'Suggested name': 'name', 'How do you know? (optional)': 'how', 'Note (optional)': 'note'}

def parse(body):
    """The answers of an issue form: {'board', 'net', 'name', 'how', 'note'}; '_No response_' and blanks are left out."""
    out = {}
    for m in re.finditer(r'^###\s+(.+?)\s*\n(.*?)(?=^###\s|\Z)', body or '', re.M | re.S):
        k, v = FIELDS.get(m.group(1).strip()), m.group(2).strip()
        if k and v and v != '_No response_': out[k] = v
    return out

def board_of(text, boards):
    """The board an answer names: the id in brackets the viewer fills in, else an exact id or name."""
    m = re.search(r'\(([a-z0-9-]+)\)\s*$', text or '')
    for c in ([m.group(1)] if m else []) + [(text or '').strip()]:
        for b in boards:
            if c.lower() in (b['id'], b['name'].lower()): return b['id']
    return None

def plan(issues, root=R, boards=None, data=None):
    """([(board id, file, key, entry, issue number)], [(issue number, why skipped)]), checked against the files as they
    would be with every earlier accepted entry added. boards ([{id, name}]) and data ({id: board data}) default to the
    manifests and build/boards.json."""
    mans = {}
    if boards is None:
        from manifest import load_boards
        mans = {m['id']: m for m in load_boards(root)}; boards = [{'id': m['id'], 'name': m['name']} for m in mans.values()]
    if data is None: data = {b['id']: b for b in json.load(open(os.path.join(root, 'build', 'boards.json'), encoding='utf8'))}
    cur = {}; add = []; skip = []
    def loaded(bid, f):
        if (bid, f) not in cur:
            p = os.path.join(root, 'boards', bid, f)
            cur[bid, f] = (yaml.safe_load(open(p, encoding='utf8')) if os.path.exists(p) else None) or {}
        return cur[bid, f]
    for i in sorted(issues, key=lambda x: x['number']):
        n, a = i['number'], parse(i.get('body'))
        if not a.get('name') and not a.get('number'): skip.append((n, 'no suggested name')); continue
        bid = board_of(a.get('board'), boards)
        if not bid: skip.append((n, f'unknown board "{a.get("board", "")}"')); continue
        d = data[bid]; key = (a.get('net') or '').strip(); refs = {p[0] for p in d['parts']}; how = f' ({a["how"]})' if a.get('how') else ''
        if a.get('number'):
            f = 'values.yaml'
            if key not in refs: skip.append((n, f'{bid}: "{key}" is not a part on this board')); continue
            y = loaded(bid, f); vals = y.get('values') or {}
            if key in vals: skip.append((n, f'{bid}: "{key}" already has a value in {f}')); continue
            e = {'value': a['number'], 'from': 'issues', 'issue': n, **({'how': a['how']} if a.get('how') else {})}
            try: part_values.check({'sources': {'issues': part_values.ISSUES}, 'values': {key: e}}, d, mans.get(bid) or {'id': bid}, data, {}, [], f'boards/{bid}/{f}')
            except part_values.PartValuesError as x: skip.append((n, str(x))); continue
            y['values'] = {**vals, key: e}; add.append((bid, f, key, e, n)); continue
        if key in refs: f = 'part_names.yaml'
        elif key in d['nets']: f = 'net_names.yaml'
        else: skip.append((n, f'{bid}: "{key}" is neither a net nor a part on this board')); continue
        y = loaded(bid, f)
        if key in y: skip.append((n, f'{bid}: "{key}" already has a name in {f}')); continue
        e = {'name': a['name'], 'src': f'issue #{n}' + how}
        trial = {**y, key: e}
        try:
            if f == 'part_names.yaml': net_names.check_parts(trial, refs, f'boards/{bid}/{f}')
            else: net_names.check(trial, d['nets'], f'boards/{bid}/{f}', net_names.nets_parts(d['parts']))
        except NetNamesError as x: skip.append((n, str(x))); continue
        y[key] = e; add.append((bid, f, key, e, n))
    return add, skip

def with_value(text, line):
    """A values.yaml with one more entry at the end of its values, and the source of suggested part numbers named."""
    y = yaml.safe_load(text) or {}
    if 'sources' not in y: text += 'sources:\n'
    if 'issues' not in (y.get('sources') or {}): text = re.sub(r'^sources:[^\n]*\n', lambda m: m[0] + '  issues: ' + yaml.safe_dump(part_values.ISSUES, default_flow_style=True, sort_keys=False, width=200), text, count=1, flags=re.M)
    if 'values' not in y: text += 'values:\n'
    text += '  ' + line; z = yaml.safe_load(text)
    if len(z['values']) != len(y.get('values') or {}) + 1 or 'issues' not in z['sources']: raise ValueError('values.yaml: "values" must be its last section')
    return text

def write(add, root=R):
    """Append each accepted entry to its file, leaving what is there as it is."""
    for bid, f, key, e, n in add:
        p = os.path.join(root, 'boards', bid, f)
        text = open(p, encoding='utf8').read() if os.path.exists(p) else ''
        if text and not text.endswith('\n'): text += '\n'
        line = yaml.safe_dump({key: e}, default_flow_style=None, sort_keys=False, allow_unicode=True, width=200)
        text = text + line if f != 'values.yaml' else with_value(text, line)
        with open(p, 'w', encoding='utf8') as h: h.write(text)

if __name__ == '__main__':
    args = sys.argv[1:]; dry = '--dry-run' in args
    if '--from' in args: issues = json.load(open(args[args.index('--from') + 1], encoding='utf8'))
    else: issues = json.loads(subprocess.run(['gh', 'issue', 'list', '-R', REPO, '--state', 'open', '--limit', '500',
                                              '--json', 'number,title,body'], check=True, capture_output=True, text=True).stdout)
    issues = [i for i in issues if i.get('title', 'Name: ').startswith(TITLES)]   # not by label: GitHub drops a form's label the repo does not have
    add, skip = plan(issues)
    for bid, f, key, e, n in add: print(f'#{n}: boards/{bid}/{f}: {key}: {e.get("name") or e["value"]} ({e.get("src") or e.get("how") or "no source given"})')
    for n, why in skip: print(f'#{n}: skipped: {why}')
    if not dry: write(add)
    print(f'{len(add)} added{" (dry run, nothing written)" if dry else ""}, {len(skip)} skipped. Review with git diff, then commit; the issues stay open.')
