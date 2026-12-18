/** What a shared link can point at. Kept in the # part so it also works from file://. */
/** sheet: the schematic pane is open on this sheet (1-based). schematic: a schematic shown on its own, without a board. */
/** with: a second part, to show only its connections to part. */
export interface LinkState { board?: string; part?: string; with?: string; signals?: string[]; side?: 0 | 1; pin?: string; sheet?: number; schematic?: string; view?: '3d'; mode?: 'build'; group?: string }

export function parseHash(hash: string): LinkState {
  const q = new URLSearchParams(hash.replace(/^#/, ''))
  const s: LinkState = {}
  const board = q.get('board'), part = q.get('part'), signals = q.getAll('signal'), side = q.get('side')
  if (board) s.board = board
  const sc = q.get('schematic'); if (sc) s.schematic = sc
  const sh = q.get('sheet'); if (sh && /^[1-9]\d{0,3}$/.test(sh)) s.sheet = +sh
  if (part) s.part = part
  const pin = q.get('pin'); if (part && pin) s.pin = pin
  const w = q.get('with'); if (part && w) s.with = w
  if (signals.length) s.signals = signals
  if (side === 'bottom') s.side = 1
  if (side === 'top') s.side = 0
  if (q.get('view') === '3d') s.view = '3d'
  if (q.get('mode') === 'build') { s.mode = 'build'; const g = q.get('group'); if (g) s.group = g }
  return s
}

export function formatHash(s: LinkState): string {
  const q = new URLSearchParams()
  if (s.board) q.set('board', s.board)
  if (s.part) q.set('part', s.part)
  if (s.part && s.pin) q.set('pin', s.pin)
  if (s.part && s.with) q.set('with', s.with)
  for (const n of s.signals ?? []) q.append('signal', n)
  if (s.side === 1) q.set('side', 'bottom')
  if (s.schematic) q.set('schematic', s.schematic)
  if (s.sheet) q.set('sheet', String(s.sheet))
  if (s.view) q.set('view', s.view)
  if (s.mode === 'build') { q.set('mode', 'build'); if (s.group) q.set('group', s.group) }
  const t = q.toString()
  return t ? '#' + t : ''
}
