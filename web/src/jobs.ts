/* Common jobs (design: docs/superpowers/specs/2026-12-24-common-jobs-design.md): a few one-click starting points in the
   Repair start panel, from a symptom or a preservation job. Each has one sentence in our own words, linked to where it
   comes from (linked and credited, never copied), and a board view built only from this board's data. Where the data
   cannot say which parts a job needs, the job is left out on this board, with the reason: never a guessed set. */
import type { Model, PadM, PartM } from './model'
import { displayName, kindOf, partName } from './names'

export interface Source { title: string; by: string; url: string; where: string }
/** Each checked on 24 December 2026: it loads, and it says what the sentences linking it say. */
export const SOURCES = {
  troubleshooter: { title: 'The Amiga Troubleshooter', by: 'Ian Perry, 1993', url: 'https://erikarn.github.io/amiga/docs/Amiga_500-2000_Troubleshooter.pdf', where: 'page 2, Power up sequence and Power up problems' },
  kickstart: { title: 'Kickstart (Amiga)', by: 'Wikipedia', url: 'https://en.wikipedia.org/wiki/Kickstart_(Amiga)#Diagnostic_test', where: 'Diagnostic test' },
  reset: { title: 'Amiga 4000 Repair: This one was just weird', by: 'LinuxJedi, 2025', url: 'https://linuxjedi.co.uk/amiga-4000-repair-this-one-was-just-weird/', where: 'a black screen traced to the reset lines' },
  battery: { title: 'Amiga 2000 emergency repair', by: 'Hackaday, 2018', url: 'https://hackaday.com/2018/07/08/amiga-2000-emergency-repair', where: 'the leaky battery and the parts it damaged' },
  recap: { title: 'Serious repair work on the Amiga 600', by: 'Hackaday, 2020', url: 'https://hackaday.com/2020/02/05/serious-repair-work-on-the-amiga-600/', where: 'capacitors that leak over the years' },
} satisfies Record<string, Source>
export type SourceKey = keyof typeof SOURCES

export type JobId = 'black' | 'green' | 'red' | 'recap' | 'battery'
export interface JobDef { id: JobId; group: 'Symptoms' | 'Preservation'; title: string; line: string; src: SourceKey[] }
export const JOBS: JobDef[] = [
  { id: 'black', group: 'Symptoms', title: 'Black screen', src: ['kickstart', 'reset'],
    line: 'A black screen means no picture, or a CPU that is not running. A CPU held in reset never starts, so look at the reset signals first: here they are, with every part on them.' },
  { id: 'green', group: 'Symptoms', title: 'Green screen', src: ['troubleshooter', 'kickstart'],
    line: 'A green screen at power-up means Kickstart found a fault in chip RAM, though not always in the RAM chips themselves. Here are the chip RAM chips and the data bits each one holds.' },
  { id: 'red', group: 'Symptoms', title: 'Red screen', src: ['troubleshooter', 'kickstart'],
    line: 'A red screen at power-up means the Kickstart ROM failed its check. Here are the ROM chips and their signals.' },
  { id: 'recap', group: 'Preservation', title: 'Recap', src: ['recap'],
    line: 'Electrolytic capacitors leak as they age, and what leaks out corrodes tracks and parts. Here is every one on this board, with its value and plus end, as a list to tick off.' },
  { id: 'battery', group: 'Preservation', title: 'Battery leak', src: ['battery'],
    line: 'An old clock battery can leak, and the leak eats into the tracks and parts around it. Here are the parts nearest to it, closest first.' },
]

/** One part of a job's view, with what the job says about it: data bits, value and plus end, distance. */
export interface JobPart { part: PartM; note: string }
/** A job as this board's data has it. nets: the signals to draw; parts: the parts to box and keep shown; also: parts the
 *  list names but the board does not box (on the chip RAM data lines, job not known); area: the battery's surroundings. */
export interface JobView { def: JobDef; nets: number[]; parts: JobPart[]; also: PartM[]; area?: [number, number, number, number] }
export type JobResult = { ok: true; view: JobView } | { ok: false; def: JobDef; why: string }

const nameOf = (m: Model, n: number) => displayName(m.data, n) ?? m.data.nets[n]
const chipRole = (m: Model, ref: string) => { const c = m.data.chips; const k = c?.on[ref]; return k ? { kind: k, about: c!.kinds[k]?.about ?? '' } : null }
const said = (m: Model, o: PartM) => [o.val, partName(m.data, o.ref) ?? ''].join(' ')
const natural = (a: string, b: string) => a.localeCompare(b, undefined, { numeric: true })
const byRef = (a: { part: PartM } | PartM, b: { part: PartM } | PartM) => natural('part' in a ? a.part.ref : a.ref, 'part' in b ? b.part.ref : b.ref)

/** A computer's main board: the data names an Agnus, Alice, Gary or Gayle (a proven chip role, a value or a friendly name).
 *  The screen colours come from Kickstart on these, never from an expansion card or a PC board. */
export function mainBoard(m: Model): boolean {
  const re = /agnus|alice|gary|gayle|^837[0-5]\b|^5719\b|^4145\b/i
  return m.parts.some(o => re.test(chipRole(m, o.ref)?.kind ?? '') || /agnus|alice|gary|gayle/i.test(said(m, o)))
}

/** The reset signals: a net whose shown name, without its sheet path and a leading _ ~ - or /, is RESET or RST, with KB,
 *  IO, CPU, FPU, BUS or CC in front (an _ or - between is allowed). BURST, ERST and the like are not resets by name. */
export function isResetName(name: string): boolean {
  const s = name.replace(/^.*\//, '').replace(/^[_~\-/]+/, '').replace(/[_-]/g, '').toUpperCase()
  return /^(KB|IO|CPU|FPU|BUS|CC)?(RESET|RST)$/.test(s)
}
const isPower = (m: Model, n: number) => (m.data.power ?? []).includes(n) || /^([+-]?\d+V\d*|VCC|VDD|GND|GROUND|VSS|[+-]AV|0V)$/i.test(m.data.nets[n].replace(/^.*\//, ''))

/** The chip RAM data lines are named DRD with a bit number on every Amiga schematic: DRD3, DRD-3, DRD_3, /x/DRD3. */
export const drdBit = (name: string): number | null => { const r = /^(?:.*\/)?DRD[-_]?(\d+)$/i.exec(name); return r ? +r[1] : null }
const isDram = (m: Model, o: PartM) => /^DRAM\b/.test(chipRole(m, o.ref)?.about ?? '') || /\bDRAM\b/i.test(o.val)
const isRom = (m: Model, o: PartM) => /^27C(400|800)$/.test(chipRole(m, o.ref)?.kind ?? '') || /kickstart\s*rom|\b27C(400|800|160)\b/i.test(said(m, o))

/** Bits as ranges: [0, 1, 2, 3, 8] -> "D0-D3, D8". */
export function bitsText(b: number[]): string {
  const s = [...new Set(b)].sort((x, y) => x - y), out: string[] = []
  for (let i = 0; i < s.length; i++) { let j = i; while (j + 1 < s.length && s[j + 1] === s[j] + 1) j++; out.push(j > i ? `D${s[i]}-D${s[j]}` : `D${s[i]}`); i = j }
  return out.join(', ')
}
/** An electrolytic, as tools/packages.py marks it: its body is a surface mount can, a standing radial can, or one lying
 *  down on its two leads (axial, with a plus end; other axial parts have none). */
export const isElectrolytic = (o: PartM) => o.body?.[8] === 'can' || o.body?.[8] === 'radial' || (o.body?.[8] === 'axial' && !!o.body[9])
/** The plus pad of an electrolytic: the body's plus vector (from the middle of its two pads) points at it. Null: not known. */
export function plusPad(o: PartM): PadM | null {
  const v = o.body?.[9]; if (!isElectrolytic(o) || !v || o.pads.length !== 2) return null
  const [a, b] = o.pads, mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2, da = (a.x - mx) * v[0] + (a.y - my) * v[1]
  return da > 0 ? a : da < 0 ? b : null
}
export const isBattery = (m: Model, o: PartM) => /^(BT|BAT)\d/i.test(o.ref) || /batter|ni-?cd|varta/i.test(said(m, o))
/** How far apart two parts' boxes are, 0.01 mm (0 when they touch or overlap). */
export function gap(a: PartM, b: PartM): number {
  const dx = Math.max(0, a.bb[0] - b.bb[2], b.bb[0] - a.bb[2]), dy = Math.max(0, a.bb[1] - b.bb[3], b.bb[1] - a.bb[3])
  return Math.hypot(dx, dy)
}
/** How far round the battery the leak job looks: 20 mm from its edge. */
export const NEAR = 2000
const mm = (x: number) => (x / 100).toFixed(x < 1000 ? 1 : 0) + ' mm'

/** The job on this board, or why it is left out. */
export function jobOn(m: Model, def: JobDef): JobResult {
  const no = (why: string): JobResult => ({ ok: false, def, why }), yes = (v: Omit<JobView, 'def'>): JobResult => ({ ok: true, view: { def, ...v } })
  if (def.group === 'Symptoms' && !mainBoard(m)) return no('not an Amiga main board (the data names no Agnus, Alice, Gary or Gayle): the screen colours come from Kickstart on one')
  switch (def.id) {
    case 'black': {
      const nets = m.data.nets.map((_, n) => n).filter(n => isResetName(nameOf(m, n)) && m.nets[n].pins.length > 0)
      if (!nets.length) return no('no signal on this board is named as a reset')
      const parts = [...new Set(nets.flatMap(n => m.nets[n].pins.map(d => d.part)))]
      return yes({ nets, parts: parts.map(part => ({ part, note: part.pads.filter(d => nets.includes(d.net)).map(d => nameOf(m, d.net) + ' ' + m.pin + ' ' + d.n).join(', ') })).sort(byRef), also: [] })
    }
    case 'green': {
      const onDrd = (o: PartM) => o.pads.filter(d => d.net >= 0 && drdBit(nameOf(m, d.net)) != null)
      const ram = m.parts.filter(o => isDram(m, o) && onDrd(o).length)
      if (!ram.length) return no(m.parts.some(o => isDram(m, o)) ? 'no RAM chip here is on a signal named as a chip RAM data line (DRD)' : 'the data names no RAM chip on this board')
      const nets = [...new Set(ram.flatMap(o => onDrd(o).map(d => d.net)))]
      const also = m.parts.filter(o => !ram.includes(o) && !o.val.trim() && !partName(m.data, o.ref) && !chipRole(m, o.ref) && kindOf(o.ref) === 0 && onDrd(o).length).sort(byRef)
      return yes({ nets, parts: ram.map(part => ({ part, note: bitsText(onDrd(part).map(d => drdBit(nameOf(m, d.net))!)) })).sort(byRef), also })
    }
    case 'red': {
      const roms = m.parts.filter(o => isRom(m, o))
      if (!roms.length) return no('the data names no Kickstart ROM on this board')
      const nets = [...new Set(roms.flatMap(o => o.pads.map(d => d.net)))].filter(n => n >= 0 && !isPower(m, n))
      return yes({ nets, parts: roms.map(part => ({ part, note: `${part.pads.filter(d => nets.includes(d.net)).length} signals` })).sort(byRef), also: [] })
    }
    case 'recap': {
      const caps = m.parts.filter(isElectrolytic)
      if (!caps.length) return no('the data marks no electrolytic capacitor on this board')
      return yes({ nets: [], parts: caps.map(part => ({ part, note: recapNote(m, part) })).sort(byRef), also: [] })
    }
    case 'battery': {
      const bat = m.parts.find(o => isBattery(m, o))
      if (!bat) return no('no battery on this board')
      const near = m.parts.filter(o => o !== bat).map(o => [o, gap(o, bat)] as const).filter(x => x[1] <= NEAR).sort((a, b) => a[1] - b[1] || natural(a[0].ref, b[0].ref))
      const q = bat.bb
      return yes({ nets: [], parts: [{ part: bat, note: bat.val.trim() ? 'the battery, ' + bat.val.trim() : 'the battery; the data gives no type, so check that one is fitted' }, ...near.map(([part, g]) => ({ part, note: g ? mm(g) + ' away' : 'touching' }))], also: [],
        area: [q[0] - NEAR, q[1] - NEAR, q[2] + NEAR, q[3] + NEAR] })
    }
  }
}
/** "470uF 16V, plus: pin 1", or "plus end not known" where the data cannot say which lead is plus. */
export function recapNote(m: Model, o: PartM): string {
  const p = plusPad(o), v = o.val.trim() || 'no value in the source data'
  return v + ', ' + (p ? `plus: ${m.pin} ${p.n}` : 'plus end not known')
}
/** Every job on this board, in the list's order: those shown, and those left out with why. */
export const jobsFor = (m: Model): JobResult[] => JOBS.map(d => jobOn(m, d))
