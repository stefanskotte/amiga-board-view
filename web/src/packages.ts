import type { Box3 } from './board3d'

/** A piece of a part in 3D, in board units (0.01 mm), heights measured up from the board surface.
 *  box: w along angle a, l across it. cyl: standing cylinder of diameter w. rod: lying cylinder along a, length w,
 *  diameter l. half: standing half-cylinder of diameter w, round side towards a + 90 degrees, flat on its centre line.
 *  base: a square of side w with its two corners towards a cut off. slice: the part of a standing cylinder of diameter w
 *  that lies more than a quarter of w from the middle, on the side away from a.
 *  role: body (the part's own colour), metal (leads, pins, shells), mark (the pin 1 dot). c: a body colour of its own.
 *  pick: a metal piece big enough to click for its part (a D-sub's face); other metal lets a click through to the pad. */
export interface Prim { s: 'box' | 'cyl' | 'rod' | 'half' | 'base' | 'slice'; role: 'body' | 'metal' | 'mark'; x: number; y: number; z0: number; z1: number; w: number; l: number; a: number; c?: number; pick?: boolean }
interface PadIn { n: string; x: number; y: number; w: number; h: number; a: number; L?: number; round?: boolean; net?: number }
/** A pad in the part's own frame: u along the frame, v across it; su and sv its size along u and v. */
interface Loc { n: string; u: number; v: number; su: number; sv: number }

const E = 8                         // board units a pad may sit off a line
const DARK = 0x1e2024               // black plastic: headers, connector housings
const EMI = 0xc29a5b                // the dipped body of a three-terminal EMI filter
const CAN = 0xb9bdc5                // an oscillator's metal can, a trimmer's rotor
const ALU = 0xd3d6da                // an electrolytic's bare aluminium can
const STRIPE = 0xc9d3e6             // the minus stripe on a sleeved can
const ALUMINA = 0xe9e6dc            // a chip resistor's white ceramic
const GLASS = 0x17181b              // and the black glass over its resistive film
const CERAMIC = 0xb99468            // a multilayer ceramic capacitor
const TANTALUM = 0xd9a441           // a moulded tantalum capacitor
const BAR = 0x5b3a1a                // and the bar at its plus end
const FERRITE = 0x3d4046            // a ferrite bead
const TRIM = 0x3f7f5a               // a trimmer capacitor's plastic body
const EPOXY = 0x17181b              // a DIP's black moulding
const NOTCH = 0x0a0a0b              // and the pin 1 notch in its end
const SOCKET = 0x2e2a27             // a DIP socket's frame
const AXCER = 0xd9a64e              // an axial ceramic capacitor's dipped bead (tan to yellow on the boards' photos)
const SOCKET_H = 300                // a DIP socket's frame, 3 mm high

/** A frame turned by `a` about (cx, cy): pads into it, primitives out of it. */
class Frame {
  constructor(readonly cx: number, readonly cy: number, readonly a: number, readonly out: Prim[] = []) {}
  loc(p: PadIn): Loc {
    const c = Math.cos(this.a), s = Math.sin(this.a), dx = p.x - this.cx, dy = p.y - this.cy, d = p.a - this.a
    const cd = Math.abs(Math.cos(d)), sd = Math.abs(Math.sin(d))
    return { n: p.n, u: dx * c + dy * s, v: -dx * s + dy * c, su: p.w * cd + p.h * sd, sv: p.w * sd + p.h * cd }
  }
  /** The same frame turned a quarter: u becomes v, v becomes -u. */
  quarter(L: Loc[]): [Frame, Loc[]] { return [new Frame(this.cx, this.cy, this.a + Math.PI / 2), L.map(p => ({ n: p.n, u: p.v, v: -p.u, su: p.sv, sv: p.su }))] }
  put(s: Prim['s'], role: Prim['role'], u: number, v: number, z0: number, z1: number, w: number, l: number, turn = 0, c?: number, pick = false) {
    const k = Math.cos(this.a), n = Math.sin(this.a)
    this.out.push({ s, role, x: this.cx + u * k - v * n, y: this.cy + u * n + v * k, z0, z1, w, l, a: this.a + turn, ...(c != null ? { c } : {}), ...(pick ? { pick } : {}) })
  }
}

/** Groups of values lying within E of each other: [centre, members]. */
function groups(vals: number[]): number[][] {
  const out: number[][] = []
  for (const v of [...vals].sort((a, b) => a - b)) { const g = out[out.length - 1]; if (g && v - g[g.length - 1] <= E) g.push(v); else out.push([v]) }
  return out
}
const mean = (a: number[]) => a.reduce((s, x) => s + x, 0) / a.length
const ext = (a: number[]) => [Math.min(...a), Math.max(...a)]

/** Pads in rows along u (1 or 2 rows, as many as `want`), turning the frame a quarter when they run along v. */
function rowsAlongU(f: Frame, L: Loc[], want: number): [Frame, Loc[], number[]] | null {
  for (const [g, P] of [[f, L], f.quarter(L)] as [Frame, Loc[]][]) {
    const vs = groups(P.map(p => p.v))
    if (vs.length === want && vs.every(r => r.length === vs[0].length)) return [g, P, vs.map(mean)]
  }
  return null
}

/** The shape of a part of this kind, built from its own pads and box; null when the pads do not fit the kind. */
export function shapeOf(kind: string, pads: PadIn[], b: Box3, o: { pin1?: boolean } = {}): Prim[] | null {
  // fiducials, small round dots on no signal beside bigger pads, are not part of the package (as packages.py)
  const big = pads.filter(p => p.L === 2 || Math.max(p.w, p.h) > 100 || p.round === false || (p.net ?? -1) >= 0)
  if (big.length && pads.length - big.length <= 4 && big.every(p => Math.max(p.w, p.h) >= 140)) pads = big
  if (!pads.length) return null
  const f0 = new Frame(b.cx, b.cy, b.a), L0 = pads.map(p => f0.loc(p)), H = b.h
  // pad '1' is pin 1 only where the board numbers its pins; on a board numbered in file order a dot would be a guess
  const mark = o.pin1 === false ? () => {} : dot
  switch (kind) {
    case 'dip': case 'so': {
      const r = rowsAlongU(f0, L0, 2); if (!r) return null
      const [f, L, [v0, v1]] = r, span = v1 - v0, [u0, u1] = ext(L.map(p => p.u)), per = L.length / 2
      const pitch = per > 1 ? (u1 - u0) / (per - 1) : 254, mu = (u0 + u1) / 2, mv = (v0 + v1) / 2
      if (kind === 'dip') {
        const d = dipBody(per, span, pitch), sock = b.cls === 'socket'
        const z0 = sock ? SOCKET_H : 0, bot = z0 + d.standoff, top = bot + d.thick, len = d.len, across = d.wid
        if (sock) {   // the socket's frame under the chip, a little longer and wider than the rows; its own pins are hidden
          f.put('box', 'body', mu, mv, 0, SOCKET_H, Math.max(u1 - u0 + 254, len + 60), span + 180, 0, SOCKET)
        }
        f.put('box', 'body', mu, mv, bot, top, len, across, 0, EPOXY)
        // the pin 1 notch: a dark half round in the end of the top, on the end pin 1 is at
        const p1 = L.find(q => q.n === '1')
        if (p1 && o.pin1 !== false) {
          const e = Math.sign(p1.u - mu) || -1
          f.put('half', 'body', mu + e * (len / 2 - 1), mv, top - 1, top + 2, 150, 150, e > 0 ? Math.PI / 2 : -Math.PI / 2, NOTCH)
        }
        for (const p of L) {   // each lead: a shoulder out of the body's side and its leg down into the hole (two pieces: there are thousands)
          const s = Math.sign(p.v - mv), edge = mv + s * across / 2, zs = bot + 90
          f.put('box', 'metal', p.u, (edge + p.v + s * 12) / 2, zs, zs + 25, 150, Math.abs(p.v + s * 12 - edge))
          f.put('box', 'metal', p.u, p.v, z0, zs + 25, 60, 25)
        }
        mark(f, L, mu, mv, top, 1.2 * 127 + 60, (span - across) / 2 + 150)
        return f.out
      }
      const sv = Math.max(...L.map(p => p.sv)), across = Math.max(span - sv - 20, span * 0.45), top = Math.max(60, Math.min(H, 300))
      f.put('box', 'body', mu, mv, 10, top, u1 - u0 + pitch * 0.8, across)
      gull(f, L.map(p => ({ ...p, out: Math.sign(p.v - mv) })), mv, across, Math.min(pitch * 0.4, 50), top, 'v')
      mark(f, L, mu, mv, top, pitch * 0.6, (span - across) / 2 + 80)
      return f.out
    }
    case 'plcc': case 'qfp': {
      const [u0, u1] = ext(L0.map(p => p.u)), [v0, v1] = ext(L0.map(p => p.v)), mu = (u0 + u1) / 2, mv = (v0 + v1) / 2
      const side = (p: Loc) => Math.abs(p.v - v0) <= E ? 0 : Math.abs(p.v - v1) <= E ? 1 : Math.abs(p.u - u0) <= E ? 2 : Math.abs(p.u - u1) <= E ? 3 : -1
      if (L0.some(p => side(p) < 0) || u1 - u0 < 300 || v1 - v0 < 300) return null
      const f = f0
      if (kind === 'plcc') {
        const top = Math.max(250, Math.min(H, 600)), bw = u1 - u0 - 40, bl = v1 - v0 - 40   // the body's edge just inside the pad centres, as on the part, so the pads stay clickable
        f.put('box', 'body', mu, mv, 60, top, bw, bl)
        for (const p of L0) {   // a J-lead curling under the body's edge
          const s = side(p)
          if (s < 2) f.put('box', 'metal', p.u, (s ? v1 : v0) + (s ? 1 : -1) * 5, 0, top * 0.55, 45, 40)
          else f.put('box', 'metal', (s === 3 ? u1 : u0) + (s === 3 ? 1 : -1) * 5, p.v, 0, top * 0.55, 40, 45)
        }
        mark(f, L0, mu, mv, top, 0, 250)
        return f.out
      }
      const len = Math.max(...L0.map(p => Math.max(p.su, p.sv))), top = Math.max(100, Math.min(H, 400))
      const bw = u1 - u0 - len - 100, bl = v1 - v0 - len - 100
      if (bw < 200 || bl < 200) return null
      f.put('box', 'body', mu, mv, 10, top, bw, bl)
      gull(f, L0.filter(p => side(p) < 2).map(p => ({ ...p, out: side(p) ? 1 : -1 })), mv, bl, 30, top, 'v')
      gull(f, L0.filter(p => side(p) >= 2).map(p => ({ ...p, out: side(p) === 3 ? 1 : -1 })), mu, bw, 30, top, 'u')
      mark(f, L0, mu, mv, top, 0, 200)
      return f.out
    }
    case 'sot23': {
      if (L0.length !== 3) return null
      for (const [f, L] of [[f0, L0], f0.quarter(L0)] as [Frame, Loc[]][]) {
        const g = groups(L.map(p => p.v)); if (g.length !== 2) continue
        const pair = g.find(x => x.length === 2), one = g.find(x => x.length === 1); if (!pair || !one) continue
        const vp = mean(pair), vs = one[0], P = L.filter(p => Math.abs(p.v - vp) <= E), [u0, u1] = ext(P.map(p => p.u))
        const across = Math.abs(vs - vp) * 0.6, mv = (vp + vs) / 2, top = Math.max(60, Math.min(H, 110))
        f.put('box', 'body', (u0 + u1) / 2, mv, 10, top, u1 - u0 + 100, across)
        gull(f, L.map(p => ({ ...p, out: Math.sign(p.v - mv) })), mv, across, 40, top, 'v')
        return f.out
      }
      return null
    }
    case 'radial': {
      const d = Math.min(b.w, b.l); if (!(d > 100)) return null
      f0.put('cyl', 'body', 0, 0, 0, H, d, d)
      f0.put('cyl', 'metal', 0, 0, H, H + 4, d * 0.82, d * 0.82)   // the aluminium top
      if (b.out) new Frame(b.cx, b.cy, Math.atan2(b.out[1], b.out[0]), f0.out).put('slice', 'body', 0, 0, H * 0.04, H * 0.98, d * 1.03, d, 0, STRIPE)   // the stripe down the minus side
      return f0.out
    }
    case 'can': {   // a surface mount electrolytic: a black square base, the bare can on it, and black on top at the minus end
      if (pads.length !== 2) return null
      const [p, q] = pads, side = Math.min(b.w, b.l), d = side - 30, f = new Frame(b.cx, b.cy, b.out ? Math.atan2(b.out[1], b.out[0]) : Math.atan2(q.y - p.y, q.x - p.x))
      if (!(d > 200)) return null
      for (const l of pads.map(x => f.loc(x))) {   // the leads run out from under the base over the pads
        const e = Math.min(Math.abs(l.u) + l.su / 2 - 15, side / 2 + 70), i = side * 0.2, g = Math.sign(l.u)
        f.put('box', 'metal', g * (i + e) / 2, 0, 0, 22, e - i, Math.min(l.sv * 0.8, side * 0.2))
      }
      f.put(b.out ? 'base' : 'box', 'body', 0, 0, 12, 100, side, side, 0, DARK)
      f.put('cyl', 'body', 0, 0, 100, 135, d * 0.93, d, 0, ALU)   // the rolled groove above the base
      f.put('cyl', 'body', 0, 0, 135, H, d, d, 0, ALU)
      if (b.out) f.put('slice', 'body', 0, 0, H, H + 3, d * 0.98, d, 0, DARK)
      return f.out
    }
    case 'tantalum': {   // a moulded block with a lead folded under each end, and a bar on top at plus (b.out) where the nets tell
      if (pads.length !== 2) return null
      const f = new Frame(b.cx, b.cy, b.out ? Math.atan2(b.out[1], b.out[0]) : b.a), len = Math.max(b.w, b.l), wid = Math.min(b.w, b.l)
      f.put('box', 'body', 0, 0, 15, H, len - 20, wid, 0, TANTALUM)
      for (const s of [-1, 1]) f.put('box', 'metal', s * (len / 2 - 60), 0, 0, H * 0.5, 120, wid * 0.55)
      if (b.out) f.put('box', 'body', len / 2 - 85, 0, H, H + 3, 80, wid - 20, 0, BAR)
      return f.out
    }
    case 'res': case 'ceramic': case 'bead': {   // a chip of a known case (packages.py chip): the body is its true size, on its two pads
      if (pads.length !== 2) return null
      const f = new Frame(b.cx, b.cy, b.a), len = b.w, wid = b.l, cap = Math.min(len * 0.2, 60), mid = len - 2 * cap
      if (kind === 'res') {   // white ceramic, black glass on top between the ends, which wrap round it only a little way
        f.put('box', 'body', 0, 0, 2, H - 6, len - 4, wid - 2, 0, ALUMINA)
        f.put('box', 'body', 0, 0, H - 6, H, mid, wid - 14, 0, GLASS)
      } else f.put('box', 'body', 0, 0, 2, H - 3, len - 4, wid - 6, 0, kind === 'bead' ? FERRITE : CERAMIC)
      for (const s of [-1, 1]) {
        const end = s * (len / 2 - cap / 2)
        if (kind === 'res') {   // plated over the top and the end face; from the side the ceramic shows
          f.put('box', 'metal', end, 0, H - 6, H - 2, cap, wid)
          f.put('box', 'metal', s * (len / 2 - 3), 0, 0, H - 4, 6, wid)
        } else f.put('box', 'metal', end, 0, 0, H, cap, wid)
      }
      return f.out
    }
    case 'axial': case 'axcap': case 'chip': {
      // a filter place with a second pad 1 (packages.py four_pad): the two-lead part lies on the two pads furthest apart
      const four = kind === 'axial' && pads.length === 4
      if (four) pads = farthest(pads)
      else if (L0.length !== 2) return null
      const ang = Math.atan2(pads[1].y - pads[0].y, pads[1].x - pads[0].x), f = new Frame((pads[0].x + pads[1].x) / 2, (pads[0].y + pads[1].y) / 2, ang)
      const L = pads.map(p => f.loc(p)), dist = Math.abs(L[1].u - L[0].u)
      if (kind === 'chip') {
        const cased = Math.max(b.w, b.l) < dist - 10   // its case is known, what it is is not
        const len = cased ? Math.max(b.w, b.l) : dist + Math.min(L[0].su, 100) * 0.3, wid = cased ? Math.min(b.w, b.l) : Math.min(Math.min(L[0].sv, L[1].sv) * 0.9, len * 0.8), cap = Math.max(25, len * 0.18), top = Math.max(40, Math.min(H, 120))
        f.put('box', 'body', 0, 0, 0, top, len - 2 * cap, wid)
        for (const s of [-1, 1]) f.put('box', 'metal', s * (len - cap) / 2, 0, 0, top + 2, cap, wid + 4)
        return f.out
      }
      if (kind === 'axcap') {   // an axial ceramic capacitor (packages.py axial_ceramic): its body box is its true size
        const len = Math.max(b.w, b.l), dia = Math.min(b.w, b.l), zc = Math.max(20, H - dia) + dia / 2
        if (!(len > 100 && len < dist - 100)) return null
        f.put('rod', 'body', 0, 0, zc - dia / 2, zc + dia / 2, len, dia, 0, AXCER)
        for (const p of L) {
          const s = Math.sign(p.u)
          f.put('box', 'metal', p.u, 0, 0, zc + 20, 45, 45)
          f.put('box', 'metal', (p.u + s * len / 2) / 2, 0, zc - 22, zc + 22, Math.abs(p.u) - len / 2, 45)
        }
        return f.out
      }
      // a box no wider than the pads is the pads' own extent (no silkscreen outline): the usual size then, not the pads'
      const long = Math.max(b.w, b.l), short = Math.min(b.w, b.l), bare = four || short <= Math.max(...L.map(p => p.sv)) + 10
      const len = Math.min(long > 100 && !bare ? long - 24 : dist * 0.6, dist - 150), dia = short > 80 && short < len && !bare ? short - 24 : 250
      if (len < 100) return null
      const zc = 20 + dia / 2
      f.put('rod', 'body', 0, 0, zc - dia / 2, zc + dia / 2, len, dia)
      for (const p of L) {
        const s = Math.sign(p.u)
        f.put('box', 'metal', p.u, 0, 0, zc + 25, 50, 50)
        f.put('box', 'metal', (p.u + s * len / 2) / 2, 0, zc - 25, zc + 25, Math.abs(p.u) - len / 2, 50)
      }
      return f.out
    }
    case 'to92': {
      if (L0.length !== 3) return null
      // the outer two pins are the two furthest apart, whatever order the file lists them in
      const pr = [[0, 1], [0, 2], [1, 2]].map(([i, j]) => [i, j, Math.hypot(pads[i].x - pads[j].x, pads[i].y - pads[j].y)]).sort((x, y) => y[2] - x[2])[0]
      const A = pads[pr[0]], Z = pads[pr[1]], ang = Math.atan2(Z.y - A.y, Z.x - A.x), f = new Frame((A.x + Z.x) / 2, (A.y + Z.y) / 2, ang)
      const bc = f.loc({ n: '', x: b.cx, y: b.cy, w: 0, h: 0, a: ang })   // the silkscreen bulges on the round side
      if (Math.abs(bc.v) < 20) return null
      const s = Math.sign(bc.v), z0 = 300, z1 = Math.max(z0 + 300, Math.min(H, 780))
      f.put('half', 'body', 0, 0, z0, z1, 480, 480, s > 0 ? 0 : Math.PI)
      f.put('box', 'body', 0, -s * 70, z0, z1, 480, 140)
      for (const p of pads.map(q => f.loc(q))) f.put('box', 'metal', p.u, 0, 0, z0, 45, 45)
      return f.out
    }
    case 'dsub': {
      const cu = mean(L0.map(p => p.u)), cv = mean(L0.map(p => p.v)), hw = b.w / 2, hl = b.l / 2
      // the mating face is the box side farthest from the pins: turn the frame so that it lies at +v
      const far = [(hl - cv) / hl, (hw - cu) / hw, (hl + cv) / hl, (hw + cu) / hw], k = far.indexOf(Math.max(...far))   // relative to the box's size, so a long box's ends do not win
      let f = f0, L = L0, W = b.w, D = b.l
      for (let i = 0; i < (4 - k) % 4; i++) { [f, L] = f.quarter(L); [W, D] = [D, W] }
      const [u0, u1] = ext(L.map(p => p.u)), mu = (u0 + u1) / 2, top = Math.max(600, Math.min(H, 1250)), vmax = D / 2
      const shell = Math.min(600, D * 0.4), flange = vmax - shell
      f.put('box', 'body', mu, (-D / 2 + flange) / 2, 0, top * 0.85, Math.min(W, u1 - u0 + 800), flange + D / 2, 0, DARK)
      f.put('box', 'metal', 0, flange, 0, top, W, 80, 0, undefined, true)
      f.put('box', 'metal', mu, flange + shell / 2, top / 2 - 330, top / 2 + 330, u1 - u0 + 500, shell, 0, undefined, true)
      return f.out
    }
    case 'sip': {   // a resistor network standing on one row of pins
      const r = rowsAlongU(f0, L0, 1); if (!r) return null
      const [f, L] = r, [u0, u1] = ext(L.map(p => p.u)), v = L[0].v
      f.put('box', 'body', (u0 + u1) / 2, v, 0, 500, u1 - u0 + 200, 250, 0, DARK)
      return f.out
    }
    case 'emi': {   // a three-terminal EMI filter: a flat dipped block standing on its row of three leads
      // in a four-pad place the filter takes the three pads 2.54 mm apart; the far pad 1 stays bare
      const P3 = L0.length === 4 ? L0.filter(p => L0.some(q => q !== p && Math.hypot(q.u - p.u, q.v - p.v) <= 300)) : L0
      if (P3.length !== 3) return null
      const r = rowsAlongU(f0, P3, 1); if (!r) return null
      const [f, L] = r, [u0, u1] = ext(L.map(p => p.u)), v = L[0].v, z0 = 100, top = Math.max(400, Math.min(H, 900))
      f.put('box', 'body', (u0 + u1) / 2, v, z0, top, u1 - u0 + 220, 280, 0, EMI)
      for (const p of L) f.put('box', 'metal', p.u, v, 0, z0 + 20, 50, 50)
      return f.out
    }
    case 'osc': {   // a crystal oscillator in a metal can, on the four corner pins of a DIP-14 or DIP-8
      if (L0.length !== 4) return null
      const r = rowsAlongU(f0, L0, 2); if (!r) return null
      const [f, L, [v0, v1]] = r, [u0, u1] = ext(L.map(p => p.u)), top = Math.max(450, Math.min(H, 650))
      f.put('box', 'body', (u0 + u1) / 2, (v0 + v1) / 2, 30, top, u1 - u0 + 520, v1 - v0 + 520, 0, CAN)
      mark(f, L, (u0 + u1) / 2, (v0 + v1) / 2, top, 150, 150)
      return f.out
    }
    case 'trimmer': {   // a trimmer capacitor: a short round body with a metal rotor and its slot on top
      if (L0.length !== 2) return null
      const ang = Math.atan2(pads[1].y - pads[0].y, pads[1].x - pads[0].x), f = new Frame((pads[0].x + pads[1].x) / 2, (pads[0].y + pads[1].y) / 2, ang)
      const dist = Math.hypot(pads[1].x - pads[0].x, pads[1].y - pads[0].y), d = Math.max(400, Math.min(dist * 1.25, 800)), top = Math.max(300, Math.min(H, 450))
      f.put('cyl', 'body', 0, 0, 0, top, d, d, 0, TRIM)
      f.put('cyl', 'body', 0, 0, top, top + 30, d * 0.6, d * 0.6, 0, CAN)
      f.put('box', 'body', 0, 0, top + 30, top + 45, d * 0.5, 40, Math.PI / 4, DARK)
      return f.out
    }
    case 'rca': {   // an RCA jack lying on the board, its opening towards the third pin (packages.py rca: the board edge agrees)
      if (pads.length !== 3) return null
      for (let i = 0; i < 3; i++) {
        const [A, Z] = pads.filter((_, j) => j !== i), C = pads[i], d = Math.hypot(Z.x - A.x, Z.y - A.y)
        if (d < 700 || d > 800) continue
        const f = new Frame((A.x + Z.x) / 2, (A.y + Z.y) / 2, Math.atan2(Z.y - A.y, Z.x - A.x)), c = f.loc(C)
        if (Math.abs(c.u) > 30 || Math.abs(c.v) < 300 || Math.abs(c.v) > 550) continue
        const s = Math.sign(c.v), off = Math.abs(c.v), top = Math.max(900, Math.min(H, 1300)), zc = 650, front = off + 250
        f.put('box', 'body', 0, s * (front - 200) / 2, 0, top, d + 300, front + 200, 0, DARK)                   // the housing over the pins
        f.put('rod', 'metal', 0, s * (front + 400), zc - 400, zc + 400, 800, 800, Math.PI / 2, undefined, true)              // the sleeve, out towards the edge
        f.put('rod', 'body', 0, s * (front + 405), zc - 175, zc + 175, 800, 350, Math.PI / 2, DARK)           // its insulator, seen from the end
        f.put('rod', 'metal', 0, s * (front + 415), zc - 60, zc + 60, 800, 120, Math.PI / 2)                  // the centre pin
        return f.out
      }
      return null
    }
    case 'pcmcia': {   // a PCMCIA card slot: the header over its pins and two card guides out to the board edge (b.out, packages.py pcmcia)
      if (!b.out || pads.length < 68) return null
      const small = pads.filter(p => Math.max(p.w, p.h) < 250), d = Math.hypot(b.out[0], b.out[1]); if (small.length !== 68 || d < 300) return null
      const cx = mean(small.map(p => p.x)), cy = mean(small.map(p => p.y)), f = new Frame(cx, cy, Math.atan2(b.out[1], b.out[0]))
      const L = pads.map(p => f.loc(p)), [u0, u1] = ext(L.map(p => p.u)), [v0, v1] = ext(L.map(p => p.v)), top = Math.max(400, Math.min(H, 700))
      const front = u1 + 150, mv = (v0 + v1) / 2, reach = Math.min(d, 8560)
      f.put('box', 'body', (u0 - 150 + front) / 2, mv, 0, top, front - u0 + 150, v1 - v0 + 300, 0, DARK)
      if (reach - front > 100) for (const s of [-1, 1]) f.put('box', 'body', (front + reach) / 2, mv + s * 2800, 0, top * 0.7, reach - front, 200, 0, DARK)
      return f.out
    }
    case 'header': case 'socket': case 'idc': {
      const r = rowsAlongU(f0, L0, 1) ?? rowsAlongU(f0, L0, 2); if (!r) return null
      const [f, L, vs] = r, [u0, u1] = ext(L.map(p => p.u)), v0 = Math.min(...vs), v1 = Math.max(...vs), mu = (u0 + u1) / 2, mv = (v0 + v1) / 2
      if (kind === 'idc') { f.put('box', 'body', mu, mv, 0, 900, u1 - u0 + 900, v1 - v0 + 635, 0, DARK); return f.out }
      f.put('box', 'body', mu, mv, 0, kind === 'socket' ? 850 : 250, u1 - u0 + 254, v1 - v0 + 254, 0, DARK)
      if (kind === 'header') for (const p of L) f.put('box', 'metal', p.u, p.v, 0, 850, 64, 64)
      return f.out
    }
  }
  return null
}

/** Usual body lengths (mm) of DIPs by pins per row, for rows 7.62 mm apart and for wider ones (JEDEC MS-001 and MS-011,
 *  nominal; a DIP-64 is the 68000's, 22.86 mm). Others: the pin span plus 3 mm. */
const DIP_LEN: Record<number, [number, number]> = { 4: [9.3, 9.3], 7: [19.1, 19.1], 8: [19.3, 21.1], 9: [22.9, 23.4], 10: [26, 26.2], 11: [27.7, 27.7],
  12: [31.8, 31.8], 14: [35.1, 36.8], 16: [40.6, 41.9], 18: [45.7, 45.7], 20: [51, 52.3], 21: [53.2, 53.2], 24: [60.5, 61.7], 32: [81.5, 81.5] }
/** A DIP's moulded body in board units (0.01 mm): its length along the rows, its width across, its thickness and the
 *  standoff under it. per: pins per row; span: the rows' centres apart; pitch: pin to pin along a row. The width is
 *  6.35 mm on rows 7.62 mm apart (span less 1.27 mm), about 0.9 of the span on wider rows (13.7 mm on 15.24, 20.6 on
 *  22.86); about 3.3 mm of moulding on a 0.5 mm standoff (MS-001 A2 3.30 nominal, A1 0.38 or more). */
export function dipBody(per: number, span: number, pitch = 254): { len: number; wid: number; thick: number; standoff: number } {
  const wide = span > 800, row = (per - 1) * pitch, t = DIP_LEN[per]
  const len = Math.abs(pitch - 254) <= 8 && t ? Math.max(t[wide ? 1 : 0] * 100, row + 120) : row + 300
  return { len, wid: wide ? Math.round(span * 0.9) : span - 127, thick: 330, standoff: 50 }
}

/** The two pads furthest apart, in their order in the list. */
function farthest<T extends { x: number; y: number }>(ps: T[]): T[] {
  let best: [number, number] = [0, 1], m = -1
  for (let i = 0; i < ps.length; i++) for (let j = i + 1; j < ps.length; j++) {
    const d = Math.hypot(ps[i].x - ps[j].x, ps[i].y - ps[j].y); if (d > m) { m = d; best = [i, j] }
  }
  return [ps[best[0]], ps[best[1]]]
}

/** Gull-wing leads: an arm out of the body's side and a foot on the pad. `out` is the side each pad is on. */
function gull(f: Frame, L: (Loc & { out: number })[], mid: number, across: number, wide: number, top: number, ax: 'u' | 'v') {
  const zA = Math.min(top * 0.45, 80)
  for (const p of L) {
    const at = ax === 'v' ? p.v : p.u, edge = mid + p.out * across / 2, foot = Math.min(ax === 'v' ? p.sv : p.su, 120) * 0.7
    const arm = Math.abs(at - edge), am = (at + edge) / 2
    if (ax === 'v') { f.put('box', 'metal', p.u, at, 0, 20, wide, foot); f.put('box', 'metal', p.u, am, zA - 15, zA + 10, wide, arm) }
    else { f.put('box', 'metal', at, p.v, 0, 20, foot, wide); f.put('box', 'metal', am, p.v, zA - 15, zA + 10, arm, wide) }
  }
}

/** The pin 1 dot on the body's top: `inV` in from the side pin 1 is on, and `inU` along that side towards the middle. */
function dot(f: Frame, L: Loc[], mu: number, mv: number, top: number, inU: number, inV: number) {
  const p = L.find(q => q.n === '1'); if (!p) return
  const [u0, u1] = ext(L.map(q => q.u)), [v0, v1] = ext(L.map(q => q.v))
  // which side: the edge of the pads' box pin 1 lies on (a row along u, or a column along v)
  const onRow = Math.min(p.v - v0, v1 - p.v) <= Math.min(p.u - u0, u1 - p.u)
  const du = mu - p.u, dv = mv - p.v
  const u = onRow ? p.u + Math.sign(du) * Math.min(inU, Math.abs(du)) : p.u + Math.sign(du) * Math.min(inV, Math.abs(du))
  const v = onRow ? p.v + Math.sign(dv) * Math.min(inV, Math.abs(dv)) : p.v + Math.sign(dv) * Math.min(inU, Math.abs(dv))
  f.put('cyl', 'mark', u, v, top, top + 4, 90, 90)
}

/** A card edge connector: gold fingers, surface pads only, on both faces of the board. It is part of the board, with
 *  nothing standing on it, so the 3D view draws no box there (asked for by the ReA4091's designer, 17 December 2026). */
export function edgeFingers(pads: { L?: number }[]): boolean {
  return pads.length >= 10 && pads.every(p => p.L === 0 || p.L === 1) && pads.some(p => p.L === 0) && pads.some(p => p.L === 1)
}
