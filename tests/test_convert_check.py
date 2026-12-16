"""convert.check: a track end lying inside a pad must carry the pad's net."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
from convert import check

def board(end, shape):
    pad = ['1', 1000, 1000, 400, 400, 0.0, shape, 0, 0]   # 4 mm pad at (10, 10) mm on net 0
    return dict(id='t', nets=['A', 'B'], parts=[['J1', '', 0, [pad], [], []]],
                tracks=[[1, [end[0], end[1], 2000, 2000, 20], [], [], []]])   # a net-B track ending at end

def test_a_track_end_in_the_corner_of_a_round_pad_does_not_touch_it():
    assert check(board((1170, 1170), 1)) == 0   # 2.4 mm diagonal from the centre: outside the 2 mm radius

def test_a_track_end_on_a_round_pad_or_in_a_square_pads_corner_does():
    assert check(board((1100, 1100), 1)) == 1
    assert check(board((1170, 1170), 0)) == 1
