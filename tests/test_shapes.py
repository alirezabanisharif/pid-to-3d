"""What flanges, bolts and valves look like, and where their dimensions come from. All catalogue numbers are made up."""
import copy
import math

import pytest

from pid23d import standards as S
from pid23d.build import Model3D
from pid23d.dims import DRILLING, FLANGE
from pid23d.export import mto, write_pcf
from pid23d.html import write_html
from pid23d.reading import convert
from pid23d.shapes import dress, flange_disc, joints, reference, valve_size, valve_sizes
from pid23d.step import StepWriter, hole_centres, model_to_step
from pid23d.stepcheck import Check
from test_reading import reading, routing_input


def comp(t, a, b, size=4, **kw):
    return {"type": t, "ep1": a, "ep2": b, "size": size, "od": S.od_m(size), "cls": "A15", "tag": "L1", "ins": 0.0, **kw}


def row(kinds, size=4):
    """Flanged items one behind the other along E, 2 m apart, each between two weld-neck flanges."""
    out = []
    for i, (t, L, kw) in enumerate(kinds):
        x, y = 2.0 * i, S.flange(size, "A15")["y"]
        out += [comp("FLANGE", [x - y, 0, 1], [x, 0, 1], size, face="ep2"), comp("GASKET", [x, 0, 1], [x, 0, 1], size),
                comp(t, [x, 0, 1], [x + L, 0, 1], size, **kw), comp("GASKET", [x + L, 0, 1], [x + L, 0, 1], size),
                comp("FLANGE", [x + L, 0, 1], [x + L + y, 0, 1], size, face="ep1")]
    return out


def model(comps):
    return {"project": {"title": "T"}, "plot": {"origin": [-2, -3], "size": [40, 6]}, "equipment": [], "nozzles": [],
            "components": comps, "supports": [], "issues": [], "notes": [], "pid": {},
            "lines": [{"tag": "L1", "size": 4, "class": "CL150", "pipe_m": 0, "elbows": 0, "valves": 0}]}


KINDS = [("VALVE", 0.229, {"vtype": "gate"}), ("VALVE", 0.292, {"vtype": "globe"}),
         ("VALVE", 0.292, {"vtype": "check", "with_flow": True}), ("VALVE", 0.229, {"vtype": "ball"}),
         ("VALVE", 0.229, {"vtype": "ball", "actuated": True}), ("VALVE", 0.229, {"vtype": "plug"}),
         ("VALVE", 0.052, {"vtype": "butterfly"}), ("VALVE", 0.353, {"vtype": "control", "actuated": True}),
         ("STRAINER", 0.25, {}), ("MISC", 0.292, {"kind": "psv"}), ("MISC", 0.01, {"kind": "fe"}),
         ("MISC", 0.01, {"kind": "blind"}), ("MISC", 0.2, {"kind": "trap"})]


def test_drilling_fits_every_flange():
    for rating, sizes in FLANGE.items():
        assert set(sizes) == set(DRILLING[rating])
        for s in sizes:
            d = S.drilling(s, None, rating)
            assert d["n"] % 4 == 0 and d["hole"] > d["d"]
            assert d["bc"] + d["hole"] < d["od"] and d["rf"] <= d["bc"] - d["d"], (rating, s)
            assert math.pi * d["bc"] / d["n"] > 1.5 * d["d"], (rating, s)       # the nuts do not touch
            assert d["stud"] > 2 * d["thk"] + 2 * d["d"], (rating, s)


@pytest.mark.parametrize("u", [[1, 0, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1], [0.6, 0.8, 0]])
def test_holes_straddle_the_centreline(u):
    h = flange_disc([0, 0, 0], u, S.drilling(4, "A15"))[1]["h"]
    c = hole_centres([0, 0, 0], u, h)
    x = reference(u)
    assert len(c) == 8
    along = sorted(math.degrees(math.acos(sum(p * q for p, q in zip(p, x)) / (h["bc"] / 2))) for p in c)
    assert along[:2] == pytest.approx([22.5, 22.5])


def test_one_set_of_long_bolts_through_a_plate_or_wafer_valve():
    comps = row([KINDS[0], KINDS[10], KINDS[6]])
    j = joints(comps)
    dr = S.drilling(4, "A15")
    assert [round(v["stud"] * 1000) if v else None for v in j.values()] == [90, 90, 105, None, 145, None]
    assert {v["n"] for v in j.values() if v} == {dr["n"]}


def test_every_type_has_its_own_solids_and_they_are_valid(tmp_path):
    m = model(row(KINDS))
    before = copy.deepcopy(m)
    d = dress(m)
    assert m == before                                          # the exported model stays as it is
    items = [c for c in d["components"] if c["type"] in ("VALVE", "STRAINER", "MISC")]
    looks = {tuple((s["k"], s["m"], str(s.get("p")), str(s.get("s"))) for s in c["shapes"]) for c in items}
    assert len(looks) == len(items)
    chk = Check(model_to_step(m, str(tmp_path / "t.step"), "T"))
    assert chk.run() == [] and chk.n_solids > 700
    page = open(write_html(m, str(tmp_path / "t.html"))).read()
    assert '"bolting": "8 x 5/8\\" x 90 mm"' in page and "Insulation" in page


def test_revolved_and_drilled_solids_are_closed(tmp_path):
    w = StepWriter()
    w.group("t")
    w.revolve([0, 0, 0], [0, 0, 1], [(0, .1), (.1, .1), (.1, .2), (.2, .2), (.3, .1), (.3, .05), (.5, 0)])
    w.drilled([1, 0, 0], [1, .03, 0], .15, {"n": 8, "d": .02, "bc": .24, "ref": [0, 0, 1]})
    w.ring([2, 0, 0], [1, 0, 1], .2, .02)
    w.hexagon([3, 0, 0], [0, 1, 0], [0, 0, 1], .03, .02)
    w.write(str(tmp_path / "s.step"))
    c = Check(str(tmp_path / "s.step"))
    assert c.run() == [] and c.n_solids == 4


def test_catalogue_heights():
    t = valve_sizes({"units": "in", "gate": {"CL150": {4: {"H": 30, "W": 11}}}, "check": {"PN16": {"DN100": {"H": 9}}}})
    assert t[("check", "PN16", 4)] == {"H": pytest.approx(0.2286)}
    z = valve_size("gate", 4, 0.1143, t[("gate", 150, 4)])
    assert (z["top"], z["wheel"], z["W"]) == pytest.approx((0.762, 0.6604, 0.2794))      # the stem rises by the pipe size


@pytest.mark.parametrize("given, message", [
    ({"gate": {"CL150": {4: {"H": 0.6}}}}, "above the|must be above"), ({"tap": {}}, "not a valve type"),
    ({"units": "ft"}, "units"), ({"gate": {"CL150": {4: {"W": 200}}}}, "H missing"),
    ({"gate": {"CL150": {4: {"H": 600, "L": 200}}}}, "CL800 only"), ({"globe": {"CL150": {4.3: {"H": 500}}}}, "size")])
def test_wrong_catalogue_heights_are_an_error(given, message):
    with pytest.raises(ValueError, match=message):
        valve_sizes(given)


@pytest.mark.parametrize("given", [False, True])
def test_open_ends_of_a_vessel_relief_valve_and_blind(tmp_path, given):
    r, ri = reading(), routing_input()
    r["items"] += [{"id": "SV1", "type": "valve", "tag": "SV1", "kind": "relief_valve", "data": {}},
                   {"id": "HV9", "type": "valve", "tag": "HV9", "kind": "gate_valve", "data": {}},
                   {"id": "O1", "type": "boundary", "text": "VENT", "kind": "vent"},
                   {"id": "O2", "type": "boundary", "text": "VENT", "kind": "vent"}]
    r["lines"] += [{"id": "L8", "size": "DN100", "from": "B1", "from_nozzle": "N8", "to": "O1", "via": ["SV1"]},
                   {"id": "L9", "size": "DN100", "from": "B1", "from_nozzle": "N9", "to": "O2", "via": ["HV9"]}]
    ri["nozzles"] += [{"equipment": "B1", "id": i, "size": "DN100", "E": e, "N": 9, "EL": 5.2, "dir": [0, 0, 1]}
                      for i, e in (("N8", 3.6), ("N9", 4.4))]
    sizes = {"gate": {"CL150": {4: {"H": 700, "W": 260}}}}
    cfg = {"tie_ins": {}, "valve_sizes": sizes}
    if given:
        cfg["relief_valves"] = {"SV1": {"inlet": {"size": 4, "rating": "CL150", "face": 170}, "H": 640,
                                        "outlet": {"size": 6, "rating": "CL300", "face": 210}}}
    m = Model3D(convert(r), ri, cfg).build()
    assert any("assumed dimensions" in i["text"] for i in m.issues) != given
    psv = next(c for c in m.components if c.get("kind") == "psv")
    cp, out = psv["cp"], psv["ep2"]
    assert cp[:2] == psv["ep1"][:2] and cp[2] > psv["ep1"][2] and out[2] == cp[2] and out[0] > cp[0]
    i = next(i for i, c in enumerate(m.components) if c.get("item_tag") == "HV9")
    v, g, b = m.components[i:i + 3]
    assert v["vdim"] == pytest.approx({"H": 0.7, "W": 0.26}) and v["stem"][2] == 0
    assert (g["type"], b["type"]) == ("GASKET", "BLIND") and v["ep2"] == g["ep1"] == b["ep1"]
    if given:
        assert cp[2] - psv["ep1"][2] == pytest.approx(0.17) and out[0] - cp[0] == pytest.approx(0.21)
        i = next(i for i, c in enumerate(m.components) if c is psv)
        assert [(c["type"], c["size"], c.get("rating")) for c in m.components[i + 1:i + 4]] == [
            ("GASKET", 6, 300), ("FLANGE", 6, 300), ("PIPE", 6, None)]
        assert any('4" x 6" relief valve SV1' in x["description"] for x in mto(m))
    text = "".join(open(f).read() for f in write_pcf(m, str(tmp_path), "t"))
    assert "    CENTRE-POINT %.1f %.1f %.1f\n    ITEM-DESCRIPTION RELIEF VALVE" % tuple(x * 1000 for x in cp) in text
    assert "SPINDLE-DIRECTION" in text
    rows = [x["description"] for x in mto(m)]
    assert any("stud bolts 5/8\" x 90 mm" in d for d in rows)


def test_small_valves_from_the_catalogue():
    r = reading()
    small = {"gate": {"CL800": {1: {"H": 180, "W": 110, "L": 95}, "3/4\"": {"H": 170, "W": 100, "L": 90}}},
             "ball": {"CL800": {1: {"H": 120, "L": 88}}}}
    m = Model3D(convert(r), routing_input(), {"tie_ins": {}, "valve_sizes": small}).build()
    v = [c for c in m.components if c["type"] == "VALVE" and c.get("small")]
    assert v
    for c in v:
        assert math.dist(c["ep1"], c["ep2"]) == pytest.approx({"ball": 0.088, "gate": 0.095}[c["vtype"]], abs=2e-4)
        assert c["vdim"]["H"] == pytest.approx({"ball": 0.12, "gate": 0.18}[c["vtype"]])


def test_wrong_relief_valve_is_an_error():
    cfg = {"tie_ins": {}, "relief_valves": {"SV9": {}}}
    with pytest.raises(ValueError, match="relief_valves SV9: not on the P&ID"):
        Model3D(convert(reading()), routing_input(), cfg)
