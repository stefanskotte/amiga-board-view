import { describe, expect, it } from 'vitest'
import { Notes } from './notes'
import { Progress } from './progress'
import { FORMAT, MAX_PROJECT_FILE, Projects, fileName, readProject, uniqueName, writeProject, type ProjectData } from './project'

const mem = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k), m } }
const BOARDS = ['a1200', 'a4000']
const note = (id: string, part: string, text: string) => ({ id, at: { kind: 'part' as const, part }, text, t: 1000, rev: 1 })
const sample = (): ProjectData => ({
  name: "Peter's A1200, no video", board: 'a1200',
  notes: { active: 'o1', overlays: [{ id: 'o1', title: 'Repair', created: 1, notes: [note('n1', 'U1', 'reflowed')], deleted: {}, extra: [] }] },
  build: { C1: [1, 5], C2: [0, 6] },
  followed: { signals: ['_RESET', 'CLK'], through: { on: true, depth: 2 } },
  view: { dim: '3d', side: 1, k: 0.5, x: 1000, y: 2000, mode: 'repair' },
  extra: {},
})

describe('project file', () => {
  it('saves and reads back the same project', () => {
    const t = writeProject(sample()), d = readProject(t, BOARDS)
    expect(JSON.parse(t)).toMatchObject({ format: FORMAT, version: 2, board: 'a1200' })
    expect(d.name).toBe("Peter's A1200, no video")
    expect(d.notes.overlays[0].notes.map(n => n.text)).toEqual(['reflowed'])
    expect(d.notes.active).toBe('o1')
    expect(d.build).toEqual({ C1: [1, 5], C2: [0, 6] })
    expect(d.followed).toEqual({ signals: ['_RESET', 'CLK'], through: { on: true, depth: 2 } })
    expect(d.view).toEqual({ dim: '3d', side: 1, k: 0.5, x: 1000, y: 2000, mode: 'repair' })
  })
  it('keeps the status of a note (OK, Bad, Check) and still opens version 1 files', () => {
    const d0 = sample(); d0.notes.overlays[0].notes.push({ ...note('n3', 'U3', ''), status: 'bad' })
    const d = readProject(writeProject(d0), BOARDS)
    expect(d.notes.overlays[0].notes.find(n => n.id === 'n3')).toMatchObject({ status: 'bad', text: '' })
    const v1 = JSON.parse(writeProject(sample())); v1.version = 1
    expect(readProject(JSON.stringify(v1), BOARDS).notes.overlays[0].notes.map(n => n.text)).toEqual(['reflowed'])
    const v3 = JSON.parse(writeProject(sample())); v3.version = 3
    expect(() => readProject(JSON.stringify(v3), BOARDS)).toThrow(/newer version/)
  })
  it('keeps the colour of a note in the same file version; a file without colours opens as before', () => {
    const d0 = sample(); d0.notes.overlays[0].notes.push({ ...note('n4', 'U4', 'check this'), colour: 'yellow' })
    const t = writeProject(d0)
    expect(JSON.parse(t).version).toBe(2)
    const d = readProject(t, BOARDS)
    expect(d.notes.overlays[0].notes.find(n => n.id === 'n4')).toMatchObject({ colour: 'yellow', text: 'check this' })
    expect(d.notes.overlays[0].notes.find(n => n.id === 'n1')!.colour).toBeUndefined()
  })
  it('keeps where imported notes came from and whether they are hidden', () => {
    const d0 = sample(); d0.notes.overlays.push({ id: 'o2', title: 'Pete', from: 'pete.notes.json', hidden: true, created: 2, notes: [note('n2', 'U2', 'his')], deleted: {}, extra: [] })
    const d = readProject(writeProject(d0), BOARDS)
    expect(d.notes.overlays.map(o => [o.id, o.from, o.hidden])).toEqual([['o1', undefined, undefined], ['o2', 'pete.notes.json', true]])
  })
  it('keeps unknown top-level keys for the next save', () => {
    const f = JSON.parse(writeProject(sample())); f.repairLog = [{ when: 1, what: 'replaced C1' }]
    const d = readProject(JSON.stringify(f), BOARDS)
    expect(d.extra).toEqual({ repairLog: [{ when: 1, what: 'replaced C1' }] })
    expect(JSON.parse(writeProject(d)).repairLog).toEqual([{ when: 1, what: 'replaced C1' }])
  })
  it('never lets an unknown key overwrite a known one', () => {
    const d = { ...sample(), extra: { format: 'x', board: 'a4000', name: 'no' } }
    const f = JSON.parse(writeProject(d)); expect([f.format, f.board, f.name]).toEqual([FORMAT, 'a1200', "Peter's A1200, no video"])
  })
  it('refuses what is not JSON, with a clear message', () => {
    expect(() => readProject('{not json', BOARDS)).toThrow(/not an Amiga Board View project/)
    expect(() => readProject('<html>', BOARDS)).toThrow(/not an Amiga Board View project/)
  })
  it('refuses another format', () => {
    expect(() => readProject(JSON.stringify({ app: 'amiga-board-view', kind: 'notes', version: 1 }), BOARDS)).toThrow(/not an Amiga Board View project/)
    expect(() => readProject('[]', BOARDS)).toThrow(/not an Amiga Board View project/)
    expect(() => readProject('null', BOARDS)).toThrow(/not an Amiga Board View project/)
  })
  it('refuses a newer version and a missing one', () => {
    const f = JSON.parse(writeProject(sample()))
    expect(() => readProject(JSON.stringify({ ...f, version: 3 }), BOARDS)).toThrow(/newer version/)
    expect(() => readProject(JSON.stringify({ ...f, version: undefined }), BOARDS)).toThrow(/not an Amiga Board View project/)
  })
  it('refuses a board we do not have, by name', () => {
    const f = JSON.parse(writeProject(sample()))
    expect(() => readProject(JSON.stringify({ ...f, board: 'a9000' }), BOARDS)).toThrow(/board a9000.*not one this viewer has/)
  })
  it('refuses a file that is too large', () => {
    expect(() => readProject(' '.repeat(MAX_PROJECT_FILE + 1), BOARDS)).toThrow(/too large/)
  })
  it('needs a name, and trims a long one', () => {
    const f = JSON.parse(writeProject(sample()))
    expect(readProject(JSON.stringify({ ...f, name: '' }), BOARDS).name).toBe('Opened project')
    expect(readProject(JSON.stringify({ ...f, name: 'x'.repeat(500) }), BOARDS).name.length).toBe(80)
    expect(readProject(JSON.stringify({ ...f, name: '  a\n\tb  ' }), BOARDS).name).toBe('a b')
  })
  it('keeps notes on parts and pins it cannot check; skips only notes that are not notes', () => {
    const f = JSON.parse(writeProject(sample()))
    f.notes.overlays[0].notes.push(note('n2', 'U9999', 'not on this board'), { id: 'bad' }, 'junk')
    const d = readProject(JSON.stringify(f), BOARDS)
    expect(d.notes.overlays[0].notes.map(n => n.id)).toEqual(['n1', 'n2'])
  })
  it('caps the counts', () => {
    const f = JSON.parse(writeProject(sample()))
    f.notes.overlays = Array.from({ length: 70 }, (_, i) => ({ id: 'o' + i, title: 'T', created: 1, notes: [], deleted: {} }))
    f.build = Object.fromEntries(Array.from({ length: 25000 }, (_, i) => ['C' + i, [1, 1]]))
    f.followed.signals = Array.from({ length: 20 }, (_, i) => 'S' + i)
    const d = readProject(JSON.stringify(f), BOARDS)
    expect(d.notes.overlays.length).toBe(50); expect(Object.keys(d.build).length).toBe(20000); expect(d.followed!.signals.length).toBe(8)
  })
  it('drops bad build ticks, followed signals and view values instead of trusting them', () => {
    const f = JSON.parse(writeProject(sample()))
    f.build = { C1: [1, 5], C2: 'yes', C3: [1, 'x'], ['x'.repeat(100)]: [1, 1] }
    f.followed = { signals: ['OK', 5, ''], through: { on: 'yes', depth: 99 } }
    f.view = { dim: '4d', side: 7, k: -1, x: 'a', y: 1, mode: 'x' }
    const d = readProject(JSON.stringify(f), BOARDS)
    expect(d.build).toEqual({ C1: [1, 5] })
    expect(d.followed).toEqual({ signals: ['OK'], through: { on: false, depth: 1 } })
    expect(d.view).toBeUndefined()
  })
  it('a file with no notes or ticks is still a project', () => {
    const d = readProject(JSON.stringify({ format: FORMAT, version: 1, name: 'Empty', board: 'a4000' }), BOARDS)
    expect(d.notes.overlays).toEqual([]); expect(d.build).toEqual({})
  })
  it('does not run or keep code from a file', () => {
    const d = readProject(JSON.stringify({ format: FORMAT, version: 1, name: '<img src=x onerror=alert(1)>', board: 'a4000', __proto__x: 1 }), BOARDS)
    expect(d.name).toBe('<img src=x onerror=alert(1)>')   // kept as text; the viewer shows it with textContent only
    expect(Object.getPrototypeOf(d.extra)).toBe(Object.prototype)
    const p = readProject('{"format":"' + FORMAT + '","version":1,"name":"a","board":"a4000","__proto__":{"polluted":1}}', BOARDS)
    expect(({} as Record<string, unknown>).polluted).toBeUndefined(); expect(Object.keys(p.extra)).toEqual([])
  })
})

describe('names', () => {
  it('a taken name gets (2), then (3)', () => {
    expect(uniqueName('A1200', [])).toBe('A1200')
    expect(uniqueName('A1200', ['A1200'])).toBe('A1200 (2)')
    expect(uniqueName('A1200', ['A1200', 'A1200 (2)'])).toBe('A1200 (3)')
    expect(uniqueName('a1200', ['A1200'])).toBe('a1200 (2)')
  })
  it('the file is named after the project', () => {
    expect(fileName("Peter's A1200")).toBe('Peters-A1200.abv')
    expect(fileName("Peter's A1200, no video")).toBe('Peters-A1200-no-video.abv')
    expect(fileName('../../etc/passwd')).toBe('etc-passwd.abv')
    expect(fileName('***')).toBe('project.abv')
  })
})

describe('project list', () => {
  it('turns notes and ticks stored today into a default project per board, without moving them', () => {
    const kv = mem()
    const n = new Notes('a1200', kv); n.save({ id: 'x', at: { kind: 'part', part: 'U1' }, text: 'old note', t: 1 })
    new Progress('a4000', kv).set('C1', true)
    const before = new Map(kv.m)
    const P = new Projects(kv); P.migrate([{ id: 'a1200', name: 'A1200 Rev 1' }, { id: 'a4000', name: 'A4000' }, { id: 'a500', name: 'A500' }])
    expect(P.list().map(p => [p.board, p.name, p.scope])).toEqual([['a1200', 'A1200 Rev 1', ''], ['a4000', 'A4000', '']])
    for (const [k, v] of before) expect(kv.m.get(k)).toBe(v)
    expect(new Notes('a1200', kv, P.list()[0].scope).all().map(x => x.text)).toEqual(['old note'])
    P.migrate([{ id: 'a1200', name: 'A1200 Rev 1' }]); expect(P.list().length).toBe(2)   // only once
  })
  it('a board opened with no project gets its default one, and remembers the last used', () => {
    const P = new Projects(mem())
    const d = P.forBoard('a1200', 'A1200'); expect(d.scope).toBe('')
    const q = P.create('Peter', 'a1200'); P.setCurrent(q.id)
    expect(P.forBoard('a1200', 'A1200').id).toBe(q.id)
    expect(P.forBoard('a4000', 'A4000').scope).toBe('')
  })
  it('several projects of the same design keep their own notes and ticks', () => {
    const kv = mem(), P = new Projects(kv)
    const a = P.create('Mine', 'a1200'), b = P.create("Peter's", 'a1200')
    new Notes('a1200', kv, a.scope).save({ id: 'n', at: { kind: 'part', part: 'U1' }, text: 'mine', t: 1 })
    new Progress('a1200', kv, () => 1, b.scope).set('C1', true)
    expect(new Notes('a1200', kv, b.scope).all()).toEqual([])
    expect(new Progress('a1200', kv, () => 1, a.scope).has('C1')).toBe(false)
    expect(new Progress('a1200', kv, () => 1, b.scope).has('C1')).toBe(true)
  })
  it('new and renamed projects get unique names', () => {
    const P = new Projects(mem()); P.create('A', 'a1200')
    expect(P.create('A', 'a4000').name).toBe('A (2)')
    const c = P.create('C', 'a1200'); expect(P.rename(c.id, 'A')).toBe('A (3)'); expect(P.rename(c.id, 'A (3)')).toBe('A (3)')
  })
  it('delete removes the project and what it stored', () => {
    const kv = mem(), P = new Projects(kv), a = P.create('A', 'a1200')
    new Notes('a1200', kv, a.scope).save({ id: 'n', at: { kind: 'part', part: 'U1' }, text: 'x', t: 1 })
    P.remove(a.id)
    expect(P.get(a.id)).toBeUndefined(); expect([...kv.m.keys()].some(k => k.includes(a.id))).toBe(false)
  })
  it('opening a file adds a new project and never touches an existing one', () => {
    const kv = mem(), P = new Projects(kv), mine = P.create("Peter's A1200, no video", 'a1200')
    new Notes('a1200', kv, mine.scope).save({ id: 'n1', at: { kind: 'part', part: 'U1' }, text: 'my own', t: 1 })
    const q = P.add(readProject(writeProject(sample()), BOARDS))
    expect(q.name).toBe("Peter's A1200, no video (2)"); expect(q.id).not.toBe(mine.id)
    expect(new Notes('a1200', kv, mine.scope).all().map(n => n.text)).toEqual(['my own'])
    expect(new Notes('a1200', kv, q.scope).all().map(n => n.text)).toEqual(['reflowed'])
    expect(new Progress('a1200', kv, () => 1, q.scope).has('C1')).toBe(true)
    expect(q.followed?.signals).toEqual(['_RESET', 'CLK'])
  })
  it('saving reads back what the project stored, with its unknown keys', () => {
    const kv = mem(), P = new Projects(kv)
    const f = JSON.parse(writeProject(sample())); f.readings = { R1: 5 }
    const q = P.add(readProject(JSON.stringify(f), BOARDS))
    P.update(q.id, { view: { dim: '2d', side: 0, k: 1, x: 5, y: 6, mode: 'build' } })
    const back = JSON.parse(writeProject(P.dataOf(q.id)!))
    expect(back.readings).toEqual({ R1: 5 }); expect(back.view.mode).toBe('build'); expect(back.build.C1[0]).toBe(1)
    expect(back.notes.overlays[0].notes[0].text).toBe('reflowed')
  })
  it('a project created in another tab is not lost when this tab saves its view', () => {
    const kv = mem(), A = new Projects(kv), B = new Projects(kv)
    const a = A.create('A', 'a1200'); B.create('B', 'a1200'); A.update(a.id, { view: { dim: '2d', side: 0, k: 1, x: 0, y: 0, mode: 'repair' } })
    expect(new Projects(kv).list().map(p => p.name).sort()).toEqual(['A', 'B'])
  })
  it('a damaged list is set aside, not trusted', () => {
    const kv = mem(); kv.setItem('abv-projects', '{bad'); const P = new Projects(kv)
    expect(P.list()).toEqual([]); expect([...kv.m.keys()].some(k => k.startsWith('abv-projects:unreadable:'))).toBe(true)
  })
})
