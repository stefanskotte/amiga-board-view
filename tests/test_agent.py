"""The agent on every board: it has test questions, their answers are true of the netlist, and a real model has been tried.
The questions and the runner are in web/eval/. No model is asked here."""
import json, os, shutil, subprocess, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
API = os.path.join(ROOT, 'dist', 'api', '_data')
load = lambda *p: json.load(open(os.path.join(*p), encoding='utf8'))
run = lambda *a: json.loads(subprocess.run(['node', os.path.join(ROOT, 'web', 'eval', 'run.mjs'), *a], cwd=ROOT, check=True, capture_output=True, text=True).stdout)

@pytest.fixture(scope='module')
def cases():
    if not os.path.isdir(API) or not shutil.which('node'): pytest.skip('run tools/build.py first')
    return run('--list')

@pytest.fixture(scope='module')
def boards(cases): return {b['id']: load(API, b['id'] + '.json') for b in load(API, 'index.json')}

def test_every_board_has_questions_made_from_its_netlist(cases, boards):
    none = [b for b in boards if not any(c['id'].startswith(b + ':') for c in cases)]
    assert not none, f'the agent has nothing to be tested with on {none}: no connector pin leads to a chip there (web/eval/auto.ts)'

def test_the_right_answers_are_true_of_the_netlist(cases, boards):
    """Worked out here from the raw pads, not with the tracer that made or checked them."""
    for c in cases:
        b = boards[c['board']]; nets = {}
        for ref, _, _, pads in b['parts']: nets.setdefault(ref, set()).update(p[2] for p in pads if p[2] >= 0)
        for x, y in zip(c['path'], c['path'][1:]):
            assert nets[x] & nets[y] - set(b.get('power') or []), f"{c['id']}: {x} and {y} share no signal"
        if ':' not in c['id']:   # written by hand
            for n in [n for t in c['turns'] for n in t['must'] + t.get('next', [])]: assert n in nets or n in b['nets'], f"{c['id']}: no {n}"
    assert len({c['id'] for c in cases}) == len(cases)

def test_a_real_model_was_tried_on_every_board(boards):
    tried = load(ROOT, 'web', 'eval', 'tried.json'); missing = [b for b in boards if b not in tried]
    assert not missing, f'try the agent on the new board and read its answers: node web/eval/run.mjs --board {",".join(missing)} --record (AGENTS.md, step 5)'
    assert set(tried) == set(boards), 'web/eval/tried.json has boards that are not here'
    for b, t in tried.items(): assert t['questions'] >= 1 and t['without_a_fault'] == t['questions'], f'{b}: the agent got {t["without_a_fault"]} of {t["questions"]} questions right; see AGENTS.md, step 5'
