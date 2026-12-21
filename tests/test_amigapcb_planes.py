"""The answer key for the VCC and GND plane tracing: on Chris's boards that have a netlist, every pin the tracing joins
to a plane's main region must carry that supply's netlist name. Measured 21 December 2026 (see HANDOFF.md)."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import amigapcb_board

DATA = os.path.join(ROOT, 'sources', 'amigapcb_data', 'boards')
# The supply names each board's netlist gives the plane pins (the A1200 Rev 2B data names its ground VIDEO).
SUPPLY = {'a1200r1d1': ('VCC', 'GROUND'), 'a1200r2b': ('VCC', 'VIDEO'), 'a4k': ('+5V', 'GROUND'), 'a4kr2': ('+5V', 'GROUND'),
          'a4ktr4': (None, 'GROUND'), 'a600r2a': ('VCC', 'GROUND'), 'cd32r3': ('VCC', 'GROUND'), 'cd32r4': ('VCC', 'GROUND')}
# Where the plane artwork and the netlist disagree in Chris's data. A4000T Rev 4: CN450 pin 4 (PIXELSW in the
# netlist, on node 865) sits in a thermal relief of the GND plane. A pin the netlist names nothing is no disagreement.
KNOWN = {('a4ktr4', 'GND'): {'CN450.4'}}

@pytest.mark.skipif(not os.path.isdir(DATA), reason='sources/ missing: run tools/fetch_sources.py first')
@pytest.mark.parametrize('board', sorted(SUPPLY))
def test_the_planes_main_region_holds_only_its_supply(board):
    got = amigapcb_board.plane_check(os.path.join(DATA, board, 'parts.json'))
    for plane, want in zip(('VCC', 'GND'), SUPPLY[board]):
        if want is None:   # the A4000T Rev 4's VCC layer is a copy of its GND artwork: not a VCC plane
            assert got[plane]['same_art']; continue
        wrong = {p for n, ps in got[plane].items() if n not in ('', want, 'missed', 'same_art') for p in ps}
        assert wrong == KNOWN.get((board, plane), set()), (board, plane)
        assert len(got[plane][want]) >= 6, (board, plane)
        missed = got[plane]['missed'][want]
        assert missed.get('edge', 0) + missed.get('island', 0) + missed.get('clearance', 0) <= 0.25 * len(got[plane][want])
