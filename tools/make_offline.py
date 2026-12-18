"""Write dist/Amiga-Board-View.html: the site's page with every board embedded, so it works from file:// with no network."""
import json, os

def make_offline(dist, data):
    index = json.load(open(os.path.join(data, 'index.json'), encoding='utf8'))
    boards = {b['id']: json.load(open(os.path.join(data, b['id'] + '.json'), encoding='utf8')) for b in index}
    models = json.load(open(os.path.join(data, 'models.json'), encoding='utf8'))
    previews = {b['id']: json.load(open(os.path.join(data, 'preview', b['id'] + '.json'), encoding='utf8')) for b in index}   # the start page's drawings
    blob = json.dumps({'index': index, 'boards': boards, 'models': models, 'previews': previews}, separators=(',', ':'), ensure_ascii=False).replace('</', '<\\/')
    h = open(os.path.join(dist, 'index.html'), encoding='utf8').read()
    i = h.index('<script')
    out = os.path.join(dist, 'Amiga-Board-View.html')
    d3 = open(os.path.join(dist, '3d.js'), encoding='utf8').read()   # the 3D view and three.js; the site fetches it, here it is inside
    if '</script' in d3.lower(): raise ValueError('3d.js contains </script and cannot be put inside the page')
    with open(out, 'w', encoding='utf8') as f: f.write(h[:i] + '<script>window.ABV_DATA=' + blob + ';</script><script>/* 3D */' + d3 + '</script>' + h[i:])
    return out
