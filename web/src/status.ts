/* Status keys (design 2026-12-19-quick-notes-design.md, step 2): with the pointer over a pin, a part or a spot, 1 marks
   it OK, 2 Bad, 3 Check. The same key again clears it, another key changes it. Each status has its own shape and word
   as well as its colour, so it reads in every theme and for people who do not tell the colours apart. The colours are
   darker than the signal colours (which are bright), with a white sign. */
import type { Status } from './notes'

export const STATUS: Record<Status, { word: string; key: string; shape: 'circle' | 'square' | 'diamond'; sign: string; colour: string }> = {
  ok: { word: 'OK', key: '1', shape: 'circle', sign: '✓', colour: '#1f8a4c' },
  bad: { word: 'Bad', key: '2', shape: 'square', sign: '✕', colour: '#c62828' },
  check: { word: 'Check', key: '3', shape: 'diamond', sign: '?', colour: '#9a5b00' },
}
export const STATUSES = Object.keys(STATUS) as Status[]

export function statusOfKey(k: string): Status | null { return STATUSES.find(s => STATUS[s].key === k) ?? null }
/** The same key again clears the status; another key sets it. */
export function nextStatus(cur: Status | undefined, key: Status): Status | undefined { return cur === key ? undefined : key }

/** Draw a status sign centred at (x, y), r pixels across half: its shape filled in its colour, a white sign, a halo. */
export function drawStatus(cx: CanvasRenderingContext2D, s: Status, x: number, y: number, r: number, halo: string) {
  const d = STATUS[s]
  cx.save(); cx.beginPath()
  if (d.shape === 'circle') cx.arc(x, y, r, 0, 7)
  else if (d.shape === 'square') cx.rect(x - r * .9, y - r * .9, r * 1.8, r * 1.8)
  else { cx.moveTo(x, y - r * 1.15); cx.lineTo(x + r * 1.15, y); cx.lineTo(x, y + r * 1.15); cx.lineTo(x - r * 1.15, y); cx.closePath() }
  cx.fillStyle = d.colour; cx.fill(); cx.lineWidth = 1.5; cx.strokeStyle = halo; cx.stroke()
  cx.fillStyle = '#fff'; cx.font = `700 ${Math.round(r * 1.35)}px system-ui`; cx.textAlign = 'center'; cx.textBaseline = 'middle'
  cx.fillText(d.sign, x, y + .5)
  cx.restore()
}
