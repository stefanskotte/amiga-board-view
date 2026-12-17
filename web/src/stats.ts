/** Visit counts on the public site, with Plausible: no cookies, nothing that identifies a visitor.
 * Never in the offline file (it must work with no network) or on a local copy or test server. */
const SCRIPT = 'https://plausible.kostmemo.dk/js/pa-3Vk7UgI9D772fn0Rr_yut.js'
const OFF = 'plausible_ignore'   // Plausible's own "don't count this browser" switch
const SEEN = 'abv-stats-seen'
/** Only this project's own site: copies, previews and local servers count nothing and send nothing. */
const HOSTS = ['amigainfo.com', 'www.amigainfo.com', 'amiga-board-view.vercel.app']

export function statsWanted(loc: { protocol: string; hostname: string }, offline: boolean, ignore: string | null): boolean {
  return !offline && loc.protocol === 'https:' && HOSTS.includes(loc.hostname) && ignore !== 'true'
}

const ls = () => { try { return localStorage } catch { return null } }

/** Start counting and, the first time, say so once in a short note at the foot of the board, to dismiss or opt out. */
export function startStats(offline: boolean) {
  const s = ls()
  if (!statsWanted(location, offline, s?.getItem(OFF) ?? null)) return
  const w = window as unknown as { plausible?: ((...a: unknown[]) => void) & { q?: unknown[]; o?: unknown; init?: (o?: unknown) => void } }
  w.plausible = w.plausible || Object.assign((...a: unknown[]) => { (w.plausible!.q = w.plausible!.q || []).push(a) }, {})
  w.plausible.init = w.plausible.init || ((o?: unknown) => { w.plausible!.o = o || {} })
  w.plausible.init()
  const sc = document.createElement('script'); sc.async = true; sc.src = SCRIPT; document.head.append(sc)
  if (!s || s.getItem(SEEN)) return   // where nothing can be remembered, a note on every visit would only nag
  const n = document.createElement('section'); n.id = 'statsn'; n.setAttribute('aria-label', 'Visit counting')
  n.innerHTML = '<span>This site counts visits with Plausible. No cookies, and nothing that identifies you.</span>'
  const ok = document.createElement('button'); ok.className = 'btn btn-sm'; ok.textContent = 'OK'
  const no = document.createElement('button'); no.className = 'btn btn-sm btn-ghost'; no.textContent = "Don't count me"
  const close = () => { s?.setItem(SEEN, '1'); n.remove() }
  ok.onclick = close
  no.onclick = () => { s?.setItem(OFF, 'true'); close() }
  n.append(ok, no); (document.getElementById('v') ?? document.body).append(n)   // once, at the board's foot, like its copper note
}
