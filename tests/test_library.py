"""The equipment library, valves with levers and the inside of pumps. All dimensions here are made up."""
import json
import math

import pytest

from pid23d import library, vendor
from pid23d.cli import load_config
from pid23d.internals import illustrate_pump
from pid23d.shapes import valve_size, valve_sizes
from pid23d.step import model_to_step
from pid23d.stepcheck import Check

PUMP = {"baseplate": {"L": 1200, "W": 500, "H": 120, "end_to_discharge": 250}, "shaft_el": 420,
        "suction": {"size": '4"', "rating": "CL150", "x": 140}, "discharge": {"size": '3"', "rating": "CL150", "h": 260},
        "shaft_end": 480, "dbse": 100, "motor": {"L": 380, "D": 240}, "casing": {"D": 340, "W": 120, "thk": 9},
        "internals": {"source": "section", "impeller": {"D": 220, "x": [-16, 14], "eye": 90, "vanes": 5, "closed": True},
                      "shaft": [[-480, -100, 30], [-100, 22, 24]], "seal": {"x": [-95, -55], "D": 50},
                      "bearings": [{"x": [-230, -212], "D": 70}, {"x": [-430, -412], "D": 70}]}}
LIB = {"valves": [{"type": "ball", "rating": "CL150", "size": 4, "H": 180, "R": 400, "pieces": 3, "source": "cat 1"},
                  {"type": "gate", "rating": "CL150", "size": 4, "units": "in", "H": 24, "W": 10, "source": "cat 2"}],
       "equipment": {"pump-a": {"kind": "pump", "source": "drawing 1", "data": PUMP},
                     "pump-b": {"kind": "pump", "source": "drawing 2", "permission": "hold", "note": "ask", "data": PUMP}}}


def unit():
    e = {"tag": "P-1", "name": "Feed pump", "type": "pump", "pos": [5, 5], "rot": 0, "base_el": 0, "top_el": 0.8,
         "footprint": [[4.2, 4.7], [5.4, 4.7], [5.4, 5.3], [4.2, 5.3]], "clearance": 1}
    noz = [{"equipment": "P-1", "id": "S", "service": "suction", "E": 5.45, "N": 5, "EL": 0.45, "dir": [1, 0, 0], "size": "DN100"},
           {"equipment": "P-1", "id": "D", "service": "discharge", "E": 5.2, "N": 5, "EL": 0.8, "dir": [0, 0, 1], "size": "DN80"}]
    return {"equipment": [e], "nozzles": noz, "plot": {"origin": [0, 0], "size": [10, 10]}}


def placed(d):
    notes = []
    _, ri = vendor.apply({"nodes": [], "edges": []}, unit(), {"P-1": d}, [], notes)
    return ri


def write(tmp_path, d=LIB):
    (tmp_path / "lib.json").write_text(json.dumps(d))
    return {"library": "lib.json", "vendor_pumps": {"P-1": {"from": "pump-a", "shaft_el": 500}}}


def test_library_fills_the_config(tmp_path):
    cfg = write(tmp_path)
    out = library.resolve(cfg, str(tmp_path))
    p = out["vendor_pumps"]["P-1"]
    assert p["shaft_el"] == 500 and p["casing"]["D"] == 340 and p["drawing"] == "drawing 1" and "from" not in p
    assert cfg["vendor_pumps"]["P-1"] == {"from": "pump-a", "shaft_el": 500}
    z = valve_sizes(out["valve_sizes"])
    assert z[("ball", 150, 4)] == {"H": 0.18, "R": 0.4, "pieces": 3}
    assert z[("gate", 150, 4)]["H"] == pytest.approx(0.6096)
    assert valve_sizes(json.loads(json.dumps(out["valve_sizes"]))) == z          # as the isometric tool reads it
    cfg["valve_sizes"] = {"gate": {"CL150": {4: {"H": 700, "W": 300}}}}          # the project's own table wins
    assert valve_sizes(library.resolve(cfg, str(tmp_path))["valve_sizes"])[("gate", 150, 4)]["H"] == pytest.approx(0.7)
    text = library.listing(tmp_path / "lib.json")
    assert "| pump-b | pump | no | yes | drawing 2 | hold | ask |" in text and "| ball | CL150 | 4 | 180 |" in text


def test_library_refuses(tmp_path):
    cfg = write(tmp_path)
    for change, said in (({"from": "pump-b"}, "on hold"), ({"from": "pump-c"}, "not in the library")):
        with pytest.raises(ValueError, match=said):
            library.resolve({**cfg, "vendor_pumps": {"P-1": change}}, str(tmp_path))
    with pytest.raises(ValueError, match="needs a library"):
        library.resolve({"vendor_pumps": {"P-1": {"from": "pump-a"}}})
    cfg = write(tmp_path, {"equipment": {"x": {"kind": "pump", "data": PUMP}}})
    with pytest.raises(ValueError, match="'source' missing"):
        library.resolve(cfg, str(tmp_path))
    cfg = write(tmp_path, {**LIB, "valves": LIB["valves"][:1] * 2})
    with pytest.raises(ValueError, match="there twice"):
        library.resolve(cfg, str(tmp_path))
    assert library.main([str(tmp_path / "none.json")]) == 2 and load_config(None) == {}


def test_lever_valves():
    z = valve_size("ball", 4, 0.1143, {"H": 0.18, "R": 0.4})
    assert z["top"] == 0.18 and z["R"] == 0.4
    assert "R" in valve_size("butterfly", 6, 0.1683) and "R" not in valve_size("ball", 10, 0.273)     # gear box
    assert valve_size("ball", 4, 0.1143)["top"] < 0.25 < valve_size("gate", 4, 0.1143)["top"]
    with pytest.raises(ValueError, match="lever"):
        valve_sizes({"gate": {"CL150": {4: {"H": 600, "R": 300}}}})


def check_step(m, path):
    model_to_step(m, str(path))
    c = Check(str(path))
    assert c.run() == []
    return c.n_solids


def test_pump_from_its_section(tmp_path):
    ri = placed(PUMP)
    v = ri["equipment"][0]["vendor"]
    assert v["inside"] == "impeller 220 mm with 5 vanes, shaft seal, 2 bearings, shaft 30 mm at the coupling (section)"
    names = [p["name"] for p in v["parts"]]
    assert sum(n.startswith("vane") for n in names) == 5 and names.count("casing") == 1
    vane = next(p for p in v["parts"] if p["name"].startswith("vane"))["shapes"][0]
    assert max(math.hypot(*q) for q in vane["p"]) < 0.11 and vane["t"] == pytest.approx(0.0212, abs=2e-4)
    m = {**ri, "components": []}
    assert check_step(m, tmp_path / "a.step") > len([p for p in v["parts"] if p.get("layer") != "mark"])
    for change in ({"impeller": {**PUMP["internals"]["impeller"], "D": 330}}, {"bearings": [{"x": [-230, -212], "D": 31}]}):
        with pytest.raises(ValueError, match="internals"):
            placed({**PUMP, "internals": {**PUMP["internals"], **change}})


def test_pump_without_a_section_is_illustrative():
    for ri in (unit(), placed({k: x for k, x in PUMP.items() if k != "internals"})):
        e = ri["equipment"][0]
        i = illustrate_pump(e, ri["nozzles"])
        assert i["note"].startswith("ILLUSTRATIVE") and i["axis"]["u"] == [1.0, 0.0, 0.0]
        assert all(p.get("illustrative") for p in i["parts"] if p["kind"] not in ("steel", "motor"))
    ri = unit()
    ri["equipment"][0]["name"] = "Dosing pump"
    assert illustrate_pump(ri["equipment"][0], ri["nozzles"]) is None


def test_belt_drive_has_no_motor():
    d = {k: x for k, x in PUMP.items() if k not in ("motor", "dbse")}
    d["pulley"] = {"D": 160, "W": 80}
    names = [p["name"] for p in placed(d)["equipment"][0]["vendor"]["parts"]]
    assert "belt pulley" in names and "motor" not in names and "coupling guard" not in names


def test_legs_and_a_flange_of_its_own():
    from pid23d import equipment
    d = {"shape": "vertical", "datum_el": 1000, "body": [{"x": [0, 2000], "od": 1000}], "legs": {"n": 4, "w": 100, "radius": 480, "top": 200},
         "nozzles": {"N1": {"size": '32"', "rating": "CL150", "x": 1000, "angle": 90, "reach": 900, "flange": {"od": 1000, "thk": 90}}}}
    ri = {"equipment": [{"tag": "F-1", "type": "vertical_vessel", "pos": [5, 5], "base_el": 0, "footprint": [[4, 4], [6, 6]]}], "nozzles": []}
    equipment.apply({"nodes": [], "edges": []}, ri, {"F-1": d}, [], [])
    ps = ri["equipment"][0]["vendor"]["parts"]
    legs = [p for p in ps if p["name"] == "leg"]
    assert len(legs) == 4 and all(p["size"] == [0.1, 0.1, 1.2] for p in legs)
    assert next(p for p in ps if p["name"] == "N1 flange")["r"] == 0.5


def test_page_is_in_english():
    import pathlib
    import re
    root = pathlib.Path(__file__).resolve().parents[1]
    files = [f for f in root.rglob("*") if f.is_file() and ".git" not in f.parts and f.suffix in (".py", ".md", ".html", ".yaml", ".json", ".toml", ".svg")]
    assert files and not [f.name for f in files if re.search("[\\u0600-\\u06ff]", f.read_text("utf8"))]
