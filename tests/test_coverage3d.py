"""tools/coverage3d.py: how the 3D view draws each board's parts."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
from coverage3d import count, table

def part(ref, h, cls, kind=None, pads=None):
    return [ref, '', 0, pads if pads is not None else [['1', 0, 0, 100, 100, 0, 0, 0, 1]], [], [0, 0, 100, 0, 100, 50, h, cls] + ([kind] if kind else [])]

def test_each_part_is_counted_once_as_a_model_a_shape_a_box_a_plain_box_or_flat():
    d = {'id': 'x', 'models': [['U1', 'm', 0, 0, 0, 0]],
         'parts': [part('U1', 450, 'ic', 'plcc'), part('U2', 450, 'ic', 'dip'), part('C1', 500, 'film'), part('E1', 300, 'other'),
                   part('MH1', 0, 'flat'), part('XU3', 0, 'flat')]}
    c = count(d)
    assert (c['model'], c['shape'], c['box'], c['plain'], c['flat']) == (1, 1, 1, 1, 2)
    assert c['plain_refs'] == ['E1']

def test_card_edge_fingers_are_not_counted_as_boxes():
    fingers = [[str(i), i * 254, 0, 100, 100, 0, 0, i % 2, 1] for i in range(20)]
    c = count({'id': 'x', 'parts': [part('P1', 200, 'other', pads=fingers)]})
    assert c['plain'] == 0 and c['flat'] == 1

def test_the_table_has_a_row_per_board_and_a_total():
    t = table([{'id': 'a', 'parts': [part('E1', 300, 'other')]}, {'id': 'b', 'parts': [part('U1', 450, 'ic', 'so')]}])
    lines = t.splitlines()
    assert lines[0].split()[:6] == ['board', 'parts', 'models', 'shapes', 'boxes', 'plain']
    assert lines[1].split()[:6] == ['a', '1', '0', '0', '0', '1'] and lines[2].split()[:6] == ['b', '1', '0', '1', '0', '0']
    assert lines[-1].split()[:6] == ['total', '2', '0', '1', '0', '1']
