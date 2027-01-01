"""Pump outsides, and the CAD model of a piece of equipment in place of the drawn shape. The model here is a made-up block."""
import json
import re

import pytest

from pid23d import cad, library, vendor
from pid23d.html import write_html
from pid23d.internals import illustrate_pump, plain_pump
from pid23d.step import StepWriter, model_to_step
from pid23d.stepcheck import Check
from test_library import PUMP, unit

BLOCK = {"cad": "block.body.json", "shaft_el": 100, "suction": {"size": '3"', "rating": "PN16", "x": 80},
         "discharge": {"size": '2"', "rating": "PN16", "h": 150}}


def body(path, inner=False):
    """What `cad take` writes, for a block of 380 x 200 x 250 mm with the datum 80 mm behind its front."""
    w = StepWriter(scale=1.0)
    w.group("block")
    w.box([-110, 0, 25], (380, 200, 250), name="block")
    x, y, z = (-3000, 800), (-1000, 1000), (-1000, 1500)
    v = [c for i in range(8) for c in (x[i & 1], y[i >> 1 & 1], z[i >> 2])]
    f = [0, 2, 3, 0, 3, 1, 4, 5, 7, 4, 7, 6, 0, 1, 5, 0, 5, 4, 2, 6, 7, 2, 7, 3, 0, 4, 6, 0, 6, 2, 1, 3, 7, 1, 7, 5]
    part = {"name": "block", "mesh": [{"col": "#3366cc", "v": v, "f": f[:18]}, {"v": v, "f": f[18:]}], "solids": w._cur[1]}
    more = [{**part, "name": "rotor", "inner": True}] if inner else []
    path.write_text(json.dumps({"format": cad.FORMAT, "source": "made up", "parts": [part] + more,
                                "ents": {str(i + 1): e for i, e in enumerate(w.ents)}}))
    return str(path)


def check(model, path):
    model_to_step({"components": [], **model}, str(path))
    c = Check(str(path))
    assert c.run() == []
    return c, path.read_text()


def corners(text):
    return [tuple(float(q) for q in p.split(",")) for p in re.findall(r"CARTESIAN_POINT\('',\(([^()]*)\)\)", text)]


def test_the_model_stands_where_the_nozzles_are(tmp_path):
    d = {**BLOCK, "cad": body(tmp_path / "block.body.json", inner=True)}
    notes = []
    _, ri = vendor.apply({"nodes": [], "edges": []}, unit(), {"P-1": d}, [], notes)
    e, (s, q) = ri["equipment"][0], ri["nozzles"]
    assert (s["E"], s["N"], s["EL"]) == (5.28, 5, 0.1) and (q["E"], q["N"], q["EL"]) == (5.2, 5, 0.25)
    assert e["top_el"] == 0.25 and [p["name"] for p in e["vendor"]["parts"]] == ["block", "rotor"]      # no baseplate given
    assert "CAD model" in e["vendor"]["inside"]
    xs = [p[0] for p in e["footprint"]]
    assert min(xs) == pytest.approx(4.9) and max(xs) == pytest.approx(5.28)
    c, text = check(ri, tmp_path / "a.step")
    assert c.n_solids >= 2 and "P-1 block" in text and "P-1 rotor" in text and "COLOUR_RGB('',0.2,0.4,0.8)" in text
    P = corners(text)
    assert any(p == pytest.approx((4900, 4900, 0)) for p in P) and any(p == pytest.approx((5280, 5100, 250)) for p in P)
    page = tmp_path / "a.html"
    write_html({"project": {}, "components": [], "lines": [], "issues": [], "notes": [], **ri}, str(page))
    t = page.read_text()
    assert '"k":"mesh"' in t.replace(" ", "") and str(tmp_path) not in t


def test_turned_with_the_suction(tmp_path):
    d = {**BLOCK, "cad": body(tmp_path / "block.body.json"), "discharge": {**BLOCK["discharge"], "offset": 60}}
    u = unit()
    u["nozzles"][0].update(dir=[0, -1, 0], E=5.2, N=4.8)
    _, ri = vendor.apply({"nodes": [], "edges": []}, u, {"P-1": d}, [], [])
    q = ri["equipment"][0]["vendor"]["parts"][0]["shapes"][0]
    assert q["x"] == [0, -1, 0] and q["y"] == [1, 0, 0] and q["o"] == pytest.approx([5.14, 5, 0.1])     # discharge to the left
    check(ri, tmp_path / "a.step")


def test_library_paths_and_errors(tmp_path):
    (tmp_path / "lib").mkdir()
    body(tmp_path / "lib" / "block.body.json")
    (tmp_path / "lib" / "lib.json").write_text(json.dumps({"equipment": {"p": {"kind": "pump", "source": "s", "data": BLOCK}}}))
    out = library.resolve({"library": "lib/lib.json", "vendor_pumps": {"P-1": {"from": "p"}}}, str(tmp_path))
    vendor.apply({"nodes": [], "edges": []}, unit(), out["vendor_pumps"], [], [])
    assert "| p | pump | yes | no | s | open |" in library.listing(tmp_path / "lib" / "lib.json")
    own = library.resolve({"vendor_pumps": {"P-1": {**BLOCK, "cad": "lib/block.body.json"}}}, str(tmp_path))
    vendor.apply({"nodes": [], "edges": []}, unit(), own["vendor_pumps"], [], [])
    (tmp_path / "x.json").write_text("{}")
    for bad in ("missing.json", "x.json"):
        with pytest.raises(ValueError, match="vendor_pumps P-1: body"):
            vendor.apply({"nodes": [], "edges": []}, unit(), {"P-1": {**BLOCK, "cad": str(tmp_path / bad)}}, [], [])


def test_equipment_shows_its_own_model(tmp_path):
    from pid23d import equipment
    e = {**unit()["equipment"][0], "tag": "V-1", "type": "horizontal_vessel"}
    n = {"equipment": "V-1", "id": "N1", "service": "inlet", "E": 5, "N": 5, "EL": 1, "dir": [0, 0, 1], "size": "DN80"}
    ri = {"equipment": [e], "nozzles": [n], "plot": {"origin": [0, 0], "size": [10, 10]}}
    d = {"shape": "horizontal", "units": "mm", "axis_el": 100, "cad": body(tmp_path / "block.body.json"),
         "body": [{"x": [-300, 80], "od": 200}],
         "nozzles": {"N1": {"size": '3"', "rating": "CL150", "x": 0, "angle": 0, "reach": 150}}}
    equipment.apply({"nodes": [], "edges": []}, ri, {"V-1": d}, [], [])
    assert [p["name"] for p in e["vendor"]["parts"]] == ["block"]
    check(ri, tmp_path / "a.step")


@pytest.mark.parametrize("known", [True, False])
def test_generic_pump_looks_like_a_pump(tmp_path, known):
    d = {k: v for k, v in PUMP.items() if known or k != "internals"}
    _, ri = vendor.apply({"nodes": [], "edges": []}, unit(), {"P-1": d}, [], [])
    names = {p["name"] for p in ri["equipment"][0]["vendor"]["parts"]}
    assert any("volute" in n or "casing" in n for n in names) and any("motor" in n for n in names) and "baseplate" in names
    check(ri, tmp_path / "a.step")


def test_pump_without_any_data(tmp_path):
    u = unit()
    for make in (illustrate_pump, plain_pump):
        got = make(u["equipment"][0], u["nozzles"])
        assert got and got["parts"]
        e = {**u["equipment"][0], "outside": got}
        check({**u, "equipment": [e]}, tmp_path / "a.step")
