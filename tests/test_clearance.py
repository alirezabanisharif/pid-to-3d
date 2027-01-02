"""Pipes, saddles and supports keep clear of each other, and no pipe goes aside and back for nothing. Invented units."""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skills", "pid-to-3d", "scripts"))
from pid23d import standards as S  # noqa: E402
from pid23d.build import Model3D  # noqa: E402
from pid23d.checks import _beside_vessels, _loops, _posts  # noqa: E402
from pid23d.envelope import solids  # noqa: E402
from pid23d.structure import piers  # noqa: E402

LINE = '2"-P-70001-A1-N'


class Issues(list):
    def add(self, level, tag, text, source=""):
        self.append((level, tag, text))


def exchanger(nozzle_e=None):
    """A lying exchanger, 4 m long and 0.6 m in diameter, axis E 8 to 12 at N 10, EL 1.5."""
    e = {"tag": "E-701", "type": "heat_exchanger", "pos": [10, 10], "base_el": 1.2, "top_el": 1.8,
         "footprint": [[8, 9.7], [12, 9.7], [12, 10.3], [8, 10.3]]}
    nozzles = [] if nozzle_e is None else [{"equipment": "E-701", "size": '8"', "E": nozzle_e, "N": 10.0, "EL": 1.0, "dir": [0, 0, -1]}]
    ri = {"equipment": [e], "nozzles": nozzles}
    return ri, piers(ri)


def unit(ri, pts, start="offpage", supports=(), more=()):
    """A stub of a built model with one pipe along the points."""
    comps = [{"type": "PIPE", "size": 2, "tag": LINE, "ep1": list(a), "ep2": list(b)} for a, b in zip(pts, pts[1:])] + list(more)
    for e in ri["equipment"]:
        e["_solids"] = solids(e, skirt=True)
    leg = {"pts": pts, "comps": comps, "net": {"tag": LINE, "size": 2}, "start": {"kind": start}, "end": {"kind": "offpage"}}
    return SimpleNamespace(ri=ri, legs=[leg], components=comps, supports=list(supports), issues=Issues())


@pytest.mark.parametrize("at", [8.9, 9.14, 11.0])
def test_saddles_keep_clear_of_the_flange_below_the_vessel(at):
    ri, notes = exchanger(at)
    r = S.flange(8, None)["od"] / 2
    sad = ri["equipment"][0]["saddles"]
    assert len(sad) == 2 and not notes
    assert all(abs(s["c"][0] - at) - s["size"][0] / 2 - r >= S.RULES["clear_vessel"] - 0.001 for s in sad)
    assert sad[0]["c"][0] < 10 < sad[1]["c"][0]                     # one on each side of the middle


def test_saddles_stand_where_they_did_without_a_nozzle_in_the_way():
    ri, _ = exchanger()
    a, b = (s["c"][0] for s in ri["equipment"][0]["saddles"])
    assert a + b == pytest.approx(20) and b - a == pytest.approx(0.6 * (4 - 0.3))


@pytest.mark.parametrize("north,el,found", [(10.4, 1.5, "E-701"), (10.6, 1.5, None), (10.34, 0.5, "a saddle of E-701"), (10.6, 0.5, None)])
def test_a_pipe_too_near_its_own_vessel_or_saddle_is_reported(north, el, found):
    ri, _ = exchanger()
    m = unit(ri, [(6, north, el), (13, north, el), (13, 14, el)], start="nozzle")
    m.legs[0]["pts"] = [(5, 5, el), (5, 6, el), *m.legs[0]["pts"]]   # its nozzle is elsewhere
    _beside_vessels(m, ri["equipment"])
    assert ([found in t for _, _, t in m.issues] == [True]) if found else not m.issues


def test_a_loop_is_reported_only_when_the_straight_way_is_free():
    pts = [(0, 0, 1.5), (0, 3, 1.5), (0, 3, 2.25), (2, 3, 2.25), (2, 3, 1.5), (2, 6, 1.5)]
    ri, _ = exchanger()
    m = unit(ri, pts)
    _loops(m)
    assert len(m.issues) == 1 and "needless loop" in m.issues[0][2] and "0.75 m up" in m.issues[0][2]
    other = {"type": "PIPE", "size": 6, "tag": '6"-P-70002-A1-N', "ep1": [1, 0, 1.5], "ep2": [1, 6, 1.5]}
    m = unit(ri, pts)
    m.components.append(other)
    m.legs[0]["comps"] = m.components[:-1]
    _loops(m)
    assert not m.issues


def test_a_post_in_a_flange_or_in_equipment_is_an_error():
    ri, _ = exchanger()
    flange = {"type": "FLANGE", "size": 4, "tag": '4"-P-70003-A1-N', "ep1": [3, 3, 1.0], "ep2": [3.08, 3, 1.0], "cls": "A1"}
    for at, word in (((3, 3.1, 2.0), "flange"), ((10, 10, 3.0), "stands in E-701"), ((3, 5, 2.0), None)):
        m = unit(ri, [(0, 20, 2), (1, 20, 2)], supports=[{"at": at, "post": at[2], "tag": LINE, "mark": "PS-001"}], more=[flange])
        _posts(m, m.components)
        assert [word in t for _, _, t in m.issues] == ([True] if word else [])


def test_a_step_up_and_down_is_taken_out_where_the_way_is_free():
    pts = [(0, 0, 1), (0, 2, 1), (-2, 2, 1), (-2, 4, 1), (-2, 4, 1.5), (0, 4, 1.5), (0, 4, 1), (0, 8, 1)]
    grid = SimpleNamespace(node=lambda p: tuple(int(round(v / 0.25)) for v in p), xyz=lambda n: tuple(v * 0.25 for v in n),
                           passable=lambda *a: True)
    stub = SimpleNamespace(router=grid)
    new = Model3D._straighten(stub, pts, None, 0.076, set(), None, True)
    assert max(p[2] for p in new) == 1 and len(new) < len(pts)
    grid.passable = lambda *a: False
    assert Model3D._straighten(stub, pts, None, 0.076, set(), None, True) == pts
