/* Build mode: which stage a part is placed in (low parts first) and the value groups of the checklist.
   The type of a part comes from its value text first, because reference prefixes mislead on these boards
   (E251R is a resistor, E403 a capacitor, EC456 a 100 pF EMI capacitor), and from the prefix only when the value says
   nothing. The order only sorts the list: it never claims anything about a connection. */

export type Stage = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9
export const STAGES: Record<Stage, string> = {
  1: 'Resistors', 2: 'Ferrites, filters and inductors', 3: 'Diodes', 4: 'Small capacitors',
  5: 'ICs, sockets and resistor networks', 6: 'Transistors, regulators and crystals',
  7: 'Electrolytic and tantalum capacitors', 8: 'Connectors, jumpers and switches', 9: 'Other',
}

/** Value rules, in priority order: the first that matches decides. */
const WORDS: [RegExp, Stage | 'cap'][] = [
  [/connector|\bconn|header|jumper|switch|battery|\bfuse/i, 8],
  [/socket|network|array|\bsip\d*\b|plcc|\bdip\d*\b/i, 5],
  [/\belec|\btant|\balum/i, 7],
  [/ferr|filter|fitter|\bemi\b|inductor|\d\s*[uµ]h\b|\bfb\s*\d*\b/i, 2],
  [/\b2n\d{4}|\bbc\d{3}|\bmmbt|transistor|mosfet/i, 6],
  [/\b74[a-z]*\d{2,}|\b(mc|lm|ne|tl|cd)\d{3,}/i, 5],
  [/diode|\bled\b|\b1n\d{3,4}|\bbat\d/i, 3],
  [/ohm|Ω|resistor|\d\/\d+\s*w\b|^\s*\d+(\.\d+)?\s*[rkm]\d*\s*$/i, 1],
  [/\d\s*[pnuµ]f?(?![a-z])/i, 'cap'],
  [/mhz|crystal|oscillator/i, 6],
]
const PREFIX: [RegExp, Stage][] = [
  [/^(CN|JP|SW|BT|BAT|FS|FU|J|P|S|F)$/, 8], [/^CE$/, 7], [/^CR$/, 3], [/^(FB|EMI|L|LF)$/, 2], [/^(U|IC|XU|RP|HY)$/, 5], [/^(Q|VR|OSC|X|Y)$/, 6],
  [/^(R|ER)$/, 1], [/^D$/, 3], [/^(C|EC)$/, 4],
]
const prefix = (ref: string) => (ref.match(/^[A-Za-z]+/)?.[0] ?? '').toUpperCase()

/** Farads in a value, or null: 100p, 10n, 4.7u, 22uF, 330pF. */
export function farads(v: string): number | null {
  const m = v.match(/(\d*\.?\d+)\s*([pnuµ])f?(?![a-z])/i); if (!m) return null
  return +m[1] * { p: 1e-12, n: 1e-9, u: 1e-6, µ: 1e-6 }[m[2].toLowerCase() as 'p' | 'n' | 'u' | 'µ']
}

/** Commodore's EMI parts say what they are in the last letter: E112R a resistor, E112C a capacitor. */
const suffix = (ref: string): Stage | null => /^E\d+[A-Z]?R$/i.test(ref) ? 1 : /^E\d+[A-Z]?C$/i.test(ref) ? 4 : null
const resistorRef = (ref: string) => /^(R|ER)$/.test(prefix(ref)) || suffix(ref) === 1

export function stageOf(ref: string, value: string): Stage {
  const v = value.trim()
  if (/^\d+(\.\d+)?$/.test(v) && resistorRef(ref)) return 1   // a bare number on a resistor is ohms
  if (v) for (const [re, st] of WORDS) if (re.test(v)) {
    if (st !== 'cap') return st
    return (farads(v) ?? 0) >= 10e-6 ? 7 : 4
  }
  const sx = suffix(ref); if (sx) return sx
  const p = prefix(ref)
  for (const [re, st] of PREFIX) if (re.test(p)) return st
  return 9
}

/** Mounting holes, test points and fiducials: in the parts list, but nothing to place. */
export function notPlaced(ref: string, value: string): boolean {
  return /^(MT|H|TP|FID|TOOL)$/.test(prefix(ref)) || /mountinghole|testpoint|fiducial/i.test(value)
}

/** Ohms in a value, or null: 220, 4K7, 1.02K, 1MOhm, 47 Ohm, and the A4000's long labels. */
export function ohms(v: string): number | null {
  const m = v.match(/(\d*\.?\d+)\s*([rkm]?)(\d*)\s*(?:ohms?|ohn|Ω)/i) ?? v.match(/^\s*(\d*\.?\d+)\s*([rkm]?)(\d*)\s*$/i)
  if (!m) return null
  return +(m[1] + (m[3] ? (m[1].includes('.') ? '' : '.') + m[3] : '')) * ({ '': 1, r: 1, k: 1e3, m: 1e6 }[m[2].toLowerCase() as '' | 'r' | 'k' | 'm'])
}
/** The value part of a long label, to show first: "2.7K Ohm" in "Resistor, Chip, 1/8W, 5%, 2.7K Ohm (1206)". */
export function valueOf(label: string): string {
  return label.match(/\d*\.?\d+\s*[kKmM]?\s*(?:ohms?|Ω)|\d*\.?\d+\s*[pnuµ]F\b/i)?.[0].trim() ?? ''
}
const PLAIN_R = /^\s*\d*\.?\d+\s*[rkm]?\d*\s*(ohms?|ohn|Ω)?\s*$/i, PLAIN_C = /^\s*\d*\.?\d+\s*[pnuµ]f?\s*$/i
const round = (x: number) => Number(x.toPrecision(6))
/** One key for plain values that mean the same (1K, 1KOhm; 100nF, 0.1uF). A value that says more, such as a package,
 *  keeps its own text as the key: the data would have to say two packages are the same, and it doesn't. */
function keyOf(v: string): string {
  if (/^\s*[\d.]+\s*$/.test(v)) return v   // a bare number says no unit: only the same text shares a group
  if (PLAIN_C.test(v)) { const f = farads(v); if (f != null) return 'F:' + round(f) }
  if (PLAIN_R.test(v)) { const o = ohms(v); if (o != null) return 'ohm:' + round(o) }
  return v
}
const measure = (g: Group) => { const v = g.values[0] ?? ''; return g.stage === 1 ? ohms(v) : g.stage === 4 || g.stage === 7 ? farads(v) : null }

export interface Group { key: string; label: string; stage: Stage; refs: string[]; noValue: boolean; values: string[] }
const natural = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true })

/** The checklist: one group per value (per type where there is no value), by stage, then value. */
export function groupParts(parts: { ref: string; val: string }[]): { groups: Group[]; skipped: string[] } {
  const by = new Map<string, Group>(), skipped: string[] = []
  for (const p of parts) {
    const v = p.val.trim()
    if (notPlaced(p.ref, v)) { skipped.push(p.ref); continue }
    const st = stageOf(p.ref, v), key = v ? keyOf(v) : 'type:' + st
    const g = by.get(key)
    if (g) { g.refs.push(p.ref); if (st < g.stage) g.stage = st; if (v && !g.values.includes(v)) g.values.push(v) }
    else by.set(key, { key, label: '', stage: st, refs: [p.ref], noValue: !v, values: v ? [v] : [] })
  }
  const groups = [...by.values()]
  for (const g of groups) { g.refs.sort(natural); g.label = g.noValue ? STAGES[g.stage] + ', value not in the data' : g.values.join(' / ') }
  groups.sort((a, b) => {
    if (a.stage !== b.stage || a.noValue !== b.noValue) return a.stage - b.stage || Number(a.noValue) - Number(b.noValue)
    const x = measure(a), y = measure(b)
    return x != null && y != null && x !== y ? x - y : natural(a.label, b.label)
  })
  return { groups, skipped: skipped.sort(natural) }
}

/** Placed parts first, so one drawn later (still to place) is never hidden under a placed neighbour. */
export function drawOrder<T extends { ref: string }>(parts: T[], placed: Set<string>): T[] {
  return [...parts.filter(p => placed.has(p.ref)), ...parts.filter(p => !placed.has(p.ref))]
}
