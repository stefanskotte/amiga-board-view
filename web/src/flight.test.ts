import { describe, expect, it } from 'vitest'
import { crash, modelBlock, park, step, start, R, type Block } from './flight'

const ring = [[0, 0, 30000, 0, 30000, 20000, 0, 20000, 0, 0]]
const chip: Block = { ref: 'U1', val: 'FAT GARY', cx: 10000, cy: 10000, w: 3000, l: 3000, a: 0, h: 440 }

describe('flight', () => {
  it('flies straight ahead along its heading and turns with the keys', () => {
    let s = { ...start(1000, 10000, 0), v: 2000 }
    s = step(s, { turn: 0, climb: 0, fast: false, brake: false }, 0.5)
    expect(s.x).toBeGreaterThan(1900); expect(Math.abs(s.y - 10000)).toBeLessThan(1)
    const t = step(s, { turn: 1, climb: 0, fast: false, brake: false }, 0.5)
    expect(t.yaw).toBeGreaterThan(0)
  })
  it('climbs and dives, and Shift is faster than Space', () => {
    const s = start(1000, 10000, 0)
    expect(step(s, { turn: 0, climb: 1, fast: false, brake: false }, 0.5).h).toBeGreaterThan(s.h)
    expect(step(s, { turn: 0, climb: -1, fast: false, brake: false }, 0.5).h).toBeLessThan(s.h)
    const f = step(s, { turn: 0, climb: 0, fast: true, brake: false }, 1), b = step(s, { turn: 0, climb: 0, fast: false, brake: true }, 1)
    expect(f.v).toBeGreaterThan(b.v)
  })
  it('crashes into a part only below its top, and names it', () => {
    const into = { ...start(10000 - 1500 - R / 2, 10000, 0), h: 300 }
    expect(crash(into, [chip], ring)).toBe(chip)
    expect(crash({ ...into, h: 440 + R + 10 }, [chip], ring)).toBeNull()   // over it: fine
    expect(crash({ ...into, x: 5000 }, [chip], ring)).toBeNull()
  })
  it('a turned part is hit along its own sides', () => {
    const long: Block = { ...chip, w: 8000, l: 1000, a: Math.PI / 2 }   // runs along y
    expect(crash({ ...start(10000, 13500, 0), h: 300 }, [long], ring)).toBe(long)
    expect(crash({ ...start(13500, 10000, 0), h: 300 }, [long], ring)).toBeNull()
  })
  it('crashes into the board and off its edge, including a notch in the outline', () => {
    expect(crash({ ...start(5000, 5000, 0), h: R / 2 }, [], ring)).toBe('board')
    expect(crash({ ...start(-100, 5000, 0), h: 500 }, [], ring)).toBe('edge')
    const ell = [[0, 0, 30000, 0, 30000, 10000, 15000, 10000, 15000, 20000, 0, 20000, 0, 0]]
    expect(crash({ ...start(25000, 15000, 0), h: 500 }, [], ell)).toBe('edge')
    expect(crash({ ...start(5000, 15000, 0), h: 500 }, [], ell)).toBeNull()
  })
  it('parks in the corner farthest from any part, inside the board, facing in', () => {
    const p = park([chip, { ...chip, cx: 2000, cy: 2000 }, { ...chip, cx: 28000, cy: 2000 }, { ...chip, cx: 2000, cy: 18000 }], ring)
    expect(p.x).toBeGreaterThan(25000); expect(p.y).toBeGreaterThan(15000)
    expect(crash(p, [], ring)).toBeNull()
    expect(Math.cos(p.yaw) * (15000 - p.x) + Math.sin(p.yaw) * (10000 - p.y)).toBeGreaterThan(0)
  })
  it('never faces a block it would hit at once: with a tall part on the way in, it turns to a clear line', () => {
    const others = [chip, { ...chip, cx: 2000, cy: 2000 }, { ...chip, cx: 28000, cy: 2000 }, { ...chip, cx: 2000, cy: 18000 }]
    const wall: Block = { ref: 'C1', val: '1000uF', cx: 26890, cy: 17760, w: 2000, l: 2000, a: 0, h: 2000 }
    const flies = (p: ReturnType<typeof park>, blocks: Block[]) => {
      let s = p; for (let i = 0; i < 120; i++) { s = step(s, { turn: 0, climb: 0, fast: false, brake: false }, 1 / 60); if (crash(s, blocks, ring)) return false }
      return true
    }
    const straight = park(others, ring)
    expect(flies(straight, [...others, wall])).toBe(false)   // facing the middle would hit the wall
    const p = park([...others, wall], ring)
    expect(p.x).toBeGreaterThan(25000); expect(p.y).toBeGreaterThan(15000)
    expect(flies(p, [...others, wall])).toBe(true)
  })
})

describe('a 3D model as a block', () => {
  it('turns the model box (y up) onto the board (y down) by its angle', () => {
    // a connector 50 x 18 mm, its pins at the origin, its face 15 mm in front (towards model -y)
    const b = modelBlock('CN7', 'Parallel', 10000, 5000, 180, [-2500, -1500, -250, 2500, 300, 1270])
    expect(b).toMatchObject({ w: 5000, l: 1800, h: 1270 })
    expect(b.cx).toBeCloseTo(10000); expect(b.cy).toBeCloseTo(5000 - 600)   // turned round: the face towards board -y (the top edge)
  })
})

describe('banking', () => {
  const keys = (turn: number) => ({ turn, climb: 0, fast: false, brake: false })
  it('leans into a turn, a little, and levels out when the turn stops', () => {
    let s = start(1000, 10000, 0)
    expect(s.bank).toBe(0)
    for (let i = 0; i < 60; i++) s = step(s, keys(1), 1 / 60)
    expect(s.bank).toBeGreaterThan(0.3); expect(s.bank).toBeLessThan(0.6)
    let l = start(1000, 10000, 0)
    for (let i = 0; i < 60; i++) l = step(l, keys(-1), 1 / 60)
    expect(l.bank).toBeCloseTo(-s.bank, 6)
    for (let i = 0; i < 120; i++) s = step(s, keys(0), 1 / 60)
    expect(Math.abs(s.bank)).toBeLessThan(0.01)
  })
})
