/* Note flags (design 2026-12-19-quick-notes-design.md): a pennant on a thin stem whose foot is the point the note is
   attached to, the same size on screen at every zoom, in 2D and over the 3D scene. Pure layout and hit testing here;
   flagdraw.ts draws them. */

/** A note to show as a flag: its foot on screen (x, y), its label, whether it is the user's own, whether its face is turned
 *  away (3D: drawn outlined). */
export interface FlagIn { id: string; x: number; y: number; label: string; mine: boolean; far?: boolean; status?: string; colour?: string }
/** A flag as laid out: the notes it stands for, its foot, its pennant box (l, t, r, b), and the cluster it belongs to. */
export interface Flag { ids: string[]; key: string; x: number; y: number; l: number; t: number; r: number; b: number; label: string; mine: boolean; far: boolean; count: number; status?: string; colour?: string; fan: boolean }

export const FLAG_H = 21, MERGE = 28, STEM_2D = 14, STEM_3D = 26
const PAD = 6, ICON = 12

/** Lay out flags. Flags whose feet are closer than MERGE merge into one with a count, unless their cluster is `open`, which
 *  fans them out into a column above the foot. W, H: the screen, to leave out flags far off it. */
export function layout(items: FlagIn[], o: { stem: number; measure: (s: string) => number; open?: string | null; W?: number; H?: number }): Flag[] {
  const W = o.W ?? Infinity, H = o.H ?? Infinity
  const vis = items.filter(f => f.x > -60 && f.y > -20 && f.x < W + 20 && f.y < H + 60)
  const groups: FlagIn[][] = []
  for (const f of vis) { const g = groups.find(g => Math.hypot(g[0].x - f.x, g[0].y - f.y) < MERGE); if (g) g.push(f); else groups.push([f]) }
  const box = (f: FlagIn, label: string, bottom: number) => {
    const w = PAD + ICON + (label ? 4 + o.measure(label) : 0) + PAD
    return { l: f.x - 1, t: bottom - FLAG_H, r: f.x - 1 + w, b: bottom }
  }
  const out: Flag[] = []
  for (const g of groups) {
    const key = g.map(f => f.id).sort().join(' '), h = g[0]
    if (g.length === 1 || key !== o.open) {
      const label = g.length === 1 ? h.label : String(g.length)
      out.push({ ids: g.map(f => f.id), key, x: h.x, y: h.y, ...box(h, label, h.y - o.stem), label, mine: g.every(f => f.mine), far: g.every(f => f.far), count: g.length, status: g.length === 1 ? h.status : undefined, colour: g.every(f => f.colour === h.colour) ? h.colour : undefined, fan: false })
      continue
    }
    g.forEach((f, i) => {
      const bottom = h.y - o.stem - i * (FLAG_H + 3), label = f.label || '…'
      out.push({ ids: [f.id], key, x: h.x, y: h.y, ...box(h, label, bottom), label, mine: f.mine, far: !!f.far, count: 1, status: f.status, colour: f.colour, fan: i > 0 })
    })
  }
  return out
}

/** The flag under a screen point: its pennant (with tol pixels round it) or its stem; the one drawn last (on top) wins. */
export function flagAt(L: Flag[], x: number, y: number, tol = 3): Flag | null {
  for (let i = L.length - 1; i >= 0; i--) {
    const f = L[i]
    if (x >= f.l - tol && x <= f.r + tol && y >= f.t - tol && y <= f.b + tol) return f
    if (!f.fan && Math.abs(x - f.x) <= 3 + tol / 2 && y >= f.b && y <= f.y - 6) return f   // not its foot: that is the pin, still clickable
  }
  return null
}
