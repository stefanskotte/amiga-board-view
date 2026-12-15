import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import fixes

BOMB = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;">]><eagle>&b;</eagle>'

def test_board_xml_with_entities_is_refused(tmp_path):
    d = tmp_path / 'scratje_a4000'; d.mkdir()
    (d / 'a4k.brd').write_text(BOMB)
    with pytest.raises(Exception, match='(?i)entit'):
        fixes.scratje_a4000_pads(str(tmp_path) + '/')
