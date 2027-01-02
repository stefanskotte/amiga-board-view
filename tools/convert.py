"""Convert the open board files in sources/ to build/boards.json. See HANDOFF.md for the data format."""
import re,json,math,collections,sys,os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from heights import estimate
from packages import package, HEIGHT
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S=os.path.join(ROOT,'sources','')
TOK=re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)')
def parse(t):
    st=[[]]
    for m in TOK.finditer(t):
        if m.group(2)=='(': st.append([])
        elif m.group(2)==')': x=st.pop(); st[-1].append(x)
        else: st[-1].append(m.group(1) if m.group(1) is not None else m.group(3))
    return st[0][0]
def kids(n,k): return [c for c in n if isinstance(c,list) and c and c[0]==k]
def kid(n,k):
    r=kids(n,k); return r[0] if r else None
q=lambda v:int(round(v*100))
def rot(x,y,a):
    a=math.radians(a); return x*math.cos(a)+y*math.sin(a), -x*math.sin(a)+y*math.cos(a)
def arcpts(s,m,e):
    (ax,ay),(bx,by),(cx,cy)=s,m,e
    d=2*(ax*(by-cy)+bx*(cy-ay)+cx*(ay-by))
    if abs(d)<1e-9: return [s,e]
    ux=((ax*ax+ay*ay)*(by-cy)+(bx*bx+by*by)*(cy-ay)+(cx*cx+cy*cy)*(ay-by))/d
    uy=((ax*ax+ay*ay)*(cx-bx)+(bx*bx+by*by)*(ax-cx)+(cx*cx+cy*cy)*(bx-ax))/d
    r=math.hypot(ax-ux,ay-uy); a0=math.atan2(ay-uy,ax-ux); am=math.atan2(by-uy,bx-ux); a1=math.atan2(cy-uy,cx-ux)
    p=2*math.pi; sw=(a1-a0)%p
    if (am-a0)%p>sw: sw-=p
    n=max(2,int(abs(sw)/0.3)+1); return [(ux+r*math.cos(a0+sw*i/n),uy+r*math.sin(a0+sw*i/n)) for i in range(n+1)]
def shape(g):
    k=g[0].split('_')[1]; f=lambda a:tuple(map(float,kid(g,a)[1:3]))
    if k=='line': return [[f('start'),f('end')]]
    if k=='rect': (a,b),(c,d)=f('start'),f('end'); return [[(a,b),(c,b),(c,d),(a,d),(a,b)]]
    if k=='circle':
        c=f('center'); e=f('end'); r=math.hypot(e[0]-c[0],e[1]-c[1]); return [[(c[0]+r*math.cos(i*math.pi/10),c[1]+r*math.sin(i*math.pi/10)) for i in range(21)]]
    if k=='poly': p=[tuple(map(float,x[1:3])) for x in kid(g,'pts')[1:] if x[0]=='xy']; return [p+p[:1]]
    if k=='arc':
        if kid(g,'mid'): return [arcpts(f('start'),f('mid'),f('end'))]
        c,s=f('start'),f('end'); a=float(kid(g,'angle')[1]); n=max(2,int(abs(a)/15)+1)   # old format: start=centre
        P=[]
        for i in range(n+1):
            dx,dy=rot(s[0]-c[0],s[1]-c[1],-a*i/n); P.append((c[0]+dx,c[1]+dy))
        return [P]
    return []
def between_rows(b,loc):
    """An SO chip whose silkscreen is only a strip inside the package (the Blizzard's U3): its body fills the space between
    the two rows of pads. An outline of at least three quarters of that space stays as it is."""
    for lo,hi in ((0,2),(1,3)):
        c=sorted({round(p[lo],2) for p in loc})
        if len(c)!=2: continue
        x0=max(p[lo]+p[lo+2]/2 for p in loc if round(p[lo],2)==c[0]); x1=min(p[lo]-p[lo+2]/2 for p in loc if round(p[lo],2)==c[1])
        if b[hi]-b[lo]<0.75*(x1-x0): b=list(b); b[lo],b[hi]=x0,x1
        break
    return b
def body(ref,fp,loc,sl,X,Y,A):
    """The part's body for the 3D view: three corners of a box in board coordinates (0.01 mm), its estimated height
    (0.01 mm) and a class. The box is the silkscreen outline in footprint coordinates, or the pads' extent when the
    silkscreen is missing or much smaller than the pads; a two-pad chip sits between the centres of its pads."""
    px=[c for x,y,w,h,_ in loc for c in (x-w/2,x+w/2)]; py=[c for x,y,w,h,_ in loc for c in (y-h/2,y+h/2)]
    b=[min(px),min(py),max(px),max(py)]
    if sl:
        s=[min(p[0] for p in sl),min(p[1] for p in sl),max(p[0] for p in sl),max(p[1] for p in sl)]
        if (s[2]-s[0])*(s[3]-s[1])>=0.2*(b[2]-b[0])*(b[3]-b[1]): b=s
    w,l=b[2]-b[0],b[3]-b[1]
    cls,h=estimate(ref,fp,[(x,y,t) for x,y,_,_,t in loc],min(w,l),max(w,l))
    if cls=='chip' and len(loc)==2:   # between the pad centres, so the pads stay visible
        (ax,ay,aw,ah,_),(bx,by,bw,bh,_)=loc; cx,cy=(ax+bx)/2,(ay+by)/2
        if abs(bx-ax)>=abs(by-ay): hw,hh=abs(bx-ax)/2,min(ah,bh)*0.45
        else: hw,hh=min(aw,bw)*0.45,abs(by-ay)/2
        b=[cx-hw,cy-hh,cx+hw,cy+hh]
    k=package(ref,fp,[(x,y,t,w,h) for x,y,w,h,t in loc]); h=HEIGHT.get(k,h)
    if k=='so': b=between_rows(b,loc)
    cs=[rot(x,y,A) for x,y in ((b[0],b[1]),(b[2],b[1]),(b[2],b[3]))]
    return [c for x,y in cs for c in (q(X+x),q(Y+y))]+[q(h),cls]+([k] if k else [])
def convert(path,meta,fix=None,values=None):
    b=parse(open(path,encoding='utf8').read()); names={}
    for n in kids(b,'net'): names[n[1]]=n[2] if len(n)>2 else ''
    nets=[];idx={}
    def net(node):
        n=kid(node,'net')
        if not n: return -1
        nm=n[2] if len(n)>2 else (names.get(n[1],n[1]))
        if not nm: return -1
        if nm not in idx: idx[nm]=len(nets); nets.append(nm)
        return idx[nm]
    cu={'F.Cu':0,'B.Cu':1,'In1.Cu':2,'In2.Cu':3}
    for l in (kid(b,'layers') or [])[1:]:   # a six-layer board: inner 3 is 4, inner 4 is 5
        n=re.fullmatch(r'In(\d+)\.Cu',l[1])
        if n: cu[l[1]]=int(n[1])+1
    tr=collections.defaultdict(lambda:[[] for _ in range(max(cu.values())+1)]); vias=[]; polys=[]; parts=[]; outline=[]; st=collections.Counter()
    for s in kids(b,'segment'):
        a,e=kid(s,'start'),kid(s,'end'); L=cu[kid(s,'layer')[1]]; tr[net(s)][L]+=[q(float(a[1])),q(float(a[2])),q(float(e[1])),q(float(e[2])),q(float(kid(s,'width')[1]))]
    for v in kids(b,'via'):
        a=kid(v,'at'); vias.append([q(float(a[1])),q(float(a[2])),q(float(kid(v,'size')[1])),net(v)])
    for z in kids(b,'zone'):
        nn=kid(z,'net_name'); zi=net(z)
        for fp in kids(z,'filled_polygon'):
            l=(kid(fp,'layer') or kid(z,'layer'))[1]
            if l not in cu: continue
            p=[c for x in kid(fp,'pts')[1:] for c in (q(float(x[1])),q(float(x[2])))]
            polys.append([cu[l],zi,p])
    for g in b:
        if isinstance(g,list) and g and g[0] in('gr_line','gr_arc','gr_rect','gr_circle','gr_poly') and kid(g,'layer')[1]=='Edge.Cuts':
            for P in shape(g): outline.append([q(c) for p in P for c in p])
    for f in kids(b,'footprint')+kids(b,'module'):
        at=kid(f,'at'); X,Y=float(at[1]),float(at[2]); A=float(at[3]) if len(at)>3 else 0
        pr={p[1]:p[2] for p in kids(f,'property')}; tx={p[1]:p[2] for p in kids(f,'fp_text')}
        ref=pr.get('Reference') or tx.get('reference') or ''; val=pr.get('Value') or tx.get('value') or ''
        side=1 if kid(f,'layer')[1]=='B.Cu' else 0
        if values is not None: val=values.get(ref,'')
        pads=[]; sides=[]; loc=[]   # loc: pads in footprint coordinates (x, y, w, h, through-hole), for the body box
        for p in kids(f,'pad'):
            a=kid(p,'at'); dx,dy=rot(float(a[1]),float(a[2]),A); pa=float(a[3]) if len(a)>3 else 0
            w,h=map(float,kid(p,'size')[1:3]); ls=kid(p,'layers')[1:]; typ=p[2]; shp=p[3]
            if typ=='np_thru_hole': continue
            if not any(l.endswith('.Cu') for l in ls): st['no_copper']+=1; continue   # a mask or paste opening, no contact (A500+ P1 "pin 87")
            th=typ=='thru_hole'; L=2 if th else (1 if 'B.Cu' in ls else 0)
            if fix and not th:
                r=fix.get((ref,p[1]))
                if r: 
                    if min(w,h)<.01: w,h=r[0],r[1]; shp='rect'; st['fixed_size']+=1
                    L=r[2]
                elif min(w,h)<.01: w=h=.8; st['unfixed']+=1
            sides.append(L)
            lw,lh=(h,w) if round((pa-A)/90)%2 else (w,h); loc.append((float(a[1]),float(a[2]),lw,lh,th))
            pads.append([p[1],q(X+dx),q(Y+dy),q(w),q(h),round(pa%180,1),{'rect':0,'roundrect':0,'circle':1,'oval':1}.get(shp,0),L,net(p)])
        sm=[s for s in sides if s<2]
        if fix and sm: side=max(set(sm),key=sm.count)
        silk=[]; sl=[]
        for g in f:
            if isinstance(g,list) and g and g[0] in('fp_line','fp_arc','fp_rect','fp_circle','fp_poly') and kid(g,'layer')[1] in('F.SilkS','B.SilkS'):
                for P in shape(g): silk.append([q(c) for (x,y) in P for rx,ry in [rot(x,y,A)] for c in (X+rx,Y+ry)]); sl+=P
        if not pads: st['nopads']+=1; continue
        parts.append([ref,val,side,pads,silk,body(ref,f[1].split(':')[-1],loc,sl,X,Y,A)])
    d=dict(meta,nets=nets,tracks=[[k,*v] for k,v in tr.items()],vias=vias,polys=polys,parts=parts,outline=outline)
    st.update(parts=len(parts),nets=len(nets),vias=len(vias),polys=len(polys),outline=len(outline)); print(meta['id'],dict(st)); return d
def check(d):
    """geometry vs. net names: a track end lying inside a pad must carry the pad's net"""
    g=collections.defaultdict(list)
    for p in d['parts']:
        for a in p[3]: g[a[1]//300,a[2]//300].append((p[0],a))
    ok=bad=0; touched=set(); ex=[]
    for t in d['tracks']:
        for L in range(2):
            s=t[1+L]
            for i in range(0,len(s),5):
                for x,y in((s[i],s[i+1]),(s[i+2],s[i+3])):
                    for gx in(-1,0,1):
                        for gy in(-1,0,1):
                            for r,a in g.get((x//300+gx,y//300+gy),()):
                                if a[7]!=2 and a[7]!=L: continue
                                dx,dy=rot(x/1-a[1],y/1-a[2],-a[5])
                                inside=abs(dx)<a[3]/2-3 and abs(dy)<a[4]/2-3
                                if inside and a[6]==1 and a[3]==a[4]: inside=math.hypot(dx,dy)<a[3]/2-3   # a round pad: not its square's corners
                                if inside:
                                    if a[8]==t[0]: ok+=1; touched.add((r,a[0],a[1],a[2]))
                                    else: bad+=1; ex.append((r,a[0],d['nets'][a[8]] if a[8]>=0 else None,d['nets'][t[0]] if t[0]>=0 else None))
    multi=collections.Counter(a[8] for p in d['parts'] for a in p[3] if a[8]>=0)
    need=[(p[0],a[0],a[1],a[2],d['nets'][a[8]]) for p in d['parts'] for a in p[3] if a[8]>=0 and multi[a[8]]>1]
    miss=[n for n in need if n[:4] not in touched]
    d_bad=bad
    print(d['id'],'track-ends in pads: match',ok,'mismatch',bad,ex[:8],'| netted pads',len(need),'no track end',len(miss),collections.Counter(m[4] for m in miss).most_common(8))
    return d_bad
def sprint(m,S,done):
    """A Sprint-Layout board, converted once: an older revision (`names: {board: ...}`) needs the later one that names it."""
    import sprint_board, copy
    from manifest import layout_file, gerber_files, load_boards
    if m['id'] not in done:
        nm=m.get('names',{}); later=kicad=None
        if 'board' in nm:
            later=sprint(next(x for x in load_boards(ROOT,include_private=True) if x['id']==nm['board']),S,done)
        elif nm:
            kicad=convert(os.path.join(S,nm['source'],nm['path']),dict(id=m['id']+' (names)'))
            for a,b in nm.get('rename',{}).items():   # a wire his schematic gives two names, where KiCad took the less useful one
                if a not in kicad['nets'] or b in kicad['nets']: raise SystemExit(f'{m["id"]}: names rename "{a}": "{b}": the first must be a signal of the KiCad board and the second must not')
                kicad['nets'][kicad['nets'].index(a)]=b
        meta=dict(id=m['id'],name=m['name'],kind=m['kind'],src=m['credit'],lic=m['licence'])
        done[m['id']]=sprint_board.convert(layout_file(m,S),gerber_files(m,S),meta,board=m['layout'].get('board'),names=kicad,later=later)
    return copy.deepcopy(done[m['id']])   # the steps after this change the board they are given
def sheet_bar_met():
    """True only when sheet_bar.json (tools/schcheck.py) says the reader met its bar; a missing file is not met."""
    try: return json.load(open(os.path.join(ROOT,'sheet_bar.json'),encoding='utf8')).get('met') is True
    except (OSError,ValueError): return False
def read_sheet(bid,sc,pdf,cache):
    """The schematic's pins (schread.read_pdf). No poppler (pdftocairo, pdfinfo, pdftotext) or a damaged PDF stops the
    build with the board's yaml named, as the other readers' errors do; it never builds on without the sheet quietly."""
    import schread, subprocess
    try: return schread.read_pdf(pdf,sc['set'],cache)
    except (OSError,subprocess.CalledProcessError) as e: sys.exit(f'boards/{bid}/board.yaml: schematic {sc["set"]}.pdf could not be read: {e}')
if __name__=='__main__':
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    from manifest import load_boards, ManifestError, layout_file
    from fixes import FIXES
    try: M=load_boards(ROOT); P=[layout_file(m,S) for m in M]
    except ManifestError as e: sys.exit(str(e))
    B=[]; done={}
    for m,path in zip(M,P):
        fx=m.get('fixes',{})
        for k,v in fx.items():
            if v not in FIXES: sys.exit(f'boards/{m["id"]}/board.yaml: fix "{v}" ({k}) does not exist in tools/fixes.py')
        pads=FIXES[fx['pads']](S) if 'pads' in fx else None
        vals=FIXES[fx['values']](S) if 'values' in fx else None
        L=m['layout']
        meta=dict(id=m['id'],name=m['name'],kind=m['kind'],src=m['credit'],lic=m['licence'])
        if L['reader']=='sprint':   # parts from the .lay6, copper and connections from the Gerbers
            import sprint_board
            try: B.append(sprint(m,S,done))
            except (sprint_board.BoardError,ManifestError,OSError) as e: sys.exit(f'boards/{m["id"]}/board.yaml: {e}')
        elif L['reader']=='amigapcb':   # Chris's Amiga PCB Explorer data: parts and netlist, copper as artwork
            import amigapcb_board
            sheet,settle=None,False
            sc=m.get('schematic')
            pdf=os.path.join(S,'schematics',sc['set']+'.pdf') if sc else None
            if pdf and os.path.exists(pdf):   # the schematic's pins: disputed pins gain what the sheet calls them; the same revision may settle some
                sheet=read_sheet(m['id'],sc,pdf,os.path.join(ROOT,'build','sch'))
                settle=sc['same_revision'] and sheet_bar_met()
            elif sc: print(m['id'],f'schematic {sc["set"]}.pdf not fetched (tools/fetch_schematics.py): built without a sheet',file=sys.stderr)
            try:
                import corrections, pads
                B.append(amigapcb_board.convert(path,meta,sheet=sheet,settle=settle,fix=corrections.load(ROOT,m['id']),pads=pads.load(ROOT,m['id'])))
                if sheet is not None: B[-1]['sheet_same_revision']=sc['same_revision']
            except (amigapcb_board.BoardError,OSError,ValueError,KeyError) as e: sys.exit(f'boards/{m["id"]}/board.yaml: {e}')   # CorrectionsError is a ValueError
        elif L['reader']=='easyeda':   # EasyEDA Standard: parts, copper and nets all in one JSON file
            import easyeda_board
            try: B.append(easyeda_board.convert(path,meta))
            except (OSError,ValueError,KeyError,IndexError) as e: sys.exit(f'boards/{m["id"]}/board.yaml: {e}')
        else: B.append(convert(path,meta,pads,vals))
    import silk
    for m,d in zip(M,B):   # the printed silkscreen, from the Gerbers the board was made from
        if 'silk' not in m: continue
        try: r=silk.attach(d,m['silk'],S,m['layout']['source'])
        except (silk.SilkError,OSError) as e: sys.exit(f'boards/{m["id"]}/board.yaml: silk: {e}')
        d['silkscreen']=[silk.pack(x) for x in r['items']]; d['silkscreen_from']=r['from']
        print(d['id'],'silkscreen',len(r['items'][0]),'+',len(r['items'][1]),'items,',r['dropped'],'off the board, aligned',f'{r["aligned"][0]}/{r["aligned"][1]}',
              round(len(json.dumps(r['items'],separators=(',',':')))/1e6,2),'MB')
        if 'mask' not in m: continue
        try: k=silk.mask(d,m['mask'],m['silk'],S,m['layout']['source'],r['shift'])   # exposed metal: drawing only, never a connection
        except (silk.SilkError,OSError) as e: sys.exit(f'boards/{m["id"]}/board.yaml: mask: {e}')
        d['exposed']=[silk.pack(x) for x in k['items']]; d['exposed_from']=k['from']
        print(d['id'],'exposed metal',len(k['items'][0]),'+',len(k['items'][1]),'openings,',k['pads'],'on pads left out,',k['dropped'],'off the board',
              round(len(json.dumps(d['exposed'],separators=(',',':')))/1e6,3),'MB')
    from packages import unfitted, fingers, refine
    for m,d in zip(M,B):   # 3D: nothing stands on card edge fingers, nor on an alternative place the board does not show as fitted
        fs=set(fingers(d['parts']))
        for p in d['parts']:
            if p[0] in fs and len(p)>5: p[5]=p[5][:6]+[0,'flat']
        try: flat=unfitted(d['parts'],m.get('fitted',[]))
        except ValueError as e: sys.exit(f'boards/{m["id"]}/board.yaml: {e}')
        if flat: print(d['id'],'alternative places not listed as fitted, drawn flat:',len(flat))
        try: k=refine(d['parts'],d['nets'],d['outline'],m.get('card_slots',[]),m.get('tantalums',[]))   # 3D: filter places told by their value, RCA jacks and card slots by the board edge
        except ValueError as e: sys.exit(f'boards/{m["id"]}/board.yaml: {e}')
        if k: print(d['id'],'3D shapes from value, nets or edge:',', '.join(f'{v} {sum(x==v for x in k.values())}' for v in sorted(set(k.values()))))
    over=[d['id'] for m,d in zip(M,B) if check(d)>m['known_track_mismatches']]
    for m,d in zip(M,B):
        fx=m.get('fixes',{})
        if 'crosscheck' in fx: FIXES[fx['crosscheck']](d,S)
        if 'values' in fx: print(d['id'],'values',sum(bool(p[1]) for p in d['parts']),'of',len(d['parts']))
    os.makedirs(os.path.join(ROOT,'build'),exist_ok=True); O=os.path.join(ROOT,'build','boards.json')
    json.dump(B,open(O,'w',encoding='utf8'),separators=(',',':'),ensure_ascii=False)
    print(round(os.path.getsize(O)/1e6,1),'MB')
    if over: sys.exit('net/track mismatches above the known count: '+', '.join(over))
