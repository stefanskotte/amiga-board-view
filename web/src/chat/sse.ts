/** The data of each server-sent event, whatever way the bytes are cut up. */
export async function* sse(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const rd = body.getReader(), dec = new TextDecoder(); let buf = '', data: string[] = []
  try {
    for (;;) {
      const { done, value } = await rd.read(); buf += done ? dec.decode() + '\n\n' : dec.decode(value, { stream: true })
      let i: number
      while ((i = buf.search(/\r\n|\n|\r(?=[^])/)) >= 0) {   // a lone \r at the very end may be half of \r\n: wait for more
        const l = buf.slice(0, i); buf = buf.slice(i + (buf[i] === '\r' && buf[i + 1] === '\n' ? 2 : 1))
        if (!l) { if (data.length) yield data.join('\n'); data = [] } else if (l.startsWith('data:')) data.push(l.slice(l[5] === ' ' ? 6 : 5))
      }
      if (done) return
    }
  } finally { rd.cancel().catch(() => {}) }
}
