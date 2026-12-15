"""Open the built viewer in headless Chrome and check that every pad resolves to its own signal.
Usage: test_viewer.py           (opens dist/index.html from file://)
       test_viewer.py --serve   (serves dist/ over http on a free port, as the live site does)
       test_viewer.py URL"""
import os,sys,threading,functools,http.server
from playwright.sync_api import sync_playwright
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); os.makedirs(R+'/build/shots',exist_ok=True)
PADS="""()=>{let ok=0,bad=[];for(const s of [0,1]){setSide(s);for(const o of B.P)for(const d of o.pads){if(d.L!=2&&d.L!=s)continue;k=.6;ox=W/2-d.x*k*sx();oy=H/2-d.y*k;const h=hit(W/2,H/2);if(h&&h.net==d.net)ok++;else bad.push(o.ref+'.'+d.n)}}setSide(0);fit();return [B.name,ok,bad]}"""
fail=[]; srv=None
if len(sys.argv)>1 and sys.argv[1]=='--serve':
    srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(http.server.SimpleHTTPRequestHandler,directory=R+'/dist'))
    threading.Thread(target=srv.serve_forever,daemon=True).start(); URL=f'http://127.0.0.1:{srv.server_address[1]}/'
else: URL=sys.argv[1] if len(sys.argv)>1 else 'file://'+R+'/dist/index.html'
print('testing',URL)
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome'); g=b.new_page(viewport={'width':1400,'height':860}); err=[]
    g.on('pageerror',lambda e:err.append(str(e))); g.on('console',lambda m:err.append(m.text) if m.type=='error' else None)
    g.goto(URL); g.wait_for_timeout(1000)
    for i in range(g.evaluate('BOARDS.length')):
        g.select_option('#b',str(i)); g.wait_for_timeout(400); n,ok,bad=g.evaluate(PADS); g.wait_for_timeout(300); g.screenshot(path=f'{R}/build/shots/board{i}.png')
        print(n,'pads ok',ok,'bad',len(bad),bad[:10])
        if bad or not ok: fail.append(n)
    g.select_option('#b','0'); g.fill('#s','_KBRST'); g.click('#out .r >> nth=0'); g.wait_for_timeout(200); t=g.inner_text('#out')
    if not t.startswith('_KBRST (4 pins)'): fail.append('search: '+t[:40])
    b.close()
if srv: srv.shutdown()
if err or fail: sys.exit(f'FAILED {fail} {err}')
print('all passed')
