import type { Model, PadM, PartM } from './model'
import { label, newId, Notes, where, type Anchor, type Note, type Overlay } from './notes'
import { el } from './panel'
import type { Viewport } from './view'

/** What notes need from the viewer. */
export interface NotesHost {
  model(): Model | null; view: Viewport; tip: HTMLElement
  draw(): void; render(): void; say(t: string): void; toast(t: string): void; go(o: PartM, d?: PadM): void; hideTip(): void
  /** Open the panel on its Notes tab. */
  showNotes(): void
}
/** A note marker to draw: note, board position, whether its overlay is the one being edited. */
export type Placed = [Note, number, number, boolean]

const day = (t: number) => new Date(t).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
const first = (t: string, n = 60) => { const l = t.split('\n')[0]; return l.length > n ? l.slice(0, n - 1) + '…' : l }
const slug = (t: string) => t.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'notes'
const store = (): Storage | null => { try { const s = globalThis.localStorage; s.getItem('x'); return s } catch { return null } }

/** Bench notes in the viewer: the editor card, the Notes panel, the part's note section and the markers. */
export class NotesUI {
  notes: Notes | null = null
  editing: Note | null = null
  placing = false
  shown = true
  private err = ''
  private orig = ''
  /** Sort order of the notes list. */
  private by: 'date' | 'ref' = 'date'
  /** The note card (reading or writing a note), at the top of the Notes tab. */
  readonly card = el('div', 'ncard')
  constructor(private h: NotesHost) {}
  /** What a pad is called on the open board. */
  private get word() { return this.h.model()?.pin ?? 'pin' }

  /** scope: the project whose notes these are ('' the board's default project). */
  open(board: string, scope = '') { this.notes = new Notes(board, store(), scope); this.editing = null; this.placing = false }

  /** Every note that can be placed on this board, for drawing and hit testing. */
  placed(): Placed[] {
    const m = this.h.model(); if (!m || !this.notes || !this.shown) return []
    const act = this.notes.active.id
    return this.notes.everything().flatMap(([n, o]) => { const p = where(n, m); return p ? [[n, p[0], p[1], o.id === act] as Placed] : [] })
  }
  /** The note on a pin or part in any overlay, the active one first. */
  on(a: Anchor): [Note, Overlay] | null {
    if (!this.notes) return null
    const all = this.notes.everything().filter(([n]) => n.at.kind === a.kind && n.at.kind !== 'board' && n.at.part === (a as { part: string }).part && (a.kind === 'part' || (n.at as { pin: string }).pin === (a as { pin: string }).pin))
    return all.find(([, o]) => o.id === this.notes!.active.id) ?? all[0] ?? null
  }
  overlayOf(n: Note) { return this.notes?.everything().find(([x]) => x.id === n.id)?.[1] ?? null }

  /** The card for writing or editing a note, at screen point p. */
  edit(n: Note | null, at: Anchor, p: [number, number]) {
    if (!this.notes) return
    this.commit()   // a note being written is saved, never dropped, when another one is opened
    const note = n ?? { id: newId(), at, text: '', t: Date.now() }, isNew = !n
    this.editing = note; this.orig = note.text; this.placing = false; this.syncPlace()
    if (!this.shown) { this.shown = true; const c = document.getElementById('not') as HTMLInputElement | null; if (c) c.checked = true }
    const ta = el('textarea', 'textarea'); ta.value = note.text; ta.rows = 5; ta.id = 'nte'; ta.setAttribute('aria-label', 'Note text')
    ta.placeholder = 'What you measured, tried or replaced'
    const o = isNew ? this.notes.active : this.overlayOf(note)
    const save = el('button', 'btn btn-sm btn-primary', 'Save'), cancel = el('button', 'btn btn-sm', 'Cancel'), row = el('div', 'nbtn')
    row.append(save, cancel)
    if (!isNew) { const del = el('button', 'btn btn-sm', 'Delete'); del.onclick = () => { this.notes!.remove(note.id); this.close(`Note on ${label(note, this.word)} deleted.`) }; row.append(del) }
    /** Cancel and Escape ask first when the text was changed. */
    const cancelAsk = () => {
      if (ta.value.trim() === this.orig.trim()) return this.close('')
      const q = el('span', 'm', 'Discard your changes? '), yes = el('button', 'btn btn-sm', 'Discard'), no = el('button', 'btn btn-sm btn-primary', 'Keep writing')
      yes.onclick = () => this.close('Changes discarded.'); no.onclick = () => { row.replaceChildren(...keep); ta.focus() }
      const keep = [...row.childNodes]; row.replaceChildren(q, yes, no); no.focus()
    }
    save.onclick = () => {
      const t = ta.value.trim()
      if (!t) { if (!isNew) this.notes!.remove(note.id); this.close(isNew ? '' : `Note on ${label(note, this.word)} deleted.`); return }
      this.notes!.save({ ...note, text: t, t: Date.now() })
      this.close(`Note on ${label(note, this.word)} saved${this.notes!.saved ? '' : ', but this browser is not keeping notes: export them before you close the page'}.`)
    }
    cancel.onclick = cancelAsk
    ta.oninput = () => { if (this.editing) this.draft = ta.value }
    this.draft = note.text
    ta.onkeydown = e => {
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); cancelAsk() }
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) { e.preventDefault(); save.click() }
    }
    this.card.replaceChildren(this.head(note, cancelAsk), el('div', 'm', (o?.title ?? '') + (isNew ? '' : ' · last edited ' + day(note.t))), ta, row)
    this.h.showNotes(); this.h.render(); ta.focus(); this.h.draw()
  }

  /** An existing note, shown to read: an X closes it, Edit and Delete wait behind "…". */
  show(n: Note, p: [number, number]) {
    if (!this.notes) return
    this.commit()
    const o = this.overlayOf(n)
    const more = el('button', 'nx', '…'), menu = el('div', 'nbtn')
    more.setAttribute('aria-label', 'More actions'); more.setAttribute('aria-haspopup', 'true'); more.setAttribute('aria-expanded', 'false')
    const ed = el('button', 'btn btn-sm', 'Edit'), del = el('button', 'btn btn-sm', 'Delete')
    ed.onclick = () => this.edit(n, n.at, p)
    del.onclick = () => { this.notes!.remove(n.id); this.close(`Note on ${label(n, this.word)} deleted.`) }
    menu.append(ed, del); menu.hidden = true
    more.onclick = () => { menu.hidden = !menu.hidden; more.setAttribute('aria-expanded', String(!menu.hidden)); if (!menu.hidden) ed.focus() }
    this.card.replaceChildren(this.head(n, () => this.close(''), more), el('div', 'ntext nfull', n.text), el('div', 'm', (o?.title ?? '') + ' · last edited ' + day(n.t)), menu)
    this.card.onkeydown = e => { if (e.key === 'Escape' && !this.editing) { e.preventDefault(); e.stopPropagation(); this.close('') } }
    this.showing = n.id; this.h.showNotes(); this.h.render(); (this.card.querySelector('[aria-label="Close note"]') as HTMLElement | null)?.focus(); this.h.draw()
  }
  /** A note card's title with its X. */
  private head(n: Note, onX: () => void, ...extra: HTMLElement[]) {
    const x = el('button', 'nx', '×'); x.setAttribute('aria-label', 'Close note'); x.onclick = onX
    const h = el('div', 'nhead'); h.append(el('b', '', 'Note: ' + label(n, this.word)), ...extra, x); return h
  }
  /** The note shown in the card, if one is being read. */
  showing: string | null = null
  /** The text in the open note box, kept so it can be saved if the box has to go. */
  private draft = ''
  /** Save the open note if its text changed (board switch, another note opened). */
  commit() {
    const n = this.editing; if (!n || !this.notes) return
    const t = this.draft.trim()
    if (t && t !== this.orig.trim()) { this.notes.save({ ...n, text: t, t: Date.now() }); this.h.toast(`Note on ${label(n, this.word)} saved.`) }
    this.editing = null; this.showing = null; this.card.replaceChildren()
  }
  close(msg: string) {
    const had = this.card.contains(document.activeElement)
    this.editing = null; this.showing = null; this.card.replaceChildren()
    if (had) (document.getElementById('c') as HTMLElement | null)?.focus({ preventScroll: true })   // an emptied card must not keep the keyboard
    this.h.render(); this.h.draw(); if (msg) this.h.toast(msg) }

  /** Bring an existing note into view and show it, or open it in the editor. */
  goTo(n: Note, mode: 'show' | 'edit' = 'show') {
    const m = this.h.model(); if (!m) return
    const p = where(n, m); if (!p) return
    if (n.at.kind !== 'board') { const o = m.parts.find(x => x.ref === (n.at as { part: string }).part)!; this.h.go(o, n.at.kind === 'pin' ? o.pads.find(d => d.n === (n.at as { pin: string }).pin) : undefined) }
    else { const v = this.h.view; v.ox += v.W / 2 - v.toScreen(p[0], p[1])[0]; v.oy += v.H / 2 - v.toScreen(p[0], p[1])[1]; this.h.draw() }
    const q = this.h.view.toScreen(p[0], p[1])
    mode === 'edit' ? this.edit(n, n.at, q) : this.show(n, q)
  }
  togglePlace(on = !this.placing) { this.placing = on; this.syncPlace(); if (on) this.h.say('Click the board where the note goes. Escape cancels.') }
  private syncPlace() {
    document.getElementById('nadd')?.setAttribute('aria-pressed', String(this.placing))
    const c = document.getElementById('c'); if (c) c.style.cursor = this.placing ? 'copy' : ''
    const h = document.getElementById('placing'); if (h) h.hidden = !this.placing
  }
  /** Go to the next (1) or previous (-1) note on this board, in board order (parts and pins by reference). */
  step(d: 1 | -1) {
    const m = this.h.model(); if (!m || !this.notes) return
    const key = (n: Note) => n.at.kind === 'board' ? '~' + n.id : n.at.part + (n.at.kind === 'pin' ? '.' + n.at.pin : '')
    const list = this.notes.everything().map(([n]) => n).filter(n => where(n, m)).sort((a, b) => key(a).localeCompare(key(b), undefined, { numeric: true }))
    if (!list.length) { this.h.say('This board has no notes yet.'); return }
    const i = list.findIndex(n => n.id === this.showing), n = list[(i < 0 ? (d > 0 ? 0 : list.length - 1) : (i + d + list.length) % list.length)]
    this.goTo(n)
  }
  /** How many notes this board has, in every overlay. */
  count() { return this.notes?.everything().length ?? 0 }
  /** The Notes tab: the note card, the overlays and every note. */
  renderTab(box: HTMLElement) { box.replaceChildren(this.card, this.panel()) }

  /** A note's text for a hover tooltip. */
  tipFor(n: Note): Node[] {
    const o = this.overlayOf(n), t = n.text.length > 300 ? n.text.slice(0, 299) + '…' : n.text
    const body = el('div', 'ntext', t)
    return [el('b', '', 'Note: ' + label(n, this.word)), body, el('div', 'm', (o?.title ?? '') + ' · ' + day(n.t))]
  }

  /** The note section of the part view: the part's note and, with a chosen pin, the pin's note. */
  partSection(p: PartM, pin: PadM | null): HTMLElement {
    const box = el('div', 'nsec')
    const one = (a: Anchor, what: string) => {
      const hit = this.on(a), r = el('div', 'nrow')
      if (hit) {
        const [n, o] = hit, b = el('button', 'btn btn-xs', 'Edit'); b.onclick = () => this.edit(n, n.at, [0, 0])
        r.classList.add('nbox'); r.append(el('div', 'ntext', '✎ ' + n.text), el('div', 'm', what + ' · ' + o.title + ' · ' + day(n.t) + ' '), b)
      } else {
        const b = el('button', 'btn btn-xs', '+ Note on ' + what); b.onclick = () => this.edit(null, a, [0, 0])
        r.append(b)
      }
      box.append(r)
    }
    one({ kind: 'part', part: p.ref }, p.ref)
    if (pin) one({ kind: 'pin', part: p.ref, pin: pin.n }, this.word + ' ' + pin.n)
    return box
  }

  /** Notes whose text, place or overlay title matches a search, in every overlay. */
  searchSection(q: string): HTMLElement | null {
    const t = q.trim().toLowerCase(), m = this.h.model(); if (!t || !this.notes || !m) return null
    const hits = this.notes.everything().filter(([n, o]) => (n.text + ' ' + label(n, this.word) + ' ' + o.title).toLowerCase().includes(t))
    if (!hits.length) return null
    const box = el('div'); box.append(el('h2', '', 'Notes (' + hits.length + ')'))
    for (const [n, o] of hits.slice(0, 80)) {
      const r = el('button', 'r nr'), l = el('span'); l.append(label(n, this.word) + ' ', el('span', 'sd', o.title))
      r.append(l, el('span', '', first(n.text))); r.onclick = () => this.goTo(n); r.disabled = !where(n, m); box.append(r)
    }
    return box
  }
  /** Does the overlay being edited have notes? (The Notes panel then comes first.) */
  any() { return !!this.notes?.active.notes.length }

  /** The Notes panel: overlays, sharing, and the notes of the active overlay, newest first. */
  panel(): HTMLElement {
    const N = this.notes!, box = el('div', 'npanel'), act = N.active
    box.append(el('h2', '', 'Notes'))
    if (this.err) { box.append(el('p', 'm notice', this.err)); this.err = '' }
    const sel = el('select', 'select select-sm'); sel.id = 'ovl'; sel.setAttribute('aria-label', 'Notes overlay being edited')
    for (const o of N.overlays()) sel.add(new Option(o.title + ' (' + o.notes.length + ')', o.id, false, o.id === act.id))
    sel.onchange = () => { N.setActive(sel.value); this.h.render(); this.h.draw() }
    const title = el('input', 'input input-sm'); title.id = 'ovt'; title.value = act.title; title.setAttribute('aria-label', 'Overlay title')
    title.onchange = () => { N.rename(act.id, title.value); const o = sel.selectedOptions[0]; if (o) o.text = N.active.title + ' (' + N.active.notes.length + ')' }   // no redraw: a click on Export right after must still land
    const r1 = el('div', 'nbar'); r1.append(sel); box.append(r1)
    const r2 = el('label', 'nbar'); r2.append('Title ', title); box.append(r2)
    const nw = el('button', 'btn btn-sm', 'New overlay'); nw.onclick = () => { N.create('Repair ' + day(Date.now())); this.h.render(); this.h.draw(); (document.getElementById('ovt') as HTMLInputElement | null)?.select() }
    const ex = el('button', 'btn btn-sm', 'Export'); ex.id = 'nexp'; ex.title = 'Save this overlay to a file to keep it or send it to someone'
    ex.onclick = () => {
      const a = el('a'); a.href = URL.createObjectURL(new Blob([N.exportFile(act.id)], { type: 'application/json' }))
      a.download = `${N.board}-${slug(act.title)}-${new Date().toISOString().slice(0, 10)}.notes.json`; a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000); this.h.toast(`Exported "${N.active.title}", ${N.active.notes.length} notes. Send the file with the board.`)
    }
    const im = el('button', 'btn btn-sm', 'Import'); im.title = 'Open a notes file someone sent you'
    const file = el('input'); file.type = 'file'; file.accept = '.json,application/json'; file.id = 'nimp'; file.hidden = true
    im.onclick = () => file.click()
    file.onchange = async () => {
      const f = file.files?.[0]; file.value = ''; if (!f) return
      try {
        if (f.size > 2_000_000) throw new Error('This file is too large to be a notes file.')
        const r = N.import(await f.text())
        this.h.showNotes(); this.h.render(); this.h.draw()
        const parts = [`${r.added} new`, `${r.updated} updated`, `${r.kept} unchanged`]
        if (r.removed) parts.push(`${r.removed} deleted there`)
        if (r.conflicts) parts.push(`${r.conflicts} changed on both sides, both versions kept`)
        if (r.skipped) parts.push(`${r.skipped} unreadable skipped`)
        this.h.toast(`Imported "${r.overlay}": ${parts.join(', ')}.` + (N.saved ? '' : ' This browser could not keep them: export before closing.'))
      } catch (e) { this.err = (e as Error).message; this.h.toast(this.err); this.h.showNotes(); this.h.render() }
    }
    const r3 = el('div', 'nbar'); r3.append(nw, ex, im, file)
    if (N.overlays().length > 1) {
      const del = el('button', 'btn btn-sm', 'Delete overlay')
      del.onclick = () => {
        const q = el('span', 'm', `Delete "${act.title}" and its ${act.notes.length} notes? Export it first to keep a copy. `), y = el('button', 'btn btn-sm', 'Delete'), n = el('button', 'btn btn-sm', 'Keep')
        y.onclick = () => { N.removeOverlay(act.id); this.h.render(); this.h.draw(); this.h.toast('Overlay deleted.') }; n.onclick = () => this.h.render()
        r3.replaceChildren(q, ex, y, n); n.focus()
      }
      r3.append(del)
    }
    box.append(r3)
    if (!N.saved) box.append(el('p', 'm notice', 'This browser is not keeping notes. Export them before you close the page.'))
    if (N.warning) box.append(el('p', 'm notice', N.warning))
    if (N.overlays().length > 1) box.append(el('p', 'm', 'On the board, grey tags are notes in the other overlays.'))
    const m = this.h.model()!, all = N.everything()
    const key = (n: Note) => n.at.kind === 'board' ? '~' : n.at.part + (n.at.kind === 'pin' ? '.' + n.at.pin : '')
    const list = [...all].sort(this.by === 'date' ? (a, b) => b[0].t - a[0].t : (a, b) => key(a[0]).localeCompare(key(b[0]), undefined, { numeric: true }))
    const hd = el('h2', '', 'All notes (' + all.length + ')')
    if (all.length > 1) {
      const sb = el('button', 'btn btn-xs', this.by === 'date' ? 'Sort by part' : 'Sort by date')
      sb.onclick = () => { this.by = this.by === 'date' ? 'ref' : 'date'; this.h.render() }; hd.append(sb)
    }
    box.append(hd)
    if (!all.length) box.append(el('p', 'm', 'No notes yet. Choose ✎ Add note under More and click the board, right-click a pin, or use + Note on an open part.'))
    for (const [n, o] of list) {
      const r = el('button', 'r nr' + (n.id === this.showing ? ' cur' : '')), l = el('span'), here = where(n, m)
      l.append('✎ ' + label(n, this.word) + ' ', el('span', 'sd', day(n.t) + (all.length > act.notes.length ? ' · ' + o.title : '')))
      r.append(l, el('span', '', here ? first(n.text) : first(n.text) + ' (not on this board)'))
      r.onclick = () => this.goTo(n); r.disabled = !here
      box.append(r)
    }
    box.append(el('p', 'm', 'Keys: [ and ] go to the previous and next note.'))
    return box
  }
}
