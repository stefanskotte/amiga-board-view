/** The chat in the Agent tab: pick whose model answers, then ask. Built as dist/chat.js, which the site fetches the
 *  first time the tab is opened; the offline file has none of it. */
import { el } from '../panel'
import { formatHash } from '../url'
import { SITE } from '../../mcp/board'
import type { Tool } from '../../mcp/tools'
import { answer, chatTools, pageSource, specs, SYSTEM, target, viewerNote, type Host, type Known } from './agent'
import { Keys, exchange, signInUrl, type Box, type Pending } from './keys'
import { ChatError, PROVIDERS, provider, type Kept, type ModelInfo, type Provider, type Session } from './providers'
import { notesFor, notesText } from './notes'
import { blocks, inline } from './text'

const LAST = 'abv-chat-provider', NOTES = 'abv-chat-notes', MODEL = (p: string) => 'abv-chat-model-' + p
const TALK = 'abv-chat-talk', DRAFT = 'abv-chat-draft'
/** One line of the chat as shown: a question, an answer, what was looked up, or a remark. b: the board an answer is about. */
type Said = { k: 'q' | 'a' | 'do' | 'm'; t: string; b?: string }
/** The chat, kept in this tab so that a refresh loses nothing. rules: what the model was told and may use; a chat begun
 *  under others cannot go on. open: the last question, asked over board, has no whole answer yet. boards: those looked at. */
interface Talk { provider: string; model: string; rules: string; told: string; open: boolean; board?: string; boards: string[]; history: Kept; said: Said[] }
const NO_BOX: Box = { getItem: () => null, setItem: () => {}, removeItem: () => {} }
const box = (f: () => Storage): Box => { try { const s = f(); s.getItem('x'); return s } catch { const m = new Map<string, string>(); return { ...NO_BOX, getItem: k => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: k => void m.delete(k) } } }
const button = (text: string, f: () => void, c = 'btn btn-sm') => { const b = el('button', c, text) as HTMLButtonElement; b.type = 'button'; b.onclick = f; return b }
const out = (text: string, href: string) => { const a = el('a', '', text) as HTMLAnchorElement; a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a }

const DOING: Record<string, (a: Record<string, unknown>) => string> = {
  list_boards: () => 'Looked at the list of boards', search_board: a => `Searched for “${a.query}”`, get_part: a => `Looked up ${a.part}`, get_signal: a => `Looked up ${a.signal}`,
  trace_signal: a => `Traced ${a.from}`, compare_paths: a => `Compared ${[a.dead].flat().join(', ')} with ${[a.working].flat().join(', ')}`,
  show_on_board: a => `Showed ${[a.part && a.pin ? `${a.part}.${a.pin}` : a.part, ...[a.signals ?? []].flat(), a.sheet && `sheet ${a.sheet}`].filter(Boolean).join(', ')} on the board`,
}
/** A short mark of a text, to see whether it changed. */
const hash = (s: string) => { let h = 5381; for (let i = 0; i < s.length; i++) h = (h * 33 ^ s.charCodeAt(i)) >>> 0; return h.toString(36) }
const doing = (name: string, args: unknown) => (DOING[name]?.((args && typeof args === 'object' ? args : {}) as Record<string, unknown>) ?? 'Looked something up').slice(0, 140)

export function mountChat(root: HTMLElement, host: Host, returned: { code: string | null; pending: Pending } | null) {
  const tab = box(() => sessionStorage), browser = box(() => localStorage), keys = new Keys(tab, browser)
  const source = pageSource(host, async p => { const r = await fetch(p); if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json() })
  const tools: Tool[] = chatTools(host, source)
  const known = (id: string): Known | null => { const meta = host.boards().find(b => b.id === id), model = source.loaded(id); return meta && model ? { meta, model } : null }
  const toolSpecs = specs(tools), rules = hash(SYSTEM + JSON.stringify(toolSpecs))
  let now: Provider | undefined, session: Session | null = null, stop: AbortController | null = null, told = '', undo = () => {}, refresh = () => {}   // told: the notes as this talk last had them
  /** The projects whose notes may go along, in this browser only: never in a project's file, so an opened one starts off. */
  const sharing = (): string[] => { try { const v = JSON.parse(browser.getItem(NOTES) ?? '[]'); return Array.isArray(v) ? v.filter(x => typeof x === 'string') : [] } catch { return [] } }

  // ---- not connected: whose model?
  function connect(note = '', pick = provider(browser.getItem(LAST)) ?? PROVIDERS[0]) {
    stop?.abort(); session = null; now = undefined; refresh = () => {}
    const names = el('div', 'agt'), body = el('div'), msg = el('p', 'cherr', note); names.setAttribute('role', 'group'); names.setAttribute('aria-label', 'Whose model'); msg.setAttribute('role', 'alert'); msg.hidden = !note
    /** A key that is still kept here, for example when the provider could not be reached. */
    const saved = (p: Provider): Node[] => {
      if (!keys.get(p.id)) return []
      const r = el('p', 'chsaved', `A key for ${p.name} is saved here. `); r.append(button('Use it', () => open(p)), button('Forget it', () => { keys.forget(p.id); r.replaceChildren(`The ${p.name} key is forgotten here.`) })); return [r]
    }
    const show = (p: Provider) => {
      for (const b of names.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.id === p.id))
      const keep = el('input') as HTMLInputElement, lab = el('label', 'chk'); keep.type = 'checkbox'; keep.className = 'checkbox checkbox-xs'; lab.append(keep, ' Remember it on this device')
      const fail = (e: unknown) => { msg.textContent = (e as Error).message; msg.hidden = false }
      if (p.id === 'openrouter') {
        const b = button('Sign in with OpenRouter', async () => { try { location.assign(await signInUrl(new URL(location.href), keep.checked, tab)) } catch (e) { fail(e) } }, 'btn btn-sm btn-primary')
        body.replaceChildren(el('p', '', p.hint), el('p', 'm', 'It suggests a limit of $5 and an end date for this sign-in; you can change both there.'), b, lab, ...saved(p))
        return
      }
      const f = el('form', 'chkey') as HTMLFormElement, i = el('input') as HTMLInputElement, b = button('Connect', () => {}, 'btn btn-sm btn-primary'); b.type = 'submit'
      i.type = 'password'; i.autocomplete = 'off'; i.spellcheck = false; i.required = true; i.placeholder = `${p.name} API key`; i.setAttribute('aria-label', `${p.name} API key`)
      f.append(i, b)
      f.onsubmit = async e => {
        e.preventDefault(); const key = i.value.trim(); if (!key) return
        b.disabled = true; msg.hidden = true
        try { const ms = await p.models(key); i.value = ''; keys.set(p.id, key, keep.checked); open(p, ms) } catch (x) { b.disabled = false; fail(x) }
      }
      const h = el('p', '', p.hint + ' '); h.append(out('Get a key', p.keys))
      body.replaceChildren(h, f, lab, el('p', 'm', `The key goes from this page straight to ${p.name}, never to this site, and is forgotten when you close the tab unless you tick the box. Anyone with your key can spend on it, so use one with a low limit that you can delete.`), ...saved(p))
    }
    for (const p of PROVIDERS) { const b = button(p.name, () => { msg.hidden = true; show(p) }); b.dataset.id = p.id; names.append(b) }
    root.replaceChildren(el('h3', '', 'Ask about this board'), el('p', '', 'Chat with your own AI model here: “no video on RGB, but composite works”. It looks up the real connections, and can show you the part, signal or sheet it means.'), names, body, msg)
    show(pick)
  }

  // ---- connected
  async function open(p: Provider, ms?: ModelInfo[]) {
    const key = keys.get(p.id); if (!key) return connect('', p)
    if (!ms) { root.replaceChildren(el('p', 'm', `Connecting to ${p.name}…`)); try { ms = await p.models(key) } catch (e) { if ((e as ChatError).status === 401) keys.forget(p.id); return connect((e as Error).message, p) } }
    if (!ms.length) return connect(`${p.name} lists no model this key can chat with.`, p)
    now = p; browser.setItem(LAST, p.id)
    const sel = el('select') as HTMLSelectElement, log = el('div', 'chlog'), form = el('form', 'chask') as HTMLFormElement, ta = el('textarea') as HTMLTextAreaElement, go = button('Ask', () => {}, 'btn btn-sm btn-primary'), end = button('Stop', () => stop?.abort())
    sel.setAttribute('aria-label', p.id === 'openrouter' ? 'Model, through OpenRouter' : `${p.name} model`); sel.title = sel.getAttribute('aria-label')!; go.type = 'submit'; end.hidden = true
    for (const g of new Set(ms.map(m => m.group))) { const o = document.createElement('optgroup'); o.label = g; for (const m of ms.filter(x => x.group === g)) o.append(new Option(m.name, m.id)); sel.append(o) }
    const has = (id: string | null) => !!id && ms.some(m => m.id === id), saved = browser.getItem(MODEL(p.id))
    sel.value = has(saved) ? saved! : p.prefer.find(has) ?? ms[0].id
    const start = () => { session = p.session(key, sel.value, SYSTEM, toolSpecs) }
    const fresh = () => { stop?.abort(); told = ''; said = []; tab.removeItem(TALK); start(); log.replaceChildren(hello()) }
    let said: Said[] = []
    /** Keep the chat as it stands: only called when the history holds whole replies. Too long for the browser: not kept. */
    const keep = (open: boolean, board?: string) => {
      const t: Talk = { provider: p.id, model: sel.value, rules, told, open, board, boards: host.boards().filter(b => source.loaded(b.id)).map(b => b.id), history: session!.history(), said }
      try { tab.setItem(TALK, JSON.stringify(t)) } catch { tab.removeItem(TALK) }
    }
    /** After a refresh: the chat as it was. It never asks the model by itself. */
    const back = (): boolean => {
      let t: Talk; try { t = JSON.parse(tab.getItem(TALK) ?? 'null') } catch { return false }
      if (!t || t.provider !== p.id || !has(t.model) || !Array.isArray(t.said) || !Array.isArray(t.history?.items)) return false
      sel.value = t.model; start(); log.replaceChildren(); let d: HTMLElement | null = null; const later: [HTMLElement, Said][] = []
      for (const s of t.said) {
        if (s.k === 'q') { log.append(el('p', 'chme', s.t)); d = null; continue }
        if (!d) { d = el('div', 'chans'); log.append(d) }
        if (s.k === 'a') { const a = el('div'); a.append(...render(s.t, null)); later.push([a, s]); d.append(a) } else d.append(el('p', s.k === 'do' ? 'chdo' : 'm', s.t))
      }
      said = t.said
      // plain text until the board each answer is about is here: a reference means another part on another board
      const ids = new Set([...t.boards ?? [], ...later.map(x => x[1].b)].filter(b => host.boards().some(x => x.id === b))) as Set<string>
      Promise.allSettled([...ids].map(source.board)).then(() => { for (const [a, s] of later) a.replaceChildren(...render(s.t, s.b ? known(s.b) : null)) })
      if (t.rules !== rules) { log.append(el('p', 'm', 'This site was updated since. You can read this chat, but the next question starts a new one.')); return true }
      told = t.told; session!.restore(t.history)
      if (t.open) { const l = el('p', 'm', 'The last question has no finished answer yet. '); l.append(button('Go on', () => { l.remove(); if (!stop) run(t.board ? known(t.board) : null) })); log.append(l) }
      return true
    }
    sel.onchange = () => { browser.setItem(MODEL(p.id), sel.value); fresh(); host.say('New chat with the chosen model.') }
    const head = el('div', 'chhead'); head.append(sel, button('New chat', () => { fresh(); ta.focus() }), button('Disconnect', () => { keys.forget(p.id); tab.removeItem(TALK); connect(p.id === 'openrouter' ? 'Disconnected. You can also delete the key in your OpenRouter settings.' : `Disconnected; the ${p.name} key is forgotten here.`, p) }))
    function hello() {
      const d = el('div'); d.append(el('p', 'm', 'Say what does not work and what still does. Tell it what you measure and it narrows the path down; ask for one step at a time if you want to be guided. Changing the model starts a new chat.'))
      for (const q of ['No video on RGB, but composite works. What should I check?', 'It does not boot: a black screen. Where do I start?']) d.append(button(q, () => { ta.value = q; ta.focus() }, 'lnk chq'))
      return d
    }
    // the visitor's notes: off until ticked, for each project apart
    const share = el('label', 'chk chnotes'), tick = el('input') as HTMLInputElement, words = el('span'); tick.type = 'checkbox'; tick.className = 'checkbox checkbox-xs'; share.append(tick, words)
    share.title = `Off unless you tick it, for each project. The notes then go with your questions from this page to ${p.name}${p.id === 'openrouter' ? ' and the model you chose' : ''}, not to this site.`
    refresh = () => {
      const n = host.notes(), o = host.open(); share.hidden = !n || !o || !n.list.length && !sharing().includes(n.project); if (share.hidden) return
      tick.checked = sharing().includes(n!.project)
      const k = n!.list.length, sent = notesText(n!.list, n!.mine, o!.meta.id, o!.model).sent
      words.textContent = `Send my notes on this board too (${sent < k ? `the newest ${sent} of ${k}` : k})`
    }
    tick.onchange = () => { const n = host.notes(); if (!n) return; browser.setItem(NOTES, JSON.stringify([...sharing().filter(x => x !== n.project), ...tick.checked ? [n.project] : []].slice(-200))); refresh() }
    ta.rows = 2; ta.placeholder = 'Ask about this board…'; ta.setAttribute('aria-label', 'Ask about this board')
    ta.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit() } }
    form.append(ta, go, end)
    form.onsubmit = e => {
      e.preventDefault(); const q = ta.value.trim(); if (!q || stop) return
      const o = host.open(); ta.value = ''; tab.removeItem(DRAFT)
      if (!log.querySelector('.chme')) log.replaceChildren()
      const n = host.notes(), mine = o && n && tick.checked && !share.hidden && sharing().includes(n.project) ? notesText(n.list, n.mine, o.meta.id, o.model) : null, had = told, add = notesFor(mine?.text ?? null, told)
      if (add) told = add
      log.append(el('p', 'chme', q)); said.push({ k: 'q', t: q }); if (add && mine) { const t = `Sent ${mine.sent} of your notes`; log.append(el('p', 'chdo', t)); said.push({ k: 'do', t }) }
      session!.user(`${viewerNote(o)}\n${add ? add + '\n' : ''}${q}`); undo = () => { told = had }; run(o)
    }
    /** Ask for (the rest of) an answer to what the history ends with. */
    async function run(o: Known | null) {
      const mine = stop = new AbortController(), s = session!, d = el('div', 'chans'); log.append(d); go.hidden = true; end.hidden = false
      const wait = el('p', 'm chwait', 'Thinking…'); d.append(wait)
      let text = '', part: HTMLElement | null = null, due = 0, open = false
      const tell = () => { if (text) said.push({ k: 'a', t: text, b: o?.meta.id }); text = '' }   // a whole piece of the answer
      const near = () => root.parentElement!.scrollHeight - root.parentElement!.scrollTop - root.parentElement!.clientHeight < 160
      const paint = () => { due = 0; if (!part) return; const n = near(); part.replaceChildren(...render(text, o)); if (n) form.scrollIntoView({ block: 'end' }) }
      const line = (t: string, again?: string) => { const l = el('p', 'm', t + ' '); if (again) { l.append(button(again, () => { l.remove(); if (!stop) run(o) })); open = true } else said.push({ k: 'm', t }); d.append(l) }
      form.scrollIntoView({ block: 'end' })
      try {
        const why = await answer(s, tools, {
          turn: () => { if (due) { cancelAnimationFrame(due); paint() } tell(); part = null; d.append(wait); keep(true, o?.meta.id) },
          text: t => { if (!part) { part = el('div'); d.insertBefore(part, wait) } text += t; due ||= requestAnimationFrame(paint) },
          tool: (name, args) => { const l = el('p', 'chdo', doing(name, args)); d.insertBefore(l, wait); tell(); said.push({ k: 'do', t: doing(name, args) }) },
        }, mine.signal)
        if (due) { cancelAnimationFrame(due); paint() }
        tell()
        if (why === 'cut') line('The answer reached its length limit.')
        else if (why === 'refused') { undo(); line('The model declined to answer this. The question is left out from here on, so you can go on with another.') }
        else if (why === 'steps') line('It has made many lookups without an answer yet.', 'Go on')
        host.say('Answer ready.')
      } catch (e) {
        if (due) { cancelAnimationFrame(due); paint() }
        if (mine.signal.aborted) line('Stopped.')
        else { line(e instanceof ChatError ? e.message : 'Something went wrong here. Try again.', 'Try again'); d.lastElementChild!.classList.add('cherr'); host.say('The question was not answered.') }
      } finally { wait.remove(); if (session === s) keep(open, o?.meta.id); if (stop === mine) { stop = null; go.hidden = false; end.hidden = true } }
    }
    if (!back()) fresh()
    ta.value = tab.getItem(DRAFT) ?? ''; ta.oninput = () => ta.value ? tab.setItem(DRAFT, ta.value) : tab.removeItem(DRAFT)
    refresh(); root.replaceChildren(head, log, share, form, el('p', 'm chnote', 'Causes are the model’s own reasoning and can be wrong. Measure before you cut or solder.'))
  }

  function render(text: string, o: Known | null): Node[] {
    const line = (s: string): Node[] => inline(s).map(x => {
      if (x.k === 'ref' || x.k === 'link') {
        const here = o && { meta: o.meta, model: source.loaded(o.meta.id) ?? o.model }, t = target(x.k === 'link' ? x.href : x.v, here, known)
        if (t) return button(t.label, () => {
          if (t.link.board !== host.open()?.meta.id) { location.hash = formatHash(t.link); return }
          const missed = host.show(t.link); host.say(missed || `Showing ${t.label}.`, !!missed)
        }, 'chref')
        return x.k === 'link' && !x.href.startsWith(SITE) ? out(x.v === x.href ? x.v : `${x.v} (${new URL(x.href).host})`, x.href) : el('span', '', x.v)   // not on this board: plain text, no button
      }
      return x.k === 'text' ? document.createTextNode(x.v) : el(x.k === 'b' ? 'b' : x.k === 'i' ? 'i' : 'code', '', x.v)
    })
    return blocks(text).map(b => {
      if ('items' in b) { const l = el(b.k); if (b.k === 'ol') (l as HTMLOListElement).start = b.start; for (const i of b.items) { const li = el('li'); li.append(...line(i)); l.append(li) } return l }
      if (b.k === 'pre') return el('pre', 'agc', b.text)
      const p = el(b.k === 'h' ? 'h4' : 'p'); p.append(...line(b.text)); return p
    })
  }

  // ---- start: back from a sign-in, a key that is still here, or the choice
  if (returned) {
    if (!returned.code) connect('The sign-in at OpenRouter was not finished.', PROVIDERS[0])
    else {
      root.replaceChildren(el('p', 'm', 'Finishing the sign-in…'))
      exchange(returned.code, returned.pending.verifier).then(k => { keys.set('openrouter', k, returned.pending.remember); return open(PROVIDERS[0]) }).catch(e => connect(e instanceof TypeError ? 'Could not reach OpenRouter to finish the sign-in.' : (e as Error).message, PROVIDERS[0]))
    }
  } else {
    const p = [provider(browser.getItem(LAST)), ...PROVIDERS].find(x => x && keys.get(x.id)); if (p) open(p); else connect()
  }
  return { /** The open board, project or its notes changed. */ refresh: () => refresh() }
}
