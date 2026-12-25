/** Asks a real model the questions in cases.json, with the chat's own instructions and lookups, and marks the answers.
 *  Started by run.mjs. Nothing here is part of the site. */
import { voltages } from '../src/volts'
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { createServer } from 'node:http'
import type { AddressInfo } from 'node:net'
import { createInterface } from 'node:readline'
import { createMcpHandler } from '@modelcontextprotocol/server'
import { folder } from '../mcp/handler'
import { buildServer } from '../mcp/server'
import type { Tool } from '../mcp/tools'
import { answer, chatTools, specs, SYSTEM, viewerNote, type Host } from '../src/chat/agent'
import { notesFor, notesText } from '../src/chat/notes'
import { provider } from '../src/chat/providers'
import type { Model } from '../src/model'
import type { BoardMeta } from '../src/types'
import { questions, readiness } from './auto'
import { grade, type Case, type Mark, type Other } from './grade'

export interface Options { via: 'claude' | 'openrouter'; model: string; only: string[]; boards: string[]; at_once: number; out: string; record: boolean }
type Talk = { ask(q: string): Promise<string>; end(): void }
const root = new URL('../../', import.meta.url), src = folder(new URL('dist/api/_data/', root))

const written = () => JSON.parse(readFileSync(new URL('web/eval/cases.json', root), 'utf8')) as Case[]
/** Every question: the written ones, and those made from each board. */
export async function everything(): Promise<Case[]> { return [...written(), ...(await Promise.all((await src.index()).map(async b => questions(await src.board(b.id), b.id)))).flat()] }
/** What the agent has to go on, board by board. */
export async function report(ids: string[]) {
  const index = await src.index(), odd = ids.filter(i => !index.some(b => b.id === i)); if (odd.length) throw new Error(`No board ${odd.join(', ')} in dist/: run tools/build.py`)
  return Promise.all(index.filter(b => !ids.length || ids.includes(b.id)).map(async b => ({ id: b.id, ...readiness(await src.board(b.id), !!b.schematic) })))
}
/** The voltage expected on every signal that has one, board by board, as data (tests/test_volts.py) and to read through. */
export async function volts(ids: string[]) {
  return Object.fromEntries(await Promise.all((await src.index()).filter(b => !ids.length || ids.includes(b.id)).map(async b => {
    const m = await src.board(b.id); return [b.id, [...voltages(m)].map(([n, v]) => ({ net: m.data.nets[n], ...v, v: +v.v.toFixed(3) }))]
  })))
}
/** Which boards a real model has been tried on, and how that went: tests/test_agent.py wants every board in here. */
const TRIED = new URL('web/eval/tried.json', root)

/** The chat's tools on one open board, with a record of what they returned. */
function bench(boards: BoardMeta[], meta: BoardMeta, model: Model) {
  const log: string[] = [], calls: string[] = [], far = new Map<string, string[]>()   // far: what was returned about each other board
  const host: Host = { boards: () => boards, open: () => ({ meta, model, part: null, pin: null, signals: [] }), notes: () => null, show: () => '', say: () => {} }
  const tools: Tool[] = chatTools(host, src).map(t => ({ ...t, run: async a => { calls.push(t.name); try { const r = await t.run(a), s = JSON.stringify(r), id = (r as { board?: { id?: string } }).board?.id; log.push(s); if (id && id !== meta.id) far.set(id, [...far.get(id) ?? [], s]); return r } catch (e) { log.push((e as Error).message); throw e } } }))
  const others = (): Promise<Other[]> => Promise.all([...far].map(async ([id, l]) => ({ id, m: await src.board(id), seen: l.join('\n') })))
  return { host, tools, log, calls, others }
}

/** Through Claude Code and its own sign-in: our instructions, our tools and nothing else of it. */
function claude(model: string, tools: Tool[]): Talk {
  const mcp = createMcpHandler(() => buildServer(src, tools))
  const web = createServer(async (q, r) => {
    const body: Buffer[] = []; for await (const c of q) body.push(c as Buffer)
    const a = await mcp.fetch(new Request(`http://127.0.0.1${q.url}`, { method: q.method, headers: q.headers as Record<string, string>, body: body.length ? Buffer.concat(body) : undefined }))
    r.writeHead(a.status, Object.fromEntries(a.headers)); r.end(Buffer.from(await a.arrayBuffer()))
  })
  const up = new Promise<void>(ok => web.listen(0, '127.0.0.1', ok))
  let child: ReturnType<typeof spawn> | undefined, waiting: { ok(t: string): void; no(e: Error): void } | null = null, err = ''
  const start = async () => {
    await up
    const url = `http://127.0.0.1:${(web.address() as AddressInfo).port}/mcp`, env = { ...process.env }; delete env.CLAUDECODE
    child = spawn('claude', ['-p', '--model', model, '--system-prompt', SYSTEM, '--tools', '', '--strict-mcp-config', '--mcp-config', JSON.stringify({ mcpServers: { board: { type: 'http', url } } }), '--allowedTools', 'mcp__board', '--setting-sources', '', '--no-session-persistence', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose'],
      { env, cwd: '/tmp', stdio: ['pipe', 'pipe', 'pipe'] })
    child.stderr!.on('data', d => { err += d })
    child.on('exit', c => { waiting?.no(new Error(`claude stopped (${c}): ${err.slice(-300)}`)); waiting = null })
    createInterface({ input: child.stdout! }).on('line', l => {
      let e: { type?: string; is_error?: boolean; result?: string }; try { e = JSON.parse(l) } catch { return }
      if (e.type !== 'result') return
      if (e.is_error) waiting?.no(new Error(e.result ?? 'error')); else waiting?.ok(e.result ?? ''); waiting = null
    })
  }
  const ready = start()
  return {
    async ask(q) { await ready; return new Promise((ok, no) => { waiting = { ok, no }; child!.stdin!.write(JSON.stringify({ type: 'user', message: { role: 'user', content: q } }) + '\n') }) },
    end() { waiting = null; child?.stdin?.end(); child?.kill(); web.close(); web.closeAllConnections() },
  }
}
/** Exactly as the chat does it, with a key from the environment. */
function openrouter(model: string, tools: Tool[]): Talk {
  const key = process.env.OPENROUTER_API_KEY; if (!key) throw new Error('Set OPENROUTER_API_KEY in the environment first.')
  const s = provider('openrouter')!.session(key, model, SYSTEM, specs(tools))
  return { async ask(q) { let text = ''; s.user(q); const stop = await answer(s, tools, { turn: () => { text = '' }, text: t => { text += t }, tool: () => {} }, new AbortController().signal); if (stop !== 'end') throw new Error(`stopped: ${stop}`); return text }, end() {} }
}

export async function main(o: Options): Promise<number> {
  const picked = o.boards.length || o.only.length, all = await everything(), boards = await src.index()
  const cases = picked ? all.filter(c => o.only.includes(c.id) || o.boards.includes(c.board) || o.boards.includes('all')) : written()
  if (!cases.length) throw new Error('No such question or board. See --list.')
  const talks: { id: string; turns: { say: string; text: string; marks: Mark[]; calls: string[]; seconds: number }[]; error?: string }[] = []
  const queue = [...cases]
  await Promise.all(Array.from({ length: o.at_once }, async () => {
    for (let c = queue.shift(); c; c = queue.shift()) {
      const meta = boards.find(b => b.id === c!.board)!, model = await src.board(c.board), b = bench(boards, meta, model), r: (typeof talks)[number] = { id: c.id, turns: [] }; talks.push(r)
      let talk: Talk | undefined
      try {
        talk = (o.via === 'claude' ? claude : openrouter)(o.model, b.tools)
        const set = { id: 'mine', title: 'My notes', created: 0, notes: [], deleted: {}, extra: [] }
        const notes = c.notes ? notesText(c.notes.map((n, i) => [{ ...n, id: String(i), t: Date.now() - i * 6e4 }, set]), 'mine', c.board, model).text : null; let told = ''; if (notes) b.log.push(notes)
        for (const t of c.turns) {
          const add = notesFor(notes, told); if (add) told = add
          const from = b.calls.length, t0 = Date.now(), text = await talk.ask(`${viewerNote(b.host.open())}\n${add ? add + '\n' : ''}${t.say}`)
          b.log.push(t.say)
          r.turns.push({ say: t.say, text, marks: grade(text, t, model, b.log.join('\n'), await b.others()), calls: b.calls.slice(from), seconds: Math.round((Date.now() - t0) / 1000) })
        }
      } catch (e) { r.error = (e as Error).message } finally { talk?.end() }
      const bad = r.turns.flatMap((t, i) => t.marks.filter(m => !m.ok).map(m => `${i + 1}: ${m.what}`)); console.log(`${r.error || bad.length ? 'FAIL' : 'ok  '} ${c.id}${r.error ? ` (${r.error})` : ''}${bad.length ? `\n       ${bad.join('\n       ')}` : ''}`)
    }
  }))
  talks.sort((a, b) => cases.findIndex(c => c.id === a.id) - cases.findIndex(c => c.id === b.id))
  const marks = talks.flatMap(t => t.turns.flatMap(x => x.marks)), good = marks.filter(m => m.ok).length, clean = talks.filter(t => !t.error && t.turns.every(x => x.marks.every(m => m.ok))).length
  console.log(`${o.model} via ${o.via}: ${clean} of ${talks.length} questions without a fault, ${good} of ${marks.length} checks, ${talks.filter(t => t.error).length} not answered`)
  mkdirSync(new URL('.', new URL(o.out, root)), { recursive: true }); writeFileSync(new URL(o.out, root), JSON.stringify({ model: o.model, via: o.via, clean, good, checks: marks.length, talks }, null, 1)); console.log(`Answers: ${o.out}`)
  if (o.record) {
    const tried = JSON.parse(readFileSync(TRIED, 'utf8')) as Record<string, object>, date = new Date().toISOString().slice(0, 10)
    for (const b of boards) {
      const mine = talks.filter(t => cases.find(c => c.id === t.id)!.board === b.id), asked = all.filter(c => c.board === b.id).length
      if (mine.length < asked || mine.some(t => t.error)) continue   // only a board that was asked everything
      tried[b.id] = { date, model: o.model, questions: mine.length, without_a_fault: mine.filter(t => t.turns.every(x => x.marks.every(m => m.ok))).length }
    }
    writeFileSync(TRIED, JSON.stringify(Object.fromEntries(boards.filter(b => tried[b.id]).map(b => [b.id, tried[b.id]])), null, 1) + '\n')
  }
  return clean === talks.length ? 0 : 1
}
