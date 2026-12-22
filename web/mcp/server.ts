/** The MCP server: the board questions (tools.ts) and what it tells the agent. */
import { McpServer } from '@modelcontextprotocol/server'
import * as z from 'zod/v4'
import { AskError } from './board'
import { boardTools, INSTRUCTIONS, type Out, type Source, type Tool } from './tools'

const readOnly = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false }
const answer = (o: Out) => ({ content: [{ type: 'text' as const, text: JSON.stringify(o) }], structuredContent: o })
/** A question that cannot be answered as asked comes back as the tool's error text, so the agent can ask better. */
const asking = async (f: () => Promise<Out>) => {
  try { return answer(await f()) } catch (e) { if (e instanceof AskError) return { content: [{ type: 'text' as const, text: e.message }], isError: true }; throw e }
}

export function buildServer(src: Source, tools: Tool[] = boardTools(src)): McpServer {
  const s = new McpServer({ name: 'amiga-board-view', title: 'Amiga Board View', version: '1.0.0', websiteUrl: 'https://amigainfo.com/' }, { instructions: INSTRUCTIONS })
  for (const t of tools) s.registerTool(t.name, { title: t.title, description: t.description, inputSchema: t.inputSchema, outputSchema: t.outputSchema, annotations: readOnly }, async a => asking(() => t.run(a)))

  s.registerPrompt('diagnose_fault', {
    title: 'Find a fault', description: 'Work out what to check for a fault on an Amiga board',
    argsSchema: z.object({ board: z.string().describe('Board and revision, such as "A600 Rev 2A"'), symptom: z.string().describe('What does not work, and what still does') }),
  }, a => ({ messages: [{ role: 'user', content: { type: 'text', text: `My ${a.board} has this fault: ${a.symptom}\n\nUse the Amiga Board View tools to work out what to check: the whole way from the fault to its chip, in order, with the pin to probe for each. Take every connection from the tools and say which parts are your inference.` } }] }))
  return s
}
