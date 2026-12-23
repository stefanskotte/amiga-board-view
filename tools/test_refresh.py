"""Refresh the page in headless Chrome and check that everything on screen comes back (web/src/resume.ts), that a link still
shows what the link says, and that the mouse over a part shows its value. The chat's own refresh is in test_chat.py.
Usage: test_refresh.py [--serve | URL]   (as test_viewer.py)"""
import os, sys
from playwright.sync_api import sync_playwright
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if len(sys.argv) > 1 and sys.argv[1] == '--serve':
    from site_server import serve
    URL = serve(R + '/dist', rules=False)
else: URL = sys.argv[1] if len(sys.argv) > 1 else 'file://' + R + '/dist/Amiga-Board-View.html'
SITE = not URL.startswith('file:'); print('testing', URL)
fail, err = [], []
def check(what, ok): print('ok   ' if ok else 'FAIL ', what); ok or fail.append(what)
READY = 'window.__abv && window.__abv.ready'
VIEW = '(() => { const v = window.__abv.view(); return [v.k, ...v.toBoard(v.W / 2, v.H / 2)] })()'
near = lambda a, b, t: len(a) == len(b) and all(abs(x - y) <= t for x, y in zip(a, b))
def ready(g): g.wait_for_function(READY, timeout=60000); g.wait_for_timeout(400)
def refresh(g): g.reload(); ready(g)

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome')
    def tab(hash='', ctx=None, **k):
        g = (ctx or b.new_context(viewport={'width': 1400, 'height': 860}, **k)).new_page()
        g.on('pageerror', lambda e: err.append(str(e))); g.on('console', lambda m: m.type == 'error' and err.append(m.text))
        g.goto(URL.split('#')[0] + hash); ready(g); return g
    flip = lambda g, i: g.evaluate("i => { const e = document.getElementById(i); e.checked = !e.checked; e.dispatchEvent(new Event('change')) }", i)
    on = lambda g, *ids: [g.evaluate(f"document.getElementById('{i}').checked") for i in ids]

    # ---- 2D: view, switches, panel, open signal, search
    g = tab('#board=a600-r2a&signal=_RST&signal=_HLT'); ctx = g.context
    g.mouse.move(500, 400); g.mouse.wheel(0, -500); g.wait_for_timeout(500); g.mouse.down(); g.mouse.move(420, 470, steps=4); g.mouse.up(); g.wait_for_timeout(300)
    was = on(g, 'lab', 'oth', 'mrk', 'not')
    for i in ('lab', 'oth', 'mrk', 'not'): flip(g, i)
    g.evaluate("document.getElementById('info').open = true"); v = g.evaluate(VIEW)
    refresh(g); check(f'2D: zoom and place come back ({v}, {g.evaluate(VIEW)})', near(v, g.evaluate(VIEW), 2) and abs(v[0] - g.evaluate(VIEW)[0]) < 1e-6)
    check('the Layers switches come back', on(g, 'lab', 'oth', 'mrk', 'not') == [not x for x in was]); check('Source and licence stays open', g.evaluate("document.getElementById('info').open"))
    check('the followed signals are still there', g.url.count('signal=') == 2)
    refresh(g); check('a second refresh changes nothing', near(v, g.evaluate(VIEW), 2) and on(g, 'lab') == [not was[0]])
    g.click('#nbtn'); refresh(g); check('the panel comes back on Notes', g.is_visible('#notes') and g.get_attribute('#tabn', 'aria-selected') == 'true')
    g.click('#pbtn') if g.evaluate("document.body.classList.contains('pane')") else None; closed = not g.evaluate("document.body.classList.contains('pane')")
    refresh(g); check('a closed panel stays closed', closed and not g.evaluate("document.body.classList.contains('pane')"))
    g.fill('#s', 'U1'); g.wait_for_timeout(200); rows = g.locator('#out .r').count(); refresh(g)
    check(f'the search and its {rows} results come back', g.input_value('#s') == 'U1' and rows > 0 and g.locator('#out .r').count() == rows)

    # ---- a note being written is not lost
    n = len(g.evaluate('window.__abv.notes().all()')); g.fill('#s', ''); g.mouse.move(450, 400); g.locator('#c').focus(); g.keyboard.press('n'); g.wait_for_selector('#qte'); g.keyboard.type('half a thought')
    refresh(g); check('a note being written is saved', [x['text'] for x in g.evaluate('window.__abv.notes().all()')][n:] == ['half a thought'])

    # ---- a part with its trail, and the list's scroll
    g.goto(URL.split('#')[0] + '#board=a600-r2a&part=U1'); g.wait_for_timeout(500); g.evaluate("document.getElementById('out').scrollTop = 160"); g.wait_for_timeout(100); y = g.evaluate("document.getElementById('out').scrollTop")
    refresh(g); check(f'the open part and the scroll of its list ({y})', 'part=U1' in g.url and y > 0 and abs(g.evaluate("document.getElementById('out').scrollTop") - y) < 3)

    g.goto(URL.split('#')[0] + '#board=a600-r2a&part=CN9'); g.wait_for_selector('#out .pv'); g.click('#out .pv button >> nth=1'); refresh(g)
    check('a port seen from behind stays seen from behind', g.get_attribute('#out .pv button >> nth=1', 'aria-pressed') == 'true')

    # ---- a link shows what the link says, in this tab and in another
    v = g.evaluate(VIEW); g.goto('about:blank'); g.goto(URL.split('#')[0] + '#board=a600-r2a&part=U2'); ready(g)
    check('another address in the same tab is not put back to the old place', 'part=U2' in g.url and not near(v, g.evaluate(VIEW), 2))
    h = tab('#board=a600-r2a', ctx); check('a new tab starts with its own switches', on(h, 'lab') == [was[0]]); h.close()

    # ---- the mouse over a part shows its value; one with none says so
    if SITE:
        g.goto('about:blank'); g.goto(URL.split('#')[0] + '#board=a600-r2a'); ready(g)
    HOVER = """want => { const a = window.__abv, m = a.model(), v = a.view(); a.setSide(0)
      for (const o of m.parts) { if (o.side || !/^[RC]\\d/.test(o.ref) || !!o.val !== want) continue
        const x = (o.bb[0] + o.bb[2]) / 2, y = (o.bb[1] + o.bb[3]) / 2; v.k = 1; v.ox = v.W / 2 - x * v.sx; v.oy = v.H / 2 - y; a.redraw()
        if (!a.hitPad(v.W / 2, v.H / 2)) { const r = document.getElementById('c').getBoundingClientRect(); return [o.ref, o.val, r.x + v.W / 2, r.y + v.H / 2] } } return null }"""
    for want in (True, False):
        q = g.evaluate(HOVER, want); g.wait_for_timeout(200); g.mouse.move(q[2] + 60, q[3] + 60); g.mouse.move(q[2], q[3]); g.wait_for_timeout(200)
        t = g.inner_text('#tip') if g.is_visible('#tip') else ''
        check(f'the mouse over {q[0]} shows what it is: {t!r}', t.startswith(q[0]) and (q[1] in t if want else 'no value' in t.lower()))
    g.context.close()

    # ---- 3D: the camera, the turn, layers apart, Parts
    g = tab('#board=a600-r2a&view=3d'); g.wait_for_function('window.__abv.d3() && window.__abv.d3().open', timeout=30000); g.wait_for_timeout(800)
    g.click('#t3turn'); g.wait_for_timeout(600); g.mouse.move(500, 400); g.mouse.down(); g.mouse.move(620, 440, steps=6); g.mouse.up(); g.mouse.wheel(0, -300); g.wait_for_timeout(1200)
    g.evaluate("(() => { const e = document.getElementById('t3apart'); e.value = '40'; e.dispatchEvent(new Event('input')) })()"); flip(g, 't3parts'); g.wait_for_timeout(500)
    CAM = '(() => { const c = window.__abv.d3cam(); return [...c.eye, ...c.at, c.turn, c.turnTo] })()'; c = g.evaluate(CAM)
    refresh(g); g.wait_for_function('window.__abv.d3() && window.__abv.d3().open', timeout=30000); g.wait_for_timeout(500); d = g.evaluate(CAM)
    check(f'3D: the camera comes back ({[round(x, 1) for x in c]}, {[round(x, 1) for x in d]})', near(c, d, .5)); s = g.evaluate('window.__abv.d3()')
    check('layers apart and Parts come back', abs(s['spread'] - .4) < .01 and not g.is_checked('#t3parts')); g.context.close()

    # ---- schematic beside the board, and one on its own (site only)
    if SITE:
        g = tab('#board=a600-r2a&part=U1&sheet=5'); g.wait_for_timeout(1500); bx = g.locator('#sc').bounding_box(); g.fill('#sfind', 'RST'); g.wait_for_timeout(400)
        g.mouse.move(bx['x'] + bx['width'] / 2, bx['y'] + bx['height'] / 2); g.mouse.wheel(0, -300); g.wait_for_timeout(700); W = '(() => { const w = window.__abv.schWhere(); return [w.k, w.x, w.y] })()'; w, u = g.evaluate(W), g.url
        refresh(g); g.wait_for_timeout(800); check(f'the sheet, its zoom and place ({w}, {g.evaluate(W)})', g.url == u and near(w, g.evaluate(W), 1)); check('the text looked for on the sheets', g.input_value('#sfind') == 'RST'); g.context.close()

    # ---- the start page, and a phone
    g = tab('', b.new_context(viewport={'width': 390, 'height': 700}, is_mobile=True, has_touch=True)); g.evaluate("document.getElementById('home').scrollTop = 300"); y = g.evaluate("document.getElementById('home').scrollTop"); refresh(g)
    check(f'the start page keeps its place ({y})', g.evaluate('window.__abv.home()') and y > 0 and abs(g.evaluate("document.getElementById('home').scrollTop") - y) < 3); g.context.close()
    # ---- what was kept is broken: the page still opens
    g = tab('#board=a600-r2a'); g.evaluate("sessionStorage.setItem('abv-resume', '{')"); g.add_init_script("sessionStorage.setItem('abv-resume', '{\"hash\":\"#board=a600-r2a\",\"view\":7,\"trail\":[null],\"scroll\":3}')")
    refresh(g); check('broken storage does no harm', g.evaluate("window.__abv.model().data.id") == 'a600-r2a'); g.context.close()
    b.close()
if err or fail: sys.exit(f'FAILED {fail} {err[:5]}')
print('all passed')
