/* The quick-note card (design 2026-12-19-quick-notes-design.md): a small card on the board, next to what the note is
   attached to, for writing or reading one note. Enter saves, Shift+Enter is a new line, Esc cancels. It is a card, not
   a toolbar: it closes itself on save. On a phone it docks at the bottom of the board, above the keyboard. */
import { el } from './panel'

export interface CardOpts {
  /** The screen point of what the note is attached to (the card never covers it). */
  at: [number, number]
  title: string; sub: string; meta?: string
  text: string
  mode: 'write' | 'read'
  /** Where the caret goes when writing: the end (appending a line) or all of it. */
  caretEnd?: boolean
  save(text: string): void
  cancel(text: string): void
  remove?(): void
  addLine?(): void
  move?(): void
  edit?(): void
  /** Extra controls under the text (status buttons, step 2). */
  extra?: HTMLElement[]
}

export const phone = () => matchMedia('(max-width: 760px)').matches
const touchy = () => matchMedia('(pointer: coarse)').matches

export class NoteCard {
  readonly el = el('div', 'qcard')
  private o: CardOpts | null = null
  constructor(private box: HTMLElement) { this.el.hidden = true; this.el.id = 'qcard'; this.el.setAttribute('role', 'dialog'); box.append(this.el) }
  get open() { return !this.el.hidden }
  get writing() { return this.open && this.o?.mode === 'write' }
  /** The text in the box while writing. */
  get text() { return (this.el.querySelector('textarea') as HTMLTextAreaElement | null)?.value ?? '' }

  show(o: CardOpts) {
    this.o = o
    const x = el('button', 'nx', '×'); x.setAttribute('aria-label', 'Close note'); x.title = 'Close (Esc)'
    const head = el('div', 'qhead'), t = el('b', '', o.title); head.append(flagIcon(), t); if (o.sub) head.append(el('span', 'qsub', '· ' + o.sub)); head.append(x)
    this.el.setAttribute('aria-label', o.title)
    const kids: Node[] = [head]
    const big = touchy() ? ' qbig' : ''
    if (o.mode === 'write') {
      const ta = el('textarea', 'textarea qta'); ta.id = 'qte'; ta.value = o.text; ta.rows = Math.min(6, Math.max(2, o.text.split('\n').length + (o.caretEnd ? 1 : 0)))
      ta.setAttribute('aria-label', 'Note text'); ta.placeholder = 'What you measured, tried or replaced'
      ta.oninput = () => { ta.rows = Math.min(6, Math.max(2, ta.value.split('\n').length)) }
      ta.onkeydown = e => {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); o.save(ta.value) }
        else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); o.cancel(ta.value) }
      }
      kids.push(ta)
      if (o.extra) kids.push(...o.extra)
      const row = el('div', 'qrow'), sv = el('button', 'btn btn-sm btn-primary' + big, 'Save'), cn = el('button', 'btn btn-sm' + big, 'Cancel')
      sv.onclick = () => o.save(ta.value); cn.onclick = () => o.cancel(ta.value)
      if (!touchy()) row.append(el('span', 'qhint', 'Enter save · Shift+Enter new line · Esc cancel'))
      row.append(sv, cn); kids.push(row)
      x.onclick = () => o.cancel(ta.value)
      // Enter on a colour swatch saves too (Space picks it), so Enter always saves while writing
      this.el.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && (e.target as HTMLElement).closest?.('.qcol')) { e.preventDefault(); o.save(ta.value) } }
    } else {
      const body = el('div', 'ntext qtext', o.text); body.tabIndex = 0; body.title = 'Click to edit'; body.setAttribute('role', 'button'); body.setAttribute('aria-label', 'Edit the note: ' + o.text.slice(0, 80))
      body.onclick = () => o.edit?.(); body.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); o.edit?.() } }
      kids.push(body)
      if (o.meta) kids.push(el('div', 'm qmeta', o.meta))
      if (o.extra) kids.push(...o.extra)
      const row = el('div', 'qrow')
      const b = (label: string, f: (() => void) | undefined, cls = '') => { if (!f) return; const k = el('button', 'btn btn-sm' + big + cls, label); k.onclick = f; row.append(k) }
      b('Edit', o.edit, ' btn-primary'); b('+ Add line', o.addLine); b('Move', o.move); b('Delete', o.remove, ' qdel')
      kids.push(row)
      x.onclick = () => o.cancel('')
      this.el.onkeydown = e => { if (e.key === 'Escape' && this.o?.mode === 'read') { e.preventDefault(); e.stopPropagation(); o.cancel('') } }
    }
    this.el.replaceChildren(...kids)
    this.el.classList.toggle('docked', phone())
    this.el.hidden = false
    this.place(o.at)
    const ta = this.el.querySelector('textarea')
    if (ta) { ta.focus({ preventScroll: true }); if (o.caretEnd) ta.setSelectionRange(ta.value.length, ta.value.length); else ta.select() }
    else (this.el.querySelector('.qtext') as HTMLElement).focus({ preventScroll: true })
  }
  /** Next to the point: above it (clear of its flag), else below; always inside the board. Docked on a phone. */
  place(at: [number, number]) {
    if (this.el.hidden || this.el.classList.contains('docked')) return
    const W = this.box.clientWidth, H = this.box.clientHeight, w = this.el.offsetWidth, h = this.el.offsetHeight
    let x = at[0] - w / 2, y = at[1] - 46 - h
    if (y < 6) y = at[1] + 18
    if (y + h > H - 6) y = Math.max(6, H - 6 - h)
    x = Math.max(6, Math.min(W - w - 6, x))
    this.el.style.left = x + 'px'; this.el.style.top = y + 'px'
  }
  /** The card's top on the board, for keeping the noted point above a docked card. */
  get top() { return this.el.offsetTop }
  close() {
    const had = this.el.contains(document.activeElement)
    this.el.hidden = true; this.el.replaceChildren(); this.o = null
    return had
  }
}

function flagIcon() {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); s.setAttribute('viewBox', '0 0 12 12'); s.setAttribute('class', 'qflag'); s.setAttribute('aria-hidden', 'true')
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path'); p.setAttribute('d', 'M2 1v10M2.5 1.5 10 4 2.5 6.5z'); s.append(p); return s
}
