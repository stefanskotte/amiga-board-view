import { describe, expect, it } from 'vitest'
import { arcControl, boxOf, copperLayers, faceUV, loops, meshArrays, modelPose, stackZ, arcEnd } from './board3d'
import { fixture } from './fixture'
import { Viewport } from './view'

const area = (r: number[]) => { let a = 0; for (let i = 0; i < r.length - 2; i += 2) a += r[i] * r[i + 3] - r[i + 2] * r[i + 1]; return Math.abs(a / 2) }

describe('board outline', () => {
  it('joins separate edges into one closed ring', () => {
    const r = loops([[0, 0, 100, 0], [100, 0, 100, 50], [100, 50, 0, 50], [0, 50, 0, 0]])
    expect(r).toHaveLength(1); expect(area(r[0])).toBeCloseTo(5000)
  })
  it('joins edges drawn in either direction and with small gaps', () => {
    const r = loops([[0, 0, 100, 0], [100, 50, 100, 2], [100, 50, 0, 50], [0, 0, 0, 50]])
    expect(r).toHaveLength(1); expect(area(r[0])).toBeGreaterThan(4800)
  })
  it('keeps holes, largest ring first', () => {
    const hole = [40, 20, 45, 20, 45, 25, 40, 25, 40, 20]
    const r = loops([hole, [0, 0, 100, 0], [100, 0, 100, 50], [100, 50, 0, 50], [0, 50, 0, 0]])
    expect(r).toHaveLength(2); expect(area(r[0])).toBeCloseTo(5000); expect(area(r[1])).toBeCloseTo(25)
  })
  it('gives no ring when a gap is too wide to be a drawing error', () => {
    expect(loops([[0, 0, 100, 0], [100, 0, 100, 50], [100, 50, 0, 50], [0, 50, 0, 30]])).toEqual([])
  })
})

describe('part boxes', () => {
  it('reads an axis-aligned box', () => {
    expect(boxOf([0, 0, 200, 0, 200, 100, 450, 'ic'])).toEqual({ cx: 100, cy: 50, w: 200, l: 100, a: 0, h: 450, cls: 'ic' })
  })
  it('reads a turned box', () => {
    const c = Math.cos(Math.PI / 6), s = Math.sin(Math.PI / 6)
    const b = boxOf([0, 0, 200 * c, 200 * s, 200 * c - 100 * s, 200 * s + 100 * c, 60, 'chip'])!
    expect(b.w).toBeCloseTo(200); expect(b.l).toBeCloseTo(100); expect(b.a).toBeCloseTo(Math.PI / 6)
    expect(b.cx).toBeCloseTo((200 * c - 100 * s) / 2); expect(b.cy).toBeCloseTo((200 * s + 100 * c) / 2)
  })
  it('has no box for a flat part or a missing body', () => {
    expect(boxOf([0, 0, 10, 0, 10, 10, 0, 'flat'])).toBeNull(); expect(boxOf(undefined)).toBeNull()
  })
})

describe('face textures', () => {
  it('maps a board point to where paint() draws it, v measured from the bottom', () => {
    const v = new Viewport(); v.W = 400; v.H = 200; v.fit([0, 0, 1000, 500], 1)
    expect(faceUV(v, 0, 0)).toEqual([0, 1]); expect(faceUV(v, 1000, 500)).toEqual([1, 0])
    v.setSide(1); v.fit([0, 0, 1000, 500], 1)
    expect(faceUV(v, 0, 0)).toEqual([1, 1])   // the bottom is drawn mirrored
  })
})

describe('layer stack-up', () => {
  it('lists the copper layers top to bottom, inner ones only when the board has copper on them', () => {
    expect(copperLayers(fixture)).toEqual([[0, true], [1, true]])
    // a four-layer board whose data has only one inner layer: the other is shown, marked as missing, never left out
    expect(copperLayers({ ...fixture, tracks: [[1, [], [], [10, 10, 20, 20, 5], []]] })).toEqual([[0, true], [2, true], [3, false], [1, true]])
    expect(copperLayers({ ...fixture, polys: [[3, 0, [0, 0, 1, 0, 1, 1]]] })).toEqual([[0, true], [2, false], [3, true], [1, true]])
  })
  it('spreads the sheets evenly about the middle, top first (up is negative)', () => {
    expect(stackZ(2, 0, 160)).toEqual([-80, 80])
    const z = stackZ(4, 1, 160)
    expect(z[0]).toBeLessThan(z[1]); expect(z[3] - z[2]).toBeCloseTo(z[1] - z[0]); expect(z[0] + z[3]).toBeCloseTo(0)
    expect(z[1] - z[0]).toBeGreaterThan(1000)
  })
})

describe('star arcs', () => {
  it('bow out from the face both parts are on: up from the top, down from the bottom', () => {
    expect(arcControl(0, 0, -100, 1000, 0, -100, 0, 0)[2]).toBeLessThan(-100)
    expect(arcControl(0, 0, 100, 1000, 0, 100, 1, 1)[2]).toBeGreaterThan(100)
  })
  it('between the two faces go straight through the board', () => {
    expect(arcControl(0, 0, -100, 1000, 0, 100, 0, 1)).toEqual([500, 0, 0])
  })
})

describe('3D models', () => {
  it('puts a top-side model on the top face (towards -z) with y and z flipped, a bottom one on the bottom face', () => {
    expect(modelPose(100, 200, 90, 0, 160)).toEqual({ x: 100, y: 200, z: -80, a: Math.PI / 2, sx: 1, sy: -1, sz: -1 })
    expect(modelPose(100, 200, 0, 1, 160)).toMatchObject({ z: 80, sx: -1, sy: -1, sz: 1 })   // turned over, not mirrored
  })
  it('reads a mesh group back from its base64 arrays', () => {
    const p = btoa(String.fromCharCode(...new Uint8Array(new Int16Array([1, -2, 300]).buffer))), i = btoa(String.fromCharCode(...new Uint8Array(new Uint16Array([0, 0, 0]).buffer)))
    const m = meshArrays({ p, i })
    expect([...m.pos]).toEqual([1, -2, 300]); expect([...m.idx]).toEqual([0, 0, 0])
  })
})

describe('arcEnd: where a connection arc starts and ends in 3D', () => {
  const pad = (n: string, x: number, y: number, net: number) => ({ n, x, y, net })
  const U = { side: 1 as const, th: false, pads: [pad('1', 0, 0, 5), pad('2', 100, 0, 7), pad('3', 900, 0, 7)] }
  it('with the parts shown, an end sits on top of its part', () => {
    expect(arcEnd(U, 1, 60, true, 40, [500, 0], null, null)).toEqual([500, 0, 70])
  })
  it('with the parts hidden, an end comes down to the board face (bottom face: negative z)', () => {
    expect(arcEnd(U, 1, 60, false, 40, [500, 0], null, null)[2]).toBe(30)
    expect(arcEnd({ ...U, side: 0 }, 0, 60, false, 40, [500, 0], null, null)[2]).toBe(-30)
  })
  it('with the parts hidden, the far end goes to its nearest pad on a shared net, not the middle of the part', () => {
    expect(arcEnd(U, 1, 60, false, 40, [500, 0], [7], [1000, 0])).toEqual([900, 0, 30])
    expect(arcEnd(U, 1, 60, false, 40, [500, 0], [7], [0, 0])).toEqual([100, 0, 30])
  })
  it('a through-hole part seen from its other side ends on the face, parts shown or not', () => {
    expect(arcEnd({ ...U, th: true, side: 1 }, 0, 60, true, 40, [500, 0], null, null)[2]).toBe(-30)
  })
})
