/** Copy picture (More menu): the 2D or 3D view as drawn, highlights included, as a PNG on the clipboard, or saved as a
 *  file where the browser has no clipboard for pictures or refuses (some browsers from file://). */

/** board-part.png, else board-signal.png with the newest followed signal, else board.png; -3d for the 3D view. */
export function pictureName(board: string, part: string | null, signals: string[], d3 = false) {
  const safe = (s: string) => s.replace(/[^A-Za-z0-9._+-]+/g, '_')
  const what = part ?? signals[0]
  return [board, what, d3 ? '3d' : ''].filter(Boolean).map(safe).join('-') + '.png'
}

export interface PictureEnv {
  clipboard?: { write(items: unknown[]): Promise<void> }
  Item?: new (items: Record<string, Promise<Blob>>) => unknown
  save(b: Blob, name: string): void
}
/** The browser's clipboard, and a download for saving. */
export const browserEnv = (): PictureEnv => {
  const cb = (navigator as { clipboard?: Clipboard }).clipboard   // missing where the page is not a secure context
  return {
    clipboard: typeof cb?.write === 'function' ? cb as unknown as PictureEnv['clipboard'] : undefined,
    Item: (globalThis as unknown as { ClipboardItem?: PictureEnv['Item'] }).ClipboardItem,
    save: (b, name) => { const a = document.createElement('a'), u = URL.createObjectURL(b); a.href = u; a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 10000) },
  }
}
/** Put the picture on the clipboard, or save it as a file. The clipboard is written at once with the picture still being
 *  made (Safari asks for that, inside the click). */
export async function copyPicture(png: Promise<Blob>, name: string, env: PictureEnv): Promise<'copied' | 'saved'> {
  if (env.clipboard && env.Item) {
    try { await env.clipboard.write([new env.Item({ 'image/png': png })]); return 'copied' } catch { /* refused: save it instead */ }
  }
  env.save(await png, name); return 'saved'
}
/** A canvas as a PNG. */
export const pngOf = (c: HTMLCanvasElement) => new Promise<Blob>((ok, no) => c.toBlob(b => b ? ok(b) : no(new Error('no picture')), 'image/png'))
