/** Ask real models repair questions about the boards and mark the answers against the netlist. Costs tokens, so it is run
 *  by hand, never in CI. Needs dist/ (tools/build.py). From the repository's root:
 *    node web/eval/run.mjs                     the written questions (cases.json)
 *    node web/eval/run.mjs --board <id>        every question on a board, also those made from its netlist; --board all
 *      --record                                and note it in tried.json, which every board must be in
 *    node web/eval/run.mjs --ready <id>        what the agent has to go on for a board and what it lacks; no model
 *    node web/eval/run.mjs --volts <id>        the voltage expected on every signal that has one, and why; no model
 *    node web/eval/run.mjs --list              every question as JSON; no model
 *  --via claude (default): through Claude Code and its sign-in. --via openrouter: with OPENROUTER_API_KEY from the environment.
 *  --model M, --only id,id, --at-once 4, --out build/eval/x.json */
import { parseArgs } from 'node:util'
import { runnerImport } from 'vite'
const text = d => ({ type: 'string', default: d }), flag = { type: 'boolean', default: false }, ids = s => s.split(',').filter(Boolean)
const { values: v } = parseArgs({ options: { via: text('claude'), model: text('opus'), only: text(''), board: text(''), ready: { type: 'string' }, volts: { type: 'string' }, list: flag, record: flag, 'at-once': text('4'), out: { type: 'string' } } })
if (v.via !== 'claude' && v.via !== 'openrouter') throw new Error('--via claude or --via openrouter')
const { module: m } = await runnerImport(new URL('./run.ts', import.meta.url).pathname, { root: new URL('..', import.meta.url).pathname, configFile: false, logLevel: 'error' })
const print = o => new Promise(ok => process.stdout.write(JSON.stringify(o, null, 1) + '\n', ok))
if (v.list) { await print(await m.everything()); process.exit(0) }
if (v.volts != null) { await print(await m.volts(v.volts === 'all' ? [] : ids(v.volts))); process.exit(0) }
if (v.ready != null) { await print(await m.report(v.ready === 'all' ? [] : ids(v.ready))); process.exit(0) }
process.exit(await m.main({ via: v.via, model: v.model, only: ids(v.only), boards: ids(v.board), record: v.record, at_once: Number(v['at-once']) || 1, out: v.out ?? `build/eval/${v.model.replace(/[^\w.-]/g, '_')}.json` }))
