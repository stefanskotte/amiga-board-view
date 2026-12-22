"""Serve dist/ on a free local port as the live site does, with the headers of dist/vercel.json. For the browser checks."""
import functools, http.server, json, os, threading

class Site(http.server.SimpleHTTPRequestHandler):
    rules = []
    def log_message(self, *a): pass
    def end_headers(self):
        path = self.path.partition('?')[0]
        for r in self.rules:
            if r['source'] == path:
                for h in r['headers']: self.send_header(h['key'], h['value'])
        super().end_headers()

def serve(dist, rules=True):
    """rules=False leaves the headers out: Playwright's wait_for_function cannot run under them."""
    with open(os.path.join(dist, 'vercel.json')) as f: h = type('H', (Site,), {'rules': json.load(f).get('headers', []) if rules else []})
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(h, directory=dist))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{s.server_address[1]}/'
