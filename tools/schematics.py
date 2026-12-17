"""Prepare schematic PDFs for the viewer: the PDF itself, unchanged (the viewer draws it with pdf.js), and the PDF's
own text layer as a word index with exact boxes (pdftotext -bbox, from Poppler).
Writes <out>/<id>.pdf and <out>/<id>.json (pages: w, h and words [text, x0, y0, x1, y1] in PDF points, y down)."""
import html, json, os, re, shutil, subprocess

PAGE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">(.*?)</page>', re.S)
WORD = re.compile(r'<word xMin="([-\d.]+)" yMin="([-\d.]+)" xMax="([-\d.]+)" yMax="([-\d.]+)">(.*?)</word>', re.S)
r1 = lambda v: round(float(v), 1)

def parse_words(bbox_html):
    return [{'w': r1(w), 'h': r1(h), 'words': [[html.unescape(t), r1(a), r1(b), r1(c), r1(d)] for a, b, c, d, t in WORD.findall(body)]}
            for w, h, body in PAGE.findall(bbox_html)]

def link_counts(refs, pages):
    """How many of the board's part references appear as a word on any sheet: (found, total)."""
    words = {w[0] for p in pages for w in p['words']}
    return sum(r in words for r in refs), len(refs)

def _run(*a): return subprocess.run(a, check=True, capture_output=True, text=True).stdout

EMPTY_INFO = re.compile(rb'/(Author|Subject|Keywords|Title|Creator|Producer) \(\)')

def hide_empty_info(pdf):
    """The PDF's bytes with each empty Info field's key renamed in place (same length, so no offset moves). Poppler 26's
    pdftotext -bbox aborts on an empty /Author or /Subject, which KiCad writes; this copy is only read for its words."""
    return EMPTY_INFO.sub(lambda m: m.group(0)[:-4] + b'x ()', pdf)

def _words(pdf):
    with open(pdf, 'rb') as f: b = f.read()
    h = hide_empty_info(b)
    if h == b: return _run('pdftotext', '-bbox', pdf, '-')
    tmp = pdf + '.words.pdf'
    try:
        with open(tmp, 'wb') as f: f.write(h)
        return _run('pdftotext', '-bbox', tmp, '-')
    finally: os.remove(tmp)

def convert(s, pdf, out, cache):
    """Copy the PDF unchanged to <out>/<id>.pdf and write its word index to <out>/<id>.json, reusing
    build/sch/<id>-<sha>.json when the same PDF was read before. Returns the page count."""
    c = os.path.join(cache, s['id'] + '-' + s['sha256'][:12] + '.json')
    if not os.path.exists(c):
        os.makedirs(cache, exist_ok=True)
        with open(c + '.part', 'w', encoding='utf8') as f: json.dump(parse_words(_words(pdf)), f, separators=(',', ':'), ensure_ascii=False)
        os.replace(c + '.part', c)
    pages = json.load(open(c, encoding='utf8'))
    shutil.copyfile(pdf, os.path.join(out, s['id'] + '.pdf'))
    meta = {k: s[k] for k in ('id', 'title', 'revision', 'licence', 'credit', 'credit_url')}
    with open(os.path.join(out, s['id'] + '.json'), 'w', encoding='utf8') as f:
        json.dump({**meta, 'pdf_url': s['url'], 'pages': pages}, f, separators=(',', ':'), ensure_ascii=False)
    return len(pages)
