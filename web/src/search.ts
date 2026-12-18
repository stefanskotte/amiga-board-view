import type { Model, PartM } from './model'
import { netSearch, partName } from './names'

export const LIMIT = 80
export const natural = (a: string, b: string) => a.localeCompare(b, 'en', { numeric: true })

/** 74FCT244T, 74LS244 and MC74HCT244N all become ...74244, so a search for 74F244 finds the same chip in any logic family. */
const family = (s: string) => s.toLowerCase().replace(/(54|74)[a-z]*(\d+)[a-z]*/g, '$1$2')

export interface SearchResult { parts: PartM[]; partCount: number; signals: [string, number][]; signalCount: number; more: boolean }

/** Parts by reference, value, port or friendly name, and signals by name or display name. Exact reference first, then prefix, then natural order. */
export function search(m: Model, query: string): SearchResult {
  const t = query.trim().toLowerCase(), tf = family(t)
  const port = new Map((m.data.pinouts?.ports ?? []).map(q => [q.ref, q.name.toLowerCase()]))
  const parts = m.parts.filter(p => p.ref.toLowerCase().includes(t) || p.val.toLowerCase().includes(t) || family(p.val).includes(tf) || !!port.get(p.ref)?.includes(t) || !!partName(m.data, p.ref)?.toLowerCase().includes(t))
    .sort((a, b) => {
      const ar = a.ref.toLowerCase(), br = b.ref.toLowerCase()
      return +(br === t) - +(ar === t) || +br.startsWith(t) - +ar.startsWith(t) || natural(a.ref, b.ref)
    })
  const signals = m.data.nets.map((n, i): [string, number] => [n, i]).filter(([, i]) => netSearch(m.data, i).toLowerCase().includes(t)).sort((a, b) => natural(a[0], b[0]))
  return { parts: parts.slice(0, LIMIT), partCount: parts.length, signals: signals.slice(0, LIMIT), signalCount: signals.length, more: parts.length > LIMIT || signals.length > LIMIT }
}
