/* Build mode's checklist: value groups by stage (low parts first), each a +/− fold-out with a tick per part.
   Progress is kept per board (progress.ts); the board highlight is drawn from draw() (buildview.ts). */
import { groupParts, STAGES, valueOf, type Group } from './build'
import type { BuildDraw } from './buildview'
import type { Model, PartM } from './model'
import { el } from './panel'
import { Progress } from './progress'

export interface BuildHost {
  /** Fit the view to these parts in the area the panel leaves free, when they are not all in it. */
  show(parts: PartM[]): void
  /** The side the board shows. */
  side(): 0 | 1
  /** Pan the board so the part is in the middle of the free area, at the current zoom; turn to its side. */
  centre(o: PartM): void
  draw(): void
  /** The panel changed what it shows: write the link. */
  changed(): void
  say(t: string): void
  toast(t: string): void
  noted(ref: string): boolean
  storage(): Storage | null
}

export class BuildUI {
  progress: Progress | null = null
  groups: Group[] = []
  skipped: string[] = []
  group: Group | null = null
  chosen: string | null = null
  private pulse: number | null = null
  /** A part row under the mouse: shown like the chosen part while hovered, but never changes which part is chosen. */
  private hover: string | null = null
  private model: Model | null = null
  private byRef = new Map<string, Group>()
  hidePlaced = false
  sideOnly = false
  private resetArmed = false
  private armT = 0
  /** The last group tick, untick or reset, so it can be undone: the parts and whether each was placed before. */
  private undo: { said: string; was: [string, boolean][] } | null = null
  private warned = false
  /** A common job's own tick list (Recap, jobs.ts): one group shown first, with a note per part, until it is closed. */
  private job: { title: string; g: Group; notes: Map<string, string>; closed: () => void } | null = null
  constructor(private h: BuildHost) {}

  /** Open a job's tick list: these parts as one group, open, the board fitted to them. closed: called when it closes. */
  focus(title: string, label: string, refs: string[], notes: Map<string, string>, closed: () => void) {
    this.job = { title, g: { key: 'job', label, stage: 7, refs, noValue: false, values: [] }, notes, closed }
    this.group = this.job.g; this.chosen = null; this.pulse = null; this.resetArmed = false
    this.h.show(refs.map(r => this.part(r)!).filter(o => o && (o.th || o.side === this.h.side())))
    this.h.changed(); this.h.draw()
  }
  /** The job's tick list, while it is open. */
  get jobGroup() { return this.job?.g ?? null }
  private endJob() { const j = this.job; if (!j) return; this.job = null; j.closed() }

  /** scope: the project whose ticks these are ('' the board's default project). */
  open(board: string, m: Model, scope = '') {
    this.model = m; this.progress = new Progress(board, this.h.storage(), Date.now, scope)
    const g = groupParts(m.parts.map(o => ({ ref: o.ref, val: o.val })))
    this.groups = g.groups; this.skipped = g.skipped; this.byRef.clear()
    for (const x of this.groups) for (const r of x.refs) this.byRef.set(r, x)
    this.group = null; this.chosen = null; this.pulse = null; this.resetArmed = false; this.job = null
  }
  part(ref: string) { return this.model?.parts.find(o => o.ref === ref) ?? null }
  groupOf(ref: string) { return this.byRef.get(ref) ?? null }
  get total() { return this.groups.reduce((n, g) => n + g.refs.length, 0) }
  get placedCount() { return this.groups.reduce((n, g) => n + this.progress!.count(g.refs), 0) }

  openGroup(key: string | null) {
    if (this.job && key !== 'job') { this.group = null; return this.endJob() }   // leaving the job's list leaves the job
    this.group = key == null ? null : key === 'job' ? this.job!.g : this.groups.find(g => g.key === key) ?? null
    this.chosen = null; this.pulse = null; this.resetArmed = false
    if (this.group) this.h.show(this.group.refs.map(r => this.part(r)!).filter(o => o && (o.th || o.side === this.h.side())))
    this.h.changed(); this.h.draw()
  }
  /** Make a part the chosen one: its group opens, the board can centre on it, and it pulses. */
  choose(ref: string | null, centre: boolean) {
    if (ref == null) { this.chosen = null; this.h.changed(); this.h.draw(); return }
    const g = this.group?.refs.includes(ref) ? this.group : this.groupOf(ref); if (!g) { this.h.say(`${ref} is not a part to place.`); return }
    if (this.job && g !== this.job.g) { this.group = null; return this.endJob() }   // a part outside the job's list leaves the job
    if (g !== this.group) this.group = g
    this.chosen = ref; this.pulse = performance.now()
    const o = this.part(ref); if (o && centre) this.h.centre(o)
    this.h.changed(); this.h.draw()
  }
  tick(ref: string, on = !this.progress!.has(ref)) {
    this.progress!.set(ref, on); this.after(`${ref} ${on ? 'placed' : 'not placed'}.`)
  }
  tickGroup(g: Group, on: boolean) {
    this.progress!.reload()
    const change = g.refs.filter(r => this.progress!.has(r) !== on), said = `${change.length} part${change.length === 1 ? '' : 's'} of ${g.label} ${on ? 'placed' : 'not placed'}.`
    this.undo = { said, was: change.map(r => [r, !on]) }
    this.progress!.setMany(change, on); this.after(said)
  }
  resetAll() {
    this.progress!.reload(); const was = [...this.progress!.placed()].map(r => [r, true] as [string, boolean])
    this.undo = { said: `Reset: ${was.length} parts not placed.`, was }; this.progress!.reset(); this.after('Progress reset: no part is placed.')
  }
  private undoLast() {
    const u = this.undo; if (!u) return; this.undo = null
    for (const on of [true, false]) this.progress!.setMany(u.was.filter(w => w[1] === on).map(w => w[0]), on)
    this.after('Undone: ' + u.said)
  }
  private after(said: string) {
    this.resetArmed = false
    this.h.say(said)
    if (!this.progress!.saved && !this.warned) { this.warned = true; this.h.toast('This browser is not keeping your progress. Use Export to save it.') }
    this.h.changed(); this.h.draw()
  }
  /** The previous or next part of the open group still to place, after the chosen one. */
  /** The previous or next part of the open group still to place: the side on screen first, so the board turns over
   *  only when that side is done. */
  step(d: 1 | -1) {
    const g = this.group; if (!g) return
    const todo = g.refs.filter(r => !this.progress!.has(r)); if (!todo.length) { this.h.say(`Every part of ${g.label} is placed.`); return }
    const sd = this.h.side(), here = (r: string) => { const o = this.part(r); return !!o && (o.th || o.side === sd) }
    const order = [...g.refs.filter(here), ...g.refs.filter(r => !here(r))], n = order.length
    const i = this.chosen ? order.indexOf(this.chosen) : -1
    for (let s = 1; s <= n; s++) { const r = order[((i + d * s) % n + n) % n]; if (!this.progress!.has(r)) return this.choose(r, true) }
  }
  /** Space: tick the chosen part and go on to the next one still to place; on a placed part, untick it. */
  space() {
    const r = this.chosen; if (!r) return
    if (this.progress!.has(r)) return this.tick(r, false)
    this.tick(r, true); if (this.group?.refs.some(x => !this.progress!.has(x))) this.step(1)
  }
  draw(): BuildDraw {
    return { refs: this.group ? new Set(this.group.refs) : null, placed: this.progress?.placed() ?? new Set(), chosen: this.hover && this.group?.refs.includes(this.hover) ? this.hover : this.chosen, pulse: this.hover ? null : this.pulse }
  }

  /** The checklist. q: the search box's text, which narrows the groups to those whose value or a part matches. */
  render(box: HTMLElement, q = '', notice = '') {
    if (this.job && this.group !== this.job.g) this.job = null   // Build left another way (the mode switch): the job is over
    const P = this.progress!, total = this.total, done = this.placedCount
    const fa = document.activeElement as HTMLElement | null, focus = box.contains(fa) ? (fa!.closest('[data-ref]') as HTMLElement | null)?.dataset.ref ?? (fa!.closest('[data-key]') as HTMLElement | null)?.dataset.key ?? null : null
    const focusBox = !!fa && fa.tagName === 'INPUT'
    const top = el('div', 'bhead')
    const t = el('p', 'bprog'); t.append(el('b', '', `Placed ${done} of ${total}`))
    const bar = document.createElement('progress'); bar.className = 'progress progress-primary'; bar.max = total || 1; bar.value = done; bar.setAttribute('aria-label', 'Parts placed')
    top.append(t, bar)
    const opts = el('div', 'bopts')
    const sw = (label: string, on: boolean, set: (v: boolean) => void) => {
      const l = el('label', 'c'), i = document.createElement('input'); i.type = 'checkbox'; i.className = 'toggle toggle-xs toggle-primary'; i.checked = on
      i.onchange = () => { set(i.checked); this.h.changed() }; l.append(i, label); return l
    }
    opts.append(sw('Hide placed groups', this.hidePlaced, v => { this.hidePlaced = v }), sw('This side only', this.sideOnly, v => { this.sideOnly = v }))
    top.append(opts)
    const acts = el('div', 'bacts')
    const ex = el('button', 'btn btn-xs', 'Export'); ex.onclick = () => this.exportFile()
    const im = el('button', 'btn btn-xs', 'Import'); im.onclick = () => this.importFile()
    const rs = el('button', 'btn btn-xs' + (this.resetArmed ? ' btn-error' : ''), this.resetArmed ? 'Reset: click again, it cannot be undone' : 'Reset')
    rs.onclick = () => {
      if (!this.resetArmed) { this.resetArmed = true; clearTimeout(this.armT); this.armT = window.setTimeout(() => { if (this.resetArmed) { this.resetArmed = false; this.h.changed() } }, 6000); this.h.changed(); return }
      this.resetAll()
    }
    acts.append(ex, im, rs)
    if (this.undo) { const u = el('button', 'btn btn-xs btn-primary', 'Undo'); u.title = 'Undo: ' + this.undo.said; u.onclick = () => this.undoLast(); acts.append(u) }
    top.append(acts)
    const kids: Node[] = [top]
    if (notice) kids.push(el('p', 'm notice', notice))
    if (!P.saved) kids.push(el('p', 'm notice', 'This browser is not keeping your progress (private window or storage full). Export it to keep it.'))
    const nv = this.groups.filter(g => g.noValue).reduce((n, g) => n + g.refs.length, 0)
    if (nv) kids.push(el('p', 'm', nv === total ? 'This board\'s data has no part values, so parts are grouped by type only. Values can be added when the data turns up.' : `This board's data has no value for ${nv} of ${total} parts; those are grouped by type only.`))
    const help = el('details', 'bhelp'); help.append(el('summary', '', 'How it works'), el('p', 'm', 'Open a group to see where its parts go. Click a part on the board to choose it, click it again to tick it. Space ticks the chosen part and goes on to the next; [ and ] go to the previous and next part still to place; Escape closes the group.')); kids.push(help)
    const side = this.model ? (r: string) => { const o = this.part(r)!; return o.th ? 2 : o.side } : () => 0
    const ql = q.trim().toLowerCase()
    let stage = 0
    const show = (g: Group) => {
      const n = P.count(g.refs), all = n === g.refs.length, notes = g === this.job?.g ? this.job.notes : null
      const open = g === this.group, row = el('div', 'bgrp' + (open ? ' open' : '') + (all ? ' done' : '')); row.dataset.key = g.key
      const cb = document.createElement('input'); cb.type = 'checkbox'; cb.className = 'checkbox checkbox-sm checkbox-primary'
      cb.checked = all; cb.indeterminate = n > 0 && !all; cb.setAttribute('aria-label', `All ${g.refs.length} of ${g.label} placed`)
      cb.onchange = () => this.tickGroup(g, cb.checked)
      const b = el('button', 'r bgb'); b.setAttribute('aria-expanded', String(open))
      const val = valueOf(g.label), bv = el('span', 'bv')
      if (val && val !== g.label) bv.append(el('b', '', val), el('span', 'brest', ' ' + g.label)); else bv.append(el('b', '', g.label))
      b.append(el('span', 'bpm', open ? '−' : '+'), bv, el('span', 'bn', `× ${g.refs.length}`), el('span', 'bc', all ? '✓' : `${n}/${g.refs.length}`))
      b.onclick = () => this.openGroup(open ? null : g.key)
      row.append(b, cb); kids.push(row)
      if (open) {
        const ul = el('ul', 'bparts' + (notes ? ' bjobl' : ''))
        for (const r of g.refs) {
          const on = P.has(r), li = el('li', (on ? 'done' : '') + (r === this.chosen ? ' chosen' : '')); li.dataset.ref = r
          const c = document.createElement('input'); c.type = 'checkbox'; c.className = 'checkbox checkbox-xs checkbox-primary'; c.checked = on; c.setAttribute('aria-label', `${r} ${notes ? 'replaced' : 'placed'}`)
          c.onchange = () => this.tick(r, c.checked)
          const s = side(r), rb = el('button', 'bref', r); rb.title = `Show ${r} on the board`
          rb.onclick = () => this.choose(r, true)
          rb.onpointermove = e => { if (e.pointerType === 'mouse' && this.hover !== r) { this.hover = r; this.h.draw() } }   // moves only: a list redrawn under a resting mouse is not a hover
          rb.onmouseleave = () => { if (this.hover === r) { this.hover = null; this.h.draw() } }
          li.append(c, rb, el('span', 'bside', s === 2 ? 'through-hole' : s ? 'bottom' : 'top'))
          if (notes?.has(r)) li.append(el('span', 'bjob', notes.get(r)!))
          if (this.h.noted(r)) li.append(el('span', 'bnote', '⚑'))
          ul.append(li)
        }
        kids.push(ul)
      }
    }
    if (this.job) {
      const g = this.job.g, x = el('button', 'btn btn-xs btn-ghost', 'Close'); x.onclick = () => this.openGroup(null)
      const h = el('h3', 'bst bjobh'); h.append(this.job.title + ' ', x); kids.push(h)
      kids.push(el('p', 'm', 'Tick each one as you replace it; the ticks are kept with this board\'s build progress. Close goes back to Repair.'))
      show(g)
    }
    for (const g of this.groups) {
      const n = P.count(g.refs), all = n === g.refs.length
      if (g !== this.group) {
        if (this.hidePlaced && all) continue
        if (this.sideOnly && !g.refs.some(r => { const s = side(r); return s === 2 || s === (this.viewSide ?? 0) })) continue
        if (ql && !g.label.toLowerCase().includes(ql) && !g.refs.some(r => r.toLowerCase() === ql || r.toLowerCase().startsWith(ql))) continue
      }
      if (g.stage !== stage) { stage = g.stage; kids.push(el('h3', 'bst', `${g.stage}. ${STAGES[g.stage]}`)) }
      show(g)
    }
    if (this.skipped.length) kids.push(el('p', 'm', `Not placed, and not counted: ${this.skipped.length} mounting hole${this.skipped.length === 1 ? '' : 's'}, test point${this.skipped.length === 1 ? '' : 's'} and fiducials (${this.skipped.slice(0, 12).join(', ')}${this.skipped.length > 12 ? '…' : ''}).`))
    this.hover = null   // the rows are new; a stale hover would keep its crosshairs
    box.replaceChildren(...kids)
    if (this.chosen) box.querySelector(`li[data-ref="${CSS.escape(this.chosen)}"]`)?.scrollIntoView({ block: 'nearest' })
    else if (this.group) box.querySelector('.bgrp.open')?.scrollIntoView({ block: 'nearest' })
    if (focus) {   // a redrawn list keeps the keyboard where it was
      const at = box.querySelector<HTMLElement>(`[data-ref="${CSS.escape(focus)}"], [data-key="${CSS.escape(focus)}"]`)
      ;(focusBox ? at?.querySelector<HTMLElement>('input') ?? at?.parentElement?.querySelector<HTMLElement>('input') : at?.matches('button') ? at : at?.querySelector<HTMLElement>('button'))?.focus({ preventScroll: true })
    }
  }
  /** The side the board shows, for "This side only"; set by the host. */
  viewSide: 0 | 1 | null = null

  private exportFile() {
    const P = this.progress!, a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([P.export()], { type: 'application/json' }))
    a.download = `${P.board}-build-${new Date().toISOString().slice(0, 10)}.json`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    this.h.say('Build progress exported.')
  }
  private importFile() {
    const i = document.createElement('input'); i.type = 'file'; i.accept = '.json,application/json'
    i.onchange = async () => {
      const f = i.files?.[0]; if (!f) return
      try { const r = this.progress!.import(await f.text()); this.after(`Imported: ${r.added} more part${r.added === 1 ? '' : 's'} placed.`) }
      catch (e) { this.h.toast((e as Error).message); this.h.say((e as Error).message) }
    }
    i.click()
  }
}

/** The part under a board point on the shown side, smallest first; through-hole parts count on both sides. */
export function partAt(m: Model, x: number, y: number, side: 0 | 1, tol = 0): PartM | null {
  let best: PartM | null = null, area = Infinity
  for (const o of m.parts) {
    if (!(o.th || o.side === side)) continue
    const q = o.bb; if (x < q[0] - tol || x > q[2] + tol || y < q[1] - tol || y > q[3] + tol) continue
    const a = (q[2] - q[0]) * (q[3] - q[1]); if (a < area) { area = a; best = o }
  }
  return best
}
