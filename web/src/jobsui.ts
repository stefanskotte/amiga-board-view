/* Common jobs in the Repair panel: the list under the start guide, and an open job (its sentence, sources and parts).
   The rules are in jobs.ts; main.ts draws a job with the pair view's machinery (st.pair, st.shared). */
import { JOBS, SOURCES, type JobResult, type JobView } from './jobs'
import type { Model, PartM } from './model'
import { refBoth, netNode } from './names'
import { el, link } from './panel'

export interface JobActions { open(id: JobView['def']['id']): void; close(): void; openPart(o: PartM): void }
export const BETA = "Beta: we're still adding to this"

/** "Common jobs" (Beta), by heading; only the jobs this board's data supports. Those left out are named, with why, folded. */
export function renderJobList(out: HTMLElement, all: JobResult[], act: JobActions) {
  const box = el('section', 'jobs'), h = el('h2', 'jobsh', 'Common jobs '), b = el('span', 'badge badge-sm badge-outline badge-primary jbeta', 'Beta')
  b.title = BETA; b.setAttribute('aria-label', BETA); h.append(b); box.append(h)
  for (const g of ['Symptoms', 'Preservation'] as const) {
    const here = all.filter(r => r.ok && r.view.def.group === g) as { ok: true; view: JobView }[]
    if (!here.length) continue
    box.append(el('h3', 'gh', g))
    for (const { view: v } of here) {
      const r = el('button', 'r jobr'); r.dataset.job = v.def.id
      r.append(el('span', '', v.def.title), el('span', 'pend', v.def.id === 'recap' ? `${v.parts.length} to tick off` : `${v.parts.length} part${v.parts.length === 1 ? '' : 's'}`))
      r.title = v.def.line; r.onclick = () => act.open(v.def.id); box.append(r)
    }
  }
  const out2 = all.filter(r => !r.ok) as { ok: false; def: JobView['def']; why: string }[]
  if (out2.length) {
    const d = el('details', 'grp jobout'); d.append(el('summary', '', `Not on this board (${out2.length})`))
    for (const x of out2) { const p = el('p', 'm'); p.append(el('b', '', x.def.title + ': '), x.why + '.'); d.append(p) }
    box.append(d)
  }
  out.append(box)
}

/** The sources of a job, linked and credited. */
export function sourceLine(keys: (keyof typeof SOURCES)[]): HTMLElement {
  const p = el('p', 'm jsrc'); p.append('From ')
  keys.forEach((k, i) => { const s = SOURCES[k], a = link(s.title, s.url); a.title = s.where; p.append(i ? (i === keys.length - 1 ? ' and ' : ', ') : '', a, ` (${s.by})`) })
  p.append('.'); return p
}

/** An open job: what it is, where that comes from, and its parts, each opening the part (which ends the job). */
export function renderJob(out: HTMLElement, m: Model, v: JobView, colours: Map<number, string>, act: JobActions) {
  out.replaceChildren()
  const h = el('h2', 'jobh'), x = el('button', 'btn btn-xs btn-ghost', 'Close'); x.setAttribute('aria-label', 'Close ' + v.def.title); x.onclick = () => act.close()
  h.tabIndex = -1; h.append(el('span', '', v.def.title), x); out.append(h)
  out.append(el('p', 'm', v.def.line), sourceLine(v.def.src))
  if (v.def.id === 'black') {   // the reset signals, each in the colour it is drawn in
    out.append(el('h3', 'gh', `Reset signals (${v.nets.length})`))
    for (const n of v.nets) { const p = el('p', 'm jnet'), w = el('span', 'sw'); w.style.background = colours.get(n) ?? ''; p.append(w, netNode(m.data, n, el), el('span', 'sd', ` · ${m.nets[n].pins.length} ${m.pin}s`)); out.append(p) }
  }
  const head = { black: 'Parts on them', green: 'Chip RAM', red: 'Kickstart ROM', recap: 'Electrolytic capacitors', battery: 'The battery and what is near it' }[v.def.id]
  out.append(el('h3', 'gh', `${head} (${v.parts.length})`))
  for (const { part, note } of v.parts) {
    const r = el('button', 'r st'), a = el('span'); a.append(el('b', '', refBoth(m.data, part.ref)))
    r.append(a, el('span', 'pend', note)); r.title = `${part.ref}: ${note}`; r.dataset.ref = part.ref; r.onclick = () => act.openPart(part); out.append(r)
  }
  if (v.also.length) out.append(el('p', 'm', `Also on the chip RAM data lines, with no value or name in this board's data, so not marked: ${v.also.map(o => o.ref).join(', ')}.`))
  out.append(el('p', 'm hint', v.def.id === 'battery' ? 'Marked on the board, inside the dashed line; the other parts are hidden. Click anywhere or press Escape to go back.'
    : 'Marked on the board; the other parts are hidden. Click anywhere or press Escape to go back.'))
}

export const jobDef = (id: string) => JOBS.find(j => j.id === id) ?? null
