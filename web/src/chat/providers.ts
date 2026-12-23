/** The visitor's own model, called straight from this page with the visitor's own key. Each session keeps its history in
 *  the provider's own form and only ever adds to it: reasoning and signatures must go back exactly as they came. */
import Anthropic from '@anthropic-ai/sdk'
import { sse } from './sse'

export type ProviderId = 'openrouter' | 'anthropic' | 'openai' | 'gemini'
export interface ToolSpec { name: string; description: string; schema: Record<string, unknown> }
export interface Call { id: string; name: string; args: unknown }
export interface Result { id: string; name: string; text: string; error: boolean }
/** tools: run the calls and go on. cut: the reply hit its length limit. refused: the provider declined. */
export type Stop = 'tools' | 'end' | 'cut' | 'refused'
export interface Session {
  /** A question. If the model declines it, it is taken out again with all that followed: left in, it would be declined again. */
  user(text: string): void
  /** One reply. Nothing is added to the history unless it arrived whole. */
  turn(onText: (t: string) => void, signal: AbortSignal): Promise<{ calls: Call[]; stop: Stop }>
  results(rs: Result[]): void
  /** The history as it stands, to keep over a refresh, and putting it back unchanged in a new session of the same model. */
  history(): Kept
  restore(k: Kept): void
}
export interface Kept { asked: number; items: unknown[] }
export interface ModelInfo { id: string; name: string; group: string }
export interface Provider { id: ProviderId; name: string; keys: string; hint: string; prefer: string[]; models(key: string): Promise<ModelInfo[]>; session(key: string, model: string, system: string, tools: ToolSpec[]): Session }

/** What went wrong, in words for the visitor. Never holds the key. */
export class ChatError extends Error { constructor(m: string, readonly status = 0) { super(m) } }
const MAX = 32000
export function explain(status: number, who: string, detail = ''): ChatError {
  const d = detail ? ` ${who} says: “${detail.slice(0, 300)}”` : ''
  if (status === 401 || status === 403) return new ChatError(`${who} did not accept the key, or it may not use this model.${d}`, status)
  if (status === 402) return new ChatError(`There is not enough credit at ${who}, or the key has reached its limit.${d}`, status)
  if (status === 429) return new ChatError(`${who} is limiting this key right now: too many questions, or no credit left.${d}`, status)
  if (status >= 500) return new ChatError(`${who} has a problem at the moment. Try again in a little while.${d}`, status)
  return new ChatError(`${who} could not answer.${d}`, status)
}
const args = (s: string): unknown => { if (!s.trim()) return {}; try { return JSON.parse(s) } catch { return `not JSON: ${s.slice(0, 200)}` } }   // a string fails the tool's own check, and the model is told

async function http(who: string, url: string, key: string, body?: unknown, signal?: AbortSignal): Promise<Response> {
  let r: Response
  try { r = await fetch(url, { method: body ? 'POST' : 'GET', headers: { Authorization: `Bearer ${key}`, ...body ? { 'Content-Type': 'application/json' } : {} }, body: body ? JSON.stringify(body) : undefined, signal, referrerPolicy: 'no-referrer' }) }
  catch (e) { if (signal?.aborted) throw e; throw new ChatError(`Could not reach ${who}. Check your connection, or whether something blocks it.`) }
  if (r.ok) return r
  let d = ''; try { const j = await r.json(); const x = Array.isArray(j) ? j[0] : j; d = x?.error?.message ?? '' } catch { /* no detail */ }
  throw explain(r.status, who, d)
}

// ---- OpenRouter and Gemini: Chat Completions
type Json = Record<string, any>
/** Put a streamed reply together. Unknown fields of a tool call are kept: Gemini signs its calls there. */
export class ChatReply {
  text = ''; finish: string | null = null; calls: Json[] = []; reasoning: Json[] = []; extra: Json | null = null
  add(c: Json) {
    const ch = c.choices?.[0]; if (!ch) return ''
    if (ch.finish_reason) this.finish = ch.finish_reason
    const d = ch.delta ?? {}
    if (d.extra_content) this.extra = d.extra_content
    for (const r of d.reasoning_details ?? []) {
      const l = this.reasoning.at(-1), k = r.type === 'reasoning.text' ? 'text' : r.type === 'reasoning.summary' ? 'summary' : null
      if (l && k && l.type === r.type && l.index === r.index) { const t = (l[k] ?? '') + (r[k] ?? ''); for (const [f, v] of Object.entries(r)) if (v != null) l[f] = v; l[k] = t }
      else this.reasoning.push({ ...r })
    }
    for (const t of d.tool_calls ?? []) {
      let i = t.index ?? (t.id ? this.calls.length : this.calls.length - 1)
      if (t.id && this.calls[i]?.id && this.calls[i].id !== t.id) i = this.calls.length   // Gemini may number every call 0
      const { index: _, function: f, ...rest } = t, o = this.calls[i] ??= { type: 'function', function: { name: '', arguments: '' } }
      for (const [k, v] of Object.entries(rest)) if (v != null) o[k] = v
      if (f?.name) o.function.name = f.name; if (f?.arguments) o.function.arguments += f.arguments
    }
    const s = typeof d.content === 'string' ? d.content : ''; this.text += s; return s
  }
  message(): Json { return { role: 'assistant', content: this.text || null, ...this.calls.length ? { tool_calls: this.calls } : {}, ...this.reasoning.length ? { reasoning_details: this.reasoning } : {}, ...this.extra ? { extra_content: this.extra } : {} } }
}
function chatSession(who: string, base: string, more: Json) {
  return (key: string, model: string, system: string, tools: ToolSpec[]): Session => {
    let asked = 0
    const messages: Json[] = [{ role: 'system', content: system }], T = tools.map(t => ({ type: 'function', function: { name: t.name, description: t.description, parameters: t.schema } }))
    return {
      user: t => { asked = messages.length; messages.push({ role: 'user', content: t }) },
      results: rs => { for (const r of rs) messages.push({ role: 'tool', tool_call_id: r.id, name: r.name, content: r.text }) },
      history: () => ({ asked: asked - 1, items: messages.slice(1) }),
      restore: k => { messages.splice(1, Infinity, ...k.items as Json[]); asked = k.asked + 1 },
      async turn(onText, signal) {
        const r = await http(who, base + '/chat/completions', key, { model, messages, tools: T, stream: true, ...more }, signal), m = new ChatReply()
        for await (const d of sse(r.body!)) {
          if (d === '[DONE]') break
          const c = JSON.parse(d) as Json; if (c.error) throw explain(Number(c.error.code) || 0, who, c.error.message)
          const t = m.add(c); if (t) onText(t)
        }
        if (!m.finish) throw new ChatError(`The answer from ${who} broke off. Ask again.`)
        m.calls = m.calls.filter(Boolean); m.calls.forEach((c, i) => { c.id ??= `call_${messages.length}_${i}` })
        if (!m.text && !m.calls.length && m.finish !== 'content_filter') throw new ChatError(m.finish === 'length' ? 'The model used its whole answer on thinking. Ask something narrower.' : `${who} sent an empty answer. Ask again.`)
        if (m.finish === 'content_filter') { messages.length = asked; return { calls: [], stop: 'refused' } }
        messages.push(m.message())
        const stop: Stop = m.finish === 'length' ? 'cut' : m.calls.length ? 'tools' : 'end'
        return { calls: m.calls.map(c => ({ id: c.id, name: c.function.name, args: args(c.function.arguments) })), stop }
      },
    }
  }
}

// ---- OpenAI: Responses, as its newer models call tools only there. Nothing is stored at OpenAI (store: false).
const openaiSession = (key: string, model: string, system: string, tools: ToolSpec[]): Session => {
  let asked = 0
  const input: Json[] = [], T = tools.map(t => ({ type: 'function', name: t.name, description: t.description, parameters: t.schema, strict: false }))
  return {
    user: t => { asked = input.length; input.push({ role: 'user', content: t }) },
    results: rs => { for (const r of rs) input.push({ type: 'function_call_output', call_id: r.id, output: r.text }) },
    history: () => ({ asked, items: input }),
    restore: k => { input.splice(0, Infinity, ...k.items as Json[]); asked = k.asked },
    async turn(onText, signal) {
      const r = await http('OpenAI', 'https://api.openai.com/v1/responses', key, { model, instructions: system, input, tools: T, stream: true, store: false, max_output_tokens: MAX }, signal)
      const items: Json[] = []; let end: Json | null = null, refused = false
      for await (const d of sse(r.body!)) {
        if (d === '[DONE]') break
        const e = JSON.parse(d) as Json
        if (e.type === 'response.output_text.delta') onText(e.delta)
        else if (e.type === 'response.refusal.delta') { refused = true; onText(e.delta) }
        else if (e.type === 'response.output_item.done') items.push(e.item)
        else if (e.type === 'response.completed' || e.type === 'response.incomplete') end = e.response
        else if (e.type === 'response.failed') throw explain(0, 'OpenAI', e.response?.error?.message)
        else if (e.type === 'error') throw explain(0, 'OpenAI', e.message ?? e.error?.message)
      }
      if (!end) throw new ChatError('The answer from OpenAI broke off. Ask again.')
      if (end.incomplete_details?.reason === 'content_filter') { input.length = asked; return { calls: [], stop: 'refused' } }
      const cut = end.status === 'incomplete', whole = items.filter(x => x.status !== 'incomplete' && x.status !== 'in_progress')
      const calls = whole.filter(x => x.type === 'function_call')
      // a reasoning item may only go back together with what followed it
      let n = whole.length; while (n && whole[n - 1].type === 'reasoning') n--
      input.push(...whole.slice(0, n))
      return { calls: calls.map(c => ({ id: c.call_id, name: c.name, args: args(c.arguments) })), stop: calls.length && !cut ? 'tools' : refused ? 'refused' : cut ? 'cut' : 'end' }
    },
  }
}

// ---- Claude: Anthropic's own SDK
const claude = (key: string) => new Anthropic({ apiKey: key, authToken: null, dangerouslyAllowBrowser: true, logLevel: 'off' })   // the visitor's own key, typed in by them, in their own browser
function claudeError(e: unknown): unknown {
  if (e instanceof Anthropic.APIUserAbortError) return e
  if (e instanceof Anthropic.APIConnectionError) return new ChatError('Could not reach Anthropic. Check your connection, or whether something blocks it.')
  if (e instanceof Anthropic.APIError) { const b = e.error as Json | undefined; return explain(e.status ?? 0, 'Anthropic', b?.error?.message ?? '') }
  return e
}
/** The models whose declined questions Anthropic can pass to another model in the same call. */
const FALLBACK = /^claude-(opus-5|sonnet-5-[56]|fable-5)/
/** The models that take adaptive thinking and an effort. */
const THINKS = /^claude-(opus|sonnet|haiku|fable|mythos)-5|^claude-(opus|sonnet)-4-[6-9]/
const claudeSession = (key: string, model: string, system: string, tools: ToolSpec[]): Session => {
  let asked = 0
  const c = claude(key), messages: Anthropic.Beta.BetaMessageParam[] = []
  const T = tools.map(t => ({ name: t.name, description: t.description, input_schema: t.schema as Anthropic.Beta.BetaTool.InputSchema, eager_input_streaming: true }))   // every input is checked against its schema before it is used (ask in mcp/tools.ts)
  return {
    user: t => { asked = messages.length; messages.push({ role: 'user', content: t }) },
    results: rs => { messages.push({ role: 'user', content: rs.map(r => ({ type: 'tool_result' as const, tool_use_id: r.id, content: r.text, is_error: r.error })) }) },
    history: () => ({ asked, items: messages }),
    restore: k => { messages.splice(0, Infinity, ...k.items as Anthropic.Beta.BetaMessageParam[]); asked = k.asked },
    async turn(onText, signal) {
      try {
        const s = c.beta.messages.stream({ model, max_tokens: MAX, system, messages, tools: T, cache_control: { type: 'ephemeral' }, ...THINKS.test(model) ? { thinking: { type: 'adaptive' as const }, output_config: { effort: 'medium' as const } } : {}, ...FALLBACK.test(model) ? { betas: ['server-side-fallback-2026-07-01'], fallbacks: 'default' as const } : {} }, { signal })
        s.on('text', t => onText(t))
        const m = await s.finalMessage()
        if (m.stop_reason === 'refusal') { messages.length = asked; return { calls: [], stop: 'refused' } }
        // another model took over partway: what the first one thought and called does not go back, and its calls are not run
        const over = m.content.map(b => b.type as string).lastIndexOf('fallback'), content = m.content.filter((b, i) => i >= over || !['thinking', 'redacted_thinking', 'connector_text', 'tool_use'].includes(b.type))
        if (content.length) messages.push({ role: 'assistant', content: content as Anthropic.Beta.BetaContentBlockParam[] })
        const calls = content.flatMap(b => b.type === 'tool_use' ? [{ id: b.id, name: b.name, args: b.input }] : [])
        return { calls, stop: m.stop_reason === 'max_tokens' || m.stop_reason === 'model_context_window_exceeded' ? 'cut' : calls.length ? 'tools' : 'end' }
      } catch (e) { throw claudeError(e) }
    },
  }
}

const list = async (who: string, url: string, key: string): Promise<Json[]> => (await (await http(who, url, key)).json()).data ?? []
const MAKERS: Record<string, string> = { anthropic: 'Claude', openai: 'OpenAI', google: 'Gemini' }
const GEMINI = 'https://generativelanguage.googleapis.com/v1beta/openai'
export const PROVIDERS: Provider[] = [
  { id: 'openrouter', name: 'OpenRouter', keys: 'https://openrouter.ai/settings/keys', hint: 'One account for Claude, GPT, Gemini and others. Sign in, no key to copy; you pay OpenRouter for what you use.', prefer: ['anthropic/claude-opus-5.6', 'openai/gpt-6.2-sol'],
    async models(key) {
      const m = (await list('OpenRouter', 'https://openrouter.ai/api/v1/models?supported_parameters=tools', key)).filter(x => !/:batch$/.test(x.id) && (x.architecture?.output_modalities ?? ['text']).join() === 'text')
      const rank = (g: string) => { const i = Object.values(MAKERS).indexOf(g); return i < 0 ? 9 : i }
      return m.sort((a, b) => b.created - a.created).map(x => { const k = String(x.id).split('/')[0].replace('~', ''); return { id: x.id, name: String(x.name).replace(/^[^:]+: /, ''), group: MAKERS[k] ?? k } }).sort((a, b) => rank(a.group) - rank(b.group) || a.group.localeCompare(b.group))
    }, session: chatSession('OpenRouter', 'https://openrouter.ai/api/v1', { max_tokens: 16000 }) },
  { id: 'anthropic', name: 'Claude', keys: 'https://platform.claude.com/settings/keys', hint: 'An API key from the Claude Console. Max, Ultra and Team plans include monthly API credits you can claim; a Claude subscription itself cannot be used here.', prefer: ['claude-opus-5-6'],
    async models(key) { try { const out: ModelInfo[] = []; for await (const m of claude(key).models.list({ limit: 100 })) out.push({ id: m.id, name: m.display_name, group: 'Claude' }); return out } catch (e) { throw claudeError(e) } }, session: claudeSession },
  { id: 'openai', name: 'OpenAI', keys: 'https://platform.openai.com/api-keys', hint: 'An API key from OpenAI’s platform. A ChatGPT subscription cannot be used here.', prefer: ['gpt-6.2-sol', 'gpt-6.1-sol', 'gpt-5.6-terra'],
    async models(key) { return (await list('OpenAI', 'https://api.openai.com/v1/models', key)).filter(m => /^gpt-[5-9]/.test(m.id) && !/audio|image|realtime|transcribe|tts|search|live|translate/.test(m.id)).sort((a, b) => b.created - a.created).map(m => ({ id: m.id, name: m.id, group: 'OpenAI' })) }, session: openaiSession },
  { id: 'gemini', name: 'Gemini', keys: 'https://aistudio.google.com/apikey', hint: 'An API key from Google AI Studio.', prefer: ['models/gemini-4-neon', 'gemini-4-neon', 'models/gemini-3.8-flash', 'gemini-3.8-flash'],
    async models(key) { return (await list('Google', GEMINI + '/models', key)).filter(m => /gemini-\d/.test(m.id) && !/image|tts|audio|live|embedding|computer|robotics/.test(m.id)).map(m => ({ id: m.id, name: m.display_name ?? String(m.id).replace('models/', ''), group: 'Gemini' })) }, session: chatSession('Google', GEMINI, {}) },
]
export const provider = (id: string | null) => PROVIDERS.find(p => p.id === id)
