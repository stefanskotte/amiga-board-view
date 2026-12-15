import { STALE, latestOnly, loadBoard, loadIndex } from './data'
import { hitPad, hitTrack } from './hit'
import { buildModel, type Model, type PadM, type PartM } from './model'
import { el, renderInfo, renderList, renderPart, type PanelActions } from './panel'
import { COLOURS, paint, type DrawState } from './render'
import type { BoardData, BoardMeta } from './types'
import { formatHash, parseHash, type LinkState } from './url'
import { Viewport } from './view'

const $ = <T extends HTMLElement = HTMLElement>(i: string) => document.getElementById(i) as T
const cv = $<HTMLCanvasElement>('c'), cx = cv.getContext('2d')!, out = $('out'), search = $<HTMLInputElement>('s'), pick = $<HTMLSelectElement>('b'), tip = $('tip')
const checked = (i: string) => $<HTMLInputElement>(i).checked

const view = new Viewport()
const st: DrawState = { layers: { other: true, inner: false, pour: true, silk: true, labels: true }, sel: [], hover: null, flash: null }
let boards: BoardMeta[] = [], meta: BoardMeta | null = null, model: Model | null = null
let part: PartM | null = null, notice = '', loading = true, raf = 0
const latest = latestOnly<BoardData>()

// ---- drawing
function draw() { if (!raf) raf = requestAnimationFrame(frame) }
function frame() { raf = 0; if (model && paint(cx, model, view, st, devicePixelRatio || 1)) draw() }
function readLayers() { st.layers = { other: checked('oth'), inner: checked('inn'), pour: checked('pou'), silk: checked('sil'), labels: checked('lab') }; draw() }

// ---- panel
function list() { if (!model) return; part = null; renderList(out, model, search.value, st.sel, actions, notice); syncHash() }
function showPart(p: PartM) { if (!model) return; part = p; renderPart(out, model, p, st.sel, actions); syncHash() }
function toggle(n: number) {
  const i = st.sel.findIndex(s => s.n === n)
  if (i >= 0) st.sel.splice(i, 1)
  else { if (st.sel.length === COLOURS.length) st.sel.pop(); st.sel.unshift({ n, c: COLOURS.find(c => !st.sel.some(s => s.c === c))! }) }
  notice = ''; search.value = ''; list(); draw()
}
function setSide(s: 0 | 1) {
  view.setSide(s); $('top').setAttribute('aria-pressed', String(!s)); $('bot').setAttribute('aria-pressed', String(!!s)); draw()
}
function fit() { if (model) { view.fit(model.box); draw() } }
function go(o: PartM, d?: PadM) {
  if (!o.th) setSide(o.side)
  const q = o.bb, m = 800
  view.fit([q[0] - m, q[1] - m, q[2] + m, q[3] + m], 0.9, 0.6)
  st.flash = { q: d ? [d.x - d.w / 2, d.y - d.h / 2, d.x + d.w / 2, d.y + d.h / 2] : q, t: performance.now() }; draw()
}
const actions: PanelActions = {
  go, toggle, openPart: showPart,
  back: () => { search.value = ''; list() },
}

// ---- links in the address (#board=a4000&part=U152&signal=_KBRST)
let written = ''
function syncHash() {
  if (!meta || !model) return
  const names = model.data.nets
  written = formatHash({ board: meta.id, part: part?.ref, signals: [...st.sel].reverse().map(s => names[s.n]) })
  if (location.hash !== written) history.replaceState(null, '', written)
}
function applyLink(l: LinkState) {
  if (!model) return
  const names = model.data.nets
  for (const name of l.signals ?? []) { const i = names.indexOf(name); if (i >= 0 && !st.sel.some(s => s.n === i)) toggle(i) }
  const p = l.part ? model.parts.find(o => o.ref === l.part) : undefined
  if (p) { go(p); showPart(p) } else list()
}

// ---- loading a board
async function open(id: string, l: LinkState = {}) {
  let m = boards.find(b => b.id === id)
  notice = ''
  if (!m) { m = boards[0]; notice = `Board ${id} not found; showing ${m.name}.` }
  meta = m; pick.value = m.id; loading = true; tip.style.display = 'none'
  out.replaceChildren(el('p', 'm', `Loading ${m.name}…`)); renderInfo($('info'), m)
  let data: BoardData | typeof STALE
  try { data = await latest(loadBoard(m.id)) }
  catch (e) { out.replaceChildren(el('p', 'm', `Could not load ${m.name}. ${(e as Error).message}. Check your connection and reload the page.`)); loading = false; return }
  if (data === STALE) return
  model = buildModel(data); st.sel = []; st.hover = st.flash = null; search.value = ''; part = null
  setSide(0); fit(); loading = false
  applyLink(l)
}

// ---- input
const pt = new Map<number, [number, number]>(); let mv = 0, pd = 0
const pos = (e: PointerEvent | WheelEvent): [number, number] => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
const zoom = (x: number, y: number, f: number) => { view.zoomAt(x, y, f); draw() }
cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); pt.set(e.pointerId, pos(e)); if (pt.size === 1) mv = 0; pd = 0 }
cv.onpointermove = e => {
  if (!model || loading) return
  const p = pos(e), o = pt.get(e.pointerId)
  if (!o) {
    const h = hitPad(model, view, ...p)
    if (h !== st.hover) { st.hover = h; draw() }
    if (h) {
      tip.replaceChildren(el('b', '', h.part.ref + ' pin ' + h.n), el('div', '', h.net < 0 ? 'not connected' : model.data.nets[h.net]))
      if (h.part.val) tip.append(el('div', 'm', h.part.val))
      tip.style.display = 'block'
      tip.style.left = Math.min(p[0] + 14, view.W - tip.offsetWidth - 6) + 'px'; tip.style.top = Math.min(p[1] + 14, view.H - tip.offsetHeight - 6) + 'px'
    } else tip.style.display = 'none'
    return
  }
  pt.set(e.pointerId, p)
  if (pt.size === 2) { const [a, b] = [...pt.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pd) zoom((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, d / pd); pd = d; mv = 99 }
  else { mv += Math.abs(p[0] - o[0]) + Math.abs(p[1] - o[1]); if (mv > 4) { view.ox += p[0] - o[0]; view.oy += p[1] - o[1]; tip.style.display = 'none'; draw() } }
}
cv.onpointerup = e => {
  if (pt.delete(e.pointerId) && mv <= 4 && !pt.size && model && !loading) {
    const p = pos(e), h = hitPad(model, view, ...p, e.pointerType === 'touch' ? 12 : 4), n = h ? h.net : hitTrack(model, view, ...p)
    if (n >= 0) toggle(n)
  }
  pd = 0
}
cv.onpointercancel = e => { pt.delete(e.pointerId) }
cv.onpointerleave = () => { tip.style.display = 'none'; if (st.hover) { st.hover = null; draw() } }
cv.addEventListener('wheel', e => { e.preventDefault(); zoom(...pos(e), Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016))) }, { passive: false })
addEventListener('keydown', e => {
  const t = (e.target as HTMLElement).tagName
  if (t === 'INPUT' || t === 'SELECT' || t === 'TEXTAREA' || e.ctrlKey || e.metaKey || e.altKey) return
  if (e.key === 'f') setSide(view.side ? 0 : 1)
  if (e.key === '0') fit()
  if (e.key === '/') { e.preventDefault(); search.focus() }
})
addEventListener('hashchange', () => {
  if (location.hash === written) return
  const l = parseHash(location.hash)
  if (l.board && l.board !== meta?.id) open(l.board, l); else applyLink(l)
})
pick.onchange = () => open(pick.value)
$('top').onclick = () => setSide(0); $('bot').onclick = () => setSide(1)
$('fit').onclick = fit
$('clr').onclick = () => { st.sel = []; search.value = ''; list(); draw() }
search.oninput = () => { notice = ''; list() }
for (const i of ['oth', 'inn', 'pou', 'sil', 'lab']) $(i).onchange = readLayers

function size() {
  const r = $('v').getBoundingClientRect(), d = devicePixelRatio || 1
  view.W = r.width; view.H = r.height; cv.width = r.width * d; cv.height = r.height * d; draw()
}
new ResizeObserver(size).observe($('v')); size()

/** The interface tools/test_viewer.py drives. Kept small on purpose. */
const hook = {
  ready: false,
  boards: () => boards, load: (id: string) => open(id), model: () => model, view: () => view,
  setSide, fit, redraw: draw, hitPad: (X: number, Y: number) => model && hitPad(model, view, X, Y),
}
;(window as unknown as { __abv: typeof hook }).__abv = hook

loadIndex().then(async list => {
  boards = list
  for (const b of boards) pick.add(new Option(b.name, b.id))
  const l = parseHash(location.hash)
  await open(l.board ?? boards[0].id, l)
}).catch(e => out.replaceChildren(el('p', 'm', `Could not load the board list. ${(e as Error).message}.`)))
  .finally(() => { hook.ready = true })
