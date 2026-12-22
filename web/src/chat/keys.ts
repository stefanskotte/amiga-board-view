/** The visitor's keys: in this tab only, or in this browser when they ask for that. And OpenRouter's sign-in (OAuth with
 *  PKCE): it sends the browser away and back with a code that only this tab can turn into a key. */
export interface Box { getItem(k: string): string | null; setItem(k: string, v: string): void; removeItem(k: string): void }
const K = (p: string) => 'abv-key-' + p, PENDING = 'abv-or-signin'

export class Keys {
  constructor(private tab: Box, private browser: Box) {}
  get(p: string) { return this.tab.getItem(K(p)) ?? this.browser.getItem(K(p)) }
  remembered(p: string) { return this.browser.getItem(K(p)) != null }
  set(p: string, key: string, remember: boolean) { this.forget(p); (remember ? this.browser : this.tab).setItem(K(p), key) }
  forget(p: string) { this.tab.removeItem(K(p)); this.browser.removeItem(K(p)) }
}

const b64 = (b: Uint8Array) => btoa(String.fromCharCode(...b)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
const random = () => b64(crypto.getRandomValues(new Uint8Array(32)))
export interface Pending { verifier: string; state: string; hash: string; remember: boolean }
/** Where to send the browser to sign in. The key is suggested a small limit and an end date; the visitor can change both there. */
export async function signInUrl(page: URL, remember: boolean, tab: Box): Promise<string> {
  const verifier = random(), state = random(), back = new URL(page.pathname, page.origin)
  tab.setItem(PENDING, JSON.stringify({ verifier, state, hash: page.hash, remember } satisfies Pending))
  const q = new URLSearchParams({ callback_url: back.href, code_challenge: b64(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(verifier)))), code_challenge_method: 'S256', state, key_label: 'Amiga Board View', limit: '5', expiration: remember ? '30-days' : '1-day' })
  return 'https://openrouter.ai/auth?' + q
}
/** Called before anything reads the address: takes the code out of it and puts the board back. Null when nobody was signing in. */
export function takeReturn(page: URL, tab: Box): { hash: string; code: string | null; pending: Pending } | null {
  const raw = tab.getItem(PENDING); if (!raw) return null
  tab.removeItem(PENDING)
  let p: Pending; try { p = JSON.parse(raw) } catch { return null }
  const code = page.searchParams.get('code')
  if (!code && !page.searchParams.has('error')) return null   // came back another way, without having finished
  return { hash: p.hash, code: code && page.searchParams.get('state') === p.state ? code : null, pending: p }
}
export async function exchange(code: string, verifier: string): Promise<string> {
  const r = await fetch('https://openrouter.ai/api/v1/auth/keys', { method: 'POST', headers: { 'Content-Type': 'application/json' }, referrerPolicy: 'no-referrer', body: JSON.stringify({ code, code_verifier: verifier, code_challenge_method: 'S256' }) })
  const j = r.ok ? await r.json() : null
  if (typeof j?.key !== 'string') throw new Error(`OpenRouter did not finish the sign-in (HTTP ${r.status}).`)
  return j.key
}
