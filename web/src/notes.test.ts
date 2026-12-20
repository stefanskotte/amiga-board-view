import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { label, readOverlay, Notes, notesKey, where, type Note } from './notes'

const mem = () => { const d = new Map<string, string>(); return { getItem: (k: string) => d.get(k) ?? null, setItem: (k: string, v: string) => { d.set(k, v) }, d } }
const pinNote: Note = { id: 'a', at: { kind: 'pin', part: 'U1', pin: '2' }, text: 'measured 4.9 V', t: 1000 }
const boardNote: Note = { id: 'b', at: { kind: 'board', x: 2500, y: 2000 }, text: 'tried reflowing the Gary socket', t: 2000 }
const m = buildModel(fixture)
const every = (n: Notes) => n.everything().map(([x]) => x)

describe('bench notes', () => {
  it('are kept per board and survive a reload', () => {
    const kv = mem(), n = new Notes('fx', kv)
    n.save(pinNote); n.save(boardNote)
    expect(new Notes('fx', kv).all().map(x => x.id)).toEqual(['a', 'b'])
    expect(new Notes('other', kv).all()).toEqual([])
  })
  it('edit replaces, remove deletes', () => {
    const kv = mem(), n = new Notes('fx', kv)
    n.save(pinNote); n.save({ ...pinNote, text: 'now 5.0 V', t: 3000 }); n.save(boardNote); n.remove('b')
    expect(new Notes('fx', kv).all()).toEqual([{ ...pinNote, text: 'now 5.0 V', t: 3000, rev: 2 }])
  })
  it('finds the note on a pin or a part in the overlay being edited', () => {
    const n = new Notes('fx', mem()); n.save(pinNote)
    expect(n.find({ kind: 'pin', part: 'U1', pin: '2' })?.id).toBe('a')
    expect(n.find({ kind: 'pin', part: 'U1', pin: '1' })).toBeUndefined()
    expect(n.find({ kind: 'part', part: 'U1' })).toBeUndefined()
  })
  it('still works, unsaved, when the browser keeps no storage', () => {
    const n = new Notes('fx', null); n.save(pinNote)
    expect(n.all().length).toBe(1); expect(n.saved).toBe(false)
  })
  it('places notes: a pin at its pad, a part at its corner, a board note where it was put, a missing part nowhere', () => {
    expect(where(pinNote, m)).toEqual([1400, 1000])
    const u1 = m.parts.find(p => p.ref === 'U1')!
    expect(where({ ...pinNote, at: { kind: 'part', part: 'U1' } }, m)).toEqual([u1.bb[2], u1.bb[1]])
    expect(where(boardNote, m)).toEqual([2500, 2000])
    expect(where({ ...pinNote, at: { kind: 'pin', part: 'U99', pin: '1' } }, m)).toBeNull()
  })
  it('labels say where a note is', () => {
    expect(label(pinNote)).toBe('U1 pin 2')
    expect(label(pinNote, 'pad')).toBe('U1 pad 2')   // a board whose pads are numbered in file order
    expect(label({ ...pinNote, at: { kind: 'part', part: 'U1' } })).toBe('U1')
    expect(label(boardNote)).toBe('On the board')
  })
  it('starts with one list, My notes, where new notes always go', () => {
    const kv = mem(), n = new Notes('fx', kv)
    expect(n.overlays().map(o => o.title)).toEqual(['My notes'])
    n.save(pinNote); n.save(boardNote)
    const again = new Notes('fx', kv)
    expect(again.overlays().map(x => [x.title, x.notes.length])).toEqual([['My notes', 2]])
    expect(again.sources()).toEqual([])
  })
  it('notes from a file come in as a source of their own, named after the file, and never become where new notes go', () => {
    const mine = new Notes('fx', mem()); mine.save(pinNote)
    const file = mine.exportFile(mine.active.id, "Pete's A4000")
    const pete = new Notes('fx', mem()); pete.save({ ...boardNote, id: 'p1' })
    const r = pete.import(file, 'pete.notes.json')
    expect(r).toEqual({ overlay: "Pete's A4000", added: 1, updated: 0, kept: 0 })
    expect(pete.active.title).toBe('My notes')
    expect(pete.sources().map(o => [o.title, o.from])).toEqual([["Pete's A4000", 'pete.notes.json']])
    pete.save({ id: 'p2', at: { kind: 'part', part: 'R5' }, text: 'replaced', t: 9000 })
    expect(pete.active.notes.map(n => n.id)).toEqual(['p1', 'p2'])
    // an edit to an imported note stays in its source, so it can go back and merge
    pete.save({ ...pinNote, text: 'measured again: 5.0 V', t: 9500 })
    expect(mine.import(pete.exportFile(pete.sources()[0].id))).toEqual({ overlay: 'My notes', added: 0, updated: 1, kept: 0 })
    expect(mine.active.notes.map(n => n.text)).toEqual(['measured again: 5.0 V'])
  })
  it('My notes is the list this browser made, even if another one was being edited before', () => {
    const kv = mem(), n = new Notes('fx', kv); n.save(pinNote)
    const mineId = n.active.id
    const raw = JSON.parse(kv.getItem(notesKey('fx', ''))!)
    raw.overlays.push({ id: 'job', title: 'Repair 18 Dec', created: 1, notes: [boardNote], deleted: {} }); raw.active = 'job'
    kv.setItem(notesKey('fx', ''), JSON.stringify(raw))
    const again = new Notes('fx', kv)
    expect(again.active.id).toBe(mineId)
    expect(again.everything().map(([x]) => x.id).sort()).toEqual(['a', 'b'])   // nothing lost
    expect(again.sources().map(o => o.title)).toEqual(['Repair 18 Dec'])
  })
  it('a project opened from someone else keeps the list that was being written as My notes', () => {
    const kv = mem()
    kv.setItem(notesKey('fx', 'p1'), JSON.stringify({ active: 'mine-other', overlays: [{ id: 'mine-other', title: 'My notes', created: 1, notes: [pinNote], deleted: {} }] }))
    expect(new Notes('fx', kv, 'p1').active.id).toBe('mine-other')
  })
  it('a source can be hidden, moved into my notes, or removed', () => {
    const kv = mem(), a = new Notes('fx', mem()); a.save(pinNote)
    const n = new Notes('fx', kv); n.save(boardNote); n.import(a.exportFile(a.active.id, 'Pete'), 'p.notes.json')
    const src = n.sources()[0]
    n.setHidden(src.id, true); expect(new Notes('fx', kv).sources()[0].hidden).toBe(true)
    n.adopt(src.id)
    expect(n.sources()).toEqual([]); expect(n.active.notes.map(x => x.id).sort()).toEqual(['a', 'b'])
    expect(new Notes('fx', kv).active.notes.length).toBe(2)
  })
  it('keeps a status with or without text, and drops one it does not know', () => {
    const n = new Notes('fx', mem()); n.save({ ...pinNote, status: 'ok' }); n.save({ ...boardNote, text: '', status: 'check' })
    const r = readOverlay({ id: 'o', title: 'T', created: 1, notes: [{ ...pinNote, status: 'fine' }], deleted: {} })!
    expect(r.notes[0].status).toBeUndefined()
    const b = new Notes('fx', mem()); b.import(n.exportFile(n.active.id), 'x.notes.json')
    expect(b.everything().map(([x]) => [x.id, x.status]).sort()).toEqual([['a', 'ok'], ['b', 'check']])
  })
  it('moving a note keeps its id, text and date and raises its rev', () => {
    const n = new Notes('fx', mem()); n.save(pinNote)
    const was = n.move('a', { kind: 'pin', part: 'U1', pin: '3' })
    expect(was).toEqual(pinNote.at)
    expect(n.all()).toEqual([{ ...pinNote, at: { kind: 'pin', part: 'U1', pin: '3' }, rev: 2 }])
    expect(n.move('nope', { kind: 'part', part: 'U1' })).toBeNull()
  })
  it('a deleted note can be restored with its id, in its own list, at rev + 1, and stays after a reload', () => {
    const kv = mem(), a = new Notes('fx', mem()); a.save(pinNote)
    const n = new Notes('fx', kv); n.import(a.exportFile(a.active.id, 'Pete'))
    const gone = n.remove('a')!
    expect(gone[0].rev).toBe(1); expect(n.everything()).toEqual([])
    n.restore(gone[0], gone[1])
    expect(n.sources()[0].notes).toEqual([{ ...pinNote, rev: 2 }])
    expect(new Notes('fx', kv).everything().map(([x]) => [x.id, x.rev])).toEqual([['a', 2]])
  })
  it('an edit made by the other person wins when the overlay comes back', () => {
    const a = new Notes('fx', mem()); a.save(pinNote); const id = a.active.id
    const b = new Notes('fx', mem()); b.import(a.exportFile(id)); b.save({ ...pinNote, text: 'newer', t: 5000 })
    expect(a.import(b.exportFile(id))).toEqual({ overlay: 'My notes', added: 0, updated: 1, kept: 0 })
    expect(a.find(pinNote.at)!.text).toBe('newer')
  })
  it('refuses another board or a file that is not notes', () => {
    const a = new Notes('fx', mem()); a.save(pinNote)
    expect(() => new Notes('a4000', mem()).import(a.exportFile(a.active.id))).toThrow(/fx/)
    expect(() => a.import('not json')).toThrow(/not a notes file/)
    expect(() => a.import('{"app":"other"}')).toThrow(/not a notes file/)
  })
  it('import skips malformed notes instead of guessing', () => {
    const b = new Notes('fx', mem())
    const f = JSON.stringify({ app: 'amiga-board-view', kind: 'notes', version: 1, board: 'fx', overlay: { id: 'o1', title: 'T', created: 1 }, notes: [pinNote, { id: 'x', at: { kind: 'pin' }, text: 'no part', t: 1 }, { id: 'y', text: 5 }] })
    expect(b.import(f)).toEqual({ overlay: 'T', added: 1, updated: 0, kept: 0, skipped: 2 })
  })
  it('removing a source never removes My notes', () => {
    const a = new Notes('fx', mem()); a.save(pinNote)
    const n = new Notes('fx', mem()); n.import(a.exportFile(a.active.id, 'Job')); n.removeOverlay(n.sources()[0].id)
    expect(n.overlays().length).toBe(1); n.removeOverlay(n.active.id); expect(n.overlays().length).toBe(1)
  })
})

describe('bench notes, sharing safely', () => {
  const kvShared = mem
  it('two tabs on the same board keep each other\'s notes', () => {
    const kv = kvShared(), a = new Notes('fx', kv), b = new Notes('fx', kv)
    a.save(pinNote); b.save(boardNote)
    expect(new Notes('fx', kv).all().map(n => n.id).sort()).toEqual(['a', 'b'])
    b.reload(); expect(b.all().map(n => n.id).sort()).toEqual(['a', 'b'])
  })
  it('a deletion travels with the overlay and does not come back', () => {
    const a = new Notes('fx', mem()); a.save(pinNote); a.save(boardNote); const id = a.active.id
    const b = new Notes('fx', mem()); b.import(a.exportFile(id)); b.remove('a')
    expect(a.import(b.exportFile(id))).toMatchObject({ removed: 1 })
    expect(a.all().map(n => n.id)).toEqual(['b'])
    expect(b.import(a.exportFile(id))).toMatchObject({ added: 0 })
    expect(every(b).map(n => n.id)).toEqual(['b'])
  })
  it('the later edit wins by revision, not by the clock', () => {
    const a = new Notes('fx', mem()); a.save({ ...pinNote, t: 9_000_000 }); const id = a.active.id
    const b = new Notes('fx', mem()); b.import(a.exportFile(id)); b.save({ ...every(b)[0], text: 'edited by Pete', t: 10 })   // Pete's clock is behind
    expect(a.import(b.exportFile(id))).toMatchObject({ updated: 1 })
    expect(a.find(pinNote.at)!.text).toBe('edited by Pete')
  })
  it('when both sides changed the same note, both versions are kept', () => {
    const a = new Notes('fx', mem()); a.save(pinNote); const id = a.active.id
    const b = new Notes('fx', mem()); b.import(a.exportFile(id)); b.save({ ...every(b)[0], text: 'theirs' })
    a.save({ ...a.all()[0], text: 'mine' })
    expect(a.import(b.exportFile(id))).toMatchObject({ conflicts: 1 })
    expect(a.all().map(n => n.text).sort()).toEqual(['mine', 'theirs'])
  })
  it('refuses huge files and trims what it keeps', () => {
    const a = new Notes('fx', mem())
    expect(() => a.import('x'.repeat(2_000_001))).toThrow(/too large/)
    const f = JSON.stringify({ app: 'amiga-board-view', kind: 'notes', version: 1, board: 'fx', overlay: { id: 'o9', title: 'T'.repeat(500), created: 1 },
      notes: [{ id: 'z', at: { kind: 'pin', part: 'U1', pin: '2', junk: 'j'.repeat(1000) }, text: 'ok', t: 9e15, rev: 1 }, { id: 'w', at: { kind: 'pin', part: 'U'.repeat(100), pin: '1' }, text: 'x', t: 1, rev: 1 }] })
    const r = a.import(f)
    expect(r).toMatchObject({ added: 1, skipped: 1 })
    const o = a.overlays().find(x => x.id === 'o9')!
    expect(o.title.length).toBe(100)
    expect(o.notes[0].at).toEqual({ kind: 'pin', part: 'U1', pin: '2' })
    expect(o.notes[0].t).toBeLessThanOrEqual(Date.now())
  })
  it('a note id already used in another overlay gets a new id on import', () => {
    const a = new Notes('fx', mem()); a.save(pinNote)
    const f = JSON.stringify({ app: 'amiga-board-view', kind: 'notes', version: 1, board: 'fx', overlay: { id: 'other', title: 'Other', created: 1 }, notes: [{ ...pinNote, text: 'forged', rev: 5 }] })
    a.import(f)
    expect(a.overlays()[0].notes[0].text).toBe('measured 4.9 V')
    expect(a.overlays()[1].notes[0].id).not.toBe('a')
  })
  it('unreadable stored notes are kept aside, not overwritten', () => {
    const kv = mem(); kv.setItem('abv-notes:fx', '{broken')
    const n = new Notes('fx', kv)
    expect(n.warning).toMatch(/could not be read/)
    n.save(pinNote)
    expect([...kv.d.entries()].some(([k, v]) => k.startsWith('abv-notes:fx:unreadable:') && v === '{broken')).toBe(true)
  })
  it('notes of a kind this version does not know are kept when saving', () => {
    const kv = mem()
    kv.setItem('abv-notes:fx', JSON.stringify({ active: 'o', overlays: [{ id: 'o', title: 'T', created: 1, notes: [{ id: 'q', at: { kind: 'net', net: 'GND' }, text: 'future', t: 1, rev: 1 }] }] }))
    const n = new Notes('fx', kv); n.save(pinNote)
    expect(kv.getItem('abv-notes:fx')).toContain('future')
  })
})

describe('note colours', () => {
  it('a note keeps its colour in storage, after a move, and through export and import; a bad colour is dropped', () => {
    const kv = mem(), n = new Notes('fx', kv)
    n.save({ ...pinNote, colour: 'red' }); n.save({ ...boardNote, colour: 'purple' as never })
    let again = new Notes('fx', kv)
    expect(again.all().map(x => x.colour)).toEqual(['red', undefined])
    again.move('a', { kind: 'part', part: 'U1' })
    again = new Notes('fx', kv)
    expect(again.all()[0]).toMatchObject({ at: { kind: 'part', part: 'U1' }, colour: 'red' })
    const other = new Notes('fx', mem()); other.import(again.exportFile(again.active.id, 'Bench'), 'bench.notes.json')
    expect(other.sources()[0].notes.find(x => x.id === 'a')?.colour).toBe('red')
    expect(readOverlay({ id: 'o', notes: [{ ...pinNote, colour: 'green' }, { ...boardNote, colour: 7 }] })!.notes.map(x => x.colour)).toEqual(['green', undefined])
  })
  it('clearing the colour removes it from the saved note', () => {
    const kv = mem(), n = new Notes('fx', kv)
    n.save({ ...pinNote, colour: 'yellow' }); n.save({ ...pinNote })
    expect('colour' in new Notes('fx', kv).all()[0]).toBe(false)
  })
})
