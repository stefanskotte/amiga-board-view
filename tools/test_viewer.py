"""Open the built viewer in headless Chrome and check it against today's behaviour:
every pad resolves to its own signal (exact counts), search, links in the address, the info panel, keys.
Usage: test_viewer.py           (opens the offline file dist/Amiga-Board-View.html from file://)
       test_viewer.py --serve   (serves dist/ over http on a free port, as the live site does)
       test_viewer.py URL       (for example a preview or the live site)"""
import functools, http.server, os, sys, threading
from playwright.sync_api import sync_playwright

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.makedirs(R + '/build/shots', exist_ok=True)
EXPECT = {'a4000': 5458, 'a500p': 4268, 'a2000': 7674}   # pads checked per board; must not change
GPL = 'https://www.gnu.org/licenses/gpl-3.0.html'

# Put each pad at the centre of the canvas and ask the app what is there.
PADS = """async id => { const a = window.__abv; await a.load(id); const m = a.model(), v = a.view(); let ok = 0; const bad = [];
  for (const s of [0, 1]) { a.setSide(s); for (const o of m.parts) for (const d of o.pads) { if (d.L != 2 && d.L != s) continue;
    v.k = .6; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; const h = a.hitPad(v.W / 2, v.H / 2);
    if (h && h.net == d.net) ok++; else bad.push(o.ref + '.' + d.n) } }
  a.setSide(0); a.fit(); return [ok, bad.length, bad.slice(0, 10)] }"""

srv = None
if len(sys.argv) > 1 and sys.argv[1] == '--serve':
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(type('Quiet', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None}), directory=R + '/dist'))
    threading.Thread(target=srv.serve_forever, daemon=True).start(); URL = f'http://127.0.0.1:{srv.server_address[1]}/'
else:
    URL = sys.argv[1] if len(sys.argv) > 1 else 'file://' + R + '/dist/Amiga-Board-View.html'
print('testing', URL)

fail, err = [], []
def open_page(browser, hash=''):
    g = browser.new_page(viewport={'width': 1400, 'height': 860})
    g.on('pageerror', lambda e: err.append(str(e)))
    g.on('console', lambda m: err.append(m.text) if m.type == 'error' else None)
    g.goto(URL.split('#')[0] + hash); g.wait_for_function('window.__abv && window.__abv.ready', timeout=30000)
    return g

def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond: fail.append(name)

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome')
    g = open_page(b)
    for bid, want in EXPECT.items():
        ok, nbad, bad = g.evaluate(PADS, bid)
        g.wait_for_timeout(300); g.screenshot(path=f'{R}/build/shots/{bid}.png')
        check(f'{bid}: pads ok {ok} (want {want}), bad {nbad} {bad}', ok == want and nbad == 0)

    g.evaluate("id => window.__abv.load(id)", 'a4000')
    g.fill('#s', '_KBRST'); g.click('#out .r >> nth=0'); g.wait_for_timeout(200)
    check('search _KBRST then click shows its 4 pins', g.inner_text('#out').startswith('_KBRST (4 pins)'))
    check('the address remembers the signal', 'signal=_KBRST' in g.evaluate('location.hash'))
    check('a4000 licence links to the GPL text', g.locator(f'#info a[href="{GPL}"]').count() == 1)
    check('a4000 links its design files', g.locator('#info a[href="https://github.com/Acill/A4000RevB"]').count() == 1)

    names = g.evaluate("() => window.__abv.model().data.nets.slice(1, 10)")
    for n in names: g.fill('#s', n); g.click(f'#out h2:has-text("Signals") ~ .r >> text="{n}"')
    shown = g.eval_on_selector_all('#out h2 > span:nth-child(2)', 'e => e.map(x => x.textContent.split(" (")[0])')
    check('a ninth signal drops the oldest one', len(shown) == 8 and names[0] not in shown and names[8] in shown)

    g.evaluate("id => window.__abv.load(id)", 'a500p')
    info = g.inner_text('#info')
    check('a500p info has no schematic link and no "null"', 'null' not in info and g.locator('#info a', has_text='chematic').count() == 0)

    g.click('#v'); g.keyboard.press('f')
    check('key f shows the bottom', g.get_attribute('#bot', 'aria-pressed') == 'true')
    g.keyboard.press('f')
    g.click('#s'); g.keyboard.type('f')
    check('typing f in search does not flip', g.get_attribute('#bot', 'aria-pressed') == 'false')
    g.close()

    g = open_page(b, '#board=a2000')
    check('#board=a2000 opens the A2000', g.input_value('#b') == 'a2000')
    g.close()
    g = open_page(b, '#board=a3000')
    check('#board=a3000 falls back to the first board with a notice', g.input_value('#b') == 'a4000' and 'Board a3000 not found' in g.inner_text('#out'))
    g.close()
    g = open_page(b, '#board=a4000&part=U152')
    check('#part=U152 opens that part', g.inner_text('#out').startswith('U152'))
    g.close()
    b.close()
if srv: srv.shutdown()
if err or fail: sys.exit(f'FAILED {fail} {err}')
print('all passed')
