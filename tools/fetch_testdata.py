"""Fetch KiCad's Sprint-Layout sample boards (test data only, never committed) into sources/kicad_sprint, at a pinned commit.
Usage: fetch_testdata.py"""
import os, sys, urllib.parse, urllib.request
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMMIT = '56535244d71ed1dddb33a67337bdd61e3c05a169'
DIR = 'qa/data/pcbnew/plugins/sprint_layout'
FILES = ['12F629_SM', 'amiga2000-remake', 'cacazi-a8-zigbee_cr2032_1.2mm', 'gpio2nesc', 'karpaty-rx-pcb1-bpf-orig',
         'karpaty-rx-pcb2-rfamp-1st-mixer-orig', 'karpaty-rx-pcb3-vfo-orig', 'karpaty-rx-pcb5-buffer-freq-doubler-orig',
         'karpaty-rx-pcb6-mainboard-orig', 'karpaty-rx-pcb7-power-supply-orig', 'ku14194revb', 'mdb-master-rev2a',
         'mdb-rs232', 'mmjoy2-74hc165', 'pcb100x40_v5', 'smalldualrgb-withmask', 'tfcc']

if __name__ == '__main__':
    out = os.path.join(R, 'sources', 'kicad_sprint'); os.makedirs(out, exist_ok=True)
    for n in FILES:
        p = os.path.join(out, n + '.lay6')
        if os.path.exists(p): continue
        url = 'https://gitlab.com/api/v4/projects/kicad%2Fcode%2Fkicad/repository/files/' + urllib.parse.quote(f'{DIR}/{n}.lay6', safe='') + f'/raw?ref={COMMIT}'
        with urllib.request.urlopen(url, timeout=120) as r, open(p, 'wb') as f: f.write(r.read())
        print(n, 'fetched')
