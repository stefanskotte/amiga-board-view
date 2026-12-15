"""Write dist/Amiga-Board-View.html: the site's page with every board embedded, so it works from file:// with no network."""
import json, os

def make_offline(dist, data):
    index = json.load(open(os.path.join(data, 'index.json'), encoding='utf8'))
    boards = {b['id']: json.load(open(os.path.join(data, b['id'] + '.json'), encoding='utf8')) for b in index}
    blob = json.dumps({'index': index, 'boards': boards}, separators=(',', ':'), ensure_ascii=False).replace('</', '<\\/')
    h = open(os.path.join(dist, 'index.html'), encoding='utf8').read()
    i = h.index('<script')
    out = os.path.join(dist, 'Amiga-Board-View.html')
    with open(out, 'w', encoding='utf8') as f: f.write(h[:i] + '<script>window.ABV_DATA=' + blob + ';</script>' + h[i:])
    return out
