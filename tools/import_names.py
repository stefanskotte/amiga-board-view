"""Turn open "Name: ..." issues (the Name form, .github/ISSUE_TEMPLATE/name.yml) into proposed entries in
boards/<id>/net_names.yaml and part_names.yaml, for the owner to review and commit.

Usage: import_names.py              (reads open issues with gh whose title starts "Name: ", as the form fills it in)
       import_names.py --from F     (reads that JSON instead, as gh writes it)
       import_names.py --dry-run    (says what it would add, writes nothing)

Each entry gets src "issue #N (how they know)". Anything that fails validation (net_names.check / check_parts: an
unknown net or part, a passive, a split signal without "(from - to)", a name used twice ...) is skipped and the reason
printed. It only appends entries to those two files; it never changes anything else and never closes an issue."""
import json, os, re, subprocess, sys
import yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
import net_names
from net_names import NetNamesError

REPO = 'stefanskotte/amiga-board-view'
FIELDS = {'Board': 'board', 'Net or part (its current name)': 'net', 'Suggested name': 'name', 'How do you know? (optional)': 'how', 'Note (optional)': 'note'}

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
    if boards is None:
        from manifest import load_boards
        boards = [{'id': m['id'], 'name': m['name']} for m in load_boards(root)]
    if data is None: data = {b['id']: b for b in json.load(open(os.path.join(root, 'build', 'boards.json'), encoding='utf8'))}
    cur = {}; add = []; skip = []
    def loaded(bid, f):
        if (bid, f) not in cur:
            p = os.path.join(root, 'boards', bid, f)
            cur[bid, f] = (yaml.safe_load(open(p, encoding='utf8')) if os.path.exists(p) else None) or {}
        return cur[bid, f]
    for i in sorted(issues, key=lambda x: x['number']):
        n, a = i['number'], parse(i.get('body'))
        if not a.get('name'): skip.append((n, 'no suggested name')); continue
        bid = board_of(a.get('board'), boards)
        if not bid: skip.append((n, f'unknown board "{a.get("board", "")}"')); continue
        d = data[bid]; key = (a.get('net') or '').strip(); refs = {p[0] for p in d['parts']}
        if key in refs: f = 'part_names.yaml'
        elif key in d['nets']: f = 'net_names.yaml'
        else: skip.append((n, f'{bid}: "{key}" is neither a net nor a part on this board')); continue
        y = loaded(bid, f)
        if key in y: skip.append((n, f'{bid}: "{key}" already has a name in {f}')); continue
        e = {'name': a['name'], 'src': f'issue #{n}' + (f' ({a["how"]})' if a.get('how') else '')}
        trial = {**y, key: e}
        try:
            if f == 'part_names.yaml': net_names.check_parts(trial, refs, f'boards/{bid}/{f}')
            else: net_names.check(trial, d['nets'], f'boards/{bid}/{f}', net_names.nets_parts(d['parts']))
        except NetNamesError as x: skip.append((n, str(x))); continue
        y[key] = e; add.append((bid, f, key, e, n))
    return add, skip

def write(add, root=R):
    """Append each accepted entry to its file, leaving what is there as it is."""
    for bid, f, key, e, n in add:
        p = os.path.join(root, 'boards', bid, f)
        text = open(p, encoding='utf8').read() if os.path.exists(p) else ''
        if text and not text.endswith('\n'): text += '\n'
        text += yaml.safe_dump({key: e}, default_flow_style=None, sort_keys=False, allow_unicode=True, width=200)
        with open(p, 'w', encoding='utf8') as h: h.write(text)

if __name__ == '__main__':
    args = sys.argv[1:]; dry = '--dry-run' in args
    if '--from' in args: issues = json.load(open(args[args.index('--from') + 1], encoding='utf8'))
    else: issues = json.loads(subprocess.run(['gh', 'issue', 'list', '-R', REPO, '--state', 'open', '--limit', '500',
                                              '--json', 'number,title,body'], check=True, capture_output=True, text=True).stdout)
    issues = [i for i in issues if i.get('title', 'Name: ').startswith('Name: ')]   # not by label: GitHub drops a form's label the repo does not have
    add, skip = plan(issues)
    for bid, f, key, e, n in add: print(f'#{n}: boards/{bid}/{f}: {key}: {e["name"]} ({e["src"]})')
    for n, why in skip: print(f'#{n}: skipped: {why}')
    if not dry: write(add)
    print(f'{len(add)} added{" (dry run, nothing written)" if dry else ""}, {len(skip)} skipped. Review with git diff, then commit; the issues stay open.')
