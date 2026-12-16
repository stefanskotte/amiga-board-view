import { describe, expect, it } from 'vitest'
import { fixture } from './fixture'
import { buildModel } from './model'
import { hitNote, label, Notes, where, type Note } from './notes'
import { Viewport } from './view'

const mem = () => { const d = new Map<string, string>(); return { getItem: (k: string) => d.get(k) ?? null, setItem: (k: string, v: string) => { d.set(k, v) }, d } }
const pinNote: Note = { id: 'a', at: { kind: 'pin', part: 'U1', pin: '2' }, text: 'measured 4.9 V', t: 1000 }
const boardNote: Note = { id: 'b', at: { kind: 'board', x: 2500, y: 2000 }, text: 'tried reflowing the Gary socket', t: 2000 }
const m = buildModel(fixture)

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
    expect(new Notes('fx', kv).all()).toEqual([{ ...pinNote, text: 'now 5.0 V', t: 3000 }])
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
    expect(label({ ...pinNote, at: { kind: 'part', part: 'U1' } })).toBe('U1')
    expect(label(boardNote)).toBe('On the board')
  })
  it('starts with one overlay, My notes; new overlays become the one being edited', () => {
    const kv = mem(), n = new Notes('fx', kv)
    expect(n.overlays().map(o => o.title)).toEqual(['My notes'])
    n.save(pinNote); const o = n.create("Pete's A4000"); n.save(boardNote)
    expect(n.active.id).toBe(o.id)
    const again = new Notes('fx', kv)
    expect(again.overlays().map(x => [x.title, x.notes.length])).toEqual([['My notes', 1], ["Pete's A4000", 1]])
    expect(again.active.id).toBe(o.id)
    again.rename(o.id, 'Pete, December'); again.setActive(again.overlays()[0].id)
    expect(new Notes('fx', kv).overlays()[1].title).toBe('Pete, December')
    expect(again.all().map(x => x.id)).toEqual(['a'])
  })
  it('a shared overlay comes in as its own overlay, with its title, and goes back merged', () => {
    const mine = new Notes('fx', mem()); const job = mine.create("Pete's A4000"); mine.save(pinNote)
    const file = mine.exportFile(job.id)
    const pete = new Notes('fx', mem()); pete.save({ ...boardNote, id: 'p1' })
    const r = pete.import(file)
    expect(r).toEqual({ overlay: "Pete's A4000", added: 1, updated: 0, kept: 0 })
    expect(pete.overlays().map(o => o.title)).toEqual(['My notes', "Pete's A4000"])
    expect(pete.active.title).toBe("Pete's A4000")
    pete.save({ id: 'p2', at: { kind: 'part', part: 'R5' }, text: 'replaced', t: 9000 })
    expect(mine.import(pete.exportFile(job.id))).toEqual({ overlay: "Pete's A4000", added: 1, updated: 0, kept: 1 })
    expect(mine.overlays().find(o => o.id === job.id)!.notes.map(n => n.id)).toEqual(['a', 'p2'])
  })
  it('newer edits win when the same overlay comes back', () => {
    const a = new Notes('fx', mem()); a.save(pinNote); const id = a.active.id
    const b = new Notes('fx', mem()); b.import(a.exportFile(id)); b.save({ ...pinNote, text: 'newer', t: 5000 })
    a.save({ ...pinNote, text: 'older', t: 2000 })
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
  it('removing an overlay keeps at least one', () => {
    const n = new Notes('fx', mem()); const o = n.create('Job'); n.removeOverlay(o.id)
    expect(n.overlays().length).toBe(1); n.removeOverlay(n.active.id); expect(n.overlays().length).toBe(1)
  })
  it('finds the note marker under the pointer', () => {
    const v = new Viewport(); v.W = 800; v.H = 600; v.fit(m.box)
    const placed: [Note, number, number][] = [[boardNote, 2500, 2000]]
    const [x, y] = v.toScreen(2500, 2000)
    expect(hitNote(placed, v, x + 3, y - 3)?.id).toBe('b')
    expect(hitNote(placed, v, x + 30, y)).toBeNull()
  })
})
