"""Vendor equipment and control valves, a bypass on a branch line, supports, and the --iso step.
All vendor dimensions here are made up."""
import csv
import json
import math
import os
import re

import pytest

from pid23d.build import Model3D, _drop_slivers
from pid23d.cli import main
from pid23d.export import write_mto, write_pcf
from pid23d.reading import ReadingError, convert
from test_reading import reading, routing_input

VESSEL = {"shape": "vertical", "units": "mm", "maker": "Acme", "model": "V 1", "datum_el": 1300,
          "body": [{"x": [0, 3000], "od": 1500}],
          "heads": [{"x": 0, "od": 1500, "depth": 375}, {"x": 3000, "od": 1500, "depth": 375}],
          "skirt": {"od": 1480, "ring_od": 1700, "ring_thk": 25},
          "nozzles": {"A": {"size": '4"', "rating": "CL150", "face": -650, "up": False},
                      "B": {"size": '3"', "rating": "CL300", "x": 2700, "angle": 90, "reach": 1000}},
          "nozzle_ids": {"N1": "A", "N2": "B"}}
EXCHANGER = {"shape": "horizontal", "units": "in", "axis_el": 40, "body": [{"x": [0, 100], "od": 20}],
             "saddles": [{"x": 20, "L": 6, "W": 18}, {"x": 80, "L": 6, "W": 18}],
             "nozzles": {"S1": {"size": '4"', "rating": "CL150", "x": 10, "angle": 0, "reach": 20}},
             "nozzle_ids": {"L3i": "S1"}}
VALVE = {"face_to_face": 280, "below": 90, "to_actuator": 180, "actuator": {"H": 400, "D": 300}, "rating": "CL150",
         "maker": "Acme", "model": "CV 2"}


def station_on_a_branch(reducer=False):
    """The branch L7 of the reading gets a control valve with block valves and a bypass; with a reducer
    behind the first block valve the two tees of the bypass have different sizes."""
    r = reading()
    v = lambda i, k: {"id": i, "type": "valve", "tag": i, "kind": k, "data": {}}
    r["items"] += [v("HV1", "gate_valve"), v("FV1", "control_valve"), v("HV2", "gate_valve"), v("BV1", "globe_valve")]
    r["lines"][6]["via"] = ["HV1", "RD1", "FV1", "HV2", "RD2"] if reducer else ["HV1", "FV1", "HV2"]
    r["lines"].append({"id": "L8", "size": "DN50" if reducer else "DN80", "from": {"line": "L7"}, "to": {"line": "L7", "after": "HV2"},
                       "via": ["BV1"]})
    ri = routing_input()
    ri["plot"]["size"] = [24, 16]
    return r, ri


def nozzle(m, tag, i):
    return next(n for n in m.ri["nozzles"] if (n["equipment"], n["id"]) == (tag, i))


def test_vessel_and_exchanger_from_the_vendor_drawing():
    ri = routing_input()
    ri["equipment"][1]["rot"] = 0
    m = Model3D(convert(reading()), ri, {"vendor_equipment": {"B1": VESSEL, "R1": EXCHANGER}})
    n1, n2, s1 = nozzle(m, "B1", "N1"), nozzle(m, "B1", "N2"), nozzle(m, "R1", "L3i")
    assert [n1[k] for k in ("E", "N", "EL")] == [4, 9, 0.65] and n1["dir"] == [0, 0, -1]
    assert [n2[k] for k in ("E", "N", "EL")] == [5, 9, 4.0] and n2["dir"] == [1, 0, 0]     # 90 deg is east
    assert s1["EL"] == pytest.approx(60 * 0.0254, abs=1e-3) and s1["dir"] == [0, 0, 1]
    m.build()
    assert not [i for i in m.issues if i["level"] == "ERROR"], m.issues
    assert ri == {**routing_input(), "equipment": ri["equipment"]} and "vendor" not in ri["equipment"][0]


@pytest.mark.parametrize("change, message", [
    ({"nozzle_ids": {"N1": "A"}}, "N2"),
    ({"shape": "round"}, "horizontal or vertical"),
    ({"units": "ft"}, "mm or in")])
def test_wrong_vendor_equipment_is_an_error(change, message):
    with pytest.raises(ValueError, match=f"B1.*{message}"):
        Model3D(convert(reading()), routing_input(), {"vendor_equipment": {"B1": {**VESSEL, **change}}})


@pytest.mark.parametrize("reducer", [False, True])
def test_station_with_a_vendor_valve_on_a_branch_line(tmp_path, reducer):
    r, ri = station_on_a_branch(reducer)
    m = Model3D(convert(r), ri, {"vendor_valves": {"FV1": VALVE}}).build()
    assert not [i for i in m.issues if i["level"] == "ERROR"], m.issues
    fv = next(c for c in m.components if c.get("item_tag") == "FV1")
    assert math.dist(fv["ep1"], fv["ep2"]) == pytest.approx(0.28, abs=1e-3)
    assert {"HV1", "HV2", "BV1"} <= {c.get("item_tag") for c in m.components}
    assert sum(1 for c in m.components if c["type"] == "ELBOW" and c.get("bypass")) == 2
    # every end in the PCF files meets another component, an equipment nozzle or, for a cap, nothing
    texts = [open(p).read() for p in write_pcf(m, str(tmp_path), "t")]

    def points(word):
        return [tuple(map(float, p)) for t in texts for p in re.findall(rf"{word} (\S+) (\S+) (\S+)", t)]
    ends, others = points(r"(?:END|BRANCH1)-POINT"), points("CO-ORDS") + points("CENTRE-POINT")
    open_ends = [p for i, p in enumerate(ends) if not any(
        math.dist(p, q) < 1.5 for q in ends[:i] + ends[i + 1:] + others)]
    assert len(open_ends) <= sum(len(re.findall(r"^(?:CAP|FLANGE-BLIND)$", t, re.M)) for t in texts), open_ends
    loop = [c for c in m.components if c.get("bypass") and c["type"] == "PIPE"]
    assert len(loop) == 4
    for t in (c for c in m.components if c["type"] == "TEE" and c.get("bp")):
        assert min(math.dist(t["bp"], c[e]) for c in m.components for e in ("ep1", "ep2")
                   if c is not t and c.get(e) is not None) < 1.5e-3, t


def test_wrong_vendor_valve_is_an_error():
    with pytest.raises(ValueError, match="XX.*not on the P&ID"):
        Model3D(convert(reading()), routing_input(), {"vendor_valves": {"XX": VALVE}})
    r, ri = station_on_a_branch()
    with pytest.raises(ValueError, match="FV1.*face_to_face"):
        Model3D(convert(r), ri, {"vendor_valves": {"FV1": {"below": 90}}})


def test_a_size_that_is_no_pipe_size_is_an_error():
    r = reading()
    r["lines"][4]["size"] = "6"
    with pytest.raises(ReadingError):
        convert(r)


def test_supports_are_numbered_with_their_post(tmp_path):
    m = Model3D(convert(reading()), routing_input()).build()
    assert [s["mark"] for s in m.supports] == [f"PS-{i:03d}" for i in range(1, len(m.supports) + 1)]
    posts = [s["post"] for s in m.supports if "post" in s]
    assert posts and all(0 <= s["post"] < s["at"][2] for s in m.supports if "post" in s)
    with open(write_mto(m, str(tmp_path), "t")[1]) as f:
        row = next(r for r in csv.reader(f) if "post of the supports" in r[1])
    assert float(row[2]) == pytest.approx(sum(posts), abs=0.11)
    text = "".join(open(f).read() for f in write_pcf(m, str(tmp_path), "t"))
    assert all(f"TAG {s['mark']}\n" in text for s in m.supports)


def test_a_rounding_sliver_is_not_a_pipe():
    el = {"type": "ELBOW", "ep1": [0, 0, 0], "ep2": [1, 0, 0]}
    fl = {"type": "FLANGE", "ep1": [1.0004, 0, 0], "ep2": [1.1, 0, 0]}
    out = _drop_slivers([el, {"type": "PIPE", "ep1": [1, 0, 0], "ep2": [1.0004, 0, 0]}, fl])
    assert out == [el, fl] and fl["ep1"] == [1, 0, 0] and el["ep2"] == [1, 0, 0]


def _inputs(tmp_path):
    (tmp_path / "pid.json").write_text(json.dumps(reading()))
    (tmp_path / "lay.json").write_text(json.dumps(routing_input()))
    return ["--pid", str(tmp_path / "pid.json"), "--layout", str(tmp_path / "lay.json"), "-o", str(tmp_path / "out"),
            "--name", "t"]


def test_iso_runs_the_other_tool_on_the_pcf_files(tmp_path):
    tool = tmp_path / "tool" / "pcf2iso"
    tool.mkdir(parents=True)
    (tool / "__init__.py").write_text("")
    (tool / "__main__.py").write_text("import json, sys\njson.dump(sys.argv[1:], open(sys.argv[3] + '.args', 'w'))\n")
    cfg = tmp_path / "iso.yaml"
    cfg.write_text("project: {}\n")
    args = _inputs(tmp_path) + ["--iso", "--iso-tool", str(tmp_path / "tool"), "--iso-config", str(cfg)]
    assert main(args) == 0
    got = json.loads((tmp_path / "out" / "t_iso.args").read_text())
    assert got == [str(tmp_path / "out" / "t_pcf"), "-o", str(tmp_path / "out" / "t_iso"), "--config", str(cfg)]
    (tool / "__main__.py").write_text("raise SystemExit(2)\n")
    assert main(args) == 2                            # a failure of the second tool is not hidden


def test_iso_without_the_other_tool_says_so_before_working(tmp_path, capsys):
    assert main(_inputs(tmp_path) + ["--iso", "--iso-tool", str(tmp_path)]) == 2
    assert "pcf-to-iso" in capsys.readouterr().err and not os.path.exists(tmp_path / "out")
