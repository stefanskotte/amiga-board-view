/** Flight over the board, the Easter egg in the 3D view: steering, crashing and where the ship is parked.
 *  Board units (0.01 mm), board axes (y down); h is the height above the top face; yaw 0 points along +x. */

/** The ship's size for crashing: about 1.2 mm round its middle. */
export const R = 120
const CRUISE = 2000, FAST = 5000, SLOW = 600, TURN = 1.8, PITCH = 0.55, BANK = 0.45   // per second; radians
export interface Ship { x: number; y: number; h: number; yaw: number; pitch: number; v: number; bank: number }   // bank: the roll into a turn
export interface Keys { turn: number; climb: number; fast: boolean; brake: boolean }
/** A part's body seen as a box: centre, width along its angle a, length across, top height. */
export interface Block { ref: string; val: string; cx: number; cy: number; w: number; l: number; a: number; h: number }

export const start = (x: number, y: number, yaw: number): Ship => ({ x, y, h: 400, yaw, pitch: 0, v: CRUISE, bank: 0 })

/** One step of dt seconds: turn, ease the nose and the speed towards what the keys ask, move. */
export function step(s: Ship, k: Keys, dt: number): Ship {
  const ease = 1 - Math.exp(-4 * dt)
  const pitch = s.pitch + (k.climb * PITCH - s.pitch) * ease
  const v = s.v + ((k.fast ? FAST : k.brake ? SLOW : CRUISE) - s.v) * ease
  const yaw = s.yaw + k.turn * TURN * dt, bank = (s.bank ?? 0) + (k.turn * BANK - (s.bank ?? 0)) * ease
  const along = v * Math.cos(pitch) * dt
  return { x: s.x + Math.cos(yaw) * along, y: s.y + Math.sin(yaw) * along, h: s.h + v * Math.sin(pitch) * dt, yaw, pitch, v, bank }
}

/** Inside the board's outline (even-odd over its rings, so a notch or a cut-out counts as outside). */
export function inside(x: number, y: number, rings: number[][]): boolean {
  let n = false
  for (const r of rings) for (let i = 0, j = r.length - 2; i < r.length; j = i, i += 2) {
    const [xi, yi, xj, yj] = [r[i], r[i + 1], r[j], r[j + 1]]
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) n = !n
  }
  return n
}

/** What the ship hit: a part, 'board' (too low), 'edge' (off the board) or null. */
export function crash(s: Ship, blocks: Block[], rings: number[][]): Block | 'board' | 'edge' | null {
  if (!inside(s.x, s.y, rings)) return 'edge'
  if (s.h < R) return 'board'
  for (const b of blocks) {
    if (s.h - R >= b.h) continue
    const dx = s.x - b.cx, dy = s.y - b.cy, c = Math.cos(b.a), sn = Math.sin(b.a)
    if (Math.abs(dx * c + dy * sn) <= b.w / 2 + R && Math.abs(-dx * sn + dy * c) <= b.l / 2 + R) return b
  }
  return null
}

/** Where the ship waits: of four spots 6 mm in from the corners of the board's box, inside the outline, the one
 *  farthest from any part, facing the middle of the board. */
export function park(blocks: Block[], rings: number[][]): Ship {
  const xs = rings.flatMap(r => r.filter((_, i) => i % 2 === 0)), ys = rings.flatMap(r => r.filter((_, i) => i % 2 === 1))
  const [x0, x1, y0, y1] = [Math.min(...xs) + 600, Math.max(...xs) - 600, Math.min(...ys) + 600, Math.max(...ys) - 600]
  const room = (x: number, y: number) => Math.min(1e9, ...blocks.map(b => Math.hypot(x - b.cx, y - b.cy) - Math.max(b.w, b.l) / 2))
  const spots = [[x0, y0], [x1, y0], [x0, y1], [x1, y1]].filter(([x, y]) => inside(x, y, rings))
  const [x, y] = spots.length ? spots.reduce((a, b) => room(b[0], b[1]) > room(a[0], a[1]) ? b : a) : [(x0 + x1) / 2, (y0 + y1) / 2]
  // facing the middle when that is clear; else the nearest turn from it that flies 2 s straight, or the longest run
  const mid = Math.atan2((y0 + y1) / 2 - y, (x0 + x1) / 2 - x)
  let best = start(x, y, mid), most = -1
  for (let i = 0; i <= 12; i++) for (const sgn of i ? [1, -1] : [1]) {
    const c = start(x, y, mid + sgn * i * Math.PI / 12), t = clearFor(c, blocks, rings, 2)
    if (t >= 2) return c
    if (t > most) { most = t; best = c }
  }
  return best
}

/** How long, up to secs, a ship flies on with no keys pressed before it hits something. */
export function clearFor(s: Ship, blocks: Block[], rings: number[][], secs: number): number {
  const keys: Keys = { turn: 0, climb: 0, fast: false, brake: false }, dt = 1 / 30
  for (let t = 0; t < secs; t += dt) { s = step(s, keys, dt); if (crash(s, blocks, rings)) return t }
  return secs
}

/** A 3D model's box (mesh bb: x0 y0 z0 x1 y1 z1, model y up) placed at x, y turned by deg, as the viewer draws it. */
export function modelBlock(ref: string, val: string, x: number, y: number, deg: number, bb: number[]): Block {
  const a = deg * Math.PI / 180, mx = (bb[0] + bb[3]) / 2, my = -(bb[1] + bb[4]) / 2
  return { ref, val, cx: x + mx * Math.cos(a) - my * Math.sin(a), cy: y + mx * Math.sin(a) + my * Math.cos(a), w: bb[3] - bb[0], l: bb[4] - bb[1], a, h: bb[5] }
}
