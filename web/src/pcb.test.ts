import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { boardRings } from './board3d'
import { apart, contrast, onSheet, fromTheme, mix, PCBS, pcbId, readPcb, samePcb, seen, withPcb, type PcbColours } from './pcb'
import { FORMAT, Projects, readProject, writeProject } from './project'
import { DARK, recolour, type Palette } from './theme'

/** The board palettes of the real themes, from app.css. */
const css: string = readFileSync(new URL('./app.css', import.meta.url), 'utf8')
const THEMED: [string, Palette][] = [...css.matchAll(/\[data-theme=(\w+)\]\s*\{([^}]*)\}/g)].map(m => {
  const v = (k: string) => new RegExp(`--b-${k}:\\s*([^;]+);`).exec(m[2])![1].trim()
  return [m[1], { ...DARK, bg: v('bg'), copper: [v('cu-top'), v('cu-bot'), v('cu-in1'), v('cu-in2')], star: v('star'), hot: v('hot'), mark: v('text'), mask: v('mask'), padTh: v('pad-th'), silk: v('silk'), sel: v('sel').split(',') } as Palette]
})
const far = (a: string, b: string) => { const c = (h: string) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), x = c(a), y = c(b); return Math.hypot(...x.map((v, i) => v - y[i])) }

describe('board colours', () => {
  it('are read only when all five are colours', () => {
    const g = PCBS[0][2]
    expect(readPcb({ ...g, board: '#ABCDEF', more: 1 })).toEqual({ ...g, board: '#abcdef' })
    for (const bad of [undefined, null, 'green', [], {}, { ...g, silk: undefined }, { ...g, board: 'red' }, { ...g, pads: '#fff' }, { ...g, top: 'url(x)' }, { ...g, top: 5 }]) expect(readPcb(bad)).toBeUndefined()
  })
  it('know the ready-made board they are, or that they are your own', () => {
    for (const [id, , c] of PCBS) expect(pcbId({ ...c })).toBe(id)
    expect(pcbId(undefined)).toBe(''); expect(pcbId({ ...PCBS[0][2], silk: '#000001' })).toBe('own')
    expect(samePcb(undefined, PCBS[0][2])).toBe(false); expect(samePcb({ ...PCBS[0][2] }, PCBS[0][2])).toBe(true)
    expect(readPcb(fromTheme(DARK))).toBeDefined()
  })
  it('every ready-made board shows its own tracks, pads and print', () => {
    for (const [id, , c] of PCBS) {
      for (const k of ['top', 'bottom'] as const) expect(contrast(c[k], c.board), `${id} ${k}`).toBeGreaterThanOrEqual(2)
      expect(contrast(c.pads, c.board), `${id} pads`).toBeGreaterThanOrEqual(3); expect(contrast(c.silk, c.board), `${id} silk`).toBeGreaterThanOrEqual(4.5)
      expect(far(c.top, c.bottom), `${id} top and bottom`).toBeGreaterThanOrEqual(40)
    }
  })
  it('followed signals, lines and marks show on every ready-made board in every theme, and stay apart', () => {
    expect(THEMED.length).toBe(5)
    for (const [t, p] of THEMED) for (const [id, , c] of PCBS) {
      const q = withPcb(p, c), on = [c.board, mix(c.board, c.top, 0.36), mix(c.board, c.bottom, 0.36)]
      for (const x of [...q.sel, q.star, q.hot, q.mark]) for (const b of on) expect(contrast(x, b), `${t} ${id} ${x} on ${b}`).toBeGreaterThanOrEqual(3)
      expect(apart(q.sel), `${t} ${id} ${q.sel}`).toBeGreaterThanOrEqual(45)
      expect(contrast(q.pin, q.padTh)).toBeGreaterThanOrEqual(4.5)
      expect(q.bg).toBe(p.bg); expect(q.text).toBe(p.text); expect(q.sch).toBe(p.sch)
    }
  })
  it('colours nobody would pick still show the signals as well as they can', () => {
    for (const board of ['#000000', '#ffffff', '#808080', '#777777', '#ffe14d', '#ff0000', '#00ff00', '#0000ff']) {
      const q = withPcb(DARK, { board, top: board, bottom: board, pads: board, silk: board }); for (const x of q.sel) expect(contrast(x, board), board).toBeGreaterThanOrEqual(3)
    }
    expect(seen('#ffffff', ['#000000'], 3)).toBe('#ffffff')   // what already shows is left alone
    expect(contrast(seen('#888888', ['#000000', '#ffffff'], 21), '#000000')).toBeGreaterThan(1)   // no answer: the best there is
  })
  it('followed signals show on the see-through sheets of the stack-up, and the theme\'s own are left alone', () => {
    for (const [t, p] of THEMED) for (const [id, , c] of PCBS) {
      const q = withPcb(p, c); const cs = q.sel.map(x => onSheet(x, q))
      for (const x of cs) for (const b of [q.bg, mix(q.bg, c.board, 0.3)]) expect(contrast(x, b), `${t} ${id} ${x}`).toBeGreaterThanOrEqual(3)
      expect(apart(cs), `${t} ${id} ${cs}`).toBeGreaterThanOrEqual(35)
    }
    expect(onSheet('#123456', DARK)).toBe('#123456')
  })
  it('a followed signal keeps its place when the board changes colour', () => {
    const w = withPcb(DARK, PCBS.find(([id]) => id === 'white')![2]); DARK.sel.forEach((c, i) => { expect(recolour(c, DARK, w)).toBe(w.sel[i]); expect(recolour(w.sel[i], w, DARK)).toBe(c) })
    for (const [t, p] of THEMED) for (const [id, , c] of PCBS) expect(new Set(withPcb(p, c).sel).size, `${t} ${id}`).toBe(8)
  })
})

describe('board colours in a project', () => {
  const kv = () => { const m = new Map<string, string>(); return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) } }
  const mine: PcbColours = { ...PCBS[1][2], pads: '#cccccc' }
  it('are kept with it, in its .abv file, and come back from it', () => {
    const P = new Projects(kv()), p = P.create('Mine', 'a1200'), other = P.create('Other', 'a1200'); P.setPcb(p.id, mine)
    P.update(p.id, { followed: { signals: ['CLK'], through: { on: false, depth: 1 } } })
    expect(P.get(p.id)!.pcb).toEqual(mine); expect(P.get(other.id)!.pcb).toBeUndefined()
    const t = writeProject(P.dataOf(p.id)!); expect(JSON.parse(t)).toMatchObject({ version: 2, pcb: mine })
    expect(P.add(readProject(t, ['a1200'])).pcb).toEqual(mine)
    P.setPcb(p.id, undefined); expect(P.get(p.id)!.pcb).toBeUndefined(); expect('pcb' in JSON.parse(writeProject(P.dataOf(p.id)!))).toBe(false)
  })
  it('a file without them, or with bad ones, opens in the theme\'s colours', () => {
    const f = { format: FORMAT, version: 2, name: 'x', board: 'a1200' }
    for (const pcb of [undefined, 'green', { board: '#000000' }, { ...mine, silk: 'javascript:1' }]) {
      const d = readProject(JSON.stringify({ ...f, pcb }), ['a1200']); expect(d.pcb).toBeUndefined(); expect(d.extra).toEqual({})
    }
  })
})

describe('the shape that is filled', () => {
  it('is the outline with its holes, or the bounding box when the edge does not close', () => {
    const box = [0, 0, 1000, 500], hole = [100, 100, 200, 100, 200, 200, 100, 100]
    expect(boardRings([[0, 0, 1000, 0], [1000, 500, 0, 500, 0, 0], [1000, 0, 1000, 500], hole], box).length).toBe(2)
    expect(boardRings([[0, 0, 1000, 0], [1000, 500, 0, 500]], box)).toEqual([[0, 0, 1000, 0, 1000, 500, 0, 500, 0, 0]])
  })
})
