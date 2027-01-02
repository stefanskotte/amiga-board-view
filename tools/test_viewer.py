"""Open the built viewer in headless Chrome and check it against today's behaviour:
every pad resolves to its own signal (exact counts), search, links in the address, the info panel, keys.
Usage: test_viewer.py           (opens the offline file dist/Amiga-Board-View.html from file://)
       test_viewer.py --serve   (serves dist/ over http on a free port, as the live site does)
       test_viewer.py URL       (for example a preview or the live site)"""
import json, os, re, sys, time, urllib.parse
from playwright.sync_api import sync_playwright

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.makedirs(R + '/build/shots', exist_ok=True)
EXPECT = {'a4000': 5458, 'a500p': 4267, 'a2000': 7674,   # pads checked per board; must not change
          'rea1200-r10': 3845, 'rea1200-r11': 3845, 'rea1200-r12': 3854, 'rea1200-r14': 3872, 'rea1200-r141': 3872, 'rea1200-r15': 4001,
          'rea1200-r17': 4173, 'a1200-clone': 3756, 'rea3000': 10480, 'rea3000th': 8938, 'rea3000-r10': 8198, 'rea3000-r13': 8328, 'rea3000-r14': 8361,
          'rea4000cr': 5686, 'recd32': 2357, 'rea3000-r14e': 8414, 'rea4000cr-r14c': 5837,
          'a3000-daughterboard': 2114, 'blizzard-1260': 1773}
GPL = 'https://www.gnu.org/licenses/gpl-3.0.html'
SLIDE = "([i, v]) => { const r = document.getElementById(i); r.value = String(v); r.dispatchEvent(new Event('input')) }"

# Put each pad at the centre of the canvas and ask the app what is there.
PADS = """async id => { const a = window.__abv; await a.load(id); const m = a.model(), v = a.view(); let ok = 0; const bad = [];
  for (const s of [0, 1]) { a.setSide(s); for (const o of m.parts) for (const d of o.pads) { if (d.L != 2 && d.L != s) continue;
    v.k = .6; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; const h = a.hitPad(v.W / 2, v.H / 2);
    if (h && h.net == d.net) ok++; else bad.push(o.ref + '.' + d.n) } }
  a.setSide(0); a.fit(); return [ok, bad.length, bad.slice(0, 10)] }"""

if len(sys.argv) > 1 and sys.argv[1] == '--serve':
    from site_server import serve
    URL = serve(R + '/dist', rules=False)   # test_chat.py runs under the live site's headers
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

def lay(g, sel, how='click', *a):
    """The 3D view's buttons sit in the corner of the board (owner, 20 December 2026: back by default)."""
    getattr(g, how)(sel, *a)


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
    check('search _KBRST then click shows its 4 pins', g.inner_text('#out h2.sigh').startswith('_KBRST (4 pins)'))
    check('the address remembers the signal', 'signal=_KBRST' in g.evaluate('location.hash'))
    check('Source and licence starts collapsed', g.evaluate("!document.getElementById('info').open") and g.is_visible('#info summary'))
    g.click('#info summary'); check('opening Source and licence shows the source', g.is_visible('#info a[href="https://github.com/Acill/A4000RevB"]'))
    check('a4000 licence links to the GPL text', g.locator(f'#info a[href="{GPL}"]').count() == 1)
    check('a4000 links its design files', g.locator('#info a[href="https://github.com/Acill/A4000RevB"]').count() == 1)

    names = g.evaluate("() => window.__abv.model().data.nets.slice(1, 10)")
    for n in names: g.fill('#s', n); g.click(f'#out h2:has-text("Signals") ~ .r >> text="{n}"')
    shown = g.eval_on_selector_all('#out .pill .pb span:nth-child(2)', 'e => e.map(x => x.textContent)')
    check('a ninth signal drops the oldest one', len(shown) == 8 and names[0] not in shown and names[8] in shown)

    g.evaluate("id => window.__abv.load(id)", 'a500p')
    info = g.text_content('#info')
    check('a500p info has no schematic link and no "null"', 'null' not in info and g.locator('#info a', has_text='chematic').count() == 0)

    g.click('#v'); g.keyboard.press('f')
    check('key f shows the bottom', g.get_attribute('#bot', 'aria-pressed') == 'true')
    g.keyboard.press('f')
    g.click('#s'); g.keyboard.type('f')
    check('typing f in search does not flip', g.get_attribute('#bot', 'aria-pressed') == 'false')
    # turning the board over stays on the spot you were at, seen from the other side (Stefan, 17 December 2026)
    g.wait_for_function('window.__abv.model() && window.__abv.model().data.id === "a500p"', timeout=30000)
    mid = lambda: g.evaluate("() => { const v = window.__abv.view(); return v.toBoard(v.W / 2, v.H / 2).map(Math.round) }")
    g.evaluate("() => { const v = window.__abv.view(), m = window.__abv.model(), b = m.box; v.k *= 4; const [X, Y] = v.toScreen(b[0] + (b[2] - b[0]) * 0.2, b[1] + (b[3] - b[1]) * 0.8); v.ox += v.W / 2 - X; v.oy += v.H / 2 - Y; window.__abv.redraw() }")
    p0 = mid(); g.click('#bot'); g.wait_for_timeout(300); p1 = mid(); g.click('#top'); g.wait_for_timeout(300); p2 = mid()
    check(f'2D: Bottom and Top stay on the same spot of the board ({p0} -> {p1} -> {p2})', max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1]), abs(p2[0] - p0[0]), abs(p2[1] - p0[1])) <= 2)
    g.close()

    g.close()

    # ---- links: fallbacks, unknowns, side, case
    g = open_page(b, '#board=a3000&part=U152&signal=_KBRST')
    o = g.inner_text('#out')
    h = g.evaluate('location.hash')
    check('a missing board does not apply its part or signals to the fallback board', 'Board a3000 not found' in o and 'signal=' not in h and 'part=' not in h and not g.evaluate('window.__abv.model() && document.querySelector("#out .pills, #out h2 .sw")'))
    g.close()
    g = open_page(b, '#board=a4000&part=U999&signal=NOPE')
    o = g.inner_text('#out')
    check('an unknown part and signal are named in a notice', 'Part U999 not found' in o and 'Signal NOPE not found' in o)
    g.close()
    g = open_page(b, '#board=A4000&part=u152&side=bottom')
    check('board and part names in links ignore case', g.input_value('#b') == 'a4000' and g.inner_text('#out').startswith('U152'))
    check('side=bottom in a link opens the bottom', g.get_attribute('#bot', 'aria-pressed') == 'true')

    # ---- part view stays while following its pins
    g.click('#out .pins2 .prow > .r >> nth=0'); g.wait_for_timeout(100)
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
    g.click('#mbtn'); g.click('#clr')
    check('Clear signals is disabled when nothing is shown', g.is_disabled('#clr') and 'Clear signals' in g.text_content('#clr'))
    g.keyboard.press('Escape')
    k0 = g.evaluate('window.__abv.view().k'); g.click('#zin'); k1 = g.evaluate('window.__abv.view().k'); g.click('#zfit')
    check('on-screen zoom buttons work', k1 > k0 and g.locator('#zout').count() == 1)
    g.click('#mbtn'); g.click('#about')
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

    # ---- the top bar and the panel: the board gets the whole window below a slim bar
    g = open_page(b, '#board=a4000')
    bb, vb = g.locator('#bar').bounding_box(), g.locator('#v').bounding_box()
    check(f'desktop: the controls are one slim bar ({bb["height"]:.0f} px) and the board fills the rest ({vb["width"]:.0f} px wide)', bb['height'] <= 50 and vb['width'] >= 1390 and g.is_visible('#b') and g.is_visible('#s') and not g.is_visible('#oth'))
    check('the panel starts closed when nothing is chosen', not g.is_visible('#out'))
    g.click('#laybtn'); check('Layers opens a menu with the layer switches', g.is_visible('#oth') and g.get_attribute('#laybtn', 'aria-expanded') == 'true')
    g.keyboard.press('Escape'); check('Escape closes the menu', not g.is_visible('#oth'))
    g.click('#laybtn'); g.mouse.click(700, 500); check('a click on the board closes the menu', not g.is_visible('#oth'))
    g.fill('#s', 'U152'); g.wait_for_timeout(100)
    check('typing a search opens the panel with the results', g.is_visible('#out') and 'U152' in g.inner_text('#out'))
    g.press('#s', 'Enter'); g.wait_for_timeout(150)
    c = g.evaluate("() => { const a = window.__abv, v = a.view(), p = a.model().parts.find(p => p.ref === 'U152'); return v.toScreen((p.bb[0] + p.bb[2]) / 2, (p.bb[1] + p.bb[3]) / 2) }")
    pw = g.locator('#pane').bounding_box()['width']
    check(f'an opened part is centred in the board left free by the panel (x {c[0]:.0f}, free {vb["width"] - pw:.0f})', 0 < c[0] < vb['width'] - pw)
    check('opening a part clears the search box', g.input_value('#s') == '')
    g.click('#px'); g.wait_for_timeout(250); check('the X closes the panel', not g.is_visible('#out'))
    g.click('#pbtn'); g.wait_for_timeout(250); check('Details opens it again', g.is_visible('#out'))
    th = g.evaluate("() => [document.documentElement.dataset.theme, getComputedStyle(document.documentElement).getPropertyValue('--color-primary').trim(), document.getElementById('top').classList.contains('btn')]")
    check(f'with no choice the theme follows the system ({th[0]}), with daisyUI controls', th[0] in ('dark', 'light') and th[2] and 'f0b35a' not in th[1])
    check('no yellow or orange accent is left in the page', 'f0b35a' not in g.content().lower())
    g.click('#mbtn'); g.select_option('#theme', 'contrast'); g.wait_for_timeout(200)
    t2 = g.evaluate("() => [document.documentElement.dataset.theme, getComputedStyle(document.documentElement).getPropertyValue('--b-bg').trim()]")
    check(f'picking a theme in More recolours the page and the board ({t2})', t2[0] == 'contrast' and t2[1] in ('#000', '#000000'))
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready')
    check('the theme is remembered after a reload', g.evaluate('document.documentElement.dataset.theme') == 'contrast')
    g.click('#mbtn'); g.click('#about'); g.wait_for_timeout(200)
    bk = g.evaluate("getComputedStyle(document.querySelector('#aboutd .modal-backdrop button')).backgroundColor")
    check('About opens as a modal that dims the board instead of hiding it', g.is_visible('#aboutd .modal-box') and bk in ('rgba(0, 0, 0, 0)', 'transparent'))
    g.keyboard.press('Escape'); g.wait_for_timeout(150)
    g.evaluate("localStorage.removeItem('abv-theme')")
    g.close()

    # board colours: a ready-made board, one colour changed, kept with the project and in its .abv file, and in 3D
    HAS = """([id, h]) => { const c = document.getElementById(id), o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d'); window.__abv.redraw(); x.drawImage(c, 0, 0)
      const p = x.getImageData(0, 0, o.width, o.height).data, w = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)); let n = 0; for (let i = 0; i < p.length; i += 4) if (p[i] === w[0] && p[i + 1] === w[1] && p[i + 2] === w[2]) n++; return n }"""
    SETC = "([k, v]) => { const i = document.querySelector(`#pcbc input[data-k=${k}]`); i.value = v; i.dispatchEvent(new Event('change')) }"
    PCB = "() => { const p = window.__abv.projects().find(x => x.id === window.__abv.project().id); return p.pcb ?? null }"
    g = open_page(b, '#board=a1200-r1d1'); g.wait_for_function('window.__abv.model()'); g.wait_for_timeout(300)
    check('the board colours start as the theme\'s', g.input_value('#pcb') == '' and g.evaluate(PCB) is None and g.evaluate(HAS, ['c', '#12305f']) == 0)
    g.click('#mbtn'); g.select_option('#pcb', 'blue'); g.wait_for_timeout(300)
    check('a ready-made board fills the board with its colour', g.evaluate(HAS, ['c', '#12305f']) > 500 and g.evaluate(PCB)['board'] == '#12305f')
    g.evaluate(SETC, ['board', '#203040']); g.wait_for_timeout(300)
    check('changing one colour makes it My colours and keeps the others', g.input_value('#pcb') == 'own' and g.evaluate(PCB)['board'] == '#203040' and g.evaluate(PCB)['top'] == '#6fa3e8' and g.evaluate(HAS, ['c', '#203040']) > 500)
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready && window.__abv.model()'); g.wait_for_timeout(300)
    check('the board colours are kept with the project', g.input_value('#pcb') == 'own' and g.evaluate(HAS, ['c', '#203040']) > 500)
    g.evaluate("id => window.__abv.load(id)", 'a600-r2a'); g.wait_for_timeout(300)
    check('another board keeps the theme\'s colours', g.input_value('#pcb') == '' and g.evaluate(HAS, ['c', '#203040']) == 0)
    g.evaluate("id => window.__abv.load(id)", 'a1200-r1d1'); g.wait_for_timeout(300); g.click('#projb')
    with g.expect_download(timeout=5000) as dl: g.click('#psave')
    pf = R + '/build/shots/colours.abv'; dl.value.save_as(pf); saved = json.load(open(pf))
    n0 = g.evaluate('window.__abv.projects().length'); g.click('#mbtn'); g.select_option('#pcb', ''); g.wait_for_timeout(200)
    check('back to the theme\'s colours', g.evaluate(PCB) is None and g.evaluate(HAS, ['c', '#203040']) == 0)
    g.set_input_files('#pfile', pf); g.wait_for_function('n => window.__abv.projects().length === n + 1', arg=n0, timeout=30000); g.wait_for_timeout(300)
    check('the .abv file carries the board colours', saved['pcb']['board'] == '#203040' and g.input_value('#pcb') == 'own' and g.evaluate(HAS, ['c', '#203040']) > 500)
    g.keyboard.press('Escape'); g.click('#v3d'); g.wait_for_function('(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()', timeout=30000); g.wait_for_timeout(500)
    c0 = g.evaluate('window.__abv.d3colours()'); g.click('#mbtn'); g.select_option('#pcb', 'red'); g.wait_for_timeout(600); c1 = g.evaluate('window.__abv.d3colours()')
    g.select_option('#pcb', ''); g.select_option('#theme', 'contrast'); g.wait_for_timeout(600); c2 = g.evaluate('window.__abv.d3colours()')
    check(f'3D takes the board colours, and the theme\'s ({c0}, {c1}, {c2})', c0['slab'] == '#203040' and c0['face'] == '#203040' and c1['slab'] == c1['face'] == '#6b1318' and c1['bg'] != '#000000' and c2['bg'] == '#000000')
    g.evaluate("localStorage.clear()"); g.close()

    # ---- the printed silkscreen: on where the board has one, with its footprint outlines off; switched off, it goes
    g = open_page(b, '#board=rea4091-r4'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'rea4091-r4'"); g.wait_for_timeout(300)
    on = g.evaluate("() => [document.getElementById('scr').checked, document.getElementById('scr').disabled, document.getElementById('sil').checked, document.getElementById('c').toDataURL().length]")
    check(f'a board with a silkscreen opens with it on and Outlines off ({on[:3]})', on[:3] == [True, False, False])
    g.click('#laybtn'); g.click('#scr'); g.wait_for_timeout(200)
    off = g.evaluate("document.getElementById('c').toDataURL().length")
    check(f'switching the silkscreen off changes the picture ({on[3]} -> {off} bytes)', off != on[3])
    check('its source is named in Source and licence', 'Silkscreen: Gerber_TopSilkscreenLayer.GTO' in g.text_content('#infob'))
    g.select_option('#b', 'a4000'); g.wait_for_function("window.__abv.model().data.id === 'a4000'"); g.wait_for_timeout(200)
    kept = g.evaluate("() => [document.getElementById('scr').checked, document.getElementById('sil').checked]")
    check(f'turned off, the silkscreen stays off on the next board that has one ({kept})', kept == [False, False])
    g.click('#v3d'); g.wait_for_function('(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()', timeout=30000); g.wait_for_timeout(500)
    k0 = g.evaluate('window.__abv.d3().faceKey'); g.evaluate("document.getElementById('scr').click()"); g.wait_for_timeout(600); k1 = g.evaluate('window.__abv.d3().faceKey')
    check(f'in 3D the Silkscreen switch repaints the board faces ({k0[:30]} -> {k1[:30]})', k0 != k1)
    g.click('#v2d')
    g.select_option('#b', 'a500p'); g.wait_for_function("window.__abv.model().data.id === 'a500p'"); g.wait_for_timeout(200)
    a5 = g.evaluate("() => [document.getElementById('scr').checked, document.getElementById('scr').disabled, document.getElementById('sil').checked]")
    check(f'a board without one has the switch off and greyed, and Outlines on ({a5})', a5 == [False, True, True])
    g.close()

    # ---- exposed metal: the A4770's bare strip along its left edge (x 51.1 to 55.9 mm, y 114.3 to 140.7 mm, beside U7,
    # C70 and C3) is drawn in the theme's tin colour; switched off, none of that colour is left there
    # the A3000's slot board: named and listed as what it is, its axial electrolytics in Recap, its ground (Earth) known, its edges flat in 3D
    g = open_page(b, '#board=a3000-daughterboard'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'a3000-daughterboard'"); g.wait_for_timeout(300)
    info = g.text_content('#info')
    check('the A3000 daughterboard says it is not a motherboard, that no build report was found, its source and its licence',
          all(x in info for x in ('not a motherboard', 'no report that anyone has built', 'iansbremner', 'GPL-3.0')))
    db = g.evaluate('''() => { const m = window.__abv.model(), q = r => m.parts.find(p => p.ref === r)
      return { can: ['C600','C601','C602','C603'].map(r => (q(r).body || []).slice(7)), edge: ['EDGE1','EDGE2'].map(r => (q(r).body || [])[6] || 0) } }''')
    check(f'its four axial electrolytics lie down with a plus end, and its edge fingers have no height {db}',
          all(c[1] == 'axial' and len(c[2]) == 2 for c in db['can']) and db['edge'] == [0, 0])
    g.close()

    g = open_page(b, '#board=a4770'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'a4770'"); g.wait_for_timeout(300)
    TIN = """() => { const a = window.__abv, v = a.view(); v.k = 8; v.ox = v.W / 2 - 5350 * v.k * v.sx; v.oy = v.H / 2 - 12750 * v.k; a.redraw();
      return new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(() => {
        const c = document.getElementById('c'), d = devicePixelRatio || 1, x = c.getContext('2d'), n = 60
        const t = getComputedStyle(document.documentElement).getPropertyValue('--b-tin').trim(), T = [1, 3, 5].map(i => parseInt(t.slice(i, i + 2), 16))
        const px = x.getImageData(Math.round(v.W / 2 * d) - n, Math.round(v.H / 2 * d) - n, 2 * n, 2 * n).data; let k = 0
        for (let i = 0; i < px.length; i += 4) if (Math.abs(px[i] - T[0]) + Math.abs(px[i + 1] - T[1]) + Math.abs(px[i + 2] - T[2]) <= 6) k++
        ok([k, (2 * n) * (2 * n), t]) }))) }"""
    ex = g.evaluate("() => [document.getElementById('exp').checked, document.getElementById('exp').disabled]")
    check(f'a board with solder mask layers opens with Exposed metal on ({ex})', ex == [True, False])
    on = g.evaluate(TIN)
    check(f'a4770: the edge strip is drawn in the tin colour {on[2]} ({on[0]} of {on[1]} pixels)', on[0] > on[1] * 0.5)
    g.click('#laybtn'); g.click('#exp'); g.wait_for_timeout(200)
    off = g.evaluate(TIN)
    check(f'a4770: Exposed metal off leaves no tin there ({off[0]} pixels)', off[0] == 0)
    g.evaluate("document.getElementById('exp').click()"); g.wait_for_timeout(100)
    g.click('#v3d'); g.wait_for_function('(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()', timeout=30000); g.wait_for_timeout(500)
    k0 = g.evaluate('window.__abv.d3().faceKey'); g.evaluate("document.getElementById('exp').click()"); g.wait_for_timeout(600); k1 = g.evaluate('window.__abv.d3().faceKey')
    check('in 3D the Exposed metal switch repaints the board faces', k0 != k1)
    g.click('#v2d')
    g.select_option('#b', 'a500p'); g.wait_for_function("window.__abv.model().data.id === 'a500p'"); g.wait_for_timeout(200)
    a5 = g.evaluate("() => [document.getElementById('exp').checked, document.getElementById('exp').disabled, document.getElementById('exp').parentElement.title]")
    check(f'a board without mask layers has Exposed metal off and greyed, saying why ({a5})', a5 == [False, True, 'No solder mask layers in the source data'])
    g.close()

    # ---- phone: the board gets the room
    g = open_page(b, '#board=a4000', size=(390, 844), has_touch=True, is_mobile=True)
    hh = g.evaluate("document.getElementById('bar').getBoundingClientRect().height")
    check(f'phone: the controls fold into a slim top bar ({hh:.0f}px)', hh <= 90 and g.is_visible('#b') and g.is_visible('#s') and not g.is_visible('#oth') and not g.is_visible('#about'))
    sb = g.locator('#s').bounding_box(); vt = g.locator('#v').bounding_box()['y']
    check(f'phone: nothing in the bar hangs over the board (search ends at {sb["y"] + sb["height"]:.0f}, board starts at {vt:.0f})', sb['y'] + sb['height'] <= vt + 1 and g.evaluate("document.getElementById('bar').scrollHeight") <= g.evaluate("document.getElementById('bar').clientHeight") + 1)
    g.evaluate("id => window.__abv.load(id)", 'recd32'); g.wait_for_timeout(300)
    hh = g.evaluate("document.getElementById('bar').getBoundingClientRect().height")
    check(f'phone: the copper-only banner sits on the board, the bar stays slim ({hh:.0f}px)', hh <= 90 and g.is_visible('#copper') and 'not proof' in g.inner_text('#copper'))
    g.evaluate("id => window.__abv.load(id)", 'a4000'); g.wait_for_timeout(300)
    g.click('#menub'); g.wait_for_timeout(200)
    check('phone: the menu button shows the other controls and the layer switches', g.is_visible('#oth') and g.is_visible('#nbtn') and g.is_visible('#about'))
    g.keyboard.press('Escape'); g.wait_for_timeout(200)
    check('phone: Escape closes them again', not g.is_visible('#oth'))
    g.fill('#s', 'U152'); g.press('#s', 'Enter'); g.wait_for_timeout(300)
    pb, vb = g.locator('#pane').bounding_box(), g.locator('#v').bounding_box()
    check(f'phone: the panel is a sheet over the lower part of the board ({pb["height"]:.0f} of {vb["height"]:.0f} px)', g.is_visible('#out') and pb['width'] >= 380 and pb['height'] < 0.6 * vb['height'] and pb['y'] > vb['y'] + 0.3 * vb['height'])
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
    # ---- only the connections between two parts: Shift-click a second part
    g = open_page(b, '#board=a4000&part=U152')
    d = g.evaluate("() => window.__abv.model().data")
    other = g.evaluate("() => window.__abv.star().dests[0][0]")
    x, y = g.evaluate("r => { const o = window.__abv.model().parts.find(p => p.ref === r); return window.__abv.toScreen((o.bb[0] + o.bb[2]) / 2, (o.bb[1] + o.bb[3]) / 2) }", other)
    box = g.query_selector('#c').bounding_box()
    g.keyboard.down('Shift'); g.mouse.click(box['x'] + x, box['y'] + y); g.keyboard.up('Shift'); g.wait_for_timeout(150)
    got = g.evaluate("() => window.__abv.pair()")
    pads = {o[0]: o[3] for o in d['parts']}
    def pair_py(a_, b_):
        nb = {p_[8] for p_ in pads[b_] if p_[8] >= 0}
        return sorted({d['nets'][p_[8]] for p_ in pads[a_] if p_[8] >= 0 and p_[8] in nb})
    check('Shift-click on a connected part shows only the two', got and got['a'] == 'U152' and got['b'] == other and ('U152 ↔ ' + other) in g.inner_text('#out'))
    check('the pair lists exactly the signals the two share in the data', got and sorted(r[0] for r in got['rows']) == pair_py('U152', other))
    check('the pair is in the link', f'with={other}' in g.evaluate("location.hash"))
    check('the pair draws only lines to the other part', g.evaluate("() => window.__abv.star().dests.map(d => d[0])") == [other])
    g.keyboard.press('Escape'); g.wait_for_timeout(100)
    check('Escape goes back to all of the part\'s connections', g.evaluate("() => window.__abv.pair()") is None and 'with=' not in g.evaluate("location.hash") and g.inner_text('#out').startswith('U152'))
    g.close()
    g = open_page(b, f'#board=a4000&part=U152&with={other}')
    check('a link with=… opens the pair', (g.evaluate("() => window.__abv.pair()") or {}).get('b') == other)
    g.close()
    # the traces between the two stand out: every shared signal but power drawn in a colour of its own, the row's swatch the same
    g = open_page(b, '#board=a2000&part=U100&with=U500'); g.wait_for_timeout(200)
    got = g.evaluate("() => window.__abv.pair()")
    sw = g.eval_on_selector_all('#out .prow2 .sw', 'e => e.map(x => x.style.background)')
    check(f"a pair draws its {len(got['drawn'])} shared signals in colours, power left out, a swatch on each row", [x[0] for x in got['drawn']] == [r[0] for r in got['rows'] if not r[3]] and len(sw) == len(got['drawn']) and len({x[1] for x in got['drawn']}) > 1)
    row = sw[2]
    g.click('#out .prow2 >> nth=2'); g.wait_for_timeout(150)
    pill = g.eval_on_selector_all('#out .pill .sw', 'e => e.map(x => x.style.background)')
    check('a pair row clicked is followed in the colour it was drawn in', pill == [row] and ('signal=' + got['drawn'][2][0]) in urllib.parse.unquote_plus(g.evaluate('location.hash')))
    g.close()
    # a part opened from the board with the panel closed fits in the board left beside the panel (a tester, 24 December 2026:
    # the A4000's power connector opened half under the panel, fitted to the board's width before the panel took its share)
    for bid, ref in (('a4000', 'CN160'), ('a500p', 'CN8'), ('a1200-r1d1', 'CN8')):
        g = open_page(b, '#board=' + bid); g.wait_for_timeout(300)
        pt = g.evaluate("""r => { const a = window.__abv, v = a.view(), o = a.model().parts.find(p => p.ref === r), q = [Math.min(o.body[0], o.body[2], o.body[4]), Math.min(o.body[1], o.body[3], o.body[5]), Math.max(o.body[0], o.body[2], o.body[4]), Math.max(o.body[1], o.body[3], o.body[5])]
          for (let i = 1; i < 12; i++) for (let j = 1; j < 12; j++) { const [X, Y] = v.toScreen(q[0] + (q[2] - q[0]) * i / 12, q[1] + (q[3] - q[1]) * j / 12); if (!a.hitPad(X, Y, 4) && a.hitTrack(X, Y) < 0) return [X, Y] } return null }""", ref)
        box = g.query_selector('#c').bounding_box(); k0 = g.evaluate('window.__abv.view().k')
        g.mouse.click(box['x'] + pt[0], box['y'] + pt[1]); g.wait_for_timeout(400)
        r = g.evaluate("""r => { const a = window.__abv, v = a.view(), o = a.model().parts.find(p => p.ref === r), c = document.getElementById('c').getBoundingClientRect(), pn = document.getElementById('pane').getBoundingClientRect()
          const xs = [o.bb[0], o.bb[2], o.body[0], o.body[2], o.body[4]].map(x => v.toScreen(x, 0)[0] + c.left), ys = [o.bb[1], o.bb[3], o.body[1], o.body[3], o.body[5]].map(y => v.toScreen(0, y)[1] + c.top)
          return [Math.min(...xs) >= c.left && Math.max(...xs) <= Math.min(c.right, pn.left) && Math.min(...ys) >= c.top && Math.max(...ys) <= c.bottom, v.k] }""", ref)
        check(f'{bid}: {ref} opened from the board fits wholly beside the panel (zoom {k0:.3f} -> {r[1]:.3f})', f'part={ref}' in g.evaluate('location.hash') and r[0])
        g.close()
    # three views of a pair, chosen in the panel: the whole board, the other parts hidden, only the two and the traces between them
    BG = """() => { const c = document.getElementById('c'), o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d'); window.__abv.redraw(); x.drawImage(c, 0, 0)
      const h = getComputedStyle(document.documentElement).getPropertyValue('--b-bg').trim() || '#111418', w = [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), p = x.getImageData(0, 0, o.width, o.height).data
      let n = 0; for (let i = 0; i < p.length; i += 4) if (Math.abs(p[i] - w[0]) + Math.abs(p[i + 1] - w[1]) + Math.abs(p[i + 2] - w[2]) < 6) n++; return n / (p.length / 4) }"""
    g = open_page(b, '#board=a2000&part=U100&with=U500', color_scheme='dark'); g.wait_for_timeout(300); g.uncheck('#stl')
    pv = lambda: g.eval_on_selector_all('#out [data-pv]', 'e => e.map(x => x.getAttribute("aria-pressed"))')
    check('a pair offers three views in the panel, the whole board first', pv() == ['true', 'false', 'false'] and (g.evaluate("() => window.__abv.pair()") or {}).get('view') == 0)
    bg0 = g.evaluate(BG); g.click('#out [data-pv="1"]'); g.wait_for_timeout(200); bg1 = g.evaluate(BG); h1 = g.evaluate('location.hash')
    g.click('#out [data-pv="2"]'); g.wait_for_timeout(200); bg2 = g.evaluate(BG)
    check(f'Only these traces leaves most of the board empty, Hide other parts some of it (background {bg0:.2f}, {bg1:.2f}, {bg2:.2f})', pv() == ['false', 'false', 'true'] and bg0 <= bg1 < bg2 and bg2 > 0.5 and 'view' not in h1)
    hid = g.evaluate("""() => { const a = window.__abv, m = a.model(), v = a.view(), pr = a.pair(), keep = new Set([pr.a, pr.b]), on = new Set(pr.drawn.map(x => m.data.nets.indexOf(x[0])))
      for (const o of m.parts) { if (keep.has(o.ref)) continue; for (const d of o.pads) { if (d.L !== 2 && d.L !== v.side || on.has(d.net)) continue; const [X, Y] = v.toScreen(d.x, d.y)
        if (X > 10 && Y > 10 && X < v.W - 10 && Y < v.H - 10 && a.hitPad(X, Y, 0) === d && a.hitTrack(X, Y) < 0) return [o.ref, X, Y] } } return null }""")
    box = g.query_selector('#c').bounding_box(); g.mouse.click(box['x'] + hid[1], box['y'] + hid[2]); g.wait_for_timeout(150)
    check(f'in Only these traces a click where a hidden pad of {hid[0]} is does nothing', 'signal=' not in g.evaluate('location.hash') and (g.evaluate("() => window.__abv.pair()") or {}).get('view') == 2)
    g.keyboard.press('Escape'); g.wait_for_timeout(150); g.evaluate("() => window.__abv.pair()")
    check('leaving the pair brings the whole board back', g.evaluate("() => window.__abv.pair()") is None and abs(g.evaluate(BG) - bg0) < 0.05)
    g.keyboard.down('Shift'); c = g.evaluate("() => { const o = window.__abv.model().parts.find(p => p.ref === 'U500'); return window.__abv.toScreen((o.bb[0] + o.bb[2]) / 2, (o.bb[1] + o.bb[3]) / 2) }")
    g.mouse.click(box['x'] + c[0], box['y'] + c[1]); g.keyboard.up('Shift'); g.wait_for_timeout(150)
    check('pairing again starts on the whole board', (g.evaluate("() => window.__abv.pair()") or {}).get('view') == 0 and pv()[0] == 'true')
    g.click('#out [data-pv="2"]'); g.wait_for_timeout(100); g.click('#v3d'); g.wait_for_function('(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()', timeout=30000); g.wait_for_timeout(300)
    check('in 3D only the two parts stand on the board', g.evaluate('window.__abv.d3().only') == 'U100,U500')
    g.click('#out [data-pv="0"]'); g.wait_for_timeout(300)
    check('and every part again on the whole board', g.evaluate('window.__abv.d3().only') == '')
    g.close()
    # a click right on a pad follows its signal, even where a star line crosses the pad (a tester, 24 December 2026: it
    # opened the line's part and zoomed out instead, when no track of the pad ran under the pointer)
    ON_LINE = """() => { const a = window.__abv, m = a.model(), v = a.view(), pr = a.pair(), s = a.star(), mine = new Set([s.from, ...(pr ? [pr.b] : [])])
      for (const o of m.parts) { if (mine.has(o.ref)) continue; for (const d of o.pads) { if (d.net < 0 || d.L !== 2 && d.L !== v.side) continue
        const [X, Y] = v.toScreen(d.x, d.y); if (X < 10 || Y < 10 || X > v.W - 10 || Y > v.H - 10 || a.hitPad(X, Y, 0) !== d || !a.lineAt(X, Y) || a.hitTrack(X, Y) === d.net) continue
        return [o.ref, d.n, X, Y, m.data.nets[d.net]] } } return null }"""
    for hash in ('#board=a2000&part=U100&with=U500', '#board=a2000&part=U100'):
        g = open_page(b, hash); g.wait_for_timeout(200)
        hit = g.evaluate(ON_LINE); box = g.query_selector('#c').bounding_box()
        if not hit: check(f'{hash}: a pad under a star line to click', False); g.close(); continue
        k0 = g.evaluate('[window.__abv.view().k, window.__abv.view().ox, window.__abv.view().oy]')
        g.mouse.click(box['x'] + hit[2], box['y'] + hit[3]); g.wait_for_timeout(150)
        k1 = g.evaluate('[window.__abv.view().k, window.__abv.view().ox, window.__abv.view().oy]'); h = g.evaluate('location.hash')[1:].split('&')
        h = [urllib.parse.unquote_plus(x) for x in h]
        check(f'{hash}: a click on {hit[0]} pin {hit[1]} under a star line follows {hit[4]} and keeps the view and the open part ({h})',
              k0 == k1 and 'part=U100' in h and (('with=U500' in h) == ('with=' in hash)) and 'signal=' + hit[4] in h)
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
        else: check(f'{bid}: power and ground are named for the board', len(d.get('power', [])) >= (5 if bid == 'blizzard-1260' else 6))   # the card has five: GND, +5V, +3V3, VCPU, VRTC

    # ---- a copper-only board from Sprint-Layout and Gerbers
    g = open_page(b, '#board=recd32&part=U30')
    o = g.inner_text('#out')
    check('Sprint board: the banner says connections come from copper only', g.is_visible('#copper') and 'not proof' in g.inner_text('#copper'))
    check('Sprint board: pads, never pins, with the file-order note', 'Pads (44)' in o and 'not by pin' in o and 'Pin ' not in o and '44 pads' in o)
    check('Sprint board: the switch names inner-plane nets, not power and ground', 'Include inner-plane nets' in o and 'power and ground' not in o)
    g.click('#out .prow > .r[data-n="3"]'); g.wait_for_timeout(100); o = g.inner_text('#out')
    check('Sprint board: choosing a pad says pad', 'Only pad 3' in o and 'pin=3' in g.evaluate('location.hash'))
    g.close()
    WORDS = """() => [document.body.innerText, ...[...document.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label'))].join('\\n').replace(/pin or pad|no pin numbers|not by pin/g, '')"""
    g = open_page(b, '#board=recd32&part=U30&pin=3'); t1 = g.evaluate(WORDS)
    net = g.evaluate("() => { const m = window.__abv.model(); return m.data.nets[m.parts.find(p => p.ref === 'U30').pads[2].net] }"); g.close()
    g = open_page(b, '#board=recd32&signal=' + urllib.parse.quote(net)); t2 = g.evaluate(WORDS)
    check('Sprint board: no "pin" with a pad chosen or its signal listed', 'pad 3' in t1 and 'U30 pad 3' in t2 and not re.search(r'\bpins?\b', t1 + t2, re.I))
    g.evaluate("id => window.__abv.load(id)", 'a4000'); g.wait_for_timeout(300)
    check('a KiCad board has no copper-only banner', not g.is_visible('#copper'))
    g.close()

    # ---- the meter block (meterui.ts)
    g = open_page(b, '#board=a4000&part=U152'); mt = lambda: g.inner_text('#meter')
    check('meter: one closed line, no plugin offered', g.is_visible('#mtbar') and not g.is_visible('#mtbody') and g.locator('#meter', has_text='Connect').locator('button:visible', has_text='Connect').count() == 0)
    g.locator('#cv, #v canvas').first.focus(); g.keyboard.press('m'); g.select_option('#mtround', 'supply'); g.wait_for_timeout(200); first = g.inner_text('#mtwhere b')
    check('meter: a round starts at a supply, with what to expect', 'Expected 5 V' in mt() and ' left' in mt())
    g.keyboard.type('4.2'); g.keyboard.press('Enter'); g.wait_for_timeout(200)
    check('meter: saved, told, and on to the next pin', '4.2 V, 0.8 V below what is expected' in mt() and g.inner_text('#mtwhere b') != first and g.evaluate("()=>document.activeElement.id") == 'mtin')
    check('meter: a round follows one signal at a time', g.locator('#out .pill').count() == 1)
    g.keyboard.type('junk'); g.keyboard.press('Enter'); check('meter: not a reading', 'Type a reading' in mt() and '1 reading' in g.inner_text('#mtbar'))
    g.click('#nbtn'); check('meter: only under the details', not g.is_visible('#meter')); g.click('#tabd'); check('meter: back with the details', g.is_visible('#mtbody'))
    g.evaluate("id => window.__abv.load(id)", 'rea1200-r17'); g.wait_for_timeout(300); check('meter: another board has its own readings', '1 reading' not in g.inner_text('#mtbar'))
    g.evaluate("id => window.__abv.load(id)", 'a4000'); g.wait_for_timeout(300); check('meter: readings are kept with the board', '1 reading' in g.inner_text('#mtbar'))
    g.set_viewport_size({'width': 390, 'height': 800}); g.wait_for_timeout(200); check('meter: fits a phone', g.evaluate("()=>{const e=document.getElementById('meter');return e.scrollWidth<=e.clientWidth}"))
    g.close()

    # ---- a Sprint-Layout board with its designer's names (board.yaml, `names`)
    g = open_page(b, '#board=rea1200-r17&part=U5&pin=4'); o = g.inner_text('#out')
    check('named Sprint board: pins with their numbers, no banner', not g.is_visible('#copper') and 'Only pin 4' in o and 'not by pin' not in o)
    g.evaluate("id => window.__abv.load(id)", 'rea1200-r15'); g.wait_for_timeout(300); g.fill('#s', 'Q50'); g.press('#s', 'Enter'); g.wait_for_timeout(300); o = g.inner_text('#out')
    check('named Sprint board: a pin whose number is not known says so', '?1' in o and '?3' in o)
    g.close()
    g = open_page(b, '#board=a4000&part=U150')
    s0 = g.evaluate('window.__abv.star()')
    check('U150 opens with star lines and a list of connected parts', s0 and len(s0['dests']) > 50 and 'Connected parts (' + str(len(s0['dests'])) + ')' in g.inner_text('#out'))
    check('the power switch says which signals it hides', '(+5V, GND hidden)' in g.inner_text('#out'))
    chips = [r for r, _ in s0['dests'] if re.match(r'(U|IC|Q|XU)\d', r)]
    check('chips come first, the most connected chip at the top', g.inner_text('#out .r.st >> nth=0').startswith(chips[0]))
    check('passives fold away under Other parts', g.locator('#out details.grp').count() == 1)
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
    g.click('#out .prow > .r[data-n="10"]'); g.wait_for_timeout(100)
    s1 = g.evaluate('window.__abv.star()')
    check('a pin row narrows the star to that pin', 'pin=10' in g.evaluate('location.hash') and 0 < len(s1['dests']) < len(s0['dests']) and all(n == 1 for _, n in s1['dests']))
    g.click('#out button:has-text("Show all pins")')
    check('Show all pins brings the whole star back', len(g.evaluate('window.__abv.star()')['dests']) == len(s0['dests']) and 'pin=' not in g.evaluate('location.hash'))
    g = open_page(b, '#board=a4000&part=U150&pin=10')
    check('a link with a pin opens the narrowed star', 'Only pin 10 (' in g.inner_text('#out') and g.evaluate('window.__abv.star()')['dests'] == s1['dests'])
    g.click('#out h2 button:has-text("Close")'); g.fill('#s', 'U150'); g.press('#s', 'Enter'); g.wait_for_timeout(100)
    check('Close forgets the chosen pin', 'Only pin' not in g.inner_text('#out') and 'pin=' not in g.evaluate('location.hash'))
    # A4000D Rev 2 R55.1, A_22: its copper also reaches three ground pins, so no name wins. The panel names the other
    # A_22 pins to probe, and the pins that should not be on it (first seen on the A4000T's _STERM, Discord #reamiga,
    # 16 December 2026; that one went when the A4000T's stray pads were left out of its copper, 20 December 2026)
    g = open_page(b, '#board=a4000-r2&part=R55&pin=1'); o = g.inner_text('#out')
    check('a disputed pin says where its copper goes: the other pins of its name and the odd ones out',
          '5 other A_22 pins (CN651.89' in o and 'C200.2 (GROUND)' in o and 'They cannot all be right' in o)
    # A4000T C165A: its two pins are exchanged against the copper in Chris's data (pin 2, POWER_GOOD, lies on ground
    # copper and pin 1 the other way), so each shows its copper's name and says so. (Until 30 December 2026 pin 2 was
    # disputed and showed the same-revision sheet's hint here; no same-revision board has a disputed pin now.)
    g = open_page(b, '#board=a4000t-r4&part=C165A&pin=2'); o = g.inner_text('#out')
    check('a pin exchanged with another of its part says so, and shows its copper\'s name',
          "The board's data has this pin and pin 1 exchanged" in o and 'GROUND' in o and 'They cannot all be right' not in o)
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
    g.check('#stp'); first = g.inner_text('#out .r.st >> nth=0').split()[0]
    g.click('#out .r.st >> nth=0'); g.wait_for_timeout(100)
    check('opening a connected part from the list shows Back to the first part', g.inner_text('#out').startswith(first) and g.locator('#out h2 button[aria-label="Back to U150"]').count() == 1)
    check('a newly opened part starts without power and ground', not g.is_checked('#stp'))
    g.click('#out h2 button[aria-label="Back to U150"]'); g.wait_for_timeout(100)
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
    g = open_page(b, '#board=a4000&part=CN350')
    pt = g.inner_text('#out .pins .r.pr[data-n="1"]')
    check(f'parallel port: a pin on an unnamed net names the part pins it reaches ({pt!r})', 'board: unnamed net (' in pt and 'no name' not in pt)
    # long port notes wrap, and the panel never scrolls sideways (desktop and phone)
    wide = []
    for bid, ref in [('a4000', 'CN350'), ('a4000', 'CN352'), ('a4000', 'CN160'), ('a2000', 'CN301'), ('a2000', 'CN302'), ('a2000', 'CN400'), ('a500p', 'CN7')]:
        for size in [(1400, 860), (390, 844)]:
            g.close(); g = open_page(b, f'#board={bid}&part={ref}', size=size); g.wait_for_timeout(150)
            if g.evaluate("() => { const o = document.querySelector('#out'); return o.scrollWidth > o.clientWidth + 1 || [...o.querySelectorAll('.pins .r')].some(r => r.scrollWidth > r.clientWidth + 1) }"): wide.append(f'{bid} {ref} {size[0]}')
    check(f'port pin lists wrap long notes and the panel does not scroll sideways ({", ".join(wide) or "none wide"})', not wide)
    # the longest note of any port (the A4000 Rev 2's parallel port, pin 16) is shown whole at every panel width: desktop
    # column, the 761-1099 px slide-over panel, and the phone sheet
    NOTE = """() => { const m = window.__abv.model(), ps = m.data.pinouts.ports, o = document.querySelector('#out'), ob = o.getBoundingClientRect()
      let best = null; for (const p of ps) for (const q of p.pins) if (q[7] && (!best || q[7].length > best[2].length)) best = [p.ref, q[0], q[7]]
      const li = [...o.querySelectorAll('.diffs li')].find(e => e.textContent.includes(best[2]))
      if (!li) return [best[0], best[1], 'not shown']
      const r = li.getBoundingClientRect(), cs = getComputedStyle(li), wrapped = r.height > 2 * parseFloat(cs.lineHeight || '16')
      const fits = r.left >= ob.left - 1 && r.right <= ob.left + o.clientWidth + 1 && li.scrollWidth <= li.clientWidth + 1 && o.scrollWidth <= o.clientWidth + 1
      return [best[0], best[1], fits && wrapped && li.textContent === 'Pin ' + best[1] + ': ' + best[2] && cs.textOverflow !== 'ellipsis' ? 'ok' : `cut: ${Math.round(r.left)}-${Math.round(r.right)} in ${Math.round(ob.left)}+${o.clientWidth}, scroll ${o.scrollWidth}/${o.clientWidth}`] }"""
    cut = []
    for size, kw in [((1400, 860), {}), ((1000, 800), {}), ((800, 800), {}), ((761, 800), {}), ((390, 844), {'has_touch': True, 'is_mobile': True})]:
        g.close(); g = open_page(b, '#board=a4000-r2&part=CN350', size=size, **kw); g.wait_for_timeout(150)
        ref, n, st = g.evaluate(NOTE)
        if (ref, n) != ('CN350', '16') or st != 'ok': cut.append(f'{size[0]} px: {ref} pin {n} {st}')
    check(f'the longest port note (A4000 Rev 2 CN350 pin 16) is shown whole and the panel does not scroll sideways at 1400, 1000, 800, 761 and 390 px ({"; ".join(cut) or "all whole"})', not cut)
    # an unnamed net is named by the part pins it reaches on every kind of port pin, never by its tool-made name
    g.close(); g = open_page(b, '#board=cd32-r3&part=CN13'); pt = g.inner_text('#out .pins .r.pr[data-n="2"]')
    check(f'a not-connected pin on an unnamed net says which part pins it reaches ({pt!r})', 'board: unnamed net (' in pt and ', differs' in pt and 'Net-(' not in pt)
    g.close(); g = open_page(b, '#board=a4000-rb-chris&part=CN900'); pt = g.inner_text('#out .pins .r.pr[data-n="31"]')
    check(f'an unconfirmed pin on an unnamed net says which part pins it reaches ({pt!r})', 'not confirmed' in pt and '(board: unnamed net (' in pt and 'Net-(' not in pt)
    g.close()
    g = open_page(b, '#board=a600-r2a&part=CN7')
    t = g.inner_text('#out .port')
    check("parallel port: pins show their own sheet's name where it differs, and the page it is from", 'Pin names from the A600 Rev 2 schematic (another revision), page 8' in t and 'sheet: _AUTO' in g.inner_text('#out .pins .r[data-n="14"]') and 'sheet:' not in g.inner_text('#out .pins .r[data-n="2"]'))
    check('parallel port: the ground pins are on GROUND (A600 film marks no longer join the supplies)', all('GROUND' in g.inner_text(f'#out .pins .r[data-n="{n}"]') for n in range(18, 26)))
    g.close(); g = open_page(b, '#board=a2386&part=U413')
    row = lambda n: g.inner_text(f'#out .prow > .r[data-n="{n}"]')
    check(f'A2386: chip pins on the VCC and GND planes show those nets, named from the plane layers ({row(13)!r}, {row(7)!r})', 'VCC' in row(13) and 'GND' in row(7))
    g.click('#out .prow > .r[data-n="13"]'); g.wait_for_timeout(150); o = g.inner_text('#out')
    check('A2386: choosing the VCC pin lists the pins on VCC', 'VCC' in o and 'pin=13' in g.evaluate('location.hash') and 'U101' in o)
    g.close()
    # (Until 31 December 2026 a check here opened the A4000 Rev 2's floppy port, whose pin 8 was disputed, and wanted
    # "unsure" and never "no connection" on it. No port on any board has a disputed pin now; ports.test.ts keeps the wording.)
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

    # ---- bench notes: a quick card at the pointer, flags on the board, drag a flag to re-attach (design 2026-12-19)
    g = open_page(b, '#board=a4000')
    cvr = g.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
    A = 'window.__abv'
    notes_all = lambda pg: pg.evaluate(A + '.notes().all().map(n => [n.id, n.at.kind, n.at.part || "", n.at.pin || "", n.text])')
    card = lambda pg: pg.evaluate(A + '.noteCard()')
    # U152 in the middle, two of its pins on screen
    PLACE_N = "() => { const a = window.__abv, v = a.view(), q = a.model().parts.find(p => p.ref === 'U152'), d = q.pads[2]; v.k = 1.2; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; a.redraw(); const e = q.pads.find(x => { const [X, Y] = v.toScreen(x.x, x.y); return Math.abs(Y - v.H / 2) < 5 && Math.abs(X - v.W / 2) > 40 && Math.abs(X - v.W / 2) < 160 }); return [...v.toScreen(d.x, d.y), d.n, ...v.toScreen(e.x, e.y), e.n] }"
    pad = g.evaluate(PLACE_N)
    P1 = (cvr[0] + pad[0], cvr[1] + pad[1]); P2 = (cvr[0] + pad[3], cvr[1] + pad[4])
    g.click('#mbtn'); g.click('#nadd')
    check('Add note under More says where to click, on the board', g.is_visible('#placing') and 'Esc' in g.inner_text('#placing'))
    g.mouse.click(cvr[0] + 300, cvr[1] + 300)
    check('the click opens the quick card on the board, not the panel', g.is_visible('#qcard') and g.is_visible('#qte') and not g.is_visible('#notes') and not g.is_visible('#placing'))
    g.keyboard.press('Escape')
    check('Escape cancels a new note and gives the keyboard back to the board', not g.is_visible('#qcard') and notes_all(g) == [] and g.evaluate('document.activeElement.id') == 'c')
    # N over a pin: the card names the pin and its signal; Enter saves; the panel is not touched
    g.mouse.move(*P1); g.wait_for_timeout(50)
    check('the pin tooltip says N adds a note', 'N: add a note' in g.inner_text('#tip'))
    pane0 = g.evaluate("document.body.classList.contains('pane')")
    g.keyboard.press('n'); g.wait_for_timeout(50)
    check(f'N over a pin opens the card for that pin ({g.inner_text("#qcard .qhead")[:40]!r})', g.is_visible('#qte') and f'Note on U152 pin {pad[2]}' in g.inner_text('#qcard .qhead'))
    box = g.locator('#qcard').bounding_box()
    check('the card never covers the pin it is for', not (box['x'] <= P1[0] <= box['x'] + box['width'] and box['y'] <= P1[1] <= box['y'] + box['height']))
    g.keyboard.type('4.9 V measured'); g.keyboard.press('Shift+Enter'); g.keyboard.type('replaced C150'); g.keyboard.press('Enter'); g.wait_for_timeout(100)
    ns = notes_all(g)
    check('Enter saves, Shift+Enter is a new line, the note is on the pin', len(ns) == 1 and ns[0][1:] == ['pin', 'U152', pad[2], '4.9 V measured\nreplaced C150'])
    check('saving closes the card and gives the keyboard back to the board; the panel is as it was', not g.is_visible('#qcard') and g.evaluate('document.activeElement.id') == 'c' and g.evaluate("document.body.classList.contains('pane')") == pane0)
    check('a flag stands on the board for the note', len(g.evaluate(A + '.flags()')) == 1)
    # Alt+N: the board spot even over a part; Shift+N: the part
    g.mouse.move(cvr[0] + 300, cvr[1] + 300); g.keyboard.press('Alt+n'); g.wait_for_timeout(50)
    check('Alt+N notes the board spot', 'board spot' in g.inner_text('#qcard .qhead')); g.keyboard.type('Reflowed Gary socket'); g.keyboard.press('Enter')
    g.mouse.move(*P2); g.keyboard.press('Shift+n'); g.wait_for_timeout(50)
    check('Shift+N notes the part the pin is on', 'Note on U152' in g.inner_text('#qcard .qhead') and 'pin' not in g.inner_text('#qcard .qhead b')); g.keyboard.press('Escape')
    # a double-click: a note, and the click before it leaves the followed signals as they were
    hash0 = g.evaluate('location.hash')
    g.mouse.dblclick(*P2); g.wait_for_timeout(150)
    check('a double-click on a pin opens the card for it', g.is_visible('#qte') and f'pin {pad[5]}' in g.inner_text('#qcard .qhead'))
    g.keyboard.type('no clock'); g.keyboard.press('Enter'); g.wait_for_timeout(100)
    check(f'the double-click did not leave a signal followed ({hash0} -> {g.evaluate("location.hash")})', g.evaluate('location.hash') == hash0)
    check('three notes, one per place', sorted(n[1] for n in notes_all(g)) == ['board', 'pin', 'pin'])
    # hover and click a flag
    fl = g.evaluate(A + ".flags().find(f => f.ids.length === 1 && window.__abv.notes().all().find(n => n.id === f.ids[0]).text.startsWith('4.9'))")
    F1 = (cvr[0] + (fl['l'] + fl['r']) / 2, cvr[1] + (fl['t'] + fl['b']) / 2)
    g.mouse.move(*F1); g.wait_for_timeout(80)
    check('hovering a flag shows its note', '4.9 V measured' in g.inner_text('#tip'))
    g.mouse.click(*F1); g.wait_for_timeout(80)
    check('clicking a flag opens the note to read, with Edit, + Add line, Move and Delete', g.is_visible('#qcard .qtext') and '4.9 V measured' in g.inner_text('#qcard')
          and all(g.is_visible(f'#qcard button:has-text("{t}")') for t in ('Edit', '+ Add line', 'Delete')))
    check('a click on the flag did not follow the pin under it', g.evaluate('location.hash') == hash0)
    g.click('#qcard button:has-text("+ Add line")'); g.keyboard.type('5.0 V after'); g.keyboard.press('Enter'); g.wait_for_timeout(80)
    t1 = [n for n in notes_all(g) if n[4].startswith('4.9')][0][4]
    check(f'+ Add line adds a dated line ({t1!r})', t1.startswith('4.9 V measured\nreplaced C150\n') and t1.endswith(': 5.0 V after'))
    check('a click on the pin itself still follows its signal', (g.mouse.click(*P1), g.wait_for_timeout(100), g.evaluate('location.hash') != hash0)[-1]); g.keyboard.press('Escape'); g.keyboard.press('Escape')
    g.evaluate("document.getElementById('clr').click()"); g.wait_for_timeout(50)
    pad2 = g.evaluate(PLACE_N); g.wait_for_timeout(50); P2 = (cvr[0] + pad2[3], cvr[1] + pad2[4])
    # drag a flag onto another pin: the same note, attached there; Esc cancels a drag; undo puts it back
    nid = [n for n in notes_all(g) if n[4].startswith('4.9')][0][0]
    fl = g.evaluate(A + f".flags().find(f => f.ids[0] === '{nid}')"); F1 = (cvr[0] + (fl['l'] + fl['r']) / 2, cvr[1] + (fl['t'] + fl['b']) / 2)
    g.mouse.move(*F1); g.mouse.down(); g.mouse.move(F1[0] + 20, F1[1] + 10, steps=3); g.mouse.move(*P2, steps=6); g.wait_for_timeout(50)
    dr = card(g)['drag']
    check(f'dragging a flag shows what it will attach to ({dr})', dr and dr['id'] == nid and dr['to'] == {'kind': 'pin', 'part': 'U152', 'pin': pad2[5]})
    g.keyboard.press('Escape'); g.mouse.up(); g.wait_for_timeout(50)
    check('Esc during a drag cancels it', card(g)['drag'] is None and [n for n in notes_all(g) if n[0] == nid][0][3] == pad[2])
    fl = g.evaluate(A + f".flags().find(f => f.ids[0] === '{nid}')"); F1 = (cvr[0] + (fl['l'] + fl['r']) / 2, cvr[1] + (fl['t'] + fl['b']) / 2)
    g.mouse.move(*F1); g.mouse.down(); g.mouse.move(F1[0] + 20, F1[1] + 10, steps=3); g.mouse.move(*P2, steps=6); g.mouse.up(); g.wait_for_timeout(100)
    moved = [n for n in notes_all(g) if n[0] == nid][0]
    check(f'dropped on another pin, the note is attached there with its text unchanged ({moved[3]})', moved[1:4] == ['pin', 'U152', pad2[5]] and moved[4] == t1)
    check('the toast offers Undo', g.is_visible('#toast button:has-text("Undo")') and 'moved' in g.inner_text('#toast'))
    g.focus('#c'); g.keyboard.press('Control+z'); g.wait_for_timeout(100)
    back = [n for n in notes_all(g) if n[0] == nid][0]
    check('Ctrl+Z puts the note back on its pin', back[3] == pad[2] and back[4] == t1)
    # delete, then undo from the toast
    g.evaluate(A + f".notes().all()") ; fl = g.evaluate(A + f".flags().find(f => f.ids[0] === '{nid}')"); g.mouse.click(cvr[0] + (fl['l'] + fl['r']) / 2, cvr[1] + (fl['t'] + fl['b']) / 2); g.wait_for_timeout(80)
    g.click('#qcard button:has-text("Delete")'); g.wait_for_timeout(80)
    check('Delete removes the note at once and offers Undo', nid not in [n[0] for n in notes_all(g)] and g.is_visible('#toast button:has-text("Undo")'))
    g.click('#toast button:has-text("Undo")'); g.wait_for_timeout(80)
    check('Undo brings the deleted note back', [n for n in notes_all(g) if n[0] == nid][0][4] == t1)
    check('the Notes button counts them', g.inner_text('#ncount') == '3')
    g.click('#nbtn'); g.wait_for_timeout(80)
    check('the Notes list shows every note', g.locator('#notes .nr').count() == 3 and g.locator('#notes .nr:has-text("U152 pin ' + pad[2] + '")').count() == 1)
    g.click('#notes .nr:has-text("Reflowed")'); g.wait_for_timeout(100)
    check('a note in the list opens its card on the board', g.is_visible('#qcard .qtext') and 'Reflowed' in g.inner_text('#qcard'))
    g.keyboard.press('Escape'); g.focus('#c'); g.keyboard.press(']'); g.wait_for_timeout(100)
    check('] goes to a note and shows it', g.is_visible('#qcard .qtext'))
    g.keyboard.press('Escape')
    check('notes never go into the link', 'note' not in g.evaluate('location.hash').lower())
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready')
    check('notes are still there after a reload', len(notes_all(g)) == 3)
    g.fill('#s', 'U152'); g.press('#s', 'Enter'); g.wait_for_timeout(100)
    check('the part view offers a note on the part', '+ Note on U152' in g.inner_text('#out'))
    check('noted pins are marked in the pins list', g.locator('#out .pins2 .nmark').count() == 2)
    g.click('#out button:has-text("+ Note on U152")'); g.wait_for_timeout(80)
    check('+ Note on U152 opens the quick card, and the part view stays', g.is_visible('#qte') and 'Note on U152' in g.inner_text('#qcard .qhead') and g.is_visible('#out .pins2'))
    g.keyboard.type('changed my mind'); g.keyboard.press('Escape'); g.wait_for_timeout(80)
    check('Escape after typing closes at once and offers Undo', not g.is_visible('#qcard') and g.is_visible('#toast button:has-text("Undo")'))
    g.click('#toast button:has-text("Undo")'); g.wait_for_timeout(80)
    check('Undo brings the typed text back', g.is_visible('#qte') and g.input_value('#qte') == 'changed my mind'); g.keyboard.press('Escape')
    g.click('#out h2 button:has-text("Close")'); g.click('#nbtn')
    with g.expect_download(timeout=5000) as dl: g.click('#nexp')
    f = R + '/build/shots/notes.json'; dl.value.save_as(f)
    check(f'Export my notes saves them to a file ({dl.value.suggested_filename})', '"text": "Reflowed Gary socket"' in open(f).read() and dl.value.suggested_filename.startswith('a4000-'))
    h = open_page(b, '#board=a4000'); h.set_input_files('#nimp', f); h.wait_for_timeout(200)
    check('Import shows the notes beside yours, named after the file', 'Imported' in h.inner_text('#toast') and h.locator('#notes .nsrc').count() == 1 and len(h.evaluate(A + '.notes().all()')) == 0 and h.evaluate(A + '.notesShown()') == 3)
    check('imported notes have flags too, drawn as not yours', len(h.evaluate(A + '.flags()')) >= 1 and h.evaluate(A + '.flags().every(f => !f.mine)'))
    h.uncheck('#notes .nsrc input'); h.wait_for_timeout(80)
    check('an imported set can be hidden', h.evaluate(A + '.notesShown()') == 0)
    h.click('#laybtn'); check('Layers lists the imported set with its own switch', h.locator('#nsrcs input').count() == 1 and not h.is_checked('#nsrcs input')); h.keyboard.press('Escape')
    h.check('#notes .nsrc input'); h.click('#notes .nsrc button:has-text("Move into my notes")'); h.wait_for_timeout(80)
    check('Move into my notes makes them yours', len(h.evaluate(A + '.notes().all()')) == 3 and h.locator('#notes .nsrc').count() == 0)
    h.click('#notes .nr:has-text("Reflowed")'); h.click('#qcard button:has-text("Edit")'); h.fill('#qte', 'Reflowed Gary socket, replaced C150'); h.keyboard.press('Enter')
    with h.expect_download() as dl: h.click('#nexp')
    dl.value.save_as(f); g.set_input_files('#nimp', f); g.wait_for_timeout(200)
    check('sent back, the notes merge: the newer edit wins', 'updated' in g.inner_text('#status') and 'replaced C150' in g.text_content('#notes'))
    h.select_option('#b', 'a2000'); h.wait_for_timeout(500); h.set_input_files('#nimp', f); h.wait_for_timeout(200)
    check('notes for another board are refused, by name', 'for board a4000' in h.text_content('#notes'))
    check('search finds note text', (g.fill('#s', 'C150'), g.wait_for_timeout(100), g.locator('#out h2:has-text("Notes (")').count() == 1)[-1])
    g.fill('#s', '')
    # two tabs on the same board keep each other's notes
    ctx = b.new_context(viewport={'width': 1400, 'height': 860}); t1, t2 = ctx.new_page(), ctx.new_page()
    for t in (t1, t2): t.goto(URL.split('#')[0] + '#board=a2000'); t.wait_for_function('window.__abv && window.__abv.ready')
    for t, w in ((t1, 'tab one'), (t2, 'tab two')):
        r = t.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
        t.mouse.move(r[0] + 200 + len(w) * 20, r[1] + 200); t.keyboard.press('Alt+n'); t.keyboard.type(w); t.keyboard.press('Enter')
    t1.reload(); t1.wait_for_function('window.__abv && window.__abv.ready')
    check('two tabs on the same board keep each other\'s notes', sorted(t1.evaluate('window.__abv.notes().all().map(n => n.text)')) == ['tab one', 'tab two'])
    r = t1.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
    t1.mouse.move(r[0] + 400, r[1] + 300); t1.keyboard.press('Alt+n'); t1.keyboard.type('half written'); t1.select_option('#b', 'a500p'); t1.wait_for_timeout(500)
    t1.select_option('#b', 'a2000'); t1.wait_for_timeout(500)
    check('switching boards saves a half-written note instead of dropping it', 'half written' in t1.evaluate('window.__abv.notes().all().map(n => n.text)'))
    ctx.close()
    # phone: the pin under a flag still gives its card; the flag opens the note; the card docks at the bottom; long-press adds
    ph = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True).new_page()
    ph.goto(URL.split('#')[0] + '#board=a4000'); ph.wait_for_function('window.__abv && window.__abv.ready')
    q = ph.evaluate("() => { const a = window.__abv, v = a.view(), d = a.model().parts.find(p => p.ref === 'U152').pads[2]; v.k = .8; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; a.redraw(); a.notes().save({ id: 'pn', at: { kind: 'pin', part: 'U152', pin: d.n }, text: 'tested', t: Date.now() }); a.redraw(); const r = document.getElementById('c').getBoundingClientRect(); return [r.left + v.W / 2, r.top + v.H / 2, r.left, r.top] }")
    ph.wait_for_timeout(100); ph.touchscreen.tap(q[0], q[1]); ph.wait_for_timeout(150)
    check('on a phone, tapping a noted pin shows the pin card with its note', ph.is_visible('#tip button:has-text("Edit note")') and 'tested' in ph.inner_text('#tip'))
    ph.click('#tip button:has-text("Edit note")'); ph.wait_for_timeout(150)
    cb = ph.locator('#qcard').bounding_box(); vb = ph.locator('#v').bounding_box()
    check(f'on a phone the card docks at the bottom of the board ({cb})', ph.is_visible('#qte') and cb['width'] >= 360 and abs(cb['y'] + cb['height'] - (vb['y'] + vb['height'])) < 12 and ph.is_visible('#qcard button:has-text("Save")'))
    ph.click('#qcard button:has-text("Cancel")'); ph.wait_for_timeout(100)
    fl = ph.evaluate("window.__abv.flags()[0]"); ph.touchscreen.tap(q[2] + (fl['l'] + fl['r']) / 2, q[3] + (fl['t'] + fl['b']) / 2); ph.wait_for_timeout(150)
    check('on a phone, tapping a flag opens its note, with Move for re-attaching', ph.is_visible('#qcard .qtext') and ph.is_visible('#qcard button:has-text("Move")'))
    pin0 = ph.evaluate("window.__abv.notes().all()[0].at")
    ph.click('#qcard button:has-text("Move")'); ph.wait_for_timeout(80)
    check('Move asks where the note goes', ph.is_visible('#placing') and 'Tap' in ph.inner_text('#placing'))
    ph.touchscreen.tap(q[2] + 60, q[3] + 120); ph.wait_for_timeout(120)
    at1 = ph.evaluate("window.__abv.notes().all()[0]")
    check(f'a tap attaches the note there, text unchanged ({pin0} -> {at1["at"]})', at1['text'] == 'tested' and at1['at'] != pin0)
    ph.evaluate("([x, y]) => { const c = document.getElementById('c'), o = { pointerId: 9, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, bubbles: true }; c.dispatchEvent(new PointerEvent('pointerdown', o)); setTimeout(() => c.dispatchEvent(new PointerEvent('pointerup', o)), 650) }", [q[2] + 200, q[3] + 220]); ph.wait_for_timeout(800)
    check('on a phone a long-press on the board opens a new note there', ph.is_visible('#qte'))
    ph.context.close()
    if not g.is_visible('#not'): g.click('#laybtn')
    g.uncheck('#not'); g.wait_for_timeout(100); check('the My notes switch hides their flags', g.evaluate('window.__abv.flags().every(f => !f.mine)') and g.evaluate('window.__abv.notesShown()') == g.evaluate('window.__abv.notes().everything().length - window.__abv.notes().all().length'))
    g.check('#not'); g.keyboard.press('Escape')

    # ---- status keys: 1 OK, 2 Bad, 3 Check on what is under the pointer (step 2 of the quick-notes design)
    g = open_page(b, '#board=a4000')
    cvr = g.evaluate("(() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left, r.top] })()")
    pad = g.evaluate(PLACE_N); P1 = (cvr[0] + pad[0], cvr[1] + pad[1]); P2 = (cvr[0] + pad[3], cvr[1] + pad[4])
    sts = lambda: sorted((n['at'].get('pin', n['at']['kind']), n.get('status'), n['text']) for n in g.evaluate('window.__abv.notes().all()'))
    g.mouse.move(*P1); g.keyboard.press('2'); g.wait_for_timeout(80)
    check(f'2 over a pin marks it Bad, no card, no text needed ({sts()})', sts() == [(pad[2], 'bad', '')] and not g.is_visible('#qcard') and 'Bad' in g.inner_text('#toast'))
    fs = g.evaluate('window.__abv.flags()')
    check('a status gets a flag on the board', len(fs) == 1)
    g.keyboard.press('2'); g.wait_for_timeout(80)
    check('the same key again clears it (a note with no text goes)', sts() == [])
    g.keyboard.press('Control+z'); g.wait_for_timeout(80)
    check('Ctrl+Z brings it back', sts() == [(pad[2], 'bad', '')])
    g.keyboard.press('3'); g.wait_for_timeout(80)
    check('another key changes it', sts() == [(pad[2], 'check', '')])
    g.mouse.move(*P2); g.keyboard.press('1'); g.wait_for_timeout(80)
    check('1 marks another pin OK', (pad[5], 'ok', '') in sts() and len(sts()) == 2)
    g.mouse.move(*P1); g.keyboard.press('n'); g.wait_for_timeout(80)
    check('N on a marked pin opens its card with the status shown', g.is_visible('#qte') and g.get_attribute('#qcard .qs-check', 'aria-pressed') == 'true')
    g.keyboard.type('4.6 V, low'); g.keyboard.press('Enter'); g.wait_for_timeout(80)
    check('the text goes with the status', (pad[2], 'check', '4.6 V, low') in sts())
    g.mouse.move(*P1); g.keyboard.press('3'); g.wait_for_timeout(80)
    check('clearing the status of a note with text keeps the note', (pad[2], None, '4.6 V, low') in sts())
    g.click('#nbtn'); g.wait_for_timeout(80)
    check('the Notes list shows the status', g.locator('#notes .nr .qsg[aria-label="OK"]').count() == 1)
    g.mouse.move(*P2); g.wait_for_timeout(50)
    fl = g.evaluate('window.__abv.flags().find(f => f.ids.length === 1 && window.__abv.notes().all().find(n => n.id === f.ids[0]).status === "ok")')
    g.mouse.move(cvr[0] + (fl['l'] + fl['r']) / 2, cvr[1] + (fl['t'] + fl['b']) / 2); g.wait_for_timeout(80)
    check('hovering a status flag says the status', 'OK' in g.inner_text('#tip'))
    g.keyboard.press('2'); g.wait_for_timeout(80)
    check('a status key over a flag changes that note', (pad[5], 'bad', '') in sts())
    g.fill('#s', 'U152'); g.press('#s', 'Enter'); g.wait_for_timeout(100)
    check('the pins list shows a pin marked Bad', g.locator('#out .pins2 .nmark[aria-label="Bad"]').count() == 1)
    # ---- note colours (owner, 20 December 2026): White, Red, Green, Yellow swatches in the card; none is the theme's colour
    g.keyboard.press('Escape'); g.keyboard.press('Escape'); g.evaluate("document.getElementById('clr').click()")
    pad = g.evaluate(PLACE_N)
    g.mouse.move(cvr[0] + 250, cvr[1] + 250); g.keyboard.press('Alt+n'); g.wait_for_timeout(80)   # a spot clear of the other flags
    sw = g.evaluate("[...document.querySelectorAll('#qcard .qcol button')].map(b => [b.getAttribute('aria-label'), b.getAttribute('aria-pressed')])")
    check(f'the note card has White, Red, Green and Yellow swatches, none chosen for a new note ({sw})', sw == [['White', 'false'], ['Red', 'false'], ['Green', 'false'], ['Yellow', 'false']])
    tabs = []
    for _ in range(12):
        g.keyboard.press('Tab'); tabs.append(g.evaluate("document.activeElement.closest('.qcol') ? document.activeElement.getAttribute('aria-label') : ''"))
    check(f'the swatches are reached with Tab ({tabs})', 'White' in tabs and 'Yellow' in tabs)
    g.focus('#qte'); g.click('#qcard .qcol button[aria-label="Red"]'); g.wait_for_timeout(50)
    check('a click picks the colour, marked with a tick, and typing goes on in the text box',
          g.get_attribute('#qcard .qcol button[aria-label="Red"]', 'aria-pressed') == 'true' and g.inner_text('#qcard .qcol button[aria-label="Red"]').strip() == '✓' and g.evaluate("document.activeElement.id") == 'qte')
    g.keyboard.type('red part note'); g.keyboard.press('Enter'); g.wait_for_timeout(100)
    rn = g.evaluate("window.__abv.notes().all().find(n => n.text === 'red part note')")
    check(f'Enter saves the note with its colour ({rn and rn.get("colour")})', rn is not None and rn.get('colour') == 'red' and not g.is_visible('#qcard'))
    PX = "([s, x, y]) => { const c = document.querySelector(s), d = devicePixelRatio || 1; return [...c.getContext('2d').getImageData(Math.round(x * d), Math.round(y * d), 1, 1).data].slice(0, 3) }"
    near = lambda a, h: all(abs(a[i] - int(h[1 + 2 * i:3 + 2 * i], 16)) <= 14 for i in range(3))
    g.mouse.move(cvr[0] + 5, cvr[1] + 5); g.wait_for_timeout(80)
    fr = g.evaluate(f"window.__abv.flags().find(f => f.ids[0] === '{rn['id']}')")
    pr = g.evaluate(PX, ['#c', fr['l'] + 3, (fr['t'] + fr['b']) / 2])
    check(f'2D: the flag is drawn red ({fr and fr.get("colour")}, pixel {pr})', fr and fr.get('colour') == 'red' and near(pr, '#ef5350'))
    g.click('#nbtn'); g.wait_for_timeout(80)
    check('the Notes list shows the colour', g.locator('#notes .nr .ncol[aria-label="Red"]').count() == 1)
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready', timeout=30000)
    check('after a reload the note keeps its colour', g.evaluate(f"window.__abv.notes().all().find(n => n.id === '{rn['id']}').colour") == 'red')
    pad = g.evaluate(PLACE_N); g.wait_for_timeout(80)
    fr = g.evaluate(f"window.__abv.flags().find(f => f.ids[0] === '{rn['id']}')"); F1 = (cvr[0] + fr['l'] + 6, cvr[1] + (fr['t'] + fr['b']) / 2)
    g.mouse.click(*F1); g.wait_for_timeout(80)
    check('the card of a coloured note shows its colour chosen', g.get_attribute('#qcard .qcol button[aria-label="Red"]', 'aria-pressed') == 'true')
    g.click('#qcard .qcol button[aria-label="Green"]'); g.wait_for_timeout(80)
    col = lambda: g.evaluate(f"(window.__abv.notes().all().find(n => n.id === '{rn['id']}') || {{}}).colour")
    check('another swatch in the card changes the colour at once', col() == 'green')
    g.click('#qcard .qcol button[aria-label="Green"]'); g.wait_for_timeout(80)
    check('the chosen swatch again clears the colour', col() is None)
    g.keyboard.press('Escape'); g.focus('#c'); g.keyboard.press('Control+z'); g.wait_for_timeout(80)
    check('Ctrl+Z puts the colour back', col() == 'green')
    g.keyboard.press('Control+z'); g.wait_for_timeout(80)
    check('and again, back to red', col() == 'red')
    fr = g.evaluate(f"window.__abv.flags().find(f => f.ids[0] === '{rn['id']}')"); F1 = (cvr[0] + fr['l'] + 6, cvr[1] + (fr['t'] + fr['b']) / 2)
    P3 = (cvr[0] + pad[3], cvr[1] + pad[4])
    g.mouse.move(*F1); g.mouse.down(); g.mouse.move(F1[0] + 20, F1[1] + 10, steps=3); g.mouse.move(*P3, steps=6); g.mouse.up(); g.wait_for_timeout(100)
    mv = g.evaluate(f"window.__abv.notes().all().find(n => n.id === '{rn['id']}')")
    check(f'dragged to another pin, the note keeps its colour ({mv["at"]})', mv['at'] == {'kind': 'pin', 'part': 'U152', 'pin': pad[5]} and mv.get('colour') == 'red')
    # touch: the card has the three buttons
    ph = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True).new_page()
    ph.goto(URL.split('#')[0] + '#board=a2000'); ph.wait_for_function('window.__abv && window.__abv.ready')
    q = ph.evaluate("() => { const r = document.getElementById('c').getBoundingClientRect(); return [r.left + 150, r.top + 250] }")
    ph.evaluate("([x, y]) => { const c = document.getElementById('c'), o = { pointerId: 9, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, bubbles: true }; c.dispatchEvent(new PointerEvent('pointerdown', o)); setTimeout(() => c.dispatchEvent(new PointerEvent('pointerup', o)), 650) }", q); ph.wait_for_timeout(800)
    bb = ph.locator('#qcard .qs-bad').bounding_box()
    check(f'on touch the card has OK, Bad and Check buttons, 44 px high ({bb["height"]:.0f})', ph.is_visible('#qcard .qs-ok') and bb['height'] >= 44)
    ph.click('#qcard .qs-bad'); ph.click('#qcard button:has-text("Save")'); ph.wait_for_timeout(80)
    check('a status set on touch is saved, with no text', [n.get('status') for n in ph.evaluate('window.__abv.notes().all()')] == ['bad'])
    ph.context.close()

    # ---- schematics (site only; the offline file says where they are)
    SCH = "() => window.__abv.sch()"
    def wait_drawn(pg):
        pg.wait_for_function("() => { const s = window.__abv.sch(); return s.drawn || s.error }", timeout=30000); return pg.evaluate(SCH)
    if URL.startswith('file:'):
        g = open_page(b, '#board=a4000')
        g.click('#schb'); g.wait_for_timeout(200)
        check('offline: the Schematic button says the schematics are on the website', 'on the website' in g.inner_text('#spban') and g.locator('#spban a[href^="https://amigainfo.com/"]').count() == 1)
        g.click('#schb'); c = g.evaluate("""() => { const a = window.__abv, m = a.model(), v = a.view(), d = m.parts.find(p => p.ref === 'U152').pads.find(q => q.n === '2')
          v.k = .6; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; a.redraw(); return [v.W / 2, v.H / 2] }""")
        bx = g.query_selector('#c').bounding_box(); g.mouse.click(bx['x'] + c[0], bx['y'] + c[1]); g.wait_for_timeout(200); g.click('#schb'); g.wait_for_timeout(200)
        check('offline: a pin clicked, then Schematic still says where the schematics are', 'on the website' in g.inner_text('#spban') and 'signal=_ROMEN' in g.evaluate('location.hash'))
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
        # a pin clicked with no part open, then Schematic: the sheet opens by that pin's part at its signal, as when the
        # schematic was already open (a tester, 24 December 2026: it opened on the first sheet)
        PIN = """r => { const a = window.__abv, m = a.model(), v = a.view(), pw = new Set(m.data.power ?? []), o = m.parts.find(p => p.ref === r)
          for (const d of o.pads) { if (d.net < 0 || pw.has(d.net) || /^N[$]/.test(m.data.nets[d.net]) || d.L !== 2 && d.L !== v.side) continue   // a named signal, with labels on the sheets
            v.k = .6; v.ox = v.W / 2 - d.x * v.k * v.sx; v.oy = v.H / 2 - d.y * v.k; a.redraw()   // the pin in the middle of the board, near enough to click
            if (a.hitPad(v.W / 2, v.H / 2, 0) === d) return [d.n, v.W / 2, v.H / 2, m.data.nets[d.net]] } return null }"""
        def sch_after_pin(first, panel=True, shot=None):
            pg = open_page(b, '#board=a4000'); pg.wait_for_timeout(300)
            if panel: pg.click('#pbtn'); pg.wait_for_timeout(200)   # the panel open from the start, so that it does not resize the sheet when the signal is followed
            if first: pg.click('#schb'); wait_drawn(pg); pg.wait_for_timeout(300)
            closed = not pg.is_visible('#pane')
            hit = pg.evaluate(PIN, 'U152'); bx = pg.query_selector('#c').bounding_box()
            pg.mouse.click(bx['x'] + hit[1], bx['y'] + hit[2]); pg.wait_for_timeout(500)
            if not first: pg.click('#schb'); wait_drawn(pg); pg.wait_for_timeout(300)
            if shot: pg.screenshot(path=shot)
            s_ = pg.evaluate(SCH); s_['where'] = pg.evaluate("() => window.__abv.schWhere()"); s_['closed'] = closed and pg.is_visible('#pane')
            h_ = pg.evaluate('location.hash'); pg.close(); return hit, s_, h_
        hit, want, _ = sch_after_pin(True)
        hit2, got, h2 = sch_after_pin(False)
        check(f'a pin of U152 clicked ({hit[3]}), then Schematic: the sheet by U152 at that signal, as when it was open first (sheet {got["page"] + 1}, want {want["page"] + 1})',
              hit[0] == hit2[0] and got["page"] == want['page'] and want['page'] != 0 and [round(x) for x in got['at']] == [round(x) for x in want['at']] and 'part=' not in h2 and f'sheet={want["page"] + 1}' in h2)
        # the same with the panel closed: the click opens it, and that narrower sheet keeps the spot it just showed in the middle
        # at its zoom (it had fitted the whole sheet again)
        hit3, got3, _ = sch_after_pin(True, panel=False, shot=f'{R}/build/shots/sch-pin-panel-closed.png')
        w, w3 = want['where'], got3['where']
        check(f'with the panel closed, a pin of U152 clicked opens the panel and the schematic stays on that signal by U152 (centre {w3 and [round(w3["x"]), round(w3["y"])]}, want {[round(w["x"]), round(w["y"])]})',
              got3['closed'] and hit3[0] == hit[0] and got3['page'] == want['page'] and not got3['fitted'] and w3 and abs(w3['x'] - w['x']) < 1 and abs(w3['y'] - w['y']) < 1 and w3['k'] >= w['k'] - 1e-6)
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
        # a disputed pin's "page 4" opens the sheet at the pin, centred (A4000 Rev 2 C200 pin 2 on the Rev B sheet; the
        # A4000T's C165A pin 2 and this board's D307 pin 1 did this before and are no longer disputed)
        g2 = open_page(b, '#board=a4000-r2&part=C200&pin=2'); g2.wait_for_selector('#out button.lnk:has-text("page 4")', timeout=30000)
        g2.click('#out button.lnk:has-text("page 4")'); st2 = wait_drawn(g2); g2.wait_for_timeout(300); st2 = g2.evaluate(SCH)
        sp = st2['spot']
        check(f'"page 4" opens the schematic at C200 pin 2 ({sp})', st2['open'] and st2['set'] == 'A4000_Rb' and st2['page'] == 3 and sp and sp['page'] == 3 and abs(sp['dx']) < 2 and abs(sp['dy']) < 2 and 'sheet=4' in g2.evaluate('location.hash'))
        # ...and the spot is C200's pin 2 on the sheet: the pin number "2" within 3 points, the reference within 20
        near = g2.evaluate("""async ([x, y]) => { const s = await (await fetch('data/sch/A4000_Rb.json')).json()
          const d = w => Math.hypot(Math.max(w[1] - x, 0, x - w[3]), Math.max(w[2] - y, 0, y - w[4]))
          const best = t => Math.min(...s.pages[3].words.filter(w => w[0] === t).map(d)); return [best('2'), best('C200')] }""", [sp['x'], sp['y']]) if sp else None
        check(f'...where the sheet has pin 2 of C200 ({near})', bool(near) and near[0] <= 3 and near[1] <= 20)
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
            # kavanoz: a click on a chip's pin shows its signal by that chip, not on the first sheet with the signal
            g.click('#out h2 button:has-text("Close")'); g.evaluate("() => window.__abv.schOpen(true)")
            xy = g.evaluate("""() => { const a = window.__abv, v = a.view(), m = a.model(), p = m.parts.find(p => p.ref === 'U150')
              const d = p.pads.find(d => d.net >= 0 && !(m.data.power ?? []).includes(d.net) && /^_?[A-Z]+[0-9]*$/.test(m.data.nets[d.net]) && m.nets[d.net].pins.length > 4)
              v.k = Math.max(v.k, 0.08); const [X, Y] = v.toScreen(d.x, d.y); v.ox += v.W / 2 - X; v.oy += v.H / 2 - Y; a.redraw()
              const r = document.getElementById('c').getBoundingClientRect(); const [x, y] = v.toScreen(d.x, d.y); return [r.left + x, r.top + y, m.data.nets[d.net]] }""")
            g.mouse.click(xy[0], xy[1]); g.wait_for_timeout(600); st3 = wait_drawn(g)
            check(f"a click on U150's pin {xy[2]} shows the signal on U150's sheet ({st3['page'] + 1}, U150 on {st_['page'] + 1})", st3['page'] == st_['page'])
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
        # switching board with the schematic open shows the new set's first sheet whole and centred (Stefan's bug)
        g = open_page(b, '#board=a4000&sheet=1'); wait_drawn(g)
        g.click('#szin'); g.click('#szin'); g.wait_for_timeout(200)
        g.select_option('#b', 'cd32-r41'); g.wait_for_function("() => window.__abv.sch().set === 'CD32_R4' && window.__abv.sch().drawn", timeout=30000); g.wait_for_timeout(300)
        check('switching board with the schematic open fits the new sheet in the middle', g.evaluate(SCH)['fitted'])
        # dragging the divider to make the schematic wider or narrower fits the sheet to its new width (Stefan's bug)
        g.click('#szin'); g.click('#szin'); g.wait_for_timeout(200)
        r = g.locator('#spd').bounding_box(); g.mouse.move(r['x'] + r['width'] / 2, r['y'] + 200); g.mouse.down()
        g.mouse.move(r['x'] - 150, r['y'] + 200, steps=6); g.mouse.up(); g.wait_for_timeout(400)
        check('resizing the schematic fits its sheet to the new width', g.evaluate(SCH)['fitted'])
        # ...and with it closed while the window changed size, it is still centred when it opens again
        g.click('#schb'); g.wait_for_timeout(200); g.set_viewport_size({'width': 1680, 'height': 900}); g.wait_for_timeout(300)
        g.select_option('#b', 'a4000'); g.wait_for_timeout(1500); g.click('#schb')
        g.wait_for_function("() => window.__abv.sch().set !== 'CD32_R4' && window.__abv.sch().drawn", timeout=30000); g.wait_for_timeout(300)
        check('a sheet loaded while the schematic was closed is centred when it opens', g.evaluate(SCH)['fitted'])
        # the details panel beside board and schematic: three columns, none over another
        g = open_page(b, '#board=a4000&sheet=1&part=U150', size=(1700, 900)); wait_drawn(g); g.wait_for_timeout(300)
        bx = lambda q: g.evaluate(f"document.querySelector('{q}').getBoundingClientRect().toJSON()")
        v, sp, pn = bx('#v'), bx('#sp'), bx('#pane')
        check(f'board, schematic and details sit side by side ({v["right"]:.0f} <= {sp["left"]:.0f}, {sp["right"]:.0f} <= {pn["left"]:.0f})', v['right'] <= sp['left'] + 0.5 and sp['right'] <= pn['left'] + 0.5 and sp['width'] > 300)
        check('...and the sheet is still drawn whole', g.evaluate(SCH)['drawn'])
        g.close()
        # clicking a part's body in 2D, between its pins, opens it and finds it on the sheets (Stefan, 17 December 2026)
        g = open_page(b, '#board=a4000&sheet=1'); wait_drawn(g); g.wait_for_function(f'({SCH})().drawn', timeout=30000); g.wait_for_timeout(300)
        cw = g.locator('#c').bounding_box()
        pick = g.evaluate(f"""() => {{ const a = window.__abv, v = a.view(), m = a.model()
            for (const o of m.parts) {{ if (!/^U\\d/.test(o.ref) || o.pads.length < 14 || o.side !== v.side) continue
              const [x, y] = v.toScreen((o.bb[0] + o.bb[2]) / 2, (o.bb[1] + o.bb[3]) / 2)
              if (x > 40 && y > 40 && x < {cw['width']} - 40 && y < {cw['height']} - 40) return [o.ref, x, y] }} return null }}""")
        page0 = g.evaluate(SCH)['page']
        g.mouse.click(cw['x'] + pick[1], cw['y'] + pick[2]); g.wait_for_timeout(800)
        s2 = g.evaluate(SCH); h2 = g.inner_text('#out h2') if g.locator('#out h2').count() else ''
        check(f'2D: a click on a part between its pins opens it and finds it on the sheets ({pick[0]}: "{h2[:12]}", sheet {page0 + 1} -> {s2["page"] + 1}, {len(s2["marks"])} marked)', h2.startswith(pick[0]) and any(pick[0] in m['text'] for m in s2['marks']))
        g.close()
        # find on the sheets, next to a board
        g = open_page(b, '#board=a4000&sheet=1'); wait_drawn(g)
        g.fill('#sfind', 'U152'); g.wait_for_timeout(400); f1 = g.evaluate(SCH)
        check(f'find: text on the sheets jumps to the first sheet with it and counts the matches ({g.inner_text("#sfc")})', f1['find']['n'] >= 1 and f1['find']['here'] >= 1 and g.inner_text('#sfc').startswith('1 of'))
        if f1['find']['n'] > 1:
            g.press('#sfind', 'Enter'); g.wait_for_timeout(300)
            check('find: Enter goes to the next match', g.inner_text('#sfc').startswith('2 of') and g.evaluate(SCH)['find']['i'] == 1)
        g.fill('#sfind', 'zzqqxx'); g.wait_for_timeout(200)
        check('find: text that is not there says so', g.inner_text('#sfc') == 'Not found')
        g.press('#sfind', 'Escape'); g.wait_for_timeout(100)
        check('find: Escape clears it and keeps the schematic open', g.input_value('#sfind') == '' and g.is_visible('#sp'))
        g.close()
        # phone: the schematic takes the board's place, with Board | Schematic
        ph = open_page(b, '#board=a4000&part=U152&sheet=3', size=(390, 844), has_touch=True, is_mobile=True)
        wait_drawn(ph)
        check('phone: the schematic replaces the board, with a switch back', ph.is_visible('#sp') and not ph.is_visible('#v') and ph.is_visible('#vboard'))
        check('phone: with the schematic open the bar still ends above it', ph.evaluate("document.getElementById('bar').scrollHeight <= document.getElementById('bar').clientHeight + 1") and ph.locator('.sph').bounding_box()['y'] >= ph.locator('#bar').bounding_box()['height'] - 1)
        cb = ph.locator('#sc').bounding_box(); hb = ph.locator('#bar').bounding_box()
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
    sh = s3['shaped']
    check(f'3D: parts whose package is certain are drawn as it ({sh}), the rest stay boxes', sh.get('plcc', 0) >= 8 and sh.get('so', 0) >= 40 and sum(sh.values()) < s3['parts'] and s3['pieces'] > s3['parts'])
    # a click on a package's body opens that part, as on a box
    up = g.evaluate("() => { const a = window.__abv, o = a.model().parts.find(p => p.ref === 'U250'); return a.d3at((o.bb[0]+o.bb[2])/2, (o.bb[1]+o.bb[3])/2, o.side) }")
    if up and 0 < up[0] < g.locator('#c3').bounding_box()['width']:
        click3(g, up); check('3D: clicking a QFP\'s body opens it', g.inner_text('#out h2 >> nth=0').startswith('U250'))
        g.evaluate("location.hash = '#board=a4000&part=U152&signal=_KBRST&view=3d'"); d3_ready(g)
    check('3D: the link says view=3d and keeps part and signal', all(x in g.evaluate('location.hash') for x in ('view=3d', 'part=U152', 'signal=_KBRST')))
    check('3D: the open part keeps its star lines', s3['arcs'] >= 10)
    lay(g, '#t3flat'); g.wait_for_timeout(700)   # from the tilted view the 4.5 mm PLCC hides its own pin 1
    click3(g, g.evaluate("window.__abv.d3pad('U152', '1')"))
    check('3D: after Lay flat, clicking a pin of the open part chooses it, as in 2D', 'pin=1' in g.evaluate('location.hash'))
    lay(g, '#t3reset'); g.wait_for_timeout(600)
    pt = g.evaluate("window.__abv.d3part('U150')"); click3(g, pt)
    check('3D: clicking a part opens it', g.inner_text('#out h2 >> nth=0').startswith('U150'))
    lay(g, '#t3flat'); g.wait_for_timeout(700)
    tr = g.evaluate("""() => { const a = window.__abv, m = a.model(), d = m.data, P = m.parts.map(p => p.bb), M = 300
      const free = (x, y) => !P.some(b => x > b[0] - M && x < b[2] + M && y > b[1] - M && y < b[3] + M) && !d.vias.some(v => Math.hypot(v[0] - x, v[1] - y) < 200)
      for (const t of d.tracks) { if (t[0] < 0 || /^N\\$/.test(d.nets[t[0]])) continue; const s = t[1]
        for (let i = 0; i < s.length; i += 5) { const x = (s[i] + s[i + 2]) / 2, y = (s[i + 1] + s[i + 3]) / 2, l = Math.hypot(s[i + 2] - s[i], s[i + 3] - s[i + 1])
          if (l > 800 && s[i + 4] >= 20 && free(x, y)) { const q = a.d3at(x, y, 0); if (q && q[0] > 50 && q[1] > 50 && q[0] < a.view().W - 80 && q[1] < a.view().H - 50) return [q, d.nets[t[0]]] } } } return null }""")
    if tr:
        click3(g, tr[0])
        check(f'3D: clicking a trace follows its signal, as in 2D ({tr[1]})', 'signal=' + urllib.parse.quote(tr[1]) in g.evaluate('location.hash') or 'signal=' + tr[1] in g.evaluate('location.hash'))
    else: check('3D: found a trace away from parts to click', False)
    lay(g, '#t3reset'); g.wait_for_timeout(600)
    # the board moving under a still pointer (wheel zoom, Turn, Reset, keys) must not leave a tooltip for what was there before
    g.wait_for_timeout(600); pt = g.evaluate("window.__abv.d3part('U150')")
    r3 = g.locator('#c3').bounding_box(); g.mouse.move(r3['x'] + 5, r3['y'] + 5); g.mouse.move(r3['x'] + pt[0], r3['y'] + pt[1], steps=4); g.wait_for_timeout(150)
    tip3 = lambda: g.evaluate("getComputedStyle(document.getElementById('tip')).display == 'none' ? '' : document.getElementById('tip').innerText")
    before = tip3(); g.keyboard.press('r'); g.wait_for_timeout(800); after = tip3()
    g.mouse.move(r3['x'] + pt[0] + 1, r3['y'] + pt[1]); g.wait_for_timeout(150); fresh = tip3()
    check(f'3D: the tooltip follows what is under a still pointer when the board turns ({before[:6]!r} -> {after[:6]!r}, fresh {fresh[:6]!r})', before.startswith('U150') and after == fresh)
    lay(g, '#t3reset'); g.wait_for_timeout(700)
    # an orbit: a drag tilts the board up to straight above and stops there, never over the top (Stefan, 18 December 2026:
    # "go back to using orbit, it seem janky when you navigate the 3d view")
    r3 = g.locator('#c3').bounding_box(); cx, cy = r3['x'] + r3['width'] / 2, r3['y'] + r3['height'] / 2; ey = [g.evaluate('window.__abv.d3().eye')[1]]
    for _ in range(6):
        g.mouse.move(cx, cy - 150); g.mouse.down(); g.mouse.move(cx, cy + 150, steps=6); g.mouse.up(); g.wait_for_timeout(400); ey.append(g.evaluate('window.__abv.d3().eye')[1])
    check(f'3D: dragging tilts the view up to straight above and stops there (eye y {ey[0]:.2f} -> max {max(ey):.2f}, min {min(ey):.2f})', ey[0] > 0.2 and max(ey) > 0.95 and min(ey) >= 0)
    lay(g, '#t3reset'); g.wait_for_timeout(700)
    # Flip keeps the view on the same spot of the board, not the mirror of it
    g.focus('#c3')
    for _ in range(6): g.keyboard.press('ArrowLeft'); g.wait_for_timeout(80)
    g.keyboard.press('ArrowUp'); g.wait_for_timeout(600); sp0 = g.evaluate('window.__abv.d3().spot')
    lay(g, '#t3flip'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()'); sp1 = s3['spot']
    check(f'3D: Flip stays on the spot you were looking at ({sp0} -> {sp1})', abs(sp0[0]) + abs(sp0[1]) > 1000 and abs(sp1[0] - sp0[0]) <= 50 and abs(sp1[1] - sp0[1]) <= 50)
    check('3D: Flip turns the board over and the side buttons follow', s3['side'] == 1 and g.get_attribute('#bot', 'aria-pressed') == 'true' and 'side=bottom' in g.evaluate('location.hash'))
    lay(g, '#t3turn'); g.wait_for_timeout(500)
    check('3D: Turn 90° turns it a quarter', g.evaluate('window.__abv.d3().turn') == 1)
    lay(g, '#t3turn'); g.wait_for_timeout(100); lay(g, '#t3turn'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()')
    check(f'3D: two quick turns end exactly three quarters round (rot {s3["rot"]:.3f})', s3['turn'] == 3 and abs(s3['rot'] + 3 * 3.14159265 / 2) < 1e-3)
    lay(g, '#t3reset'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()')
    check('3D: Reset turns back the short way to no turn', s3['turn'] == 0 and abs(s3['rot'] - s3['turnTo']) < 1e-3 and abs(s3['turnTo'] - round(s3['turnTo'] / 6.283185307) * 6.283185307) < 1e-3)
    check('3D: part references float over the boxes', s3['labels'])
    # arrow keys pan, turning goes both ways, notes are on the board
    g.focus('#c3'); t0 = g.evaluate('window.__abv.d3().target'); g.keyboard.press('ArrowLeft'); g.wait_for_timeout(500); t1 = g.evaluate('window.__abv.d3().target')
    check(f'3D: an arrow key pans the view ({t0} -> {t1})', t0 != t1)
    lay(g, '#t3turnl'); g.wait_for_timeout(700); s3 = g.evaluate('window.__abv.d3()')
    check('3D: the other Turn button turns a quarter the other way', s3['turn'] == 3 and abs(s3['rot'] - s3['turnTo']) < 1e-3 and abs(s3['turnTo'] - round(s3['turnTo'] / 6.283185307) * 6.283185307 - 3.14159265 / 2) < 1e-3)
    g.focus('#c3'); g.keyboard.press('Shift+R'); g.wait_for_timeout(700)
    check('3D: Shift+R turns the other way too', g.evaluate('window.__abv.d3().turn') == 2)
    lay(g, '#t3reset'); lay(g, '#t3flat'); g.wait_for_timeout(800)
    g.evaluate('window.__abv.setSide(0)'); g.wait_for_timeout(1000)   # the top, where U150's pins are
    g.evaluate("() => { const a = window.__abv, q = a.model().parts.find(p => p.ref === 'U150'); a.notes().save({ id: 'n3d', at: { kind: 'board', x: Math.round((q.bb[0] + q.bb[2]) / 2), y: Math.round(q.bb[1] - 400) }, text: 'seen in 3D', t: Date.now() }); a.redraw() }")
    g.wait_for_timeout(500)
    fl3 = lambda: g.evaluate("window.__abv.flags().find(f => f.ids.includes('n3d'))")
    f3 = fl3(); r3 = g.locator('#c3').bounding_box()
    check(f'3D: a note has a flag over the board ({f3})', f3 is not None and g.is_visible('#c3f'))
    # the flag must be seen, not only drawn: the 3D canvas may not cover the flags' own canvas
    fb = {'x': r3['x'] + f3['l'], 'y': r3['y'] + f3['t'], 'width': max(4, f3['r'] - f3['l']), 'height': max(4, f3['b'] - f3['t'])}
    seen = g.screenshot(clip=fb); g.evaluate("document.getElementById('c3f').style.visibility = 'hidden'"); bare = g.screenshot(clip=fb); g.evaluate("document.getElementById('c3f').style.visibility = ''")
    check('3D: the flag shows on screen, above the 3D board', seen != bare)
    fc = lambda f: (r3['x'] + (f['l'] + f['r']) / 2, r3['y'] + (f['t'] + f['b']) / 2)
    g.mouse.click(*fc(f3)); g.wait_for_timeout(200)
    check('3D: clicking a flag opens the note on the board', g.is_visible('#qcard .qtext') and 'seen in 3D' in g.inner_text('#qcard'))
    g.click('#qcard .qcol button[aria-label="Yellow"]'); g.wait_for_timeout(300)
    g.keyboard.press('Escape'); g.mouse.move(r3['x'] + 5, r3['y'] + 5); g.wait_for_timeout(300)
    f3 = fl3(); p3 = g.evaluate("([x, y]) => { const c = document.getElementById('c3f'), d = devicePixelRatio || 1; return [...c.getContext('2d').getImageData(Math.round(x * d), Math.round(y * d), 1, 1).data].slice(0, 3) }", [f3['l'] + 3, (f3['t'] + f3['b']) / 2])
    check(f'3D: a yellow note has a yellow flag ({f3.get("colour")}, pixel {p3})', f3.get('colour') == 'yellow' and all(abs(p3[i] - (0xff, 0xd5, 0x4f)[i]) <= 14 for i in range(3)))
    lay(g, '#t3parts', 'uncheck'); g.wait_for_timeout(300)   # U150's body covers its J-leads seen from above
    pin3 = g.evaluate("() => { const q = window.__abv.model().parts.find(p => p.ref === 'U150'); const n = q.pads.length; return [q.pads[n >> 1].n, q.pads[n >> 2].n] }   // far from the spot note above the part")
    pp = g.evaluate(f"window.__abv.d3pad('U150', '{pin3[0]}')")
    g.mouse.move(r3['x'] + pp[0], r3['y'] + pp[1]); g.wait_for_timeout(150); g.keyboard.press('n'); g.wait_for_timeout(100)
    check(f'3D: N over a pin opens the card for that pin ({g.inner_text("#qcard .qhead")[:30]!r})', g.is_visible('#qte') and f'U150 pin {pin3[0]}' in g.inner_text('#qcard .qhead'))
    g.keyboard.type('3D pin note'); g.keyboard.press('Enter'); g.wait_for_timeout(200)
    check('3D: the note is saved on that pin', any(n['text'] == '3D pin note' and n['at'] == {'kind': 'pin', 'part': 'U150', 'pin': pin3[0]} for n in g.evaluate('window.__abv.notes().all()')))
    # drag the spot note onto another pin of U150, then undo
    pq = g.evaluate(f"window.__abv.d3pad('U150', '{pin3[1]}')"); f3 = fl3(); s0 = fc(f3)
    g.mouse.move(*s0); g.mouse.down(); g.mouse.move(s0[0] + 15, s0[1] + 10, steps=3); g.mouse.move(r3['x'] + pq[0], r3['y'] + pq[1], steps=8); g.wait_for_timeout(100)
    dr = g.evaluate('window.__abv.noteCard().drag')
    check(f'3D: dragging a flag shows the pin it will go to ({dr})', dr and dr['to'] == {'kind': 'pin', 'part': 'U150', 'pin': pin3[1]})
    g.mouse.up(); g.wait_for_timeout(200)
    n3 = g.evaluate("window.__abv.notes().all().find(n => n.id === 'n3d')")
    check(f'3D: dropped on a pin, the note is attached there with its text and colour ({n3["at"]})', n3['at'] == {'kind': 'pin', 'part': 'U150', 'pin': pin3[1]} and n3['text'] == 'seen in 3D' and n3.get('colour') == 'yellow')
    g.focus('#c3'); g.keyboard.press('Control+z'); g.wait_for_timeout(200)
    check('3D: undo puts it back on its spot', g.evaluate("window.__abv.notes().all().find(n => n.id === 'n3d').at.kind") == 'board')
    pp = g.evaluate(f"window.__abv.d3pad('U150', '{pin3[1]}')"); g.mouse.move(r3['x'] + pp[0], r3['y'] + pp[1]); g.wait_for_timeout(100)
    pq2 = g.evaluate(f"window.__abv.d3pad('U150', '{pin3[0]}')"); g.mouse.move(r3['x'] + pq2[0], r3['y'] + pq2[1]); g.wait_for_timeout(150); g.keyboard.press('1'); g.wait_for_timeout(200)
    check('3D: 1 over a noted pin marks it OK', g.evaluate(f"window.__abv.notes().all().find(n => n.at.pin === '{pin3[0]}' && n.at.part === 'U150').status") == 'ok')
    lay(g, '#t3parts', 'check'); g.wait_for_timeout(300)
    if not g.is_visible('#not'): g.click('#laybtn')   # on the icon rail, Layers opens the sidebar
    g.uncheck('#not'); g.wait_for_timeout(500)
    check('3D: the My notes switch hides the flags in 3D', fl3() is None); g.check('#not'); g.wait_for_timeout(300); g.keyboard.press('Escape')
    lay(g, '#t3parts', 'uncheck'); g.wait_for_timeout(200)
    check('3D: the Parts box hides the part boxes', g.evaluate('window.__abv.d3().showParts') is False); lay(g, '#t3parts', 'check')
    g.click('#v2d'); g.wait_for_timeout(300)
    check('back in 2D the part, signal and side are kept', g.inner_text('#out h2 >> nth=0').startswith('U150') and 'signal=_KBRST' in g.evaluate('location.hash') and 'view=3d' not in g.evaluate('location.hash') and g.is_visible('#zin'))
    g.evaluate("location.hash = '#board=a4000&part=U152&signal=_KBRST&view=3d'"); s3 = d3_ready(g)
    # the arcs come down to the board with the parts hidden (they hung where the chips were, 18 December 2026), and go back up after
    on = g.evaluate('window.__abv.d3().arcEnds'); lay(g, '#t3parts', 'uncheck'); g.wait_for_timeout(300)
    off = g.evaluate('window.__abv.d3().arcEnds'); zon, zoff = {abs(e[k][2]) for e in on for k in (0, 1)}, {abs(e[k][2]) for e in off for k in (0, 1)}
    check(f'3D: with the parts hidden the arcs end on the board (|z| {sorted(zon)[:4]} -> {sorted(zoff)})', len(on) >= 5 and len(off) == len(on) and len(zoff) == 1 and min(zoff) < min(zon))
    lay(g, '#t3parts', 'check'); g.wait_for_timeout(300)
    check('3D: with the parts shown again the arcs go back to the tops of the parts', g.evaluate('window.__abv.d3().arcEnds') == on)
    check('a link with view=3d opens the 3D view', s3['open'] and g.get_attribute('#v3d', 'aria-pressed') == 'true')
    lay(g, '#t3apart', 'fill', '100'); g.wait_for_timeout(600); s3 = g.evaluate('window.__abv.d3()')
    # a board with copper on one inner layer is a four-layer board: the other inner layer is shown too, marked missing
    inner = g.evaluate("(() => { const d = window.__abv.model().data; return [2, 3].filter(L => d.tracks.some(t => t[1 + L].length) || d.polys.some(p => p[0] === L)) })()")
    check(f'stack-up: Layers apart shows one sheet per copper layer {s3["sheets"]}, the signal\'s vias as posts', s3['sheets'] == ([0, 2, 3, 1] if inner else [0, 1]) and s3['posts'] >= 1)
    png2 = g.locator('#c3').screenshot()
    check('stack-up: the picture changes', png2 != png)
    check(f'stack-up: an inner layer the data lacks is shown and marked missing ({s3["missing"]})', g.evaluate("window.__abv.model().data.id") != 'a4000' or s3['missing'] == [3])
    lay(g, '#t3apart', 'fill', '0'); g.wait_for_timeout(300)
    check('stack-up: back together shows the board and parts again', g.evaluate('window.__abv.d3().sheets') == [])
    bp = g.evaluate("window.__abv.model().parts.find(o => o.side === 1 && !o.th && o.body && o.body[6] > 0).ref")
    g.click('#v2d'); g.evaluate(f"location.hash = '#board=a4000&part={bp}'"); g.wait_for_timeout(400); g.click('#top'); g.click('#v3d'); s3 = d3_ready(g)
    check(f'3D keeps the side the buttons say ({bp} is on the bottom, Top pressed)', s3['side'] == 0 and abs(s3['flip']) < 1e-3 and g.get_attribute('#top', 'aria-pressed') == 'true')
    g.click('#v2d'); g.evaluate('window.__abv.use3d(true); window.__abv.use3d(false)'); g.wait_for_timeout(800)
    check('switching back to 2D at once stays in 2D', not g.evaluate("document.body.classList.contains('d3')") and 'view=3d' not in g.evaluate('location.hash'))
    g.click('#v3d'); d3_ready(g)
    g.select_option('#b', 'a500p'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'a500p'"); s3 = d3_ready(g)
    check(f'picking another board keeps 3D ({s3["parts"]} boxes, outline {s3["ring"]})', s3['open'] and s3['ring'] and 200 < s3['parts'] < 400)
    g.select_option('#b', 'rea4091-r4'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'rea4091-r4'"); s3 = d3_ready(g)
    check(f'3D: the Zorro edge fingers get no box ({s3["fingers"]})', s3['fingers'] == ['C1'])
    # 3D coverage (21 December 2026): every part given a package kind is drawn as it; card edge fingers and alternative
    # places the board does not show as fitted (an X before the reference) get no box
    kinds = "() => { const n = {}; for (const p of window.__abv.model().parts) { const b = p.body; if (b && b[6] > 0 && b[8]) n[b[8]] = (n[b[8]] || 0) + 1 } return n }"
    for bid, want, flat in (('a500-r8a', ('emi', 'axial', 'trimmer'), ('XU1', 'XC1', 'P1A', 'P1B', 'JP2')), ('a2386', ('emi', 'osc', 'sip', 'axial'), ('CN601', 'CN701')),
                           ('a500p', ('emi', 'axial', 'rca', 'radial'), ()), ('a1200-r2b', ('rca', 'pcmcia', 'can', 'radial', 'res', 'ceramic', 'bead'), ())):   # filter places by value, RCA jacks by the edge
        g.select_option('#b', bid); g.wait_for_function(f"window.__abv.model() && window.__abv.model().data.id === '{bid}'"); s3 = d3_ready(g); kd = g.evaluate(kinds)
        check(f'3D: on the {bid} every part with a package kind is drawn as it ({s3["shaped"]})', s3['shaped'] == kd and all(kd.get(k, 0) > 0 for k in want))
        if flat: check(f'3D: on the {bid} {", ".join(flat)} get no box', not any(r in s3['asBox'] for r in flat))
    # the owner, 21 December 2026: CN16 is the 2.0 mm 44-pin IDE header (KiCad's model), CN15 the PCMCIA slot (a shape)
    g.wait_for_function('window.__abv.d3().modelled > 0', timeout=20000); s3 = g.evaluate('window.__abv.d3()')
    check(f'3D: the A1200 Rev 2B IDE header CN16 is drawn as its model and CN15 as a card slot', 'CN16' in s3['asModel'] and s3['shaped'].get('pcmcia') == 1)
    g.select_option('#b', 'rea1200-r17'); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'rea1200-r17'"); s3 = d3_ready(g)
    g.wait_for_function('window.__abv.d3().modelled > 0', timeout=20000); s3 = g.evaluate('window.__abv.d3()')
    g.evaluate("document.getElementById('info').open = true")
    check(f'3D: the ReA1200 draws its 3D models ({s3["modelled"]} parts) and credits them', s3['modelled'] == 29 and all(x in g.inner_text('#infob') for x in ('models by', 'kavanoz (free to use', 'KiCad libraries')))
    # LCSC/EasyEDA models (owner's decision, 18 December 2026): the A4770's parts with an LCSC number are drawn as models
    g2 = open_page(b, '#board=a4770&view=3d'); d3_ready(g2)
    g2.wait_for_function('window.__abv.d3().modelled > 0', timeout=20000); s4 = g2.evaluate('window.__abv.d3()')
    n4 = g2.evaluate('window.__abv.model().data.models.length'); g2.evaluate("document.getElementById('info').open = true")
    info = g2.text_content('#infob')
    check(f'3D: the A4770 loads its LCSC/EasyEDA models ({s4["modelled"]} of {n4} parts) and credits them, with the parts', s4['modelled'] == n4 > 100 and 'LCSC/EasyEDA (EasyEDA terms of use)' in info and 'U1, ' in info
          and g2.get_attribute('#infob a[href="https://easyeda.com/legal"]', 'href') == 'https://easyeda.com/legal')
    check('3D: U1 on the A4770 (LCSC C2865087) is drawn with its model, not a box', 'U1' in s4['asModel'] and 'U1' not in s4['asBox'] and 'U8' in s4['asBox'])
    g2.close()
    # a Mac trackpad: two fingers move the board (wheel with deltaX/small deltaY), a pinch (Ctrl wheel) zooms
    r = g.locator('#c3').bounding_box(); g.mouse.move(r['x'] + r['width'] / 2, r['y'] + r['height'] / 2); g.wait_for_timeout(300)
    w0 = g.evaluate('window.__abv.d3()')
    for _ in range(10): g.mouse.wheel(12, 8)
    g.wait_for_timeout(400); w1 = g.evaluate('window.__abv.d3()')
    check(f'3D: a two-finger swipe moves the board without zooming ({w0["target"]} -> {w1["target"]}, distance {w0["dist"]} -> {w1["dist"]})', w1['target'] != w0['target'] and abs(w1['dist'] - w0['dist']) <= 1)
    # a right-drag does what the swipe does: the board follows the pointer, no zoom, and it stops when let go (Stefan, 18 December 2026)
    cx, cy = r['x'] + r['width'] / 2, r['y'] + r['height'] / 2; ref = g.evaluate("(() => { const m = window.__abv.model(); return m.parts.find(o => o.ref.startsWith('U')).ref })()")
    p0 = g.evaluate(f"window.__abv.d3part('{ref}')"); d0 = g.evaluate('window.__abv.d3()')['dist']
    g.mouse.move(cx, cy); g.mouse.down(button='right'); g.mouse.move(cx + 120, cy + 60, steps=8); g.mouse.up(button='right')
    g.wait_for_timeout(100); p1 = g.evaluate(f"window.__abv.d3part('{ref}')"); t1 = g.evaluate('window.__abv.d3()')
    g.wait_for_timeout(900); t2 = g.evaluate('window.__abv.d3()')
    check(f'3D: a right-drag moves the board with the pointer, without zooming or gliding on ({p0} -> {p1}, distance {d0} -> {t2["dist"]}, target {t1["target"]} -> {t2["target"]})',
          abs(p1[0] - p0[0] - 120) <= 12 and abs(p1[1] - p0[1] - 60) <= 12 and abs(t2['dist'] - d0) <= 1 and t1['target'] == t2['target'])
    w1 = t2   # the pinch below starts from here
    g.keyboard.down('Control')
    for _ in range(5): g.mouse.wheel(0, -10)
    g.keyboard.up('Control'); g.wait_for_timeout(400); w2 = g.evaluate('window.__abv.d3()')
    check(f'3D: a pinch zooms in and leaves the spot ({w1["dist"]} -> {w2["dist"]})', w2['dist'] < w1['dist'] * 0.8 and w2['target'] == w1['target'])
    for _ in range(3): g.mouse.wheel(0, 100)
    g.wait_for_timeout(400); w3 = g.evaluate('window.__abv.d3()')
    def homeward(t0, t1):   # a zoom out moves the pivot only toward the board's middle (homeward in view.ts), never sideways: no pan
        n = sum(v * v for v in t0) ** 0.5
        if n < 2: return all(abs(v) <= 1 for v in t1)
        k = sum(a * b for a, b in zip(t0, t1)) / (n * n)
        return -0.01 <= k <= 1.01 and all(abs(b - k * a) <= 1.5 for a, b in zip(t0, t1))
    check(f'3D: a mouse wheel notch zooms out ({w2["dist"]} -> {w3["dist"]}, target {w2["target"]} -> {w3["target"]})', w3['dist'] > w2['dist'] and homeward(w2['target'], w3['target']))
    # a Mac mouse wheel turned slowly sends lone 12-13 px notches: each zooms, none moves the board (it panned, 18 December 2026)
    for _ in range(3): g.mouse.wheel(0, 13); g.wait_for_timeout(400)
    w4 = g.evaluate('window.__abv.d3()')
    check(f'3D: a mouse wheel turned slowly zooms and does not move the board ({w3["dist"]} -> {w4["dist"]}, target {w3["target"]} -> {w4["target"]})', w4['dist'] > w3['dist'] and homeward(w3['target'], w4['target']))
    # a pan to the board's edge, the panel closed, then a zoom out: the view turns about the board again, not the edge (21 December 2026)
    r3 = g.locator('#c3').bounding_box(); mx, my = r3['x'] + r3['width'] / 2, r3['y'] + r3['height'] / 2
    g.mouse.move(mx, my)
    for _ in range(6): g.mouse.wheel(0, -120); g.wait_for_timeout(60)
    g.mouse.down(button='right'); g.mouse.move(mx - 300, my, steps=10); g.mouse.up(button='right'); g.wait_for_timeout(300)
    p0 = g.evaluate('window.__abv.d3().target')
    for _ in range(12): g.mouse.wheel(0, 120); g.wait_for_timeout(60)
    g.wait_for_timeout(300); p1 = g.evaluate('window.__abv.d3().target')
    check(f'3D: zooming out after a pan brings the pivot back to the board ({p0} -> {p1})', p0 != [0, 0, 0] and p1 == [0, 0, 0])
    g.click('#t3reset'); g.wait_for_timeout(600)
    # the Easter egg: a small ship parked in a corner; a click takes off, the keys steer, Esc lands
    check('3D: the Easter egg ship is parked on every board load', bool((g.evaluate('window.__abv.d3()').get('ship') or {}).get('parked')))
    g.evaluate('window.__abv.d3park()'); s3 = g.evaluate('window.__abv.d3()')
    sp = s3['ship']['parked']; g.evaluate(f"window.__abv.d3peek({sp[0]}, {sp[1]}, 25)"); g.wait_for_timeout(600)
    xy = g.evaluate(f"window.__abv.d3at({sp[0]}, {sp[1]}, 0)"); r = g.locator('#c3').bounding_box()
    g.mouse.click(r['x'] + xy[0], r['y'] + xy[1] - 3); g.wait_for_timeout(400)
    a0 = g.evaluate('window.__abv.d3().ship')
    g.keyboard.down('w'); g.wait_for_timeout(500); g.keyboard.up('w'); g.wait_for_timeout(300); a1 = g.evaluate('window.__abv.d3().ship')
    check(f'3D: the parked ship takes off on a click and climbs with W ({a0["at"]} -> {a1["at"]})', a0['flying'] and a1['at'][2] > a0['at'][2] and 'Esc lands' in g.inner_text('#fly') and g.is_hidden('#s'))
    # the lean eases in frame by frame: wait for it (up to 5 s) rather than a set time, as CI draws few frames a second
    g.keyboard.down('d')
    try: g.wait_for_function('window.__abv.d3().ship.bank > 0.25', timeout=5000)
    except Exception: pass
    b1 = g.evaluate('window.__abv.d3().ship.bank'); g.keyboard.up('d')
    try: g.wait_for_function('Math.abs(window.__abv.d3().ship.bank) < 0.05', timeout=5000)
    except Exception: pass
    b2 = g.evaluate('window.__abv.d3().ship.bank')
    check(f'3D: the ship leans into a turn and levels out after ({b1} -> {b2})', 0.25 < b1 < 0.5 and abs(b2) < 0.05)
    g.keyboard.press('Escape'); g.wait_for_timeout(500)
    check('3D: Esc lands it and the search is back', not g.evaluate('window.__abv.d3().ship.flying') and g.is_hidden('#fly') and g.is_visible('#s'))
    g.close()
    ph = open_page(b, '#board=a4000&view=3d', size=(390, 844), has_touch=True, is_mobile=True); d3_ready(ph)
    hb = ph.locator('#bar').bounding_box(); cb = ph.locator('#c3').bounding_box()
    pc = ph.locator('.ctl3').bounding_box()
    check(f'phone: the 3D controls leave the board room ({pc["height"]:.0f} of {cb["height"]:.0f} px)', pc['height'] <= 0.25 * cb['height'])
    check(f'phone: 3D fits ({cb["width"]:.0f}x{cb["height"]:.0f}), top bar {hb["height"]:.0f} px, controls on screen', hb['height'] <= 90 and cb['width'] >= 380 and cb['height'] >= 300 and ph.is_visible('#t3flip') and ph.is_visible('#v2d'))
    ph.close()
    # ---- touch on a phone: real multi-touch through CDP, so the browser makes the pointer and touch events itself and
    # pinches reach the page as they do on a phone (Playwright's touchscreen only taps). Mouse, wheel and trackpad paths
    # are checked above and must not change (owner, 21 December 2026: "no regressions on desktop use").
    class Fingers:
        def __init__(self, g): self.g, self.c = g, g.context.new_cdp_session(g)
        def ev(self, typ, pts, ts=None):
            m = {'type': typ, 'touchPoints': [{'x': x, 'y': y, 'id': i, 'radiusX': 5, 'radiusY': 5, 'force': 1} for i, (x, y) in pts]}
            if ts is not None: m['timestamp'] = ts
            self.c.send('Input.dispatchTouchEvent', m)
        def two(self, at, steps=12, dt=16):   # at(t) -> two points, t from 0 to 1
            self.ev('touchStart', [(0, at(0)[0])]); self.g.wait_for_timeout(10)
            self.ev('touchStart', [(0, at(0)[0]), (1, at(0)[1])]); self.g.wait_for_timeout(dt)
            for s in range(1, steps + 1): p = at(s / steps); self.ev('touchMove', [(0, p[0]), (1, p[1])]); self.g.wait_for_timeout(dt)
            self.ev('touchEnd', [(0, at(1)[0])]); self.g.wait_for_timeout(10)
            self.ev('touchEnd', []); self.g.wait_for_timeout(300)
        def pinch(self, cx, cy, d0, d1, **k): self.two(lambda t: ((cx - (d0 + (d1 - d0) * t) / 2, cy), (cx + (d0 + (d1 - d0) * t) / 2, cy)), **k)
        def two_pan(self, cx, cy, dx, dy, gap=80): self.two(lambda t: ((cx - gap / 2 + dx * t, cy + dy * t), (cx + gap / 2 + dx * t, cy + dy * t)))
        def drag(self, x, y, dx, dy, steps=12, dt=16):
            self.ev('touchStart', [(0, (x, y))]); self.g.wait_for_timeout(dt)
            for s in range(1, steps + 1): self.ev('touchMove', [(0, (x + dx * s / steps, y + dy * s / steps))]); self.g.wait_for_timeout(dt)
            self.ev('touchEnd', []); self.g.wait_for_timeout(300)
        def hold(self, x, y, ms): self.ev('touchStart', [(0, (x, y))]); self.g.wait_for_timeout(ms); self.ev('touchEnd', []); self.g.wait_for_timeout(250)
    PHONE = dict(size=(390, 844), has_touch=True, is_mobile=True)
    centre = lambda g, sel: (lambda r: (r['x'] + r['width'] / 2, r['y'] + r['height'] / 2))(g.locator(sel).bounding_box())
    scale = lambda g: g.evaluate('visualViewport.scale')

    ph = open_page(b, '#board=a4000&view=3d', **PHONE); d3_ready(ph); f = Fingers(ph); cx, cy = centre(ph, '#c3')
    s0 = ph.evaluate('window.__abv.d3()'); f.pinch(cx, cy, 60, 260); ph.wait_for_timeout(400); s1 = ph.evaluate('window.__abv.d3()')
    check(f'touch 3D: spreading two fingers zooms in (distance {s0["dist"]} -> {s1["dist"]}, target {s0["target"]} -> {s1["target"]})',
          s1['dist'] <= 0.7 * s0['dist'] and max(abs(a - c) for a, c in zip(s0['target'], s1['target'])) <= 0.1 * s0['dist'])
    f.pinch(cx, cy, 260, 60); ph.wait_for_timeout(400); s2 = ph.evaluate('window.__abv.d3()')
    check(f'touch 3D: pinching two fingers zooms out again ({s1["dist"]} -> {s2["dist"]})', s2['dist'] >= 1.4 * s1['dist'])
    f.two_pan(cx, cy, 90, 70); ph.wait_for_timeout(400); s3 = ph.evaluate('window.__abv.d3()')
    check(f'touch 3D: two fingers dragging move the board, no zoom (target {s2["target"]} -> {s3["target"]}, distance {s2["dist"]} -> {s3["dist"]})',
          s3['target'] != s2['target'] and abs(s3['dist'] - s2['dist']) <= 0.05 * s2['dist'])
    check(f'touch 3D: a pinch on the board never zooms the page ({scale(ph)})', scale(ph) == 1)
    ph.close()

    ph = open_page(b, '#board=a4000&part=U150', **PHONE); ph.wait_for_timeout(300); f = Fingers(ph)
    bx, by = centre(ph, '#bar'); f.pinch(bx, by, 40, 200)
    check(f'touch: a pinch on the top bar does not zoom the page ({scale(ph)})', scale(ph) == 1)
    px, py = centre(ph, '#out'); f.pinch(px, py, 40, 220)
    check(f'touch: a pinch on the details sheet does not zoom the page ({scale(ph)})', scale(ph) == 1)
    t0 = ph.evaluate("document.getElementById('out').scrollTop"); f.drag(px, py + 60, 0, -160); t1 = ph.evaluate("document.getElementById('out').scrollTop")
    check(f'touch: the details sheet still scrolls with a finger ({t0} -> {t1})', t1 > t0 + 40)
    ph.close()

    ph = open_page(b, '#board=a4000', **PHONE); f = Fingers(ph)
    f.hold(*centre(ph, '#menub'), 60); ph.wait_for_timeout(200)
    mr = ph.locator('#more').bounding_box()
    check(f'touch: the phone menu fits the screen ({mr["y"]:.0f} + {mr["height"]:.0f} of 844)', ph.is_visible('#more') and mr['y'] + mr['height'] <= 844 + 1)
    for _ in range(3): f.drag(195, min(mr['y'] + mr['height'] - 40, 700), 0, -300)
    ab = ph.locator('#about').bounding_box()
    check(f'touch: a swipe in the phone menu brings About into view ({ab})', ab and ab['y'] >= 0 and ab['y'] + ab['height'] <= 844)
    if ab: f.hold(ab['x'] + ab['width'] / 2, ab['y'] + ab['height'] / 2, 60); ph.wait_for_timeout(200)
    check('touch: and About can then be tapped', ph.evaluate("document.getElementById('aboutd').open"))
    ph.close()

    ph = open_page(b, '#board=a4000', **PHONE); f = Fingers(ph); r = ph.locator('#c').bounding_box(); spot = (r['x'] + 200, r['y'] + 220)
    f.hold(*spot, 700); ph.wait_for_timeout(200)
    check(f'touch: after a long-press the new note keeps the keyboard (focus on {ph.evaluate("document.activeElement.id")})', ph.is_visible('#qte') and ph.evaluate("document.activeElement.id") == 'qte')
    ph.keyboard.insert_text('5V on pin 12'); ph.wait_for_timeout(50)
    check('touch: typing straight after the long-press goes into the note', ph.input_value('#qte') == '5V on pin 12')
    ph.click('#qcard button:has-text("Cancel")'); ph.wait_for_timeout(150)
    # a short tap whose lift reaches the page late (a busy phone): the touch's own times decide, not when it was handled
    t = time.time(); f.ev('touchStart', [(0, spot)], t); ph.wait_for_timeout(700); f.ev('touchEnd', [], t + 0.08); ph.wait_for_timeout(300)
    check(f'touch: a 80 ms tap that is handled late never opens a note card (card {ph.is_visible("#qcard")})', not ph.is_visible('#qcard') and ph.evaluate('window.__abv.notes().all().length') == 0)
    t = time.time(); f.ev('touchStart', [(0, spot)], t); ph.wait_for_timeout(700); f.ev('touchEnd', [], t + 0.7); ph.wait_for_timeout(300)
    check('touch: a real long-press still opens it', ph.is_visible('#qte'))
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

    # ---- build mode: a checklist of value groups, ticks kept per board, a highlight that cannot be missed
    G = 'Capacitor, SM, Ceramic, 0.1uF (1206)'
    SPREAD = """() => { const c = document.getElementById('c'), x = c.getContext('2d'), d = x.getImageData(0, 0, c.width, c.height).data, bg = [d[0], d[1], d[2]]
      let s = 0; for (let i = 0; i < d.length; i += 4 * 97) s += Math.abs(d[i] - bg[0]) + Math.abs(d[i + 1] - bg[1]) + Math.abs(d[i + 2] - bg[2]); return s }"""
    PLACE = """g => { const a = window.__abv, v = a.view(), m = a.model(), b = a.build(), grp = b.groups.find(x => x.key === g)
      const pw = document.body.classList.contains('pane') && innerWidth > 760 && innerWidth < 1100 ? document.getElementById('pane').offsetWidth : 0
      let inside = 0, vis = 0
      for (const r of grp.refs) { const o = m.parts.find(p => p.ref === r); if (!(o.th || o.side === v.side)) continue; vis++
        const [x, y] = v.toScreen((o.bb[0] + o.bb[2]) / 2, (o.bb[1] + o.bb[3]) / 2); if (x >= 0 && y >= 0 && x <= v.W - pw && y <= v.H) inside++ }
      return [vis, inside, b.arrows] }"""
    g = open_page(b, '#board=a4000')
    before = g.evaluate(SPREAD)
    g.click('#mbld'); g.wait_for_timeout(200)
    check('build: the switch turns build mode on and the link says so', 'mode=build' in g.evaluate('location.hash') and g.get_attribute('#mbld', 'aria-pressed') == 'true' and g.is_visible('#build') and 'Placed 0 of' in g.inner_text('#build'))
    g.click(f'.bgrp[data-key="{G}"] .bgb'); g.wait_for_timeout(300)
    after = g.evaluate(SPREAD)
    check(f'build: opening a group fades the rest of the board ({after} vs {before})', 'group=' in g.evaluate('location.hash') and after < 0.6 * before)
    vis, inside, arrows = g.evaluate(PLACE, G)
    check(f'build: every part of the group on this side is in view or has an edge arrow, the panel counting as off screen ({inside} in view, {arrows} arrows, {vis})', vis >= 5 and inside + arrows == vis)
    g.evaluate('window.__abv.view().zoomAt(300, 300, 5)'); g.evaluate('window.__abv.redraw()'); g.wait_for_timeout(200)
    vis, inside, arrows = g.evaluate(PLACE, G)
    check(f'build: zoomed in, the parts off screen get edge arrows ({inside} in view, {arrows} arrows, {vis} on this side)', inside < vis and inside + arrows == vis)
    g.click('#zfit'); g.wait_for_timeout(200)
    g.check('#build li[data-ref="C102"] input'); g.wait_for_timeout(100)
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    check('build: a tick is kept after a reload, with the group still open', g.is_checked('#build li[data-ref="C102"] input') and 'Placed 1 of' in g.inner_text('#build'))
    ref = g.evaluate("""g => { const a = window.__abv, v = a.view(), m = a.model(); return a.build().groups.find(x => x.key === g).refs.find(r => { const o = m.parts.find(p => p.ref === r); return r !== 'C102' && (o.th || o.side === v.side) }) }""", G)
    pt = g.evaluate("""r => { const a = window.__abv, o = a.model().parts.find(p => p.ref === r), c = document.getElementById('c').getBoundingClientRect(); const [x, y] = a.view().toScreen((o.bb[0] + o.bb[2]) / 2, (o.bb[1] + o.bb[3]) / 2); return [x + c.left, y + c.top] }""", ref)
    g.mouse.click(*pt); g.wait_for_timeout(150); first = g.evaluate('window.__abv.build()')
    g.mouse.click(*pt); g.wait_for_timeout(150); second = g.evaluate('window.__abv.build()')
    check(f'build: a click on {ref} chooses it, a second click ticks it', first['chosen'] == ref and first['placed'] == 1 and second['placed'] == 2)
    g.focus('#c'); g.keyboard.press(' '); g.wait_for_timeout(100)
    check('build: Space ticks or unticks the chosen part', g.evaluate('window.__abv.build().placed') == 1)
    g.keyboard.press(']'); g.wait_for_timeout(150); nxt = g.evaluate('window.__abv.build().chosen')
    check(f'build: ] goes to the next part still to place ({ref} -> {nxt})', nxt not in (None, ref, 'C102'))
    side0 = g.evaluate('window.__abv.view().side'); bar = g.evaluate('window.__abv.build().bar'); c0 = g.locator('#c').bounding_box()
    g.mouse.click(c0['x'] + (bar[0] + bar[2]) / 2, c0['y'] + (bar[1] + bar[3]) / 2); g.wait_for_timeout(200)
    check('build: the "more on the other side" bar flips the board', bar is not None and g.evaluate('window.__abv.view().side') != side0)
    g.click('#v3d'); s3 = d3_ready(g); g.wait_for_timeout(300); s3 = g.evaluate('window.__abv.d3()')
    check(f'build: in 3D the group\'s boxes are coloured ({s3["built"]})', 0 < s3['built'] <= 64)
    g.click('#v2d'); g.click('#mrep'); g.wait_for_timeout(200)
    check('build: back in Repair the link has no build mode and the Details panel is back', 'mode=' not in g.evaluate('location.hash') and g.is_visible('#out') and not g.is_visible('#build'))
    g.fill('#s', '_KBRST'); g.click('#out .r >> nth=0'); g.wait_for_timeout(200)
    check('build: back in Repair, following a signal works as before', 'signal=_KBRST' in g.evaluate('location.hash'))
    g.click('#mbld'); g.fill('#s', 'C10'); g.press('#s', 'Enter'); g.wait_for_timeout(200)
    check('build: Enter in the search box opens the first matching group, not a hidden Repair row', g.evaluate('window.__abv.build().group') is not None and 'signal=' not in g.evaluate('location.hash') and 'mode=build' in g.evaluate('location.hash'))
    g.evaluate("location.hash = '#board=a500p&part=U1&signal=GND'"); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'a500p'"); g.wait_for_timeout(300)
    check('build: a Repair link to another board opens in Repair with its signal', g.evaluate('window.__abv.build().mode') == 'repair' and 'signal=GND' in g.evaluate('location.hash'))
    g.evaluate("location.hash = '#board=a500p&mode=build&group=nonsense'"); g.wait_for_timeout(300)
    check('build: an unknown group in a link is named in the panel', 'No group nonsense' in g.inner_text('#build'))
    g.close()
    g = open_page(b, '#board=a500-r8a&mode=build'); g.wait_for_timeout(200)
    check('build: a board without values groups its parts by type and says so', 'value not in the data' in g.inner_text('#build') and 'grouped by type' in g.inner_text('#build'))
    g.close()
    ph = open_page(b, '#board=a4000&mode=build&group=' + G.replace(' ', '+').replace(',', '%2C').replace('(', '%28').replace(')', '%29'), size=(390, 844), has_touch=True, is_mobile=True); ph.wait_for_timeout(300)
    bar = ph.evaluate('window.__abv.build().bar'); vb = ph.locator('#c').bounding_box(); pb = ph.locator('#pane').bounding_box()
    check(f'phone: the build list fits, and the other-side bar sits above the sheet', ph.evaluate('document.documentElement.scrollWidth') <= 390 and ph.is_visible('#build') and bar is not None and vb['y'] + bar[3] <= pb['y'])
    ph.close()

    # ---- Repair -> Build -> Repair brings back what Repair showed (a tester, 24 December 2026): the followed signals in
    # their colours, the open part, its pin, the pair and its view, Back's trail and the panel; Build sees none of it
    RS = "() => window.__abv.repair ? window.__abv.repair() : null"
    PADS2 = """() => { const a = window.__abv, m = a.model(), v = a.view(), got = [], nets = new Set(), pw = new Set(m.data.power ?? [])
      for (const o of m.parts) for (const d of o.pads) { if (d.net < 0 || pw.has(d.net) || nets.has(d.net) || d.L !== 2 && d.L !== v.side) continue
        const [X, Y] = v.toScreen(d.x, d.y); if (X < 20 || Y < 20 || X > v.W - 420 || Y > v.H - 20 || a.hitPad(X, Y) !== d || got.some(q => Math.hypot(q[2] - X, q[3] - Y) < 80)) continue
        nets.add(d.net); got.push([o.ref, d.n, X, Y, m.data.nets[d.net]]); if (got.length === 2) return got } return got }"""
    def mode_round(g, what):
        before, h0, out0 = g.evaluate(RS), g.evaluate('location.hash'), g.inner_text('#out')
        g.click('#mbld'); g.wait_for_timeout(200)
        inb, hb = g.evaluate(RS), g.evaluate('location.hash')
        check(f'modes ({what}): Build shows nothing of Repair\'s ({hb})', inb is not None and inb['part'] is None and inb['sel'] == [] and inb['trail'] == [] and 'part=' not in hb and 'signal=' not in hb and not g.is_visible('#out') and g.is_visible('#build'))
        g.click('#mrep'); g.wait_for_timeout(250)
        after, h1 = g.evaluate(RS), g.evaluate('location.hash')
        if after: after = {**after, 'kept': before['kept']}
        check(f'modes ({what}): back in Repair, all of it is back and the link says so ({h0} -> {h1})', after == before and h1 == h0 and g.inner_text('#out') == out0)
        return before
    g = open_page(b, '#board=a2000'); g.wait_for_timeout(300)
    pads = g.evaluate(PADS2); box = g.query_selector('#c').bounding_box()
    for q in pads: g.mouse.click(box['x'] + q[2], box['y'] + q[3]); g.wait_for_timeout(150)
    g.fill('#s', 'U100'); g.wait_for_timeout(150); g.click('#out .r >> nth=0'); g.wait_for_timeout(300)
    g.locator('#out .r.st', has_text='U500').first.click(modifiers=['Shift']); g.wait_for_timeout(200)   # paired from the list
    g.click('#out [data-pv="1"]'); g.wait_for_timeout(200)
    r0 = g.evaluate(RS) or {}
    check(f'modes: two signals followed from pins, U100 open and paired with U500, other parts hidden ({len(pads)} pins: {[q[4] for q in pads]})', len(pads) == 2 and r0.get('part') == 'U100' and r0.get('mate') == 'U500' and r0.get('pairView') == 1 and len(r0.get('sel', [])) >= 2)
    mode_round(g, 'a pair')
    check('modes: the pair view is still Hide other parts', g.get_attribute('#out [data-pv="1"]', 'aria-pressed') == 'true')
    g.keyboard.press('Escape'); g.wait_for_timeout(150)
    g.click('#out .prow > .r >> nth=3'); g.wait_for_timeout(150)
    g.click('#out .r.st >> nth=0'); g.wait_for_timeout(300)
    g.click('#out .prow > .r >> nth=1'); g.wait_for_timeout(150)
    g.click('#pbtn'); g.wait_for_timeout(150)
    r1 = g.evaluate(RS) or {}
    check(f'modes: a part opened from U100\'s list, Back to U100, a pin chosen, the panel closed ({r1.get("part")}, {r1.get("trail")}, pin {r1.get("pin")})', r1.get('trail') == ['U100'] and r1.get('pin') and not r1.get('pane'))
    mode_round(g, 'a trail and a pin, panel closed')
    g.screenshot(path=f'{R}/build/shots/modes-repair-back.png')
    g.click('#mbld'); g.wait_for_timeout(150); g.select_option('#b', 'a4000'); g.wait_for_function("window.__abv.model().data.id === 'a4000'"); g.wait_for_timeout(300)
    g.click('#mrep'); g.wait_for_timeout(200)
    r2 = g.evaluate(RS) or {}
    check('modes: a board opened while in Build starts Repair fresh', r2.get('part') is None and r2.get('sel') == [] and r2.get('trail') == [])
    g.close()

    # ---- signal pills: one open at a time (a repairer's request)
    g = open_page(b, '#board=a4000'); g.wait_for_timeout(200)
    sigs = g.evaluate("() => { const m = window.__abv.model(); return m.data.nets.map((n, i) => [n, m.nets[i].pins.length]).filter(([n, k]) => k >= 3 && /^[A-Za-z_][A-Za-z0-9_]*$/.test(n)).slice(0, 5).map(x => x[0]) }")
    g.close()
    g = open_page(b, '#board=a4000&' + '&'.join('signal=' + x for x in sigs)); g.wait_for_timeout(300)
    names = g.evaluate("() => [...document.querySelectorAll('#out .pill .pb span:nth-child(2)')].map(e => e.textContent)")
    on = g.evaluate("() => [...document.querySelectorAll('#out .pill .pb[aria-pressed=true]')].map(e => e.parentElement.querySelector('.pb span:nth-child(2)').textContent)")
    check(f'pills: one per chosen signal, the last one in the link open ({len(names)} pills, open {on})', len(names) == 5 and on == [sigs[-1]] and g.locator('#out h2.sigh').count() == 1)
    lab = g.get_attribute('#out .pill .pb >> nth=0', 'aria-label') or ''
    check(f'pills: a screen reader hears the name and the pin count apart ({lab})', lab.startswith(names[0] + ', ') and 'pin' in lab)
    rows = g.locator('#out .r').count(); want = int(re.search(r'\((\d+) pins?\)', g.inner_text('#out h2.sigh')).group(1))
    check(f'pills: only the open signal lists its pins ({rows} rows, {want} pins)', rows == min(want, 400))
    other = [x for x in names if x not in on][0]
    g.click(f'#out .pill:has-text("{other}") .pb'); g.wait_for_timeout(150)
    now = g.inner_text('#out h2.sigh')
    check(f'pills: clicking a pill opens that signal ({now})', now.startswith(other) and g.locator('#out .pill .pb[aria-pressed=true]').count() == 1)
    g.click(f'#out .pill:has-text("{other}") .px'); g.wait_for_timeout(150)
    left = g.locator('#out .pill').count()
    check('pills: after × the keyboard stays in the pills', g.evaluate("() => !!document.activeElement?.closest('#out .pill')"))
    check(f'pills: × removes it and another opens ({left} left)', left == 4 and g.locator('#out h2.sigh').count() == 1 and other not in g.inner_text('#out h2.sigh'))
    g.close()
    g = open_page(b, '#board=a4000&' + '&'.join('signal=' + x for x in sigs), size=(390, 844), has_touch=True, is_mobile=True); g.wait_for_timeout(300)
    check('pills: on a phone they wrap, nothing runs off sideways', g.evaluate("() => { const o = document.getElementById('out'); return o.scrollWidth <= o.clientWidth + 1 }"))
    g.close()
    # ---- a pad with no net in the data is unknown, never 'not connected'; a board without port pinouts says so
    g = open_page(b, '#board=a4000t-r4'); g.wait_for_timeout(300)
    check('a board without port pinouts says so', 'No port pinouts for this board yet' in (g.text_content('#out') or ''))
    g.close(); g = open_page(b, '#board=cd32-r41'); g.wait_for_timeout(300)
    pt = g.evaluate("() => { const a = window.__abv, v = a.view(); for (const p of a.model().parts) for (const d of p.pads) if (d.net < 0 && d.L === 0 && !p.th) { const [x, y] = v.toScreen(d.x, d.y); if (x > 20 && y > 20 && x < v.W - 20 && y < v.H - 20) return [x, y] } return null }")
    if pt:
        g.mouse.move(*page(pt)); g.wait_for_timeout(200); tt = g.inner_text('#tip')
        check(f'a pad with no net reads "no known connection" ({tt.splitlines()[:2]})', 'no known connection' in tt and 'not connected' not in tt)
    else: check('an unknown pad on screen to test the wording', False)
    g.close()
    # ---- the start page: the bare address shows it; a card opens its board; Back and the title come back to it
    g = open_page(b, '')
    nb = g.evaluate("() => window.__abv.boards ? window.__abv.boards().length : document.querySelectorAll('#b optgroup:first-of-type option').length")
    check('the bare address shows the start page, not a board', g.evaluate('window.__abv.home()') and g.is_visible('#home') and not g.is_visible('#c') and g.evaluate('location.hash') == '')
    check(f'the start page lists every board as a card ({g.locator(".hcard").count()} of {nb})', g.locator('.hcard').count() == nb)
    check('the start page links to how it works', g.is_visible('#hhow'))
    g.click('#hhow'); g.wait_for_timeout(200)
    check('How it works opens as a dialog that explains the modes and labels', g.evaluate("document.getElementById('helpd').open") and all(t in g.inner_text('#helpd') for t in ('Repair mode', 'Build mode', 'No known connection', 'No value in the source data', 'Keys')))
    g.keyboard.press('Escape'); g.wait_for_timeout(150)
    g.keyboard.press('?'); g.wait_for_timeout(150)
    check('? opens How it works', g.evaluate("document.getElementById('helpd').open"))
    g.keyboard.press('Escape'); g.wait_for_timeout(150)
    g.click('#mbtn'); g.wait_for_timeout(100)
    check('More has How it works', g.is_visible('#helpb'))
    # ---- Connect your agent: from the start page, the top bar and #connect; not in the offline file
    g.keyboard.press('Escape'); g.wait_for_timeout(100)
    if offline: check('the offline file has no Connect your agent', g.evaluate("() => !document.getElementById('agentb').offsetParent"))
    else:
        check('Connect your agent is in the start page’s top bar, in words', g.is_visible('#agentb') and g.inner_text('#agentb').strip() == 'Connect your agent')
        g.click('#agentb'); g.wait_for_timeout(150); at = g.inner_text('#agentd')
        check('the start page opens Connect your agent, with the address and a prompt that asks for the board', g.evaluate("document.getElementById('agentd').open") and 'https://amigainfo.com/mcp' in at and '[board and revision]' in at)
        g.evaluate("() => { navigator.clipboard.writeText = async t => { window.__txt = t } }")
        g.click('#agentd button[data-id=claude-code]'); g.click('#agentd .agb button'); g.wait_for_timeout(50)
        check('picking Claude Code copies its command', g.evaluate('window.__txt') == 'claude mcp add --transport http --scope user amiga-board-view https://amigainfo.com/mcp')
        g.keyboard.press('Escape'); a = open_page(b, '#board=a600-r2a'); a.wait_for_timeout(300); a.click('#agentb'); a.wait_for_timeout(150)
        r = a.evaluate("() => { const c = document.getElementById('v').getBoundingClientRect(), p = document.getElementById('agent').getBoundingClientRect(); return [c.right, p.left, document.querySelectorAll('dialog[open]').length] }")
        check(f'on a board it is a tab of the side panel, beside the board and not over it ({r})', a.is_visible('#agent') and r[0] <= r[1] and r[2] == 0 and a.get_attribute('#agentb', 'aria-pressed') == 'true')
        a.click('#agmore summary'); a.click('#agent button[data-id=codex]'); a.reload(); a.wait_for_function('window.__abv && window.__abv.ready', timeout=30000); a.wait_for_timeout(300)   # the tab is open again by itself
        a.click('#agmore summary'); check('on a board the prompt names it, and the client last picked is kept', 'A600 Rev 2A (board id a600-r2a)' in a.inner_text('#agent') and a.get_attribute('#agent button[data-id=codex]', 'aria-pressed') == 'true')
        a.click('#px'); a.click('#pbtn'); check('opened again with Details, the tab and its button agree', a.is_visible('#agent') and a.get_attribute('#agentb', 'aria-pressed') == 'true')
        wide = []
        for w in (1100, 1251, 1280, 1400, 1599, 1600):
            a.set_viewport_size({'width': w, 'height': 720}); a.wait_for_timeout(100); wide.append(a.evaluate("() => { const r = document.getElementById('pbtn').getBoundingClientRect(); return r.right <= innerWidth && document.getElementById('b').offsetWidth >= 100 }"))
        check(f'the top bar has room for it: Details and the board list stay whole ({wide})', all(wide))
        a.click('#agentb'); a.wait_for_timeout(100); check('the same button closes the panel again', not a.is_visible('#agent') and a.get_attribute('#agentb', 'aria-pressed') == 'false')
        a.close(); a = open_page(b, ''); a.set_viewport_size({'width': 390, 'height': 800}); a.click('#menub'); a.click('#agentb'); a.wait_for_timeout(150)   # on a phone it is in the menu
        check('it fits a phone', a.evaluate("() => { const r = document.querySelector('#agentd .modal-box'); return r.scrollWidth <= r.clientWidth && r.getBoundingClientRect().right <= innerWidth }"))
        a.close(); a = open_page(b, '#connect'); a.wait_for_timeout(300)
        check('#connect opens it on the start page', a.evaluate("window.__abv.home() && document.getElementById('agentd').open")); a.close()
    g.keyboard.press('Escape'); g.wait_for_timeout(100)
    for w, h in ((1280, 720), (1440, 900)):
        g.set_viewport_size({'width': w, 'height': h}); g.wait_for_timeout(200)
        sh, ch = g.evaluate("[document.getElementById('home').scrollHeight, document.getElementById('home').clientHeight]")
        check(f'the start page fits {w}x{h} with no scrolling ({sh} in {ch})', sh <= ch)
    wide = g.add_style_tag(content='#home *{font-family:Verdana,"DejaVu Sans",sans-serif!important}')   # Linux's font is wider than a Mac's: names wrap, so rows are taller
    for w, h in ((1280, 720), (1440, 900)):
        g.set_viewport_size({'width': w, 'height': h}); g.wait_for_timeout(200)
        sh, ch = g.evaluate("[document.getElementById('home').scrollHeight, document.getElementById('home').clientHeight]")
        check(f'and in a wide font at {w}x{h} ({sh} in {ch})', sh <= ch)
    wide.evaluate('e => e.remove()')
    check('the offline download is offered on the site only', g.is_visible('#hoff a') != offline)
    check('no "Continue" for a first visit', g.locator('.hcont').count() == 0)
    g.click('.hcard:has-text("CD32 Rev 4.1")'); g.wait_for_function("() => window.__abv.model() && window.__abv.model().data.id === 'cd32-r41' && !window.__abv.home()", timeout=30000)
    check('a card opens its board', 'board=cd32-r41' in g.evaluate('location.hash') and g.is_visible('#c'))
    g.go_back(); g.wait_for_timeout(400)
    check('Back returns to the start page', g.evaluate('window.__abv.home()') and g.is_visible('#home'))
    check('a returning visitor can continue with the last board', 'CD32 Rev 4.1' in (g.text_content('.hcont') or ''))
    g.set_viewport_size({'width': 1280, 'height': 720}); g.wait_for_timeout(200)
    sh, ch = g.evaluate("[document.getElementById('home').scrollHeight, document.getElementById('home').clientHeight]")
    check(f'with Continue shown at 1280x720 it still fits with no scrolling ({sh} in {ch})', sh <= ch)
    g.set_viewport_size({'width': 1440, 'height': 900}); g.wait_for_timeout(200)
    sh, ch = g.evaluate("[document.getElementById('home').scrollHeight, document.getElementById('home').clientHeight]")
    check(f'with Continue shown at 1440x900 it still fits with no scrolling ({sh} in {ch})', sh <= ch)
    check('Continue sits at the top of the preview column', g.evaluate("(() => { const c = document.querySelector('.hcont').getBoundingClientRect(), p = document.getElementById('hprev').getBoundingClientRect(); return c.bottom <= p.top + 1 && c.right > p.left })()"))
    check('the preview shows the last board by default', g.evaluate('window.__abv.preview().id') == 'cd32-r41')
    g.click('.hcont'); g.wait_for_function("() => !window.__abv.home() && window.__abv.model().data.id === 'cd32-r41'", timeout=30000)
    g.click('#bar h1'); g.wait_for_timeout(300)
    check('the title goes back to the start page', g.evaluate('window.__abv.home()') and g.evaluate('location.hash') == '')
    g.close()
    g = open_page(b, '', size=(390, 844), has_touch=True, is_mobile=True)
    check('the start page fits a phone', g.evaluate('document.documentElement.scrollWidth') <= 390 and g.evaluate("document.getElementById('home').scrollWidth") <= 390)
    g.close()
    # ---- the start page's preview: a drawing of the board under the pointer or focus, one signal traced
    reqs = []
    g = open_page(b, '', size=(1440, 900)); g.on('request', lambda r: reqs.append(r.url))
    loaded = lambda i: g.wait_for_function(f"() => window.__abv.preview().id === '{i}' && window.__abv.preview().loaded", timeout=15000)
    pix = "() => { const c = document.querySelector('#hprev canvas'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; const s = new Set(); let h = 0; for (let i = 0; i < d.length; i += 4 * 97) { s.add(d[i] << 16 | d[i + 1] << 8 | d[i + 2]); h = (h * 31 + d[i] + d[i + 1] * 7 + d[i + 2] * 13) % 1000000007 } return [s.size, h] }"
    first = g.evaluate('window.__abv.preview().id'); loaded(first)
    check(f'with no last board the preview shows the first board on the page ({first})', first == g.evaluate("document.querySelector('.hcard').dataset.id"))
    n0, h0 = g.evaluate(pix)
    check(f'the preview draws the board (non-blank: {n0} colours)', n0 > 20)
    lab = g.get_attribute('#hprev canvas', 'aria-label') or ''
    check(f'the drawing is an image named for the board and its traced signal ({lab})', g.get_attribute('#hprev canvas', 'role') == 'img' and g.text_content('#hprev .hpn') in lab and (g.evaluate('window.__abv.preview().net') or '@') in lab)
    tr = g.text_content('#hprev .hptr') or ''
    check(f'the caption says what is traced ({tr})', re.fullmatch(r'Tracing \S+: from \S+ (pin|pad) \S+ to \d+ more pads?\.', tr) is not None)
    check('the preview says the parts and nets, source and licence as links', re.search(r'\d+ parts · \d+ nets', g.text_content('#hprev .hpnum') or '') is not None and g.locator('#hprev .hpsrc a').count() == 2)
    f0 = g.evaluate('window.__abv.preview().frames'); g.wait_for_timeout(500); f1 = g.evaluate('window.__abv.preview().frames')
    check(f'the traced signal is animated on the start page ({f0} -> {f1} frames)', f1 > f0 + 5)
    name0 = g.text_content('#hprev .hpn')
    g.hover('.hcard[data-id="a4000"]'); loaded('a4000'); g.wait_for_timeout(100)
    n1, h1 = g.evaluate(pix)
    check(f'hovering another board changes the name and the drawing ({name0} -> {g.text_content("#hprev .hpn")})', g.text_content('#hprev .hpn') != name0 and h1 != h0 and n1 > 20)
    check('the hovered board is marked', g.evaluate("document.querySelector('.hcard.hon').dataset.id") == 'a4000')
    g.mouse.move(2, 2)   # off the cards, so a layout change does not put another under the pointer
    g.focus('.hcard[data-id="rea4091-r4"]'); loaded('rea4091-r4')
    check('keyboard focus shows that board, and focus stays on its link', g.evaluate("document.activeElement.dataset.id") == 'rea4091-r4' and 'ReA4091 Rev 4' in g.text_content('#hprev .hpgo'))
    g.set_viewport_size({'width': 1280, 'height': 720}); g.wait_for_timeout(200)
    sh, ch = g.evaluate("[document.getElementById('home').scrollHeight, document.getElementById('home').clientHeight]")
    check(f'with the preview of another board at 1280x720 the start page still fits ({sh} in {ch})', sh <= ch)
    if offline: check(f'offline the previews come from the file, with no network request ({[u for u in reqs if not u.startswith(("file:", "data:"))][:3]})', all(u.startswith(('file:', 'data:')) for u in reqs))
    else:
        full = [u for u in reqs if re.search(r'/data/[^/]+\.json', u) and not u.endswith('/index.json')]
        check(f'the start page fetches previews only, never a whole board ({full[:3]})', not full and any('/data/preview/' in u for u in reqs))
    g.click('#hprev .hpgo'); g.wait_for_function("() => !window.__abv.home() && window.__abv.model() && window.__abv.model().data.id === 'rea4091-r4'", timeout=30000)
    check('Open in the preview opens that board', 'board=rea4091-r4' in g.evaluate('location.hash'))
    f2 = g.evaluate('window.__abv.preview().frames'); g.wait_for_timeout(400)
    check('the animation stops when a board opens', g.evaluate('window.__abv.preview().frames') == f2 and not g.evaluate('window.__abv.preview().running'))
    g.go_back(); g.wait_for_timeout(400)
    f3 = g.evaluate('window.__abv.preview().frames'); g.wait_for_timeout(400)
    check('and runs again back on the start page', g.evaluate('window.__abv.preview().frames') > f3)
    g.set_viewport_size({'width': 1000, 'height': 800}); g.wait_for_timeout(200)
    check('below 1100 px wide the preview column is hidden', not g.is_visible('#hprev') and not g.is_visible('#hprev canvas'))
    g.close()
    g = open_page(b, '', size=(1440, 900), reduced_motion='reduce')
    g.wait_for_function("() => window.__abv.preview().loaded", timeout=15000); g.wait_for_timeout(500)
    n2, _ = g.evaluate(pix)
    check(f'with reduced motion the trace is drawn still: no animation frames ({g.evaluate("window.__abv.preview().frames")}), the drawing still there ({n2} colours)', g.evaluate('window.__abv.preview().frames') == 0 and n2 > 20)
    g.close()
    # the board list in the top bar is as wide as the name it shows: none is cut or runs under the arrow
    CUT = """() => { const e = document.getElementById('b'), was = e.value, x = document.createElement('canvas').getContext('2d'), cut = []
      for (const o of e.options) { if (!o.value) continue; e.value = o.value; const c = getComputedStyle(e); x.font = c.font
        if (x.measureText(o.text).width > e.clientWidth - parseFloat(c.paddingLeft) - parseFloat(c.paddingRight) + 1) cut.push(o.text) }
      let over = -1e9, find = 1e9; const b = document.getElementById('bar')
      for (const o of e.options) { if (!o.value) continue; e.value = o.value; over = Math.max(over, b.scrollWidth - b.clientWidth); find = Math.min(find, document.getElementById('s').offsetWidth) }
      e.value = was; return [cut, over, find] }"""
    q = open_page(b, '#board=a3000-daughterboard')
    for font in ('', 'in a wide font '):   # as on Linux
        if font: q.add_style_tag(content='#bar *{font-family:Verdana,"DejaVu Sans",sans-serif!important}')
        for w in (1280, 1360, 1599, 1600, 1800, 1920):
            q.set_viewport_size({'width': w, 'height': 800}); q.wait_for_timeout(150); cut, over, find = q.evaluate(CUT)
            check(f'{font}at {w} px the board list shows every name whole, at most a note in brackets is shortened, and the bar fits (cut {cut}, over {over}, search {find} px)', all('(' in x for x in cut) and over <= 0 and find >= 90)
    q.close()
    # choosing from the board list on the start page: Back returns to it (the start page's own step is kept)
    g = open_page(b, '')
    g.select_option('#b', 'a500-r8a'); g.wait_for_function("() => !window.__abv.home() && window.__abv.model() && window.__abv.model().data.id === 'a500-r8a'", timeout=30000)
    g.go_back(); g.wait_for_timeout(400)
    check('Back after choosing from the board list returns to the start page', g.evaluate('window.__abv.home()'))
    check('the start page takes focus to its heading when shown again', g.evaluate("document.activeElement && document.activeElement.id") == 'hh')
    if not offline:   # a schematic on its own leaves the start page
        opt = g.evaluate("[...document.querySelectorAll('#b option')].map(o => o.value).find(v => v.startsWith('sch:'))")
        if opt:
            g.select_option('#b', opt); g.wait_for_timeout(1500)
            check('choosing a schematic on its own from the start page shows it', not g.evaluate('window.__abv.home()') and g.is_visible('#sp') and 'schematic=' in g.evaluate('location.hash'))
    g.close()
    # a panel width dragged wide on a big screen does not swamp a smaller window
    g = open_page(b, '#board=a4000&part=U150', size=(1600, 900)); g.evaluate("localStorage.setItem('abv-pw', '700')"); g.close()
    g = open_page(b, '#board=a4000&part=U150', size=(900, 860)); g.wait_for_timeout(300)
    check('a wide panel width kept from a big screen is not used for the slide-over panel', g.evaluate("document.getElementById('pane').offsetWidth") <= 400)
    g.evaluate("localStorage.removeItem('abv-pw')"); g.close()
    # ---- the details panel is a column beside the board from 1100 px, with a width you drag and the browser keeps
    g = open_page(b, '#board=a4000&part=U150', size=(1500, 900)); g.wait_for_timeout(300)
    box = lambda q: g.evaluate(f"document.querySelector('{q}').getBoundingClientRect().toJSON()")
    v, pn = box('#v'), box('#pane')
    check(f'the details panel sits beside the board, not over it ({v["right"]:.0f} <= {pn["left"]:.0f})', v['right'] <= pn['left'] + 0.5 and pn['right'] >= 1499)
    d = box('#pd'); g.mouse.move(d['x'] + 3, 450); g.mouse.down(); g.mouse.move(d['x'] - 117, 450, steps=5); g.mouse.up(); g.wait_for_timeout(300)
    w2 = box('#pane')['width']
    check(f'dragging its edge widens it ({pn["width"]:.0f} -> {w2:.0f})', w2 > pn['width'] + 100)
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    check('the width is kept', abs(box('#pane')['width'] - w2) < 2)
    g.close()
    g = open_page(b, '#board=a4000&part=U150', size=(900, 860)); g.wait_for_timeout(300)
    check('on a narrower screen the panel still slides over the board', box('#pane')['left'] < box('#v')['right'] - 50)
    g.close()
    # ---- visit counting: only on the public site, never offline or on a local server (so tests send nothing)
    g = open_page(b, '#board=a500-r8a'); g.wait_for_timeout(200)
    check('no visit counting here: no Plausible script and no notice', g.evaluate("!document.querySelector('script[src*=plausible]') && !document.getElementById('statsn')"))
    g.close()
    # ---- Chris's silkscreen: each chip keeps its outline, and what no part claims is still drawn
    g = open_page(b, '#board=a1200-r1d1'); g.wait_for_timeout(300)
    sk = g.evaluate("() => { const m = window.__abv.model(), u = m.parts.find(p => p.ref === 'U20'); return [u.outlines.length, (m.data.silk || []).length] }")
    check(f'A1200: U20 has its outline and the board markings are drawn ({sk[0]} outline strokes, {sk[1]} other strokes)', sk[0] >= 1 and sk[1] > 0)
    g.close()
    # ---- a part without a value says so plainly
    g = open_page(b, '#board=cd32-r41'); g.wait_for_timeout(300)
    nv = g.evaluate("() => { const m = window.__abv.model(); return m.parts.find(p => !p.val)?.ref ?? null }")
    if nv:
        g.fill('#s', nv); g.wait_for_timeout(300)
        t = g.evaluate("r => { const row = [...document.querySelectorAll('#out .r')].find(x => x.textContent.startsWith(r)); const e = row?.querySelector('.novalue'); return e && [e.textContent, e.title] }", nv)
        check(f'a part without a value reads "no value in the source data" and says why ({nv})', bool(t) and t[0] == 'no value in the source data' and 'gives no value' in t[1])
    else: check('a board without values to test the label on', False)
    g.close()
    # ---- a part value this project added says so, with its source and check; the board's description counts them
    g = open_page(b, '#board=a1200-r2b&part=U2'); g.wait_for_timeout(300)
    av = g.evaluate("() => [document.querySelector('#out .phead .pval.added')?.textContent ?? '', document.querySelector('#out .addedval')?.textContent ?? '', document.querySelector('#infob .valnote')?.textContent ?? '']")
    check(f'A1200 Rev 2B U2: the added value is shown, marked, with its source and check ({av[1][:60]}...)',
          av[0] == '8374 Alice (AA Agnus)' and av[1].startswith('Value added by Amiga Board View; the source data has none. From Commodore schematic A1200 Rev 2') and 'none differ' in av[1])
    check('A1200 Rev 2B: Source and licence counts the added values and names their source', av[2].startswith('Part values: ') and 'Commodore schematic A1200 Rev 2 (AmigaWiki)' in av[2])
    g.close()
    g = open_page(b, '#board=a4000&part=U211'); g.wait_for_timeout(300)
    check('A4000 U211: a value from the source data is not marked as added', g.locator('#out .addedval').count() == 0 and g.locator('#out .phead .pval.added').count() == 0)
    g.close()
    # ---- a schematic of another revision says so in the board's source description
    g = open_page(b, '#board=a500-r8a'); g.wait_for_timeout(300)
    rn = g.evaluate("() => document.querySelector('#infob .revnote')?.textContent ?? ''")
    check(f'A500 Rev 8A: the source description says the schematic is the Rev 6 set and names may differ ({rn[:60]}...)', 'A500_R6' in rn and 'may differ from this board' in rn)
    g.close()
    g = open_page(b, '#board=a4000-rb-chris'); g.wait_for_timeout(300)
    check('A4000 Rev B (Chris): a schematic of its own revision adds no such note', g.evaluate("() => !document.querySelector('#infob .revnote')"))
    g.close()
    # ---- a two-pin passive with both pins on one net gets a calm warning; others do not
    g = open_page(b, '#board=recd32&part=R371'); g.wait_for_timeout(300)
    w = g.evaluate("() => document.querySelector('#out .samenet')?.textContent ?? ''")
    check(f'ReCD32 R371 (pads in file order): both pads on one net is flagged as possibly wrong data or a link, named by its reference and value, with no kind claimed ({w[:60]}...)', w.startswith('R371 (47) has both pads on one net, ') and 'A two-pin part' in w and 'may be wrong' in w and 'jumper or link' in w and 'ferrite' not in w.lower())
    g.close()
    # a ferrite bead only where its letters or value say so, and the text says which (owner, 21 December 2026)
    g = open_page(b, '#board=a2000&part=FB302'); g.wait_for_timeout(300)
    w = g.evaluate("() => document.querySelector('#out .samenet')?.textContent ?? ''")
    check(f'A2000 FB302: the warning names its value and net and says its reference and value mark a ferrite bead ({w[:90]}...)', w.startswith('FB302 (Ferrite_Bead_Small) has both pins on one net, _KBCLK,') and 'Its reference (FB) and its value mark a ferrite bead' in w)
    g.close()
    g = open_page(b, '#board=a4000t-r4&part=R180F'); g.wait_for_timeout(300)   # both ends on the battery until its pin 2 was put on its pad (31 December 2026)
    check('A4000T R180F: its two ends are on two nets, so it has no such warning', g.locator('#out .samenet').count() == 0 and g.locator('#out .phead').count() == 1)
    g.close()
    g = open_page(b, '#board=a4000&part=R465'); g.wait_for_timeout(300)
    check('A4000 R465: a resistor between two nets has no such warning', g.locator('#out .samenet').count() == 0 and g.locator('#out .phead').count() == 1)
    g.close()
    # ---- net names: a schematic suggestion, "Suggest a name", a display name before the original, friendly part names
    # A1200 Rev 1D.1 Net-(C629-1): the reading at its pin U9.2 (page 11) names _PWR_BAD. (Until 28 December 2026 this was the Rev 2B's
    # Net-(P1A-92), which now has its confirmed name _DS.)
    g = open_page(b, '#board=a1200-r1d1&signal=Net-(C629-1)'); g.wait_for_timeout(400)
    out = g.inner_text('#out')
    check('a1200-r1d1: a tool-named net shows what the schematic suggests, as a suggestion', 'The schematic, for another revision, suggests _PWR_BAD (page 11); not confirmed.' in out)
    sh = g.inner_text('#out h2.sigh')
    check(f'a1200-r1d1: the unnamed net is named by the pins it joins, not by the suggestion ({sh})', sh.startswith('unnamed net: U9 pin 2, U13 pin 1, U49 pin 1 +') and 'Net-(C629-1)' in sh and '_PWR_BAD' not in sh)
    href = g.get_attribute('#out a.sname', 'href') or ''
    q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
    check('"Suggest a name" opens the name form filled in, the suggestion as the name', href.startswith('https://github.com/stefanskotte/amiga-board-view/issues/new?')
          and q.get('template') == ['name.yml'] and q.get('name') == ['_PWR_BAD'] and q.get('net') == ['Net-(C629-1)'] and 'U9.2' in q.get('note', [''])[0] and len(href) < 6200)
    g.close()
    g = open_page(b, '#board=a600-r2a&signal=Net-(CN7-10)'); g.wait_for_timeout(400)
    check('a600-r2a: Net-(CN7-10) has no reading on the sheet: no suggestion, but "Suggest a name"', g.locator('#out p.suggest').count() == 0 and g.locator('#out a.sname', has_text='Suggest a name').count() == 1)
    g.screenshot(path=f'{R}/build/shots/netnames-a600.png')
    # a chip with no value: its part number can be suggested, apart from its friendly name; one with a value has no such link
    g.evaluate("location.hash = '#board=a600-r2a&part=U25'"); g.wait_for_timeout(300)
    href = g.locator('#out a.sname', has_text='Suggest a part number').get_attribute('href') or ''; q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
    check(f'a600-r2a U25: "Suggest a part number" opens its own form filled in ({q})', q.get('template') == ['part.yml'] and q.get('part') == ['U25'] and q.get('board') == ['A600 Rev 2A (a600-r2a)'] and '24' in q.get('note', [''])[0])
    check('and the friendly name is asked for beside it', g.locator('#out p.asks a.sname').all_inner_texts() == ['Suggest a part number', 'Suggest a friendly name'])
    g.screenshot(path=f'{R}/build/shots/partnumber-a600.png')
    g.evaluate("location.hash = '#board=a600-r2a&part=U21'"); g.wait_for_timeout(300)
    check('a600-r2a U21 shows 74LS245 from the sheet, how it was checked, and no part number link', g.inner_text('#out .pval') == '74LS245' and 'read by eye' in g.inner_text('#out .addedval') and g.locator('#out a.sname', has_text='part number').count() == 0)
    g.evaluate("location.hash = '#board=a600-r2a&signal=Net-(CN7-10)'"); g.wait_for_timeout(300)
    # a display name, given only here in the page (test-only, never in the data): first, the original after it, both found by search
    n = g.evaluate("""() => { const d = window.__abv.model().data, i = d.nets.indexOf('Net-(CN7-10)'); d.net_names = [[i, '_ACK (D572 - CN7)', 'measured']]; window.__abv.rerender(); return i }""")
    g.wait_for_timeout(200)
    h = g.evaluate("() => { const e = document.querySelector('#out h2.sigh .dname'); return e && [e.firstChild.textContent, e.querySelector('.orig').textContent] }")
    check(f'a display name shows with the original after it, grey ({h})', h == ['_ACK (D572 - CN7)', 'Net-(CN7-10)'])
    pill = g.evaluate("() => document.querySelector('#out .pill .pb .dname')?.textContent")
    check(f'the pill shows it too ({pill})', pill == '_ACK (D572 - CN7) Net-(CN7-10)')
    g.fill('#s', 'D572 - CN7'); g.wait_for_timeout(200)
    check('search finds the net by its display name', g.locator('#out .r .dname', has_text='_ACK (D572 - CN7)').count() == 1)
    g.fill('#s', 'Net-(CN7-10)'); g.wait_for_timeout(200)
    check('and by its original name', g.locator('#out .r .dname', has_text='Net-(CN7-10)').count() == 1)
    g.close()
    # Friendly names on the A4000: a port's name from its pinouts, in a net name, in the part heading, on the label; off again
    g = open_page(b, '#board=a4000'); g.wait_for_timeout(300)
    port, net = g.evaluate("""() => { const m = window.__abv.model(), d = m.data
      for (const p of d.pinouts.ports) { const o = m.parts.find(x => x.ref === p.ref); const q = o && o.pads.find(x => x.net >= 0 && /^N\\$/.test(d.nets[x.net]) && m.nets[x.net].pins.length > 1)
        if (q) { const other = m.nets[q.net].pins.find(x => x.part !== o).part.ref; d.net_names = [[q.net, 'TEST (' + other + ' - ' + p.ref + ')', 'measured']]; return [p.ref + '|' + p.name, d.nets[q.net]] } }
      return [null, null] }""")
    ref, pname = (port or '|').split('|')
    g.fill('#s', net); g.click('#out .r >> nth=0'); g.wait_for_timeout(200)
    off1 = g.evaluate("() => document.querySelector('#out h2.sigh .dname')?.firstChild.textContent")
    g.click('#mbtn'); g.check('#friendly'); g.click('#mbtn'); g.wait_for_timeout(200)
    on = g.evaluate("() => document.querySelector('#out h2.sigh .dname')?.firstChild.textContent")
    check(f'Friendly names: the port\'s name replaces {ref} inside a net name ({off1} -> {on})', bool(port) and off1.endswith(f' - {ref})') and on.endswith(f' - {pname})'))
    check('Friendly names are kept out of links', 'friendly' not in g.evaluate('location.hash'))
    g.fill('#s', ref); g.click(f'#out .r >> nth=0'); g.wait_for_timeout(200)
    hd = g.evaluate("() => [document.querySelector('#out .pref')?.textContent, document.querySelector('#out .pref2')?.textContent]")
    check(f'the part heading shows the friendly name with the reference beside it ({hd})', hd == [pname, ref])
    g.fill('#s', pname); g.wait_for_timeout(200)
    check('search finds a part by its friendly name', g.locator('#out .r', has_text=ref).count() >= 1)
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    check('Friendly names stay on after a reload', g.evaluate("document.getElementById('friendly').checked"))
    g.evaluate("() => { const c = document.getElementById('friendly'); c.checked = false; c.dispatchEvent(new Event('change')) }")
    g.fill('#s', ref); g.click(f'#out .r >> nth=0'); g.wait_for_timeout(200)
    check('with Friendly names off the heading is the reference alone', g.evaluate("() => [document.querySelector('#out .pref')?.textContent, document.querySelector('#out .pref2')]") == [ref, None])
    g.close()
    # ---- the minimap: at the top of the details panel (never over the board) once zoomed in; a click or drag moves there
    g = open_page(b, '#board=a4000'); g.wait_for_timeout(300)
    MM = 'window.__abv.minimap()'
    # where the minimap says the view is, and where the board view's free area really is centred, in board units
    MID = """() => { const a = window.__abv, s = a.minimap(), v = a.view(), f = s.fit, r = s.rect
      const [mx, my] = [r[0] + r[2] / 2, r[1] + r[3] / 2], c = v.toBoard(v.W / 2, v.H / 2)
      return [[f.bx + (mx - f.x0) / (f.sx * f.s), f.by + (my - f.y0) / f.s], c, 1 / f.s] }"""
    ZOOM = "z => { const v = window.__abv.view(); v.zoomAt(v.W / 2, v.H / 2, z); window.__abv.redraw() }"
    g.click('#pbtn'); g.wait_for_timeout(300)
    check('minimap: on by default on a computer, and hidden while the whole board is on screen', g.evaluate("document.getElementById('minion').checked") and not g.evaluate(MM)['shown'] and not g.is_visible('#mm'))
    g.evaluate(ZOOM, 5); g.wait_for_timeout(300)
    mb, cb, pb = g.locator('#mm').bounding_box(), g.locator('#c').bounding_box(), g.locator('#pane').bounding_box()
    over = mb['x'] < cb['x'] + cb['width'] and cb['x'] < mb['x'] + mb['width'] and mb['y'] < cb['y'] + cb['height'] and cb['y'] < mb['y'] + mb['height']
    check(f'minimap: zoomed in it shows at the top of the panel, not over the board ({mb})', g.evaluate(MM)['shown'] and g.is_visible('#mm') and not over and mb['x'] >= pb['x'] and mb['y'] < pb['y'] + 120)
    (mx, my), (vx, vy), tol = g.evaluate(MID)
    check(f'minimap: its rectangle is where the board view is ({mx:.0f},{my:.0f} vs {vx:.0f},{vy:.0f})', abs(mx - vx) < 2 * tol and abs(my - vy) < 2 * tol)
    def mini_at(x, y):   # page coordinates of board point (x, y) on the minimap
        f = g.evaluate(MM)['fit']; return mb['x'] + f['x0'] + f['sx'] * (x - f['bx']) * f['s'], mb['y'] + f['y0'] + (y - f['by']) * f['s']
    box = g.evaluate('window.__abv.model().box'); bx, by = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    k0 = g.evaluate('window.__abv.view().k'); g.mouse.click(*mini_at(bx, by)); g.wait_for_timeout(300)
    cx_, cy_ = g.evaluate('(() => { const v = window.__abv.view(); return v.toBoard(v.W / 2, v.H / 2) })()'); tol = 1.5 / g.evaluate(MM)['fit']['s']
    check(f'minimap: a click moves the view there, at the same zoom ({cx_:.0f},{cy_:.0f} vs {bx:.0f},{by:.0f})', abs(cx_ - bx) < tol and abs(cy_ - by) < tol and g.evaluate('window.__abv.view().k') == k0)
    tx, ty = box[0] + (box[2] - box[0]) * 0.25, box[1] + (box[3] - box[1]) * 0.7
    g.mouse.move(*mini_at(bx, by)); g.mouse.down(); g.mouse.move(*mini_at((bx + tx) / 2, (by + ty) / 2)); g.mouse.move(*mini_at(tx, ty)); g.mouse.up(); g.wait_for_timeout(300)
    cx_, cy_ = g.evaluate('(() => { const v = window.__abv.view(); return v.toBoard(v.W / 2, v.H / 2) })()')
    check(f'minimap: a drag takes the view along ({cx_:.0f},{cy_:.0f} vs {tx:.0f},{ty:.0f})', abs(cx_ - tx) < tol and abs(cy_ - ty) < tol)
    PIX = "() => Array.from(document.getElementById('mm').getContext('2d').getImageData(0, 0, 40, 40).data.slice(0, 4))"
    p0 = g.evaluate(PIX); g.click('#bot'); g.wait_for_timeout(300); (mx, my), (vx, vy), tol = g.evaluate(MID)
    check(f'minimap: turned over, it mirrors with the board and still marks the view ({mx:.0f},{my:.0f} vs {vx:.0f},{vy:.0f})', g.evaluate(MM)['fit']['sx'] == -1 and abs(mx - vx) < 2 * tol and abs(my - vy) < 2 * tol)
    g.click('#top'); g.click('#mbtn'); g.select_option('#theme', 'light' if g.evaluate("document.documentElement.dataset.theme") != 'light' else 'dark'); g.click('#mbtn'); g.wait_for_timeout(300)
    check(f'minimap: it follows the theme ({p0} -> {g.evaluate(PIX)})', g.evaluate(PIX) != p0)
    g.evaluate("window.__abv.fit()"); g.wait_for_timeout(300)
    check('minimap: fitting the board hides it again', not g.evaluate(MM)['shown'])
    g.evaluate(ZOOM, 5); g.wait_for_timeout(300); g.click('#v3d'); g.wait_for_function('(() => { const s = window.__abv.d3(); return s && s.open })()', timeout=30000); g.wait_for_timeout(300)
    check('minimap: hidden in 3D', not g.is_visible('#mm'))
    g.click('#v2d'); g.wait_for_timeout(300)
    check('minimap: back in 2D it shows again', g.is_visible('#mm'))
    g.click('#px'); g.wait_for_timeout(200)
    check('minimap: closing the panel takes it along', not g.is_visible('#mm'))
    g.click('#pbtn'); g.wait_for_timeout(200); g.click('#mmx'); g.wait_for_timeout(200)
    check('minimap: its × hides it and turns the switch under More off', not g.is_visible('#mm') and not g.evaluate("document.getElementById('minion').checked"))
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    check('minimap: the choice is kept after a reload', not g.evaluate("document.getElementById('minion').checked"))
    g.click('#mbtn'); g.check('#minion'); g.click('#mbtn'); g.evaluate(ZOOM, 5)   # the panel is still open; g.wait_for_timeout(300)
    check('minimap: More turns it on again', g.is_visible('#mm'))
    g.set_viewport_size({'width': 900, 'height': 800}); g.wait_for_timeout(300)
    (mx, my), _, tol = g.evaluate(MID); vx, vy = g.evaluate("(() => { const v = window.__abv.view(), w = document.getElementById('pane').offsetWidth; return v.toBoard((v.W - w) / 2, v.H / 2) })()")
    check(f'minimap: where the panel lies over the board, the rectangle is the part left free ({mx:.0f},{my:.0f} vs {vx:.0f},{vy:.0f})', g.is_visible('#mm') and abs(mx - vx) < 2 * tol and abs(my - vy) < 2 * tol)
    g.close()
    ph = open_page(b, '#board=a4000', size=(390, 844)); ph.wait_for_timeout(300)
    check('minimap: off by default on a phone, where the panel is a sheet over the board', not ph.evaluate("document.getElementById('minion').checked"))
    ph.close()
    # ---- following a signal through series parts, and the parts followed signals share
    g = open_page(b, '#board=a2000&signal=/chipram/DRAB0'); g.wait_for_timeout(300)
    check('Through series parts is off by default, and draws nothing extra', g.locator('#thru').count() == 1 and not g.is_checked('#thru') and g.evaluate('window.__abv.thru()') is None)
    SNAPC = "() => { const c = document.getElementById('c'), o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d'); x.drawImage(c, 0, 0); return Array.from(x.getImageData(0, 0, o.width, o.height).data.filter((_, i) => i % 4 === 0)) }"
    g.evaluate("""() => { const a = window.__abv, v = a.view(), o = a.model().parts.find(p => p.ref === 'RP500'); v.k = 0.25; v.ox = v.W / 2 - (o.bb[0] + o.bb[2]) / 2 * v.k * v.sx; v.oy = v.H / 2 - (o.bb[1] + o.bb[3]) / 2 * v.k; a.redraw() }""")
    g.wait_for_timeout(400); before = g.evaluate(SNAPC)
    g.check('#thru'); g.wait_for_timeout(400); after = g.evaluate(SNAPC)
    t = g.evaluate('window.__abv.thru()'); o = g.inner_text('#out')
    check(f'on: the data bus goes on through its isolated pack RP500, pin 1 to 2 ({t})', t == {'nets': ['Net-(RP500-Pad2)'], 'via': ['RP500']} and 'through RP500' in o and 'pin 1 → 2' in o)
    check('the net beyond is drawn on the board', sum(1 for x, y in zip(before, after) if x != y) > 200)
    g.click('#out .thstop summary'); stop = g.locator('#out .thstop .r', has_text='RP503').inner_text()
    check(f'a bussed pack is not passed through, and says why ({stop!r})', 'bussed' in stop)
    check('the switch is kept out of links', 'thru' not in g.evaluate('location.hash'))
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    check('the switch stays on after a reload', g.is_checked('#thru') and g.evaluate('window.__abv.thru()') is not None)
    g.select_option('#thrud', '2'); g.wait_for_timeout(200)
    check('the depth can be raised, and stays', g.evaluate("JSON.parse(localStorage.getItem('abv-through')).depth") == 2 and g.evaluate("document.getElementById('thrud').value") == '2')
    g.click('#out .r.thop >> nth=0'); g.wait_for_timeout(200)
    check(f'a net beyond can be followed as a signal of its own ({g.evaluate("location.hash")})', g.locator('#out .pill').count() == 2 and g.evaluate("decodeURIComponent(location.hash)").count('Net-(RP500-Pad2)') == 1)
    # the parts both followed signals touch, against the data
    d = g.evaluate("() => { const m = window.__abv.model(); return m.parts.map(p => [p.ref, p.pads.map(q => q.net)]) }")
    g.goto(URL.split('#')[0] + '#board=a2000&signal=/chipram/DRAB0&signal=/chipram/DRAB1'); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    nets = g.evaluate("() => { const m = window.__abv.model(); return ['/chipram/DRAB0', '/chipram/DRAB1'].map(n => m.data.nets.indexOf(n)) }")
    want = [r for r, ns in d if all(n in ns for n in nets)]
    got = g.evaluate('window.__abv.shared()')
    check(f'Parts on all 2 signals lists exactly the parts on both ({got})', sorted(got or []) == sorted(want) and len(want) >= 2 and f'Parts on all 2 signals ({len(want)})' in g.inner_text('#out'))
    g.click('#out .pill .px >> nth=0'); g.wait_for_timeout(200)
    check('one signal: no shared parts', g.evaluate('window.__abv.shared()') is None and 'Parts on all' not in g.inner_text('#out'))
    g.fill('#s', 'GND'); g.click('#out .r:has-text("GND") >> nth=0'); g.wait_for_timeout(200)
    check('power and ground are never followed through parts', 'Power and ground are not followed' in g.inner_text('#out'))
    # every pack whose wiring a source states is passed pin to pin, exactly as listed, on every board with packs
    for bid in ('a2000', 'a500p', 'a4092'):
        g.evaluate("id => window.__abv.load(id)", bid); g.wait_for_timeout(200)
        d = g.evaluate("() => { const m = window.__abv.model(); return { nets: m.data.nets, power: m.data.power, packs: m.data.packs, parts: m.parts.map(p => [p.ref, p.pads.map(q => [q.n, q.net])]) } }")
        P, power, bad, n = {r: dict(ps) for r, ps in d['parts']}, set(d['power']), [], 0
        for ref, w, _ in d['packs']:
            pins = P[ref]; N = len(pins)
            mate = lambda i: (i + 1 if i % 2 else i - 1) if w == 'adjacent' else N + 1 - i if w == 'opposite' else None
            for a in sorted({x for x in pins.values() if x >= 0 and x not in power}):
                hops = g.evaluate("n => window.__abv.throughOf(n)", a)
                mine = sorted(tuple(h) for h in hops['hops'] if h[0] == ref)
                exp = sorted((ref, str(i), str(mate(i)), pins[str(mate(i))], 1) for i in range(1, N + 1)
                             if pins[str(i)] == a and mate(i) and pins[str(mate(i))] >= 0 and pins[str(mate(i))] not in power and pins[str(mate(i))] != a)
                n += 1
                if mine != exp: bad.append(f'{ref} from {d["nets"][a]}: {mine} want {exp}')
                if w not in ('adjacent', 'opposite') and not any(s[0] == ref for s in hops['stops']): bad.append(f'{ref}: no reason given')
        check(f'{bid}: the packs pass {n} nets on exactly as their wiring says ({bad[:3]})', n > 0 and not bad)
    g.close()
    # ---- smooth wheel zoom
    g = open_page(b, '#board=a4000')
    # let the first frames, which build the board's paths and silkscreen layer, pass: a frame over 200 ms ends the easing in one
    g.evaluate('() => new Promise(r => { let n = 0; const f = () => ++n < 10 ? requestAnimationFrame(f) : r(); requestAnimationFrame(f) })')
    frame = "() => new Promise(r => { const t = []; const f = n => { t.push(n); window.__abv.view().k *= 1.001; window.__abv.redraw(); t.length < 11 ? requestAnimationFrame(f) : r(Math.round((t[10] - t[0]) / 10)) }; requestAnimationFrame(f) })"
    pan = frame.replace('window.__abv.view().k *= 1.001', 'window.__abv.view().ox += 3')
    on = g.evaluate(frame); onp = g.evaluate(pan)
    g.evaluate('window.__abv.layerCache(false)'); g.wait_for_timeout(300); raw, rawp = g.evaluate(frame), g.evaluate(pan); g.evaluate('window.__abv.layerCache(true)')
    g.evaluate("document.getElementById('scr').click()"); off = g.evaluate(frame); offp = g.evaluate(pan); g.evaluate("document.getElementById('scr').click()")
    print(f'info a moving frame of the A4000 takes {on} ms zooming, {onp} ms panning with the silkscreen held as a bitmap; {raw} and {rawp} ms drawing it every frame; {off} and {offp} ms without it')
    # the held silkscreen: once the board stops, what is drawn is exactly what drawing every layer afresh gives
    # pixels copied to a canvas of their own, so reading them never changes how Chrome draws the board's canvas; compared in the page
    SNAP = "() => { const c = document.getElementById('c'), o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d', { willReadFrequently: true }); x.drawImage(c, 0, 0); return x.getImageData(0, 0, o.width, o.height).data }"
    KEEP = f"n => {{ (window.__snaps ??= {{}})[n] = ({SNAP})() }}"
    DIFF = "([p, q]) => { const a = window.__snaps[p], b = window.__snaps[q]; if (a.length !== b.length) return -1; let n = 0; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) n++; return n }"
    def same_as_fresh(what):
        g.wait_for_timeout(400); g.evaluate(KEEP, 'held')
        g.evaluate('window.__abv.layerCache(false)'); g.wait_for_timeout(200); g.evaluate(KEEP, 'fresh'); nd = g.evaluate(DIFF, ['held', 'fresh']); g.evaluate('window.__abv.layerCache(true)'); g.wait_for_timeout(200)
        check(f'held silkscreen: {what}, the board at rest is drawn exactly as without the cache ({nd} bytes differ)', nd == 0)
    MOVE = "([z, n]) => new Promise(r => { let i = 0; const f = () => { const v = window.__abv.view(); v.zoomAt(v.W / 2, v.H / 2, z); v.ox += 4; v.oy += 2; window.__abv.redraw(); ++i < n ? requestAnimationFrame(f) : requestAnimationFrame(() => requestAnimationFrame(r)) }; requestAnimationFrame(f) })"
    # a pan: the held bitmap is moved by whole pixels, so the moving frame is nearly the still one (only the far side's faint copy may differ)
    # from rest: panned straight after a zoom, the layer is still the zoomed copy, in place but softer, and on a slow machine that was compared here
    g.wait_for_timeout(400)
    g.evaluate(MOVE, [1, 15]); g.evaluate(KEEP, 'moving'); g.wait_for_timeout(400); g.evaluate(KEEP, 'still')
    g.evaluate("document.getElementById('scr').click()"); g.wait_for_timeout(200); g.evaluate(KEEP, 'none'); g.evaluate("document.getElementById('scr').click()")
    BIG = "([p, q]) => { const a = window.__snaps[p], b = window.__snaps[q]; let n = 0; for (let i = 0; i < a.length; i += 4) if (Math.max(Math.abs(a[i] - b[i]), Math.abs(a[i + 1] - b[i + 1]), Math.abs(a[i + 2] - b[i + 2])) > 64) n++; return n }"
    dm, dn = g.evaluate(BIG, ['moving', 'still']), g.evaluate(BIG, ['none', 'still'])   # pixels far off: a shifted or missing layer, not rounding
    check(f'held silkscreen: while the board pans it is drawn from the held bitmap, in its place (pixels far off the still frame: {dm}; {dn} with no silkscreen)', dm < dn / 50)
    g.evaluate(MOVE, [1.03, 15])
    same_as_fresh('after a zoom and pan')
    g.mouse.move(600, 400); g.mouse.move(640, 420); same_as_fresh('after hovering')
    g.click('#bot'); same_as_fresh('turned over'); g.click('#top')
    g.evaluate("document.getElementById('scr').click()"); g.evaluate("document.getElementById('scr').click()"); same_as_fresh('Silkscreen off and on')
    g.evaluate("document.getElementById('exp').click()"); same_as_fresh('Exposed metal off'); g.evaluate("document.getElementById('exp').click()")
    g.evaluate(SLIDE, ['opp', 40]); same_as_fresh('Parts opacity at 40%'); g.evaluate(SLIDE, ['opp', 100])
    g.click('#mbtn'); g.select_option('#theme', 'light'); g.click('#mbtn'); same_as_fresh('in another theme')
    g.set_viewport_size({'width': 1100, 'height': 700}); same_as_fresh('after a resize'); g.set_viewport_size({'width': 1400, 'height': 860})
    g.evaluate("id => window.__abv.load(id)", 'rea3000'); same_as_fresh('on another board')
    g.click('#mbtn'); g.select_option('#theme', 'dark'); g.click('#mbtn'); g.evaluate("id => window.__abv.load(id)", 'a4000'); g.wait_for_timeout(300)
    # the easing is checked on the lighter board: a frame over 200 ms ends it in one, and CI draws its canvas without a GPU
    # recorded from before the notch: started after it, a slow machine had finished the zoom before the first frame was noted.
    # Up to three notches, as one frame over 200 ms is enough to end one at once; every one must reach the full step
    REC = "() => { const k = window.__ks = [], f = () => { k.push(window.__abv.view().k); k.length < 60 && requestAnimationFrame(f) }; f() }"
    steps, full = 0, True
    for _ in range(3):
        g.evaluate('window.__abv.fit()'); g.wait_for_timeout(300)
        g.mouse.move(500, 400); k0 = g.evaluate('window.__abv.view().k'); g.evaluate(REC); g.mouse.wheel(0, 100)
        g.wait_for_function('window.__ks.length >= 60', timeout=30000); ks = g.evaluate('window.__ks')
        steps = len({round(k, 9) for k in ks} - {round(k0, 9)}); full = full and abs(ks[-1] / k0 - 2.718281828 ** -0.16) < 1e-6
        if steps >= 2: break
    check(f'one wheel notch zooms in steps ({steps} frames, timed) to the full step', steps >= 2 and full)
    v0 = g.evaluate('(({k, ox, oy}) => ({k, ox, oy}))(window.__abv.view())')
    for _ in range(5): g.mouse.wheel(10, 6)
    g.wait_for_timeout(300); v1 = g.evaluate('(({k, ox, oy}) => ({k, ox, oy}))(window.__abv.view())')
    check(f'2D: a two-finger swipe moves the board and does not zoom ({v0} -> {v1})', v1['k'] == v0['k'] and abs(v1['ox'] - (v0['ox'] - 50)) < 0.5 and abs(v1['oy'] - (v0['oy'] - 30)) < 0.5)
    g.keyboard.down('Control'); g.mouse.wheel(0, -10); g.keyboard.up('Control'); g.wait_for_timeout(300)
    check('2D: a pinch still zooms', g.evaluate('window.__abv.view().k') > v1['k'])
    g.wait_for_timeout(300); k1 = g.evaluate('window.__abv.view().k')
    for _ in range(3): g.mouse.wheel(0, 13); g.wait_for_timeout(400)
    check(f'2D: a mouse wheel turned slowly (lone 13 px notches) zooms out ({k1} -> {g.evaluate("window.__abv.view().k")})', g.evaluate('window.__abv.view().k') < k1 * 0.97)

    # ---- copper layer switches (21 December 2026, a tester: multi-layer boards get cluttered, most of all in 3D with Layers apart)
    # Owner: no regressions. With every switch on the board is drawn exactly as before; off and on again gives back the same pixels.
    cg = open_page(b, '#board=a4000'); cg.wait_for_timeout(500)
    CSNAP = "n => { const c = document.getElementById('c'), o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d', { willReadFrequently: true }); x.drawImage(c, 0, 0); (window.__snaps ??= {})[n] = x.getImageData(0, 0, o.width, o.height).data }"
    CDIFF = "([p, q]) => { const a = window.__snaps[p], b = window.__snaps[q]; if (a.length !== b.length) return -1; let n = 0; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) n++; return n }"
    cg.click('#laybtn')
    cu = cg.evaluate("[...document.querySelectorAll('#cul input')].map(i => [i.id, i.checked, i.parentElement.textContent])")
    check(f'copper layers: one switch per copper layer of the A4000, top to bottom, all on ({cu})', [c[0] for c in cu] == ['cu0', 'cu2', 'cu3', 'cu1'] and all(c[1] for c in cu) and [c[2] for c in cu] == ['Top', 'Inner 1', 'Inner 2', 'Bottom'])
    # a six-layer board: inner 4 (signals) has its own switch and is drawn; a layer left out would read as 'no connection'
    sg = open_page(b, '#board=blizzard-1260&signal=VCPU')   # inner 3 holds only supply planes: 2D draws them for a followed signal
    sg.wait_for_timeout(500); sg.click('#laybtn')
    su = sg.evaluate("[...document.querySelectorAll('#cul input')].map(i => [i.id, i.checked, i.parentElement.textContent])")
    check(f'six layers: a switch for each, top to bottom, all on ({su})', [c[0] for c in su] == ['cu0', 'cu2', 'cu3', 'cu4', 'cu5', 'cu1'] and all(c[1] for c in su) and [c[2] for c in su][1:5] == ['Inner 1', 'Inner 2', 'Inner 3', 'Inner 4'])
    sg.check('#inn')
    for cid in ('cu4', 'cu5'):
        sg.wait_for_timeout(500); sg.evaluate(CSNAP, 'on'); sg.uncheck('#' + cid); sg.wait_for_timeout(500); sg.evaluate(CSNAP, 'off'); sg.check('#' + cid); sg.wait_for_timeout(500); sg.evaluate(CSNAP, 'back')
        gone, back = sg.evaluate(CDIFF, ['on', 'off']), sg.evaluate(CDIFF, ['on', 'back'])
        check(f'six layers: {cid} off changes the drawing ({gone}) and on again restores it ({back})', gone > 0 and back == 0)
    sg.close()
    # zoomed in on a long top track away from parts and vias, so its copper fills the middle of the screen
    tt = cg.evaluate("""() => { const a = window.__abv, m = a.model(), d = m.data, P = m.parts.map(p => p.bb), M = 300
      const free = (x, y) => !P.some(b => x > b[0] - M && x < b[2] + M && y > b[1] - M && y < b[3] + M) && !d.vias.some(v => Math.hypot(v[0] - x, v[1] - y) < 200)
      for (const t of d.tracks) { if (t[0] < 0) continue; const s = t[1]
        for (let i = 0; i < s.length; i += 5) { const x = (s[i] + s[i + 2]) / 2, y = (s[i + 1] + s[i + 3]) / 2
          if (Math.hypot(s[i + 2] - s[i], s[i + 3] - s[i + 1]) > 800 && s[i + 4] >= 25 && free(x, y)) return [x, y, t[0]] } } return null }""")
    cg.evaluate("([x, y]) => { const v = window.__abv.view(); v.k = 0.5; v.ox = v.W / 2 - x * v.k * v.sx; v.oy = v.H / 2 - y * v.k; window.__abv.redraw() }", tt); cg.wait_for_timeout(400)
    mid = "() => { const v = window.__abv.view(); return window.__abv.hitTrack(v.W / 2, v.H / 2) }"
    cg.evaluate(CSNAP, 'base'); n0 = cg.evaluate(mid)
    # the way it was drawn before the switches existed: no copper list at all
    cg.evaluate("() => { const l = window.__abv.layers(); window.__cu = l.copper; l.copper = undefined; window.__abv.redraw() }"); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'old')
    cg.evaluate("() => { window.__abv.layers().copper = window.__cu; window.__abv.redraw() }"); cg.wait_for_timeout(400)
    check(f'copper layers: with every switch on, 2D is drawn exactly as before the switches ({cg.evaluate(CDIFF, ["base", "old"])} bytes differ)', cg.evaluate(CDIFF, ['base', 'old']) == 0)
    smd = cg.evaluate("() => { for (const o of window.__abv.model().parts) for (const d of o.pads) if (d.L === 0 && d.net >= 0 && d.w > 100 && d.h > 100) return [o.ref, d.n, d.x, d.y] }")
    pad_at = "([x, y]) => { const a = window.__abv, v = a.view(), [X, Y] = a.toScreen(x, y); const h = a.hitPad(X, Y); return h ? h.part.ref + '.' + h.n : null }"
    p_on = cg.evaluate(pad_at, smd[2:])
    cg.uncheck('#cu0'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'top-off')
    d_off, n_off, p_off = cg.evaluate(CDIFF, ['base', 'top-off']), cg.evaluate(mid), cg.evaluate(pad_at, smd[2:])
    check(f'copper layers: Top off takes the top copper away ({d_off} bytes change; the track in the middle, net {n0}, is no longer followed: {n_off})', d_off > 10000 and n0 == tt[2] and n_off == -1)
    check(f'copper layers: a top pad cannot be clicked with Top off ({smd[0]}.{smd[1]}: {p_on} -> {p_off})', p_on == f'{smd[0]}.{smd[1]}' and p_off is None)
    cg.check('#cu0'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'top-back')
    check(f'copper layers: Top on again gives back the same pixels ({cg.evaluate(CDIFF, ["base", "top-back"])} bytes differ) and the same clicks', cg.evaluate(CDIFF, ['base', 'top-back']) == 0 and cg.evaluate(mid) == n0 and cg.evaluate(pad_at, smd[2:]) == p_on)
    # a followed signal keeps to the switches too (owner, 22 December 2026: "2d should match" the 3D view)
    MIDPX = "n => { const s = window.__snaps[n], c = document.getElementById('c'), i = ((c.height >> 1) * c.width + (c.width >> 1)) * 4; return [...s.slice(i, i + 3)] }"
    cg.keyboard.press('Escape'); bx = cg.locator('#c').bounding_box(); vw = cg.evaluate('(() => { const v = window.__abv.view(); return [v.W / 2, v.H / 2] })()')
    cg.mouse.click(bx['x'] + vw[0], bx['y'] + vw[1]); cg.mouse.move(bx['x'] + 5, bx['y'] + 5); cg.wait_for_timeout(500)
    cg.evaluate("([x, y]) => { const v = window.__abv.view(); v.k = 0.5; v.ox = v.W / 2 - x * v.k * v.sx; v.oy = v.H / 2 - y * v.k; window.__abv.redraw() }", tt); cg.wait_for_timeout(500)
    cg.evaluate(CSNAP, 'sig'); cg.click('#laybtn'); cg.uncheck('#cu0'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'sig-off')
    cg.check('#cu0'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'sig-back'); m_on, m_off = cg.evaluate(MIDPX, 'sig'), cg.evaluate(MIDPX, 'sig-off')
    check(f'copper layers: a followed signal on the top copper is hidden with Top off ({cg.evaluate(MIDPX, "base")} plain, {m_on} followed, {m_off} off) and comes back exactly',
          m_on != cg.evaluate(MIDPX, 'base') and m_off != m_on and cg.evaluate(CDIFF, ['sig', 'sig-back']) == 0)
    cg.keyboard.press('Escape'); cg.evaluate("document.getElementById('clr').click()"); cg.wait_for_timeout(300)
    check('copper layers: no signal is followed any more, so the 3D faces below show the copper alone', 'signal=' not in cg.evaluate('location.hash')); cg.click('#laybtn')
    cg.evaluate('window.__abv.fit()'); cg.check('#inn'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'inner')
    cg.uncheck('#cu2'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'inner-off'); d_in = cg.evaluate(CDIFF, ['inner', 'inner-off'])
    cg.check('#cu2'); cg.wait_for_timeout(400); cg.evaluate(CSNAP, 'inner-back')
    check(f'copper layers: with Inner tracks on, Inner 1 off hides inner layer 1 ({d_in} bytes change) and on again gives it back exactly ({cg.evaluate(CDIFF, ["inner", "inner-back"])})', d_in > 10000 and cg.evaluate(CDIFF, ['inner', 'inner-back']) == 0)
    cg.uncheck('#inn'); cg.keyboard.press('Escape')
    # 3D: the faces, then the stack-up with Layers apart
    cg.click('#v3d'); d3_ready(cg); cg.click('#laybtn')
    # the faces' pictures are compared byte for byte (hashes); the screen only for a change, as software WebGL on CI can differ frame to frame
    k0, p0, s0 = cg.evaluate('window.__abv.d3().faceKey'), cg.evaluate('window.__abv.d3pictures()'), cg.locator('#c3').screenshot()
    cg.uncheck('#cu0'); cg.wait_for_timeout(700); p1, s1 = cg.evaluate('window.__abv.d3pictures()'), cg.locator('#c3').screenshot()
    cg.check('#cu0'); cg.wait_for_timeout(700); p2 = cg.evaluate('window.__abv.d3pictures()')
    check(f'copper layers: in 3D, Top off redraws the top face only ({p0["faces"]} -> {p1["faces"]}), and on again draws it exactly as before ({p2["faces"]})',
          s1 != s0 and p1['faces'][0] != p0['faces'][0] and p1['faces'][1:] == p0['faces'][1:] and p2 == p0 and cg.evaluate('window.__abv.d3().faceKey') == k0)
    cg.keyboard.press('Escape'); lay(cg, '#t3apart', 'fill', '100'); cg.wait_for_timeout(700); cg.click('#laybtn')
    a0, sh0, q0 = cg.locator('#c3').screenshot(), cg.evaluate('window.__abv.d3().sheets'), cg.evaluate('window.__abv.d3pictures()')
    cg.uncheck('#cu2'); cg.wait_for_timeout(700); a1, sh1, q1 = cg.locator('#c3').screenshot(), cg.evaluate('window.__abv.d3().sheets'), cg.evaluate('window.__abv.d3pictures()')
    cg.check('#cu2'); cg.wait_for_timeout(700); sh2, q2 = cg.evaluate('window.__abv.d3().sheets'), cg.evaluate('window.__abv.d3pictures()')
    hid = [x[0] for x in q1['sheets'] if not x[1]]
    check(f'copper layers: with Layers apart, Inner 1 off hides its sheet ({sh0} -> {sh1}; hidden {hid}, the rest unmoved and unchanged) and on again shows exactly the same sheets ({sh2})',
          sh0 == [0, 2, 3, 1] and sh1 == [0, 3, 1] and a1 != a0 and hid == [2] and [x[2:] for x in q1['sheets']] == [x[2:] for x in q0['sheets']] and sh2 == sh0 and q2 == q0)
    cg.uncheck('#cu3'); cg.wait_for_timeout(500)
    check('copper layers: the inner layer missing from the data has a switch too, and hides its empty sheet', cg.evaluate('window.__abv.d3().sheets') == [0, 2, 1])
    cg.check('#cu3'); cg.keyboard.press('Escape'); lay(cg, '#t3apart', 'fill', '0'); cg.wait_for_timeout(500)
    # 3D clicks: a pin of the open part, on the top, is not chosen through a hidden top layer (parts hidden, looking straight down)
    tp = cg.evaluate("""() => { const m = window.__abv.model(), V = m.data.vias
      for (const o of m.parts) if (o.side === 0 && !o.th && o.pads.length >= 14) for (const d of o.pads)
        if (d.L === 0 && d.net >= 0 && Math.min(d.w, d.h) >= 50 && !V.some(v => Math.hypot(v[0] - d.x, v[1] - d.y) < 400)) return [o.ref, d.n] }""")
    cg.evaluate(f"location.hash = '#board=a4000&part={tp[0]}&view=3d'"); d3_ready(cg)
    lay(cg, '#t3parts', 'uncheck'); lay(cg, '#t3flat'); cg.wait_for_timeout(800)
    q = cg.evaluate(f"window.__abv.d3pad('{tp[0]}', '{tp[1]}')")
    cg.click('#laybtn'); cg.uncheck('#cu0'); cg.keyboard.press('Escape'); cg.wait_for_timeout(500)
    click3(cg, q); off3 = cg.evaluate('location.hash')
    cg.click('#laybtn'); cg.check('#cu0'); cg.keyboard.press('Escape'); cg.wait_for_timeout(500)
    click3(cg, q); on3 = cg.evaluate('location.hash')
    check(f'copper layers: in 3D a top pin is not picked with Top off, and is with it on ({tp[0]} pin {tp[1]}: {off3} / {on3})', f'pin={tp[1]}' not in off3 and f'pin={tp[1]}' in on3)
    lay(cg, '#t3parts', 'check')
    cg.close()
    ph = open_page(b, '#board=a4000', size=(390, 844), is_mobile=True, has_touch=True)
    ph.click('#menub'); ph.wait_for_timeout(200); ph.locator('#cu1').scroll_into_view_if_needed(); cb = ph.locator('#cul').bounding_box()
    check(f'phone: the copper layer switches are in the menu and fit the screen ({cb})', ph.is_visible('#cu1') and cb['x'] >= 0 and cb['x'] + cb['width'] <= 390)
    ph.close()

    # ---- view options (19 December 2026): ground and unconnected pins
    KEEP0 = "n => { const c = document.getElementById('c'), o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d', { willReadFrequently: true }); x.drawImage(c, 0, 0); (window.__snaps ??= {})[n] = x.getImageData(0, 0, o.width, o.height).data }"
    DIFF0 = "([p, q]) => { const a = window.__snaps[p], b = window.__snaps[q]; if (a.length !== b.length) return -1; let n = 0; for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) n++; return n }"
    g = open_page(b, '#board=a2000'); g.wait_for_timeout(300)
    gk = g.evaluate("""() => { const m = window.__abv.model(), d = m.data, gnd = [], nc = [], unk = []
      for (const o of m.parts) for (const q of o.pads) (q.net < 0 ? unk : /^GND/.test(d.nets[q.net]) ? gnd : m.nets[q.net].pins.length === 1 ? nc : []).push(o.ref + '.' + q.n)
      return [gnd.length, nc.length, unk.length] }""")
    g.click('#laybtn'); g.check('#mrk'); g.wait_for_timeout(200)
    leg = g.inner_text('#mlegend')
    check(f'Ground and unconnected pins: the legend counts this board\'s pins ({leg!r}, data {gk})', f'Ground: {gk[0]} pins' in leg and f'Unconnected: {gk[1]} pins' in leg and f'{gk[2]} pins with no known connection are not marked' in leg)
    px = g.evaluate("""([ref, pin]) => { const a = window.__abv, m = a.model(), o = m.parts.find(x => x.ref === ref), q = o.pads.find(x => x.n === pin), v = a.view()
      v.k = 1.2; v.ox = v.W / 2 - q.x * v.k * v.sx; v.oy = v.H / 2 - q.y * v.k; a.redraw()
      return new Promise(r => requestAnimationFrame(() => { const c = document.getElementById('c'), d = devicePixelRatio || 1, x = c.getContext('2d').getImageData(Math.round(c.width / 2), Math.round(c.height / 2), 1, 1).data; r([x[0], x[1], x[2]]) })) }""",
        g.evaluate("() => { const m = window.__abv.model(); for (const o of m.parts) for (const q of o.pads) if (q.net >= 0 && m.data.nets[q.net] === 'GND' && (q.L === 2 || q.L === 0) && q.w > 100 && q.h > 100) return [o.ref, q.n] }"))
    check(f'a ground pin is drawn in the ground colour ({px})', abs(px[0] - 0x22) < 30 and abs(px[1] - 0xa3) < 30 and abs(px[2] - 0x5a) < 30)
    hp = g.evaluate("() => { const v = window.__abv.view(), h = window.__abv.hitPad(v.W / 2, v.H / 2); return h && window.__abv.model().data.nets[h.net] }")
    check(f'marks change no hit-testing: the pin under the centre is still on GND ({hp})', hp == 'GND')
    g.uncheck('#mrk'); g.wait_for_timeout(200)
    check('switching it off hides the legend', g.evaluate("document.getElementById('mlegend').hidden"))
    g.evaluate("id => window.__abv.load(id)", 'recd32'); g.check('#mrk'); g.wait_for_timeout(200)
    check('on a copper-only board nothing is called unconnected', 'Unconnected: not marked' in g.inner_text('#mlegend'))
    g.close()

    # opacity sliders: drawn lighter, remembered, and hit-testing unchanged
    g = open_page(b, '#board=a4000'); g.wait_for_timeout(400)
    g.evaluate(KEEP0, 'full'); g.evaluate(SLIDE, ['opt', 0]); g.wait_for_timeout(300); g.evaluate(KEEP0, 'notr')
    nd = g.evaluate(DIFF0, ['full', 'notr'])
    check(f'Traces opacity at 0 changes the drawing ({nd} bytes differ)', nd > 10000)
    g.evaluate(SLIDE, ['opn', 0]); g.evaluate(SLIDE, ['opp', 0]); g.wait_for_timeout(200)
    hit = g.evaluate("""() => { const a = window.__abv, m = a.model(), v = a.view(), o = m.parts.find(x => x.pads.some(q => q.net >= 0 && q.L !== 1)), q = o.pads.find(q => q.net >= 0 && q.L !== 1)
      v.k = .6; v.ox = v.W / 2 - q.x * v.k * v.sx; v.oy = v.H / 2 - q.y * v.k; a.redraw(); const h = a.hitPad(v.W / 2, v.H / 2); return h && h.net === q.net }""")
    check('with traces, parts and pins at 0 a pin is still found under the pointer', hit)
    g.evaluate(SLIDE, ['opt', 35]); g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
    vals = g.evaluate("['opt', 'opp', 'opn'].map(i => document.getElementById(i).value)")
    check(f'the opacity sliders are remembered after a reload ({vals})', vals == ['35', '0', '0'])
    g.click("#v3d"); g.wait_for_function("(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()", timeout=30000)
    g.evaluate(SLIDE, ['opp', 50]); g.wait_for_timeout(300)
    check(f'3D: the Parts slider makes the part bodies see-through ({g.evaluate("window.__abv.d3().partsOpacity")})', g.evaluate("window.__abv.d3().partsOpacity") == [0.5])
    for i in ['opt', 'opp', 'opn']: g.evaluate(SLIDE, [i, 100])
    g.close()

    # dark sheet in the schematic pane (site only): the sheet inverted, the highlights over it in their own colours, remembered
    if not URL.startswith('file:'):
        g = open_page(b, '#board=a4000&part=U152'); g.click('#schb')
        g.wait_for_function("() => { const s = window.__abv.sch(); return s.drawn || s.error }", timeout=30000); g.wait_for_timeout(600)
        PIX = """() => { const s = window.__abv.sch(), [k, ox, oy] = s.at, m = s.marks.find(x => x.kind === 'part'), c = document.getElementById('sc'), d = devicePixelRatio || 1, x = c.getContext('2d')
          const at = (X, Y) => Array.from(x.getImageData(Math.round(X * d), Math.round(Y * d), 1, 1).data.slice(0, 3))
          let n = 0, light = 0   // the share of the sheet on screen that is light: paper is most of it
          for (let X = Math.max(ox, 0) + 5; X < Math.min(c.width / d, ox + 2000 * k) - 5; X += 13) for (let Y = Math.max(oy, 0) + 5; Y < c.height / d - 5; Y += 13) { const p = at(X, Y); n++; if (p[0] + p[1] + p[2] > 600) light++ }
          return { paper: Math.round(100 * light / n), mark: at(m.box[0], m.box[1] + m.box[3] / 2) } }"""
        p0 = g.evaluate(PIX); g.click('#spdark'); g.wait_for_timeout(300); p1 = g.evaluate(PIX)
        check(f'Dark sheet: the paper turns dark ({p0["paper"]}% of the sheet light -> {p1["paper"]}%)', p0['paper'] > 60 and p1['paper'] < 10)
        check(f'Dark sheet: a highlight keeps its colour ({p0["mark"]} -> {p1["mark"]})', max(abs(a - c) for a, c in zip(p0['mark'], p1['mark'])) < 40)
        check('Dark sheet is shown as pressed', g.get_attribute('#spdark', 'aria-pressed') == 'true')
        g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(300)
        check('Dark sheet is remembered after a reload', g.evaluate("window.__abv.sch().dark") and g.get_attribute('#spdark', 'aria-pressed') == 'true')
        g.close()

    # Copy picture (More): the view as drawn, highlights included, on the clipboard; saved as a file where there is none
    g = open_page(b, '#board=a4000&part=U152&signal=_KBRST'); g.wait_for_timeout(4000)   # the part's flash is over
    STUB = "() => { window.__clip = null; navigator.clipboard.write = async items => { window.__clip = await items[0].getType('image/png') } }"
    SAME = """async id => { const b = window.__clip; if (!b) return 'nothing copied'; const im = await createImageBitmap(b), c = document.getElementById(id)
      if (im.width !== c.width || im.height !== c.height) return `size ${im.width}x${im.height}, canvas ${c.width}x${c.height}`
      const o = document.createElement('canvas'); o.width = c.width; o.height = c.height; const x = o.getContext('2d', { willReadFrequently: true }); x.drawImage(im, 0, 0); const a = x.getImageData(0, 0, o.width, o.height).data
      if (id === 'c3') { const s = new Set(); for (let i = 0; i < a.length; i += 4000) s.add(a[i] + ',' + a[i + 1] + ',' + a[i + 2]); return s.size > 20 ? 0 : 'one colour' }
      x.clearRect(0, 0, o.width, o.height); x.drawImage(c, 0, 0); const q = x.getImageData(0, 0, o.width, o.height).data; let n = 0; for (let i = 0; i < a.length; i++) if (a[i] !== q[i]) n++; return n }"""
    g.evaluate(STUB); g.click('#mbtn'); g.click('#copyimg'); g.wait_for_function('window.__clip', timeout=10000)
    r2 = g.evaluate(SAME, 'c')
    check(f'Copy picture: the clipboard gets the 2D view exactly as drawn, highlights included ({r2})', r2 == 0)
    check(f'Copy picture says it copied ({g.inner_text("#toast")})', g.inner_text('#toast') == 'Picture copied.')
    g.evaluate("() => Object.defineProperty(navigator, 'clipboard', { value: undefined, configurable: true })")
    with g.expect_download() as dl:
        g.click('#mbtn'); g.click('#copyimg')
    check(f'without a clipboard the picture is saved, named after the board and part ({dl.value.suggested_filename})', dl.value.suggested_filename == 'a4000-U152.png')
    g.evaluate("() => { delete navigator.clipboard }")
    g.click('#v3d'); g.wait_for_function("(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()", timeout=30000); g.wait_for_timeout(700)
    g.evaluate(STUB); g.click('#mbtn'); g.click('#copyimg'); g.wait_for_function('window.__clip', timeout=10000)
    r3 = g.evaluate(SAME, 'c3')
    check(f'Copy picture in 3D copies the 3D view ({r3})', r3 == 0)
    g.close()

    # ---- projects: one per physical board, saved and opened as one .abv file (Stefan, 17 and 19 December 2026)
    g = open_page(b, '#board=a4000')
    g.evaluate("() => window.__abv.notes().save({ id: 'old', at: { kind: 'part', part: 'U152' }, text: 'note from before projects', t: Date.now() })")
    pj = g.evaluate('window.__abv.project()')
    check(f'a board opens in its default project, named after the board ({pj})', pj and pj['scope'] == '' and pj['board'] == 'a4000' and g.is_visible('#projb'))
    g.click('#projb'); check('the project menu drops down from the top bar', g.is_visible('#projp') and g.is_visible('#proj'))
    g.click('#pnew'); g.fill('#pname', "Peter's A4000"); g.click('#pok'); g.wait_for_timeout(200)
    pj2 = g.evaluate('window.__abv.project()')
    check('New project makes a project of the same board and works in it', pj2['name'] == "Peter's A4000" and pj2['board'] == 'a4000' and pj2['id'] != pj['id'] and g.inner_text('#projn') == "Peter's A4000")
    check('a new project starts with no notes', len(g.evaluate('window.__abv.notes().all()')) == 0 and g.inner_text('#ncount') == '0')
    g.evaluate("() => window.__abv.notes().save({ id: 'p1', at: { kind: 'part', part: 'U152' }, text: 'Peter: no video', t: Date.now() })")
    g.fill('#s', '_KBRST'); g.click('#out .r >> nth=0'); g.wait_for_timeout(100)
    g.evaluate("() => { const a = window.__abv, v = a.view(); v.k = 0.3; const q = a.model().parts.find(p => p.ref === 'U152'); v.ox = v.W / 2 - (q.bb[0] + q.bb[2]) / 2 * v.k; v.oy = v.H / 2 - (q.bb[1] + q.bb[3]) / 2 * v.k; a.redraw() }")
    g.wait_for_timeout(700)
    mid = lambda: g.evaluate("() => { const v = window.__abv.view(); return [v.k].concat(v.toBoard(v.W / 2, v.H / 2).map(Math.round)) }")
    here = mid()
    g.click('#projb'); g.select_option('#proj', pj['id']); g.wait_for_function(f"window.__abv.project() && window.__abv.project().id === '{pj['id']}' && window.__abv.model()", timeout=30000); g.wait_for_timeout(300)
    check('switching back shows that project\'s own notes only', [n['text'] for n in g.evaluate('window.__abv.notes().all()')] == ['note from before projects'])
    check('the other project\'s followed signal is not shown here', g.locator('#out .pill').count() == 0)
    g.click('#projb'); g.select_option('#proj', pj2['id']); g.wait_for_function(f"window.__abv.project().id === '{pj2['id']}'", timeout=30000); g.wait_for_timeout(300)
    back = mid()
    check('choosing a project gives back its notes', [n['text'] for n in g.evaluate('window.__abv.notes().all()')] == ['Peter: no video'])
    check('and its followed signal', '_KBRST' in g.inner_text('#out .pills'))
    check(f'and where it was on the board ({here} -> {back})', abs(back[0] - here[0]) < 1e-6 and abs(back[1] - here[1]) <= 2 and abs(back[2] - here[2]) <= 2)
    check('projects never go into the link', 'proj' not in g.evaluate('location.hash').lower() and 'peter' not in g.evaluate('location.hash').lower())
    g.reload(); g.wait_for_function('window.__abv && window.__abv.ready'); g.wait_for_timeout(200)
    check('after a reload the board opens in the project last used on it', g.evaluate('window.__abv.project().id') == pj2['id'] and len(g.evaluate('window.__abv.projects()')) == 2)
    g.click('#projb')
    with g.expect_download(timeout=5000) as dl: g.click('#psave')
    pf = R + '/build/shots/project.abv'; dl.value.save_as(pf)
    saved = json.load(open(pf))
    check(f'Save project gives one .abv file named after the project ({dl.value.suggested_filename})', dl.value.suggested_filename == 'Peters-A4000.abv')
    check('the file holds the format, the board, the notes, the followed signals and the view', saved.get('format') == 'amiga-board-view-project' and saved.get('board') == 'a4000'
          and saved['version'] == 2 and saved['notes']['overlays'][0]['notes'][0]['text'] == 'Peter: no video' and saved['followed']['signals'] == ['_KBRST'] and saved['view']['dim'] == '2d')
    g.set_input_files('#pfile', pf); g.wait_for_function("window.__abv.projects().length === 3", timeout=30000); g.wait_for_timeout(300)
    pj3 = g.evaluate('window.__abv.project()')
    check(f'Open project opens it as a new project with " (2)", never over the old one ({pj3["name"]})', pj3['name'] == "Peter's A4000 (2)" and pj3['id'] != pj2['id'])
    check('the opened project has the saved notes and signal', [n['text'] for n in g.evaluate('window.__abv.notes().all()')] == ['Peter: no video'] and '_KBRST' in g.inner_text('#out .pills'))
    check('opening says what came in', 'Opened "Peter\'s A4000 (2)"' in g.inner_text('#toast'))
    DROP = """async ([text, name]) => { const dt = new DataTransfer(); dt.items.add(new File([text], name)); const o = { dataTransfer: dt, bubbles: true, cancelable: true }
      document.getElementById('c').dispatchEvent(new DragEvent('dragover', o)); document.getElementById('c').dispatchEvent(new DragEvent('drop', o)) }"""
    g.evaluate(DROP, [open(pf).read(), 'Peters-A4000.abv']); g.wait_for_function("window.__abv.projects().length === 4", timeout=30000); g.wait_for_timeout(300)
    check('dropping the file on the page opens it too, as " (3)"', g.evaluate('window.__abv.project().name') == "Peter's A4000 (3)")
    g.evaluate(DROP, ['{this is not json', 'broken.abv']); g.wait_for_timeout(300)
    check('a bad file is refused with a clear message and nothing changes', 'not an Amiga Board View project' in g.inner_text('#toast') and len(g.evaluate('window.__abv.projects()')) == 4)
    other = dict(saved, board='a9000'); g.evaluate(DROP, [json.dumps(other), 'other.abv']); g.wait_for_timeout(300)
    check('a project for a board we do not have is refused, by name', 'board a9000' in g.inner_text('#toast') and len(g.evaluate('window.__abv.projects()')) == 4)
    odd = dict(saved, name='<img src=x onerror="window.__xss=1">', repairLog=[{'what': 'kept for later'}])
    odd['notes']['overlays'][0]['notes'].append({'id': 'gone', 'at': {'kind': 'pin', 'part': 'U9999', 'pin': '1'}, 'text': 'on a part this board lacks', 't': 1})
    g.evaluate(DROP, [json.dumps(odd), 'odd.abv']); g.wait_for_function("window.__abv.projects().length === 5", timeout=30000); g.wait_for_timeout(300)
    check('a name from a file is shown as text, never run', g.evaluate('window.__xss') is None and g.inner_text('#projn').startswith('<img'))
    check('a note on a part not on this board is kept and marked', 'not on this board' in g.inner_text('#toast') and any(n['text'] == 'on a part this board lacks' for n in g.evaluate('window.__abv.notes().all()')))
    g.click('#nbtn'); check('the Notes list marks it "not on this board"', 'not on this board' in g.inner_text('#notes'))
    g.click('#projb')
    with g.expect_download(timeout=5000) as dl: g.click('#psave')
    check('unknown parts of a file are kept when it is saved again', json.loads(open(dl.value.path()).read()).get('repairLog') == [{'what': 'kept for later'}])
    g.click('#projb'); n0 = len(g.evaluate('window.__abv.projects()')); g.click('#pdel')
    check('Delete asks first', g.is_visible('#pask') and 'Delete "' in g.inner_text('#pask'))
    g.click('#pask button:has-text("Keep")'); check('Keep keeps it', len(g.evaluate('window.__abv.projects()')) == n0)
    g.click('#pdel'); g.click('#pask button:has-text("Delete")'); g.wait_for_timeout(200)
    check('Delete removes the project and opens another of the same board', len(g.evaluate('window.__abv.projects()')) == n0 - 1 and g.evaluate('window.__abv.project().board') == 'a4000')
    # expected voltages: the audio op amp's reference on the A2000, its own two resistors between Paula's supply and ground
    v = open_page(b, '#board=a2000&signal=' + urllib.parse.quote('/paula/Vref')); v.wait_for_function("window.__abv.model() && document.querySelector('#out .volts')", timeout=30000)
    vt = v.inner_text('#out .volts'); check(f'a signal says the voltage to expect and why ({vt})', vt.startswith('Expected: 2.5 V') and 'R209' in vt and 'R210' in vt)
    pt = v.evaluate("(() => { const a = window.__abv, d = a.model().parts.find(p => p.ref === 'U204').pads.find(q => q.n === '10'), c = document.getElementById('c').getBoundingClientRect(), s = a.toScreen(d.x, d.y); return [s[0] + c.x, s[1] + c.y] })()")
    v.mouse.move(*pt); v.wait_for_timeout(300); check('hovering a pin says it too', 'Expected: 2.5 V' in v.inner_text('#tip'))
    v.close(); v = open_page(b, '#board=a1200-r1d1&signal=AUDOUT'); v.wait_for_function("window.__abv.model() && document.querySelector('#out .sigh')", timeout=30000)
    check('a signal whose source is in doubt says none', v.query_selector('#out .volts') is None); v.close()
    g.select_option('#b', 'a2000'); g.wait_for_timeout(500)
    check('another board opens in its own default project', g.evaluate('window.__abv.project()')['board'] == 'a2000' and g.evaluate('window.__abv.project()')['scope'] == '')
    g.click('#projb'); g.select_option('#proj', pj2['id']); g.wait_for_function("window.__abv.model() && window.__abv.model().data.id === 'a4000' && window.__abv.project().id === '" + pj2['id'] + "'", timeout=30000)
    check('choosing a project of another board opens that board', g.evaluate('window.__abv.project().name') == "Peter's A4000" and g.input_value('#b') == 'a4000')
    g.close()
    g = open_page(b, '', size=(390, 800), is_mobile=True, has_touch=True)
    g.evaluate(DROP, [open(pf).read(), 'Peters-A4000.abv']); g.wait_for_function("window.__abv.projects().length === 1 && window.__abv.model()", timeout=30000); g.wait_for_timeout(300)
    check('an .abv dropped on the start page opens its board, under its own name', g.evaluate('window.__abv.project().name') == "Peter's A4000" and not g.evaluate('window.__abv.home()'))
    bx = g.locator('#projb').bounding_box(); g.click('#projb'); pb = g.locator('#projp').bounding_box()
    check(f'on a phone the project button sits in the bar and its menu fits the screen ({bx}, {pb})', bx and bx['y'] < 90 and pb and pb['x'] >= 0 and pb['x'] + pb['width'] <= 390)
    g.close()

    # ---- common jobs in the Repair start panel (24 December 2026; docs/superpowers/specs/2026-12-24-common-jobs-design.md)
    g = open_page(b, '#board=a2000'); g.wait_for_function('window.__abv.model()', timeout=30000)
    if not g.is_visible('#out'): g.click('#pbtn'); g.wait_for_timeout(250)
    check('the start panel lists the common jobs under the guide', g.is_visible('#out .jobs') and g.evaluate("(() => { const o = document.getElementById('out'), j = o.querySelector('.jobs'), p = o.querySelector('p.m'); return !!p && !!(p.compareDocumentPosition(j) & 4) })()"))
    bt = g.locator('#out .jobs .jbeta')
    check(f'the Common jobs heading carries a Beta pill, with what it means ({bt.inner_text()!r}, {bt.get_attribute("title")!r})', bt.inner_text() == 'Beta' and 'badge' in bt.get_attribute('class') and bt.get_attribute('title') == "Beta: we're still adding to this" and bt.get_attribute('aria-label') == bt.get_attribute('title'))
    check('the A2000 has all five jobs, under Symptoms and Preservation', [x.get_attribute('data-job') for x in g.locator('#out .jobr').all()] == ['black', 'green', 'red', 'recap', 'battery']
          and [h.text_content() for h in g.locator('#out .jobs h3').all()] == ['Symptoms', 'Preservation'])
    g.screenshot(path=f'{R}/build/shots/jobs-start.png')
    def job_open(j):
        g.click(f'#out .jobr[data-job="{j}"]'); g.wait_for_timeout(400); return g.evaluate('window.__abv.job()')
    jr = job_open('red')
    check(f'Red screen marks the Kickstart ROM, draws its signals, hides the other parts ({jr and jr["parts"]}, {jr and len(jr["nets"])} signals)', jr and jr['parts'] == ['U500'] and len(jr['nets']) == 35 and 'GND' not in jr['nets'] and jr['view'] == 1
          and g.evaluate('window.__abv.shared()') == ['U500'])
    hrefs = [a.get_attribute('href') for a in g.locator('#out .jsrc a').all()]
    check(f'its sentence links its sources, never quotes them ({hrefs})', hrefs == ['https://erikarn.github.io/amiga/docs/Amiga_500-2000_Troubleshooter.pdf', 'https://en.wikipedia.org/wiki/Kickstart_(Amiga)#Diagnostic_test'])
    g.screenshot(path=f'{R}/build/shots/jobs-red.png')
    g.keyboard.press('Escape'); g.wait_for_timeout(200)
    check('Escape leaves the job: the whole board, and the list again', g.evaluate('window.__abv.job()') is None and g.evaluate('window.__abv.shared()') is None and g.is_visible('#out .jobs'))
    jg = job_open('green'); txt = g.inner_text('#out')
    check(f'Green screen marks the eight chip RAM chips, with the data bits each holds ({jg and jg["parts"]})', jg and jg['parts'] == ['U501', 'U502', 'U503', 'U504', 'U505', 'U506', 'U507', 'U508'] and sorted(jg['nets']) == sorted(f'DRD{i}' for i in range(16)) and 'D0-D3' in txt and 'D12-D15' in txt)
    g.screenshot(path=f'{R}/build/shots/jobs-green.png'); g.click('#out .jobh .btn'); g.wait_for_timeout(200)
    check('Close leaves the job too', g.evaluate('window.__abv.job()') is None)
    jb = job_open('black')
    check(f'Black screen draws the reset signals, each in its own colour, and marks every part on them ({jb and jb["nets"]})', jb and set(jb['nets']) == {'/parallel/_IORST', '_RST', '_BUSRST', '_KBRST'} and 'U100' in jb['parts'] and g.locator('#out .jnet').count() == 4)
    g.screenshot(path=f'{R}/build/shots/jobs-black.png')
    pt = g.evaluate("(() => { const a = window.__abv, d = a.model().parts.find(p => p.ref === 'U100').pads.find(q => q.n === '18'), c = document.getElementById('c').getBoundingClientRect(), s = a.toScreen(d.x, d.y); return [s[0] + c.x, s[1] + c.y] })()")
    g.mouse.click(*pt); g.wait_for_timeout(300)
    check('a click on a pin leaves the job and does what it always does: follows that signal', g.evaluate('window.__abv.job()') is None and g.locator('#out .pill').count() == 1 and g.locator('#out .jobs').count() == 0)
    g.click('#out .pill .px'); g.wait_for_timeout(200)
    check('back in the start state the list shows again', g.is_visible('#out .jobs'))
    jt = job_open('battery')
    check(f'Battery leak marks the battery and the parts near it, closest first, inside a dashed line ({jt and jt["parts"]})', jt and jt['parts'][:2] == ['BT800', 'U100'] and jt['area'])
    g.screenshot(path=f'{R}/build/shots/jobs-battery.png')
    cv = g.locator('#c').bounding_box(); far = next(((x, y) for x in range(4, int(cv['width']), 37) for y in range(4, int(cv['height']), 41) if g.evaluate(f"window.__abv.hitPad({x}, {y}) == null && window.__abv.hitTrack({x}, {y}) < 0")), None)
    if far: g.mouse.click(cv['x'] + far[0], cv['y'] + far[1]); g.wait_for_timeout(300)
    check(f'a click on bare board leaves the job, and hides the list ({far})', far and g.evaluate('window.__abv.job()') is None and g.locator('#out .pill').count() == 0 and g.locator('#out .jobs').count() == 0)
    g.keyboard.press('0'); g.wait_for_timeout(100)
    g.evaluate("window.__abv.rerender()"); g.wait_for_timeout(100)
    check('the list stays hidden after that click until the start state is left and reached again', g.locator('#out .jobs').count() == 0)
    g.fill('#s', 'U5'); g.wait_for_timeout(100); g.fill('#s', ''); g.press('#s', 'Escape'); g.wait_for_timeout(200)
    check('a search and back brings it back', g.is_visible('#out .jobs'))
    g.click('#out .jobr[data-job="recap"]'); g.wait_for_timeout(400); bs = g.evaluate('window.__abv.build()')
    rows = g.locator('#build .bparts.bjobl li')
    check(f'Recap opens Build mode as a tick list of every electrolytic, with value and plus end ({bs["mode"]}, {bs["group"]}, {rows.count()})', bs['mode'] == 'build' and bs['group'] == 'job' and rows.count() == 28
          and '470uF 16/25v, plus: pin 1' in rows.first.text_content() and 'Recap' in g.locator('#build .bjobh').text_content())
    rows.first.locator('input').check(); g.wait_for_timeout(150)
    check('a tick there is kept as a Build tick', g.evaluate('window.__abv.build()')['placed'] == 1)
    g.screenshot(path=f'{R}/build/shots/jobs-recap.png')
    g.keyboard.press('Escape'); g.wait_for_timeout(300)
    check('Escape closes the recap list and goes back to Repair', g.evaluate('window.__abv.build()')['mode'] == 'repair' and g.is_visible('#out .jobs'))
    g.click('#mbld'); g.wait_for_timeout(200)
    check('Build opened by hand shows no recap list', g.locator('#build .bjobh').count() == 0); g.click('#mrep'); g.wait_for_timeout(200)
    g.evaluate("id => window.__abv.load(id)", 'rea4091-r4'); g.wait_for_timeout(400)
    check(f'a SCSI card gets only Recap; the rest are named under Not on this board, with why ({g.evaluate("window.__abv.jobs()")})', [x.get_attribute('data-job') for x in g.locator('#out .jobr').all()] == ['recap']
          and 'Not on this board (4)' in g.inner_text('#out .jobout summary') and g.evaluate("[...document.querySelectorAll('#out .jobout p')].every(p => /not an Amiga main board|no battery/.test(p.textContent))"))
    g.evaluate("id => window.__abv.load(id)", 'a2000'); g.wait_for_timeout(400)
    g.click('#v3d'); g.wait_for_function("(() => { const s = window.__abv.d3(); return s && s.open && s.painted })()", timeout=30000); g.wait_for_timeout(500)
    if not g.is_visible('#out .jobs'): g.click('#pbtn'); g.wait_for_timeout(250)
    j3 = job_open('red'); g.wait_for_timeout(700)
    o3 = g.evaluate('window.__abv.d3().only')
    check(f'in 3D a job hides the other parts as the pair view does (shown: {o3!r})', j3 and j3['view'] == 1 and o3 == 'U500')
    g.screenshot(path=f'{R}/build/shots/jobs-3d.png')
    g.close()
    g = open_page(b, '#board=a500p', size=(390, 844), has_touch=True, is_mobile=True); g.wait_for_function('window.__abv.model()', timeout=30000)
    if not g.is_visible('#out'): g.click('#menub'); g.wait_for_timeout(200); g.click('#pbtn'); g.wait_for_timeout(300)
    if g.is_visible('#oth'): g.click('#menub'); g.wait_for_timeout(200)
    g.locator('#out .jobs').scroll_into_view_if_needed()
    bb = g.locator('#out .jobs').bounding_box()
    check(f'on a phone the list sits in the panel sheet like the guide ({bb})', bb and bb['x'] >= 0 and bb['x'] + bb['width'] <= 390 and g.is_visible('#out .jobs .jbeta'))
    g.screenshot(path=f'{R}/build/shots/jobs-phone.png')
    g.close()
    b.close()
if err or fail: sys.exit(f'FAILED {fail} {err}')
print('all passed')
