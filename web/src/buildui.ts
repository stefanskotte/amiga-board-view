/* Build mode's checklist: value groups by stage (low parts first), each a +/− fold-out with a tick per part.
   Progress is kept per board (progress.ts); the board highlight is drawn from draw() (buildview.ts). */
import { groupParts, STAGES, type Group } from './build'
import type { BuildDraw } from './buildview'
import type { Model, PartM } from './model'
import { el } from './panel'
import { Progress } from './progress'

export interface BuildHost {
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
  private warned = false
  constructor(private h: BuildHost) {}

  open(board: string, m: Model) {
    this.model = m; this.progress = new Progress(board, this.h.storage())
    const g = groupParts(m.parts.map(o => ({ ref: o.ref, val: o.val })))
    this.groups = g.groups; this.skipped = g.skipped; this.byRef.clear()
    for (const x of this.groups) for (const r of x.refs) this.byRef.set(r, x)
    this.group = null; this.chosen = null; this.pulse = null; this.resetArmed = false
  }
  part(ref: string) { return this.model?.parts.find(o => o.ref === ref) ?? null }
  groupOf(ref: string) { return this.byRef.get(ref) ?? null }
  get total() { return this.groups.reduce((n, g) => n + g.refs.length, 0) }
  get placedCount() { return this.groups.reduce((n, g) => n + this.progress!.count(g.refs), 0) }

  openGroup(key: string | null) {
    this.group = key == null ? null : this.groups.find(g => g.key === key) ?? null
    this.chosen = null; this.pulse = null
    this.h.changed(); this.h.draw()
  }
  /** Make a part the chosen one: its group opens, the board can centre on it, and it pulses. */
  choose(ref: string | null, centre: boolean) {
    if (ref == null) { this.chosen = null; this.h.changed(); this.h.draw(); return }
    const g = this.groupOf(ref); if (!g) { this.h.say(`${ref} is not a part to place.`); return }
    if (g !== this.group) this.group = g
    this.chosen = ref; this.pulse = performance.now()
    const o = this.part(ref); if (o && centre) this.h.centre(o)
    this.h.changed(); this.h.draw()
  }
  tick(ref: string, on = !this.progress!.has(ref)) {
    this.progress!.set(ref, on); this.after(`${ref} ${on ? 'placed' : 'not placed'}.`)
  }
  tickGroup(g: Group, on: boolean) {
    const change = g.refs.filter(r => this.progress!.has(r) !== on)
    this.progress!.setMany(change, on); this.after(`${change.length} part${change.length === 1 ? '' : 's'} of ${g.label} ${on ? 'placed' : 'not placed'}.`)
  }
  private after(said: string) {
    this.h.say(said)
    if (!this.progress!.saved && !this.warned) { this.warned = true; this.h.toast('This browser is not keeping your progress. Use Export to save it.') }
    this.h.changed(); this.h.draw()
  }
  /** The previous or next part of the open group still to place, after the chosen one. */
  step(d: 1 | -1) {
    const g = this.group; if (!g) return
    const todo = g.refs.filter(r => !this.progress!.has(r)); if (!todo.length) { this.h.say(`Every part of ${g.label} is placed.`); return }
    const i = this.chosen ? g.refs.indexOf(this.chosen) : -1, n = g.refs.length
    for (let s = 1; s <= n; s++) { const r = g.refs[((i + d * s) % n + n) % n]; if (!this.progress!.has(r)) return this.choose(r, true) }
  }
  draw(): BuildDraw {
    return { refs: this.group ? new Set(this.group.refs) : null, placed: this.progress?.placed() ?? new Set(), chosen: this.hover && this.group?.refs.includes(this.hover) ? this.hover : this.chosen, pulse: this.hover ? null : this.pulse }
  }

  /** The checklist. q: the search box's text, which narrows the groups to those whose value or a part matches. */
  render(box: HTMLElement, q = '') {
    const P = this.progress!, total = this.total, done = this.placedCount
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
    rs.onclick = () => { if (!this.resetArmed) { this.resetArmed = true; this.h.changed(); return } this.resetArmed = false; P.reset(); this.after('Progress reset: no part is placed.') }
    acts.append(ex, im, rs); top.append(acts)
    const kids: Node[] = [top]
    if (!P.saved) kids.push(el('p', 'm notice', 'This browser is not keeping your progress (private window or storage full). Export it to keep it.'))
    if (this.groups.some(g => g.noValue)) kids.push(el('p', 'm', 'This board\'s data has no value for some parts, so those are grouped by type only. Values can be added when the data turns up.'))
    kids.push(el('p', 'm bhelp', 'Open a group to see where its parts go. Click a part on the board to choose it, click it again (or press Space) to tick it. [ and ] go to the previous and next part still to place.'))
    const side = this.model ? (r: string) => { const o = this.part(r)!; return o.th ? 2 : o.side } : () => 0
    const ql = q.trim().toLowerCase()
    let stage = 0
    for (const g of this.groups) {
      const n = P.count(g.refs), all = n === g.refs.length
      if (g !== this.group) {
        if (this.hidePlaced && all) continue
        if (this.sideOnly && !g.refs.some(r => { const s = side(r); return s === 2 || s === (this.viewSide ?? 0) })) continue
        if (ql && !g.label.toLowerCase().includes(ql) && !g.refs.some(r => r.toLowerCase() === ql || r.toLowerCase().startsWith(ql))) continue
      }
      if (g.stage !== stage) { stage = g.stage; kids.push(el('h3', 'bst', `${g.stage}. ${STAGES[g.stage]}`)) }
      const open = g === this.group, row = el('div', 'bgrp' + (open ? ' open' : '') + (all ? ' done' : ''))
      const cb = document.createElement('input'); cb.type = 'checkbox'; cb.className = 'checkbox checkbox-sm checkbox-primary'
      cb.checked = all; cb.indeterminate = n > 0 && !all; cb.setAttribute('aria-label', `All ${g.refs.length} of ${g.label} placed`)
      cb.onchange = () => this.tickGroup(g, cb.checked)
      const b = el('button', 'r bgb'); b.setAttribute('aria-expanded', String(open)); b.dataset.key = g.key
      b.append(el('span', 'bpm', open ? '−' : '+'), el('span', 'bv', g.label), el('span', 'bn', `× ${g.refs.length}`), el('span', 'bc', all ? '✓' : `${n}/${g.refs.length}`))
      b.onclick = () => this.openGroup(open ? null : g.key)
      row.append(cb, b); kids.push(row)
      if (open) {
        const ul = el('ul', 'bparts')
        for (const r of g.refs) {
          const on = P.has(r), li = el('li', (on ? 'done' : '') + (r === this.chosen ? ' chosen' : '')); li.dataset.ref = r
          const c = document.createElement('input'); c.type = 'checkbox'; c.className = 'checkbox checkbox-xs checkbox-primary'; c.checked = on; c.setAttribute('aria-label', `${r} placed`)
          c.onchange = () => this.tick(r, c.checked)
          const s = side(r), rb = el('button', 'bref', r); rb.title = `Show ${r} on the board`
          rb.onclick = () => this.choose(r, true)
          rb.onpointermove = e => { if (e.pointerType === 'mouse' && this.hover !== r) { this.hover = r; this.h.draw() } }   // moves only: a list redrawn under a resting mouse is not a hover
          rb.onmouseleave = () => { if (this.hover === r) { this.hover = null; this.h.draw() } }
          li.append(c, rb, el('span', 'bside', s === 2 ? 'through-hole' : s ? 'bottom' : 'top'))
          if (this.h.noted(r)) li.append(el('span', 'bnote', '✎'))
          ul.append(li)
        }
        kids.push(ul)
      }
    }
    if (this.skipped.length) kids.push(el('p', 'm', `Not placed, and not counted: ${this.skipped.length} mounting hole${this.skipped.length === 1 ? '' : 's'}, test point${this.skipped.length === 1 ? '' : 's'} and fiducials (${this.skipped.slice(0, 12).join(', ')}${this.skipped.length > 12 ? '…' : ''}).`))
    this.hover = null   // the rows are new; a stale hover would keep its crosshairs
    box.replaceChildren(...kids)
    if (this.chosen) box.querySelector(`li[data-ref="${CSS.escape(this.chosen)}"]`)?.scrollIntoView({ block: 'nearest' })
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
export function partAt(m: Model, x: number, y: number, side: 0 | 1): PartM | null {
  let best: PartM | null = null, area = Infinity
  for (const o of m.parts) {
    if (!(o.th || o.side === side)) continue
    const q = o.bb; if (x < q[0] || x > q[2] || y < q[1] || y > q[3]) continue
    const a = (q[2] - q[0]) * (q[3] - q[1]); if (a < area) { area = a; best = o }
  }
  return best
}
