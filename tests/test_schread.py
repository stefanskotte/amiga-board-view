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

# ---- parts and pins ----
B = ('33.3,6.7,0.0', 1.2)
def rect(x0, y0, x1, y1, pid):
    return [seg(x0, y0, x1, y0, B, pid), seg(x1, y0, x1, y1, B, pid), seg(x1, y1, x0, y1, B, pid), seg(x0, y1, x0, y0, B, pid)]

def unit(x, y, ref, right, left=(), pid=0):
    """A 20 x 30 pt body at (x, y) labelled ref inside, with 8 pt stubs out of its right side (at y + 10, 20, ...) and
    left side, numbered just above each stub by the body. Returns (segs, words, outer ends by number)."""
    segs = rect(x, y, x + 20, y + 30, (pid, 0))
    words, ends = [[ref, x + 2, y + 12, x + 18, y + 18]], {}
    for k, (side, nums) in enumerate(((1, right), (-1, left))):
        for n, num in enumerate(nums):
            yy = y + 10 * (n + 1)
            x0 = x + 20 if side > 0 else x
            x1 = x0 + 8 * side
            segs.append(seg(x0, yy, x1, yy, B, (pid + 1, 2 * n + k)))
            words.append([num, min(x0, x1) + 1, yy - 5, min(x0, x1) + 5, yy - 0.5])
            ends[num] = (x1, yy)
    return segs, words, ends

def pins(segs, words, dots=()):
    nets = schread.wire_nets(segs, list(dots), words)
    return schread.page_pins(segs, list(dots), words, 3), nets

def net_of(nets, seg_index): return next(k for k, n in enumerate(nets) if seg_index in n['segs'])

def test_a_pin_number_by_a_stub_is_that_pins_number():
    segs, words, ends = unit(20, 20, 'U156', ['8'])
    segs.append(seg(48, 30, 80, 30, W, (9, 0)))
    out, nets = pins(segs, words)
    assert out == {'U156': {'8': {'at': (48, 30), 'page': 3, 'net': net_of(nets, len(segs) - 1), 'nc': False}}}

def test_nc_at_a_pin_marks_it_not_connected():
    segs, words, ends = unit(20, 20, 'U156', ['8'])
    words.append(['NC', 51, 27, 57, 33])
    out, _ = pins(segs, words)
    assert out['U156']['8'] == {'at': (48, 30), 'page': 3, 'net': None, 'nc': True}

def test_nc_at_the_free_end_of_a_pins_wire_marks_it_not_connected():
    segs, words, ends = unit(20, 20, 'U156', ['8'])
    segs.append(seg(48, 30, 58, 30, W, (9, 0)))
    words.append(['NC', 61, 27, 67, 33])
    out, _ = pins(segs, words)
    assert out['U156']['8']['nc'] is True and out['U156']['8']['net'] is None

def test_a_bus_label_is_not_a_pin_number():
    segs, words, ends = unit(20, 20, 'U156', ['8'])
    segs.append(seg(48, 30, 90, 30, W, (9, 0)))
    words.append(['D8', 55, 26, 61, 30.5])   # lying on the wire next to stub '8'
    out, nets = pins(segs, words)
    assert out == {'U156': {'8': {'at': (48, 30), 'page': 3, 'net': net_of(nets, len(segs) - 1), 'nc': False}}}
    _, claimed, _ = schread._page_parts(segs, [], words, 3, nets)
    assert [words[i][0] for i in claimed] == ['8']   # the stub's number is claimed; the label is left to name the net

def test_units_of_one_part_merge():
    s1, w1, _ = unit(20, 20, 'U156', ['1', '2', '3'], pid=0)
    s2, w2, _ = unit(120, 20, 'U156', ['4', '5', '6'], pid=10)
    out, _ = pins(s1 + s2, w1 + w2)
    assert sorted(out) == ['U156'] and sorted(out['U156']) == ['1', '2', '3', '4', '5', '6']
    assert out['U156']['4']['at'] == (148, 30)

def test_a_pin_number_used_twice_in_one_part_is_left_out():
    s1, w1, _ = unit(20, 20, 'U156', ['1', '2'], pid=0)
    s2, w2, _ = unit(120, 20, 'U156', ['2', '3'], pid=10)
    out, _ = pins(s1 + s2, w1 + w2)
    assert sorted(out['U156']) == ['1', '3']

def test_a_body_with_two_references_gives_no_pins():
    segs, words, _ = unit(20, 20, 'U156', ['1'])
    words.append(['U157', 22, 40, 38, 46])
    assert pins(segs, words)[0] == {}

def test_a_pin_name_inside_the_body_is_not_a_reference():
    segs, words, _ = unit(20, 20, 'U103', ['11'], left=['9'])
    words[0][1:] = [22, 11, 38, 17.5]   # the reference above the body
    words.append(['A7', 21.5, 26, 27, 31])   # the pin name by stub 9's body end, inside the body
    out, _ = pins(segs, words)
    assert sorted(out) == ['U103'] and sorted(out['U103']) == ['11', '9']

def test_an_output_after_an_inversion_bubble_is_a_pin_of_its_gate():
    segs, words, ends = unit(20, 20, 'U156', [], left=['9', '10'])
    # the bubble (a curve, not a segment) sits from x 40 to 44; the output stub runs on from it, in the same path as
    # the inputs, and its outer end is on a wire
    segs += [seg(44, 25, 48, 25, B, (1, 9)), seg(48, 25, 70, 25, W, (9, 0))]
    words.append(['8', 49, 19, 53, 24.5])
    out, nets = pins(segs, words)
    assert sorted(out['U156']) == ['10', '8', '9']
    assert out['U156']['8']['net'] == net_of(nets, len(segs) - 1) and out['U156']['8']['at'] == (48, 25)

def test_a_value_beside_a_resistor_is_not_a_pin_number():
    # a resistor: a zigzag body with two stubs in its own path, no pin numbers drawn, and its value '680' over one stub
    segs = [seg(10, 10, 18, 10, B, (5, 0)), seg(30, 10, 38, 10, B, (5, 1)),
            seg(18, 10, 22, 6, B, (5, 2)), seg(22, 6, 26, 14, B, (5, 2)), seg(26, 14, 30, 10, B, (5, 2)),
            seg(0, 10, 10, 10, W, (6, 0)), seg(38, 10, 60, 10, W, (7, 0))]
    words = [['R65', 0, 0, 12, 8], ['680', 30, 2, 42, 10]]
    assert pins(segs, words)[0] == {}

def test_an_nc_word_between_two_free_ends_marks_neither():
    segs, words, ends = unit(20, 20, 'U156', ['8', '9'])
    words.append(['NC', 50, 32, 56, 38])   # 3.6 pt from stub 8's end (48, 30) and from stub 9's end (48, 40)
    out, _ = pins(segs, words)
    assert [(p['nc'], p['net']) for p in out['U156'].values()] == [(False, None), (False, None)]

def test_a_pin_on_a_bubble_in_its_own_path_joins_the_body_past_the_bubble():
    # a 68000-style pin: the stub runs from a wire to an inversion bubble (a curve) 4 pt off the body's left side,
    # and is a path of its own
    segs, words, _ = unit(20, 20, 'U100', ['1'])
    segs += [seg(8, 40, 16, 40, B, (7, 0)), seg(0, 40, 8, 40, W, (9, 0))]
    words.append(['22', 9, 34, 13, 39.5])
    out, nets = pins(segs, words)
    assert sorted(out['U100']) == ['1', '22'] and out['U100']['22']['at'] == (8, 40)

def test_a_package_name_is_not_a_reference():
    segs, words, _ = unit(20, 20, 'U141', ['2'])
    words.append(['SO14', 22, 40, 38, 46])
    assert sorted(pins(segs, words)[0]) == ['U141']

def test_a_value_on_a_stubs_outer_end_is_not_its_pin_number():
    # A4000T page index 15, R800C: the value 47 is printed over the outer end of pin 2's stub, and the small "2" sits
    # just above the stub by the body
    segs, words, _ = unit(20, 20, 'R800C', [], left=[])
    segs += [seg(40, 30, 48, 30, B, (1, 0)), seg(48, 30, 70, 30, W, (9, 0))]
    words += [['2', 41, 24, 45, 28], ['47', 43, 27, 50, 33]]
    out, _ = pins(segs, words)
    assert sorted(out['R800C']) == ['2'] and out['R800C']['2']['at'] == (48, 30)

def test_a_part_type_is_not_a_reference():
    # A4000T page index 9: the only word by U570's power unit is its type, MC1488
    segs, words, _ = unit(20, 20, 'MC1488', ['14', '1'])
    assert pins(segs, words)[0] == {}

def test_a_reference_that_does_not_fit_the_unit_is_not_taken():
    # A1200 page index 4: an IC whose own reference is far away, with a resistor's reference beside its 1G/2G pins
    segs, words, _ = unit(20, 20, 'R371', ['1', '19'])
    assert pins(segs, words)[0] == {}
    segs, words, _ = unit(20, 20, 'R371', ['1', '2'])
    assert sorted(pins(segs, words)[0]['R371']) == ['1', '2']

def test_an_nc_pin_name_inside_another_chip_does_not_make_a_wired_pin_nc():
    # stub pin 8 of U156 wired to U157, whose pin has no stub (the wire ends on its outline) and is named NC inside it
    segs, words, _ = unit(20, 20, 'U156', ['8'])
    segs += rect(80, 20, 100, 50, (20, 0)) + [seg(48, 30, 80, 30, W, (9, 0))]
    words += [['U157', 82, 40, 98, 46], ['NC', 81.5, 27, 87, 32]]
    out, nets = pins(segs, words)
    assert out['U156']['8'] == {'at': (48, 30), 'page': 3, 'net': net_of(nets, len(segs) - 1), 'nc': False}

def test_a_transistors_arrowhead_is_not_a_pin_stub():
    # A4000T page index 8, Q500: the emitter is a slanted line, and its arrowhead's straight edge sits by the "2"
    segs = [seg(20, 10, 20, 20, B, (0, 0)), seg(20, 20, 20, 30, B, (0, 0)),   # the base bar
            seg(12, 20, 20, 20, B, (1, 0)), seg(0, 20, 12, 20, W, (9, 0)),    # the base stub, on a wire
            seg(20, 24, 28, 30, B, (1, 1)), seg(24, 30, 28, 30, B, (1, 2))]   # emitter and arrowhead edge
    words = [['1', 13, 15, 16, 19.5], ['2', 24, 31, 27, 35], ['Q500', 30, 15, 45, 22]]
    assert sorted(pins(segs, words)[0]['Q500']) == ['1']

def test_the_number_of_a_pin_drawn_with_no_stub_is_not_given_to_the_stub_beside_it():
    # A4000T page index 2, U150: R_W is a wire ending on the body outline with "26" above it; the stub above is DS,
    # whose own number is not read
    segs, words, _ = unit(20, 20, 'U150', [], left=['1'])
    words = [w for w in words if w[0] != '1']
    segs += [seg(0, 30, 12, 30, W, (9, 0)), seg(0, 40, 20, 40, W, (10, 0))]
    words.append(['26', 13, 34.5, 17, 39.5])
    out, nets = pins(segs, words)   # since 19 December 2026 the pin with no stub is read itself: 26, never DS's 1
    assert out == {'U150': {'26': {'at': (12, 40), 'page': 3, 'net': net_of(nets, len(segs) - 1), 'nc': False}}}

def test_a_number_between_its_stub_and_the_next_is_read_as_neither():
    # A4000T page index 4, U200's top edge: rotated numbers sit 0.93 pt right of their own stub, with the next stub's
    # line on the box's right edge
    segs = rect(20, 20, 60, 50, (0, 0))
    xs = [28, 34.67, 41.33]
    for k, x in enumerate(xs):
        segs += [seg(x, 20, x, 12, B, (1 + k, 0)), seg(x, 12, x, 0, W, (9 + k, 0))]   # a path per stub, as there
    words = [['U200', 30, 30, 50, 38]] + [[n, x + 0.93, 13, x + 6.73, 19] for n, x in zip(['20', '19', '23'], xs)]
    out, _ = pins(segs, words)
    right = dict(zip(['20', '19', '23'], xs))
    assert all(p['at'][0] == right[n] for n, p in out.get('U200', {}).items()), out

def test_an_ambiguous_number_blocks_the_stubs_it_is_between():
    # A2000 page index 9, U101: "53" sits on its own _UDS stub with _LDS's stub 0.98 pt above it (ambiguous), and
    # "22" below it belongs to R/W, a wire running through its box to the body with no stub, 0.96 pt below _UDS
    segs = rect(20, 20, 40, 60, (0, 0)) + [
        seg(12, 24.22, 20, 24.22, B, (1, 0)), seg(0, 24.22, 12, 24.22, W, (9, 0)),   # _LDS
        seg(12, 30, 20, 30, B, (2, 0)), seg(0, 30, 12, 30, W, (10, 0)),              # _UDS
        seg(0, 35.22, 20, 35.22, W, (11, 0))]                                         # R/W, no stub
    words = [['U101', 22, 40, 38, 46], ['53', 12.5, 25.2, 16.5, 30.36], ['22', 13.6, 30.96, 17.6, 35.56]]
    out, _ = pins(segs, words)
    assert all(p['at'] != (12, 30) for p in out.get('U101', {}).values()), out

def cap(x, y, pid):
    """A capacitor drawn upright at (x, y): two plates and their leads, no pin numbers."""
    return [seg(x, y, x, y + 6, B, (pid, 0)), seg(x - 4, y + 6, x + 4, y + 6, B, (pid, 1)),
            seg(x - 4, y + 8, x + 4, y + 8, B, (pid, 2)), seg(x, y + 8, x, y + 14, B, (pid, 3))]

def test_a_reference_nearer_another_body_names_no_unit():
    # A2000 page index 2: C242 sits by its own capacitor; the op-amp unit beside it has its reference far away
    segs, words, _ = unit(20, 20, 'X', ['1', '2'])
    words = words[1:]
    segs += cap(70, 25, 30)
    words.append(['C242', 52, 28, 64, 34])   # 4.5 pt from the IC box, 2 pt from the capacitor
    assert pins(segs, words)[0] == {}

def test_a_reference_by_an_unnumbered_unit_does_not_drift_to_the_numbered_one():
    # A2000 page index 2: EMI240's own pins were not read; its label must not go to EMI239 above, whose own label
    # lies on a wire
    segs, words, _ = unit(20, 20, 'EMI239', ['1', '2'])
    segs.append(seg(48, 30, 80, 30, W, (9, 0)))
    words[0][1:] = [50, 26, 62, 30.5]   # on the wire: a net label, not a reference
    segs += rect(20, 52, 40, 82, (20, 0))   # EMI240's body, its numbers not read
    words.append(['EMI240', 22, 54, 38, 60])
    assert pins(segs, words)[0] == {}

A4000T_ROOT = os.path.join(ROOT, 'schematics', 'A4000T_R4.pdf')

_real = {}
def real_pins(page, name='A4000T_R4'):
    """page_pins of one page of a schematic, cached across tests."""
    import schematics
    if name not in _real:
        pdf = next(p for p in (os.path.join(ROOT, d, name + '.pdf') for d in ('sources/schematics', 'schematics'))
                   if os.path.exists(p))
        _real[name] = {'svg': schread.svg_pages(pdf), 'words': schematics.parse_words(schematics._words(pdf))}
    r = _real[name]
    if page not in r:
        segs, dots = schread.page_geometry(r['svg'][page])
        r[page] = schread.page_pins(segs, dots, r['words'][page]['words'], page)
    return r[page]

def has_pdf(name): return any(os.path.exists(os.path.join(ROOT, d, name + '.pdf')) for d in ('sources/schematics', 'schematics'))
needs_a4000t = pytest.mark.skipif(not has_pdf('A4000T_R4'), reason='needs the A4000T schematic')
needs_a2000 = pytest.mark.skipif(not has_pdf('A2000_R6'), reason='needs the A2000 schematic')

@needs_a4000t
def test_u156_on_the_real_sheet():
    u156 = real_pins(2)['U156']
    assert sorted(u156, key=int) == [str(n) for n in range(1, 15)]   # four gates and the power unit
    assert u156['8']['nc'] is True and u156['8']['net'] is None
    assert u156['9']['net'] is not None and u156['9']['net'] == u156['12']['net']   # both inputs tied to ground

@needs_a4000t
def test_no_value_or_part_type_is_read_as_a_pin_or_part_on_the_real_sheet():
    assert set(real_pins(15).get('R800C', {})) <= {'1', '2'}   # pin 2 has the value 47 beside it: 2 or nothing
    assert 'MC1488' not in real_pins(9)
    import re
    for page in (1, 2, 3, 8, 9, 15):
        for ref, pins_ in real_pins(page).items():
            if re.match(r'(R|C|CE|EC|ER)\d', ref):
                assert max(int(n) for n in pins_) <= 2, (page, ref, sorted(pins_))
    u200 = {n: p['at'] for n, p in real_pins(4).get('U200', {}).items()}
    assert u200.get('20') != (494.738, 240.91) and u200.get('19') != (501.402, 240.91)   # really 19 and 23

@needs_a2000
def test_no_reference_drifts_to_a_neighbours_unit_on_the_real_sheet():
    out = real_pins(2, 'A2000_R6')
    assert '3' not in out.get('C242', {})   # an LF347 unit's output, its own reference below the triangle
    assert all(abs(p['at'][1] - 570.66) > 1 for p in out.get('EMI240', {}).values())   # EMI239's pins
    assert all(p['at'] != (715.461, 565.441) for p in real_pins(9, 'A2000_R6').get('U101', {}).values())   # pin 53

# ---- a whole schematic ----
def page(ref, words=(), extra=(), num='1'):
    """One page: ref's pin num at (48, 30) with a wire to (100, 30), plus extra segments and words."""
    segs, w, _ = unit(20, 20, ref, [num])
    segs = segs + [seg(48, 30, 100, 30, W, (9, 0))] + list(extra)
    return segs, [], w + [list(x) for x in words]

def names(pages):
    pins, problems = schread.read_pages(pages)
    return {ref: {n: p[0] for n, p in ps.items()} for ref, ps in pins.items()}, problems

def test_same_name_on_two_sheets_is_one_net():
    # the names come from off-sheet ports: a name from label words alone on two nets is not trusted (see below)
    p1 = page('U1', [['_STERM', 114, 27, 134, 33]], port(100, 30, 40))
    p2 = page('U2', [['~STERM', 114, 27, 134, 33]], port(100, 30, 40))
    out, problems = names([p1, p2])
    assert out == {'U1': {'1': '_STERM'}, 'U2': {'1': '_STERM'}} and problems == []
    pins, _ = schread.read_pages([p1, page('U2')])
    assert pins['U1']['1'] == ['_STERM', 0, 48, 30] and pins['U2']['1'] == ['', 1, 48, 30]   # no name: no join

def test_a_label_only_name_on_two_separate_nets_is_dropped():
    # two joysticks' connector text FIRE on two lines that no port joins (A2000 page 3): no join, both ''
    out, problems = names([page('U1', [['FIRE', 60, 25, 80, 29.8]]), page('U2', [['FIRE', 60, 25, 80, 29.8]])])
    assert out == {'U1': {'1': ''}, 'U2': {'1': ''}}
    assert problems == ['FIRE is only a label, on 2 nets not joined by a port, power or ground symbol: '
                        'page 1 at (60, 25), page 2 at (60, 25); left unnamed']
    p1 = page('U1', [['_STERM', 114, 27, 134, 33]], port(100, 30, 40))   # with a port giving it, labels join
    out, problems = names([p1, page('U2', [['~STERM', 60, 25, 80, 29.8]])])
    assert out == {'U1': {'1': '_STERM'}, 'U2': {'1': '_STERM'}} and problems == []

def test_text_at_a_symbols_edge_or_by_a_pin_number_is_pin_text():
    # a connector's side (a long line) with its pin's function text just past it, on the wire running through
    edge = [seg(100, 10, 100, 50, B, (30, 0)), seg(100, 30, 140, 30, W, (9, 1))]
    out, _ = names([page('U1', [['FIRE', 101.9, 25, 112, 29.8]], edge)])
    assert out == {'U1': {'1': ''}}
    out, _ = names([page('U1', [['FIRE', 47.5, 25, 57, 29.8]])])   # 2.5 pt past the pin's number '1' (41 to 45)
    assert out == {'U1': {'1': ''}}
    out, _ = names([page('U1', [['FIRE', 60, 25, 80, 29.8]])])   # a label along the wire, away from both
    assert out == {'U1': {'1': 'FIRE'}}

def test_polarity_stays_apart():
    out, _ = names([page('U1', [['STERM', 60, 25, 80, 29.8]]), page('U2', [['_STERM', 60, 25, 80, 29.8]])])
    assert out == {'U1': {'1': 'STERM'}, 'U2': {'1': '_STERM'}}

def test_a_net_with_two_names_is_left_unnamed_and_reported():
    out, problems = names([page('U1', [['_STERM', 55, 25, 70, 29.8], ['_CBACK', 75, 25, 95, 29.8]])])
    assert out == {'U1': {'1': ''}}
    assert len(problems) == 1 and 'page 1' in problems[0] and '_CBACK at (75, 25)' in problems[0] and '_STERM' in problems[0]

def test_numbers_marks_references_values_and_types_do_not_name_a_net():
    for word in ('47', 'NC', 'R67', 'C154A', '680', '2.7k', '0.1uF', '22pF', '1N4148', 'LF347', 'MC1488', '74F00', '+'):
        out, problems = names([page('U1', [[word, 60, 25, 80, 29.8]])])
        assert out == {'U1': {'1': ''}} and problems == [], word

def test_a_pin_name_inside_a_body_does_not_name_a_net():
    extra = rect(100, 20, 130, 50, (30, 0))   # the wire ends on another chip's outline, with its pin's name inside
    out, _ = names([page('U1', [['A0', 101, 26, 110, 29.9]], extra)])
    assert out == {'U1': {'1': ''}}

def ground(x, y, pid):
    """A ground symbol whose stem's free end is at (x, y), pointing down."""
    return [seg(x - 6, y + 6, x + 6, y + 6, B, (pid, 0)), seg(x - 3.6, y + 8.4, x + 3.6, y + 8.4, B, (pid, 1)),
            seg(x - 1.2, y + 10.8, x + 1.2, y + 10.8, B, (pid, 2)), seg(x, y + 6, x, y, B, (pid, 3))]

def test_a_ground_symbol_names_its_net():
    out, _ = names([page('U1', extra=[seg(100, 30, 100, 40, W, (9, 1))] + ground(100, 40, 40))])
    assert out == {'U1': {'1': 'GND'}}
    bars = ground(100, 40, 40)[:3] + [seg(100, 46, 100, 40, B, (40, 3))]
    out, _ = names([page('U1', extra=[seg(100, 30, 100, 46, W, (9, 1))] + bars[:2] + [bars[3]])])   # two bars: no ground
    assert out == {'U1': {'1': ''}}
    noted = page('U1', [['AUDIO', 95, 52, 105, 55]], [seg(100, 30, 100, 40, W, (9, 1))] + ground(100, 40, 40))
    assert names([noted])[0] == {'U1': {'1': ''}}   # a ground with a word by it is another ground (audio)

def port(x, y, pid):
    """An off-sheet port 12 x 6 pt, its flat end at x, its tip at x + 12, centred on y (a pentagon)."""
    return [seg(x, y - 3, x + 9, y - 3, B, (pid, 0)), seg(x + 9, y - 3, x + 12, y, B, (pid, 0)),
            seg(x + 12, y, x + 9, y + 3, B, (pid, 0)), seg(x + 9, y + 3, x, y + 3, B, (pid, 0)),
            seg(x, y + 3, x, y - 3, B, (pid, 0))]

def test_an_off_sheet_port_names_its_net_and_joins_sheets():
    p1 = page('U1', [['_STERM', 114, 27, 134, 33]], port(100, 30, 40))   # wire ends on the flat end: name past the tip
    p2 = page('U2', [['~STERM', 60, 25, 80, 29.8]])
    out, _ = names([p1, p2])
    assert out == {'U1': {'1': '_STERM'}, 'U2': {'1': '_STERM'}}
    far = page('U1', [['_STERM', 124, 27, 144, 33]], port(100, 30, 40))   # 12 pt past the tip: too far
    assert names([far])[0] == {'U1': {'1': ''}}

def test_a_ports_name_does_not_name_the_wire_ending_beside_it():
    # a second port, on a shorter wire under the first, has its name past its tip and right by the end of wire 1
    second = [seg(60, 36, 80, 36, W, (9, 2))] + port(80, 36, 41)
    p = page('U1', [['_STERM', 114, 27, 134, 33], ['SCSTATE', 94, 31, 118, 37]], port(100, 30, 40) + second)
    assert schread.wire_nets(p[0], [], p[2])[0]['names'] >= {'SCSTATE'}   # it touches wire 1's end
    out, problems = names([p])
    assert out == {'U1': {'1': '_STERM'}} and problems == []

def test_a_power_word_by_a_free_wire_end_names_it():
    out, _ = names([page('U1', [['+5V', 97, 18, 104, 22]], [seg(100, 30, 100, 26, W, (9, 1))])])   # circle not drawn
    assert out == {'U1': {'1': '+5V'}}
    out, _ = names([page('U1', [['+5V', 97, 8, 104, 12]], [seg(100, 30, 100, 26, W, (9, 1))])])   # 14 pt, 3.5 heights: too far
    assert out == {'U1': {'1': ''}}
    stem = [seg(100, 30, 100, 26, W, (9, 1)), seg(100, 26, 100, 22, B, (50, 0))]   # a stem drawn as a symbol line
    out, _ = names([page('U1', [['+5V', 97, 14, 104, 18]], stem)])
    assert out == {'U1': {'1': '+5V'}}

def test_nc_pins_and_pins_read_on_two_pages():
    segs, words, _ = unit(20, 20, 'U1', ['8'])
    out, _ = names([(segs, [], words + [['NC', 51, 27, 57, 33]])])
    assert out == {'U1': {'8': 'NC'}}
    out, problems = names([page('U1', [['_STERM', 60, 25, 80, 29.8]]), page('U1')])
    assert out == {} and problems == ['page 2: U1 pin 1 is read on pages 1 and 2, left out']

def test_read_pdf_reads_once_and_caches(tmp_path, monkeypatch):
    import schematics
    pdf = tmp_path / 'x.pdf'; pdf.write_bytes(b'%PDF-1.4 test')
    p = page('U1', [['_STERM', 60, 25, 80, 29.8]])
    calls = []
    monkeypatch.setattr(schread, 'svg_pages', lambda f: calls.append(f) or ['<svg/>'])
    monkeypatch.setattr(schread, 'page_geometry', lambda s: (p[0], p[1]))
    monkeypatch.setattr(schematics, '_words', lambda f: '')
    monkeypatch.setattr(schematics, 'parse_words', lambda h: [{'w': 1, 'h': 1, 'words': p[2]}])
    first = schread.read_pdf(str(pdf), 'X', str(tmp_path / 'sch'))
    assert first == {'U1': {'1': ['_STERM', 0, 48, 30]}}
    import hashlib
    cache = tmp_path / 'sch' / f"X-{hashlib.sha256(b'%PDF-1.4 test').hexdigest()[:12]}-pins.json"
    assert cache.exists()
    assert schread.read_pdf(str(pdf), 'X', str(tmp_path / 'sch')) == first and len(calls) == 1   # from the cache

@needs_a2000
def test_joystick_connector_text_joins_nothing_on_the_a2000(tmp_path):
    pdf = next(p for p in (os.path.join(ROOT, d, 'A2000_R6.pdf') for d in ('sources/schematics', 'schematics'))
               if os.path.exists(p))
    out = schread.read_pdf(pdf, 'A2000_R6', str(tmp_path))
    # page 3: CN200 and CN201 both have pin text FIRE and FORWARD on the line to their EMI filters
    assert out['EMI241']['1'][0] != 'FIRE' and out['EMI238']['1'][0] != 'FIRE'
    assert out['EMI234']['2'][0] != 'FORWARD' and out['EMI230']['2'][0] != 'FORWARD'
    named = [v[0] for ps in out.values() for v in ps.values() if v[0] not in ('', 'NC')]
    assert 'FIRE' not in named and 'FORWARD' not in named

@needs_a4000t
def test_a4000t_u156(tmp_path):
    pdf = next(p for p in (os.path.join(ROOT, d, 'A4000T_R4.pdf') for d in ('sources/schematics', 'schematics'))
               if os.path.exists(p))
    out = schread.read_pdf(pdf, 'A4000T_R4', str(tmp_path))
    assert out['U156']['8'][0] == 'NC'
    assert out['U156']['9'][0] == 'GND'   # both inputs of the gate to the ground symbol (page 3 of the PDF)
    # R67 (pull-up on _STERM, page 2) has no pin numbers drawn, so it is not read. P652 pin 19 (I03, page 12) runs
    # straight to the _STERM off-sheet port; SCSTATE, the port below's name, touches the end of its wire.
    assert out['P652']['19'][0] == '_STERM' and out['P652']['19'][1] == 11

# ---- found measuring against the answer key (Task 5) ----
def test_a_ground_symbols_note_does_not_name_the_wire_beside_it():
    # A4000 Rev B page 9: AUDIO under a ground symbol by C446 sits 2.3 pt above the wire from U402 pin 7 to C431
    gnd = [seg(100, 0, 100, 10, W, (9, 5))] + ground(100, 10, 40)   # bars down to y 20.8
    out, problems = names([page('U1', [['AUDIO', 95, 23.5, 105, 28.5]], gnd)])
    assert out == {'U1': {'1': ''}} and problems == []

PIN_RED = '33.3,0.0,0.0'   # the colour these sheets draw pin numbers and pin text in; labels are black

def test_word_colours_come_from_their_glyphs():
    body = ('<g fill="rgb(33.332825%, 0%, 0%)" fill-opacity="1"><use xlink:href="#glyph-0-0" x="61" y="29"/>'
            '<use xlink:href="#glyph-0-1" x="66" y="29"/></g>'
            '<g fill="rgb(0%, 0%, 0%)" fill-opacity="1"><use xlink:href="#glyph-0-0" x="91" y="29"/></g>'
            '<g transform="matrix(1,0,0,1,100,0)"><g fill="rgb(0%, 0%, 0%)"><use xlink:href="#glyph-0-0" x="21" y="49"/></g>'
            '<g fill="rgb(33.332825%, 0%, 0%)"><use xlink:href="#glyph-0-0" x="26" y="49"/></g></g>')
    words = [['_KBCLK', 60, 25, 80, 29.8], ['+W182', 90, 25, 100, 29.8], ['MIXED', 120, 45, 130, 49.8], ['NONE', 0, 0, 5, 5]]
    assert schread.word_colours(svg(body), words) == [PIN_RED, '0.0,0.0,0.0', None, None]

def test_text_drawn_in_the_pin_colour_does_not_name_a_net():
    # A4000 Rev B page 4: CN175's pin text _KBCLK, drawn in red past each pin's box, on the wire to ER176
    segs, dots, words = page('U1', [['_KBCLK', 60, 25, 80, 29.8]])
    colours = [None] * (len(words) - 1)
    out, _ = names([(segs, dots, words, colours + [PIN_RED])])
    assert out == {'U1': {'1': ''}}
    out, _ = names([(segs, dots, words, colours + ['0.0,0.0,0.0'])])
    assert out == {'U1': {'1': '_KBCLK'}}

needs_a4000 = pytest.mark.skipif(not has_pdf('A4000_Rb'), reason='needs the A4000 Rev B schematic')

@needs_a4000
def test_the_a4000_keyboard_pin_text_and_audio_ground_note_name_nothing(tmp_path):
    pdf = next(p for p in (os.path.join(ROOT, d, 'A4000_Rb.pdf') for d in ('sources/schematics', 'schematics'))
               if os.path.exists(p))
    out = schread.read_pdf(pdf, 'A4000_Rb', str(tmp_path))
    assert out['CN175']['5'][0] != '_KBCLK' and out['EC183']['2'][0] != '_KBCLK'   # page 4
    assert out['U402']['7'][0] != 'AUDIO' and out['R403F']['1'][0] != 'AUDIO'       # page 9

# ---- 19 December 2026: pins with no stub, rotated power symbols, part labels ----
def bare(x, y, ref, side_len=30, pid=0):
    """A 20 x side_len pt body at (x, y), ref inside, and a wire ending straight on its right side at y + 10 with no
    stub, its number just above the wire by the body (A4000 Paula's LEFT, RIGHT, P0X)."""
    segs = rect(x, y, x + 20, y + side_len, (pid, 0)) + [seg(x + 20, y + 10, x + 70, y + 10, W, (9, 0))]
    return segs, [[ref, x + 2, y + 12, x + 18, y + 18], ['34', x + 21, y + 5, x + 25, y + 9.5]]

def test_a_pin_with_no_stub_is_read():
    segs, words = bare(20, 20, 'U400')
    out, nets = pins(segs, words)
    assert out == {'U400': {'34': {'at': (48, 30), 'page': 3, 'net': net_of(nets, 4), 'nc': False}}}
    out, _ = names([(segs, [], words + [['LEFT', 70, 25, 85, 29.8]])])
    assert out == {'U400': {'34': 'LEFT'}}

def test_a_pin_with_no_stub_is_not_read_when_unclear():
    segs, words = bare(20, 20, 'U400')
    words.append(['35', 41, 30.5, 45, 35])   # a second number just under the wire: which pin is whose is unclear
    assert pins(segs, words)[0] == {}
    segs, words = bare(20, 20, 'U400', side_len=12)   # a short side: a port or a resistor, not a chip
    assert pins(segs, words)[0] == {}
    segs, words = bare(20, 20, 'U400')
    segs[4] = seg(40, 20.5, 90, 20.5, W, (9, 0))   # on a corner: either side's pin
    words[1][1:] = [41, 15.5, 45, 20]
    assert pins(segs, words)[0] == {}

def test_a_power_symbol_turned_sideways_names_its_net():
    # A4000 Rev B page 11: the wire runs up from the connector and the -12V symbol's stem turns right at its end, the
    # circle and the rotated -12V past it
    up = [seg(100, 30, 100, 20, W, (9, 1)), seg(100, 20, 103, 20, B, (50, 0))]
    out, _ = names([page('U1', [['-12V', 106.7, 15, 112.3, 26.4]], up)])
    assert out == {'U1': {'1': '-12V'}}
    stub = up + [seg(103, 5, 103, 35, B, (51, 0))]   # the short line ends on an outline: a pin stub, not a stem
    out, _ = names([page('U1', [['-12V', 106.7, 15, 112.3, 26.4]], stub)])
    assert out == {'U1': {'1': ''}}

def test_part_references_and_values_never_name_a_net():
    # A600 page 8: the EMI filter E520's label sits on the line from U7 pin 26 to D572
    for word in ('E520', 'E321', 'R12', 'C5', 'FB3', 'TP3', 'RN1', '10K', '100nF', '4.7K', '10uF/16V'):
        out, problems = names([page('U1', [[word, 60, 25, 80, 29.8]])])
        assert out == {'U1': {'1': ''}} and problems == [], word
    for word in ('E', 'PE12', 'PAD11', 'BFC0', 'SIZ0'):   # signals: the E clock, Gayle's PE12, Akiko's PAD11
        out, _ = names([page('U1', [[word, 60, 25, 80, 29.8]])])
        assert out == {'U1': {'1': word}}, word

needs_a600 = pytest.mark.skipif(not has_pdf('A600_R2'), reason='needs the A600 Rev 2 schematic')

@needs_a600
def test_no_filter_label_names_a_net_on_the_a600(tmp_path):
    pdf = next(p for p in (os.path.join(ROOT, d, 'A600_R2.pdf') for d in ('sources/schematics', 'schematics'))
               if os.path.exists(p))
    out = schread.read_pdf(pdf, 'A600_R2', str(tmp_path))
    import re
    named = {v[0] for ps in out.values() for v in ps.values()}
    assert not [n for n in named if re.match(r'^E\d+$', n)]
    assert out['U7']['26'][0] != 'E520' and out['D572']['1'][0] != 'E520'

@needs_a4000
def test_the_a4000_paula_pins_with_no_stub_are_read(tmp_path):
    pdf = next(p for p in (os.path.join(ROOT, d, 'A4000_Rb.pdf') for d in ('sources/schematics', 'schematics'))
               if os.path.exists(p))
    out = schread.read_pdf(pdf, 'A4000_Rb', str(tmp_path))
    u400 = out['U400']   # page 9: wires straight onto Paula's sides
    assert u400['35'][0] == 'POT_0X' and u400['38'][0] == 'POT_1X' and u400['42'][0] == 'DKWE'
    assert '4' not in out.get('U102', {}) and '6' not in out.get('U102', {})   # numbers overlapping a tap's wire

def test_a_pin_with_no_stub_joins_no_other_part():
    # A500 Rev 6 page 5: a symbol line ending on a no-stub pin's wire, by the chip, must not join that chip to the part
    # it belongs to (it made U3, U5 and RP501 one unit with three references, and lost all their pins)
    segs, words = bare(20, 20, 'U400')
    s5, w5, _ = unit(46, 60, 'U5', ['1'], pid=20)
    segs += s5 + [seg(47, 30, 47, 60, B, (20, 1))]   # U5's line up to U400's wire, 7 pt from U400's side
    out, _ = pins(segs, words + w5)
    assert sorted(out) == ['U400', 'U5'] and list(out['U400']) == ['34'] and list(out['U5']) == ['1']

def test_a_wire_between_two_chips_with_no_stubs_joins_neither():
    # A500 Rev 6 page 5: a wire straight from U3's side to U5's: each end a pin of its own chip, the two never one unit
    segs, words = bare(20, 20, 'U3')
    segs[4] = seg(40, 30, 70, 30, W, (9, 0))
    segs += rect(70, 20, 90, 50, (20, 0))   # U5, its left side at the wire's other end
    words += [['U5', 72, 32, 88, 38], ['7', 65, 25, 69, 29.5]]
    out, _ = pins(segs, words)
    assert list(out['U3']) == ['34'] and list(out['U5']) == ['7'] and out['U5']['7']['at'] == (62, 30)
