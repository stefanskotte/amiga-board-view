"""Embed build/boards.json in viewer/shell.html and write the single-file viewer to dist/."""
import json,os,sys
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,R+'/tools')
from manifest import load_boards
B=json.load(open(R+'/build/boards.json',encoding='utf8')); M={m['id']:m for m in load_boards(R)}
for b in B:
    m=M[b['id']]; b['sch']=m.get('schematic_url')
    if 'note' in m: b['note']=m['note']
h=open(R+'/viewer/shell.html',encoding='utf8').read().replace('/*DATA*/',json.dumps(B,separators=(',',':'),ensure_ascii=False).replace('</','<\\/'))
os.makedirs(R+'/dist',exist_ok=True)
for f in ('index.html','Amiga-Board-View.html'): open(R+'/dist/'+f,'w',encoding='utf8').write(h)   # the site, and the same file to download for offline use
open(R+'/dist/vercel.json','w').write(json.dumps({'regions':['fra1']}))
print(len(h)/1e6)
