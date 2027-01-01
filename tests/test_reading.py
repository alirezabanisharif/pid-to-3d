"""A P&ID read from a drawing (reader JSON) must give the same piping as a drawn model."""
import json
import math
import os

import pytest

from pid23d import standards as S
from pid23d.build import Model3D
from pid23d.export import mto, write_pcf
from pid23d.pidgraph import PIDGraph, parse_tag
from pid23d.reading import ReadingError, convert, layout_draft, line_tag

FMT = r"^(?:(?P<area>[A-Z]+\d+)-)?(?P<seq>LR\d+)\.(?P<fluid>\d+)-(?P<size>\d+)-\d{2}(?P<cls>[A-Z]+\d+)"


def reading():
    """Vessel -> two pumps -> vessel, a drain and a valved gauge between two branches."""
    v = lambda i, k="gate_valve", **d: {"id": i, "type": "valve", "tag": i, "kind": k, "data": d}
    return {
        "sheet": {"number": "T-1", "title": "Test", "line_format": FMT, "classes": {"HF01": {"rating": 150}}},
        "items": [
            {"id": "B1", "type": "equipment", "kind": "vessel", "data": {"D": 1800, "H": 3200}},
            {"id": "P1", "type": "equipment", "kind": "centrifugal_pump"},
            {"id": "P2", "type": "equipment", "kind": "centrifugal_pump"},
            {"id": "R1", "type": "equipment", "kind": "reactor"},
            v("AB1", "butterfly_valve"), v("AB2", "butterfly_valve"), v("AB3"), v("AB4"),
            v("AB5", "ball_valve"), v("AB6", "ball_valve"),
            v("RD1", "reducer", sizes="DN80xDN50"), v("RD2", "reducer", sizes="DN50xDN80"),
            v("F1", "orifice"),
            {"id": "PI1", "type": "instrument", "tag": "PI-1"},
            {"id": "DR", "type": "boundary", "text": "DRAIN"}],
        "lines": [
            {"id": "L1", "number": "LR001.10000-100-10HF01", "from": "B1", "from_nozzle": "N1", "to": "P1", "via": ["AB1"]},
            {"id": "L2", "from": {"line": "L1"}, "to": "P2", "via": ["AB2"]},
            {"id": "L3", "number": "LA01-LR002.10000-100-10HF01", "insulation": "H40", "from": "P1", "to": "R1", "via": ["AB3"]},
            {"id": "L4", "from": "P2", "to": {"line": "L3", "after": "AB3"}, "via": ["AB4"]},
            {"id": "L5", "size": "DN25", "from": {"line": "L3", "after": "AB3"}, "to": "PI1", "via": ["AB5"]},
            {"id": "L6", "size": "DN25", "from": {"line": "L3", "after": "AB3"}, "to": "DR", "via": ["AB6"]},
            {"id": "L7", "size": "DN80", "from": {"line": "L3", "after": "AB3"}, "to": "B1", "to_nozzle": "N2",
             "via": ["RD1", "F1", "RD2"]}]}


def routing_input():
    def eq(tag, typ, e, n, r, top):
        return {"tag": tag, "type": typ, "pos": [e, n], "base_el": 0.0, "top_el": top, "clearance": 1.0,
                "footprint": [[e - r, n - r], [e + r, n - r], [e + r, n + r], [e - r, n + r]]}

    def nz(tag, i, e, n, z, d):
        return {"equipment": tag, "id": i, "size": "DN100", "E": e, "N": n, "EL": z, "dir": d}
    return {"project": {}, "plot": {"origin": [0, 0], "size": [19, 14]},
            "equipment": [eq("B1", "vertical_vessel", 4, 9, 0.9, 5), eq("R1", "vertical_vessel", 14, 9, 1.1, 3.3),
                          eq("P1", "pump", 7.5, 3.5, 0.4, 0.7), eq("P2", "pump", 10.5, 3.5, 0.4, 0.7)],
            "nozzles": [nz("B1", "N1", 4, 9, 1.65, [0, 0, -1]), nz("B1", "N2", 5.05, 9, 4.4, [1, 0, 0]),
                        nz("P1", "S", 7.5, 4.3, 0.45, [0, 1, 0]), nz("P2", "S", 10.5, 4.3, 0.45, [0, 1, 0]),
                        nz("P1", "D", 7.5, 3.85, 0.8, [0, 0, 1]), nz("P2", "D", 10.5, 3.85, 0.8, [0, 0, 1]),
                        nz("R1", "L3i", 12.75, 9, 2.9, [-1, 0, 0])],
            "connections": []}


def test_line_numbers_of_the_project():
    assert line_tag("TA99-LR003.22010-80-10CA01", FMT) == '3"-22010-TA99.LR003-CA01'
    t = parse_tag('4"-10000-LR002-HF01-H40')
    assert (t["size_in"], t["seq"], t["cls"], t["ins"]) == (4, "LR002", "HF01", "H40")
    with pytest.raises(ReadingError):
        line_tag("something else", FMT)


def test_sizes_follow_reducers():
    g = PIDGraph(convert(reading()))
    fe = next(n for n in g.nodes.values() if n.get("tag") == "F1")
    assert {g.edge_size(fe["id"], b) for b in g.adj[fe["id"]]} == {2.0}
    assert len(g.networks()) == 2


def test_errors_in_the_reading_are_reported():
    r = reading()
    r["lines"][1]["via"] = ["AB1"]
    with pytest.raises(ReadingError, match="AB1"):
        convert(r)
    r = reading()
    r["lines"][3]["to"]["after"] = "nothing"
    with pytest.raises(ReadingError, match="not on line"):
        convert(r)


def test_every_item_reaches_the_3d_model_and_the_pcf(tmp_path):
    m = Model3D(convert(reading()), routing_input()).build()
    assert not [i for i in m.issues if i["level"] == "ERROR"], m.issues
    tags = {c.get("item_tag") for c in m.components}
    assert {"AB1", "AB2", "AB3", "AB4", "AB5", "AB6", "F1"} <= tags
    drain = next(c for c in m.components if c.get("item_tag") == "AB6")
    assert (drain["size"], drain["vtype"]) == (1.0, "ball")
    text = "".join(open(f).read() for f in write_pcf(m, str(tmp_path), "t"))
    assert "INSTRUMENT PI-1" in text and "FLOW ELEMENT" in text and "ATTRIBUTE1 CL150" in text
    # the project's class rating wins over the class letter (H.. would be read as a letter code)
    assert all(c["cls"] == "HF01" for c in m.components)


def test_a_lost_item_is_an_error():
    ri = routing_input()
    m = Model3D(convert(reading()), ri)
    m._middle = lambda *a: []
    m.build()
    lost = [i["text"] for i in m.issues if i["level"] == "ERROR"]
    assert any("AB5" in t or "stub" in t or "AB6" in t for t in lost), lost


def test_layout_draft_lists_what_it_assumed():
    d, said = layout_draft(convert(reading()))
    assert {e["tag"] for e in d["equipment"]} == {"B1", "P1", "P2", "R1"}
    b1 = d["equipment"][0]
    assert (b1["D"], b1["H"]) == (1.8, 3.2) and not any("B1: D" in s for s in said)
    assert any("positions" in s for s in said)
    assert json.dumps(d) and os.path.exists(__file__)


# ---------------------------------------------------------------- dimensions by pressure class
def pn10():
    from pid23d import standards as S
    S.clear_classes()
    S.set_classes({"HF01": {"rating": "PN 10"}, "X6": {"rating": "CL600", "schedule": "80"}})
    return S


def test_dimension_tables():
    S = pn10()
    f = S.flange(4, "HF01")                                     # EN 1092-1 type 11, DN100 PN10
    assert (f["od"], f["thk"], f["y"], f["bolts"], f["bolt"]) == (0.220, 0.020, 0.052, 8, "M16")
    assert S.flange(4, "X6")["od"] == pytest.approx(0.2732, abs=0.001)          # B16.5 class 600: 10 3/4 in
    assert S.valve_ff("gate", 4, "HF01") == 0.300 and S.valve_ff("gate", 4, "X6") == 0.432
    assert S.od_m(2.5, "HF01") == 0.0761 and S.od_m(2.5) == 0.073                # EN and ASME DN65 differ
    assert S.wall_mm(4, "X6") == 8.56 and S.wall_mm(4, "HF01") == 3.6
    assert S.valve_ff("check", 8, "B1") == 0.533                 # class 300 swing check, not the globe's 559
    assert S.tee_m(4, 2) < S.tee_c(4)                            # reducing outlet
    assert S.size_text(2.5) == '2 1/2"' and S.size_text(5, "HF01") == "DN125"
    assert S.size_in("DN65") == 2.5 and S.size_in("DN125") == 5
    for bad in ("PN11", "CL200", "heavy"):
        with pytest.raises(ValueError):
            S.parse_rating(bad)
    S.clear_classes()


def test_size_missing_in_a_table_is_reported():
    S = pn10()
    S.flange(28, "HF01")
    assert ("flange", "HF01", 28) in S.GAPS
    S.clear_classes()


def test_pn_class_through_the_chain(tmp_path):
    r = reading()
    r["sheet"]["classes"]["HF01"]["rating"] = "PN10"
    m = Model3D(convert(r), routing_input()).build()
    assert not [i for i in m.issues if i["level"] == "ERROR"]
    text = "".join(open(f).read() for f in write_pcf(m, str(tmp_path), "t"))
    assert "ATTRIBUTE1 PN10" in text
    d = " ".join(x["description"] for x in mto(m))
    assert "EN 1092-1" in d and "M16" in d and "ASME" not in d


# ---------------------------------------------------------------- pump from a vendor drawing (made-up numbers)
VENDOR = {"maker": "Acme", "model": "X", "drawing": "GA-1",
          "baseplate": {"L": 1700, "W": 700, "H": 150, "end_to_discharge": 400}, "shaft_el": 450,
          "suction": {"size": '2"', "rating": "CL300", "x": 150},
          "discharge": {"size": '1 1/2"', "rating": "CL300", "h": 240},
          "drain": {"size": '3/4"', "rating": "CL300", "x": 200, "below": 140},
          "shaft_end": 600, "dbse": 150, "motor": {"L": 480}}


def test_pump_from_the_vendor_drawing(tmp_path):
    r = reading()
    r["sheet"]["classes"]["HF01"]["rating"] = "PN10"
    ri = routing_input()
    for n in ri["nozzles"]:
        if n["equipment"] in ("P1", "P2"):
            n["service"] = "suction" if n["id"] == "S" else "discharge"
    m = Model3D(convert(r), ri, {"vendor_pumps": {"P1": VENDOR, "P2": VENDOR}}).build()
    assert not [i for i in m.issues if i["level"] == "ERROR"]
    noz = {(n["equipment"], n["id"]): n for n in m.ri["nozzles"]}
    assert [noz["P1", "S"][k] for k in ("E", "N", "EL")] == [7.5, 4.0, 0.45]       # discharge N 3.85 + 0.15
    assert noz["P1", "D"]["EL"] == 0.69 and noz["P1", "DR"]["EL"] == 0.31
    assert "vendor" not in ri["equipment"][2]                    # the input is not changed
    fl = [c for c in m.components if c["type"] == "FLANGE" and c.get("rating")]
    assert sorted(c["size"] for c in fl) == [1.5, 1.5, 2, 2] and {c["rating"] for c in fl} == {300}
    red = [c for c in m.components if c["type"] == "REDUCER" and {c["size"], c["size2"]} == {2, 4}]
    assert len(red) == 2 and all(c["ecc"] for c in red)          # 4" line on the 2" suction, flat on top
    assert sum("reducer added at the nozzle" in i["text"] for i in m.issues) == 4
    text = "".join(open(f).read() for f in write_pcf(m, str(tmp_path), "t"))
    assert text.count("COMPONENT-ATTRIBUTE1 CL300") == 8         # flange and gasket, four nozzles


def test_incomplete_vendor_data_is_an_error():
    bad = {k: v for k, v in VENDOR.items() if k != "shaft_el"}
    with pytest.raises(ValueError, match="P1.*shaft_el"):
        Model3D(convert(reading()), routing_input(), {"vendor_pumps": {"P1": bad}})


def test_grid_keeps_every_nozzle_coordinate():
    from pid23d.router import _axis
    a = list(_axis([5.0, 5.5], [5.01, 5.045, 7.123]))
    assert a == [5.01, 5.045, 5.5, 7.123]


def test_support_posts_miss_equipment_and_lower_lines():
    m = Model3D(convert(reading()), routing_input()).build()
    assert m.supports
    for s in m.supports:
        for e in m.ri["equipment"]:
            xs, ys = [p[0] for p in e["footprint"]], [p[1] for p in e["footprint"]]
            assert not (min(xs) < s["at"][0] < max(xs) and min(ys) < s["at"][1] < max(ys)), (s, e["tag"])


def _with_break(**data):
    """The line to the reactor changes its class behind the block valve; the return to the vessel is after it."""
    r = reading()
    r["sheet"]["classes"]["KX03"] = {"rating": 300}
    r["items"].append({"id": "SB", "type": "fitting", "kind": "spec_break", "data": data})
    r["lines"][2]["via"] = ["AB3", "SB"]
    r["lines"][6]["from"]["after"] = "SB"
    return r


def test_spec_break_starts_a_new_line(tmp_path):
    m = Model3D(convert(_with_break(number="LA01-LR003.10000-100-10KX03")), routing_input()).build()
    assert not [i for i in m.issues if i["level"] == "ERROR"], m.issues
    cls = {c["item_tag"]: c["cls"] for c in m.components if c.get("item_tag")}
    assert (cls["AB3"], cls["AB4"], cls["F1"]) == ("HF01", "HF01", "KX03")
    seqs = {parse_tag(c["tag"])["seq"] for c in m.components if parse_tag(c["tag"])}
    assert len(seqs) == 3
    assert not [c for c in m.components if c.get("kind") == "specbreak"]        # nothing is built in at the break
    files = [os.path.basename(f) for f in write_pcf(m, str(tmp_path), "t")]
    assert any("LR003" in f and "KX03" in f for f in files), files
    fl = {c["cls"]: S.flange(c["size"], c["cls"])["bolts"] for c in m.components
          if c["type"] == "GASKET" and c["size"] == 3}
    assert "KX03" in fl


def test_spec_break_with_the_class_only_or_without_data():
    only = Model3D(convert(_with_break(**{"class": "KX03"})), routing_input()).build()
    assert next(c for c in only.components if c.get("item_tag") == "F1")["cls"] == "KX03"
    none = Model3D(convert(_with_break()), routing_input()).build()
    assert {c["cls"] for c in none.components} == {"HF01"}


def test_flanged_items_of_one_class_are_bolted_face_to_face():
    r = reading()
    r["items"].append({"id": "CK1", "type": "valve", "tag": "CK1", "kind": "check_valve", "data": {}})
    r["lines"][2]["via"] = ["CK1", "AB3"]
    m = Model3D(convert(r), routing_input()).build()
    a, b = (next(c for c in m.components if c.get("item_tag") == t) for t in ("CK1", "AB3"))
    assert min(math.dist(p, q) for p in (a["ep1"], a["ep2"]) for q in (b["ep1"], b["ep2"])) < 1e-3


def test_long_lines_cross_the_walkway_above_head_height(monkeypatch):
    def low():
        m = Model3D(convert(reading()), routing_input()).build()
        return sum(leg["blocks_way"] for leg in m.legs
                   if not any(t and t.get("pump_suction") for t in (leg["start"], leg.get("end"))))
    now = low()
    monkeypatch.setattr("pid23d.router.WALK_FACTOR", 1.0)
    assert now <= 2.0 and now <= low()


def test_relief_valve_and_trap_are_built_and_reported():
    r = reading()
    r["items"] += [{"id": "SV1", "type": "valve", "tag": "SV1", "kind": "relief_valve", "data": {}},
                   {"id": "TR1", "type": "valve", "tag": "TR1", "kind": "steam_trap", "data": {}}]
    r["lines"][2]["via"] = ["AB3", "SV1", "TR1"]
    m = Model3D(convert(r), routing_input()).build()
    assert {"SV1", "TR1"} <= {c.get("item_tag") for c in m.components}
    assert not [i for i in m.issues if i["level"] == "ERROR"], m.issues
    assert any(i["where"] == "SV1" and "relief valve" in i["text"] for i in m.issues)
