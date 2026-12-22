/** The little Markdown an answer uses, as plain data: nothing in it can become markup, an image or a script. */
export type Inline = { k: 'text' | 'b' | 'i' | 'code' | 'ref'; v: string } | { k: 'link'; v: string; href: string }
export type Block = { k: 'p' | 'h' | 'pre'; text: string } | { k: 'ul' | 'ol'; start: number; items: string[] }

export function blocks(s: string): Block[] {
  const out: Block[] = []; let pre: string[] | null = null, gap = true
  const close = () => { if (pre) out.push({ k: 'pre', text: pre.join('\n') }); pre = null }
  for (const l of s.replace(/\r/g, '').split('\n')) {
    if (/^\s*```/.test(l)) { if (pre) close(); else pre = []; gap = true; continue }
    if (pre) { pre.push(l); continue }
    if (!l.trim()) { gap = true; continue }
    const h = /^\s*#{1,6}\s+(.*)$/.exec(l), u = /^\s*[-*•]\s+(.*)$/.exec(l), o = /^\s*(\d{1,3})[.)]\s+(.*)$/.exec(l), last = out.at(-1)
    if (h) { out.push({ k: 'h', text: h[1] }); gap = true; continue }
    if (u) { if (last?.k === 'ul') last.items.push(u[1]); else out.push({ k: 'ul', start: 1, items: [u[1]] }) }
    else if (o) { if (last?.k === 'ol') last.items.push(o[2]); else out.push({ k: 'ol', start: +o[1], items: [o[2]] }) }
    else if (last && !gap && (last.k === 'ul' || last.k === 'ol')) last.items[last.items.length - 1] += ' ' + l.trim()
    else if (last?.k === 'p' && !gap) last.text += '\n' + l
    else out.push({ k: 'p', text: l })
    gap = false
  }
  close()
  return out
}

const RE = /\[\[([^\[\]\n]{1,80})\]\]|\[([^\[\]\n]+)\]\((https?:\/\/[^\s)]+)\)|`([^`\n]+)`|\*\*(.+?)\*\*|(?<![\w*])\*([^*\s](?:[^*\n]*[^*\s])?)\*(?![\w*])/g
export function inline(s: string): Inline[] {
  const out: Inline[] = []; let at = 0
  for (const m of s.matchAll(RE)) {
    if (m.index > at) out.push({ k: 'text', v: s.slice(at, m.index) })
    at = m.index + m[0].length
    if (m[1] != null) out.push({ k: 'ref', v: m[1].trim() })
    else if (m[2] != null) out.push({ k: 'link', v: m[2], href: m[3] })
    else if (m[4] != null) out.push({ k: 'code', v: m[4] })
    else if (m[5] != null) { for (const x of inline(m[5])) out.push(x.k === 'text' ? { k: 'b', v: x.v } : x) }
    else out.push({ k: 'i', v: m[6] })
  }
  if (at < s.length) out.push({ k: 'text', v: s.slice(at) })
  return out
}
