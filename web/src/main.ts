import { voltShort, voltsOn } from './volts'
import './app.css'
import { renderPort, type PortView } from './ports'
import { STALE, latestOnly, loadBoard, loadIndex, loadPreview } from './data'
import { hitPad, hitPart, hitTrack } from './hit'
import { buildModel, COPPER_ONLY, COPPER_SHORT, pinCount, pinLabel, pinsTitle, type Box, type Model, type PadM, type PartM } from './model'
import { renderAgents } from './agents'
import type { Host as ChatHost } from './chat/agent'
import { takeReturn } from './chat/keys'
import { shareable } from './chat/notes'
import { cleanValue, disputeText, el, openSignal, sheetSpot, sheetText, NO_VALUE_WHY, valueText, renderAbout, renderInfo, renderList, renderPart, sideOf, type PanelActions } from './panel'
import { centre, hitLine, pair, pairNets, pairStar, star, type StarDest } from './star'
import { COLOURS, paint, type DrawState, type PairView } from './render'
import { LayerCache } from './layercache'
import { minimapDefault } from './minimap'
import { Minimap } from './minimapui'
import { GND_COLOUR, NC_COLOUR, pinMarks } from './pinmarks'
import { loadOpacity, saveOpacity } from './opacity'
import { browserEnv, copyPicture, pictureName, pngOf } from './picture'
import { BuildUI, partAt } from './buildui'
import { buildBar, buildArrows, minBox } from './buildview'
import { fromTheme, PCB_PARTS, PCBS, pcbId, type PcbColours } from './pcb'
import { applyPcb, applyTheme, base, chosen, pal, recolour, THEMES, watchSystem, type ThemeId, type Palette } from './theme'
import type { BoardData, BoardMeta } from './types'
import { formatHash, parseHash, type LinkState } from './url'
import { Viewport, WheelZoom, WheelSort } from './view'
import { NotesUI } from './notesui'
import { SchUI } from './schemui'
import type { Hit } from './schem'
import type { View3D } from './three3d'
import { startStats } from './stats'
import { defaultBoard, renderHome } from './home'
import { HomePreview } from './homepreview'
import { friendlyOn, joinsText, netLong, netText, refText, setFriendly } from './names'
import { packWiring, setThroughPref, shared, through, throughPref, type Through } from './through'
import { MAX_PROJECT_FILE, Projects, fileName, readProject, writeProject, type ProjectMeta } from './project'
import { notesKey, where, type Anchor } from './notes'
import { STEM_2D, STEM_3D, type Flag } from './flags'
import { jobsFor, NEAR, type JobId, type JobView } from './jobs'
import { renderJob, renderJobList, type JobActions } from './jobsui'
import { LONG_PRESS_MS, anchorOf, typesText, wasTap, type Under } from './quick'
import { statusOfKey } from './status'
import type { Status } from './notes'
import { boxOf, copperLayers } from './board3d'
import { buildKey } from './progress'
import * as resume from './resume'
declare global { var ABV3D: typeof import('./three3d') | undefined; var ABVChat: typeof import('./chat/ui') | undefined }

const $ = <T extends HTMLElement = HTMLElement>(i: string) => document.getElementById(i) as T
const cv = $<HTMLCanvasElement>('c'), cx = cv.getContext('2d')!, out = $('out'), search = $<HTMLInputElement>('s'), pick = $<HTMLSelectElement>('b')
const tip = $('tip'), clr = $<HTMLButtonElement>('clr'), statusLine = $('status'), info = $<HTMLDetailsElement>('info')
const checked = (i: string) => $<HTMLInputElement>(i).checked
const offline = !!globalThis.ABV_DATA
startStats(offline)

const view = new Viewport()
const hp = new HomePreview($('hprev'), loadPreview, id => openFromHome(id))   // the start page's board drawing
const st: DrawState = { layers: { other: true, inner: false, pour: true, silk: true, labels: true, screen: true, exposed: true }, sel: [], hover: null, flash: null, star: null, flags: c => nui.drawFlags(c, view.W, view.H) }
let boards: BoardMeta[] = [], meta: BoardMeta | null = null, model: Model | null = null
let part: PartM | null = null, mate: PartM | null = null, notice = '', loading = true, raf = 0
/** With two parts paired: the whole board (0), the other parts hidden (1), or only the two and the copper between them (2).
 *  Back to 0 whenever the pair ends; not in links, not kept. */
let pairView: PairView = 0
let pinSel: PadM | null = null, starOn = true, withPower = false, allRows = false, power = new Set<number>()   // star view
/** The parts opened before this one, with the view at the time, for Back. */
let trail: { part: PartM; pin: PadM | null; k: number; ox: number; oy: number; side: 0 | 1 }[] = []
const latest = latestOnly<BoardData>(), models = new Map<string, Model>()
let mode: 'repair' | 'build' = 'repair'
/** The last pin clicked in Repair to follow its signal (no part open then), so that opening the schematic finds it there. */
let lastPad: { ref: string; n: number } | null = null
/** What Repair showed when Build was chosen, put back on coming back to Repair. Only for this board load: a board opened drops it. */
let keptRepair: { part: PartM | null; mate: PartM | null; pinSel: PadM | null; pairView: PairView; trail: typeof trail; sel: DrawState['sel']; openN: number | null
  withPower: boolean; allRows: boolean; lastPad: { ref: string; n: number } | null; pane: boolean; tab: Tab; scroll: number } | null = null
let openN: number | null = null   // the chosen signal whose pins the list shows
/** The open common job (jobs.ts); any click on the board, Escape, or opening a part or signal ends it. jobsHidden: the
 *  list stays out of the way after a click on the board, until the start state is left and reached again. Never kept. */
let job: JobView | null = null, jobsHidden = false, wasStart = false
/** Following the chosen signals through series parts: each one's result, drawn dashed in its colour; the panel shows the open one's. */
function updateThrough(): Map<number, Through> {
  const all = new Map<number, Through>(); st.thru = null
  if (!model || !thruPref.on) return all
  const packs = packWiring(model.data), nets: { n: number; c: string }[] = [], via: { part: PartM; c: string }[] = [], chosen = new Set(st.sel.map(s => s.n))
  for (const s of st.sel) {
    const t = through(model, s.n, { power, packs, depth: thruPref.depth }); all.set(s.n, t)
    for (const n of t.nets) if (!chosen.has(n) && !nets.some(x => x.n === n)) nets.push({ n, c: s.c })
    for (const h of t.hops) if (!via.some(x => x.part === h.via)) via.push({ part: h.via, c: s.c })
  }
  st.thru = { nets, via }; return all
}
const store = () => { try { return localStorage } catch { return null } }
let thruPref = throughPref(store())   // following through series parts: off by default
const build = new BuildUI({
  centre: o => {
    if (!o.th && o.side !== view.side) setSide(o.side)
    const [cw, ch] = covered(), [x, y] = view.toScreen((o.bb[0] + o.bb[2]) / 2, (o.bb[1] + o.bb[3]) / 2)
    wz.clear(); view.ox += (view.W - cw) / 2 - x; view.oy += (view.H - ch) / 2 - y
    if (in3d) d3!.focus(o)
  },
  show: parts => {
    if (!parts.length || in3d) return
    const [cw, ch] = covered(), b: Box = [Infinity, Infinity, -Infinity, -Infinity]
    let all = true
    for (const o of parts) {
      const q = o.bb; b[0] = Math.min(b[0], q[0]); b[1] = Math.min(b[1], q[1]); b[2] = Math.max(b[2], q[2]); b[3] = Math.max(b[3], q[3])
      const [x, y] = view.toScreen((q[0] + q[2]) / 2, (q[1] + q[3]) / 2); if (x < 0 || y < 0 || x > view.W - cw || y > view.H - ch) all = false
    }
    if (!all) { wz.clear(); view.fit([b[0] - 400, b[1] - 400, b[2] + 400, b[3] + 400], 0.94, view.k, [cw, ch]) }   // never zoom in to do it
  },
  side: () => view.side,
  draw: () => draw(), changed: () => { if (mode === "build") render() }, say: t => say(t), toast: t => toast(t),
  noted: r => !!nui.on({ kind: 'part', part: r })?.length, storage: store,
})
const say = (t: string) => { statusLine.textContent = t }
let toastT = 0
/** A short message on the board that everyone can see (the status line is for screen readers). */
function toast(t: string, undo?: () => void) {
  const b = $('toast'); b.textContent = t; b.hidden = false; say(t)
  if (undo) {   // Undo for 8 seconds (a delete, a move, a note not saved)
    const u = el('button', 'lnk tundo', 'Undo'); u.onclick = () => { b.hidden = true; undo() }; b.append(' ', u)
  }
  b.setAttribute('aria-hidden', String(!undo))
  clearTimeout(toastT); toastT = window.setTimeout(() => { b.hidden = true }, undo ? 8000 : 5000)
}
/** The schematic pane. solo: a schematic shown on its own, with no board. */
let solo: string | null = null
const narrow = matchMedia('(max-width: 1099px)')
const sch = new SchUI({
  netName: n => model ? netText(model.data, n) : '',
  say, onSheet: () => syncHash(),
  onPart: ref => { const p = model?.parts.find(o => o.ref === ref); if (!p) return; boardTab(); openPart(p) },
  onNet: n => { if (!model) return; boardTab(); if (!st.sel.some(s => s.n === n)) toggle(n); else { render(); draw() } },
}, offline)
const vbox = $('v'), c3 = $<HTMLCanvasElement>('c3'), c3f = $<HTMLCanvasElement>('c3f')
/** Where a note's point is on screen in the view now shown, and whether it is on the far side or a face turned away. */
function anchorAt(a: Anchor): [number, number, boolean] | null {
  if (!model) return null
  if (a.kind === 'board') { if (in3d) return d3!.anchorScreen(a.x, a.y, d3!.side); const [x, y] = view.toScreen(a.x, a.y); return [x, y, false] }
  const o = model.parts.find(p => p.ref === a.part); if (!o) return null
  if (a.kind === 'part') {
    const b = boxOf(o.body), [x, y] = b ? [b.cx, b.cy] : centre(o)
    if (in3d) return d3!.anchorScreen(x, y, o.th ? d3!.side : o.side, d3!.bodies && b ? b.h : 0)
    const [X, Y] = view.toScreen(x, y); return [X, Y, !o.th && o.side !== view.side]
  }
  const d = o.pads.find(q => q.n === a.pin); if (!d) return null
  if (in3d) return d3!.anchorScreen(d.x, d.y, d.L === 2 ? d3!.side : d.L)
  const [X, Y] = view.toScreen(d.x, d.y); return [X, Y, d.L !== 2 && d.L !== view.side]
}
/** What a note would be attached to at a screen point: a pad, a part's body, the board point. */
function underNote(p: [number, number], touch = false): Under {
  if (!model) return { pad: null, part: null, spot: null }
  if (in3d) return d3!.under(...p)
  const pad = hitPad(model, view, ...p, touch ? 12 : 4, st.layers.copper), part = pad ? null : hitPart(model, view, ...p), [x, y] = view.toBoard(...p), q = model.box, g = 2000
  return { pad, part, spot: x > q[0] - g && x < q[2] + g && y > q[1] - g && y < q[3] + g ? [x, y] : null }
}
const nui = new NotesUI({
  model: () => model, box: vbox, tip, screenOf: anchorAt, under: p => underNote(p),
  partBox: ref => { const o = !in3d && model?.parts.find(x => x.ref === ref); if (!o) return null; const a = view.toScreen(o.bb[0], o.bb[1]), b = view.toScreen(o.bb[2], o.bb[3]); return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1])] },
  stem: () => in3d ? STEM_3D : STEM_2D,
  draw: () => draw(), render: () => { render() }, say, toast, hideTip: () => hideTip(), go: (o, d) => go(o, d),
  centre: (x, y) => { if (in3d) return; const [X, Y] = view.toScreen(x, y), [cw, ch] = covered(); wz.clear(); view.ox += (view.W - cw) / 2 - X; view.oy += (view.H - ch) / 2 - Y; draw() },
  focusBoard: () => (in3d ? c3 : cv).focus({ preventScroll: true }),
  lift: (p, y) => { if (!in3d && p[1] > y) { wz.clear(); view.oy -= p[1] - y + 10; draw() } },
  showNotes: () => showPane('n'),
})

// ---- the 3D view: made the first time it is opened; it shares st, part and the side with 2D
let d3: View3D | null = null, in3d = false, want3d = false, lib3: Promise<typeof import('./three3d')> | null = null
/** three.js comes with the 3D view in 3d.js: inside the offline file, fetched on the site the first time 3D is opened. */
function load3d() {
  lib3 ??= globalThis.ABV3D ? Promise.resolve(globalThis.ABV3D) : new Promise((ok, no) => {
    const sc = document.createElement('script'); sc.src = new URL('3d.js', document.baseURI).href
    sc.onload = () => globalThis.ABV3D ? ok(globalThis.ABV3D) : no(new Error('3d.js did not load'))
    sc.onerror = () => no(new Error('could not fetch 3d.js')); document.head.append(sc)
  })
  lib3.catch(() => { lib3 = null })   // try again next time
  return lib3
}
/** The last choice wins: switching back to 2D while 3d.js is still loading stays in 2D. */
async function use3d(on: boolean, quiet = false) {
  want3d = on
  if (on && !d3) {
    $('v3d').setAttribute('aria-busy', 'true'); say('Loading the 3D view…')
    let L: typeof import('./three3d')
    try { L = await load3d() } catch (e) { toast(`Could not load the 3D view (${(e as Error).message}). Check your connection and try again.`); return }
    finally { $('v3d').removeAttribute('aria-busy') }
    if (!d3) { d3 = make3d(L); d3.setOpacity(opacity.parts) }
    if (!want3d) return
  }
  set3d(on, quiet)
}
/** Shift (or Cmd) held on the last press: a click on another part then shows only what links it to the open part, in 2D and 3D. */
let held = false
addEventListener('pointerdown', e => { held = e.shiftKey || e.metaKey }, true)
const paired = (o: PartM) => held && !!part && o !== part
function make3d(L: typeof import('./three3d')) {
  return new L.View3D({
    palette: () => pal, state: () => st, part: () => part, say,
    fly: t => { const f = $('fly'); f.hidden = t == null; f.textContent = t ?? ''; document.body.classList.toggle('flying', t != null) },
    lost: () => { toast('The 3D view ran out of graphics memory and was closed. The 2D view works as before.'); want3d = false; set3d(false, true) },
    pad: (h, p, touch) => { if (mode === 'build') return build3d(h.part); if (paired(h.part)) return setMate(h.part); if (touch) { st.hover = h; showTip(p, h, h.net, true) } else if (h.part === part) choosePin(h, false); else if (h.net >= 0) toggle(h.net, h.part.ref); else showTip(p, h, h.net, false) },
    openPart: o => mode === 'build' ? build3d(o) : paired(o) ? setMate(o) : openPart(o),
    net: (n, p, click) => { if (mode === 'build' || (!click && (nui.hot || press))) return; if (click) { hideTip(); toggle(n) } else if (!tip.classList.contains('card')) showTip(p, null, n, false) },
    click: (p, touch) => clickFirst(p, touch),
    after: () => flags3d(),
    hover: (h, p) => {
      if (nui.hot || press) return   // a flag under the pointer has the tooltip
      if (!h) { if (!tip.classList.contains('card')) hideTip(); return }
      if (tip.classList.contains('card')) return   // an open card stays until closed
      if ('pads' in h) partTip(h, p)
      else showTip(p, h, h.net, false)
    },
  }, c3)
}
/** The note flags over the 3D view, on a canvas of their own, redrawn after each 3D frame. */
function flags3d() {
  if (!in3d || !d3) return
  const d = devicePixelRatio || 1, W = d3.W, H = d3.H
  if (c3f.width !== Math.round(W * d) || c3f.height !== Math.round(H * d)) { c3f.width = Math.round(W * d); c3f.height = Math.round(H * d) }
  const x = c3f.getContext('2d')!; x.setTransform(1, 0, 0, 1, 0, 0); x.clearRect(0, 0, c3f.width, c3f.height); x.setTransform(d, 0, 0, d, 0, 0)
  nui.drawFlags(x, W, H)
}
/** Build mode in 3D: a click on a part of a group chooses it, a second click ticks it. */
function build3d(o: PartM) {
  if (!build.groupOf(o.ref)) return say(`${o.ref} is not a part to place.`)
  if (o.ref === build.chosen) build.tick(o.ref); else build.choose(o.ref, false)
  showPane('d')
}
function set3d(on: boolean, quiet: boolean) {
  if (on && !d3!.ok) { if (!quiet) toast('The 3D view needs WebGL, which this browser has turned off or does not offer. The 2D view works as before.'); on = false }
  in3d = on; document.body.classList.toggle('d3', on); hideTip(); c3f.hidden = !on; nui.hot = null
  for (const i of ['oth', 'inn']) { const x = $<HTMLInputElement>(i); x.disabled = on; x.closest('label')?.classList.toggle('off', on) }   // 2D only
  $('v2d').setAttribute('aria-pressed', String(!on)); $('v3d').setAttribute('aria-pressed', String(on))
  if (on && model) { d3!.setOpen(true); d3!.useBoard(model); d3!.setSide(view.side, true); if (part) d3!.focus(part); if (!d3!.ring) toast('This board\'s outline does not close in the data, so 3D shows its bounding box instead.'); say('3D view. Drag to turn, scroll or pinch to zoom. Click a part or a pin.') }
  else { d3?.setOpen(false); if (!quiet) say('2D view.') }
  syncHash(); draw()
}

// ---- drawing
function draw() { if (in3d) { mini.update(); st.build = mode === 'build' && model ? build.draw() : null; d3!.update(); return } if (!raf) raf = requestAnimationFrame(frame) }
let last = 0
const wz = new WheelZoom()
const layers2d = new LayerCache(() => draw())   // the silkscreen and exposed metal, kept as bitmaps while the board moves
function frame(t: number) {
  raf = 0
  const z = wz.step(last ? Math.min(t - last, 100) : 16); last = z ? t : 0
  if (z) { const k = view.k; view.zoomAt(...z); if (view.k === k) wz.clear(); draw() }   // at a zoom limit, drop the rest
  st.build = mode === 'build' && model ? { ...build.draw(), cover: covered() } : null
  if (model && paint(cx, model, view, st, devicePixelRatio || 1, layers2d)) draw()
  mini.update(); remember()
}
/** The Layers opacity sliders, remembered in this browser. */
const opacity = loadOpacity(store())
let hadScreen: boolean | null = null   // whether the last board opened had a silkscreen (null: none opened yet)
let hadExposed: boolean | null = null   // and exposed metal
/** The copper layer switches (Layers > Copper layers), by layer number (0 top, 1 bottom, 2 and 3 inner): all on at first, kept
 *  from board to board in this visit and never across a reload, like the other layers. */
const copperOn = [true, true, true, true]
let boardCopper: number[] = []   // the copper layers this board has (copperLayers: with a four-layer board's inner layer the data lacks)
const CU_NAME = ['Top', 'Bottom', 'Inner 1', 'Inner 2'], CU_LONG = ['the top copper', 'the bottom copper', 'inner layer 1', 'inner layer 2']
/** One switch per copper layer the board has, top to bottom. */
function copperSwitches(d: BoardData) {
  const ls = copperLayers(d); boardCopper = ls.map(([L]) => L)
  $('cul').replaceChildren(...ls.map(([L, has]) => {
    const i = el('input', 'toggle toggle-xs toggle-primary'), lb = el('label', 'c'); i.type = 'checkbox'; i.id = 'cu' + L; i.checked = copperOn[L]
    i.onchange = () => { copperOn[L] = i.checked; readLayers() }
    lb.title = has ? `Show or hide ${CU_LONG[L]}: its tracks, copper areas and pads. Vias and through-hole pads stay while any layer is shown; a followed signal is hidden on it too`
      : `${CU_LONG[L][0].toUpperCase() + CU_LONG[L].slice(1)} is not in the source data: in 3D, with Layers apart, it is an empty sheet`
    lb.append(i, CU_NAME[L]); return lb
  }))
}
function readLayers() {
  const copper = boardCopper.length ? [0, 1, 2, 3].map(L => boardCopper.includes(L) && copperOn[L]) : undefined
  st.layers = { other: checked('oth'), inner: checked('inn'), pour: checked('pou'), silk: checked('sil'), labels: checked('lab'), screen: checked('scr'), exposed: checked('exp'), marks: checked('mrk'), op: opacity, copper }; markLegend(); draw()
}
/** Under the Ground and unconnected pins switch, while it is on: the two colours and how many pins each marks on this board. */
function markLegend() {
  const g = $('mlegend'); g.hidden = !st.layers.marks || !model; if (g.hidden) return
  const k = pinMarks(model!), row = (c: string, cross: boolean, t: string) => { const d = el('span', 'k'), i = el('i'); if (cross) { i.style.border = '2px solid ' + c } else i.style.background = c; d.append(i, t); return d }
  g.replaceChildren(row(GND_COLOUR, false, `Ground: ${pinCount(model!, k.gnd.length)}`),
    k.ncKnown ? row(NC_COLOUR, true, `Unconnected: ${pinCount(model!, k.nc.length)}`) : el('span', '', 'Unconnected: not marked, as connections here come only from the copper.'),
    el('span', '', k.unknown ? `${pinCount(model!, k.unknown)} with no known connection are not marked: unknown is not unconnected.` : 'Every pin has a known net.'))
}

// ---- panel: the part view when a part is open, else search results or the chosen signals
function render() {
  st.pair = null   // set again below while two parts are paired
  if (mode === 'build' || part) job = null   // a common job is Repair's start state
  if (!part || !mate) pairView = 0
  if (solo) { sch.renderSearch(out, search.value); syncHash(); return '' }
  if (!model || loading) return ''
  if (mode === 'build') { build.viewSide = view.side; build.render($('build'), search.value, notice); renderNotes(); syncHash(); return '' }
  let found = ''
  const thr = updateThrough()
  st.shared = null
  if (part) {
    if (mate === part) mate = null
    const pr = mate ? pair(model, part, mate, power) : null, s = pr ? pairStar(pr, withPower) : star(model, part, { power, withPower, pin: pinSel })
    if (!pr) pairView = 0
    st.pair = pr ? { nets: pairNets(pr, pal.sel), parts: [part, pr.b], view: pairView } : null
    st.star = starOn ? { from: part, s, hot: null } : null   // the next pointer move sets the hot line again
    const port = model.data.pinouts?.ports.find(q => q.ref === part!.ref)
    renderPart(out, model, part, st.sel, actions, notice, { s, on: starOn, withPower, pin: pinSel, prev: trail.at(-1)?.part.ref ?? null, allRows, colours: st.pair ? new Map(st.pair.nets.map(x => [x.n, x.c])) : undefined, view: pairView },
      { note: nui.partSection(part, null), port: portSection(part), sheet: schPart(part), portPins: port ? new Set(port.pins.map(q => q[0])) : undefined })
  } else {
    st.star = null
    if (job && (search.value.trim() || st.sel.length)) job = null
    if (job) { showJob(job); clr.disabled = !st.sel.length; renderNotes(); syncHash(); return '' }
    const on = openSignal(st.sel, openN)
    found = renderList(out, model, search.value, st.sel, actions, notice, openN,
      on == null ? null : { on: thruPref.on, depth: thruPref.depth, t: thr.get(on) ?? null, power: power.has(on) })
    if (!search.value.trim() && st.sel.length > 1) st.shared = shared(model, st.sel.map(s => s.n)).map(x => x.part)
    if (search.value.trim()) { const n = nui.searchSection(search.value); if (n) out.append(n) }
    startJobs(!search.value.trim() && !st.sel.length)   // under the guide
    if (!search.value.trim() && !st.sel.length) { const pl = portList(model); if (pl) out.append(pl) }
  }
  clr.disabled = !st.sel.length
  renderNotes()
  sch.highlight(part?.ref ?? null, st.sel)
  syncHash()
  return found
}
/** The Notes tab and the count on the Notes button. */
function renderNotes() {
  agentTab(); chatUi?.refresh()
  if (!nui.notes) { $('ncount').textContent = '0'; return }
  const n = nui.count(); $('ncount').textContent = String(n); $('nbtn').title = `Your ${n} note${n === 1 ? '' : 's'} on this board`
  nui.renderTab($('notes')); nui.renderLayers($('nsrcs'))
}
// ---- the panel: it slides over the board's right side when there is something to show, and closes again
const pane = $('pane'), paneOpen = () => document.body.classList.contains('pane'), wide = matchMedia('(min-width: 1100px)')
/** What the open panel covers of the board, in screen pixels: its width at the right, or its height on a phone. */
function covered(): [number, number] {
  if (!paneOpen() || wide.matches) return [0, 0]   // from 1100 px the panel is a column of its own, beside the board
  return matchMedia('(max-width: 760px)').matches ? [0, pane.offsetHeight] : [pane.offsetWidth, 0]
}
function showPane(tab?: Tab) {
  const was = paneOpen()
  document.body.classList.add('pane'); setTab(tab ?? tabNow())
  if (was) return
  $('pbtn').setAttribute('aria-pressed', 'true'); draw()
}
function hidePane() {
  if (!paneOpen()) return
  nui.commit(); document.body.classList.remove('pane'); for (const b of ['pbtn', 'nbtn', 'agentb']) $(b).setAttribute('aria-pressed', 'false'); draw()
  if (pane.contains(document.activeElement)) cv.focus({ preventScroll: true })
}
type Tab = 'd' | 'n' | 'a'
const tabNow = (): Tab => !$('notes').hidden ? 'n' : !$('agent').hidden ? 'a' : 'd'
function setTab(t: Tab) {
  for (const [id, x] of [['tabd', 'd'], ['tabn', 'n'], ['taba', 'a']]) $(id).setAttribute('aria-selected', String(t === x))
  out.hidden = t !== 'd' || mode === 'build'; $('build').hidden = t !== 'd' || mode !== 'build'; $('notes').hidden = t !== 'n'; $('agent').hidden = t !== 'a'
  $('nbtn').setAttribute('aria-pressed', String(t === 'n' && paneOpen())); $('agentb').setAttribute('aria-pressed', String(t === 'a' && paneOpen())); agentTab()
}
/** The Agent tab (connect your own agent), in the panel so that it never covers the board; for the board on screen. */
function agentTab() {
  const box = $('agent'), k = solo ? '' : meta?.id ?? ''; if (box.hidden || box.dataset.board === k) return   // drawn once a board, so its scroll and choice stay
  box.dataset.board = k; renderAgents($('agown'), solo || !meta ? null : { id: meta.id, name: meta.name }, say); openChat()
}
/** The chat (chat/ui.ts) comes in chat.js the first time the tab is opened. It stays as it is when another board is opened. */
let chat: Promise<void> | null = null, chatUi: { refresh(): void } | null = null
const signedIn = offline ? null : (() => { try { return takeReturn(new URL(location.href), sessionStorage) } catch { return null } })()   // back from OpenRouter: before anything reads the address
if (signedIn) history.replaceState(null, '', location.pathname + signedIn.hash)
function openChat() {
  if (offline || chat) return
  const box = $('chat'); box.replaceChildren(el('p', 'm', 'Loading the chat…'))
  chat = new Promise<void>((ok, no) => {
    const sc = document.createElement('script'); sc.src = new URL('chat.js', document.baseURI).href
    sc.onload = () => globalThis.ABVChat ? ok() : no(); sc.onerror = () => no(); document.head.append(sc)
  }).then(() => { chatUi = globalThis.ABVChat!.mountChat(box, chatHost, signedIn) })
  chat.catch(() => { chat = null; const b = el('button', 'btn btn-sm', 'Try again'); b.onclick = openChat; box.replaceChildren(el('p', 'm', 'Could not load the chat. Check your connection.'), b) })
}
const chatHost: ChatHost = {
  boards: () => boards, say: (t, seen) => seen ? toast(t) : say(t),
  open: () => meta && model && !solo && !loading ? { meta, model, part: part?.ref ?? null, pin: pinSel?.n ?? null, signals: st.sel.map(s => netLong(model!.data, s.n)) } : null,
  notes: () => nui.notes && proj && proj.board === meta?.id && !solo && !loading ? { project: proj.id, mine: nui.notes.active.id, list: shareable(nui.notes.everything(), nui.notes.active.id) } : null,
  show(l) {
    if (!meta || !model || solo || loading) return 'No board is open in the viewer.'
    if (l.sheet && sch.set && l.sheet > sch.set.pages.length) return `The schematic has ${sch.set.pages.length} sheets.`
    if (l.sheet && !l.part && !l.signals?.length) { openSch(true); sch.show(l.sheet - 1); return '' }   // the open part stays open
    applyLink({ ...l, ...in3d ? { view: '3d' as const } : {} }, [], !!l.signals?.length); showPane('a')
    return notice
  },
}
// ---- the minimap: at the top of the panel when zoomed in (nothing floats over the board). On by default except on a
// phone, where the panel is a sheet over the board with no room to spare; the choice is kept in this browser.
const MINI = 'abv-minimap', miniBox = $<HTMLInputElement>('minion')
miniBox.checked = minimapDefault((() => { try { return localStorage.getItem(MINI) } catch { return null } })(), matchMedia('(max-width: 760px)').matches)
const mini = new Minimap($('mini'), {
  model: () => solo ? null : model, view, moved: () => { wz.clear(); draw() },
  free: () => { const [cw, ch] = covered(); return [view.W - cw, view.H - ch] },
  allowed: () => miniBox.checked && !in3d && !loading && paneOpen() && !document.body.classList.contains('home'),
})
function setMini(on: boolean) {
  miniBox.checked = on; try { localStorage.setItem(MINI, on ? '1' : '0') } catch { /* not kept */ }
  draw(); say(on ? 'Minimap on: it shows at the top of the panel when you zoom in.' : 'Minimap off. Turn it on again under More.')
}
miniBox.onchange = () => setMini(miniBox.checked)
$('mmx').onclick = () => { setMini(false); toast('Minimap off. Turn it on again under More.') }
$('tabd').onclick = () => setTab('d'); $('tabn').onclick = () => setTab('n'); $('taba').onclick = () => setTab('a')
$('agentb').onclick = () => { if (atHome()) showAgents(); else if (paneOpen() && !$('agent').hidden) hidePane(); else { closeMenus(); showPane('a') } }
$('px').onclick = hidePane
$('pbtn').onclick = () => paneOpen() ? hidePane() : showPane()
$('nbtn').onclick = () => paneOpen() && !$('notes').hidden ? hidePane() : showPane('n')
/** Add a signal without touching the panel; a ninth drops the oldest. */
function select(n: number) {
  if (st.sel.some(s => s.n === n)) return
  if (st.sel.length === COLOURS.length) st.sel.pop()
  const own = st.pair?.nets.find(x => x.n === n)?.c   // a signal of the pair keeps the colour it is drawn in
  st.sel.unshift({ n, c: own && !st.sel.some(s => s.c === own) ? own : pal.sel.find(c => !st.sel.some(s => s.c === c))! }); openN = n
}
/** Show or drop a signal; `ref` is the part whose pin was clicked, so the schematic opens by that part. */
function toggle(n: number, ref?: string) {
  if (!model || loading) return
  const i = st.sel.findIndex(s => s.n === n), name = netLong(model.data, n)
  if (i >= 0) { st.sel.splice(i, 1); say(`Removed signal ${name}.`); if (lastPad?.n === n) lastPad = null }
  else { select(n); if (ref) lastPad = { ref, n }; say(`Showing signal ${name}, ${pinCount(model, model.nets[n].pins.length)}.`); if (sch.open && !part && !sch.revealNet(n, ref) && ref) sch.reveal(ref) }
  notice = ''; search.value = ''; render(); draw()
  if (i < 0) showPane('d')
}
/** Show a part in the panel. A new part starts with all its pins and without power and ground. */
function showPart(p: PartM, focus = false) {
  if (p !== part) { pinSel = mate = null; withPower = false; allRows = false }
  part = p; render(); draw()
  say(`${p.ref}, ${valueText(p.val)}, ${pinCount(model!, p.pads.length)}, connected to ${st.star?.s.dests.length ?? 0} parts.`)
  if (focus) out.querySelector<HTMLElement>('h2')?.focus()
}
/** Open a part from another one (a list row or a line), remembering where we were so Back returns there. */
function openPart(p: PartM) {
  hideTip()
  if (part && p !== part) trail.push({ part, pin: pinSel, k: view.k, ox: view.ox, oy: view.oy, side: view.side })
  else if (!part) trail = []
  search.value = ''; showPane('d'); go(p); showPart(p, true)
  if (sch.open && sch.reveal(p.ref)) syncHash()
}
/** The board's ports, shown when nothing is chosen, each opening its connector with its pinout. */
function portList(m: Model): Node | null {
  const ps = m.data.pinouts?.ports; if (!ps?.length) return el('p', 'm', 'No port pinouts for this board yet.')
  const d = el('div', 'ports'); d.append(el('h2', '', 'Ports (' + ps.length + ')'))
  for (const p of ps) {
    const b = el('button', 'r'); b.append(el('span', '', p.ref), el('span', '', p.name))
    b.onclick = () => { const o = m.parts.find(q => q.ref === p.ref); if (o) { actions.go(o); actions.openPart(o) } }
    d.append(b)
  }
  return d
}
/** The open part's port drawing and pin list, when pinouts/*.yaml describes it. */
let portView: PortView = 'face'
function portSection(p: PartM): Node | null {
  const all = model?.data.pinouts, port = all?.ports.find(q => q.ref === p.ref)
  if (!all || !port) return null
  return renderPort(port, all, p.pads, portView, pinSel?.n ?? null, {
    pin: n => { const d = p.pads.find(q => q.n === n); if (d) actions.pin(p, d); else say(`${pinLabel(model!, n)} has no pad on this board.`) },
    joins: n => { const d = p.pads.find(q => q.n === n); return d && d.net >= 0 ? joinsText(model!.data, d.net, { ref: p.ref, pin: n }) : null },
    view: v => { portView = v; render(); say(v === 'face' ? 'Showing the port as seen looking in.' : 'Showing the port from behind.') },
  })
}
const both = (a: Node | null, b: Node | null) => { if (!a) return b; if (!b) return a; const d = el('div'); d.append(a, b); return d }
/** "On the schematic: sheet 3, 7" for a part or a signal, each sheet a button that opens it there. */
function sheetLine(hits: Hit[] | undefined, go: (sheet: number) => void, what: string) {
  if (!sch.ix || !sch.meta) return null
  const p = el('p', 'shl'), sure = sch.ix.sheetsOf(hits?.filter(h => h.exact)), maybe = sch.ix.sheetsOf(hits).filter(n => !sure.includes(n))
  if (!sure.length && !maybe.length) { p.textContent = `Not found on the ${sch.meta.title} schematic.`; return p }
  const add = (ns: number[], possible: boolean) => {
    for (const n of ns.slice(0, 12)) { const b = el('button', 'lnk' + (possible ? ' maybe' : ''), 'sheet ' + (n + 1)); b.setAttribute('aria-label', `Show ${what} on sheet ${n + 1}${possible ? ', a possible match' : ''}`); b.onclick = () => go(n); p.append(b) }
  }
  if (sure.length) { p.append('On the schematic: '); add(sure, false) }
  if (maybe.length) { p.append(sure.length ? '; possibly: ' : 'Possibly on the schematic (check it): '); add(maybe, true) }
  return p
}
function schPart(p: PartM) {
  const h = sch.ix?.parts.get(p.ref)
  return sheetLine(h, n => { openSch(true); const w = h!.find(x => x.page === n)!; sch.show(n, w.i); syncHash() }, p.ref)
}
function closePart() { part = pinSel = mate = null; trail = []; notice = ''; search.value = ''; hideTip(); render(); draw() }   // the panel stays, with the board's overview
function backPart() {
  if (mate) return setMate(null)   // from a pair, back to all of the open part's connections
  const t = trail.pop(); if (!t) return closePart()
  showPart(t.part, true); pinSel = t.pin; render()
  wz.clear(); setSide(t.side); view.k = t.k; view.ox = t.ox; view.oy = t.oy; draw()
}
function setSide(s: 0 | 1) {
  view.setSide(s); if (in3d) d3!.setSide(s); if (mode === 'build' && build.sideOnly) render(); $('top').setAttribute('aria-pressed', String(!s)); $('bot').setAttribute('aria-pressed', String(!!s)); syncHash(); draw()
}
function fit() { if (model) { wz.clear(); view.fit(model.box); if (in3d) d3!.reset(); draw() } }
/** Bring a part (and a pin) into view. With star lines on, the view takes in its most connected parts too, so the lines can be seen. */
function go(o: PartM, d?: PadM) {
  if (!o.th) setSide(o.side)
  sized()   // the panel may have just opened beside the board: fit to the board's new width, not the old one
  const q = partBox(o), m = 800, b: Box = [q[0] - m, q[1] - m, q[2] + m, q[3] + m]
  if (starOn && model) for (const t of star(model, o, { power, withPower: false, pin: d }).dests.slice(0, 8)) {
    const c = d ? t.pads[0] : null, [x, y] = c ? [c.x, c.y] : centre(t.part)
    b[0] = Math.min(b[0], x - m); b[1] = Math.min(b[1], y - m); b[2] = Math.max(b[2], x + m); b[3] = Math.max(b[3], y + m)
  }
  wz.clear(); view.fit(b, 0.9, 0.6, covered()); if (in3d) d3!.focus(o)
  st.flash = { q: d ? [d.x - d.w / 2, d.y - d.h / 2, d.x + d.w / 2, d.y + d.h / 2] : q, t: performance.now() }; draw()
}
/** A part's whole extent: its pads, its body and its outline (a connector's housing reaches past its pins). */
function partBox(o: PartM): Box {
  const b: Box = [...o.bb], add = (x: number, y: number) => { b[0] = Math.min(b[0], x); b[1] = Math.min(b[1], y); b[2] = Math.max(b[2], x); b[3] = Math.max(b[3], y) }
  if (o.body) { const [x0, y0, x1, y1, x2, y2] = o.body; add(x0, y0); add(x1, y1); add(x2, y2); add(x0 + x2 - x1, y0 + y2 - y1) }
  for (const a of o.outlines) for (let i = 0; i + 1 < a.length; i += 2) add(a[i], a[i + 1])
  return b
}
/** Show only the connections between the open part and o, with both in view; null shows all of the open part's again. */
function setMate(o: PartM | null) {
  if (!model || !part || o === part) return
  mate = o; pinSel = null; hideTip(); render()
  if (o) {
    const a = partBox(part), b = partBox(o), g = 800
    sized(); wz.clear(); view.fit([Math.min(a[0], b[0]) - g, Math.min(a[1], b[1]) - g, Math.max(a[2], b[2]) + g, Math.max(a[3], b[3]) + g], 0.9, 0.6, covered())
    const n = st.star?.s.pair?.rows.filter(r => !r.power).length ?? 0
    say(`${part.ref} and ${o.ref}: ${n} shared signal${n === 1 ? '' : 's'}.`)
  } else say(`All of ${part.ref}'s connections.`)
  draw(); out.querySelector<HTMLElement>('h2')?.focus()
}
const PAIR_SAY = ['Showing the whole board.', 'Other parts hidden; the copper stays.', 'Only the two parts and the traces between them.']
/** Narrow the star to a pin of the open part and follow its signal; choosing the same pin again undoes both. */
function choosePin(d: PadM, move: boolean) {
  if (!model) return
  if (pinSel === d) {
    pinSel = null; const i = st.sel.findIndex(s => s.n === d.net); if (i >= 0) st.sel.splice(i, 1)
    render(); draw(); say(`${pinLabel(model!, d.n)} no longer chosen; showing all ${model!.pin}s.`); return
  }
  pinSel = d; if (d.net >= 0) select(d.net)
  notice = ''; render()
  if (move) go(d.part, d); else draw()
  out.querySelector('.r.cur')?.scrollIntoView({ block: 'nearest' })
  say(`${pinLabel(model, d.n)}${d.net < 0 ? ', no known connection' : ' (' + netLong(model.data, d.net, { ref: d.part.ref, pin: d.n }) + ')'}: connected to ${st.star?.s.dests.length ?? 0} parts.`)
}
const refocus = (sel: string) => out.querySelector<HTMLElement>(sel)?.focus()
const actions: PanelActions = {
  go, toggle, openPart, pair: setMate,
  pin: (_p, d) => { choosePin(d, true); refocus('.r.cur') },
  back: backPart, close: closePart,
  starLines: on => { starOn = on; render(); draw(); refocus('#stl') },
  starPower: on => { withPower = on; render(); draw(); refocus('#stp'); say(`Connected to ${st.star?.s.dests.length ?? 0} parts.`) },
  allPins: () => { pinSel = null; render(); draw(); refocus('#stl') },
  allRows: () => { allRows = true; render(); refocus('#out .r.st:nth-of-type(13)') },
  hot: o => { if (st.star && st.star.hot !== o) { st.star.hot = o; draw() } },
  pairView: v => { pairView = v; render(); draw(); refocus(`#out [data-pv="${v}"]`); say(PAIR_SAY[v]) },
  noted: (ref, pin) => { const h = nui.on(pin == null ? { kind: 'part', part: ref } : { kind: 'pin', part: ref, pin }); return h ? h[0].status ?? true : false },
  notePin: (o, d) => nui.quick(null, {}, { kind: 'pin', part: o.ref, pin: d.n }),
  openSignal: n => { openN = n; render(); out.querySelector<HTMLElement>(`.pill[data-n="${n}"] .pb`)?.focus(); say(`${model ? netLong(model.data, n) : ''}: ${pinCount(model!, model!.nets[n].pins.length)}.`) },
  sheets: n => { const h = sch.ix?.nets.get(n); return sheetLine(h, k => { openSch(true); const w = h!.find(x => x.page === k)!; sch.show(k, w.i); syncHash() }, model?.data.nets[n] ?? '') },
  sheetAt: ([k, x, y]) => sch.ix && sch.meta ? () => { openSch(true); sch.showAt(k, x, y); syncHash() } : null,
  boardName: () => meta?.name ?? model?.data.id ?? '',
  through: (on, depth) => {
    const was = document.activeElement?.id === 'thrud' ? '#thrud' : '#thru'
    thruPref = { on, depth }; setThroughPref(store(), thruPref); render(); draw(); refocus(on ? was : '#thru')
    const n = model && openSignal(st.sel, openN), t = n != null ? st.thru : null
    say(on ? `Following through series parts, ${depth === 1 ? 'one part' : depth + ' parts'} deep${t ? `: ${t.nets.length} net${t.nets.length === 1 ? '' : 's'} beyond` : ''}.` : 'No longer following through series parts.')
  },
}

// ---- links in the address (#board=a4000&part=U152&signal=_KBRST&side=bottom)
let written = ''
/** Write the shown state into the address. If the address changed since the last write (a pasted link, back or
 *  forward) and its hashchange has not been handled yet, leave it: overwriting it would lose the link. */
function syncHash() {
  if (atHome() || (written && location.hash !== written)) return
  const sheet = sch.open && sch.set ? sch.page + 1 : undefined
  if (solo) { written = formatHash({ schematic: solo, sheet }); if (location.hash !== written) history.replaceState(null, '', written); written = location.hash; return }
  if (!meta || !model || loading) return
  const names = model.data.nets
  written = formatHash({ board: meta.id, part: part?.ref, with: mate?.ref, pin: pinSel?.n, signals: [...st.sel].reverse().map(s => names[s.n]), side: view.side, sheet, view: in3d ? '3d' : undefined, ...mode === 'build' ? { mode: 'build' as const, group: build.group?.key, part: build.chosen ?? undefined, with: undefined, pin: undefined, signals: [] } : {} })
  if (location.hash !== written) history.replaceState(null, '', written)
  written = location.hash   // as the browser keeps it
  remember()
}
const lower = (s: string) => s.toLowerCase()
const findBoard = (id: string) => boards.find(b => lower(b.id) === lower(id))
function findNet(m: Model, name: string) {
  const i = m.data.nets.indexOf(name); if (i >= 0) return i
  const all = m.data.nets.flatMap((n, j) => lower(n) === lower(name) ? [j] : [])
  return all.length === 1 ? all[0] : -1      // a case-insensitive match only when it is unambiguous
}
/** Show what a link points at. Unknown parts and signals are named, never guessed. */
function applyLink(l: LinkState, notes: string[] = [], replace = false, keep = false) {
  if (!model || !meta || loading) return
  if (l.mode === 'build' || (keep && mode === 'build')) {   // a board picked from the list keeps build mode; a link says its own
    setMode('build', true)
    if (l.group) { if (build.groups.some(g => g.key === l.group)) build.openGroup(l.group); else { build.openGroup(null); notes.push(`No group ${l.group} on ${meta.name}.`) } }
    else if (!keep) build.openGroup(null)
    if (l.part) { const o = model.parts.find(x => lower(x.ref) === lower(l.part!)); if (o && build.groupOf(o.ref)) build.choose(o.ref, true); else notes.push(`Part ${l.part} not found among the parts to place on ${meta.name}.`) }
    if (l.side != null) setSide(l.side)
    if (l.view === '3d' && !in3d) use3d(true, true)
    notice = notes.join(' '); showPane('d'); render(); draw(); if (notice) say(notice)
    return
  }
  if (mode === 'build') setMode('repair', true, false)
  if (replace) st.sel = []
  for (const name of l.signals ?? []) { const i = findNet(model, name); if (i < 0) notes.push(`Signal ${name} not found on ${meta.name}.`); else select(i) }
  let p: PartM | undefined
  if (l.part) { p = model.parts.find(o => lower(o.ref) === lower(l.part!)); if (!p) notes.push(`Part ${l.part} not found on ${meta.name}.`) }
  pinSel = null
  if (p && l.pin) { pinSel = p.pads.find(d => lower(d.n) === lower(l.pin!)) ?? null; if (!pinSel) notes.push(`${pinLabel(model, l.pin)} not found on ${p.ref}.`) }
  let w: PartM | undefined
  if (p && l.with) { w = model.parts.find(o => lower(o.ref) === lower(l.with!)); if (!w) notes.push(`Part ${l.with} not found on ${meta.name}.`) }
  notice = notes.join(' ')
  part = p ?? null; mate = w && w !== p ? w : null
  trail = []
  if (p || notice || st.sel.length) showPane('d')   // what the link points at is shown, not hidden behind a closed panel
  if (p) go(p, pinSel ?? undefined)
  if (l.side != null) setSide(l.side)
  if (l.view === '3d' && !in3d) use3d(true, true); else if (replace && !l.view && in3d) use3d(false, true)   // a board picked from the list keeps the view
  if (l.sheet && !offline) { openSch(true); sch.show(l.sheet - 1) } else if (p && sch.open) sch.reveal(p.ref)
  render(); draw()
  if (notice) say(notice)
}

// ---- projects: one per physical board, each with its own notes, ticks, followed signals and view (project.ts)
const memKV = (() => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) } })()
const projects = new Projects(store() ?? memKV)
let proj: ProjectMeta | null = null
const projSel = $<HTMLSelectElement>('proj')
/** Work in project p on the board that is open: its notes, its ticks, its "through series parts" setting. */
function useProject(p: ProjectMeta) {
  proj = p; projects.setCurrent(p.id)
  nui.open(p.board, p.scope); if (model) build.open(p.board, model, p.scope)
  thruPref = p.followed?.through ?? throughPref(store())
  applyPcb(p.pcb, recolourSignals); renderProjects()   // whoever calls draws next
}
/** What a project puts back when it is chosen: its followed signals, side, 2D or 3D and mode (the zoom is set after). */
function linkOf(p: ProjectMeta): LinkState {
  const v = p.view
  return { board: p.board, signals: p.followed?.signals ?? [], ...v ? { side: v.side, view: v.dim === '3d' ? '3d' as const : undefined, mode: v.mode === 'build' ? 'build' as const : undefined } : {} }
}
let rememberT = 0
/** Keep where the open project is: soon after a change, or now (before leaving it). */
function remember(now = false) {
  if (!now) { if (!rememberT) rememberT = window.setTimeout(() => remember(true), 400); return }
  clearTimeout(rememberT); rememberT = 0
  if (!proj || !model || !meta || loading || solo || atHome() || proj.board !== meta.id) return
  const [x, y] = view.toBoard(view.W / 2, view.H / 2), names = model.data.nets
  const followed = { signals: mode === 'build' ? proj.followed?.signals ?? [] : [...st.sel].reverse().map(s => names[s.n]), through: { ...thruPref } }
  const v = { dim: in3d ? '3d' as const : '2d' as const, side: view.side, k: view.k, x: Math.round(x), y: Math.round(y), mode }
  if (!Number.isFinite(v.k) || !Number.isFinite(x) || !Number.isFinite(y)) return
  proj = { ...proj, followed, view: v }; projects.update(proj.id, { followed, view: v })
}
addEventListener('pagehide', () => { nui.commit(); remember(true); keepPlace() })   // a note being written is saved, as on a board switch
document.addEventListener('visibilitychange', () => { if (document.hidden) { remember(true); keepPlace() } })   // a phone may drop a hidden tab with no pagehide
// ---- what a refresh brings back (resume.ts)
const tabStore = () => { try { return sessionStorage } catch { return null } }
const SWITCHES = ['oth', 'inn', 'pou', 'exp', 'scr', 'sil', 'lab', 'mrk', 'not', 't3parts'], LISTS = ['out', 'build', 'notes', 'agent', 'home']
const copperBoxes = () => [...$('cul').querySelectorAll('input')].map(i => i.id)
let placeKept = false   // not before the last visit's place is back: a second refresh while it loads must not lose it
function keepPlace() {
  if (!placeKept || (loading && !atHome())) return   // loading is on until the first board is open
  const scroll = Object.fromEntries(LISTS.map(i => [i, $(i).scrollTop]).filter(([, y]) => y)) as Record<string, number>
  if (atHome()) return resume.save(tabStore(), { hash: location.hash, scroll, preview: hp.meta?.id })
  const [x, y] = view.toBoard(view.W / 2, view.H / 2), n = model && openN != null ? model.data.nets[openN] : undefined
  resume.save(tabStore(), {
    hash: location.hash, project: proj?.id, view: solo ? undefined : { k: view.k, x, y }, cam: in3d ? d3?.camera() : undefined,
    on: Object.fromEntries([...SWITCHES, ...copperBoxes()].map(i => [i, checked(i)])), at: { t3apart: $<HTMLInputElement>('t3apart').value },
    pane: paneOpen(), tab: tabNow(), info: info.open, signal: n, star: starOn, starPower: withPower, allRows, portBack: portView === 'back',
    trail: trail.map(t => ({ part: t.part.ref, pin: t.pin?.n, k: t.k, ox: t.ox, oy: t.oy, side: t.side })),
    search: search.value, sheet: sch.open ? sch.where() : undefined, scroll,
  })
}
/** Put back what was on screen before a refresh, on top of what the address has already opened. */
async function backToPlace(r: resume.Resume) {
  const scrolls = () => requestAnimationFrame(() => { for (const [i, y] of Object.entries(r.scroll ?? {})) if (LISTS.includes(i)) $(i).scrollTop = y })
  if (atHome()) { const b = r.preview && findBoard(r.preview); if (b) hp.show(b); scrolls(); return }
  const flip = (i: string, v: string | boolean, ev: string) => {
    const e = document.getElementById(i) as HTMLInputElement | null; if (!e || (typeof v === 'boolean' ? e.checked === v : e.value === v)) return
    if (typeof v === 'boolean') e.checked = v; else e.value = v
    e.dispatchEvent(new Event(ev))
  }
  if (!solo) {
    if (in3d || want3d) await use3d(true, true)
    for (const i of [...SWITCHES, ...copperBoxes()]) if (i in (r.on ?? {})) flip(i, r.on![i], 'change')
    if (r.at?.t3apart) flip('t3apart', r.at.t3apart, 'input')
  }
  if (r.pane) showPane(r.tab); else if (r.pane === false) hidePane()
  info.open = !!r.info; size()
  if (model && !solo) {
    const m = model, at = (ref: string) => m.parts.find(o => o.ref === ref)
    starOn = r.star !== false; withPower = !!r.starPower; allRows = !!r.allRows; portView = r.portBack ? 'back' : 'face'   // from behind stays from behind: the pins are mirrored
    const n = r.signal == null ? -1 : m.data.nets.indexOf(r.signal); if (st.sel.some(s => s.n === n)) openN = n
    trail = (r.trail ?? []).flatMap(t => { const p = at(t.part); return p ? [{ part: p, pin: p.pads.find(d => d.n === t.pin) ?? null, k: t.k, ox: t.ox, oy: t.oy, side: t.side }] : [] })
    if (r.search && !part) search.value = r.search
    render()
    if (r.view) { wz.clear(); view.k = r.view.k; view.ox = view.W / 2 - r.view.x * view.k * view.sx; view.oy = view.H / 2 - r.view.y * view.k }
    if (in3d && r.cam) d3!.setCamera(r.cam)
    draw()
  }
  scrolls()
  if (r.sheet) { await sheetsIn; sch.goBack(r.sheet) }
}
addEventListener('storage', e => { if (e.key === 'abv-projects') { renderProjects(); applyPcb(proj?.pcb, onTheme) } })   // another tab made, renamed or deleted one
/** Does a board's default project hold anything? Only then is it listed (every board opened has one). */
const holds = (p: ProjectMeta) => { if (p.pcb) return true; try { const kv = store(); return !!kv?.getItem(notesKey(p.board, p.scope)) || !!kv?.getItem(buildKey(p.board, p.scope)) } catch { return false } }
/** The board colour controls (More menu): what the open project has, or the theme's. Off without an open board. */
const pcbSel = $<HTMLSelectElement>('pcb')
pcbSel.add(new Option('From the theme', '')); for (const [id, name] of PCBS) pcbSel.add(new Option(name, id)); pcbSel.add(new Option('My colours', 'own'))
function renderPcb(on = !pcbSel.disabled) {
  const id = pcbId(proj?.pcb), c = proj?.pcb ?? fromTheme(base)
  pcbSel.options[pcbSel.length - 1].hidden = pcbSel.options[pcbSel.length - 1].disabled = id !== 'own'
  pcbSel.value = id; pcbSel.disabled = !on
  for (const i of $('pcbc').querySelectorAll('input')) { i.disabled = !on; const v = c[i.dataset.k as keyof PcbColours]; if (i.value !== v) i.value = v }
}
/** The project picker: every project, grouped by board, and the actions. Names are set as text, never as HTML. */
function renderProjects() {
  const all = projects.list(), cur = proj && all.find(p => p.id === proj!.id)
  if (proj && cur) proj = { ...cur, followed: proj.followed, view: proj.view }
  projSel.replaceChildren()
  if (!proj) { const o = new Option('No project open', ''); o.disabled = true; projSel.add(o) }
  for (const b of boards) {
    const ps = all.filter(p => p.board === b.id && (p.scope !== '' || p.id === proj?.id || holds(p))); if (!ps.length) continue
    const g = document.createElement('optgroup'); g.label = b.name
    for (const p of ps) g.append(new Option(p.name, p.id, false, p.id === proj?.id))
    projSel.append(g)
  }
  projSel.value = proj?.id ?? ''
  $('projn').textContent = proj?.name ?? 'Project'
  $('projb').title = proj ? `Project: ${proj.name} (${findBoard(proj.board)?.name ?? proj.board}). Its own notes, build ticks and view.` : 'Projects: one physical board each, with its own notes, build ticks and view'
  const on = !!proj && !!meta && proj.board === meta.id && !atHome()
  for (const i of ['pnew', 'pren', 'pdel', 'psave']) $<HTMLButtonElement>(i).disabled = !on
  renderPcb(on)
}
/** Open a project from the picker: its board, where it was left. At the start page this is a step Back undoes. */
function openProject(id: string) {
  const p = projects.get(id); if (!p) return renderProjects()
  closeMenus()
  if (atHome()) { history.pushState(null, '', formatHash({ board: p.board })); written = location.hash }
  return open(p.board, {}, false, p.id)
}
projSel.onchange = () => { if (projSel.value) openProject(projSel.value) }
/** The name box under the picker, for New and Rename. */
let pform: 'new' | 'rename' | null = null
function askName(what: 'new' | 'rename') {
  if (!proj || !meta) return
  pform = what; $('pask').hidden = true; $('pform').hidden = false
  const n = $<HTMLInputElement>('pname'); n.value = what === 'rename' ? proj.name : ''; $('pok').textContent = what === 'new' ? 'Create' : 'Rename'
  n.placeholder = what === 'new' ? `For example: Peter's ${meta.name}, no video` : ''; n.focus(); n.select()
}
function nameDone(ok: boolean) {
  const n = $<HTMLInputElement>('pname'), what = pform; pform = null; $('pform').hidden = true
  if (!ok || !what || !proj || !meta) return
  if (what === 'rename') { const was = proj.name, now = projects.rename(proj.id, n.value); proj = { ...proj, name: now }; renderProjects(); if (now !== was) toast(`Project renamed to "${now}".`); return }
  remember(true); nui.commit()
  const p = projects.create(n.value.trim() || `${meta.name}, new`, meta.id)
  useProject(p); remember(true); render(); draw(); closeMenus()
  toast(`New project "${p.name}": its own notes and build ticks, starting empty.`)
}
$('pnew').onclick = () => askName('new'); $('pren').onclick = () => askName('rename')
$('pok').onclick = () => nameDone(true); $('pcancel').onclick = () => nameDone(false)
$('pname').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); nameDone(true) } else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); nameDone(false); $('pnew').focus() } }
$('pdel').onclick = () => {
  if (!proj || !meta) return
  const p = proj, a = $('pask'), y = el('button', 'btn btn-sm btn-error', 'Delete'), n = el('button', 'btn btn-sm', 'Keep')
  $('pform').hidden = true; pform = null
  a.replaceChildren(el('span', '', `Delete "${p.name}" with its ${nui.count()} notes and ${build.progress?.placed().size ?? 0} ticks? Save it first to keep a copy.`), y, n); a.hidden = false; n.focus()
  n.onclick = () => { a.hidden = true; $('pdel').focus() }
  y.onclick = () => {
    a.hidden = true; nui.commit(); projects.remove(p.id); proj = null
    useProject(projects.forBoard(meta!.id, meta!.name)); render(); draw(); closeMenus()
    toast(`Project "${p.name}" deleted. Now in "${proj!.name}".`)
  }
}
$('psave').onclick = () => {
  if (!proj) return
  nui.commit(); remember(true)
  const d = projects.dataOf(proj.id); if (!d) return
  const name = fileName(proj.name), a = el('a'); a.href = URL.createObjectURL(new Blob([writeProject(d)], { type: 'application/json' })); a.download = name; a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000); closeMenus()
  toast(`Saved "${proj.name}" as ${name}.`)
}
const pfile = $<HTMLInputElement>('pfile')
$('popen').onclick = () => pfile.click()
pfile.onchange = () => { const f = pfile.files?.[0]; pfile.value = ''; if (f) openProjectFile(f) }
/** An .abv file opened or dropped: always a new project, never merged into one that exists. Nothing changes if it is refused. */
async function openProjectFile(f: File) {
  closeMenus()
  let p: ProjectMeta
  try {
    if (!boards.length) throw new Error('The board list is not loaded yet. Try again in a moment.')
    if (f.size > MAX_PROJECT_FILE) throw new Error('This file is too large to be a project file (over 5 MB).')
    p = projects.add(readProject(await f.text(), boards.map(b => b.id)))
  } catch (e) { toast(`Could not open ${f.name}: ${(e as Error).message}`); return }
  renderProjects()
  if (atHome()) { history.pushState(null, '', formatHash({ board: p.board })); written = location.hash }
  await open(p.board, {}, false, p.id)
  if (proj?.id !== p.id || !model) return
  const n = nui.count(), off = nui.notes?.everything().filter(([x]) => !where(x, model!)).length ?? 0, ticks = build.progress?.placed().size ?? 0
  toast(`Opened "${p.name}" as a new project: ${n} note${n === 1 ? '' : 's'}, ${ticks} part${ticks === 1 ? '' : 's'} ticked.` + (off ? ` ${off} note${off === 1 ? ' is' : 's are'} on a part or pin not on this board; kept and marked "not on this board".` : '') + (notice ? ' ' + notice : ''))
}
// drop an .abv file anywhere on the page to open it
const dropping = (e: DragEvent) => !!e.dataTransfer && [...e.dataTransfer.types].includes('Files')
addEventListener('dragover', e => { if (dropping(e)) { e.preventDefault(); e.dataTransfer!.dropEffect = 'copy'; document.body.classList.add('dropping') } })
addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('dropping') })
addEventListener('drop', e => {
  document.body.classList.remove('dropping')
  if (!dropping(e)) return
  e.preventDefault(); const f = e.dataTransfer!.files[0]; if (f) openProjectFile(f)
})

// ---- loading a board
async function openSolo(id: string, l: LinkState) {
  leaveHome()
  nui.commit(); hideTip(); solo = id; meta = null; model = null; part = pinSel = null; st.sel = []; loading = false
  document.body.classList.add('solo'); pick.value = 'sch:' + id; $('kind').textContent = 'Schematic only'
  $('infob').replaceChildren(el('div', '', 'Schematic only: no open board layout for this machine yet.'))
  openSch(true); search.value = ''; render(); renderProjects()
  await sch.useSet(id, l.sheet ? l.sheet - 1 : undefined)   // the sheet applies to this set, not the one on screen
  if (solo !== id) return
  if (!l.sheet) sch.fit()
  render(); say(`${sch.meta?.title ?? id} schematic loaded.`)
}
let sheetsIn: Promise<unknown> = Promise.resolve()   // the open board's sheets are loaded
/** pid: open the board in this project and put it back where it was left; otherwise in the board's last-used project. */
async function open(id: string, l: LinkState = {}, keep = false, pid?: string) {
  if (l.schematic || id.startsWith('sch:')) return openSolo(l.schematic ?? id.slice(4), l)
  if (solo) { solo = null; document.body.classList.remove('solo'); openSch(false) }
  const notes: string[] = []
  remember(true)   // the project being left keeps where it was
  leaveHome()
  let m = findBoard(id)
  if (m) try { localStorage.setItem('abv-last', m.id) } catch { /* not kept */ }
  if (!m) { m = boards[0]; notes.push(`Board ${id} not found; showing ${m.name}.`); l = {}; pid = undefined }   // never apply another board's part or signals
  pick.value = m.id; loading = true; nui.commit(); hideTip(); clr.disabled = true
  out.replaceChildren(el('p', 'm', `Loading ${m.name}…`)); say(`Loading ${m.name}.`)
  let data: BoardData | typeof STALE
  try { data = await latest(loadBoard(m.id)) }
  catch (e) {
    loading = false
    const why = `Could not load ${m.name} (${(e as Error).message}). Check your connection and try again.`
    if (meta && model) { pick.value = meta.id; notice = why; render() }   // keep the board that is on screen, under its own name
    else out.replaceChildren(el('p', 'm notice', why))
    showPane('d')
    say(why); return
  }
  if (data === STALE) return
  meta = m; renderInfo($('infob'), m); $('kind').textContent = m.kind
  $('copper').hidden = !data.copper_only; $('copper').replaceChildren(...data.copper_only ? [el('span', 'lg', COPPER_ONLY), el('span', 'ph', COPPER_SHORT)] : [])   // never claim a missing line means no connection
  model = models.get(m.id) ?? buildModel(data); models.set(m.id, model)
  $('mrkt').textContent = `Ground and unconnected ${model.pin}s`; $('opnt').textContent = pinsTitle(model)   // a Sprint board has pads
  {   // the printed silkscreen, on when the board has one; then its footprint outlines are part of it and start off
    // set only when this board differs from the last in having one, so a choice made in Layers stays from board to board
    const has = !!data.silkscreen && data.silkscreen[0].length + data.silkscreen[1].length > 0, scr = $('scr') as HTMLInputElement
    scr.disabled = !has; scr.parentElement!.title = has ? 'The silkscreen as printed, from the board\'s Gerbers' : 'No silkscreen in the source data'
    if (has !== hadScreen) { scr.checked = has; ($('sil') as HTMLInputElement).checked = !has; hadScreen = has }
    const hx = !!data.exposed && data.exposed[0].length + data.exposed[1].length > 0, exp = $('exp') as HTMLInputElement   // the same for exposed metal
    exp.disabled = !hx; exp.parentElement!.title = hx ? 'Bare metal where the solder mask is open (not the pads), from the board\'s Gerbers' : 'No solder mask layers in the source data'
    if (hx !== hadExposed) { exp.checked = hx; hadExposed = hx }
    copperSwitches(data)
    readLayers()
  }
  st.sel = []; st.hover = st.flash = st.star = null; search.value = ''; part = pinSel = mate = null; loading = false; keptRepair = null; lastPad = null
  job = null; jobsHidden = false
  power = new Set(data.power ?? [])
  const pj = (pid ? projects.get(pid) : undefined) ?? projects.forBoard(m.id, m.name)
  useProject(pj)
  const forBoard = m.id
  const netParts = model.nets.map(x => [...new Set(x.pins.map(d => d.part.ref))])
  sheetsIn = sch.useBoard(m.schematic ?? null, data.nets, model.parts.map(p => p.ref), netParts).then(linked => {
    if (meta?.id !== forBoard || loading) return
    if (sch.open && part && !linked) sch.reveal(part.ref)
    render()
  })
  if (in3d) d3!.useBoard(model)
  fit(); say(`${m.name} loaded.`)
  if (pid && pj.id === pid) l = { ...l, ...linkOf(pj) }
  applyLink(l, notes, false, keep)
  if (pid && pj.id === pid && pj.view?.dim === '2d') {   // back where it was left: the same zoom, the same spot in the middle
    const v = pj.view; if (in3d) use3d(false, true)
    wz.clear(); view.k = v.k; view.ox = view.W / 2 - v.x * view.k * view.sx; view.oy = view.H / 2 - v.y * view.k; draw()
  }
}

// ---- the pin card (hover with a mouse; a tap on touch, with a button to follow the signal)
/** Hide the tooltip or card. A note being written stays until it is saved or cancelled. */
function hideTip() { tip.style.display = 'none'; tip.classList.remove('card', 'note') }
function showTip(p: [number, number], h: PadM | null, net: number, card: boolean) {
  if (!model) return
  const name = net < 0 ? (h && disputeText(model.data, h.part.ref, h.n)) || 'no known connection' : netLong(model.data, net, h ? { ref: h.part.ref, pin: h.n } : undefined)   // no net in the data is unknown, not proof of none
  const v = net < 0 ? undefined : voltsOn(model, net), ev = v ? [el('div', 'm volts', 'Expected: ' + voltShort(v))] : []
  if (h) {
    tip.replaceChildren(el('b', '', refText(model.data, h.part.ref) + ' ' + model!.pin + ' ' + h.n), el('div', '', name), ...ev)
    const st_ = net >= 0 && sheetText(model.data, h.part.ref, h.n); if (st_) tip.append(el('div', 'm', st_))
    if (h.part.val) tip.append(el('div', 'm', h.part.val + ', ' + sideOf(h)))
    const nt = nui.on({ kind: 'pin', part: h.part.ref, pin: h.n }); if (nt) tip.append(el('div', 'ntext', '⚑ ' + nt[0].text.slice(0, 200)))
    if (!card) tip.append(el('div', 'm', nt ? 'N: add to the note' : 'N: add a note'))
  }
  else tip.replaceChildren(el('b', '', name), ...ev)
  if (card && net >= 0) {
    const on = st.sel.some(s => s.n === net), b = el('button', 'btn btn-sm', on ? 'Remove signal' : 'Follow signal')
    b.onclick = () => {
      toggle(net, h?.part.ref); hideTip()
      const [, ch] = covered()   // a phone: the panel sheet must not hide the pin just tapped
      if (!in3d && ch && p[1] > view.H - ch - 40) { wz.clear(); view.oy -= p[1] - (view.H - ch) / 2; draw() }
    }; tip.append(b)
  }
  if (card && h) {
    const nt = nui.on({ kind: 'pin', part: h.part.ref, pin: h.n }), b = el('button', 'btn btn-sm', nt ? 'Edit note' : 'Add note')
    b.onclick = () => { hideTip(); nui.quick(null, {}, { kind: 'pin', part: h.part.ref, pin: h.n }) }; tip.append(b)
  }
  tip.classList.toggle('card', card); tip.style.display = 'block'
  tip.style.left = Math.max(6, Math.min(p[0] + 14, view.W - tip.offsetWidth - 6)) + 'px'
  tip.style.top = Math.max(6, Math.min(p[1] + 14, view.H - tip.offsetHeight - 6)) + 'px'
}

/** What a part is, in one line, while the mouse is over its body in 2D or 3D: a passive's value without opening it. */
function partTip(o: PartM, p: [number, number]) {
  tip.classList.remove('card', 'note')
  tip.replaceChildren(el('b', '', refText(model!.data, o.ref)), ` ${valueText(o.val)} · ${pinCount(model!, o.pads.length)} · ${o.th ? 'through-hole' : o.side ? 'bottom' : 'top'}${o.body ? ` · about ${(o.body[6] / 100).toFixed(1)} mm tall (estimated)` : ''}`)
  placeTip(p)
}
/** The card for a star line: which part it goes to and the signals they share. */
function showLineTip(p: [number, number], d: StarDest, card: boolean) {
  if (!model || !part) return
  const names = d.nets.map(n => netText(model!.data, n)), more = names.length > 12 ? ` and ${names.length - 12} more` : ''
  tip.replaceChildren(el('b', '', refText(model.data, part.ref) + ' → ' + refText(model.data, d.part.ref)), Object.assign(el('div', 'm', valueText(d.part.val)), { title: cleanValue(d.part.val) ? '' : NO_VALUE_WHY }),
    el('div', '', `${names.length} signal${names.length === 1 ? '' : 's'}: ${names.slice(0, 12).join(', ')}${more}`))
  if (card) {
    const b = el('button', 'btn btn-sm', 'Open ' + d.part.ref); b.onclick = () => openPart(d.part); tip.append(b)
    if (!mate) { const c = el('button', 'btn btn-sm', 'Only these'); c.title = `Only the connections between ${part.ref} and ${d.part.ref}`; c.onclick = () => setMate(d.part); tip.append(c) }
  }
  tip.classList.toggle('card', card); tip.style.display = 'block'
  tip.style.left = Math.max(6, Math.min(p[0] + 14, view.W - tip.offsetWidth - 6)) + 'px'
  tip.style.top = Math.max(6, Math.min(p[1] + 14, view.H - tip.offsetHeight - 6)) + 'px'
}
const lineAt = (p: [number, number], tol = 5) => st.star && part ? hitLine(st.star.s, part, view, ...p, tol) : null
/** While star lines are shown, a line wins over pins of parts it doesn't touch. */
const inStar = (o: PartM) => !st.star || o === part || st.star.s.dests.some(d => d.part === o)
/** What is under the pointer. Mouse: a pad, then a trace, then a star line, so traces can still be followed with a part open.
 *  Touch: a pad, then a line, then a trace; a tap only shows a card, and lines are hard to hit with a finger otherwise. */
function under(p: [number, number], touch: boolean) {
  const m = model!, l = lineAt(p, touch ? 12 : 4)
  let h = hitPad(m, view, ...p, touch ? 12 : 4, st.layers.copper)
  // a line wins only near a pad, never on it: a click right on a pad follows that pad's signal (it used to open the
  // line's part instead, and zoom out to it, when no track of the pad ran under the pointer)
  if (h && l && !inStar(h.part) && hitPad(m, view, ...p, 0, st.layers.copper) !== h) h = null
  // between a part's pins its body wins over a track running under it: a click there opens the part, as in 3D
  let o = h || l ? null : hitPart(m, view, ...p)
  if (o && st.pair?.view && !st.pair.parts.includes(o)) o = null   // the other parts are hidden
  let n = h ? h.net : o || (l && touch) ? -1 : hitTrack(m, view, ...p, st.layers.copper)
  if (st.pair?.view === 2 && n >= 0 && !(h && st.pair.parts.includes(h.part)) && !st.pair.nets.some(x => x.n === n) && !st.sel.some(x => x.n === n)) { h = null; n = -1 }   // copper not drawn
  return { h, n, l: h || (n >= 0 && !touch) ? null : l, o }
}

function placeTip(p: [number, number]) {
  tip.style.display = 'block'
  tip.style.left = Math.max(6, Math.min(p[0] + 14, view.W - tip.offsetWidth - 6)) + 'px'
  tip.style.top = Math.max(6, Math.min(p[1] + 14, view.H - tip.offsetHeight - 6)) + 'px'
}
/** Right-click in 2D: a quick note on what is under the pointer (3D keeps right-drag for moving the board). */
cv.addEventListener('contextmenu', e => {
  if (!model || loading) return
  e.preventDefault(); hideTip()
  const p = pos(e as unknown as PointerEvent), f = nui.flagAt(p)
  if (f) return nui.press(f)
  nui.quick(p, { shift: e.shiftKey, alt: e.altKey })
})

// ---- notes on the board: flags win over what is under them; drag a flag to attach its note elsewhere; long-press or
// double-click for a quick note (design 2026-12-19-quick-notes-design.md)
/** The mouse pointer over the board, for N. */
let ptr: [number, number] | null = null
/** A press on a flag: a click opens it, a drag (touch: after a long-press) moves it. */
let press: { f: Flag; p: [number, number]; id: number; armed: boolean; dragging: boolean; cancelled: boolean; timer: number } | null = null
/** A finger held still on the board: a quick note after half a second. t: when it went down (the event's timeStamp). */
interface LongPress { p: [number, number]; id: number; t: number; timer: number }
let lp: LongPress | null = null
/** The long-press that opened the card, until its finger lifts: back() puts the board where it was (the card docks).
 *  up: its pointerup came, so the touchend that follows ends it. Touch only: lp exists only for a finger. */
let lpDone: { id: number; t: number; up: boolean; back: () => void } | null = null
/** The long-press took this touch: the tap that ends it does nothing else. */
let swallow = false
const onBoard = (t: EventTarget | null) => t === cv || t === c3
const bpos = (e: PointerEvent): [number, number] => { const r = (in3d ? c3 : cv).getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
const notesOn = () => !!model && !loading && mode === 'repair' && !atHome() && !solo
vbox.addEventListener('pointerdown', e => {
  if (e.pointerType === 'touch') lpDone = null   // a new finger: the last long-press is over
  if (!onBoard(e.target) || !notesOn()) return
  const p = bpos(e), touch = e.pointerType === 'touch'
  if (lp) { clearTimeout(lp.timer); lp = null }   // a second finger: a pinch, not a long-press
  const f = e.button === 0 && e.isPrimary ? nui.flagAt(p, touch) : null
  if (f) {   // the flag wins over the pin, part or line under it
    e.stopPropagation(); e.preventDefault(); vbox.setPointerCapture(e.pointerId)
    press = { f, p, id: e.pointerId, armed: !touch, dragging: false, cancelled: false,
      timer: touch ? window.setTimeout(() => { if (press && !press.cancelled) { press.armed = true; navigator.vibrate?.(15); say('Now drag the note to a pin, a part or a spot.') } }, 400) : 0 }
    return
  }
  if (touch && e.isPrimary && !nui.drag) {
    const me: LongPress = { p, id: e.pointerId, t: e.timeStamp, timer: 0 }
    // after the half second, let input already waiting (a late lift) be handled first: a frame, or 50 ms at most
    me.timer = window.setTimeout(() => afterInput(() => {
      if (lp !== me) return
      lp = null; swallow = true; hideTip()
      const v = { k: view.k, ox: view.ox, oy: view.oy }
      nui.quick(p)
      lpDone = { id: me.id, t: me.t, up: false, back: () => { if (!in3d) { view.k = v.k; view.ox = v.ox; view.oy = v.oy; draw() } } }
    }), LONG_PRESS_MS)
    lp = me
  }
}, true)
/** Run f once input waiting now has been handled: at the next frame, or after 50 ms if no frame comes. */
function afterInput(f: () => void) { let done = false; const go = () => { if (!done) { done = true; f() } }; requestAnimationFrame(go); setTimeout(go, 50) }
/** The finger of a long-press lifts. Its own times say whether it was held long enough: a short tap whose lift was
 *  handled late (a busy phone) closes the card again and stays a tap. */
function lpUp(e: PointerEvent) {
  const d = lpDone; if (!d || e.pointerId !== d.id) return
  if (wasTap(d.t, e.timeStamp)) { lpDone = null; swallow = false; if (nui.editing) nui.closeCard(); d.back() }
  else d.up = true
}
// After a long-press the browser sends mouse events for the lifted finger, which would move the focus from the note's
// text box to the board (and close the phone's keyboard). Cancelling the touchend stops them; focusing the box here, in
// the finger's own event, lets iOS show the keyboard. Touch only: mouse and trackpad send no touch events.
vbox.addEventListener('touchend', e => {
  const d = lpDone; if (!d || !d.up) return
  lpDone = null; e.preventDefault()
  const ta = document.getElementById('qte') as HTMLTextAreaElement | null
  if (ta && ta.isConnected && document.activeElement !== ta) ta.focus({ preventScroll: true })
}, { capture: true, passive: false })
vbox.addEventListener('touchcancel', () => { lpDone = null }, true)
vbox.addEventListener('pointermove', e => {
  if (press && e.pointerId === press.id) {
    e.stopPropagation()
    const p = bpos(e), d = Math.hypot(p[0] - press.p[0], p[1] - press.p[1])
    if (press.dragging) nui.dragTo(p)
    else if (press.armed && d > 5) press.dragging = nui.startDrag(press.f, p)
    else if (!press.armed && d > 10) { press.cancelled = true; clearTimeout(press.timer) }
    return
  }
  if (lp && e.pointerId === lp.id) { const p = bpos(e); if (Math.hypot(p[0] - lp.p[0], p[1] - lp.p[1]) > 8) { clearTimeout(lp.timer); lp = null } }
  if (!onBoard(e.target)) return
  if (e.pointerType !== 'touch') ptr = bpos(e)
  if (e.buttons || e.pointerType === 'touch' || !notesOn() || tip.classList.contains('card')) return
  const p = bpos(e)
  if (nui.hover(nui.flagAt(p), p)) { e.stopPropagation(); (e.target as HTMLElement).style.cursor = 'pointer'; if (st.hover) { st.hover = null; draw() } }
}, true)
vbox.addEventListener('pointerup', e => {
  if (lp && e.pointerId === lp.id) { clearTimeout(lp.timer); lp = null }
  lpUp(e)
  if (!press || e.pointerId !== press.id) return
  const pr = press; press = null; clearTimeout(pr.timer); e.stopPropagation()
  if (pr.dragging) nui.endDrag(true)
  else if (!pr.cancelled) { hideTip(); nui.press(pr.f) }
}, true)
vbox.addEventListener('pointercancel', e => {
  if (lp && e.pointerId === lp.id) { clearTimeout(lp.timer); lp = null }
  if (lpDone && e.pointerId === lpDone.id) lpDone = null
  if (press && e.pointerId === press.id) { clearTimeout(press.timer); press = null; nui.endDrag(false) }
}, true)
vbox.addEventListener('pointerleave', () => { ptr = null; if (nui.hot) { nui.hot = null; draw() } })
/** A double-click (mouse) is a quick note on what the first click was on. The first click has acted already (followed a
 *  signal, opened a part): that is put back, so a double-click never changes the followed signals or the panel. */
let lastClick: { t: number; p: [number, number]; a: Anchor | null; back: () => void } | null = null
function clickFirst(p: [number, number], touch: boolean): boolean {
  if (swallow) { swallow = false; return true }
  if (nui.placing && in3d) { hideTip(); nui.place(p); return true }
  if (touch || !model || mode !== 'repair') { lastClick = null; return false }
  const now = performance.now(), l = lastClick
  if (l && now - l.t < 450 && Math.hypot(p[0] - l.p[0], p[1] - l.p[1]) < 8) { lastClick = null; l.back(); nui.quick(null, {}, l.a); return true }
  lastClick = { t: now, p, a: anchorOf(underNote(p), {}), back: snapshot() }
  return false
}
/** How the board and panel are now, to put back. */
function snapshot() {
  const sel = st.sel.map(x => ({ ...x })), was = { pinSel, openN, part, mate, trail: [...trail], k: view.k, ox: view.ox, oy: view.oy, open: paneOpen(), notice }
  return () => {
    st.sel = sel; ({ pinSel, openN, part, mate, notice } = was); trail = was.trail
    if (!in3d) { view.k = was.k; view.ox = was.ox; view.oy = was.oy }
    render(); if (!was.open) hidePane(); draw()
  }
}
/** N: a note on what is under the pointer; with the pointer off the board, on the chosen pin, the open part, or the middle. */
function noteKey(shift: boolean, alt: boolean) {
  if (ptr) return nui.quick(ptr, { shift, alt })
  if (part && pinSel && !alt) return nui.quick(null, {}, shift ? { kind: 'part', part: part.ref } : { kind: 'pin', part: part.ref, pin: pinSel.n })
  if (part && !alt) return nui.quick(null, {}, { kind: 'part', part: part.ref })
  nui.quick([view.W / 2, view.H / 2], { alt: true })
}
/** 1, 2, 3: OK, Bad, Check on what is under the pointer (the flag there first); off the board, the chosen pin or part. */
function statusKey(s: Status) {
  if (ptr) return nui.statusKey(s, ptr)
  if (part && pinSel) return nui.statusKey(s, null, {}, { kind: 'pin', part: part.ref, pin: pinSel.n })
  if (part) return nui.statusKey(s, null, {}, { kind: 'part', part: part.ref })
  say('Point at a pin, a part or the board, then press 1 for OK, 2 for Bad or 3 for Check.')
}
addEventListener('keydown', e => {
  if (nui.drag && e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); if (press) { clearTimeout(press.timer); press = null } nui.endDrag(false); return }
  const t = e.target as HTMLElement
  if (typesText(t.tagName, (t as HTMLInputElement).type) || t.isContentEditable || t.closest?.('#sp, dialog') || !notesOn()) return
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'z' && nui.undo.size) { e.preventDefault(); nui.undoLast(); return }
  if (e.code === 'KeyN' && !e.ctrlKey && !e.metaKey) { e.preventDefault(); e.stopImmediatePropagation(); noteKey(e.shiftKey, e.altKey) }
  const sk = !e.ctrlKey && !e.metaKey && !e.altKey ? statusOfKey(e.key) : null
  if (sk) { e.preventDefault(); e.stopImmediatePropagation(); statusKey(sk) }
}, true)

addEventListener('storage', e => {   // another tab ticked parts on this board
  if (build.progress && e.key === build.progress.key) { build.progress.reload(); if (mode === 'build') render(); draw() }
})
addEventListener('storage', e => {   // another tab saved notes for this board
  if (nui.notes && e.key === nui.notes.key) { nui.notes.reload(); if (!nui.editing) render(); draw() }
})

// ---- input on the board
/** Build mode: the part under the pointer. A part of the open group wins inside its drawn box (at least 16 px). */
function buildHit(p: [number, number]): PartM | null {
  if (!model) return null
  if (build.group) {   // what is drawn on top wins: parts still to place, then the nearest centre
    const placed = build.progress!.placed(); let best: PartM | null = null, bd = Infinity, bu = false
    for (const r of build.group.refs) {
      const o = build.part(r); if (!o || !(o.th || o.side === view.side)) continue
      const a = view.toScreen(o.bb[0], o.bb[1]), b = view.toScreen(o.bb[2], o.bb[3])
      const [l, t, rr, bb] = minBox(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1]))
      if (p[0] < l - 3 || p[0] > rr + 3 || p[1] < t - 3 || p[1] > bb + 3) continue
      const u = !placed.has(r), dd = Math.hypot(p[0] - (l + rr) / 2, p[1] - (t + bb) / 2)
      if ((u && !bu) || (u === bu && dd < bd)) { best = o; bd = dd; bu = u }
    }
    if (best) return best
  }
  const o = partAt(model, ...view.toBoard(...p), view.side, 8 / view.k)
  return o && build.groupOf(o.ref) ? o : null
}
const inBar = (p: [number, number]) => mode === 'build' && !!buildBar && p[0] >= buildBar[0] && p[0] <= buildBar[2] && p[1] >= buildBar[1] && p[1] <= buildBar[3]
const pt = new Map<number, [number, number]>(); let mv = 0, pd = 0
const pos = (e: PointerEvent | WheelEvent): [number, number] => { const r = cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top] }
const zoom = (x: number, y: number, f: number) => { view.zoomAt(x, y, f); draw() }
cv.onpointerdown = e => { cv.setPointerCapture(e.pointerId); pt.set(e.pointerId, pos(e)); if (pt.size === 1) mv = 0; pd = 0 }
cv.onpointermove = e => {
  if (!model || loading) return
  const p = pos(e), o = pt.get(e.pointerId)
  if (!o) {
    if (tip.classList.contains('card')) return
    if (mode === 'build') { hideTip(); cv.style.cursor = buildHit(p) || inBar(p) ? 'pointer' : nui.placing ? 'copy' : ''; return }
    const { h, l, o: body } = under(p, false)
    if (h !== st.hover) { st.hover = h; draw() }
    actions.hot(l?.part ?? null)
    h ? showTip(p, h, h.net, false) : l ? showLineTip(p, l, false) : body ? partTip(body, p) : hideTip()
    cv.style.cursor = nui.placing ? 'copy' : l ? 'pointer' : ''
    return
  }
  pt.set(e.pointerId, p)
  if (pt.size === 2) { const [a, b] = [...pt.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); if (pd) { wz.clear(); zoom((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, d / pd) } pd = d; mv = 99 }
  else { mv += Math.abs(p[0] - o[0]) + Math.abs(p[1] - o[1]); if (mv > 4) { view.ox += p[0] - o[0]; view.oy += p[1] - o[1]; hideTip(); draw() } }
}
cv.onpointerup = e => {
  if (e.pointerType === 'mouse' && e.button !== 0) { pt.delete(e.pointerId); return }   // right-click is the note menu, not a click
  if (pt.delete(e.pointerId) && mv <= 4 && !pt.size && model && !loading) {
    const p = pos(e), touch = e.pointerType === 'touch'
    if (nui.placing) { hideTip(); nui.place(p, { shift: e.shiftKey, alt: e.altKey }); pd = 0; return }
    if (clickFirst(p, touch)) { pd = 0; return }
    if (mode === 'build') {
      if (inBar(p)) { setSide(view.side ? 0 : 1); pd = 0; return }
      const o = buildHit(p)
      if (o) { if (o.ref === build.chosen) build.tick(o.ref); else build.choose(o.ref, false); showPane('d') }
      pd = 0; return
    }
    const { h, n, l, o } = under(p, touch)
    if (jobClick(!!(h || n >= 0 || l || o))) { pd = 0; return }
    if (touch) {
      if (l) { actions.hot(l.part); showLineTip(p, l, true) }
      else if (h || n >= 0) { st.hover = h; showTip(p, h, n, true); draw() } else if (o) { hideTip(); openPart(o) } else { hideTip(); actions.hot(null); if (st.hover) { st.hover = null; draw() } }
    }
    else if (part && (e.shiftKey || e.metaKey) && (h?.part ?? o ?? l?.part) && (h?.part ?? o ?? l?.part) !== part) setMate((h?.part ?? o ?? l?.part)!)   // only what links the two
    else if (h && h.part === part) choosePin(h, false)   // a pin of the open part narrows its star, as in the list
    else if (n >= 0) toggle(n, h?.part.ref)
    else if (l) openPart(l.part)
    else if (o) openPart(o)   // opens it, and finds it in the schematic when that is open
  }
  pd = 0
}
cv.onpointercancel = e => { pt.delete(e.pointerId) }
cv.onpointerleave = e => { if (e.pointerType !== 'touch' && !tip.classList.contains('card')) { hideTip(); actions.hot(null) } if (e.pointerType !== 'touch' && st.hover) { st.hover = null; draw() } }
const wsort = new WheelSort()
cv.addEventListener('wheel', e => {
  e.preventDefault()
  const g = wsort.gesture(e.deltaX, e.deltaY, e.deltaMode, e.ctrlKey, view.H, e.timeStamp)   // a trackpad swipe moves the board, as in 3D
  if ('pan' in g) { wz.clear(); view.ox -= g.pan[0]; view.oy -= g.pan[1]; hideTip(); draw(); return }
  const f = wz.add(...pos(e), e.deltaY, e.deltaMode, e.ctrlKey, view.H); f ? zoom(...pos(e), f) : draw()
}, { passive: false })

// ---- common jobs (jobs.ts, jobsui.ts): one-click starting points in the start state, drawn like a pair's view
const jobActs: JobActions = { open: id => openJob(id), close: () => closeJob(), openPart: o => { job = null; openPart(o) } }
const jobColours = (v: JobView) => new Map(v.nets.map((n, i) => [n, v.def.id === 'black' ? pal.sel[i % pal.sel.length] : pal.sel[0]]))
function startJobs(start: boolean) {
  if (start && !wasStart) jobsHidden = false
  wasStart = start
  if (start && !jobsHidden && model && mode === 'repair') renderJobList(out, jobsFor(model), jobActs)
}
function showJob(v: JobView) {
  const c = jobColours(v)
  st.pair = { nets: v.nets.map(n => ({ n, c: c.get(n)! })), parts: v.parts.map(x => x.part), view: 1, area: v.area, round: v.area ? NEAR : undefined }
  st.shared = v.parts.map(x => x.part)
  renderJob(out, model!, v, c, jobActs)
}
function openJob(id: JobId) {
  if (!model) return
  const r = jobsFor(model).find(x => x.ok && x.view.def.id === id); if (!r?.ok) return
  const v = r.view
  if (id === 'recap') {   // a tick list in Build mode; closing it goes back to Repair
    setMode('build')
    build.focus('Recap', 'Electrolytic capacitors', v.parts.map(x => x.part.ref), new Map(v.parts.map(x => [x.part.ref, x.note])), () => { if (mode === 'build') setMode('repair') })
    say(`Recap: ${v.parts.length} electrolytic capacitors to tick off as you replace them.`); return
  }
  job = v; hideTip(); showPane('d'); render()
  const b: Box = v.area ? [...v.area] : [Infinity, Infinity, -Infinity, -Infinity]
  for (const { part: o } of v.parts) { b[0] = Math.min(b[0], o.bb[0]); b[1] = Math.min(b[1], o.bb[1]); b[2] = Math.max(b[2], o.bb[2]); b[3] = Math.max(b[3], o.bb[3]) }
  if (!in3d) { wz.clear(); view.fit([b[0] - 300, b[1] - 300, b[2] + 300, b[3] + 300], 0.94, 1e9, covered()) }
  draw(); out.querySelector<HTMLElement>('h2')?.focus({ preventScroll: true })
  say(`${v.def.title}: ${v.parts.length} parts marked, the others hidden.`)
}
function closeJob() { if (!job) return; job = null; render(); draw(); out.querySelector<HTMLElement>(`.jobr`)?.focus({ preventScroll: true }); say('Back to the whole board.') }
/** A click on the board: the start list goes, and an open job ends. True when the click was on nothing, so it did only that. */
function jobClick(hit: boolean): boolean {
  if (mode !== 'repair') return false
  jobsHidden = true
  if (!job) { if (!part && !st.sel.length && !search.value.trim()) render(); return false }
  job = null; render(); draw(); if (hit) return false   // a tap on touch only shows a card: the panel must not keep the job
  say('Back to the whole board.'); return true
}

// ---- keys
const PAN = 80
cv.addEventListener('keydown', e => {
  const d: Record<string, [number, number]> = { ArrowLeft: [PAN, 0], ArrowRight: [-PAN, 0], ArrowUp: [0, PAN], ArrowDown: [0, -PAN] }
  if (d[e.key]) { e.preventDefault(); view.ox += d[e.key][0]; view.oy += d[e.key][1]; draw() }
})
addEventListener('keydown', e => {
  const te = e.target as HTMLElement
  if (typesText(te.tagName, (te as HTMLInputElement).type, true) || te.isContentEditable || e.ctrlKey || e.metaKey || e.altKey || $<HTMLDialogElement>('aboutd').open || $<HTMLDialogElement>('helpd').open) return
  if (e.key === '?') { e.preventDefault(); return showHelp() }
  if (atHome()) return
  if (e.key === 'Escape' && $('stip').classList.contains('card')) { $('stip').style.display = 'none'; $('stip').classList.remove('card'); return }
  if ((e.target as HTMLElement).closest('#sp') || solo) { if (e.key === '/') { e.preventDefault(); (solo ? search : $('sfind')).focus() } else if (e.key === '0') sch.fit(); else if (e.key === '+' || e.key === '=') sch.zoomAt(sch.W / 2, sch.H / 2, 1.4); else if (e.key === '-') sch.zoomAt(sch.W / 2, sch.H / 2, 1 / 1.4); return }
  if (in3d) {   // the 3D view has its own keys; the 2D ones that would act on the hidden flat view do nothing
    if (e.key === 'r') return d3!.rotate()
    if (e.key === 'R') return d3!.rotate(-1)
    const pan: Record<string, [number, number]> = { ArrowLeft: [-0.1, 0], ArrowRight: [0.1, 0], ArrowUp: [0, 0.1], ArrowDown: [0, -0.1] }
    if (pan[e.key]) { e.preventDefault(); return d3!.pan(...pan[e.key]) }
    if (e.key === 'l') return d3!.layFlat()
    if (e.key === '+' || e.key === '=') return d3!.dolly(1 / 1.4)
    if (e.key === '-' || e.key === '_') return d3!.dolly(1.4)
  }
  if (mode === 'build' && !nui.placing) {
    if (e.key === ' ' && build.chosen && !(e.target as HTMLElement).closest('button, summary, a, input, [tabindex]:not(canvas)')) { e.preventDefault(); return build.space() }
    if (e.key === '[' || e.key === ']') return build.step(e.key === ']' ? 1 : -1)
    if (e.key === 'Escape' && build.group && !tip.classList.contains('card')) return build.openGroup(null)
  }
  if (e.key === 'f') setSide(view.side ? 0 : 1)
  else if (e.key === '0') fit()
  else if (e.key === '+' || e.key === '=') zoom(view.W / 2, view.H / 2, 1.4)
  else if (e.key === '-' || e.key === '_') zoom(view.W / 2, view.H / 2, 1 / 1.4)
  else if (e.key === '/') { e.preventDefault(); search.focus() }
  else if (e.key === '[' || e.key === ']') nui.step(e.key === ']' ? 1 : -1)
  else if (e.key === 'Escape') { if (nui.placing) nui.togglePlace(false); else if (nui.card.open) nui.closeCard(true); else if (tip.classList.contains('card')) { hideTip(); actions.hot(null) } else if (part) backPart(); else if (job) closeJob(); else if (paneOpen()) hidePane() }
})
search.addEventListener('keydown', e => {
  const first = (mode === 'build' ? $('build') : out).querySelector<HTMLButtonElement>('.r')
  if (e.key === 'Enter') { e.preventDefault(); first?.click() }
  else if (e.key === 'ArrowDown' && first) { e.preventDefault(); first.focus() }
  else if (e.key === 'Escape') { e.preventDefault(); search.value = ''; notice = ''; render() }
})
out.addEventListener('keydown', e => {
  const rows = [...out.querySelectorAll<HTMLButtonElement>('.r')], i = rows.indexOf(document.activeElement as HTMLButtonElement)
  if (i < 0) return
  if (e.key === 'ArrowDown' && rows[i + 1]) { e.preventDefault(); rows[i + 1].focus() }
  if (e.key === 'ArrowUp') { e.preventDefault(); (rows[i - 1] ?? search).focus() }
  if (e.key === 'Escape') { e.preventDefault(); search.focus() }
})
addEventListener('hashchange', () => {
  if (location.hash === written) return
  written = location.hash   // taken in: from here the app writes the address again
  const l = parseHash(location.hash)
  if (l.schematic) { if (l.schematic !== solo) open('sch:' + l.schematic, l); else if (l.sheet) sch.show(l.sheet - 1); return }
  if (!l.board) { showHome(); return }
  if (atHome() || loading || solo || (l.board && findBoard(l.board)?.id !== meta?.id)) open(l.board ?? boards[0].id, l)
  else applyLink(l, [], true)
})

// ---- header and buttons
pick.onchange = () => {
  closeMenus()
  if (atHome()) { history.pushState(null, '', pick.value.startsWith('sch:') ? formatHash({ schematic: pick.value.slice(4) }) : formatHash({ board: pick.value })); written = location.hash }   // Back returns to the start page
  open(pick.value, {}, true)
}
$('top').onclick = () => setSide(0); $('bot').onclick = () => setSide(1)
$('zin').onclick = () => zoom(view.W / 2, view.H / 2, 1.4)
$('zout').onclick = () => zoom(view.W / 2, view.H / 2, 1 / 1.4)
$('zfit').onclick = fit
clr.onclick = () => { st.sel = []; search.value = ''; notice = ''; render(); draw(); say('All signals cleared.') }
search.oninput = () => {
  if (search.value.trim()) showPane('d'); if (solo) { render(); return } if (loading) return
  if (mode === 'build') { const r = search.value.trim().toLowerCase(), o = r && model?.parts.find(x => x.ref.toLowerCase() === r); if (o && build.groupOf(o.ref)) build.choose(o.ref, true); else render(); return }
  notice = ''; part = pinSel = null; trail = []; const found = render(); if (found) say(found) }
for (const i of ['oth', 'inn', 'pou', 'exp', 'scr', 'sil', 'lab', 'mrk']) $(i).onchange = readLayers
$('not').onchange = () => { nui.setShown(checked('not')) }
for (const [id, k] of [['opt', 'tracks'], ['opp', 'parts'], ['opn', 'pins']] as const) {   // Layers: how strongly each is drawn
  const r = $<HTMLInputElement>(id); r.value = String(Math.round(opacity[k] * 100))
  r.oninput = () => { opacity[k] = +r.value / 100; saveOpacity(store(), opacity); readLayers(); d3?.setOpacity(opacity.parts) }
}
$('nadd').onclick = () => nui.togglePlace()
$('placex').onclick = () => nui.togglePlace(false)
$('pnexp').onclick = () => { closeMenus(); nui.exportMine() }
const pnfile = $<HTMLInputElement>('pnfile')
$('pnimp').onclick = () => pnfile.click()
pnfile.onchange = () => { const f = pnfile.files?.[0]; pnfile.value = ''; closeMenus(); if (f) nui.importFile(f) }
/* The top bar's menus (Layers, More) drop down below it; a click elsewhere or Escape closes them. On a phone the bar
   keeps the board, the search and a menu button that drops down the rest. */
const bar = $('bar'), menub = $('menub')
function closeMenus(except?: Element) {
  for (const m of bar.querySelectorAll('.menu.open')) if (m !== except) { m.classList.remove('open'); m.querySelector(':scope>button')!.setAttribute('aria-expanded', 'false') }
  if (!except) { bar.classList.remove('open'); menub.setAttribute('aria-expanded', 'false') }
}
for (const m of bar.querySelectorAll('.menu')) {
  const b = m.querySelector<HTMLButtonElement>(':scope>button')!
  b.onclick = () => { const o = !m.classList.contains('open'); closeMenus(m); m.classList.toggle('open', o); b.setAttribute('aria-expanded', String(o)); if (o) m.querySelector<HTMLElement>('.mbody input,.mbody button,.mbody select')?.focus() }
}
menub.onclick = () => { const o = !bar.classList.contains('open'); closeMenus(); bar.classList.toggle('open', o); menub.setAttribute('aria-expanded', String(o)) }
addEventListener('pointerdown', e => { if (!bar.contains(e.target as Node)) closeMenus() })
addEventListener('keydown', e => {
  if (e.key !== 'Escape') return
  const m = bar.querySelector('.menu.open') ?? (bar.classList.contains('open') ? bar : null)
  if (m) { e.stopImmediatePropagation(); closeMenus(); (m === bar ? menub : m.querySelector<HTMLElement>(':scope>button'))?.focus() }
}, true)
for (const id of ['nadd', 'clr', 'about', 'copyimg']) $(id).addEventListener('click', () => closeMenus())
/* Themes: picked in More, remembered in this browser; "Match system" follows the system's light or dark setting. */
const themeSel = $<HTMLSelectElement>('theme')
for (const [id, name] of THEMES) themeSel.add(new Option(name, id))
themeSel.value = chosen()
function recolourSignals(old: Palette, now: Palette) { for (const x of st.sel) x.c = recolour(x.c, old, now) }
function onTheme(old: Palette, now: Palette) {
  recolourSignals(old, now); renderPcb()
  render(); draw(); hp.redraw()
}
/* Board colours (pcb.ts): the theme's, a ready-made board, or your own; kept with the project and in its .abv file. */
function pickPcb(c: PcbColours | undefined, keep = true) {
  if (!proj) return
  proj = { ...proj, pcb: c }; if (keep) projects.setPcb(proj.id, c)
  applyPcb(c, onTheme); renderPcb()
}
// Friendly names (More menu): chips and connectors by name where the data gives one. Off by default, kept in localStorage, never in links.
const friendlyBox = $<HTMLInputElement>('friendly'); friendlyBox.checked = friendlyOn()
friendlyBox.onchange = () => { setFriendly(friendlyBox.checked); if (model) { render(); draw() } say(`Friendly names ${friendlyBox.checked ? 'on' : 'off'}.`) }
pcbSel.onchange = () => { pickPcb(PCBS.find(([id]) => id === pcbSel.value)?.[2]); renderProjects(); say(`Board colours: ${pcbSel.selectedOptions[0].text}.`) }
for (const [k, name] of PCB_PARTS) {
  const i = el('input'), l = el('label', '', name); i.type = 'color'; i.dataset.k = k; l.prepend(i); $('pcbc').append(l)
  let raf1 = 0
  const set = (keep: boolean) => { cancelAnimationFrame(raf1); raf1 = 0; pickPcb({ ...proj?.pcb ?? fromTheme(base), [k]: i.value.toLowerCase() }, keep) }
  i.oninput = () => { if (!in3d && !raf1) raf1 = requestAnimationFrame(() => set(false)) }   // 3D repaints large pictures: only once the colour is chosen
  i.onchange = () => { set(true); renderProjects(); say(`${name} colour changed.`) }
}
themeSel.onchange = () => { applyTheme(themeSel.value as ThemeId, onTheme); say(`Theme: ${themeSel.selectedOptions[0].text}.`) }
applyTheme(chosen(), onTheme, false); watchSystem(onTheme)
$('copy').onclick = async () => {
  const t = $('copyt')
  try { await navigator.clipboard.writeText(location.href); t.textContent = 'Copied'; say('Link copied.') }
  catch { t.textContent = 'Copy from the address bar'; say('Could not copy; copy the link from the address bar.') }
  setTimeout(() => { t.textContent = 'Copy link' }, 1800)
}
/** Copy picture: the 2D or 3D view as drawn, highlights included, named after the board and the open part or newest signal. */
$('copyimg').onclick = async () => {
  if (!model || !meta || loading) return toast('Open a board first.')
  const name = pictureName(meta.id, part?.ref ?? null, st.sel.map(s => model!.data.nets[s.n]), in3d)
  if (!in3d) { if (raf) { cancelAnimationFrame(raf); raf = 0 } frame(performance.now()) }   // the canvas as it stands, drawn now
  const pic = in3d ? d3!.snapshot() : cv
  if (in3d) pic.getContext('2d')!.drawImage(c3f, 0, 0, pic.width, pic.height)   // the note flags over the 3D view
  try { toast(await copyPicture(pngOf(pic), name, browserEnv()) === 'copied' ? 'Picture copied.' : `Picture saved as ${name}.`) }
  catch (e) { toast(`Could not make the picture (${(e as Error).message}).`) }
}
/** Open or close the schematic pane. On narrow screens it takes the board's place; Board and Schematic switch between them. */
function openSch(on: boolean) {
  if (on === sch.open) return
  sch.setOpen(on); $('schb').setAttribute('aria-pressed', String(on))
  if (on) { document.body.classList.remove('boardtab'); syncViews(); if (!revealInSch()) sch.fit() }
  size(); if (part) go(part, pinSel ?? undefined)   // the board got narrower: bring the part back into view
  syncHash()
}
/** On opening the schematic, find what the board shows: the open part (at its chosen pin where the sheet can show that pin),
 *  else the pin last clicked to follow its signal (the signal's label by that part, else the part); false when neither is found. */
function revealInSch(): boolean {
  if (!model || mode === 'build') return false
  if (part) {
    const at = pinSel ? sheetSpot(model.data, part.ref, pinSel.n) : null
    if (at && sch.ix && sch.meta) { sch.showAt(...at); return true }
    return sch.reveal(part.ref)
  }
  if (lastPad && st.sel.some(s => s.n === lastPad!.n)) return sch.revealNet(lastPad.n, lastPad.ref) || sch.reveal(lastPad.ref)
  return false
}
function syncViews() { const b = document.body.classList.contains('boardtab'); $('vboard').setAttribute('aria-pressed', String(b)); $('vsch').setAttribute('aria-pressed', String(!b)) }
/** After a click on the schematic, a narrow screen shows the board, where the click went. */
function boardTab() { if (narrow.matches && sch.open) { document.body.classList.add('boardtab'); syncViews(); size() } }
$('schb').onclick = () => {
  if (offline) { openSch(!sch.open); return }
  openSch(!sch.open); if (sch.open) $('sc').focus({ preventScroll: true })
}
$('spx').onclick = () => openSch(false)
$('vboard').onclick = () => { document.body.classList.add('boardtab'); syncViews(); size() }
$('vsch').onclick = () => { document.body.classList.remove('boardtab'); syncViews() }
// ---- the start page: shown at the bare address; a shared link opens its board directly
const home = $('home'), atHome = () => document.body.classList.contains('home')
function showHome() {
  if (!boards.length) return
  closeMenus(); nui.commit(); hideTip()
  if (solo) { solo = null; document.body.classList.remove('solo'); openSch(false) }
  let last: BoardMeta | null = null
  try { const id = localStorage.getItem('abv-last'); last = id ? findBoard(id) ?? null : null } catch { /* none */ }
  renderHome($('hboards'), $('hlast'), boards, { last, offline, open: openFromHome, show: b => hp.show(b) })
  const first = defaultBoard(boards, last); if (first) { hp.meta = null; hp.show(first) }
  ;($('hoff') as HTMLElement).hidden = offline
  home.hidden = false; document.body.classList.add('home'); pick.value = ''; written = location.hash
  document.title = 'Amiga Board View'; say('Start page: choose a board.')
  renderProjects()
  if (!home.contains(document.activeElement)) $('hh').focus({ preventScroll: true })
  hp.start()
}
function leaveHome() { if (!atHome()) return; hp.stop(); home.hidden = true; document.body.classList.remove('home'); size() }
/** Open a board from the start page, as a new step the browser's Back button undoes. */
function openFromHome(id: string) { history.pushState(null, '', formatHash({ board: id })); written = location.hash; open(id) }
/** Go to the start page, as a new step the browser's Back button undoes. */
function goHome() { if (atHome()) return; history.pushState(null, '', location.pathname + location.search); written = ''; showHome(); home.scrollTop = 0 }
{ const h = $('bar').querySelector('h1')!; h.tabIndex = 0; h.setAttribute('role', 'link'); h.title = 'Start page'; h.onclick = goHome; h.onkeydown = e => { if (e.key === 'Enter') goHome() } }
$('homeb').onclick = () => { closeMenus(); goHome() }
const helpd = $<HTMLDialogElement>('helpd')
/** How it works: the modes, the labels and the keys, as a dialog over whatever is showing. */
function showHelp() { closeMenus(); $<HTMLDialogElement>('aboutd').close(); if (!helpd.open) helpd.showModal() }
$('abhelp').onclick = e => { e.preventDefault(); showHelp() }
$('hhow').onclick = showHelp
$('helpb').onclick = showHelp
const agentd = $<HTMLDialogElement>('agentd')
/** Connect your agent (the MCP server at /mcp), from the start page; on a board it is the panel's Agent tab. Not in the offline file, which uses no network. */
function showAgents() { if (offline) return; closeMenus(); renderAgents($('agbody'), null, say); if (!agentd.open) agentd.showModal() }
$('habout').onclick = () => $<HTMLDialogElement>('aboutd').showModal()
{ // the divider between the details panel and what is left of it, from 1100 px: drag, or arrow keys
  const d = $('pd'), set = (w: number) => { w = Math.round(Math.max(260, Math.min(Math.max(320, innerWidth * 0.55), w))); document.body.style.setProperty('--pww', w + 'px'); try { localStorage.setItem('abv-pw', String(w)) } catch { /* not kept */ } }
  try { const w = +(localStorage.getItem('abv-pw') ?? ''); if (w) document.body.style.setProperty('--pww', w + 'px') } catch { /* defaults */ }
  d.onpointerdown = e => {
    d.setPointerCapture(e.pointerId); const right = pane.getBoundingClientRect().right
    d.onpointermove = m => set(right - m.clientX - 3)
    d.onpointerup = d.onpointercancel = () => { d.onpointermove = null }
  }
  d.onkeydown = e => { if (e.key === 'ArrowLeft') set(pane.offsetWidth + 40); else if (e.key === 'ArrowRight') set(pane.offsetWidth - 40) }
}
{ // the divider between board and schematic: drag, or arrow keys
  const d = $('spd'), set = (f: number) => { f = Math.max(0.25, Math.min(4, f)); document.body.style.setProperty('--spw', f + 'fr'); try { localStorage.setItem('abv-spw', String(f)) } catch { /* not kept */ } size(); sch.size(true) }   // dragging the divider fits the sheet to its new width; other resizes keep the view
  try { const f = +(localStorage.getItem('abv-spw') ?? ''); if (f) document.body.style.setProperty('--spw', f + 'fr') } catch { /* defaults */ }
  d.onpointerdown = e => {
    d.setPointerCapture(e.pointerId)
    const a = $('v').getBoundingClientRect(), b = $('sp').getBoundingClientRect(), left = a.left, total = b.right - a.left
    d.onpointermove = m => { const x = Math.max(120, Math.min(total - 160, m.clientX - left)); set((total - x) / x) }
    d.onpointerup = () => { d.onpointermove = null }
  }
  d.onkeydown = e => {
    const a = $('v').getBoundingClientRect().width, b = $('sp').getBoundingClientRect().width
    if (e.key === 'ArrowLeft') set((b + 40) / (a - 40)); else if (e.key === 'ArrowRight') set((b - 40) / (a + 40))
  }
}
const about = $<HTMLDialogElement>('aboutd')
$('about').onclick = () => about.showModal()
$('v2d').onclick = () => use3d(false); $('v3d').onclick = () => use3d(true)
/** Repair (the default) or Build. Build starts with nothing of Repair's open; back in Repair, what it showed (the followed
 *  signals, the open part, pin and pair, Back's trail, the panel) comes back, unless `restore` is false (a link says what to show).
 *  Side and 2D/3D stay. */
function setMode(m: 'repair' | 'build', quiet = false, restore = true) {
  let scroll = -1
  if (m !== mode) {
    if (mode === 'repair') keptRepair = { part, mate, pinSel, pairView, trail, sel: st.sel.map(s => ({ ...s })), openN, withPower, allRows, lastPad, pane: paneOpen(), tab: tabNow(), scroll: out.scrollTop }
    mode = m; part = pinSel = mate = null; trail = []; st.sel = []; st.star = null; st.hover = null; notice = ''; lastPad = null; hideTip()
    if (m === 'repair') {
      build.group = null; build.chosen = null
      const k = restore ? keptRepair : null; keptRepair = null
      if (k) {
        part = k.part; mate = k.mate; pinSel = k.pinSel; pairView = k.pairView; trail = k.trail; openN = k.openN; withPower = k.withPower; allRows = k.allRows; lastPad = k.lastPad; st.sel = k.sel; scroll = k.scroll
        if (!quiet && (part || st.sel.length)) { if (k.pane) showPane(k.tab); else hidePane() }   // with nothing shown in Repair, the panel stays as Build left it
      }
    } else out.replaceChildren()   // nothing of Repair's list stays reachable behind Build
  }
  document.body.classList.toggle('building', m === 'build')
  $('mrep').setAttribute('aria-pressed', String(m === 'repair')); $('mbld').setAttribute('aria-pressed', String(m === 'build'))
  $('tabd').textContent = m === 'build' ? 'Build' : 'Details'
  setTab(tabNow())
  if (!quiet) {
    if (m === 'build') showPane('d'); render(); draw()
    if (scroll >= 0) out.scrollTop = scroll   // the panel's list where it was
    say(m === 'build' ? 'Build mode: tick parts off as you place them.' : 'Repair mode.')
  }
}
$('mrep').onclick = () => setMode('repair'); $('mbld').onclick = () => setMode('build')
$('t3flat').onclick = () => d3?.layFlat(); $('t3turn').onclick = () => d3?.rotate(); $('t3turnl').onclick = () => d3?.rotate(-1); $('t3flip').onclick = () => setSide(view.side ? 0 : 1); $('t3reset').onclick = () => d3?.reset()
$<HTMLInputElement>('t3apart').oninput = e => d3?.setSpread(+(e.target as HTMLInputElement).value / 100)
$<HTMLInputElement>('t3parts').onchange = e => d3?.setParts((e.target as HTMLInputElement).checked)
if (offline) { $('offp').remove(); document.body.classList.add('offline') }   // the offline file is already the offline file
info.open = false   // Source and licence starts collapsed (Stefan, 16 December 2026); the summary line stays in view

/** The board's size now, if a layout change (the panel opening) has not reached the ResizeObserver yet. */
function sized() { const r = $('v').getBoundingClientRect(); if (r.width !== view.W || r.height !== view.H) size() }
function size() {
  const r = $('v').getBoundingClientRect(), d = devicePixelRatio || 1
  view.W = r.width; view.H = r.height; cv.width = r.width * d; cv.height = r.height * d; d3?.resize(); draw()
}
new ResizeObserver(size).observe($('v')); size()

/** The interface tools/test_viewer.py drives. Kept small on purpose. */
const hook = {
  ready: false,
  boards: () => boards, load: (id: string) => open(id), model: () => model, view: () => view,
  setSide, fit, redraw: draw,
  /** Off: every layer is drawn each frame, as before the layer cache, to compare pixels with. */
  minimap: () => mini.state(),
  layers: () => st.layers, layerCache: (on: boolean) => { layers2d.on = on; draw() }, rerender: () => { render(); draw() }, hitPad: (X: number, Y: number, tol?: number) => model && hitPad(model, view, X, Y, tol, st.layers.copper),
  hitTrack: (X: number, Y: number) => model ? hitTrack(model, view, X, Y, st.layers.copper) : -1,
  /** The part whose star line passes the screen point, or null. */
  lineAt: (X: number, Y: number) => lineAt([X, Y])?.part.ref ?? null,
  /** The star of every part: ref -> [[other ref, shared signals]...], for the cross-check against the data. */
  /** The pair shown: the two parts and each shared signal with its pins on both sides. */
  pair: () => { const q = model && part && mate ? pair(model, part, mate, power) : null; return q ? { a: q.a.ref, b: q.b.ref, rows: q.rows.map(r => [model!.data.nets[r.net], r.a.map(d => d.n), r.b.map(d => d.n), r.power]), drawn: st.pair?.nets.map(x => [model!.data.nets[x.n], x.c]) ?? [], view: pairView } : null },
  toScreen: (x: number, y: number) => view.toScreen(x, y),
  notes: () => nui.notes, notesShown: () => nui.visible().length,
  /** The note flags as drawn: notes, foot and pennant box on screen, count, far side. */
  flags: () => nui.flags.map(f => ({ ids: f.ids, x: f.x, y: f.y, l: f.l, t: f.t, r: f.r, b: f.b, count: f.count, far: f.far, mine: f.mine, colour: f.colour })),
  /** The note in the card, and a flag being dragged. */
  noteCard: () => ({ open: nui.card.open, writing: nui.card.writing, id: nui.cur?.id ?? null, at: nui.cur?.at ?? null, drag: nui.drag && { id: nui.drag.id, to: nui.drag.to } }),
  anchorAt,
  build: () => ({ mode, group: build.group?.key ?? null, chosen: build.chosen, placed: build.placedCount, total: build.total, arrows: buildArrows, bar: buildBar, groups: build.groups.map(g => ({ key: g.key, label: g.label, stage: g.stage, refs: g.refs })) }),
  schWhere: () => sch.where(), d3cam: () => d3?.camera(),
  sch: () => sch.state(), d3: () => d3?.state() ?? null, d3colours: () => d3?.colours() ?? null, use3d,
  d3peek: (x: number, y: number, d: number) => d3?.peek(x, y, d),
  d3park: () => d3?.parkShip(), d3pictures: () => d3?.pictures() ?? null,
  d3at: (x: number, y: number, side: 0 | 1) => d3 ? d3.project(x, y, (side ? 1 : -1) * 82) : null,
  d3part: (ref: string) => { const o = model?.parts.find(x => x.ref === ref); return o && d3 ? d3.projectPart(o) : null },
  d3pad: (ref: string, pin: string) => { const o = model?.parts.find(x => x.ref === ref), q = o?.pads.find(x => x.n === pin); return q && d3 ? d3.project(q.x, q.y, (q.L === 1 ? 1 : -1) * 82) : null }, schClick: (x: number, y: number) => sch.click([x, y], false), schOpen: openSch,
  starAll: (all: boolean) => model && Object.fromEntries(model.parts.map(p => [p.ref, star(model!, p, { power, withPower: all }).dests.map(d => [d.part.ref, d.nets.map(n => model!.data.nets[n])])])),
  home: () => atHome(),
  /** The open project, and every project in this browser. */
  project: () => proj && { id: proj.id, name: proj.name, board: proj.board, scope: proj.scope }, projects: () => projects.list(),
  preview: () => hp.state(),
  /** Following through series parts: the nets drawn dashed (by name) and the parts passed; the parts every signal shares. */
  thru: () => st.thru && { nets: st.thru.nets.map(x => model!.data.nets[x.n]), via: st.thru.via.map(x => x.part.ref) },
  shared: () => st.shared?.map(o => o.ref) ?? null,
  /** The open common job: its id, the signals drawn (by name) and the parts marked; the jobs this board lists. */
  job: () => job && { id: job.def.id, nets: job.nets.map(n => model!.data.nets[n]), parts: job.parts.map(x => x.part.ref), view: st.pair?.view ?? 0, area: !!st.pair?.area },
  jobs: () => model ? jobsFor(model).map(r => r.ok ? [r.view.def.id, true] : [r.def.id, false]) : [],
  /** Following one net (by index) through series parts, as [part, pin in, pin out, net reached, depth]; and the stops. */
  throughOf: (n: number, depth = 1) => { if (!model) return null; const t = through(model, n, { power, packs: packWiring(model.data), depth }); return { hops: t.hops.map(h => [h.via.ref, h.from.n, h.to.n, h.net, h.depth]), stops: t.stops.map(x => [x.part.ref, x.why]) } },
  /** What Repair shows (and what it keeps while Build is on): part, pin, pair, pair view, Back's trail, the followed signals with their colours. */
  repair: () => ({ part: part?.ref ?? null, pin: pinSel?.n ?? null, mate: mate?.ref ?? null, pairView, trail: trail.map(t => t.part.ref), sel: st.sel.map(s => [model!.data.nets[s.n], s.c]), openN: openN == null ? null : model!.data.nets[openN], pane: paneOpen(), kept: !!keptRepair, lastPad }),
  star: () => st.star && { from: st.star.from.ref, dests: st.star.s.dests.map(d => [d.part.ref, d.nets.length]), hot: st.star.hot?.ref ?? null },
}
;(window as unknown as { __abv: typeof hook }).__abv = hook

loadIndex().then(async list => {
  boards = list
  const ph = new Option('Choose a board', ''); ph.disabled = ph.hidden = true; pick.append(ph)   // shown on the start page
  const gb = document.createElement('optgroup'); gb.label = 'Boards'; pick.append(gb)
  for (const b of boards) gb.append(new Option(b.name, b.id))
  if (!offline) {
    await sch.loadIndex()
    const linked = new Set(boards.map(b => b.schematic?.set)), only = sch.sets.filter(x => !linked.has(x.id))
    if (only.length) { const g = document.createElement('optgroup'); g.label = 'Schematics only'; for (const x of only) g.append(new Option(x.title + ' (schematic)', 'sch:' + x.id)); pick.append(g) }
  }
  renderAbout($('abb'), boards)
  projects.migrate(boards); renderProjects()
  const l = parseHash(location.hash), was = resume.load(tabStore(), location.hash)
  if (!l.schematic && !l.board) { const ask = location.hash === '#connect'; showHome(); if (was) await backToPlace(was); if (ask) showAgents(); return }   // #connect: where /mcp sends a browser
  const pj = was?.project && projects.get(was.project); if (pj && findBoard(l.board ?? '')?.id === pj.board) projects.setCurrent(pj.id)   // another tab may have used another one since
  await open(l.schematic ? 'sch:' + l.schematic : l.board ?? boards[0].id, l)
  if (was && (model || solo)) await backToPlace(was)
  if (signedIn) showPane('a')
}).catch(e => {
  const hint = location.protocol === 'file:' ? ' This page needs a web server. To use the viewer from disk, open Amiga-Board-View.html instead.' : ' Check your connection and reload the page.'
  out.replaceChildren(el('p', 'm notice', `Could not load the board list (${(e as Error).message}).${hint}`))
}).finally(() => { placeKept = true; hook.ready = true })
