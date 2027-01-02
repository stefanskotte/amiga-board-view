"""boards/<id>/pads.yaml: the file's form (tools/pads.py). What the reader does with it is in test_amigapcb.py."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import pads
from pads import PadsError

OK = {'layer': 'TOP', 'parts': ['D305', 'D306'], 'drawn': [3.81, 3.81], 'as': [1.78, 1.24], 'why': 'the Rev B has them at this size'}

def test_an_entry_names_the_parts_the_layer_both_sizes_and_the_reason():
    assert pads.check([OK], 'f') == [OK] and pads.check(None, 'f') == []

@pytest.mark.parametrize('doc, say', [
    ({'a': 1}, 'a list'), ([{**OK, 'src': 'x'}], 'exactly layer'), ([{k: v for k, v in OK.items() if k != 'why'}], 'exactly layer'),
    ([{**OK, 'layer': 'IN1'}], 'TOP or BOT'), ([{**OK, 'parts': []}], 'list of references'), ([{**OK, 'parts': 'D305'}], 'list of references'),
    ([{**OK, 'drawn': [3.81]}], 'two sizes'), ([{**OK, 'as': [1.78, 0]}], 'two sizes'), ([{**OK, 'as': ['a', 'b']}], 'two sizes'),
    ([{**OK, 'why': ' '}], 'does not say why')])
def test_a_malformed_entry_is_refused(doc, say):
    with pytest.raises(PadsError, match=say): pads.check(doc, 'f')

def test_a_board_without_the_file_has_no_entries(tmp_path):
    assert pads.load(str(tmp_path), 'none') == []

def test_every_boards_file_is_well_formed():
    for bid in sorted(os.listdir(os.path.join(ROOT, 'boards'))):
        pads.load(ROOT, bid)
