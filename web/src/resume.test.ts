import { describe, expect, it } from 'vitest'
import { load, save, type Resume } from './resume'
const mem = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) } }
const r: Resume = { hash: '#board=a4000', project: 'p1', view: { k: .2, x: 5, y: 6 }, cam: { eye: [1, 2, 3], at: [0, 0, 0], turn: 1, turnTo: -1.5 }, on: { lab: false }, at: { t3apart: '40' }, pane: false, tab: 'n', info: true, signal: '_RST', star: false, starPower: true, allRows: true, portBack: true, trail: [{ part: 'U1', pin: '3', k: 1, ox: 2, oy: 3, side: 1 }], search: 'gary', sheet: { k: 2, x: 3, y: 4, find: 'CLK' }, scroll: { out: 120 }, preview: 'a600-r2a' }
describe('what a refresh brings back', () => {
  it('comes back whole under the same address', () => { const s = mem(); save(s, r); expect(load(s, r.hash)).toEqual(r) })
  it('is not used under another address: a link shows what the link says', () => { const s = mem(); save(s, r); expect(load(s, '#board=a4000&part=U1')).toBeNull() })
  it('is nothing without storage, without a save or with broken text', () => {
    expect(load(null, '')).toBeNull(); expect(load(mem(), '')).toBeNull()
    const s = mem(); s.setItem('abv-resume', '{'); expect(load(s, '')).toBeNull()
  })
  it('drops fields that are not what they should be', () => {
    const s = mem(); s.setItem('abv-resume', JSON.stringify({ hash: '', view: { k: 0, x: 1, y: 1 }, cam: { eye: [1, 2], at: [0, 0, 0], turn: 0, turnTo: 0 }, on: { lab: 'yes', scr: true }, tab: 'x', trail: [{ part: 3 }], scroll: { out: null } }))
    expect(load(s, '')).toMatchObject({ view: undefined, cam: undefined, on: { scr: true }, tab: undefined, trail: [], scroll: {}, star: true })
  })
  it('a full store loses nothing else', () => { expect(() => save({ getItem: () => null, setItem: () => { throw new Error('full') } }, r)).not.toThrow() })
})
