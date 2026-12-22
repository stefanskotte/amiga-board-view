/** "Connect your agent": how to add the MCP server at amigainfo.com/mcp to each client. Steps are from the makers' own
 *  pages, read on 22 December 2026, except Cursor's, whose page could not be read: its file is the one other makers document. */
import { el } from './panel'

export const MCP_URL = 'https://amigainfo.com/mcp', MCP_NAME = 'amiga-board-view'
export interface Agent { id: string; name: string; steps: string[]; code?: string; open?: { text: string; href: string }; note?: string }

export const AGENTS: Agent[] = [
  { id: 'claude', name: 'Claude', open: { text: 'Open Claude’s connectors', href: 'https://claude.ai/customize/connectors' }, code: MCP_URL,
    steps: ['Choose + Add, then Add custom connector.', 'Paste the address below, continue, and choose No sign-in.', 'Ask your question in a new chat.'],
    note: 'On the web and in the desktop app. On a Team or Enterprise plan an owner adds it for everyone.' },
  { id: 'claude-code', name: 'Claude Code', steps: ['Run this in a terminal, then start claude.'], code: `claude mcp add --transport http --scope user ${MCP_NAME} ${MCP_URL}` },
  { id: 'chatgpt', name: 'ChatGPT', open: { text: 'Open ChatGPT’s plugins', href: 'https://chatgpt.com/plugins' }, code: MCP_URL,
    steps: ['Choose +, then Add custom MCP server.', 'Name it Amiga Board View and paste the address below as the server URL.', 'Choose No authentication, confirm, and create it.'],
    note: 'OpenAI describes this for Business, Enterprise and Edu on the web; other plans may not have it.' },
  { id: 'codex', name: 'Codex', steps: ['Run this in a terminal, then start codex.'], code: `codex mcp add ${MCP_NAME} --url ${MCP_URL}` },
  { id: 'vscode', name: 'VS Code', steps: ['Open the command palette and run MCP: Add Server.', 'Choose HTTP and paste the address below.', 'Ask in the chat’s agent mode.'], code: MCP_URL },
  { id: 'cursor', name: 'Cursor', steps: ['Add this to the file .cursor/mcp.json in your home folder, then restart Cursor.'], code: JSON.stringify({ mcpServers: { [MCP_NAME]: { url: MCP_URL } } }, null, 2) },
  { id: 'other', name: 'Other', steps: ['Any agent that takes a remote MCP server works: add the address below as a streamable HTTP server with no sign-in.'], code: MCP_URL },
]

const INTRO = 'Ask your own AI agent about a board: “no video on RGB, but composite works” or “where can I probe _STERM?”. It looks up the real connections here and works out what to check. Free, no account, and it can only read.'
const LIMITS = 'The connections come from this site’s data, with its gaps: unknown pins stay unknown. What causes a fault is the agent’s own reasoning, and it can be wrong. Measure before you cut or solder. Your agent’s maker sees what you ask it; this server sees only the lookups and keeps none of them.'

/** What to paste to an agent: it can set itself up from this, and knows what to do with the board on screen. */
export function agentPrompt(board: { id: string; name: string } | null): string {
  return `Use the Amiga Board View MCP server at ${MCP_URL} (streamable HTTP, no sign-in, read-only). If it is not connected yet, add it under the name ${MCP_NAME}, or tell me how to.

${board ? `My board is the ${board.name} (board id ${board.id}).` : 'My board is: [board and revision]'}
The fault: [what does not work, and what still does]

Work out what to check, in order of likelihood, with the part and the pin to probe for each. Take every connection from the server, never from memory, and say which conclusions are your own inference.`
}

async function copy(text: string, b: HTMLButtonElement, say: (t: string) => void) {
  const was = b.dataset.t ??= b.textContent!
  try { await navigator.clipboard.writeText(text); b.textContent = 'Copied'; say('Copied.') } catch { b.textContent = 'Select and copy it'; say('Could not copy; select the text and copy it.') }
  setTimeout(() => { b.textContent = was }, 1800)
}
const copyButton = (label: string, what: string, text: () => string, say: (t: string) => void) => {
  const b = el('button', 'btn btn-sm', label) as HTMLButtonElement; b.type = 'button'; b.setAttribute('aria-label', what); b.onclick = () => copy(text(), b, say); return b
}

/** Fill the start page's window or the side panel's Agent tab for the board on screen. The client last picked is kept in this browser. */
export function renderAgents(root: HTMLElement, board: { id: string; name: string } | null, say: (t: string) => void) {
  const text = agentPrompt(board), pre = el('pre', 'agc', text); pre.tabIndex = 0; pre.setAttribute('aria-label', 'Prompt')
  const tabs = el('div', 'agt'), body = el('div', 'agb'); tabs.setAttribute('role', 'group'); tabs.setAttribute('aria-label', 'Your agent')
  const show = (a: Agent) => {
    for (const b of tabs.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.id === a.id))
    const ol = el('ol'); for (const s of a.steps) ol.append(el('li', '', s))
    body.replaceChildren()
    if (a.open) { const p = el('p'), l = el('a', '', a.open.text) as HTMLAnchorElement; l.href = a.open.href; l.target = '_blank'; l.rel = 'noopener'; p.append(l); body.append(p) }
    body.append(ol)
    if (a.code) { const c = el('pre', 'agc', a.code), row = el('div', 'agr'); c.tabIndex = 0; row.append(c, copyButton('Copy', `Copy for ${a.name}`, () => a.code!, say)); body.append(row) }
    if (a.note) body.append(el('p', 'm', a.note))
  }
  for (const a of AGENTS) {
    const b = el('button', 'btn btn-sm', a.name) as HTMLButtonElement; b.type = 'button'; b.dataset.id = a.id
    b.onclick = () => { show(a); try { localStorage.setItem('abv-agent', a.id) } catch { /* not kept */ } }; tabs.append(b)
  }
  let last: string | null = null; try { last = localStorage.getItem('abv-agent') } catch { /* none */ }
  const h1 = el('h3', '', '1. Connect it, once'), h2 = el('h3', '', '2. Ask'), row = el('div', 'agr'); row.append(pre, copyButton('Copy prompt', 'Copy the prompt', () => text, say))
  root.replaceChildren(el('p', '', INTRO), h1, tabs, body, h2, row, el('p', 'm', LIMITS))
  show(AGENTS.find(a => a.id === last) ?? AGENTS[0])
}
