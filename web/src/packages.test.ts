import { describe, expect, it } from 'vitest'
import { dipBody, edgeFingers, shapeOf, type Prim } from './packages'
import { unit } from './pieces'
import type { Box3 } from './board3d'

type P = { n: string; x: number; y: number; w: number; h: number; a: number; round?: boolean; net?: number }
const pad = (n: string | number, x: number, y: number, w = 160, h = 160, a = 0): P => ({ n: String(n), x, y, w, h, a })
const box = (cx: number, cy: number, w: number, l: number, h: number, cls = 'ic', a = 0): Box3 => ({ cx, cy, w, l, a, h, cls })
/** A DIP with n pins, pin 1 at the origin, rows along x, 7.62 mm apart (board units, 0.01 mm). */
const dipPads = (n: number, w = 762) => { const k = n / 2, o: P[] = []; for (let i = 0; i < k; i++) o.push(pad(i + 1, i * 254, 0)); for (let i = 0; i < k; i++) o.push(pad(n - i, i * 254, w)); return o }
const bodies = (s: Prim[]) => s.filter(p => p.role === 'body')
const metal = (s: Prim[]) => s.filter(p => p.role === 'metal')

describe('shapeOf', () => {
  it('gives a DIP one lead per pin, the body between the rows and a pin 1 mark', () => {
    const ps = dipPads(14), s = shapeOf('dip', ps, box(762, 381, 1700, 700, 450))!
    const b = bodies(s)[0]
    expect(b.x).toBeCloseTo(762); expect(b.y).toBeCloseTo(381)
    expect(Math.min(b.w, b.l)).toBeLessThan(762); expect(Math.min(b.w, b.l)).toBeGreaterThan(500)   // narrower than the rows
    expect(Math.max(b.w, b.l)).toBeGreaterThan(6 * 254)                                              // longer than the pins
    const legs = metal(s).filter(p => p.z0 === 0)
    expect(legs.length).toBe(14)
    for (const q of ps) expect(legs.some(l => Math.hypot(l.x - q.x, l.y - q.y) < 1)).toBe(true)     // a leg on every pad
    const mk = s.filter(p => p.role === 'mark'); expect(mk.length).toBe(1)
    expect(Math.hypot(mk[0].x - 0, mk[0].y - 0)).toBeLessThan(Math.hypot(mk[0].x - 6 * 254, mk[0].y - 762))   // nearer pin 1 than pin 8
  })
  it('turns with the part: a DIP whose rows run up the board', () => {
    const ps = dipPads(8).map(p => ({ ...p, x: p.y, y: p.x })), s = shapeOf('dip', ps, box(381, 381, 900, 700, 450, 'ic', Math.PI / 2))!
    const b = bodies(s)[0]
    expect(b.x).toBeCloseTo(381); expect(b.y).toBeCloseTo(381)
    // the long side runs along y on the board, whichever way the box is turned
    const long = b.w >= b.l ? b.a : b.a + Math.PI / 2
    expect(Math.abs(Math.cos(long))).toBeLessThan(1e-6)
  })
  it('says nothing when the pads do not fit the kind', () => {
    expect(shapeOf('dip', [pad(1, 0, 0), pad(2, 254, 0), pad(3, 508, 0)], box(254, 0, 700, 200, 450))).toBeNull()
    expect(shapeOf('nonsense', dipPads(8), box(381, 381, 900, 700, 450))).toBeNull()
  })
  it('stands a radial capacitor as a can of the silkscreen width', () => {
    const s = shapeOf('radial', [pad(1, 0, 0), pad(2, 500, 0)], box(250, 0, 1000, 1000, 1250, 'radial'))!
    const can = s.find(p => p.s === 'cyl' && p.role === 'body')!
    expect(can.w).toBeCloseTo(1000); expect(can.z1).toBe(1250)
  })
  it('lays an axial part between its pads with a lead to each', () => {
    const s = shapeOf('axial', [pad(1, 0, 0), pad(2, 1016, 0)], box(508, 0, 650, 270, 250, 'axial'))!
    const rod = s.find(p => p.s === 'rod')!
    expect(rod.x).toBeCloseTo(508); expect(rod.w).toBeLessThan(1016); expect(rod.l).toBeGreaterThan(100)
    expect(metal(s).length).toBeGreaterThanOrEqual(4)
  })
  it('gives an axial part whose box is only its pads (no silkscreen) a body of the usual size', () => {
    const s = shapeOf('axial', [{ ...pad(1, 0, 0, 137, 137), L: 2 }, { ...pad(2, 1016, 0, 137, 137), L: 2 }], box(508, 0, 1153, 137, 300, 'other'))!
    const rod = s.find(p => p.s === 'rod')!
    expect(rod.l).toBeCloseTo(250); expect(rod.w).toBeLessThan(1016 - 150 + 1); expect(rod.w).toBeGreaterThan(500)
  })
  it('draws a PLCC as a square body with a lead at each of its pads', () => {
    const ps: P[] = []; let k = 1
    for (let i = 0; i < 5; i++) { ps.push(pad(k++, (i + 1) * 127, 0, 60, 200)); ps.push(pad(k++, (i + 1) * 127, 762, 60, 200)); ps.push(pad(k++, 0, (i + 1) * 127, 200, 60)); ps.push(pad(k++, 762, (i + 1) * 127, 200, 60)) }
    const s = shapeOf('plcc', ps, box(381, 381, 900, 900, 450))!
    const b = bodies(s)[0]; expect(b.w).toBeCloseTo(b.l)
    expect(metal(s).length).toBe(20)
  })
  it('leaves fiducial dots beside a PLCC out of its leads', () => {
    const ps: P[] = []; let k = 1
    for (let i = 0; i < 5; i++) { ps.push(pad(k++, (i + 1) * 127, 0, 60, 200)); ps.push(pad(k++, (i + 1) * 127, 762, 60, 200)); ps.push(pad(k++, 0, (i + 1) * 127, 200, 60)); ps.push(pad(k++, 762, (i + 1) * 127, 200, 60)) }
    ps.push({ ...pad(21, 100, 100, 76, 76), round: true, net: -1 }, { ...pad(22, 660, 660, 76, 76), round: true, net: -1 })
    const s = shapeOf('plcc', ps, box(381, 381, 900, 900, 450))!
    expect(s).not.toBeNull(); expect(metal(s).length).toBe(20)
  })
  it('turns a TO-92 round side away from the pad line towards the silkscreen', () => {
    const ps = [pad(1, 0, 0), pad(2, 127, 0), pad(3, 254, 0)]
    const s = shapeOf('to92', ps, box(127, 80, 500, 400, 480, 'to92'))!
    const half = s.find(p => p.s === 'half')!
    // the round side points along a + 90 degrees: here towards +y, where the silkscreen box lies
    expect(Math.sin(half.a + Math.PI / 2)).toBeGreaterThan(0.99)
    expect(shapeOf('to92', ps, box(127, 0, 500, 400, 480, 'to92'))).toBeNull()   // the box gives no side: unknown
  })
  it('puts a D-sub metal face along the long side away from its pins', () => {
    const ps = Array.from({ length: 13 }, (_, i) => pad(i + 1, i * 277, 700))   // pins near y = 700, the box reaches up to y = -1400
    const s = shapeOf('dsub', ps, box(1662, -350, 5000, 2100, 1000, 'conn'))!
    const face = metal(s).find(p => p.l === 80)!
    expect(face.y).toBeLessThan(-350)                        // on the far side from the pins
    expect(Math.abs(Math.cos(face.a))).toBeCloseTo(1)        // running along x, the box's long side
  })
  it('builds pieces that match what Prim says: the half-cylinder bulges towards +y, a rod lies along x, all stand on z', () => {
    const bb = (s: Prim['s']) => { const g = unit(s); g.computeBoundingBox(); return g.boundingBox! }
    const h = bb('half'); expect(h.min.y).toBeCloseTo(0); expect(h.max.y).toBeCloseTo(0.5); expect(h.min.x).toBeCloseTo(-0.5); expect(h.max.x).toBeCloseTo(0.5)
    const r = bb('rod'); expect(r.max.x - r.min.x).toBeCloseTo(1); expect(r.max.z - r.min.z).toBeCloseTo(1)
    for (const s of ['box', 'cyl', 'half'] as const) { const b = bb(s); expect(b.min.z).toBeCloseTo(-0.5); expect(b.max.z).toBeCloseTo(0.5) }
  })
  it('draws no pin 1 dot when the board numbers pads in file order, not by pin', () => {
    expect(shapeOf('dip', dipPads(14), box(762, 381, 1700, 700, 450), { pin1: false })!.some(p => p.role === 'mark')).toBe(false)
  })
  it('puts a QFP pin 1 dot on the body when pin 1 is on a side near a corner', () => {
    const ps: P[] = []; let k = 2
    for (let i = 0; i < 10; i++) { ps.push(pad(k++, 300 + i * 65, 0, 30, 150)); ps.push(pad(k++, 300 + i * 65, 1200, 30, 150)); ps.push(pad(k++, 1200, 300 + i * 65, 150, 30)) }
    for (let i = 0; i < 10; i++) ps.push(pad(i === 0 ? 1 : k++, 0, 300 + i * 65, 150, 30))   // pin 1 on the left side, its first pad
    const s = shapeOf('qfp', ps, box(600, 600, 1300, 1300, 300))!, b = bodies(s)[0], m = s.find(p => p.role === 'mark')!
    expect(Math.abs(m.x - b.x)).toBeLessThan(b.w / 2); expect(Math.abs(m.y - b.y)).toBeLessThan(b.l / 2)
    expect(m.x).toBeLessThan(b.x); expect(m.y).toBeLessThan(b.y)   // and in pin 1's corner
  })
  it('centres a TO-92 on its middle pin whatever order the pads come in', () => {
    const ps = [pad(2, 127, 0), pad(3, 254, 0), pad(1, 0, 0)]
    const half = shapeOf('to92', ps, box(127, 80, 500, 400, 480, 'to92'))!.find(p => p.s === 'half')!
    expect(half.x).toBeCloseTo(127); expect(half.y).toBeCloseTo(0)
  })
  it('lets a click on a D-sub metal face open the part', () => {
    const ps = Array.from({ length: 13 }, (_, i) => pad(i + 1, i * 277, 700))
    const s = shapeOf('dsub', ps, box(1662, -350, 5000, 2100, 1000, 'conn'))!
    expect(metal(s).every(p => p.pick)).toBe(true)
  })
  it('leaves only round, unconnected dots out as fiducials', () => {
    const ps: P[] = []; let k = 1
    for (let i = 0; i < 5; i++) { ps.push(pad(k++, (i + 1) * 127, 0, 60, 200)); ps.push(pad(k++, (i + 1) * 127, 762, 60, 200)); ps.push(pad(k++, 0, (i + 1) * 127, 200, 60)); ps.push(pad(k++, 762, (i + 1) * 127, 200, 60)) }
    const fid = (p: P) => ({ ...p, round: true, net: -1 }), lead = (p: P) => ({ ...p, round: false, net: 5 })
    expect(shapeOf('plcc', [...ps, fid(pad(21, 100, 100, 76, 76))], box(381, 381, 900, 900, 450))).not.toBeNull()
    expect(shapeOf('plcc', [...ps, lead(pad(21, 100, 100, 76, 76))], box(381, 381, 900, 900, 450))).toBeNull()
  })
  it('caps a chip resistor with metal ends on its pads', () => {
    const s = shapeOf('chip', [pad(1, 0, 0, 100, 125), pad(2, 190, 0, 100, 125)], box(95, 0, 290, 125, 60, 'chip'))!
    expect(metal(s).length).toBe(2); expect(bodies(s).length).toBe(1)
  })
  it('draws a chip resistor at its true size: white ceramic, black glass on top, plated ends', () => {
    const ps = [pad(1, 0, 0, 190, 130), pad(2, 340, 0, 190, 130)], s = shapeOf('res', ps, box(170, 0, 320, 160, 55, 'chip'))!
    const [base, glass] = bodies(s)
    expect(glass.c).not.toBe(base.c); expect(glass.z1).toBe(55); expect(glass.z0).toBe(base.z1); expect(glass.w).toBeLessThan(base.w)
    const x = s.flatMap(p => [p.x - p.w / 2, p.x + p.w / 2]); expect(Math.min(...x)).toBeCloseTo(10); expect(Math.max(...x)).toBeCloseTo(330)
    expect(metal(s).every(m => m.z1 < glass.z1)).toBe(true)
  })
  it('draws a tantalum with a bar at plus only where plus is known', () => {
    const ps = [pad(1, 0, 0, 259, 292), pad(2, 676, 0, 259, 292)], b = box(338, 0, 730, 430, 280, 'chip')
    const s = shapeOf('tantalum', ps, { ...b, out: [-338, 0] })!, bar = bodies(s)[1]
    expect(bodies(s).length).toBe(2); expect(bar.x).toBeLessThan(338); expect(bar.z0).toBe(280)
    expect(bodies(shapeOf('tantalum', ps, b)!).length).toBe(1)
  })
  it('draws a ceramic capacitor and a ferrite as a block between two metal ends, in their own colours', () => {
    const ps = [pad(1, 0, 0, 190, 130), pad(2, 0, 340, 190, 130)], b = { ...box(0, 170, 320, 160, 110, 'chip'), a: Math.PI / 2 }
    const c = shapeOf('ceramic', ps, b)!, f = shapeOf('bead', ps, b)!
    for (const s of [c, f]) { expect(bodies(s).length).toBe(1); expect(metal(s).length).toBe(2); expect(Math.abs(metal(s)[0].y - metal(s)[1].y)).toBeGreaterThan(200) }
    expect(bodies(c)[0].c).not.toBe(bodies(f)[0].c)
    expect(shapeOf('res', ps.slice(0, 1), b)).toBeNull()
  })
})

describe('sip', () => {
  it('draws one upright body over a row of pins', () => {
    const pads = [0, 1, 2, 3, 4, 5, 6, 7].map(i => ({ n: String(i + 1), x: i * 254, y: 0, w: 150, h: 150, a: 0, L: 2 }))
    const s = shapeOf('sip', pads, { cx: 889, cy: 0, w: 2000, l: 200, h: 500, a: 0, cls: 'ic' } as never)!
    const body = s.filter(p => p.role === 'body')
    expect(body).toHaveLength(1)
    expect(body[0].z1).toBe(500)
    expect(Math.max(body[0].w, body[0].l)).toBeGreaterThan(7 * 254)
    expect(Math.min(body[0].w, body[0].l)).toBeLessThan(300)
  })
})

describe('edgeFingers', () => {
  const row = (n: number, L: (i: number) => number) => Array.from({ length: n }, (_, i) => ({ L: L(i) }))
  it('is a card edge: surface pads only, on both sides, at least ten (Zorro, the A500 expansion port)', () => {
    expect(edgeFingers(row(100, i => i % 2))).toBe(true)
    expect(edgeFingers(row(86, i => (i < 43 ? 0 : 1)))).toBe(true)
  })
  it('is not a part on one side, a through-hole connector or a two-sided pair of pads', () => {
    expect(edgeFingers(row(100, () => 0))).toBe(false)
    expect(edgeFingers(row(100, i => (i ? i % 2 : 2)))).toBe(false)
    expect(edgeFingers(row(4, i => i % 2))).toBe(false)
  })
})

describe('more kinds (21 December 2026): EMI filters, oscillator cans and trimmers', () => {
  const th = (n: number, x: number, y: number) => ({ ...pad(n, x, y, 137, 137), L: 2 })
  it('stands a three-terminal EMI filter as a flat block over its row, a lead on each pad', () => {
    const ps = [th(1, 0, 0), th(2, 254, 0), th(3, 508, 0)], s = shapeOf('emi', ps, box(254, 0, 645, 137, 300, 'other'))!
    const b = bodies(s); expect(b).toHaveLength(1)
    expect(b[0].x).toBeCloseTo(254); expect(b[0].y).toBeCloseTo(0)
    expect(Math.max(b[0].w, b[0].l)).toBeGreaterThan(508); expect(Math.min(b[0].w, b[0].l)).toBeLessThan(400)
    expect(Math.abs(Math.cos(b[0].w >= b[0].l ? b[0].a : b[0].a + Math.PI / 2))).toBeCloseTo(1)   // along the row
    const legs = metal(s); expect(legs).toHaveLength(3)
    for (const q of ps) expect(legs.some(l => Math.hypot(l.x - q.x, l.y - q.y) < 1)).toBe(true)
    expect(shapeOf('emi', ps.slice(0, 2), box(127, 0, 400, 137, 300))).toBeNull()
    expect(shapeOf('emi', [th(1, 0, 0), th(2, 254, 0), th(3, 254, 254)], box(127, 127, 400, 400, 300))).toBeNull()   // not a row
  })
  it('draws an oscillator as a metal can over its four pins, clickable as the part', () => {
    const ps = [th(1, 0, 0), th(7, 1524, 0), th(8, 1524, 762), th(14, 0, 762)], s = shapeOf('osc', ps, box(762, 381, 1661, 899, 500, 'xtal'))!
    const can = bodies(s)[0]
    expect(can.x).toBeCloseTo(762); expect(can.y).toBeCloseTo(381)
    expect(Math.max(can.w, can.l)).toBeGreaterThan(1524 + 300); expect(Math.min(can.w, can.l)).toBeGreaterThan(762 + 300)
    expect(can.c).toBeDefined()
    expect(shapeOf('osc', ps.slice(0, 3), box(762, 381, 1661, 899, 500))).toBeNull()
  })
  it('stands a trimmer capacitor as a short round body between its two pins', () => {
    const s = shapeOf('trimmer', [th(1, 0, 0), th(2, 508, 0)], box(254, 0, 645, 137, 300, 'other'))!
    const c = s.find(p => p.s === 'cyl' && p.role === 'body')!
    expect(c.x).toBeCloseTo(254); expect(c.w).toBeGreaterThan(508); expect(c.z1).toBeLessThanOrEqual(500)
    expect(shapeOf('trimmer', [th(1, 0, 0)], box(0, 0, 137, 137, 300))).toBeNull()
  })
})

describe('filter places, lying parts and RCA jacks (21 December 2026)', () => {
  const th = (n: number | string, x: number, y: number) => ({ ...pad(n, x, y, 160, 160), L: 2 })
  // the A500+ EMI_Filter_Long place: pads 1, 2, 3 at 2.54 mm and a second pad 1 10.16 mm out
  const place = [th(1, 0, 0), th(2, 254, 0), th(3, 508, 0), th(1, -762, 0)]
  it('puts a filter on the three pads in a row of a four-pad place and leaves the far pad bare', () => {
    const s = shapeOf('emi', place, box(-127, 0, 1295, 381, 300, 'other'))!
    const b = bodies(s); expect(b).toHaveLength(1)
    expect(b[0].x).toBeCloseTo(254)
    const legs = metal(s); expect(legs).toHaveLength(3)
    expect(legs.some(l => Math.hypot(l.x + 762, l.y) < 1)).toBe(false)
  })
  it('lays a two-lead part of a four-pad place from the far pad to the other end', () => {
    const s = shapeOf('axial', place, box(-127, 0, 1295, 381, 300, 'other'))!
    const rod = s.find(p => p.s === 'rod')!
    expect(rod.x).toBeCloseTo((508 - 762) / 2); expect(rod.y).toBeCloseTo(0)
    expect(rod.w).toBeLessThan(1270 - 150); expect(rod.l).toBeCloseTo(250)   // the usual size, not the silkscreen's
    const feet = metal(s).filter(p => p.z0 === 0)
    expect(feet).toHaveLength(2)
    for (const x of [-762, 508]) expect(feet.some(l => Math.hypot(l.x - x, l.y) < 1)).toBe(true)
  })
  it('turns an RCA jack to face the side its third pad is on, the sleeve out past it', () => {
    for (const s of [1, -1]) {
      const ps = [th(1, -375, 0), th(2, 375, 0), th(3, 0, -400 * s)], sh = shapeOf('rca', ps, box(0, -100 * s, 1000, 900, 1250, 'conn'))!
      const sleeve = sh.find(p => p.s === 'rod' && p.role === 'metal')!
      expect(Math.sign(sleeve.y)).toBe(-s); expect(Math.abs(sleeve.y)).toBeGreaterThan(400)   // in front of the third pad
      expect(sleeve.x).toBeCloseTo(0)
      expect(Math.abs(Math.sin(sleeve.a))).toBeCloseTo(1)                                     // lying across the pin row
      expect(sleeve.z0).toBeGreaterThan(0)
      const house = bodies(sh).find(p => p.s === 'box')!
      expect(house.z1).toBeGreaterThan(sleeve.z1); expect(Math.abs(house.y)).toBeLessThan(Math.abs(sleeve.y))
    }
    expect(shapeOf('rca', [th(1, -375, 0), th(2, 375, 0)], box(0, 0, 1000, 900, 1250))).toBeNull()
    expect(shapeOf('rca', [th(1, -375, 0), th(2, 375, 0), th(3, 300, -400)], box(0, 0, 1000, 900, 1250))).toBeNull()   // not the jack's pattern
  })
})

describe('a PCMCIA card slot (21 December 2026)', () => {
  // A1200 CN15: four lines of 17 pins running along y, 1.9 mm apart; the board edge 28 mm towards -x
  const ps: P[] = []
  for (let c = 0; c < 4; c++) for (let i = 0; i < 17; i++) ps.push({ ...pad(c * 17 + i + 1, c * 190, (c % 2) * 127 + i * 254, 137, 137), L: 2 } as P)
  const b: Box3 = { ...box(285, 2100, 700, 5400, 600, 'conn'), out: [-2840, 0] }
  it('draws a header over the pins and two card guides out to the board edge', () => {
    const s = shapeOf('pcmcia', ps, b)!
    const bs = bodies(s); expect(bs.length).toBe(3)
    const house = bs[0]; expect(house.x).toBeCloseTo(285); expect(house.z1).toBeGreaterThan(300)
    const rails = bs.slice(1)
    for (const r of rails) {
      expect(r.x).toBeLessThan(0); expect(r.x - Math.max(r.w, r.l) / 2).toBeGreaterThan(285 - 2840 - 5)   // towards the edge, not past it
      expect(Math.abs(r.y - 2100)).toBeGreaterThan(2600)                                                     // either side of a 54 mm card
    }
    expect(shapeOf('pcmcia', ps, { ...b, out: undefined })).toBeNull()                                         // no edge: no way to draw it
  })
})

describe('electrolytic capacitors (23 December 2026)', () => {
  const land = (n: number, x: number) => pad(n, x, 0, 370, 130), b = { ...box(275, 0, 660, 660, 580, 'radial'), out: [-275, 0] as [number, number] }
  it('stands a surface mount can on a square base, inside its own height, with leads over the pads', () => {
    const s = shapeOf('can', [land(1, 0), land(2, 550)], b)!, can = s.filter(p => p.s === 'cyl')
    expect(Math.max(...can.map(p => p.z1))).toBe(580); expect(can.every(p => p.w <= 630)).toBe(true)
    expect(s.filter(p => p.s === 'base').length).toBe(1); expect(metal(s).length).toBe(2)
    const [l, r] = metal(s).sort((x, y) => x.x - y.x); expect((l.x + r.x) / 2).toBeCloseTo(275); expect(l.x - l.w / 2).toBeLessThan(0); expect(r.x + r.w / 2).toBeGreaterThan(550)
  })
  it('turns the cut corners to the plus pad and the black mark away from it', () => {
    for (const [out, a] of [[[-275, 0], Math.PI], [[275, 0], 0]] as [[number, number], number][]) {
      const s = shapeOf('can', [land(1, 0), land(2, 550)], { ...b, out })!
      for (const k of ['base', 'slice']) expect(Math.cos(s.find(p => p.s === k)!.a - a)).toBeCloseTo(1)
    }
    const f = (k: Prim['s']) => { const g = unit(k); g.computeBoundingBox(); return { bb: g.boundingBox!, p: g.getAttribute('position') } }
    const sl = f('slice').bb; expect(sl.min.x).toBeCloseTo(-0.5); expect(sl.max.x).toBeCloseTo(-0.25)          // away from the angle
    const ba = f('base'); expect(ba.bb.max.x).toBeCloseTo(0.5)
    for (let i = 0; i < ba.p.count; i++) if (ba.p.getX(i) > 0.49) expect(Math.abs(ba.p.getY(i))).toBeLessThan(0.21)   // cut towards it
    for (const k of ['base', 'slice'] as const) { const z = f(k).bb; expect(z.min.z).toBeCloseTo(-0.5); expect(z.max.z).toBeCloseTo(0.5) }
  })
  it('shows no polarity where the board does not say', () => {
    const s = shapeOf('can', [land(1, 0), land(2, 550)], { ...b, out: undefined })!
    expect(s.some(p => p.s === 'base' || p.s === 'slice')).toBe(false)
    const r = [pad(1, 0, 0), pad(2, 500, 0)], rb = box(250, 0, 1000, 1000, 1250, 'radial')
    expect(shapeOf('radial', r, rb)!.some(p => p.s === 'slice')).toBe(false)
    expect(Math.cos(shapeOf('radial', r, { ...rb, out: [-250, 0] })!.find(p => p.s === 'slice')!.a)).toBeCloseTo(-1)
  })
})

describe('DIP bodies at their JEDEC size', () => {
  it('sizes the body from the pin count and the row spacing', () => {
    const mm = (x: number) => x / 100
    expect(mm(dipBody(10, 762).len)).toBeCloseTo(26, 1)       // DIP-20 (74LS245): 26 mm
    expect(mm(dipBody(10, 762).wid)).toBeCloseTo(6.35, 2)     // 300 mil rows: 6.35 mm wide
    expect(mm(dipBody(7, 762).len)).toBeCloseTo(19.1, 1)      // DIP-14
    expect(mm(dipBody(4, 762).len)).toBeCloseTo(9.3, 1)       // DIP-8
    expect(mm(dipBody(20, 1524).len)).toBeCloseTo(52.3, 1)    // DIP-40, 600 mil
    expect(mm(dipBody(20, 1524).wid)).toBeCloseTo(13.7, 1)    // 13.7 mm wide
    expect(mm(dipBody(14, 1524).len)).toBeCloseTo(36.8, 1)    // DIP-28, 600 mil
    expect(mm(dipBody(32, 2286).len)).toBeCloseTo(81.5, 1)    // the 68000's DIP-64, 900 mil
    expect(mm(dipBody(32, 2286).wid)).toBeGreaterThan(20)
    const b = dipBody(10, 762); expect(mm(b.standoff)).toBeCloseTo(0.5); expect(mm(b.thick)).toBeCloseTo(3.3)
  })
  it('falls back to the pin span plus 3 mm for a size it has no table for, and is always longer than the pins', () => {
    expect(dipBody(13, 762).len).toBe(12 * 254 + 300)
    for (let per = 2; per <= 40; per++) for (const span of [762, 1016, 1524, 2286]) expect(dipBody(per, span).len).toBeGreaterThan((per - 1) * 254)
  })
  it('draws a DIP-20 as a black body 3.3 mm thick on a 0.5 mm standoff, with a notch at pin 1 and two pieces per lead', () => {
    const ps = dipPads(20), s = shapeOf('dip', ps, box(1143, 381, 2700, 700, 450))!
    const b = bodies(s)[0]
    expect(b.c).toBe(0x17181b); expect(b.z0).toBe(50); expect(b.z1).toBe(380)
    expect(Math.max(b.w, b.l)).toBe(2600); expect(Math.min(b.w, b.l)).toBe(635)
    const notch = s.find(p => p.s === 'half')!
    expect(notch).toBeTruthy(); expect(notch.x).toBeLessThan(b.x - 1200)   // at the pin 1 end (pin 1 at x = 0)
    expect(notch.z0).toBeLessThan(b.z1); expect(notch.z1).toBeGreaterThan(b.z1)
    expect(metal(s).length).toBe(40)
    for (const q of ps) {   // every lead comes down to its hole, out from under the body's side
      const at = metal(s).filter(l => Math.abs(l.x - q.x) < 1)
      expect(at.some(l => l.z0 === 0 && Math.abs(l.y - q.y) < 1 && l.w <= 60)).toBe(true)  // the leg down into the hole
      expect(at.some(l => l.z0 > 0 && l.w === 150)).toBe(true)                              // the wide shoulder out of the body
    }
  })
  it('puts the notch on the other end when pin 1 is there', () => {
    const ps = dipPads(14).map(p => ({ ...p, x: 6 * 254 - p.x })), s = shapeOf('dip', ps, box(762, 381, 1700, 700, 450))!
    expect(s.find(p => p.s === 'half')!.x).toBeGreaterThan(762 + 700)
    expect(shapeOf('dip', ps, box(762, 381, 1700, 700, 450), { pin1: false })!.some(p => p.s === 'half')).toBe(false)   // pads in file order: no notch
  })
  it('sets a chip in a socket on the socket frame, both dark, the chip at its own size', () => {
    const s = shapeOf('dip', dipPads(20), box(1143, 381, 2700, 900, 680, 'socket'))!
    const [frame, chip] = bodies(s)
    expect(frame.z0).toBe(0); expect(frame.z1).toBe(300); expect(Math.max(frame.w, frame.l)).toBeGreaterThan(Math.max(chip.w, chip.l))
    expect(chip.z0).toBe(350); expect(chip.z1).toBe(680); expect(chip.c).toBe(0x17181b)
    expect(metal(s).every(l => l.z0 >= 300)).toBe(true)   // the chip's leads go into the socket, not the board
  })
  it('makes a 600 mil DIP-40 13.7 mm wide, between its rows', () => {
    const s = shapeOf('dip', dipPads(40, 1524), box(2413, 762, 5300, 1500, 450))!, b = bodies(s)[0]
    expect(Math.min(b.w, b.l)).toBe(1372); expect(Math.max(b.w, b.l)).toBe(5230); expect(b.y).toBeCloseTo(762)
  })
})

describe('axial ceramic capacitors', () => {
  it('lays a small tan bead of its true size between its two leads, the leads bent down into the holes', () => {
    const s = shapeOf('axcap', [pad(1, 0, 0), pad(2, 1016, 0)], box(508, 0, 400, 240, 260, 'axial'))!
    const [b] = bodies(s)
    expect(b.s).toBe('rod'); expect(b.w).toBe(400); expect(b.l).toBe(240); expect(b.c).toBe(0xd9a64e)
    expect(b.x).toBeCloseTo(508); expect(b.z1).toBeCloseTo(260)
    const m = metal(s); expect(m.filter(l => l.z0 === 0).length).toBe(2)
    for (const x of [0, 1016]) expect(m.some(l => l.z0 === 0 && Math.abs(l.x - x) < 1)).toBe(true)
  })
  it('says nothing when its body would not fit between the holes', () => {
    expect(shapeOf('axcap', [pad(1, 0, 0), pad(2, 400, 0)], box(200, 0, 400, 240, 260, 'axial'))).toBeNull()
  })
})
