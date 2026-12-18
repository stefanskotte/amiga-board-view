"""Convert the 3D models in models/models.yaml to meshes (models/mesh/<id>.json) with tools/models.mjs.
Needs the STEP files under sources/kavanoz3d/ (and sources/lcsc3d/, from tools/lcsc.py fetch) and npm --prefix web ci. Usage: models.py [--all OUTDIR] [ids...]"""
import json, os, subprocess, sys, yaml
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def load(): return yaml.safe_load(open(os.path.join(R, 'models', 'models.yaml'), encoding='utf8'))
if __name__ == '__main__':
    subprocess.run(['node', os.path.join(R, 'tools', 'models.mjs'), *sys.argv[1:]], input=json.dumps(load()), text=True, check=True)
