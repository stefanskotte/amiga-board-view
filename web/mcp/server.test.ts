import { Client, StreamableHTTPClientTransport } from '@modelcontextprotocol/client'
import { describe, expect, it } from 'vitest'
import { fixture } from '../src/fixture'
import { buildModel } from '../src/model'
import type { BoardMeta } from '../src/types'
import { createMcpHandler } from '@modelcontextprotocol/server'
import { chatTools } from '../src/chat/agent'
import { serve } from './handler'
import { buildServer } from './server'

const meta = { id: 'fx', name: 'Fixture Rev 1', kind: 'Test', credit: 'me', licence: 'CC0', licence_url: '', source_url: 'https://example.com', schematic_url: null, note: null, bytes: 1 } as BoardMeta
const h = serve({ index: async () => [meta, { ...meta, id: 'fx2', name: 'Fixture Rev 2' }], board: async () => buildModel(fixture) })
async function connect(mode: 'legacy' | 'modern') {
  const c = new Client({ name: 't', version: '1' }, mode === 'modern' ? { versionNegotiation: { mode: { pin: '2026-07-28' } } } : {})
  await c.connect(new StreamableHTTPClientTransport(new URL('http://test.local/mcp'), { fetch: (u, i) => h.fetch(new Request(u, i)) }))
  return c
}
describe.each(['legacy', 'modern'] as const)('over HTTP, %s client', mode => {
  it('lists read-only tools, the prompt and the instructions', async () => {
    const c = await connect(mode), { tools } = await c.listTools()
    expect(tools.map(t => t.name).sort()).toEqual(['compare_paths', 'get_part', 'get_signal', 'list_boards', 'search_board', 'trace_signal'])
    expect(tools.every(t => t.annotations?.readOnlyHint)).toBe(true); expect(c.getInstructions()).toContain('Never state one from memory')
    expect((await c.listPrompts()).prompts.map(p => p.name)).toEqual(['diagnose_fault'])
    const p = await c.getPrompt({ name: 'diagnose_fault', arguments: { board: 'A600', symptom: 'no RGB' } }); expect(JSON.stringify(p)).toContain('no RGB')
  })
  it('answers every tool with the board, its source and licence, and matching text', async () => {
    const c = await connect(mode)
    const calls: [string, Record<string, unknown>][] = [['search_board', { board: 'fx', query: 'R5' }], ['get_part', { board: 'fx', part: 'u1' }], ['get_signal', { board: 'fx', signal: 'A1' }], ['trace_signal', { board: 'fx', from: 'U1.1' }], ['compare_paths', { board: 'fx', dead: ['U1.1'], working: ['U1.2'] }]]
    for (const [name, args] of calls) {
      const r = await c.callTool({ name, arguments: args }), o = r.structuredContent as { board: object }
      expect(r.isError, name + JSON.stringify(r.content)).toBeFalsy(); expect(o.board).toMatchObject({ id: 'fx', source: 'me', licence: 'CC0' }); expect(JSON.parse((r.content as { text: string }[])[0].text)).toEqual(o)
    }
    expect(((await c.callTool({ name: 'list_boards', arguments: {} })).structuredContent as { boards: object[] }).boards).toHaveLength(2)
  })
  it('an unclear board, an unknown part and an unknown pin come back as text the agent can act on', async () => {
    const c = await connect(mode), say = async (name: string, args: Record<string, unknown>) => { const r = await c.callTool({ name, arguments: args }); return [r.isError, (r.content as { text: string }[])[0].text] }
    expect(await say('get_part', { board: 'Fixture', part: 'U1' })).toEqual([true, expect.stringContaining('which revision')])
    expect(await say('get_part', { board: 'fx', part: 'U99' })).toEqual([true, expect.stringContaining('no part')])
    expect(await say('get_signal', { board: 'fx', signal: 'R5.2' })).toEqual([true, expect.stringContaining('not proof')])
  })
})
it('a browser is sent to the page that explains it', async () => {
  const r = await h.fetch(new Request('http://test.local/mcp', { headers: { accept: 'text/html' } })); expect([r.status, r.headers.get('location')]).toEqual([302, '/#connect'])
})
it('the chat’s own tool answers over MCP too, as web/eval asks it', async () => {
  const src = { index: async () => [meta], board: async () => buildModel(fixture) }, model = buildModel(fixture)
  const tools = chatTools({ boards: () => [meta], open: () => ({ meta, model, part: null, pin: null, signals: [] }), notes: () => null, show: () => '', say: () => {} }, src), x = createMcpHandler(() => buildServer(src, tools))
  const c = new Client({ name: 't', version: '1' }); await c.connect(new StreamableHTTPClientTransport(new URL('http://test.local/mcp'), { fetch: (u, i) => x.fetch(new Request(u, i)) })); await c.listTools()
  expect((await c.callTool({ name: 'show_on_board', arguments: { board: 'fx', part: 'U1' } })).structuredContent).toEqual({ shown: true, board: 'fx' })
})
