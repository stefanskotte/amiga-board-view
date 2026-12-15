import type { Model, PartM } from './model'

export const LIMIT = 80
export const natural = (a: string, b: string) => a.localeCompare(b, 'en', { numeric: true })

export interface SearchResult { parts: PartM[]; partCount: number; signals: [string, number][]; signalCount: number; more: boolean }

/** Parts by reference or value, and signals by name. Exact reference first, then prefix, then natural order. */
export function search(m: Model, query: string): SearchResult {
  const t = query.trim().toLowerCase()
  const parts = m.parts.filter(p => p.ref.toLowerCase().includes(t) || p.val.toLowerCase().includes(t))
    .sort((a, b) => {
      const ar = a.ref.toLowerCase(), br = b.ref.toLowerCase()
      return +(br === t) - +(ar === t) || +br.startsWith(t) - +ar.startsWith(t) || natural(a.ref, b.ref)
    })
  const signals = m.data.nets.map((n, i): [string, number] => [n, i]).filter(([n]) => n.toLowerCase().includes(t)).sort((a, b) => natural(a[0], b[0]))
  return { parts: parts.slice(0, LIMIT), partCount: parts.length, signals: signals.slice(0, LIMIT), signalCount: signals.length, more: parts.length > LIMIT || signals.length > LIMIT }
}
