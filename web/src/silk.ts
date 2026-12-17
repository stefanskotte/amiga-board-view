/** The printed silkscreen (tools/silk.py): items [pol, w, x0, y0, dx1, dy1, ...] in drawing order; pol 0 erases what came before. */
export interface SilkRun { pol: number; w: number; items: number[][] }

/** An item's points, each after the first stored as a step from the one before (tools/silk.py pack). */
function points(it: number[]): number[] {
  const p = it.slice(2)
  for (let i = 2; i < p.length; i++) p[i] += p[i - 2]
  return p
}

/** Items as runs to draw with one path each, in order. Ink on ink is the same in any order, and so is one knock-out
 *  after another, so a stretch of one polarity draws as one run per width; only where ink and knock-out meet does the
 *  order hold (the A4000's 7485 draws become 69). */
export function silkRuns(its: number[][] | undefined): SilkRun[] {
  const out: SilkRun[] = []
  let pol = -1, byW = new Map<number, SilkRun>()
  for (const it of its ?? []) {
    if (it[0] !== pol) { pol = it[0]; byW = new Map() }
    let r = byW.get(it[1])
    if (!r) { r = { pol, w: it[1], items: [] }; byW.set(it[1], r); out.push(r) }
    r.items.push(points(it))
  }
  return out
}
