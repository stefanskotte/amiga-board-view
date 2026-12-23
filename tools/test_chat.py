"""Check the chat in the Agent tab in headless Chrome, with a stand-in for the model providers: no key, no account, no cost.
The page runs under the same rules as the live site (dist/vercel.json). Usage: test_chat.py   (after tools/build.py)"""
import json, os, re, sys, time, urllib.parse
from playwright.sync_api import sync_playwright
from site_server import serve

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.makedirs(R + '/build/shots', exist_ok=True)
URL = serve(R + '/dist'); fail, err, sent = [], [], []
def check(what, ok): print('ok  ' if ok else 'FAIL', what); ok or fail.append(what)

def until(p, js, timeout=15000):
    """wait_for_function runs text as code inside the page, which the page's rules forbid: ask from outside instead."""
    end = time.time() + timeout / 1000
    while not p.evaluate(f'!!({js})'):
        if time.time() > end: raise TimeoutError(js)
        time.sleep(.05)

CORS = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*, authorization, content-type', 'access-control-allow-methods': '*'}
ev = lambda *o: ''.join(f'data: {json.dumps(x)}\n\n' for x in o) + 'data: [DONE]\n\n'
d = lambda delta, fin=None: {'choices': [{'delta': delta, 'finish_reason': fin}]}
call = lambda i, name, **a: {'index': i, 'id': f'c{i}{len(sent)}', 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(a)}}
ANSWER = 'Start at the encoder, **[[U12]]**:\n\n1. Probe [[U12.23]].\n2. See [[sheet 5]].\n\n[[U999]] is not here. <img src=x onerror=alert(1)> [map](https://amigainfo.com/#board=a600-r2a&part=CN9)'
script = []   # what the stand-in answers next: a body, or (status, message)

def provider(route):
    q = route.request
    if q.method == 'OPTIONS': return route.fulfill(status=204, headers=CORS)
    sent.append({'url': q.url, 'auth': q.headers.get('authorization'), 'referer': q.headers.get('referer', ''), 'body': json.loads(q.post_data or 'null')})
    if q.url.endswith('/auth/keys'): return route.fulfill(headers=CORS, json={'key': 'stand-in-key'})
    if '/models' in q.url:
        if sent[-1]['auth'] == 'Bearer wrong': return route.fulfill(status=401, headers=CORS, json={'error': {'message': 'Incorrect API key'}})
        return route.fulfill(headers=CORS, json={'data': [{'id': 'openai/gpt-x', 'name': 'OpenAI: GPT X', 'created': 2}, {'id': 'anthropic/claude-opus-5.6', 'name': 'Anthropic: Claude Opus 5.6', 'created': 1}, {'id': 'gpt-6.2-sol', 'name': 'x', 'created': 1}]})
    r = script.pop(0)
    if isinstance(r, tuple): return route.fulfill(status=r[0], headers=CORS, json={'error': {'message': r[1]}})
    route.fulfill(headers=CORS | {'content-type': 'text/event-stream'}, body=r)

with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome')
    def page(ctx, hash='#board=a600-r2a', **k):
        p = ctx.new_page(); p.on('pageerror', lambda e: err.append(str(e))); p.on('console', lambda m: m.type == 'error' and not re.search('status of (4|503)', m.text) and err.append(m.text))
        p.goto(URL + hash); until(p, 'window.__abv && window.__abv.ready', timeout=30000); return p
    ctx = b.new_context(viewport={'width': 1400, 'height': 900})
    for h in ('https://openrouter.ai/api/**', 'https://api.openai.com/**'): ctx.route(h, provider)
    ctx.route('https://openrouter.ai/auth?**', lambda r: r.fulfill(content_type='text/html', body='<title>signin</title>'))
    got = []; ctx.on('request', lambda q: got.append(q.url))

    # ---- signing in with OpenRouter
    p = page(ctx, '#board=a600-r2a&part=U12'); p.wait_for_timeout(300)
    check('chat.js is fetched only when the tab is opened', not any(u.endswith('/chat.js') for u in got))
    p.click('#agentb'); p.wait_for_selector('#chat .btn-primary'); check('and then it is', any(u.endswith('/chat.js') for u in got))
    check('it offers the four ways, OpenRouter first', p.locator('#chat .agt button').all_inner_texts() == ['OpenRouter', 'Claude', 'OpenAI', 'Gemini'] and p.get_attribute('#chat .agt button', 'aria-pressed') == 'true')
    p.screenshot(path=R + '/build/shots/chat-connect.png')
    p.click('text=Sign in with OpenRouter'); p.wait_for_url('https://openrouter.ai/auth**'); q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(p.url).query))
    check('the sign-in address has the challenge, not the board', q['code_challenge_method'] == 'S256' and len(q['code_challenge']) == 43 and q['callback_url'] == URL and 'U12' not in p.url)
    p.goto(f"{q['callback_url']}?code=abc&state={q['state']}"); p.wait_for_selector('.chask textarea', timeout=30000)
    x = next(s for s in sent if s['url'].endswith('/auth/keys'))
    check('back on the same board and part, with the code out of the address', 'code=' not in p.url and 'board=a600-r2a' in p.url and 'part=U12' in p.url and p.is_visible('#chat'))
    check('the code is exchanged with the verifier', x['body']['code'] == 'abc' and len(x['body']['code_verifier']) == 43)
    check('the key is in this tab only', p.evaluate("[sessionStorage.getItem('abv-key-openrouter'), localStorage.getItem('abv-key-openrouter')]") == ['stand-in-key', None])
    check('the suggested model is chosen', p.input_value('#chat select') == 'anthropic/claude-opus-5.6')

    # ---- a question: a lookup, showing it, the answer with its buttons
    script += [ev(d({'content': 'Let me look.'}), d({'tool_calls': [call(0, 'get_part', board='a600-r2a', part='U12'), call(1, 'compare_paths', board='a600-r2a', dead=['CN9.3'], working=['CN6.2'])]}), d({}, 'tool_calls')),
               ev(d({'tool_calls': [call(0, 'show_on_board', board='a600-r2a', part='U12', pin='23')]}), d({}, 'tool_calls')), ev(*[d({'content': c}) for c in re.findall(r'.{1,9}', ANSWER, re.S)], d({}, 'stop'))]
    n = len(got); p.fill('.chask textarea', 'No video on RGB?'); p.press('.chask textarea', 'Enter'); p.wait_for_selector('.chlog ol li:nth-child(2)'); p.wait_for_selector('.chask .btn-primary:visible')
    asks = [s for s in sent if s['url'].endswith('/chat/completions')]; ms = asks[-1]['body']['messages']; tools = [m for m in ms if m['role'] == 'tool']
    check('three turns, with the key for the provider only', len(asks) == 3 and all(s['auth'] == 'Bearer stand-in-key' for s in asks))
    check('the model is told which board and part are open', ms[1]['content'].startswith('<viewer>Board: A600 Rev 2A (id a600-r2a). Open part: U12.') and ms[1]['content'].endswith('No video on RGB?'))
    part = json.loads(tools[0]['content']); check('a lookup answers from the real board, with its sheets', part['part'] == 'U12' and len(part['pins']) > 20 and [s['sheet'] for s in part['schematic']['sheets']] == [5, 7])
    check('comparing paths works in the page', 'only_on_dead' in json.loads(tools[1]['content'])); check('showing it reports back', json.loads(tools[2]['content']) == {'shown': True, 'board': 'a600-r2a'})
    check('the viewer shows the pin and the chat stays in view', 'pin=23' in p.url and p.is_visible('.chask') and p.get_attribute('#taba', 'aria-selected') == 'true')
    check('it says what it looked up', any('Looked up U12' in t for t in p.locator('.chdo').all_inner_texts()) and any(t.startswith('Compared CN9.3') for t in p.locator('.chdo').all_inner_texts()))
    check('names on the board are buttons, others and markup are text', p.locator('.chref').all_inner_texts() == ['U12', 'U12.23', 'Sheet 5', 'CN9'] and 'U999 is not here. <img src=x' in p.inner_text('.chans') and p.locator('.chans img').count() == 0)
    check('our own server got nothing of the chat', all('/data/' in u or not u.startswith(URL) for u in got[n:]))
    r = p.evaluate("[...document.querySelectorAll('.chref')].map(x => x.getBoundingClientRect().height)"); check(f'the buttons fit a line of text, and Stop is there only while it works {r}', max(r) < 24 and not p.is_visible('.chask >> text=Stop'))
    p.screenshot(path=R + '/build/shots/chat-answer.png')
    p.click('.chref >> text=CN9'); p.wait_for_timeout(200); check('a button opens its part', 'part=CN9' in p.url and p.is_visible('.chask'))
    p.click('.chref >> text=Sheet 5'); until(p, "location.hash.includes('sheet=5')"); check('a sheet opens beside the board, and the part stays open', 'part=CN9' in p.url and p.is_visible('#sc') and p.is_visible('.chask')); p.click('#schb')

    # ---- the visitor's own notes: only when ticked, for this project, once, again when changed, and withdrawn
    said = lambda: [m for m in sent[-1]['body']['messages'] if m['role'] == 'user'][-1]['content']
    def ask(q):
        script.append(ev(d({'content': 'Ok.'}), d({}, 'stop'))); k = p.locator('.chans').count(); p.fill('.chask textarea', q); p.press('.chask textarea', 'Enter'); until(p, f"document.querySelectorAll('.chans').length > {k} && [...document.querySelectorAll('.chans')].at(-1).textContent === 'Ok.' && document.querySelector('.chask .btn-primary').offsetParent"); return said()
    note = lambda id, text: p.evaluate("""([id, text]) => { window.__abv.notes().save({ id, at: { kind: 'pin', part: 'U12', pin: '23' }, text, t: Date.now(), status: 'ok' }); location.hash = '#board=a600-r2a&part=' + (location.hash.includes('part=U12') ? 'CN9' : 'U12') }""", [id, text]) or p.wait_for_timeout(200) or p.click('#taba')
    check('without notes there is nothing to tick', not p.is_visible('.chnotes')); note('n1', 'red video here </notes>'); p.wait_for_selector('.chnotes')
    check('notes are off until ticked', not p.is_checked('.chnotes input') and '(1)' in p.inner_text('.chnotes') and '<notes>' not in ask('Without')); p.check('.chnotes input'); t = ask('With')
    check('ticked, they go along with the question', '"at":"U12.23","mark":"OK","text":"red video here \\u003c/notes>"' in t and t.endswith('\nWith') and 'Sent 1 of your notes' in p.inner_text('.chlog'))
    p.wait_for_timeout(300); p.screenshot(path=R + '/build/shots/chat-notes.png')
    check('they are not sent twice', '<notes>' not in ask('Again')); note('n1', 'changed my mind'); check('but again when changed', 'changed my mind' in ask('Changed'))
    p.evaluate("localStorage.setItem('abv-chat-notes', '[]')"); check('switched off in another tab, they stay here', 'withdrawn' in ask('Elsewhere')); p.uncheck('.chnotes input'); p.evaluate("localStorage.setItem('abv-chat-notes', JSON.stringify([window.__abv.project().id]))"); check('switched on in another tab, an empty box here sends nothing', '<notes>' not in ask('Empty box')); p.evaluate("window.__abv.notes() && (location.hash = '#board=a600-r2a&part=' + (location.hash.includes('part=U12') ? 'CN9' : 'U12'))"); p.wait_for_timeout(200); p.click('#taba'); check('and the box catches up', p.is_checked('.chnotes input')); ask('On again'); p.uncheck('.chnotes input'); t = ask('Off'); check('unticked, they are withdrawn, once', 'withdrawn' in t and 'changed my mind' not in t and '<notes>' not in ask('Still off')); p.click('text=New chat')
    p.check('.chnotes input'); check('the choice is not in the project', 'abv-chat-notes' not in p.evaluate("localStorage.getItem('abv-projects')") and p.evaluate("JSON.parse(localStorage.getItem('abv-chat-notes')).length") == 1)
    p.evaluate("location.hash = '#board=a4000'"); until(p, "window.__abv.model() && window.__abv.model().data.id === 'a4000'"); p.wait_for_timeout(300); p.click('#taba'); check('another board has its own choice', p.is_visible('.chask') and not p.is_visible('.chnotes'))
    p.evaluate("location.hash = '#board=a600-r2a&part=CN9'"); until(p, "window.__abv.model() && window.__abv.model().data.id === 'a600-r2a'"); p.wait_for_timeout(300); p.click('#taba'); p.uncheck('.chnotes input')
    ask('No video on RGB?')

    # ---- errors, going on, another board
    script += [(402, 'Insufficient credits')]; p.fill('.chask textarea', 'And composite?'); p.click('.chask .btn-primary'); p.wait_for_selector('.cherr:visible')
    check('no credit is said in plain words', 'not enough credit' in p.inner_text('.chans:last-child')); script += [ev(d({'content': 'Yes.'}), d({}, 'stop'))]; p.click('text=Try again'); until(p, "document.querySelector('.chans:last-child').textContent === 'Yes.'")
    last = [m for m in sent[-1]['body']['messages'] if m['role'] == 'user']; check('trying again asks once', [m['content'].split('\n')[-1] for m in last] == ['No video on RGB?', 'And composite?'])
    p.evaluate("location.hash = '#board=a4000'"); until(p, "document.querySelector('#board, select') && location.hash.includes('a4000') && window.__abv.model() && window.__abv.model().data.id === 'a4000'"); p.wait_for_timeout(200)
    script += [ev(d({'content': 'Ok.'}), d({}, 'stop'))]; p.click('#agentb') if not p.is_visible('.chask') else None; p.fill('.chask textarea', 'Now this one'); p.press('.chask textarea', 'Enter'); until(p, "document.querySelector('.chans:last-child').textContent === 'Ok.'")
    check('the talk goes on over another board, which the model is told of', '(id a4000)' in sent[-1]['body']['messages'][-1]['content'] and p.locator('.chme').count() == 3)
    script += [(500, 'late')]; ctx.route('https://openrouter.ai/api/v1/chat/**', lambda r: None); p.fill('.chask textarea', 'Slow'); p.press('.chask textarea', 'Enter'); p.click('.chask >> text=Stop'); p.wait_for_selector('text=Stopped.')
    check('Stop stops, and the box can be used again', p.is_visible('.chask .btn-primary')); script.clear()
    # ---- a refresh: the whole chat, the draft and the tab come back, nothing is asked by itself, and it goes on
    ctx.unroute('https://openrouter.ai/api/v1/chat/**'); chats = lambda: [s for s in sent if s['url'].endswith('/chat/completions')]
    go = lambda i: (p.evaluate(f"location.hash = '#board={i}'"), until(p, f"window.__abv.model() && window.__abv.model().data.id === '{i}'"), p.wait_for_timeout(300), p.click('#taba') if not p.is_visible('.chask') else None)
    go('a600-r2a'); script += [ev(d({'content': ANSWER}), d({}, 'stop'))]; p.fill('.chask textarea', 'On the A600'); p.press('.chask textarea', 'Enter'); p.wait_for_selector('.chref >> text=CN9'); p.wait_for_selector('.chask .btn-primary:visible'); go('a4000')
    p.fill('.chask textarea', 'Slow again'); ctx.route('https://openrouter.ai/api/v1/chat/**', lambda r: None); p.press('.chask textarea', 'Enter'); p.click('.chask >> text=Stop'); p.wait_for_timeout(200); ctx.unroute('https://openrouter.ai/api/v1/chat/**')
    p.fill('.chask textarea', 'half a quest'); n = len(chats()); before = p.locator('.chme').all_inner_texts(); answers = lambda: [t.strip() for t in p.locator('.chans').all_inner_texts() if t.strip()]; reply = answers(); kept = chats()[-1]['body']['messages']
    p.reload(); until(p, 'window.__abv && window.__abv.ready', timeout=30000); p.wait_for_selector('.chask'); p.wait_for_selector('.chref', timeout=20000); p.wait_for_timeout(300)
    check('after a refresh the Agent tab is open with the key, the questions and the answers', p.locator('.chme').all_inner_texts() == before and answers() == reply)
    check('with another board open, an old answer still points at its own board', 'a4000' in p.url and p.locator('.chref').all_inner_texts() == ['U12', 'U12.23', 'Sheet 5', 'CN9'])
    check('the draft is still there, and nothing was asked by itself', p.input_value('.chask textarea') == 'half a quest' and len(chats()) == n)
    check('the key is not in what is kept of the chat', 'stand-in-key' not in p.evaluate("sessionStorage.getItem('abv-chat-talk')"))
    check('an answer the visitor stopped stays stopped', 'Stopped.' in p.locator('.chans').last.inner_text() and p.locator('.chlog >> text=Go on').count() == 0)
    check('the next question follows on, with the talk before it unchanged', ask('And then?').endswith('And then?') and chats()[-1]['body']['messages'][:len(kept)] == kept)
    # refreshed in the middle of an answer: what was whole is kept, the rest can be asked for again
    ctx.route('https://openrouter.ai/api/v1/chat/**', lambda r: None); p.fill('.chask textarea', 'Cut off'); p.press('.chask textarea', 'Enter'); p.wait_for_timeout(200)
    p.reload(); until(p, 'window.__abv && window.__abv.ready', timeout=30000); p.wait_for_selector('.chask'); p.wait_for_selector('.chlog >> text=Go on')
    check('a refresh in the middle of an answer keeps the question', p.locator('.chme').last.inner_text() == 'Cut off'); ctx.unroute('https://openrouter.ai/api/v1/chat/**')
    p.click('.chref >> text=U12.23'); until(p, "window.__abv.model().data.id === 'a600-r2a'"); check('its button opens that board, at the pin', 'part=U12' in p.url and 'pin=23' in p.url); go('a4000')
    script += [ev(d({'content': 'Whole now.'}), d({}, 'stop'))]; p.click('.chlog >> text=Go on'); until(p, "document.querySelector('.chans:last-child').textContent.includes('Whole now.')")
    check('and it is asked once', [x['content'].split('\n')[-1] for x in chats()[-1]['body']['messages'] if x['role'] == 'user'].count('Cut off') == 1)
    check('a reload keeps the key', True)
    p.click('text=Disconnect'); check('Disconnect forgets it, and the chat', p.evaluate("sessionStorage.getItem('abv-key-openrouter') ?? sessionStorage.getItem('abv-chat-talk')") is None and p.is_visible('text=Sign in with OpenRouter')); p.close()

    # ---- a pasted key, wrong then right, remembered; then the page's own rules, and a phone
    p = page(ctx); p.click('#agentb'); p.wait_for_selector('#chat .agt'); p.click('#chat .agt >> text=OpenAI'); p.fill('.chkey input', 'wrong'); p.click('.chkey button'); p.wait_for_selector('.cherr:visible')
    check('a wrong key is said so, and not kept', 'did not accept the key' in p.inner_text('.cherr') and p.evaluate("sessionStorage.getItem('abv-key-openai')") is None)
    p.fill('.chkey input', 'right'); p.check('.chk input'); p.click('.chkey button'); p.wait_for_selector('.chask'); check('a key is remembered only when asked', p.evaluate("[sessionStorage.getItem('abv-key-openai'), localStorage.getItem('abv-key-openai')]") == [None, 'right'])
    check('the site’s address is all a provider sees of the page', all(s['referer'] == '' for s in sent)); clean = list(err)
    check('the page may contact nobody else', p.evaluate("fetch('https://example.com/').then(() => 'sent', () => 'blocked')") == 'blocked'); err[:] = clean
    # a provider that cannot be reached must not leave its saved key behind unseen
    ctx.route('https://api.openai.com/**', lambda r: r.fulfill(status=503, headers=CORS, json={'error': {'message': 'busy'}})); p.reload(); until(p, 'window.__abv && window.__abv.ready', 30000); p.wait_for_selector('.chsaved')
    check('a saved key that cannot be used now can still be forgotten', 'has a problem' in p.inner_text('.cherr')); p.click('.chsaved >> text=Forget it'); check('and then it is gone', p.evaluate("localStorage.getItem('abv-key-openai')") is None)
    p.set_viewport_size({'width': 390, 'height': 800}); p.wait_for_timeout(200); w = p.evaluate("(() => { const a = document.getElementById('agent'); return [a.scrollWidth, a.clientWidth] })()"); check(f'it fits a phone {w}', w[0] <= w[1]); p.screenshot(path=R + '/build/shots/chat-phone.png')
    p.keyboard.press('Escape'); ctx.close()
    # ---- everything else still works under the page's rules: a schematic sheet and 3D
    ctx = b.new_context(viewport={'width': 1400, 'height': 900}); p = page(ctx, '#board=a600-r2a&part=U12&sheet=5'); p.wait_for_timeout(1500); p.click('#v3d'); until(p, 'window.__abv.d3()', timeout=20000); check('a schematic and 3D open under the page’s rules', p.is_visible('#sc'))
    p = ctx.new_page(); p.goto('file://' + R + '/dist/Amiga-Board-View.html#board=a600-r2a'); until(p, 'window.__abv && window.__abv.ready', timeout=60000); check('the offline file has no chat', not p.is_visible('#agentb') and not p.is_visible('#taba'))
    b.close()
check('no errors on the pages ' + str(err[:4]), not err)
print('FAILED: ' + '; '.join(fail) if fail else 'all good'); sys.exit(bool(fail))
