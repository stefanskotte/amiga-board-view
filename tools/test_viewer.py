"""Open the built viewer in headless Chrome and check it against today's behaviour:
every pad resolves to its own signal (exact counts), search, links in the address, the info panel, keys.
Usage: test_viewer.py           (opens the offline file dist/Amiga-Board-View.html from file://)
       test_viewer.py --serve   (serves dist/ over http on a free port, as the live site does)
       test_viewer.py URL       (for example a preview or the live site)"""
import functools, http.server, os, re, sys, threading, urllib.parse
from playwright.sync_api import sync_playwright

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.makedirs(R + '/build/shots', exist_ok=True)
EXPECT = {'a4000': 5458, 'a500p': 4268, 'a2000': 7674,   # pads checked per board; must not change
          'rea1200-r10': 3573, 'rea1200-r11': 3567, 'rea1200-r12': 3568, 'rea1200-r14': 3536, 'rea1200-r141': 3536, 'rea1200-r15': 3632,
          'rea1200-r17': 3526, 'a1200-clone': 3248, 'rea3000': 10072, 'rea4000cr': 5620, 'recd32': 2357}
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
def open_page(browser, hash='', size=(1400, 860), **kw):
    g = browser.new_page(viewport={'width': size[0], 'height': size[1]}, **kw)
    g.on('pageerror', lambda e: err.append(str(e)))
    g.on('console', lambda m: err.append(m.text) if m.type == 'error' and 'net::ERR_FAILED' not in m.text else None)   # ERR_FAILED: the downloads the test aborts on purpose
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
    check('Source and licence starts collapsed', g.evaluate("!document.getElementById('info').open") and g.is_visible('#info summary'))
    g.click('#info summary'); check('opening Source and licence shows the source', g.is_visible('#info a[href="https://github.com/Acill/A4000RevB"]'))
    check('a4000 licence links to the GPL text', g.locator(f'#info a[href="{GPL}"]').count() == 1)
    check('a4000 links its design files', g.locator('#info a[href="https://github.com/Acill/A4000RevB"]').count() == 1)

    names = g.evaluate("() => window.__abv.model().data.nets.slice(1, 10)")
    for n in names: g.fill('#s', n); g.click(f'#out h2:has-text("Signals") ~ .r >> text="{n}"')
    shown = g.eval_on_selector_all('#out h2 > span:nth-child(2)', 'e => e.map(x => x.textContent.split(" (")[0])')
    check('a ninth signal drops the oldest one', len(shown) == 8 and names[0] not in shown and names[8] in shown)

    g.evaluate("id => window.__abv.load(id)", 'a500p')
    info = g.text_content('#info')
    check('a500p info has no schematic link and no "null"', 'null' not in info and g.locator('#info a', has_text='chematic').count() == 0)

    g.click('#v'); g.keyboard.press('f')
    check('key f shows the bottom', g.get_attribute('#bot', 'aria-pressed') == 'true')
    g.keyboard.press('f')
    g.click('#s'); g.keyboard.type('f')
    check('typing f in search does not flip', g.get_attribute('#bot', 'aria-pressed') == 'false')
    g.close()

    g.close()

    # ---- links: fallbacks, unknowns, side, case
    g = open_page(b, '#board=a3000&part=U152&signal=_KBRST')
    o = g.inner_text('#out')
    h = g.evaluate('location.hash')
    check('a missing board does not apply its part or signals to the fallback board', 'Board a3000 not found' in o and 'signal=' not in h and 'part=' not in h and not g.evaluate('window.__abv.model() && document.querySelector("#out .chips, #out h2 .sw")'))
    g.close()
    g = open_page(b, '#board=a4000&part=U999&signal=NOPE')
    o = g.inner_text('#out')
    check('an unknown part and signal are named in a notice', 'Part U999 not found' in o and 'Signal NOPE not found' in o)
    g.close()
    g = open_page(b, '#board=A4000&part=u152&side=bottom')
    check('board and part names in links ignore case', g.input_value('#b') == 'a4000' and g.inner_text('#out').startswith('U152'))
    check('side=bottom in a link opens the bottom', g.get_attribute('#bot', 'aria-pressed') == 'true')

    # ---- part view stays while following its pins
    g.click('#out h2:has-text("Pins") ~ .r:not(.st) >> nth=0'); g.wait_for_timeout(100)
    h = g.evaluate('location.hash')
    check('clicking a pin keeps the part open and adds its signal', g.inner_text('#out').startswith('U152') and 'part=U152' in h and 'signal=' in h)
    g.click('#bot')
    check('the address keeps the side', 'side=bottom' in g.evaluate('location.hash'))
    g.click('#b'); g.select_option('#b', 'a500p'); g.wait_for_function('window.__abv.model().data.id == "a500p"')
    check('switching boards keeps the side', g.get_attribute('#bot', 'aria-pressed') == 'true')
    g.close()

    # ---- a pasted link replaces the selection
    g = open_page(b, '#board=a4000&signal=A1&signal=A2')
    g.evaluate("location.hash = '#board=a4000&signal=_KBRST'")
    js = '() => [...document.querySelectorAll("#out h2 > span:nth-child(2)")].map(x => x.textContent.split(" (")[0])'
    try: g.wait_for_function(f'({js})().join() == "_KBRST"', timeout=5000)
    except Exception: print('  state:', g.evaluate(js), g.evaluate('location.hash'), g.inner_text('#out')[:200].replace('\n', ' | '))
    check('a pasted link replaces the shown signals', g.evaluate(js) == ['_KBRST'])
    # the app writing the address (here: pressing Top) just as a link is pasted must not throw the link away
    g.evaluate("location.hash = '#board=a4000&signal=_RESET'; document.getElementById('top').click()")
    try: g.wait_for_function(f'({js})().join() == "_RESET"', timeout=3000)
    except Exception: pass
    check('a link pasted while the app updates the address still applies', g.evaluate(js) == ['_RESET'])
    g.evaluate("location.hash = '#board=a4000&signal=_KBRST'"); g.wait_for_function(f'({js})().join() == "_KBRST"', timeout=5000)

    # ---- search: families, keyboard
    g.fill('#s', '74F244')
    check('74F244 finds the A4000 74FCT244T parts', '74FCT244T' in g.inner_text('#out'))
    check('search results are announced', 'part' in g.inner_text('#status'))
    g.fill('#s', 'U152'); g.press('#s', 'Enter'); g.wait_for_timeout(100)
    check('Enter opens the top result', g.inner_text('#out').startswith('U152'))
    g.fill('#s', 'U15'); g.press('#s', 'ArrowDown')
    check('ArrowDown moves into the results', g.evaluate("document.activeElement.classList.contains('r')"))
    g.focus('#s'); g.keyboard.press('Escape')
    check('Escape clears the search', g.input_value('#s') == '')
    g.evaluate('window.__abv.fit()'); k0 = g.evaluate('window.__abv.view().k')
    g.focus('#c'); g.keyboard.press('+'); k1 = g.evaluate('window.__abv.view().k')
    ox0 = g.evaluate('window.__abv.view().ox'); g.keyboard.press('ArrowLeft'); ox1 = g.evaluate('window.__abv.view().ox')
    g.keyboard.press('0'); k2 = g.evaluate('window.__abv.view().k')
    check('the board takes keys: + zooms, arrows pan, 0 fits', k1 > k0 and ox1 != ox0 and abs(k2 - k0) < 1e-9)
    g.keyboard.press('/')
    check('/ goes to search', g.evaluate("document.activeElement.id") == 's')

    # ---- controls
    g.click('#clr')
    check('Clear signals is disabled when nothing is shown', g.is_disabled('#clr') and 'Clear signals' in g.inner_text('#clr'))
    k0 = g.evaluate('window.__abv.view().k'); g.click('#zin'); k1 = g.evaluate('window.__abv.view().k'); g.click('#zfit')
    check('on-screen zoom buttons work', k1 > k0 and g.locator('#zout').count() == 1)
    g.click('#about')
    d = g.inner_text('#aboutd')
    check('About names every board and how to report an error', all(n in d for n in ('A4000', 'A500+', 'A2000')) and g.locator('#aboutd a[href*="issues"]').count() >= 1)
    offline = URL.startswith('file:')
    check('About offers the offline file on the site only', (g.locator('#aboutd a[href="Amiga-Board-View.html"]').count() == 1) != offline)
    g.keyboard.press('Escape')
    check('a Copy link button is there', g.locator('#copy').count() == 1)
    g.fill('#s', '_KBRST'); g.click('#out .r >> nth=0'); g.wait_for_timeout(100)
    check('signal rows say which side each pin is on', any(w in g.inner_text('#out') for w in ('top', 'bottom', 'through-hole')))
    g.close()

    # ---- touch: first tap shows the pin, the button follows it
    g = open_page(b, '#board=a4000', size=(820, 1180), has_touch=True, is_mobile=True)
    pos = g.evaluate("""() => { const a = window.__abv, m = a.model(), v = a.view(), d = m.parts.find(p => p.ref == 'U152').pads[0];
      v.k = .6; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; a.redraw(); const r = document.getElementById('c').getBoundingClientRect();
      return [r.left + v.W / 2, r.top + v.H / 2] }""")
    g.touchscreen.tap(*pos); g.wait_for_timeout(150)
    check('a tap shows the pin card without following the signal', g.is_visible('#tip') and 'U152' in g.inner_text('#tip') and not g.evaluate("location.hash.includes('signal=')"))
    g.click('#tip button'); g.wait_for_timeout(100)
    check('the card button follows the signal', g.evaluate("location.hash.includes('signal=')"))
    g.close()

    # ---- the sidebar: full height on a desktop, an icon rail when collapsed, remembered
    g = open_page(b, '#board=a4000')
    nb, vb = g.locator('#side').bounding_box(), g.locator('#v').bounding_box()
    check(f'desktop: the controls are a full-height sidebar and the board starts at the top ({nb["height"]:.0f} px, board top {vb["y"]:.0f})', nb['height'] >= 850 and vb['y'] < 2 and g.is_visible('#b') and g.is_visible('#oth'))
    th = g.evaluate("() => { const t = document.getElementById('top'), b = getComputedStyle(t).backgroundColor; return [getComputedStyle(document.documentElement).getPropertyValue('--color-primary').trim(), t.classList.contains('btn'), b] }")
    check(f'the controls are daisyUI, in the viewer theme (primary {th[0]}, pressed Top {th[2]})', th[0] == '#f0b35a' and th[1] and th[2] == 'rgb(240, 179, 90)')
    g.click('#about'); g.wait_for_timeout(200)
    bk = g.evaluate("getComputedStyle(document.querySelector('#aboutd .modal-backdrop button')).backgroundColor")
    check('About opens as a modal that dims the board instead of hiding it', g.is_visible('#aboutd .modal-box') and bk in ('rgba(0, 0, 0, 0)', 'transparent'))
    g.keyboard.press('Escape'); g.wait_for_timeout(150)
    g.click('#sbtog'); g.wait_for_timeout(200)
    rb, vb2 = g.locator('#side').bounding_box(), g.locator('#v').bounding_box()
    check(f'the menu button collapses it to an icon rail ({rb["width"]:.0f} px) and the board gets the room', rb['width'] <= 64 and vb2['width'] > vb['width'] + 100 and not g.is_visible('#b') and g.is_visible('#schb') and g.is_visible('#copy') and g.get_attribute('#sbtog', 'aria-expanded') == 'false')
    k = g.evaluate('window.__abv.view().W')
    check('the board canvas follows the new width', k > vb['width'] + 100)
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(200)
    check('the rail is remembered after a reload', g.locator('#side').bounding_box()['width'] <= 64)
    g.click('#bic'); g.wait_for_timeout(200)
    check('the board icon on the rail opens the sidebar at the board picker', g.is_visible('#b') and g.evaluate("document.activeElement.id") == 'b')
    g.close()

    # ---- phone: the board gets the room
    g = open_page(b, '#board=a4000', size=(390, 844), has_touch=True, is_mobile=True)
    hh = g.evaluate("document.getElementById('side').getBoundingClientRect().height")
    check(f'phone: the controls fold into a slim top bar ({hh:.0f}px)', hh <= 56 and g.is_visible('#b') and not g.is_visible('#lay') and not g.is_visible('#schb'))
    g.evaluate("id => window.__abv.load(id)", 'rea1200-r17'); g.wait_for_timeout(300)
    hh = g.evaluate("document.getElementById('side').getBoundingClientRect().height")
    check(f'phone: the copper-only banner sits on the board, the bar stays slim ({hh:.0f}px)', hh <= 56 and g.is_visible('#copper') and 'not proof' in g.inner_text('#copper'))
    g.evaluate("id => window.__abv.load(id)", 'a4000'); g.wait_for_timeout(300)
    g.click('#sbtog'); g.wait_for_timeout(200)
    check('phone: the menu button shows the other controls and the layer switches', g.is_visible('#lay') and g.is_visible('#schb') and g.is_visible('#about'))
    g.keyboard.press('Escape'); g.wait_for_timeout(200)
    check('phone: Escape closes them again', not g.is_visible('#lay'))
    g.close()

    # ---- loading: slow and failed downloads (site only; the offline file never downloads)
    if not offline:
        held = []
        g = open_page(b, '#board=a4000')
        g.route('**/data/a2000.json', held.append)            # hold the download until released below
        g.select_option('#b', 'a2000'); g.fill('#s', 'U1'); g.wait_for_timeout(100)
        check('typing while a board loads does not show the old board', 'Loading' in g.inner_text('#out'))
        held.pop().continue_()
        g.wait_for_function('window.__abv.model().data.id == "a2000"', timeout=10000); g.wait_for_timeout(100)
        check('the new board arrives with its own link', 'board=a2000' in g.evaluate('location.hash'))
        g.close()

        g = open_page(b, '#board=a4000')
        g.route('**/data/a2000.json', lambda r: r.abort())
        g.select_option('#b', 'a2000'); g.wait_for_timeout(500)
        st = g.evaluate("[window.__abv.model().data.id, document.getElementById('b').value, location.hash]")
        check('a failed download keeps the board you had, named as such', st[0] == 'a4000' and st[1] == 'a4000' and 'board=a4000' in st[2] and 'Could not load' in g.inner_text('#out'))
        g.close()

        g = open_page(b, '#board=a4000')
        g.route('**/data/a2000.json', held.append)
        g.select_option('#b', 'a2000'); g.wait_for_timeout(100); g.select_option('#b', 'a500p')
        g.wait_for_function('window.__abv.model().data.id == "a500p"', timeout=10000)
        held.pop().abort(); g.wait_for_timeout(300)
        check('an older failed download does not overwrite a newer board', g.evaluate('window.__abv.model().data.id') == 'a500p' and 'Could not load' not in g.inner_text('#out'))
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
    # ---- star view
    def star_py(d, all_):
        """Independent of the viewer: for each part, the other parts sharing a known net, and how many nets."""
        power = set(d.get('power', [])); on = {}
        for o in d['parts']:
            for pad in o[3]:
                if pad[8] >= 0: on.setdefault(pad[8], set()).add(o[0])
        out = {}
        for o in d['parts']:
            nets = {pad[8] for pad in o[3] if pad[8] >= 0 and (all_ or pad[8] not in power)}
            c = {}
            for n in nets:
                for r in on[n] - {o[0]}: c.setdefault(r, set()).add(d['nets'][n])
            out[o[0]] = c
        return out
    g = open_page(b)
    for bid in EXPECT:
        g.evaluate("id => window.__abv.load(id)", bid)
        d = g.evaluate("() => window.__abv.model().data")
        for all_ in (False, True):
            got = {k: {r: set(ns) for r, ns in v} for k, v in g.evaluate("a => window.__abv.starAll(a)", all_).items()}
            check(f'{bid}: star of every part matches the data ({"with" if all_ else "without"} power)', got == star_py(d, all_))
        if d.get('copper_only'): check(f'{bid}: the inner-plane nets are left out by default', len(d.get('power', [])) >= 1 and d['power'] == d.get('plane_nets'))
        else: check(f'{bid}: power and ground are named for the board', len(d.get('power', [])) >= 6)

    # ---- a copper-only board from Sprint-Layout and Gerbers
    g = open_page(b, '#board=rea1200-r17&part=U8')
    o = g.inner_text('#out')
    check('Sprint board: the banner says connections come from copper only', g.is_visible('#copper') and 'not proof' in g.inner_text('#copper'))
    check('Sprint board: pads, never pins, with the file-order note', 'Pads (44)' in o and 'not by pin' in o and 'Pin ' not in o and '44 pads' in o)
    check('Sprint board: the switch names inner-plane nets, not power and ground', 'Include inner-plane nets' in o and 'power and ground' not in o)
    g.click('#out .r:has-text("Pad 3") >> nth=0'); g.wait_for_timeout(100); o = g.inner_text('#out')
    check('Sprint board: choosing a pad says pad', 'Only pad 3' in o and 'pin=3' in g.evaluate('location.hash'))
    g.close()
    WORDS = """() => [document.body.innerText, ...[...document.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label'))].join('\\n').replace(/pin or pad|no pin numbers|not by pin/g, '')"""
    g = open_page(b, '#board=rea1200-r17&part=U8&pin=3'); t1 = g.evaluate(WORDS)
    net = g.evaluate("() => { const m = window.__abv.model(); return m.data.nets[m.parts.find(p => p.ref === 'U8').pads[2].net] }"); g.close()
    g = open_page(b, '#board=rea1200-r17&signal=' + urllib.parse.quote(net)); t2 = g.evaluate(WORDS)
    check('Sprint board: no "pin" with a pad chosen or its signal listed', 'pad 3' in t1 and 'U8 pad 3' in t2 and not re.search(r'\bpins?\b', t1 + t2, re.I))
    g.evaluate("id => window.__abv.load(id)", 'a4000'); g.wait_for_timeout(300)
    check('a KiCad board has no copper-only banner', not g.is_visible('#copper'))
    g.close()
    g = open_page(b, '#board=a4000&part=U150')
    s0 = g.evaluate('window.__abv.star()')
    check('U150 opens with star lines and a list of connected parts', s0 and len(s0['dests']) > 50 and 'Connected parts (' + str(len(s0['dests'])) + ')' in g.inner_text('#out'))
    check('the list says power and ground are left out', 'Left out: +5V, GND.' in g.inner_text('#out'))
    check('the most connected part is listed first', g.inner_text('#out .r.st >> nth=0').startswith(s0['dests'][0][0]))
    g.check('#stp'); n1 = len(g.evaluate('window.__abv.star()')['dests'])
    check('Include power and ground adds parts', n1 > len(s0['dests'])); g.uncheck('#stp')
    g.uncheck('#stl'); check('Show lines off hides the lines, keeps the list', g.evaluate('window.__abv.star()') is None and g.locator('#out .r.st').count() > 0); g.check('#stl')
    pt = g.evaluate("""() => { const a = window.__abv, v = a.view(), m = a.model(), s = a.star(), P = r => m.parts.find(p => p.ref === r)
      const c = p => v.toScreen((p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2), A = c(P(s.from))
      for (const [r] of s.dests) { const B = c(P(r)); for (let t = 0.35; t < 0.9; t += 0.05) { const x = A[0] + t * (B[0] - A[0]), y = A[1] + t * (B[1] - A[1])
        if (x > 20 && y > 20 && x < v.W - 60 && y < v.H - 20 && !a.hitPad(x, y, 4) && a.hitTrack(x, y) < 0) return [x, y] } } return null }""")
    page = lambda q: (q[0] + g.evaluate("document.getElementById('c').getBoundingClientRect().left"), q[1] + g.evaluate("document.getElementById('c').getBoundingClientRect().top"))
    if pt:
        pt = page(pt); g.mouse.move(*pt); g.wait_for_timeout(100); hot = g.evaluate('window.__abv.star().hot')
        check('hovering a star line names both parts and the shared signals', g.is_visible('#tip') and 'U150 →' in g.inner_text('#tip') and 'signal' in g.inner_text('#tip') and hot)
        g.mouse.click(*pt); g.wait_for_timeout(100)
        check('clicking a star line opens the part at its end', g.inner_text('#out').startswith(hot))
    else: check('found a point on a star line away from pads', False)
    g.goto(URL.split('#')[0] + '#board=a4000&part=U150'); g.wait_for_timeout(300)
    g.click('#out .r:has-text("Pin 10") >> nth=0'); g.wait_for_timeout(100)
    s1 = g.evaluate('window.__abv.star()')
    check('a pin row narrows the star to that pin', 'pin=10' in g.evaluate('location.hash') and 0 < len(s1['dests']) < len(s0['dests']) and all(n == 1 for _, n in s1['dests']))
    g.click('#out button:has-text("Show all pins")')
    check('Show all pins brings the whole star back', len(g.evaluate('window.__abv.star()')['dests']) == len(s0['dests']) and 'pin=' not in g.evaluate('location.hash'))
    g = open_page(b, '#board=a4000&part=U150&pin=10')
    check('a link with a pin opens the narrowed star', 'Only pin 10 (' in g.inner_text('#out') and g.evaluate('window.__abv.star()')['dests'] == s1['dests'])
    g.click('#out h2 button:has-text("Close")'); g.fill('#s', 'U150'); g.press('#s', 'Enter'); g.wait_for_timeout(100)
    check('Close forgets the chosen pin', 'Only pin' not in g.inner_text('#out') and 'pin=' not in g.evaluate('location.hash'))
    g = open_page(b, '#board=a4000&part=U150&pin=999')
    check('an unknown pin is named, and the whole star is shown', 'Pin 999 not found on U150.' in g.inner_text('#out') and len(g.evaluate('window.__abv.star()')['dests']) == len(s0['dests']))
    cap = g.evaluate("""() => { const s = window.__abv.starAll(false), m = window.__abv.model(), P = new Set(m.data.power)
      return m.parts.find(p => !s[p.ref].length && p.pads.some(d => P.has(d.net)) && p.pads.every(d => d.net < 0 || P.has(d.net)))?.ref }""")
    g = open_page(b, '#board=a4000&part=' + cap)
    check(f'{cap}, with only power pins, says why it has no lines', 'are power or ground' in g.inner_text('#out'))

    g = open_page(b, '#board=a4000&part=U150')
    on = g.evaluate("""() => { const a = window.__abv, v = a.view(), m = a.model(), P = r => m.parts.find(p => p.ref === r)
      return a.star().dests.slice(0, 8).every(([r]) => { const p = P(r), [x, y] = v.toScreen((p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2); return x >= 0 && y >= 0 && x <= v.W && y <= v.H }) }""")
    check('a part opens with its most connected parts in view', on)
    c = g.evaluate("() => { const a = window.__abv, v = a.view(), p = a.model().parts.find(p => p.ref === 'U150'); return v.toScreen((p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2 + 300) }")
    g.mouse.click(*page(c)); g.wait_for_timeout(100)
    check('a click inside the open part does not open another part', g.inner_text('#out').startswith('U150'))
    g.check('#stp'); first = g.evaluate('window.__abv.star().dests[0][0]')
    g.click('#out .r.st >> nth=0'); g.wait_for_timeout(100)
    check('opening a connected part from the list shows Back to the first part', g.inner_text('#out').startswith(first) and g.locator('#out h2 button:has-text("Back to U150")').count() == 1)
    check('a newly opened part starts without power and ground', not g.is_checked('#stp'))
    g.click('#out h2 button:has-text("Back to U150")'); g.wait_for_timeout(100)
    check('Back returns to the part you came from', g.inner_text('#out').startswith('U150') and 'part=U150' in g.evaluate('location.hash'))
    pin = g.evaluate("() => { const a = window.__abv, v = a.view(), d = a.model().parts.find(p => p.ref === 'U150').pads.find(d => d.n === '10'); return v.toScreen(d.x, d.y) }")
    pin = page(pin); g.mouse.click(*pin); g.wait_for_timeout(100); h1 = g.evaluate('location.hash')
    g.mouse.click(*pin); g.wait_for_timeout(100); h2 = g.evaluate('location.hash')
    check('clicking a pin of the open part chooses it, and again lets it go', 'pin=10' in h1 and 'signal=' in h1 and 'pin=' not in h2 and 'signal=' not in h2)
    g = open_page(b, '#board=a4000&part=U150', size=(390, 844), has_touch=True, is_mobile=True)
    check('a part with many connections fits a phone screen', g.evaluate('document.documentElement.scrollWidth') <= 390)

    # ---- port pinouts
    g = open_page(b, '#board=a4000&part=CN300')
    pos = lambda n: g.evaluate(f"(() => {{ const c = [...document.querySelectorAll('svg.face .pin')].find(e => e.querySelector('.pn').textContent === '{n}').querySelector('circle'); return [+c.getAttribute('cx'), +c.getAttribute('cy')] }})()")
    p1, p13, p14 = pos(1), pos(13), pos(14)
    check('serial port: drawn as a male DB25, pin 1 top left, 13 top right, 14 below 1', g.locator('#out .port svg.face .pin').count() == 25 and p1[0] < p13[0] and p1[1] == p13[1] and p14[1] > p1[1] and p14[0] > p1[0])
    check('serial port: the drawing always says which way it is seen', 'Looking into the port on the machine' in g.inner_text('#out .pvl'))
    g.click('#out .pv button >> text=From behind'); g.wait_for_timeout(100); q1, q13 = pos(1), pos(13)
    check('serial port: from behind mirrors it and says so', q1[0] > q13[0] and 'From behind the port (solder side)' in g.inner_text('#out .pvl'))
    check('serial port: the differences are listed with their reasons', 'FB309' in g.inner_text('#out .diffs') and g.locator('#out .srcs a').count() >= 1)
    g.locator('#out .pins .r.pr[data-n="2"]').click(); g.wait_for_timeout(150); h = g.evaluate('location.hash')
    check('clicking a port pin chooses that pin and shows its signal', 'part=CN300' in h and 'pin=2' in h and 'signal=TXD' in h and g.locator('#out .pins .r.cur[data-n="2"]').count() == 1)
    g.locator('svg.face .pin >> nth=2').dispatch_event('click'); g.wait_for_timeout(150)
    check('clicking a pin in the drawing does too', 'pin=3' in g.evaluate('location.hash'))
    g = open_page(b, '#board=a4000&part=CN352')
    f1, f12 = g.evaluate("[...document.querySelectorAll('svg.face .pin')].filter(e => ['1','12'].includes(e.querySelector('.pn').textContent)).map(e => +e.querySelector('circle').getAttribute('cx'))")
    check('floppy port: a female socket is drawn mirrored, pin 1 top right', f1 > f12 and g.locator('svg.face .hole').count() == 23)
    g = open_page(b, '#board=a4000&part=CN900')
    check('IDE header: unconfirmed pins say so, not a guess', g.locator('#out .pins .r.unk').count() == 4 and 'not confirmed' in g.inner_text('#out .pins .r.unk >> nth=0'))
    g = open_page(b, '#board=a4000&part=CN175')
    check('keyboard socket: a table, with the reason it is not drawn', g.locator('svg.face').count() == 0 and 'Not drawn' in g.inner_text('#out .port'))
    g.click('#out h2 button >> text=Close'); g.wait_for_timeout(150)
    check('with nothing chosen the panel lists the board\'s ports', g.locator('#out .ports button').count() == 10)
    g.locator('#out .ports button', has_text='CN300').click(); g.wait_for_timeout(150)
    check('a port in the list opens it', g.inner_text('#out h2 >> nth=0').startswith('CN300'))
    g.click('#out h2 button >> text=Close'); g.fill('#s', 'parallel'); g.wait_for_timeout(250)
    check('search finds a port by its name', 'CN350' in g.inner_text('#out') and 'Parallel' in g.inner_text('#out'))
    g = open_page(b, '#board=a500p&part=CN1')
    check('A500+ game port: every pin agrees with the board', g.locator('#out .pins .r.pr.ok').count() == 9)
    g = open_page(b, '#board=a4000&part=CN900', size=(390, 844), has_touch=True, is_mobile=True)
    check('a port fits a phone screen (wide headers scroll inside their box)', g.evaluate('document.documentElement.scrollWidth') <= 390)

    # ---- bench notes
    g = open_page(b, '#board=a4000')
    cvr = g.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
    g.click('#nadd'); g.mouse.click(cvr[0] + 300, cvr[1] + 300)
    check('the Note button opens a note card where you click', g.is_visible('#nte'))
    g.keyboard.press('Escape'); check('Escape cancels a new note and gives the keyboard back to the board', not g.is_visible('#tip') and len(g.evaluate('window.__abv.notes().all()')) == 0 and g.evaluate('document.activeElement.id') == 'c')
    g.keyboard.press('n'); check('n starts placing a note', g.get_attribute('#nadd', 'aria-pressed') == 'true')
    g.mouse.click(cvr[0] + 300, cvr[1] + 300); g.wait_for_timeout(50)
    check('the click after n opens the note card', g.is_visible('#nte'))
    g.fill('#nte', 'Reflowed Gary socket\nnext: _RESET'); g.click('#tip button:has-text("Save")')
    pad = g.evaluate("() => { const a = window.__abv, v = a.view(), d = a.model().parts.find(p => p.ref === 'U152').pads[2]; a.view().k = .8; v.ox = v.W / 2 - d.x * v.k; v.oy = v.H / 2 - d.y * v.k; a.redraw(); return [v.W / 2, v.H / 2, d.n] }")
    g.mouse.click(cvr[0] + pad[0], cvr[1] + pad[1], button='right'); g.fill('#nte', '4.9 V measured'); g.keyboard.press('Control+Enter'); g.wait_for_timeout(100)
    ns = g.evaluate('window.__abv.notes().all().map(n => [n.at.kind, n.at.part || "", n.at.pin || "", n.text])')
    check('a note on the board and a right-click note on a pin are saved', ['board', '', '', 'Reflowed Gary socket\nnext: _RESET'] in ns and ['pin', 'U152', pad[2], '4.9 V measured'] in ns)
    g.mouse.move(cvr[0] + pad[0] + 30, cvr[1] + pad[1] + 30); g.mouse.move(cvr[0] + pad[0], cvr[1] + pad[1]); g.wait_for_timeout(100)
    check('hovering a pin shows its note', '4.9 V measured' in g.inner_text('#tip'))
    check('the Notes list shows both notes, newest first', g.inner_text('#out .nr >> nth=0').startswith('U152 pin ' + pad[2]) and g.locator('#out .nr').count() == 2)
    check('notes never go into the link', 'note' not in g.evaluate('location.hash').lower())
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready')
    check('notes are still there after a reload', len(g.evaluate('window.__abv.notes().all()')) == 2)
    g.fill('#s', 'U152'); g.press('#s', 'Enter'); g.wait_for_timeout(100)
    check('the part view offers a note on the part', 'Add a note to U152' in g.inner_text('#out'))
    g.click('#out h2 button:has-text("Close")'); g.fill('#ovt', "Pete's A4000")
    with g.expect_download(timeout=5000) as dl: g.click('#nexp')   # straight from typing the title: the first click must export
    f = R + '/build/shots/notes.json'; dl.value.save_as(f)
    check('Export saves the overlay with its title', '"title": "Pete\'s A4000"' in open(f).read() and dl.value.suggested_filename.startswith('a4000-pete-s-a4000-'))
    h = open_page(b, '#board=a4000'); h.set_input_files('#nimp', f); h.wait_for_timeout(200)
    check('Import brings the overlay in under its own title, and says so on screen', 'Imported "Pete\'s A4000": 2 new' in h.inner_text('#toast') and h.is_visible('#toast') and h.input_value('#ovt') == "Pete's A4000" and h.locator('#ovl option').count() == 2)
    h.click('#out .nr >> nth=0'); h.wait_for_timeout(100)
    check('clicking a note in the list shows it, not the editor', h.is_visible('#tip') and '4.9 V measured' in h.inner_text('#tip') and not h.is_visible('#nte')
          and not h.is_visible('#tip button:has-text("Delete")') and h.is_visible('#tip button[aria-label="Close note"]'))
    h.click('#tip button[aria-label="Close note"]'); h.wait_for_timeout(100)
    check('the X closes the note', not h.is_visible('#tip'))
    h.click('#out .nr >> nth=0'); h.keyboard.press('Escape'); h.wait_for_timeout(100)
    check('Escape closes a shown note', not h.is_visible('#tip'))
    h.click('#out .nr >> nth=0'); h.click('#tip button[aria-label="More actions"]')
    check('the ... button offers Edit and Delete', h.is_visible('#tip button:has-text("Edit")') and h.is_visible('#tip button:has-text("Delete")'))
    h.click('#tip button:has-text("Edit")'); h.fill('#nte', '4.9 V measured, replaced C150')
    check('the editor has an X too', h.is_visible('#tip button[aria-label="Close note"]'))
    h.click('#tip button:has-text("Save")')
    with h.expect_download() as dl: h.click('#nexp')
    dl.value.save_as(f); g.set_input_files('#nimp', f); g.wait_for_timeout(200)
    check('sent back, the overlay merges: the newer edit wins', '1 updated' in g.inner_text('#status') and 'replaced C150' in g.inner_text('#out'))
    h.select_option('#b', 'a2000'); h.wait_for_timeout(500); h.set_input_files('#nimp', f); h.wait_for_timeout(200)
    check('notes for another board are refused, by name', 'for board a4000' in h.inner_text('#out'))
    check('search finds note text', (g.fill('#s', 'C150'), g.wait_for_timeout(100), g.locator('#out h2:has-text("Notes (1)")').count() == 1)[-1])
    g.fill('#s', '')
    # two tabs on the same board keep each other's notes
    ctx = b.new_context(viewport={'width': 1400, 'height': 860}); t1, t2 = ctx.new_page(), ctx.new_page()
    for t in (t1, t2): t.goto(URL.split('#')[0] + '#board=a2000'); t.wait_for_function('window.__abv && window.__abv.ready')
    for t, w in ((t1, 'tab one'), (t2, 'tab two')):
        r = t.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
        t.keyboard.press('n'); t.mouse.click(r[0] + 200 + len(w) * 20, r[1] + 200); t.fill('#nte', w); t.click('#tip button:has-text("Save")')
    t1.reload(); t1.wait_for_function('window.__abv && window.__abv.ready')
    check('two tabs on the same board keep each other\'s notes', sorted(t1.evaluate('window.__abv.notes().all().map(n => n.text)')) == ['tab one', 'tab two'])
    r = t1.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
    t1.keyboard.press('n'); t1.mouse.click(r[0] + 400, r[1] + 300); t1.fill('#nte', 'half written'); t1.select_option('#b', 'a500p'); t1.wait_for_timeout(500)
    t1.select_option('#b', 'a2000'); t1.wait_for_timeout(500)
    check('switching boards saves a half-written note instead of dropping it', 'half written' in t1.evaluate('window.__abv.notes().all().map(n => n.text)'))
    t1.keyboard.press('n'); t1.mouse.click(r[0] + 400, r[1] + 350); t1.fill('#nte', 'changed my mind'); t1.keyboard.press('Escape')
    check('Escape after typing asks before discarding', t1.is_visible('#tip button:has-text("Discard")') and t1.is_visible('#nte'))
    t1.click('#tip button:has-text("Discard")'); ctx.close()
    # phone: a tap on a noted pin gives the pin card; the editor is not covered by the zoom buttons
    ph = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True).new_page()
    ph.goto(URL.split('#')[0] + '#board=a4000'); ph.wait_for_function('window.__abv && window.__abv.ready')
    q = ph.evaluate("() => { const a = window.__abv, v = a.view(), d = a.model().parts.find(p => p.ref === 'U152').pads[2]; v.k = .8; v.ox = v.W / 2 - d.x * v.k; v.oy = v.H / 2 - d.y * v.k; a.redraw(); a.notes().save({ id: 'pn', at: { kind: 'pin', part: 'U152', pin: d.n }, text: 'tested', t: Date.now() }); a.redraw(); const r = document.getElementById('c').getBoundingClientRect(); return [r.left + v.W / 2, r.top + v.H / 2] }")
    ph.wait_for_timeout(100); ph.touchscreen.tap(*q); ph.wait_for_timeout(150)
    check('on a phone, tapping a noted pin shows the pin card with its note', ph.is_visible('#tip button:has-text("Edit note")') and 'tested' in ph.inner_text('#tip'))
    ph.click('#tip button:has-text("Edit note")'); ph.wait_for_timeout(100)
    ed, zb = ph.locator('#tip').bounding_box(), ph.locator('#v .zoom').bounding_box()
    check('on a phone the note editor is not under the zoom buttons', ed['y'] > zb['y'] + zb['height'] or ed['x'] + ed['width'] < zb['x'] or ph.evaluate("getComputedStyle(document.getElementById('tip')).zIndex") == '20')
    ph.context.close()
    if not g.is_visible('#not'): g.click('#laybtn')
    g.uncheck('#not'); g.wait_for_timeout(100); check('the Notes layer switch hides the markers', g.evaluate('window.__abv.notesShown()') == 0)

    # ---- schematics (site only; the offline file says where they are)
    SCH = "() => window.__abv.sch()"
    def wait_drawn(pg):
        pg.wait_for_function("() => { const s = window.__abv.sch(); return s.drawn || s.error }", timeout=30000); return pg.evaluate(SCH)
    if URL.startswith('file:'):
        g = open_page(b, '#board=a4000')
        g.click('#schb'); g.wait_for_timeout(200)
        check('offline: the Schematic button says the schematics are on the website', 'on the website' in g.inner_text('#spban') and g.locator('#spban a[href^="https://amiga-board-view.vercel.app/"]').count() == 1)
    else:
        g = open_page(b, '#board=a4000&part=U152')
        check('the part panel says which sheet U152 is on', 'On the schematic: sheet 3' in g.inner_text('#out'))
        g.click('#schb'); st_ = wait_drawn(g)
        check('opening the schematic shows the sheet with U152, marked as a match', st_['page'] == 2 and not st_['error'] and any(m['kind'] == 'part' and m['text'] == 'U152' and m['exact'] for m in st_['marks']))
        check('the link keeps the sheet', 'sheet=3' in g.evaluate('location.hash'))
        g.focus('#sc'); g.keyboard.press('PageDown'); g.wait_for_timeout(300)
        check('changing sheet updates the link', 'sheet=4' in g.evaluate('location.hash'))
        # switching schematic sets quickly: a sheet still being drawn for the last set must not stand in for the new one
        g3 = open_page(b, '#schematic=A3000'); wait_drawn(g3); bad = []
        for i, (x, y) in enumerate([('A600_R2', 'A3000'), ('A1200_R1', 'A600_R2'), ('A3000', 'A1200_R1')] * 2):
            g3.evaluate(f"location.hash = '#schematic={x}'"); g3.wait_for_timeout(30 + 40 * i)
            g3.evaluate(f"location.hash = '#schematic={y}&sheet=2'"); g3.wait_for_timeout(200)
            g3.wait_for_function(f"() => {{ const s = window.__abv.sch(); return (s.set === '{y}' && s.drawn) || s.error }}", timeout=30000); g3.wait_for_timeout(400)
            s3 = g3.evaluate(SCH)
            if s3['drawnSet'] != y or s3['page'] != 1: bad.append((x, y, s3['drawnSet'], s3['page']))
        check(f'switching schematics quickly shows the new set\'s sheet, and a link\'s sheet applies to it {bad}', not bad)
        g3.close()
        g2 = open_page(b, '#board=a4000&sheet=5'); st2 = wait_drawn(g2)
        check('a link with a sheet opens that sheet', st2['page'] == 4 and st2['open'] and 'sheet=5' in g2.evaluate('location.hash'))
        g2.close()
        g2 = open_page(b, '#board=a4000&part=U152&sheet=7'); st2 = wait_drawn(g2)
        check('a link with a part and a sheet keeps the sheet', st2['page'] == 6 and 'sheet=7' in g2.evaluate('location.hash'))
        g2.close()
        # a signal name that is also a pin name inside chip symbols: only possible on sheets without its parts
        g2 = open_page(b, '#board=a4000&signal=DIR&sheet=10'); st2 = wait_drawn(g2)
        dirm = [m for m in st2['marks'] if m['text'] == 'DIR']
        check('DIR inside a chip symbol is only a possible match', dirm and not any(m['exact'] for m in dirm))
        check('...and the panel says possibly', 'possibly' in g2.inner_text('#out').lower())
        g2.close()
        # the drawing fails: say so once, no endless retries
        g2 = b.new_page(viewport={'width': 1400, 'height': 860}); reqs = []
        g2.route('**/data/sch/*.pdf', lambda r: (reqs.append(1), r.abort()))
        g2.goto(URL + '#board=a4000&sheet=2'); g2.wait_for_function('window.__abv && window.__abv.ready'); g2.wait_for_timeout(2500)
        check('a schematic that cannot be drawn says so, with Try again, and stops asking', 'Could not draw' in g2.inner_text('#spban') and g2.locator('#spban button:has-text("Try again")').count() == 1 and len(reqs) <= 3)
        g2.close()
        check('every sheet carries the credit and licence', 'amigawiki.org' in g.inner_text('#spc') and g.locator('#spc a[href="https://creativecommons.org/licenses/by-nc-nd/3.0/"]').count() == 1)
        g.click('#out h2 button:has-text("Close")'); g.fill('#s', '_DTACK'); g.click('#out h2:has-text("Signals") ~ .r >> text="_DTACK"'); g.wait_for_timeout(300)
        st_ = wait_drawn(g); n = g.evaluate("() => window.__abv.model().data.nets.indexOf('_DTACK')")
        check('a followed signal is marked on the sheet in its colour', any(m['kind'] == f'net:{n}' and m['text'] == '_DTACK' for m in st_['marks']))
        check('the signal row says where it is on the schematic', 'On the schematic' in g.inner_text('#out'))
        # reverse: a click on a part reference on the sheet opens it on the board
        g.evaluate("() => window.__abv.load('a4000')"); g.wait_for_timeout(300)
        g.evaluate("() => { location.hash = '#board=a4000&part=U150&sheet=1' }"); g.wait_for_timeout(500)
        g.evaluate("() => window.__abv.schOpen(true)"); g.fill('#s', ''); 
        g.evaluate("() => { location.hash = '#board=a4000&part=U150' }"); g.wait_for_timeout(300)
        st_ = wait_drawn(g); u = [m for m in st_['marks'] if m['text'] == 'U150' and m['exact']]
        check('U150 is marked on its sheet', bool(u))
        if u:
            g.evaluate("() => window.__abv.load('a4000')"); g.wait_for_timeout(300)
            box = u[0]['box']; g.evaluate("() => window.__abv.schOpen(true)")
            r = g.evaluate("() => { const r = document.getElementById('sc').getBoundingClientRect(); return [r.left, r.top] }")
            g.evaluate("() => { location.hash = '#board=a4000&sheet=%d' }" % (st_['page'] + 1)); g.wait_for_timeout(300); wait_drawn(g)
            st2 = g.evaluate(SCH)
            g.evaluate("([x, y]) => window.__abv.schClick(x, y)", [box[0] + box[2] / 2, box[1] + box[3] / 2]); g.wait_for_timeout(300)
            check('clicking U150 on the sheet opens U150 on the board', g.inner_text('#out').startswith('U150'))
        # another revision: a banner, and nothing shown as a match
        g.evaluate("() => { location.hash = '#board=a500p&part=U1&sheet=1' }"); g.wait_for_timeout(1500); st_ = wait_drawn(g)
        check('A500+ against the A500 Rev 6 schematic: a banner says so', 'Rev 6' in g.inner_text('#spban') and 'possible' in g.inner_text('#spban'))
        check('...and no highlight is shown as a match', all(not m['exact'] for m in g.evaluate(SCH)['marks']))
        # a schematic without a board
        g.select_option('#b', 'sch:A600_R1.5'); st_ = wait_drawn(g)   # a set no board links (the A600 Rev 2A board links A600_R2)
        check('a schematic on its own opens from the board list', st_['set'] == 'A600_R1.5' and 'schematic=A600_R1.5' in g.evaluate('location.hash'))
        g.fill('#s', 'Gayle'); g.wait_for_timeout(200)
        check('...and its text can be searched', g.locator('#out .r').count() >= 1)
        g.click('#out .r >> nth=0'); g.wait_for_timeout(300)
        check('...a result shows its sheet', g.evaluate(SCH)['drawn'])
        g.select_option('#b', 'a4000'); g.wait_for_timeout(800)
        check('back to a board from a schematic on its own', not g.evaluate("document.body.classList.contains('solo')") and g.evaluate("() => window.__abv.model().data.id") == 'a4000')
        # phone: the schematic takes the board's place, with Board | Schematic
        ph = open_page(b, '#board=a4000&part=U152&sheet=3', size=(390, 844), has_touch=True, is_mobile=True)
        wait_drawn(ph)
        check('phone: the schematic replaces the board, with a switch back', ph.is_visible('#sp') and not ph.is_visible('#v') and ph.is_visible('#vboard'))
        cb = ph.locator('#sc').bounding_box(); hb = ph.locator('#side').bounding_box()
        check(f'phone: the sheet gets the full width and a usable height ({cb["width"]:.0f}x{cb["height"]:.0f})', cb['width'] >= 380 and cb['height'] >= 300 and hb['width'] >= 380)
        ph.click('#vboard'); ph.wait_for_timeout(200)
        check('phone: Board shows the board again', ph.is_visible('#v') and not ph.is_visible('#sp'))
        ph.close()
        ph = open_page(b, '#schematic=A600_R2&sheet=2', size=(390, 844), has_touch=True, is_mobile=True); wait_drawn(ph)
        cb = ph.locator('#sc').bounding_box()
        check(f'phone: a schematic on its own is usable too ({cb["width"]:.0f}x{cb["height"]:.0f})', cb['width'] >= 380 and cb['height'] >= 300)
        ph.close()

    # ---- 3D view (both the site and the offline file)
    def d3_ready(g, frames=1):
        g.wait_for_function(f'(() => {{ const s = window.__abv.d3(); return s && s.open && s.painted && s.frames >= {frames} }})()', timeout=30000); g.wait_for_timeout(700)
        return g.evaluate('window.__abv.d3()')
    def click3(g, pt):
        r = g.locator('#c3').bounding_box(); g.mouse.click(r['x'] + pt[0], r['y'] + pt[1]); g.wait_for_timeout(300)
    g = open_page(b, '#board=a4000&part=U152&signal=_KBRST')
    g.click('#v3d'); s3 = d3_ready(g)
    check(f'3D: the A4000 is drawn with its outline, faces and {s3["parts"]} part boxes', s3['ok'] and s3['ring'] and s3['parts'] > 600 and min(min(t) for t in s3['tex']) >= 1024)
    png = g.locator('#c3').screenshot()
    check(f'3D: the canvas shows a picture ({len(png)} bytes)', len(png) > 60000)
    check('3D: the link says view=3d and keeps part and signal', all(x in g.evaluate('location.hash') for x in ('view=3d', 'part=U152', 'signal=_KBRST')))
    check('3D: the open part keeps its star lines', s3['arcs'] >= 10)
    g.click('#t3flat'); g.wait_for_timeout(700)   # from the tilted view the 4.5 mm PLCC hides its own pin 1
    click3(g, g.evaluate("window.__abv.d3pad('U152', '1')"))
    check('3D: after Lay flat, clicking a pin of the open part chooses it, as in 2D', 'pin=1' in g.evaluate('location.hash'))
    g.click('#t3reset'); g.wait_for_timeout(600)
    pt = g.evaluate("window.__abv.d3part('U150')"); click3(g, pt)
    check('3D: clicking a part opens it', g.inner_text('#out h2 >> nth=0').startswith('U150'))
    # the board moving under a still pointer (wheel zoom, Turn, Reset, keys) must not leave a tooltip for what was there before
    g.wait_for_timeout(600); pt = g.evaluate("window.__abv.d3part('U150')")
    r3 = g.locator('#c3').bounding_box(); g.mouse.move(r3['x'] + 5, r3['y'] + 5); g.mouse.move(r3['x'] + pt[0], r3['y'] + pt[1], steps=4); g.wait_for_timeout(150)
    tip3 = lambda: g.evaluate("getComputedStyle(document.getElementById('tip')).display == 'none' ? '' : document.getElementById('tip').innerText")
    before = tip3(); g.keyboard.press('r'); g.wait_for_timeout(800); after = tip3()
    g.mouse.move(r3['x'] + pt[0] + 1, r3['y'] + pt[1]); g.wait_for_timeout(150); fresh = tip3()
    check(f'3D: the tooltip follows what is under a still pointer when the board turns ({before[:6]!r} -> {after[:6]!r}, fresh {fresh[:6]!r})', before.startswith('U150') and after == fresh)
    g.click('#t3reset'); g.wait_for_timeout(700)
    g.click('#t3flip'); g.wait_for_timeout(600); s3 = g.evaluate('window.__abv.d3()')
    check('3D: Flip turns the board over and the side buttons follow', s3['side'] == 1 and g.get_attribute('#bot', 'aria-pressed') == 'true' and 'side=bottom' in g.evaluate('location.hash'))
    g.click('#t3turn'); g.wait_for_timeout(500)
    check('3D: Turn 90° turns it a quarter', g.evaluate('window.__abv.d3().turn') == 1)
    g.click('#t3turn'); g.wait_for_timeout(100); g.click('#t3turn'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()')
    check(f'3D: two quick turns end exactly three quarters round (rot {s3["rot"]:.3f})', s3['turn'] == 3 and abs(s3['rot'] + 3 * 3.14159265 / 2) < 1e-3)
    g.click('#t3reset'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()')
    check('3D: Reset turns back the short way to no turn', s3['turn'] == 0 and abs(s3['rot'] - s3['turnTo']) < 1e-3 and abs(s3['turnTo'] - round(s3['turnTo'] / 6.283185307) * 6.283185307) < 1e-3)
    check('3D: part references float over the boxes', s3['labels'])
    # arrow keys pan, turning goes both ways, notes are on the board
    g.focus('#c3'); t0 = g.evaluate('window.__abv.d3().target'); g.keyboard.press('ArrowLeft'); g.wait_for_timeout(500); t1 = g.evaluate('window.__abv.d3().target')
    check(f'3D: an arrow key pans the view ({t0} -> {t1})', t0 != t1)
    g.click('#t3turnl'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()')
    check('3D: the other Turn button turns a quarter the other way', s3['turn'] == 3 and abs(s3['rot'] - s3['turnTo']) < 1e-3 and abs(s3['turnTo'] - round(s3['turnTo'] / 6.283185307) * 6.283185307 - 3.14159265 / 2) < 1e-3)
    g.focus('#c3'); g.keyboard.press('Shift+R'); g.wait_for_timeout(700)
    check('3D: Shift+R turns the other way too', g.evaluate('window.__abv.d3().turn') == 2)
    g.click('#t3reset'); g.click('#t3flat'); g.wait_for_timeout(800)
    g.evaluate("() => { const a = window.__abv, q = a.model().parts.find(p => p.ref === 'U150'); a.notes().save({ id: 'n3d', at: { kind: 'board', x: Math.round((q.bb[0] + q.bb[2]) / 2), y: Math.round(q.bb[1] - 400) }, text: 'seen in 3D', t: Date.now() }); a.redraw() }")
    g.wait_for_timeout(500)
    check('3D: notes are drawn on the board', g.evaluate('window.__abv.d3().notes') == 1)
    nt = g.evaluate("() => { const a = window.__abv, n = a.notes().all().find(n => n.id === 'n3d'); return a.d3at(n.at.x, n.at.y, 0) }"); click3(g, nt)
    check('3D: clicking a note shows it', g.is_visible('#tip') and 'seen in 3D' in g.inner_text('#tip') and g.is_visible('#tip button[aria-label="Close note"]'))
    g.click('#tip button[aria-label="Close note"]')
    if not g.is_visible('#not'): g.click('#laybtn')   # on the icon rail, Layers opens the sidebar
    g.uncheck('#not'); g.wait_for_timeout(500)
    check('3D: the Notes switch works in 3D', g.evaluate('window.__abv.d3().notes') == 0); g.check('#not'); g.wait_for_timeout(300)
    g.uncheck('#t3parts'); g.wait_for_timeout(200)
    check('3D: the Parts box hides the part boxes', g.evaluate('window.__abv.d3().showParts') is False); g.check('#t3parts')
    g.click('#v2d'); g.wait_for_timeout(300)
    check('back in 2D the part, signal and side are kept', g.inner_text('#out h2 >> nth=0').startswith('U150') and 'signal=_KBRST' in g.evaluate('location.hash') and 'view=3d' not in g.evaluate('location.hash') and g.is_visible('#zin'))
    g.evaluate("location.hash = '#board=a4000&part=U152&signal=_KBRST&view=3d'"); s3 = d3_ready(g)
    check('a link with view=3d opens the 3D view', s3['open'] and g.get_attribute('#v3d', 'aria-pressed') == 'true')
    g.fill('#t3apart', '100'); g.wait_for_timeout(600); s3 = g.evaluate('window.__abv.d3()')
    # a board with copper on one inner layer is a four-layer board: the other inner layer is shown too, marked missing
    inner = g.evaluate("(() => { const d = window.__abv.model().data; return [2, 3].filter(L => d.tracks.some(t => t[1 + L].length) || d.polys.some(p => p[0] === L)) })()")
    check(f'stack-up: Layers apart shows one sheet per copper layer {s3["sheets"]}, the signal\'s vias as posts', s3['sheets'] == ([0, 2, 3, 1] if inner else [0, 1]) and s3['posts'] >= 1)
    png2 = g.locator('#c3').screenshot()
    check('stack-up: the picture changes', png2 != png)
    check(f'stack-up: an inner layer the data lacks is shown and marked missing ({s3["missing"]})', g.evaluate("window.__abv.model().data.id") != 'a4000' or s3['missing'] == [3])
    g.fill('#t3apart', '0'); g.wait_for_timeout(300)
    check('stack-up: back together shows the board and parts again', g.evaluate('window.__abv.d3().sheets') == [])
    bp = g.evaluate("window.__abv.model().parts.find(o => o.side === 1 && !o.th && o.body && o.body[6] > 0).ref")
    g.click('#v2d'); g.evaluate(f"location.hash = '#board=a4000&part={bp}'"); g.wait_for_timeout(400); g.click('#top'); g.click('#v3d'); s3 = d3_ready(g)
    check(f'3D keeps the side the buttons say ({bp} is on the bottom, Top pressed)', s3['side'] == 0 and abs(s3['flip']) < 1e-3 and g.get_attribute('#top', 'aria-pressed') == 'true')
    g.click('#v2d'); g.evaluate('window.__abv.use3d(true); window.__abv.use3d(false)'); g.wait_for_timeout(800)
    check('switching back to 2D at once stays in 2D', not g.evaluate("document.body.classList.contains('d3')") and 'view=3d' not in g.evaluate('location.hash'))
    g.click('#v3d'); d3_ready(g)
    g.select_option('#b', 'a500p'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'a500p'"); s3 = d3_ready(g)
    check(f'picking another board keeps 3D ({s3["parts"]} boxes, outline {s3["ring"]})', s3['open'] and s3['ring'] and 200 < s3['parts'] < 400)
    g.close()
    ph = open_page(b, '#board=a4000&view=3d', size=(390, 844), has_touch=True, is_mobile=True); d3_ready(ph)
    hb = ph.locator('#side').bounding_box(); cb = ph.locator('#c3').bounding_box()
    pc = ph.locator('.ctl3').bounding_box()
    check(f'phone: the 3D controls leave the board room ({pc["height"]:.0f} of {cb["height"]:.0f} px)', pc['height'] <= 0.25 * cb['height'])
    check(f'phone: 3D fits ({cb["width"]:.0f}x{cb["height"]:.0f}), top bar {hb["height"]:.0f} px, controls on screen', hb['height'] <= 56 and cb['width'] >= 380 and cb['height'] >= 300 and ph.is_visible('#t3flip') and ph.is_visible('#v2d'))
    ph.close()
    if not offline:
        rq = b.new_page(viewport={'width': 1200, 'height': 800}); got = []
        rq.on('request', lambda r: got.append(r.url))
        rq.goto(URL + '#board=a4000'); rq.wait_for_function('window.__abv && window.__abv.ready'); rq.wait_for_timeout(500)
        before = any(u.endswith('/3d.js') for u in got)
        rq.click('#v3d'); rq.wait_for_function('(() => { const s = window.__abv.d3(); return s && s.open })()', timeout=30000)
        check('site: three.js (3d.js) is fetched only when 3D is first opened', not before and any(u.endswith('/3d.js') for u in got))
        rq.close()
        rq = b.new_page(viewport={'width': 1200, 'height': 800}); rq.route('**/3d.js', lambda r: r.abort())
        rq.goto(URL + '#board=a4000'); rq.wait_for_function('window.__abv && window.__abv.ready'); rq.click('#v3d'); rq.wait_for_timeout(500)
        check('site: if 3d.js cannot be fetched, it says so and 2D stays', 'Could not load the 3D view' in rq.inner_text('#toast') and rq.is_visible('#zin'))
        rq.close()
    nw = b.new_page(viewport={'width': 1200, 'height': 800})
    nw.add_init_script("""(() => { const g = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (t, ...a) { return /webgl/.test(t) ? null : g.call(this, t, ...a) } })()""")
    nw.goto(URL.split('#')[0] + '#board=a4000'); nw.wait_for_function('window.__abv && window.__abv.ready'); nw.click('#v3d'); nw.wait_for_timeout(300)
    check('no WebGL: 3D says so and the board stays in 2D', 'needs WebGL' in nw.inner_text('#toast') and nw.is_visible('#zin') and nw.get_attribute('#v2d', 'aria-pressed') == 'true')
    nw.close()

    # ---- smooth wheel zoom
    g = open_page(b, '#board=a4000')
    g.mouse.move(500, 400); k0 = g.evaluate('window.__abv.view().k'); g.mouse.wheel(0, 100)
    ks = g.evaluate("""() => new Promise(r => { const k = [], f = () => { k.push(window.__abv.view().k); k.length < 40 ? requestAnimationFrame(f) : r(k) }; requestAnimationFrame(f) })""")
    steps = len({round(k, 9) for k in ks})
    check(f'one wheel notch zooms in steps ({steps} frames, timed) to the full step', steps >= 2 and abs(ks[-1] / k0 - 2.718281828 ** -0.16) < 1e-6)

    b.close()
if srv: srv.shutdown()
if err or fail: sys.exit(f'FAILED {fail} {err}')
print('all passed')
