/* Bench notes in the viewer (design 2026-12-19-quick-notes-design.md): flags on the board in 2D and 3D, the quick card at
   the pointer, dragging a flag to attach the note elsewhere, undo, and the Notes tab (one list per project, with the
   sets imported from files shown or hidden by source). */
import type { Model, PadM, PartM } from './model'
import { label, newId, Notes, where, type Anchor, type Note, type Overlay, type Status } from './notes'
import { nextStatus, STATUS, STATUSES } from './status'
import { el } from './panel'
import { flagAt, layout, type Flag, type FlagIn } from './flags'
import { drawDrag, drawFlags, FLAG_FONT } from './flagdraw'
import { anchorOf, cardTitle, dropLabel, flagLabel, type Under } from './quick'
import { NoteCard, phone } from './notecard'
import { COLOURS, NOTE_COLOURS, nextColour, type Colour } from './colour'
import { Undo } from './undo'

/** What notes need from the viewer. */
export interface NotesHost {
  model(): Model | null
  /** Where a note's point is on screen now, and whether it is turned away (3D) or on the far side (2D); null off the view. */
  screenOf(a: Anchor): [number, number, boolean] | null
  /** What is under a screen point of the board. */
  under(p: [number, number]): Under
  /** A part's box on screen (2D), to outline it while a flag is dragged onto it. */
  partBox(ref: string): [number, number, number, number] | null
  /** The stem height of the flags in the view now shown. */
  stem(): number
  /** The board area (the card is placed in it). */
  box: HTMLElement
  tip: HTMLElement
  draw(): void; render(): void; say(t: string): void; hideTip(): void
  /** A short message on the board; with undo, an Undo button for 8 seconds. */
  toast(t: string, undo?: () => void): void
  go(o: PartM, d?: PadM): void
  /** Bring a board point to the middle of the view. */
  centre(x: number, y: number): void
  /** Give the keyboard back to the board. */
  focusBoard(): void
  /** Move the board so screen point p sits above y (a docked card on a phone). */
  lift(p: [number, number], y: number): void
  /** Open the panel on its Notes tab. */
  showNotes(): void
}

const day = (t: number) => new Date(t).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
const first = (t: string, n = 60) => { const l = t.split('\n')[0]; return l.length > n ? l.slice(0, n - 1) + '…' : l }
const slug = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'notes'
const store = (): Storage | null => { try { const s = globalThis.localStorage; s.getItem('x'); return s } catch { return null } }
const sameAt = (a: Anchor, b: Anchor) => a.kind === b.kind && (a.kind === 'board' ? a.x === (b as { x: number }).x && a.y === (b as { y: number }).y
  : a.part === (b as { part: string }).part && (a.kind === 'part' || a.pin === (b as { pin: string }).pin))
const DRAFT = '~draft'

export class NotesUI {
  notes: Notes | null = null
  /** My notes drawn (Layers > Notes > My notes). */
  shown = true
  /** "Add note" under More: the next click opens the card for what is clicked. move: the next tap attaches this note there. */
  placing: null | { move?: string } = null
  readonly undo = new Undo()
  /** The flags as last laid out, for hit tests. */
  flags: Flag[] = []
  /** The flag (cluster key) under the pointer, and the cluster fanned out. */
  hot: string | null = null
  fan: string | null = null
  /** The note in the card: its id (DRAFT for a new one), where it is attached, and the text it had when opened. */
  cur: { id: string; at: Anchor; orig: string; into?: string; status?: Status; colour?: Colour } | null = null
  /** A flag being dragged: the note, the pointer, and what it would attach to there. */
  drag: { id: string; p: [number, number]; to: Anchor | null } | null = null
  readonly card: NoteCard
  private by: 'date' | 'ref' = 'date'
  private filter = ''
  private err = ''
  /** Owner of this project's exported file name. */
  projectName = ''
  constructor(private h: NotesHost) { this.card = new NoteCard(h.box) }
  private get word() { return this.h.model()?.pin ?? 'pin' }
  /** "Note on U5 pin 6", "Spot note" (never "Note on On the board"). */
  private what(n: Note | Anchor) { const a = 'at' in n ? n.at : n; return a.kind === 'board' ? 'Spot note' : 'Note on ' + label({ id: '', at: a, text: '', t: 0 }, this.word) }

  /** scope: the project whose notes these are ('' the board's default project). */
  open(board: string, scope = '') { this.closeCard(); this.notes = new Notes(board, store(), scope); this.placing = null; this.drag = null; this.fan = null; this.undo.clear() }

  /** Every note drawn on the board, with its set: My notes when shown, each imported set unless hidden. */
  visible(): [Note, Overlay][] {
    if (!this.notes) return []
    const mine = this.notes.active.id
    return this.notes.everything().filter(([, o]) => o.id === mine ? this.shown : !o.hidden)
  }
  overlayOf(n: Note) { return this.notes?.everything().find(([x]) => x.id === n.id)?.[1] ?? null }
  private byId(id: string) { return this.notes?.everything().find(([x]) => x.id === id)?.[0] ?? null }
  /** The note on a pin or part in any set, My notes first. */
  on(a: Anchor): [Note, Overlay] | null {
    if (!this.notes || a.kind === 'board') return null
    const all = this.notes.everything().filter(([n]) => sameAt(n.at, a))
    return all.find(([, o]) => o.id === this.notes!.active.id) ?? all[0] ?? null
  }
  count() { return this.notes?.everything().length ?? 0 }
  any() { return !!this.notes?.active.notes.length }

  // ---- flags
  /** Lay out and draw the flags (and a flag being dragged) on a canvas in screen pixels; keeps the card by its note. */
  drawFlags(cx: CanvasRenderingContext2D, W: number, H: number) {
    const m = this.h.model(); if (!m || !this.notes) { this.flags = []; return }
    const mine = this.notes.active.id, items: FlagIn[] = []
    for (const [n, o] of this.visible()) {
      if (this.drag?.id === n.id) continue
      const s = this.h.screenOf(n.at); if (!s) continue
      items.push({ id: n.id, x: s[0], y: s[1], label: flagLabel(n), mine: o.id === mine, far: s[2], status: n.status, colour: this.cur?.id === n.id && this.card.writing ? this.cur.colour : n.colour })
    }
    if (this.cur?.id === DRAFT) { const s = this.h.screenOf(this.cur.at); if (s) items.push({ id: DRAFT, x: s[0], y: s[1], label: '', mine: true, status: this.cur.status, colour: this.cur.colour }) }
    cx.save(); cx.font = FLAG_FONT
    this.flags = layout(items, { stem: this.h.stem(), measure: t => cx.measureText(t).width, open: this.fan, W, H })
    cx.restore()
    drawFlags(cx, this.flags, this.hot, this.cur?.id ?? null)
    if (this.drag) {
      const t = this.drag.to, s = t && t.kind !== 'part' ? this.h.screenOf(t) : null
      const box = t?.kind === 'part' ? this.h.partBox(t.part) : null, ring = t?.kind === 'part' && !box ? this.h.screenOf(t) : s
      drawDrag(cx, this.drag.p, t ? dropLabel(t, m) : 'Not on the board', ring ? [ring[0], ring[1]] : null, box)
    }
    if (this.cur) { const s = this.h.screenOf(this.cur.at); if (s) this.card.place([s[0], s[1]]) }
  }
  /** The flag under a screen point. */
  flagAt(p: [number, number], touch = false): Flag | null { return flagAt(this.flags, p[0], p[1], touch ? 8 : 3) }
  /** The pointer is over flag f (or nothing): highlight it and show its note in the tooltip. Returns whether it is a flag. */
  hover(f: Flag | null, p: [number, number]): boolean {
    const k = f?.key ?? null; if (k !== this.hot) { this.hot = k; this.h.draw() }
    if (!f) return false
    const tip = this.h.tip
    if (f.count > 1) tip.replaceChildren(el('b', '', `${f.count} notes here`), el('div', 'm', 'Click to show each one'))
    else { const n = this.byId(f.ids[0]); if (!n) return false; tip.replaceChildren(...this.tipFor(n)) }
    tip.classList.remove('card'); tip.classList.add('note'); tip.style.display = 'block'
    tip.style.left = Math.max(6, Math.min(p[0] + 14, this.h.box.clientWidth - tip.offsetWidth - 6)) + 'px'
    tip.style.top = Math.max(6, Math.min(p[1] + 14, this.h.box.clientHeight - tip.offsetHeight - 6)) + 'px'
    return true
  }
  /** A click or tap on a flag: a cluster fans out (or folds again), one note opens in the card. */
  press(f: Flag) {
    if (f.count > 1) { this.fan = f.key; this.h.draw(); this.h.say(`${f.count} notes here, shown one above the other.`); return }
    if (this.fan && f.key !== this.fan) this.fan = null
    const n = this.byId(f.ids[0]); if (n) this.read(n)
  }

  // ---- the card
  /** A quick note at screen point p on what is there (or on `at`): a note already on that pin or part opens to write more. */
  quick(p: [number, number] | null, mod: { shift?: boolean; alt?: boolean } = {}, at?: Anchor | null) {
    const m = this.h.model(); if (!m || !this.notes) return
    const a = at ?? (p ? anchorOf(this.h.under(p), mod) : null)
    if (!a) { this.h.say('Point at the board to add a note there.'); return }
    const had = this.on(a)
    if (had) return this.write(had[0], true)
    this.write({ id: DRAFT, at: a, text: '', t: Date.now() }, false)
  }
  /** Write a note in the card: a new one (id DRAFT), or an existing one with the caret at its end. */
  write(n: Note, caretEnd: boolean, text = n.text) {
    const m = this.h.model(); if (!m) return
    this.commit()
    this.h.hideTip()
    this.placing = null; this.syncPlace()
    const isNew = n.id === DRAFT, o = isNew ? null : this.overlayOf(n)
    if (!isNew && !this.visible().some(([x]) => x.id === n.id)) { if (o && o.id !== this.notes!.active.id) this.notes!.setHidden(o.id, false); else this.setShown(true) }
    this.cur = { id: n.id, at: n.at, orig: n.text, into: o?.id, status: n.status, colour: n.colour }
    const [title, sub] = cardTitle(n.at, m), p = this.pointOf(n.at)
    this.card.show({ at: p, title, sub, text, mode: 'write', caretEnd: caretEnd || text !== n.text, extra: [this.statusRow(n.status, s => { if (this.cur) this.cur.status = s; this.h.draw() }), this.colourRow(n.colour, c => { if (this.cur) this.cur.colour = c; this.tint(c); this.h.draw() })],
      save: t => this.saveText(t), cancel: t => this.cancel(t) })
    this.tint(n.colour); this.dock(p); this.h.draw()
    this.h.say(`${title}${sub ? ', ' + sub : ''}. Type, then Enter to save, Escape to cancel.`)
  }
  /** Show a note in the card to read: Edit, + Add line, Move, Delete. */
  read(n: Note) {
    const m = this.h.model(); if (!m || !this.notes) return
    this.commit(); this.h.hideTip()
    const o = this.overlayOf(n), [title, sub] = cardTitle(n.at, m), p = this.pointOf(n.at)
    this.cur = { id: n.id, at: n.at, orig: n.text, into: o?.id }
    this.card.show({ at: p, title, sub, text: n.text || '(no text)', mode: 'read', extra: [this.statusRow(n.status, s => this.setStatusOf(n.id, s, true)), this.colourRow(n.colour, c => this.setColourOf(n.id, c, true))], meta: (o && o.id !== this.notes.active.id ? 'From ' + (o.title) : 'My notes') + ' · ' + day(n.t),
      edit: () => this.write(n, true), addLine: () => this.write(n, true, n.text.replace(/\s+$/, '') + '\n' + day(Date.now()) + ': '),
      move: () => this.startPlace(n.id), remove: () => this.remove(n.id), save: () => {}, cancel: () => this.closeCard(true) })
    this.tint(n.colour); this.dock(p); this.h.draw(); this.h.say(`${title}: ${first(n.text, 120)}`)
  }
  private pointOf(a: Anchor): [number, number] { const s = this.h.screenOf(a); return s ? [s[0], s[1]] : [this.h.box.clientWidth / 2, this.h.box.clientHeight / 2] }
  /** On a phone the card docks at the bottom: move the board so the noted point stays above it. */
  private dock(p: [number, number]) { if (phone()) this.h.lift(p, this.card.top - 50) }
  private saveText(t: string) {
    const c = this.cur; if (!c || !this.notes) return
    const text = t.trim(), isNew = c.id === DRAFT
    if (!text && !c.status && !c.colour) {
      this.closeCard(true)
      if (!isNew) this.remove(c.id)
      return
    }
    const n: Note = { id: isNew ? newId() : c.id, at: c.at, text, t: Date.now(), ...c.status ? { status: c.status } : {}, ...c.colour ? { colour: c.colour } : {} }
    this.notes.save(n, c.into)
    this.closeCard(true); this.h.render()
    this.h.toast(`${this.what(n)} saved${this.notes.saved ? '' : ', but this browser is not keeping notes: save the project before you close the page'}.`)
  }
  private cancel(t: string) {
    const c = this.cur; this.closeCard(true)
    if (c && t.trim() && t.trim() !== c.orig.trim()) {
      const n: Note = c.id === DRAFT ? { id: DRAFT, at: c.at, text: '', t: Date.now() } : this.byId(c.id) ?? { id: DRAFT, at: c.at, text: '', t: Date.now() }
      this.h.toast('Note not saved.', () => this.write(n, true, t))
    }
  }
  /** Close the card; keyboard back to the board if it was in the card. */
  closeCard(focus = false) {
    const had = this.card.close(); this.cur = null
    if (had || focus) this.h.focusBoard()
    this.h.draw()
  }
  /** Save the note being written if its text changed (board switch, another note opened). */
  commit() {
    const c = this.cur; if (!c) return
    if (this.card.writing && this.notes) {
      const t = this.card.text.trim()
      const old = c.id === DRAFT ? null : this.byId(c.id)
      if (t && (t !== c.orig.trim() || c.status !== old?.status || c.colour !== old?.colour)) { const n: Note = { id: c.id === DRAFT ? newId() : c.id, at: c.at, text: t, t: Date.now(), ...c.status ? { status: c.status } : {}, ...c.colour ? { colour: c.colour } : {} }; this.notes.save(n, c.into); this.h.toast(`${this.what(n)} saved.`) }
    }
    this.card.close(); this.cur = null
  }
  get editing() { return this.card.writing }

  // ---- status keys (1 OK, 2 Bad, 3 Check): on what is under the pointer, or the flag there
  /** A status key: the same key again clears it, another changes it. A note with no text and no status goes away. */
  statusKey(s: Status, p: [number, number] | null, mod: { shift?: boolean; alt?: boolean } = {}, at?: Anchor | null) {
    const m = this.h.model(); if (!m || !this.notes) return
    const f = p ? this.flagAt(p) : null
    if (f && f.count === 1) return this.setStatusOf(f.ids[0], nextStatus(this.byId(f.ids[0])?.status, s))
    const a = at ?? (p ? anchorOf(this.h.under(p), mod) : null)
    if (!a) { this.h.say('Point at a pin, a part or the board to mark it.'); return }
    const had = this.on(a)
    if (had) return this.setStatusOf(had[0].id, nextStatus(had[0].status, s))
    const n: Note = { id: newId(), at: a, text: '', t: Date.now(), status: s }
    this.notes.save(n)
    const msg = `${this.what(n).replace(/^Note on /, '')}: ${STATUS[s].word}.`
    this.undo.push(msg, () => { this.notes!.remove(n.id); this.h.render(); this.h.draw() })
    this.h.render(); this.h.draw(); this.h.toast(msg + ' N adds text.', () => this.undoLast())
  }
  /** Set (or clear, with undefined) a note's status, with Undo; reopen it if it is in the card. */
  setStatusOf(id: string, s: Status | undefined, reopen = false) {
    if (!this.notes) return
    const n = this.byId(id); if (!n) return
    const o = this.overlayOf(n)!, was = { ...n }, where = this.what(n).replace(/^Note on /, '')
    if (!s && !n.text.trim() && !n.colour) { this.closeCard(); this.notes.remove(id) }
    else { const v: Note = { ...n }; if (s) v.status = s; else delete v.status; this.notes.save(v, o.id) }
    const msg = `${where}: ${s ? STATUS[s].word : 'no status'}.`
    this.undo.push(msg, () => { this.notes!.restore(was, o.id); this.h.render(); this.h.draw() })
    this.h.render(); this.h.draw(); this.h.toast(msg, () => this.undoLast())
    if (reopen) { const x = this.byId(id); if (x) this.read(x) }
  }
  /** OK, Bad and Check as buttons (for touch, and to see the status in the card). */
  private statusRow(cur: Status | undefined, set: (s: Status | undefined) => void): HTMLElement {
    const row = el('div', 'qstat'); row.setAttribute('role', 'group'); row.setAttribute('aria-label', 'Status')
    let now = cur
    for (const s of STATUSES) {
      const d = STATUS[s], b = el('button', 'btn btn-xs qs qs-' + s); b.type = 'button'
      b.append(el('span', 'qsg qsg-' + d.shape, d.sign), d.word); b.title = `${d.word} (key ${d.key})`
      b.setAttribute('aria-pressed', String(cur === s))
      b.onclick = () => { now = nextStatus(now, s); for (const x of row.querySelectorAll('button')) x.setAttribute('aria-pressed', String(x === b && !!now)); set(now) }
      row.append(b)
    }
    return row
  }

  // ---- note colours (White, Red, Green, Yellow; none is the theme's note colour)
  /** Set (or clear, with undefined) a note's colour, with Undo; reopen it if it is in the card. */
  setColourOf(id: string, c: Colour | undefined, reopen = false) {
    if (!this.notes) return
    const n = this.byId(id); if (!n) return
    const o = this.overlayOf(n)!, was = { ...n }, where = this.what(n).replace(/^Note on /, '')
    if (!c && !n.text.trim() && !n.status) { this.closeCard(); this.notes.remove(id) }
    else { const v: Note = { ...n }; if (c) v.colour = c; else delete v.colour; this.notes.save(v, o.id) }
    const msg = `${where}: ${c ? NOTE_COLOURS[c].word.toLowerCase() : 'no colour'}.`
    this.undo.push(msg, () => { this.notes!.restore(was, o.id); this.h.render(); this.h.draw() })
    this.h.render(); this.h.draw(); this.h.toast(msg, () => this.undoLast())
    if (reopen) { const x = this.byId(id); if (x) this.read(x) }
  }
  /** The card's edge in the note's colour (the theme's note colour when it has none). */
  private tint(c: Colour | undefined) { this.card.el.style.borderLeftColor = c ? NOTE_COLOURS[c].fill : '' }
  /** White, Red, Green and Yellow as swatches: the chosen one ringed with a tick, the same one again clears it. */
  private colourRow(cur: Colour | undefined, set: (c: Colour | undefined) => void): HTMLElement {
    const row = el('div', 'qcol'); row.setAttribute('role', 'group'); row.setAttribute('aria-label', 'Colour')
    row.append(el('span', 'qcl', 'Colour'))
    let now = cur
    const mark = () => { for (const x of row.querySelectorAll<HTMLButtonElement>('button')) { const on = x.dataset.c === now; x.setAttribute('aria-pressed', String(on)); x.firstElementChild!.textContent = on ? '✓' : '' } }
    for (const c of COLOURS) {
      const d = NOTE_COLOURS[c], b = el('button', 'qc'); b.type = 'button'; b.dataset.c = c
      const dot = el('span', 'qcd'); dot.style.background = d.fill; dot.style.borderColor = d.edge; dot.style.color = d.ink
      b.append(dot); b.setAttribute('aria-label', d.word); b.title = d.word + ' (again: no colour)'
      b.onclick = e => {
        now = nextColour(now, c); mark(); set(now)
        if (e.detail > 0) (this.card.el.querySelector('textarea') as HTMLTextAreaElement | null)?.focus({ preventScroll: true })   // a click: back to typing
      }
      row.append(b)
    }
    mark()
    return row
  }

  // ---- delete and move, each with Undo
  remove(id: string) {
    if (!this.notes) return
    const r = this.notes.remove(id); if (!r) return
    if (this.cur?.id === id) this.closeCard(true)
    const [n, into] = r, msg = `${this.what(n)} deleted.`
    this.undo.push(msg, () => { this.notes!.restore(n, into); this.h.render(); this.h.draw(); this.h.say(`${this.what(n)} back.`) })
    this.h.render(); this.h.draw(); this.h.toast(msg, () => this.undoLast())
  }
  /** Attach a note somewhere else; text and date stay. */
  moveTo(id: string, to: Anchor) {
    const m = this.h.model(); if (!this.notes || !m) return
    const n = this.byId(id); if (!n || sameAt(n.at, to)) return
    const was = this.notes.move(id, to)!, msg = `Note moved ${dropLabel(to, m)}.`
    this.undo.push(msg, () => { this.notes!.move(id, was); this.h.render(); this.h.draw(); this.h.say('Note moved back.') })
    this.h.render(); this.h.draw(); this.h.toast(msg, () => this.undoLast())
  }
  /** Undo the last delete or move. */
  undoLast() { const l = this.undo.undo(); if (l) this.h.toast('Undone: ' + l.replace(/\.$/, '') + '.'); else this.h.say('Nothing to undo.') }

  // ---- dragging a flag onto another pin, part or spot
  startDrag(f: Flag, p: [number, number]) {
    if (f.count > 1 || !this.byId(f.ids[0])) return false
    if (this.cur) this.commit()
    this.card.close(); this.cur = null; this.h.tip.style.display = 'none'
    this.drag = { id: f.ids[0], p, to: null }; this.dragTo(p); return true
  }
  dragTo(p: [number, number]) {
    const d = this.drag; if (!d) return
    d.p = p; d.to = anchorOf(this.h.under(p), {})
    const m = this.h.model(); if (m) this.h.say(d.to ? dropLabel(d.to, m) : 'Not on the board')
    this.h.draw()
  }
  /** Let go: the note is attached to what is under the pointer. Esc (ok false) puts it back. */
  endDrag(ok: boolean) {
    const d = this.drag; if (!d) return
    this.drag = null
    if (ok && d.to) this.moveTo(d.id, d.to); else { this.h.draw(); if (!ok) this.h.say('Move cancelled.') }
  }

  // ---- "Add note" under More, and Move on touch: the next click or tap says where
  togglePlace(on = !this.placing) { this.placing = on ? {} : null; this.syncPlace(); if (on) this.h.say('Click a pin, a part or the board where the note goes. Escape cancels.') }
  startPlace(id: string) {
    this.closeCard(); this.placing = { move: id }; this.syncPlace()
    this.h.say('Tap the pin, part or spot to attach the note to. Escape cancels.')
  }
  /** A click while placing: a new note there, or the note being moved attached there. */
  place(p: [number, number], mod: { shift?: boolean; alt?: boolean } = {}) {
    const pl = this.placing; if (!pl) return false
    this.placing = null; this.syncPlace()
    if (pl.move) { const to = anchorOf(this.h.under(p), mod); if (to) this.moveTo(pl.move, to); return true }
    this.quick(p, mod); return true
  }
  syncPlace() {
    document.getElementById('nadd')?.setAttribute('aria-pressed', String(!!this.placing && !this.placing.move))
    const c = document.getElementById('c'); if (c) c.style.cursor = this.placing ? 'copy' : ''
    const h = document.getElementById('placing')
    if (h) { h.hidden = !this.placing; const t = h.querySelector('span'); if (t) t.textContent = this.placing?.move ? 'Tap where the note goes' : 'Click where the note goes' }
  }

  /** Go to a note: bring it into view and open it in the card. */
  goTo(n: Note) {
    const m = this.h.model(); if (!m) return
    const p = where(n, m); if (!p) return
    if (n.at.kind !== 'board') { const o = m.parts.find(x => x.ref === (n.at as { part: string }).part)!; this.h.go(o, n.at.kind === 'pin' ? o.pads.find(d => d.n === (n.at as { pin: string }).pin) : undefined) }
    else this.h.centre(p[0], p[1])
    this.read(n)
  }
  /** Go to the next (1) or previous (-1) note on this board, in board order (parts and pins by reference). */
  step(d: 1 | -1) {
    const m = this.h.model(); if (!m || !this.notes) return
    const key = (n: Note) => n.at.kind === 'board' ? '~' + n.id : n.at.part + (n.at.kind === 'pin' ? '.' + n.at.pin : '')
    const list = this.visible().map(([n]) => n).filter(n => where(n, m)).sort((a, b) => key(a).localeCompare(key(b), undefined, { numeric: true }))
    if (!list.length) { this.h.say('This board has no notes yet.'); return }
    const i = list.findIndex(n => n.id === this.cur?.id), n = list[(i < 0 ? (d > 0 ? 0 : list.length - 1) : (i + d + list.length) % list.length)]
    this.goTo(n)
  }
  setShown(on: boolean) { this.shown = on; const c = document.getElementById('not') as HTMLInputElement | null; if (c) c.checked = on; this.h.draw() }

  /** A note's text for a hover tooltip. */
  tipFor(n: Note): Node[] {
    const o = this.overlayOf(n), t = n.text.length > 300 ? n.text.slice(0, 299) + '…' : n.text, mine = o?.id === this.notes?.active.id
    return [el('b', '', this.what(n).replace(/^Note on /, '') + (n.status ? ' · ' + STATUS[n.status].word : '') + (n.colour ? ' · ' + NOTE_COLOURS[n.colour].word : '')), el('div', 'ntext', t || '(no text)'), el('div', 'm', (mine ? '' : 'From ' + o?.title + ' · ') + day(n.t) + ' · click to open, drag to move')]
  }

  /** The note section of the part view: the part's note and, with a chosen pin, the pin's note. */
  partSection(p: PartM, pin: PadM | null): HTMLElement {
    const box = el('div', 'nsec')
    const one = (a: Anchor, what: string) => {
      const hit = this.on(a), r = el('div', 'nrow')
      if (hit) {
        const [n, o] = hit, b = el('button', 'btn btn-xs', 'Edit'); b.onclick = () => this.write(n, true)
        r.classList.add('nbox'); r.append(el('div', 'ntext', n.text), el('div', 'm', what + ' · ' + (o.id === this.notes!.active.id ? 'My notes' : 'From ' + o.title) + ' · ' + day(n.t) + ' '), b)
      } else {
        const b = el('button', 'btn btn-xs', '+ Note on ' + what); b.title = 'Or point at it on the board and press N'; b.onclick = () => this.quick(null, {}, a)
        r.append(b)
      }
      box.append(r)
    }
    one({ kind: 'part', part: p.ref }, p.ref)
    if (pin) one({ kind: 'pin', part: p.ref, pin: pin.n }, this.word + ' ' + pin.n)
    return box
  }
  /** Notes whose text, place or set matches a search. */
  searchSection(q: string): HTMLElement | null {
    const t = q.trim().toLowerCase(), m = this.h.model(); if (!t || !this.notes || !m) return null
    const hits = this.notes.everything().filter(([n, o]) => (n.text + ' ' + label(n, this.word) + ' ' + o.title + (n.status ? ' ' + STATUS[n.status].word : '') + (n.colour ? ' ' + n.colour : '')).toLowerCase().includes(t))
    if (!hits.length) return null
    const box = el('div'); box.append(el('h2', '', 'Notes (' + hits.length + ')'))
    for (const [n, o] of hits.slice(0, 80)) box.append(this.row(n, o, m))
    return box
  }
  private row(n: Note, o: Overlay, m: Model) {
    const r = el('button', 'r nr' + (n.id === this.cur?.id ? ' cur' : '')), l = el('span'), here = where(n, m), mine = o.id === this.notes!.active.id
    l.append(...n.colour ? [colourChip(n.colour), ' '] : [], n.status ? statusBadge(n.status) : '⚑', ' ' + (n.at.kind === 'board' ? 'Board spot' : label(n, this.word)) + ' ', el('span', 'sd', day(n.t) + (mine ? '' : ' · from ' + o.title)))
    const tx = first(n.text) || (n.status ? STATUS[n.status].word : '')
    r.append(l, el('span', '', here ? tx : tx + ' (not on this board)'))
    r.onclick = () => this.goTo(n); r.disabled = !here
    return r
  }

  /** Layers > Notes: My notes, and one switch per imported set. */
  renderLayers(box: HTMLElement) {
    const N = this.notes; box.replaceChildren(); if (!N) return
    for (const o of N.sources()) {
      const l = el('label', 'c'), c = el('input'); c.type = 'checkbox'; c.className = 'toggle toggle-xs toggle-primary'; c.checked = !o.hidden; c.dataset.src = o.id
      c.onchange = () => { N.setHidden(o.id, !c.checked); this.h.render(); this.h.draw() }
      l.append(c, 'From ' + o.title); l.title = `${o.notes.length} notes${o.from ? ', from the file ' + o.from : ''}`; box.append(l)
    }
  }
  /** The Notes tab: every note of the project, the imported sets, export and import. */
  renderTab(box: HTMLElement) { box.replaceChildren(this.panel()) }
  exportMine() {
    const N = this.notes; if (!N) return
    const title = this.projectName || 'My notes', a = el('a'); a.href = URL.createObjectURL(new Blob([N.exportFile(N.active.id, title)], { type: 'application/json' }))
    a.download = `${N.board}-${slug(title)}-${new Date().toISOString().slice(0, 10)}.notes.json`; a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000); this.h.toast(`Exported your ${N.active.notes.length} notes. Send the file with the board.`)
  }
  async importFile(f: File) {
    const N = this.notes; if (!N) return
    try {
      if (f.size > 2_000_000) throw new Error('This file is too large to be a notes file.')
      const r = N.import(await f.text(), f.name)
      this.h.showNotes(); this.h.render(); this.h.draw()
      const parts = [`${r.added} new`, `${r.updated} updated`, `${r.kept} unchanged`]
      if (r.removed) parts.push(`${r.removed} deleted there`)
      if (r.conflicts) parts.push(`${r.conflicts} changed on both sides, both versions kept`)
      if (r.skipped) parts.push(`${r.skipped} unreadable skipped`)
      this.h.toast(`Imported "${r.overlay}": ${parts.join(', ')}.` + (N.saved ? '' : ' This browser could not keep them: save the project before closing.'))
    } catch (e) { this.err = (e as Error).message; this.h.toast(this.err); this.h.showNotes(); this.h.render() }
  }
  panel(): HTMLElement {
    const N = this.notes!, box = el('div', 'npanel'), m = this.h.model()!, all = N.everything()
    const hd = el('h2', '', 'Notes (' + all.length + ')')
    if (all.length > 1) { const sb = el('button', 'btn btn-xs', this.by === 'date' ? 'Sort by part' : 'Sort by date'); sb.onclick = () => { this.by = this.by === 'date' ? 'ref' : 'date'; this.h.render() }; hd.append(sb) }
    box.append(hd)
    if (this.err) { box.append(el('p', 'm notice', this.err)); this.err = '' }
    if (!N.saved) box.append(el('p', 'm notice', 'This browser is not keeping notes. Save the project before you close the page.'))
    if (N.warning) box.append(el('p', 'm notice', N.warning))
    if (!all.length) box.append(el('p', 'm', 'No notes yet. Point at a pin, a part or any spot of the board and press N, or double-click it (long-press on a touch screen). Type, then Enter.'))
    else {
      const f = el('input', 'input input-sm nfilt'); f.type = 'search'; f.id = 'nfilter'; f.placeholder = 'Filter notes'; f.value = this.filter; f.setAttribute('aria-label', 'Filter notes by text, part or pin')
      f.oninput = () => { this.filter = f.value; const pos = f.selectionStart; this.h.render(); const g = document.getElementById('nfilter') as HTMLInputElement | null; g?.focus(); if (g && pos != null) g.setSelectionRange(pos, pos) }
      if (all.length > 3 || this.filter) box.append(f)
    }
    const key = (n: Note) => n.at.kind === 'board' ? '~' : n.at.part + (n.at.kind === 'pin' ? '.' + n.at.pin : '')
    const q = this.filter.trim().toLowerCase()
    const list = all.filter(([n, o]) => !q || (n.text + ' ' + label(n, this.word) + ' ' + o.title + (n.status ? ' ' + STATUS[n.status].word : '') + (n.colour ? ' ' + n.colour : '')).toLowerCase().includes(q))
      .sort(this.by === 'date' ? (a, b) => b[0].t - a[0].t : (a, b) => key(a[0]).localeCompare(key(b[0]), undefined, { numeric: true }))
    for (const [n, o] of list) box.append(this.row(n, o, m))
    const srcs = N.sources()
    if (srcs.length) {
      box.append(el('h2', '', 'Notes from files'))
      for (const o of srcs) {
        const r = el('div', 'nsrc'), sw = el('label', 'c'), c = el('input'); c.type = 'checkbox'; c.className = 'toggle toggle-xs toggle-primary'; c.checked = !o.hidden
        c.onchange = () => { N.setHidden(o.id, !c.checked); this.h.render(); this.h.draw() }
        sw.append(c, `${o.title} (${o.notes.length})`); sw.title = 'Shown on the board' + (o.from ? '. From the file ' + o.from : '')
        const ad = el('button', 'btn btn-xs', 'Move into my notes'); ad.onclick = () => { N.adopt(o.id); this.h.render(); this.h.draw(); this.h.toast(`"${o.title}" is now part of your notes.`) }
        const rm = el('button', 'btn btn-xs', 'Remove')
        rm.onclick = () => {
          const y = el('button', 'btn btn-xs btn-error', 'Remove'), k = el('button', 'btn btn-xs', 'Keep')
          y.onclick = () => { N.removeOverlay(o.id); this.h.render(); this.h.draw(); this.h.toast(`Removed "${o.title}".`) }; k.onclick = () => this.h.render()
          r.replaceChildren(el('span', 'm', `Remove "${o.title}" and its ${o.notes.length} notes? `), y, k); k.focus()
        }
        r.append(sw, ad, rm); box.append(r)
      }
    }
    const bar = el('div', 'nbar'), ex = el('button', 'btn btn-sm', 'Export my notes'); ex.id = 'nexp'; ex.title = 'Save your notes on this board to a file, to send to someone (Save project keeps everything)'
    ex.onclick = () => this.exportMine()
    const im = el('button', 'btn btn-sm', 'Import notes'); im.title = 'Open a notes file someone sent you: its notes are shown beside yours'
    const file = el('input'); file.type = 'file'; file.accept = '.json,application/json'; file.id = 'nimp'; file.hidden = true
    im.onclick = () => file.click(); file.onchange = () => { const f = file.files?.[0]; file.value = ''; if (f) this.importFile(f) }
    bar.append(ex, im, file); box.append(bar)
    box.append(el('p', 'm', 'N adds a note where you point (Shift+N: the part, Alt+N: the board spot); 1, 2 and 3 mark it OK, Bad or Check. Drag a flag to attach it elsewhere. [ and ] go through the notes; Ctrl+Z undoes a delete or move.'))
    return box
  }
}
/** A status as a small sign in its shape and colour, with its word for screen readers. */
export function statusBadge(s: Status): HTMLElement {
  const d = STATUS[s], b = el('span', 'qsg qsg-' + d.shape, d.sign); b.style.background = d.colour; b.setAttribute('role', 'img'); b.setAttribute('aria-label', d.word); b.title = d.word; return b
}
/** A note's colour as a small chip, named for screen readers. */
export function colourChip(c: Colour): HTMLElement {
  const d = NOTE_COLOURS[c], b = el('span', 'ncol'); b.style.background = d.fill; b.style.borderColor = d.edge; b.setAttribute('role', 'img'); b.setAttribute('aria-label', d.word); b.title = d.word; return b
}
