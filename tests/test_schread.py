"""The schematic reader: page geometry (stroked segments and junction dots) from pdftocairo's SVG."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import schread

def svg(body, defs=''):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            'width="100pt" height="100pt" viewBox="0 0 100 100"><defs>' + defs + '</defs>' + body + '</svg>')

def test_page_geometry_splits_paths_into_segments():
    segs, dots = schread.page_geometry(svg(
        '<g transform="matrix(1,0,0,1,5,5)"><path fill="none" stroke-width="1.2" stroke="rgb(0%,26.7%,0%)" d="M 0 0 L 10 0 L 10 5"/></g>'))
    assert segs == [(5, 5, 15, 5, '0.0,26.7,0.0', 1.2, (0, 0)), (15, 5, 15, 10, '0.0,26.7,0.0', 1.2, (0, 0))]
    assert dots == []

def circle(cx, cy, r):
    k = 0.5523 * r   # the four-Bezier circle cairo writes
    return (f'M {cx + r} {cy} C {cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} C {cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} '
            f'C {cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} C {cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} Z')

def test_a_small_filled_circle_is_a_dot():
    segs, dots = schread.page_geometry(svg(
        f'<path fill="rgb(0%,26.7%,0%)" stroke-width="1.2" stroke="rgb(0%,26.7%,0%)" d="{circle(20, 20, 1.5)}"/>'))
    assert dots == [(20.0, 20.0, 1.5)]
    assert segs == []

def test_glyph_paths_are_ignored():
    glyph = '<path stroke="rgb(0%,0%,0%)" stroke-width="1" d="M 0 0 L 5 5 L 9 0"/>'
    segs, dots = schread.page_geometry(svg('<use xlink:href="#glyph-0-0" x="10" y="10"/><symbol id="s1">' + glyph + '</symbol>'
                                           '<g id="glyph-1-0">' + glyph + '</g>',
                                           defs='<g><g id="glyph-0-0">' + glyph + '</g></g>'))
    assert segs == [] and dots == []

def test_only_a_wire_green_circle_is_a_dot():
    for fill in ('rgb(100%,100%,100%)', 'rgb(33.3%,6.7%,0%)'):   # an inversion bubble or a filled symbol part
        segs, dots = schread.page_geometry(svg(f'<path fill="{fill}" stroke-width="1.2" stroke="rgb(33.3%,6.7%,0%)" d="{circle(20, 20, 1.5)}"/>'))
        assert dots == [] and segs == []

def test_unsupported_path_commands_raise():
    for d in ('M 0 0 Q 5 5 10 0', 'M 0 0 S 5 5 10 0', 'M 0 0 A 5 5 0 0 1 10 0', 'M 0 0 T 10 0'):
        with pytest.raises(ValueError):
            schread.page_geometry(svg(f'<path fill="none" stroke="rgb(0%,0%,0%)" d="{d}"/>'))
    with pytest.raises(ValueError):
        schread.page_geometry(svg('<path fill="none" stroke="rgb(0%,0%,0%)" d="0 0 10 0"/>'))   # numbers before any command

def ends(segs): return [s[:4] for s in segs]

def test_relative_commands_h_v_and_closing():
    segs, _ = schread.page_geometry(svg('<path fill="none" stroke="rgb(0%,0%,0%)" d="m 1 1 l 4 0 v 3 h -4 z"/>'))
    assert ends(segs) == [(1, 1, 5, 1), (5, 1, 5, 4), (5, 4, 1, 4), (1, 4, 1, 1)]
    segs, _ = schread.page_geometry(svg('<path fill="none" stroke="rgb(0%,0%,0%)" d="M 1 1 H 5 V 4 L 1 1.0000000001 Z"/>'))
    assert ends(segs) == [(1, 1, 5, 1), (5, 1, 5, 4), (5, 4, 1, 1)]   # already closed: Z adds nothing
    segs, _ = schread.page_geometry(svg('<path fill="none" stroke="rgb(0%,0%,0%)" d="M 0 0 L 2 0 M 5 5 L 5 7"/>'))
    assert [s[6] for s in segs] == [(0, 0), (0, 1)]   # one path, two subpaths

def test_nested_transforms_compose_and_paths_are_numbered():
    segs, _ = schread.page_geometry(svg(
        '<g transform="translate(10,20)"><g transform="scale(2)"><path fill="none" stroke="rgb(0%,0%,0%)" d="M 1 1 L 3 1"/>'
        '<path transform="matrix(1,0,0,-1,0,10)" fill="none" stroke="rgb(0%,0%,0%)" d="M 0 0 L 0 1"/></g></g>'))
    assert segs == [(12, 22, 16, 22, '0.0,0.0,0.0', 1.0, (0, 0)), (10, 40, 10, 38, '0.0,0.0,0.0', 1.0, (1, 0))]

A4000T = os.path.join(ROOT, 'sources', 'schematics', 'A4000T_R4.pdf')

@pytest.mark.skipif(not os.path.exists(A4000T), reason='needs the fetched A4000T schematic (tools/fetch_sources.py)')
def test_a_real_page_is_in_the_word_frame_and_every_style_is_known():
    import schematics
    segs, dots = schread.page_geometry(schread.svg_pages(A4000T)[1])
    assert len(dots) == 94   # 92 junction dots and 2 heavier ones on page 2
    known = set().union(*schread.STYLE.values(), schread.BUS, schread.OTHER)
    assert {(s[4], s[5]) for s in segs} <= known
    words = schematics.parse_words(schematics._words(A4000T))[1]['words']
    _, x0, y0, x1, y1 = next(w for w in words if w[0] == 'R65')
    # R65's left pin stub starts at the right edge of its reference word, on the word's baseline: a horizontal brown
    # 1.2 segment that is a subpath of its own (no other segment shares its path id)
    shared = __import__('collections').Counter(s[6] for s in segs)
    stubs = [s for s in segs if (s[4], s[5]) == ('33.3,6.7,0.0', 1.2) and shared[s[6]] == 1 and s[1] == s[3]
             and abs(min(s[0], s[2]) - x1) < 2 and y0 < s[1] < y1 + 1]
    assert len(stubs) == 1 and abs(max(stubs[0][0], stubs[0][2]) - min(stubs[0][0], stubs[0][2]) - 8.0) < 0.1

# ---- wires into nets ----
W, BUSC = ('0.0,26.7,0.0', 1.2), ('0.0,26.7,0.0', 2.0)
def seg(x0, y0, x1, y1, style=W, path=(0, 0)): return (x0, y0, x1, y1, style[0], style[1], path)
def groups(nets): return sorted(sorted(n['segs']) for n in nets)

def test_wires_that_meet_end_to_end_are_one_net():
    nets = schread.wire_nets([seg(0, 0, 10, 0), seg(10.1, 0, 10, 8, path=(1, 0))], [], [])
    assert groups(nets) == [[0, 1]]

def test_a_wire_ending_on_another_wire_joins_it():
    nets = schread.wire_nets([seg(0, 0, 20, 0), seg(10, 0, 10, 8, path=(1, 0))], [], [])
    assert groups(nets) == [[0, 1]]

def test_wires_that_cross_without_a_dot_stay_apart():
    nets = schread.wire_nets([seg(0, 5, 20, 5), seg(10, 0, 10, 10, path=(1, 0))], [], [])
    assert groups(nets) == [[0], [1]]

def test_a_crossing_with_a_dot_joins():
    nets = schread.wire_nets([seg(0, 5, 20, 5), seg(10, 0, 10, 10, path=(1, 0))], [(10, 5, 1.0)], [])
    assert groups(nets) == [[0, 1]]

def test_a_dot_joins_only_the_wires_through_it():
    segs = [seg(0, 5, 20, 5), seg(10, 0, 10, 10, path=(1, 0)), seg(0, 9, 20, 9, path=(2, 0))]
    assert groups(schread.wire_nets(segs, [(10, 5, 1.0)], [])) == [[0, 1], [2]]

def test_a_bus_does_not_join_the_wires_ending_on_it():
    segs = [seg(0, 0, 10, 0), seg(10, 20, 10, 30, path=(1, 0)), seg(10, 0, 10, 20, BUSC, (2, 0))]
    assert groups(schread.wire_nets(segs, [], [])) == [[0], [1]]   # only the two wires are nets, and apart

def test_other_colours_are_not_wires():
    assert schread.wire_nets([seg(0, 0, 10, 0, ('33.3,6.7,0.0', 1.2))], [], []) == []

def test_a_label_on_a_wire_names_its_net():
    nets = schread.wire_nets([seg(0, 10, 40, 10)], [], [['_STERM', 5, 4, 25, 9]])
    assert nets[0]['names'] == {'_STERM'}

def test_a_word_away_from_any_wire_names_nothing():
    nets = schread.wire_nets([seg(0, 10, 40, 10)], [], [['_STERM', 5, 30, 25, 36]])
    assert nets[0]['names'] == set()

def test_a_power_word_names_a_net_at_its_end_only():
    segs = [seg(0, 10, 40, 10)]
    assert schread.wire_nets(segs, [], [['GND', 41, 6, 55, 12]])[0]['names'] == {'GND'}
    assert schread.wire_nets(segs, [], [['GND', 15, 6.5, 29, 9.5]])[0]['names'] == set()

def test_a_word_between_two_nets_names_neither():
    segs = [seg(0, 0, 40, 0), seg(0, 6, 40, 6, path=(1, 0))]
    nets = schread.wire_nets(segs, [], [['X', 5, 1.5, 15, 4.5]])   # 1.5 pt from each, inside its reach of 1.8
    assert [n['names'] for n in nets] == [set(), set()]

def test_a_vertical_word_reaches_by_its_width_not_its_length():
    segs = [seg(0, 10, 40, 10)]
    assert schread.wire_nets(segs, [], [['_PRE', 5, 20, 9, 40]])[0]['names'] == set()   # 10 pt away
    assert schread.wire_nets(segs, [], [['_PRE', 5, 8, 9, 28]])[0]['names'] == {'_PRE'}   # lying on it
    assert schread.wire_nets(segs, [], [['GND', 41, 14, 45, 34]])[0]['names'] == set()   # power word, 4 pt off the end
