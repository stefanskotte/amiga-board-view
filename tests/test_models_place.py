import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import pytest
from models_place import place

def pad(n, x, y, L=2, w=150, h=150): return [str(n), x, y, w, h, 0, 1, L, 0]
OUTLINE = [[0, 0, 10000, 0, 10000, 8000, 0, 8000, 0, 0]]
# a right-angle connector: pins in a row 30 mm long, its face 15 mm in front of them (model y up: towards -y)
CONN = {'bb': [-2500, -1500, -250, 2500, 300, 1270], 'pins': [3100, 350]}

def test_a_connector_faces_the_nearest_board_edge():
    row = [pad(i, 3000 + i * 300, 7500) for i in range(11)]   # near the bottom edge (board y runs down)
    x, y, a, _ = place(['CN1', '', 0, row], CONN, OUTLINE, {'model': 'c'})
    assert (x, y) == (4500, 7500) and a == 0                  # model -y is the board's +y: down, to the bottom edge
    top = [pad(i, 3000 + i * 300, 500) for i in range(11)]
    assert place(['CN2', '', 0, top], CONN, OUTLINE, {'model': 'c'})[2] == 180
    side = [pad(i, 9500, 2000 + i * 300) for i in range(11)]
    assert place(['CN3', '', 0, side], CONN, OUTLINE, {'model': 'c'})[2] == 270   # its face to the right edge

def test_a_model_that_does_not_fit_its_pads_is_refused():
    with pytest.raises(ValueError, match='does not fit'):
        place(['CN1', '', 0, [pad(i, 3000 + i * 254, 7500) for i in range(4)]], CONN, OUTLINE, {'model': 'c'})

def test_a_surface_chip_turns_to_match_its_pads():
    soj = {'bb': [-559, -1302, 1, 559, 1302, 369], 'pins': [1118, 2604]}
    rows = [pad(i, 1000 + i * 127, 2000, 0, 60, 200) for i in range(20)] + [pad(20 + i, 1000 + i * 127, 2900, 0, 60, 200) for i in range(20)]
    x, y, a, _ = place(['U1', '', 0, rows], soj, OUTLINE, {'model': 's'})
    assert a in (90, 270) and abs(x - (1000 + 19 * 127 / 2)) < 2 and abs(y - 2450) < 2

def test_the_map_can_fix_the_turn_and_lift_it_onto_a_socket():
    rows = [pad(i, 1000 + i * 127, 2000, 0, 60, 200) for i in range(20)] + [pad(20 + i, 1000 + i * 127, 2900, 0, 60, 200) for i in range(20)]
    soj = {'bb': [-559, -1302, 1, 559, 1302, 369], 'pins': [1118, 2604]}
    assert place(['U1', '', 0, rows], soj, OUTLINE, {'model': 's', 'turn': 3, 'lift': 2.5})[2:] == [270, 250]

def test_mounting_holes_beside_a_connector_are_not_counted_as_its_pins():
    row = [pad(i, 3000 + i * 300, 7500) for i in range(11)] + [pad('M1', 2200, 7500, w=320, h=320), pad('M2', 6800, 7500, w=320, h=320)]
    x, y, a, _ = place(['CN1', '', 0, row], CONN, OUTLINE, {'model': 'c'})
    assert (x, y, a) == (4500, 7500, 0)

def test_a_model_with_no_pins_drawn_covers_its_pads_the_way_the_map_says():
    din = {'bb': [-700, -830, 0, 700, 830, 1340], 'pins': [1400, 1660]}
    pads = [pad(1, 3000, 3000), pad(2, 3800, 3000), pad(3, 3000, 3850), pad(4, 3800, 3850)]
    assert place(['CN', '', 0, pads], din, OUTLINE, {'model': 'd', 'turn': 2})[2] == 180
    with pytest.raises(ValueError, match='does not cover'):
        place(['CN', '', 0, [pad(1, 3000, 3000), pad(2, 6000, 3000)]], din, OUTLINE, {'model': 'd', 'turn': 0})

def test_every_mesh_is_a_listed_model_with_a_credited_author():
    import yaml, export_data
    root = os.path.join(os.path.dirname(__file__), '..')
    listed = yaml.safe_load(open(os.path.join(root, 'models', 'models.yaml'), encoding='utf8'))
    meshes = {f[:-5] for f in os.listdir(os.path.join(root, 'models', 'mesh'))}
    assert meshes == set(listed)                                   # nothing shipped that the list does not name
    assert all(m['by'] in export_data.CREDIT for m in listed.values())
