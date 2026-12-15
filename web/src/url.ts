/** What a shared link can point at. Kept in the # part so it also works from file://. */
export interface LinkState { board?: string; part?: string; signals?: string[] }

export function parseHash(hash: string): LinkState {
  const q = new URLSearchParams(hash.replace(/^#/, ''))
  const s: LinkState = {}
  const board = q.get('board'), part = q.get('part'), signals = q.getAll('signal')
  if (board) s.board = board
  if (part) s.part = part
  if (signals.length) s.signals = signals
  return s
}

export function formatHash(s: LinkState): string {
  const q = new URLSearchParams()
  if (s.board) q.set('board', s.board)
  if (s.part) q.set('part', s.part)
  for (const n of s.signals ?? []) q.append('signal', n)
  const t = q.toString()
  return t ? '#' + t : ''
}
