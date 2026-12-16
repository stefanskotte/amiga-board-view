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
  it('finds the note on a pin or a part', () => {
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
  it('export and import round-trip; newer edits win; another board is refused', () => {
    const a = new Notes('fx', mem()); a.save(pinNote); a.save(boardNote)
    const file = a.exportFile()
    const b = new Notes('fx', mem()); b.save({ ...pinNote, text: 'newer here', t: 5000 })
    expect(b.import(file)).toEqual({ added: 1, updated: 0, kept: 1 })
    expect(b.find({ kind: 'pin', part: 'U1', pin: '2' })!.text).toBe('newer here')
    const c = new Notes('fx', mem()); c.save({ ...pinNote, text: 'older', t: 10 })
    expect(c.import(file)).toEqual({ added: 1, updated: 1, kept: 0 })
    expect(() => new Notes('a4000', mem()).import(file)).toThrow(/fx/)
    expect(() => b.import('not json')).toThrow(/not a notes file/)
    expect(() => b.import('{"app":"other"}')).toThrow(/not a notes file/)
  })
  it('import skips malformed notes instead of guessing', () => {
    const b = new Notes('fx', mem())
    const f = JSON.stringify({ app: 'amiga-board-view', kind: 'notes', version: 1, board: 'fx', notes: [pinNote, { id: 'x', at: { kind: 'pin' }, text: 'no part', t: 1 }, { id: 'y', text: 5 }] })
    expect(b.import(f)).toEqual({ added: 1, updated: 0, kept: 0, skipped: 2 })
  })
  it('finds the note marker under the pointer', () => {
    const v = new Viewport(); v.W = 800; v.H = 600; v.fit(m.box)
    const placed: [Note, number, number][] = [[boardNote, 2500, 2000]]
    const [x, y] = v.toScreen(2500, 2000)
    expect(hitNote(placed, v, x + 3, y - 3)?.id).toBe('b')
    expect(hitNote(placed, v, x + 30, y)).toBeNull()
  })
})
