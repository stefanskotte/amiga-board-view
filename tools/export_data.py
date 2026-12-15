"""Split build/boards.json into one file per board plus an index, for the viewer to load on demand.
Usage: export_data.py   (writes web/public/data/)"""
import json, os, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R + '/tools')
from manifest import load_boards
from licences import licence_url

META = ('id', 'name', 'kind', 'src', 'lic')

def export(root, out):
    B = {b['id']: b for b in json.load(open(os.path.join(root, 'build', 'boards.json'), encoding='utf8'))}
    os.makedirs(out, exist_ok=True)
    index = []
    for m in load_boards(root):
        b = B[m['id']]
        f = os.path.join(out, m['id'] + '.json')
        with open(f, 'w', encoding='utf8') as h:
            json.dump({'format': 1, 'id': m['id'], **{k: v for k, v in b.items() if k not in META}}, h, separators=(',', ':'), ensure_ascii=False)
        src = next(s for s in m['sources'] if s['name'] == m['layout']['source'])
        index.append(dict(id=m['id'], name=m['name'], kind=m['kind'], credit=m['credit'], licence=m['licence'],
                          licence_url=licence_url(m['licence']), source_url=src['url'],
                          schematic_url=m.get('schematic_url'), note=m.get('note'), bytes=os.path.getsize(f)))
    with open(os.path.join(out, 'index.json'), 'w', encoding='utf8') as h:
        json.dump(index, h, separators=(',', ':'), ensure_ascii=False)
    return index

if __name__ == '__main__':
    for b in export(R, os.path.join(R, 'web', 'public', 'data')): print(b['id'], round(b['bytes'] / 1e6, 2), 'MB')
