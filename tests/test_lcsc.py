import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import pytest
import lcsc
from models_place import fit_pins, place

KICAD = '''(kicad_pcb (version 20240108)
  (footprint "Resistor_SMD:R_0603" (layer "F.Cu") (at 10 20)
    (property "Reference" "R1") (property "Value" "10k") (property "LCSC Part #" "C25804"))
  (footprint "Capacitor_SMD:C_0603" (layer "F.Cu") (at 12 20)
    (property "Reference" "C1") (property "Value" "100n") (property "LCSC Part #" ""))
  (footprint "Package_SO:SOIC-14" (layer "B.Cu") (at 30 20 90)
    (property "Reference" "U1") (property "Value" "74F04") (property "LCSC" "C5590"))
  (footprint "Conn:Hdr" (layer "F.Cu") (at 1 1)
    (property "Reference" "J1") (property "LCSC Part #" "not a number")))'''

def lib(ref, attrs):
    return 'LIB~100~200~' + '`'.join(f'{k}`{v}' for k, v in attrs.items()) + '~0~~gge1~1~~0~~' + \
           f'#@$TEXT~P~100~190~0.8~0~0~3~~4.5~{ref}~M0~none~gge2~~0~pinpart'

def test_lcsc_numbers_come_from_kicad_footprints():
    assert lcsc.from_kicad(KICAD) == {'R1': 'C25804', 'U1': 'C5590'}   # empty and malformed numbers are left out

def test_lcsc_numbers_come_from_easyeda_footprints_with_lcsc_as_supplier():
    d = {'shape': [lib('U5', {'package': 'SOIC-14', 'BOM_Supplier': 'LCSC', 'BOM_Supplier Part': 'C40481'}),
                   lib('U6', {'package': 'PLCC-28', 'BOM_Supplier': 'Mouser', 'BOM_Supplier Part': 'C99999'}),
                   lib('R7', {'package': 'R0805', 'Supplier Part': 'C17414'}),
                   'TRACK~1~1~GND~0 0 10 10~gge9~0']}
    assert lcsc.from_easyeda(d) == {'U5': 'C40481', 'R7': 'C17414'}

def test_the_mapping_keeps_the_parts_the_board_has():
    board = {'parts': [['R1', '10k', 0, []], ['U1', '', 1, []]]}
    assert lcsc.mapping(board, {'R1': 'C25804', 'U1': 'C5590', 'R99': 'C1'}) == ([('R1', 'C25804'), ('U1', 'C5590')], ['R99'])

def component(rot='0,0,0', z='0'):
    """A tiny EasyEDA component answer: two pads 1.6 mm apart about the origin (100, 50), a model outline around them."""
    node = {'attrs': {'c_origin': '100,50', 'c_rotation': rot, 'z': z, 'uuid': 'ab' * 16, 'title': 'R0603'},
            'childNodes': [{'attrs': {'points': '96.85 48.43 103.15 48.43 103.15 51.57 96.85 51.57'}}]}
    return {'result': {'packageDetail': {'dataStr': {'head': {'x': '100', 'y': '50'}, 'shape': [
        'PAD~RECT~96.85~50~3~3.5~1~GND~1~0~~0~gge1~0~~Y~0~0~0.2~96,50',
        'PAD~RECT~103.15~50~3~3.5~1~V5~2~0~~0~gge2~0~~Y~0~0~0.2~104,50',
        'SVGNODE~' + json.dumps(node)]}}}}

def test_the_footprint_pads_and_the_models_place_in_it():
    pads, node, origin = lcsc.footprint(component('0,0,90', '-10'))
    assert {k: tuple(round(v, 3) for v in p) for k, p in pads.items()} == {'1': (-0.8, 0.0), '2': (0.8, 0.0)}
    fr = lcsc.model_frame(node, origin)
    assert fr['rot'] == [0, 0, 90] and fr['z'] == pytest.approx(-2.54) and fr['uuid'] == 'ab' * 16
    assert fr['centre'] == pytest.approx((0, 0)) and len(fr['outline']) == 1

PADS = {'1': [-80, 0], '2': [80, 0]}                  # a 0603's footprint in the mesh frame (0.01 mm, y up)
SOT = {'1': [-95, -110], '2': [95, -110], '3': [0, 110]}

def pad(n, x, y, L=0, w=90, h=95): return [n, x, y, w, h, 0, 0, L, 0]

def test_a_model_is_fitted_to_its_parts_pads_by_pin_number():
    assert fit_pins(['R1', '', 0, [pad('1', 1000, 2000), pad('2', 1160, 2000)]], PADS) == [1080, 2000, 0.0]
    assert fit_pins(['R2', '', 0, [pad('1', 1160, 2000), pad('2', 1000, 2000)]], PADS)[2] == 180.0   # pin 1 on the right
    # a SOT-23 turned a quarter: board y runs down, the model's y up
    x, y, a = fit_pins(['Q1', '', 0, [pad('1', 2110, 1095), pad('2', 2110, 905), pad('3', 1890, 1000)]], SOT)
    assert (x, y, a) == (2000, 1000, 270.0)

def test_a_bottom_part_is_turned_over_not_mirrored():
    # seen from the top, pin 1 of a SOT-23 on the bottom is mirrored: the fit finds it only with the model turned over
    x, y, a = fit_pins(['Q2', '', 1, [pad('1', 2095, 1110, 1), pad('2', 1905, 1110, 1), pad('3', 2000, 890, 1)]], SOT)
    assert (x, y, a) == (2000, 1000, 0.0)
    with pytest.raises(ValueError):
        fit_pins(['Q3', '', 0, [pad('1', 2095, 1110), pad('2', 1905, 1110), pad('3', 2000, 890)]], SOT)

def test_a_model_that_does_not_fit_its_pads_is_left_out():
    with pytest.raises(ValueError, match='times the size'):    # a 1206 on the board, the model's footprint an 0603
        fit_pins(['C9', '', 0, [pad('1', 1000, 2000, w=115, h=180), pad('2', 1300, 2000, w=115, h=180)]], PADS)
    # longer hand-soldering pads are fine: the model's pads land on them
    assert fit_pins(['C8', '', 0, [pad('1', 1000, 2000, w=108), pad('2', 1182, 2000, w=108)]], PADS) == [1091, 2000, 0.0]
    with pytest.raises(ValueError, match='lands off'):         # the right size, the pins in another order
        fit_pins(['U9', '', 0, [pad('1', 0, 0), pad('2', 200, 0), pad('3', 0, 200), pad('4', 200, 200)]],
                 {'1': [0, 0], '2': [0, -200], '3': [200, 0], '4': [200, -200]})
    with pytest.raises(ValueError, match='pins differ'):       # a three-pin part, a footprint with other numbers
        fit_pins(['Q9', '', 0, [pad('1', 0, 0), pad('2', 100, 0), pad('3', 50, 100)]], {'1': [0, 0], '4': [0, 50], '5': [50, 50]})
    with pytest.raises(ValueError, match='has no pad'):        # a pin of the part with nothing of the model on it
        fit_pins(['Q8', '', 0, [pad('1', 1000, 2000), pad('2', 1160, 2000), pad('3', 1080, 2300)]], PADS)
    # but a connector's shield lugs, which the model's footprint draws as plain holes, are no pins of it
    assert fit_pins(['J8', '', 0, [pad('1', 1000, 2000), pad('2', 1160, 2000), pad('SH1', 1080, 2300)]], PADS) == [1080, 2000, 0.0]
    with pytest.raises(ValueError):                            # through the map, as the build places it
        place(['C9', '', 0, [pad('1', 1000, 2000, w=115, h=180), pad('2', 1300, 2000, w=115, h=180)]], {'bb': [-80, -40, 0, 80, 40, 80], 'pins': [160, 80]},
              [], {'model': 'lcsc-x', 'lcsc': 'C14663', 'pads': PADS})

def test_a_through_hole_model_is_not_put_on_surface_pads():
    tht = {'bb': [-890, -155, -700, 890, 155, 2350], 'pins': [1780, 310]}
    with pytest.raises(ValueError, match='through-hole model on surface pads'):
        fit_pins(['F1', '', 0, [pad('1', 1000, 2000), pad('2', 1160, 2000)]], PADS, tht)
    smd = {'bb': [-80, -40, 0, 80, 40, 80], 'pins': [160, 80]}
    with pytest.raises(ValueError, match='surface model on through-hole pads'):
        fit_pins(['C1', '', 0, [pad('1', 1000, 2000, 2), pad('2', 1160, 2000, 2)]], PADS, smd)
    assert fit_pins(['C2', '', 0, [pad('1', 1000, 2000), pad('2', 1160, 2000)]], PADS, smd) == [1080, 2000, 0.0]

def test_every_lcsc_model_is_credited_and_its_pads_listed():
    import yaml, export_data
    root = os.path.join(os.path.dirname(__file__), '..')
    listed = yaml.safe_load(open(os.path.join(root, 'models', 'models.yaml'), encoding='utf8'))
    pads = yaml.safe_load(open(os.path.join(root, 'models', 'lcsc.yaml'), encoding='utf8')) or {}
    lc = {k for k, v in listed.items() if v['by'] == 'LCSC/EasyEDA'}
    assert lc == {k for k in listed if k.startswith('lcsc-')}
    assert {v['model'] for v in pads.values()} == lc
    assert export_data.CREDIT['LCSC/EasyEDA']['licence_url'] == 'https://easyeda.com/legal'
