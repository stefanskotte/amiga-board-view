import { describe, expect, it } from 'vitest'
import { AGENTS, agentPrompt, MCP_NAME, MCP_URL } from './agents'

describe('connect your agent', () => {
  it('every client gets the one address, and commands that name the server the same', () => {
    expect(new Set(AGENTS.map(a => a.id)).size).toBe(AGENTS.length)
    for (const a of AGENTS) { expect(a.code, a.id).toContain(MCP_URL); expect(a.steps.length).toBeGreaterThan(0); if (a.open) expect(a.open.href).toMatch(/^https:/) }
    for (const id of ['claude-code', 'codex', 'cursor']) expect(AGENTS.find(a => a.id === id)!.code).toContain(MCP_NAME)
    expect(JSON.parse(AGENTS.find(a => a.id === 'cursor')!.code!).mcpServers[MCP_NAME].url).toBe(MCP_URL)
  })
  it('the prompt names the board on screen, or asks for it', () => {
    expect(agentPrompt({ id: 'a600-r2a', name: 'A600 Rev 2A' })).toContain('A600 Rev 2A (board id a600-r2a)'); expect(agentPrompt(null)).toContain('[board and revision]'); expect(agentPrompt(null)).toContain('inference')
  })
})
