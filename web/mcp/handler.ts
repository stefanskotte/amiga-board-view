/** The Vercel function behind amigainfo.com/mcp (tools/build.py puts it at dist/api/mcp.mjs, the boards beside it).
 *  Keeps nothing between questions and logs nothing about them. */
import { readFile } from 'node:fs/promises'
import { createMcpHandler } from '@modelcontextprotocol/server'
import type { Model } from '../src/model'
import type { BoardMeta } from '../src/types'
import { fromSlim } from './board'
import { buildServer } from './server'
import type { Source } from './tools'

/** Boards from a folder of slim files, each read once. Ids come from the index only, never from a question. */
export function folder(dir: URL): Source {
  const read = async (f: string) => JSON.parse(await readFile(new URL(f, dir), 'utf8'))
  let index: Promise<BoardMeta[]> | undefined
  const boards = new Map<string, Promise<Model>>()
  return {
    index: () => index ??= read('index.json'),
    board: id => { let b = boards.get(id); if (!b) boards.set(id, b = read(id + '.json').then(fromSlim)); return b },
  }
}
export function serve(src: Source) {
  const mcp = createMcpHandler(() => buildServer(src))
  return { async fetch(req: Request): Promise<Response> {
    // someone who opens the address in a browser gets the page that explains it
    if (req.method === 'GET' && req.headers.get('accept')?.includes('text/html')) return new Response(null, { status: 302, headers: { location: '/#connect' } })
    return mcp.fetch(req)
  } }
}
export default serve(folder(new URL('./_data/', import.meta.url)))
