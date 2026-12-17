/** The printed silkscreen (tools/silk.py): items [pol, w, x0, y0, dx1, dy1, ...] in drawing order; pol 0 erases what came before. */
export interface SilkRun { pol: number; w: number; items: number[][] }

/** An item's points, each after the first stored as a step from the one before (tools/silk.py pack). */
function points(it: number[]): number[] {
  const p = it.slice(2)
  for (let i = 2; i < p.length; i++) p[i] += p[i - 2]
  return p
}

/** Neighbouring items of one polarity and width, as runs to draw with one path each, in order. */
export function silkRuns(its: number[][] | undefined): SilkRun[] {
  const out: SilkRun[] = []
  for (const it of its ?? []) {
    const last = out[out.length - 1], pol = it[0], w = it[1]
    if (last && last.pol === pol && last.w === w) last.items.push(points(it))
    else out.push({ pol, w, items: [points(it)] })
  }
  return out
}
