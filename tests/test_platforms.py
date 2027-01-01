"""Valves and equipment: nothing inside a vessel, and a removable platform where a handwheel is out of reach."""
import copy
import csv
import json
import math
import os
import sys

import numpy as np
import pytest
import yaml

ROOT = os.path.join(os.path.dirname(__file__), "..", "skills", "pid-to-3d")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from pid23d import standards as S  # noqa: E402
from pid23d.build import Model3D  # noqa: E402
from pid23d.checks import run_checks  # noqa: E402
from pid23d.envelope import deepest, operator, points, solids  # noqa: E402
from pid23d.export import model_json, write_mto, write_report  # noqa: E402
from pid23d.platforms import targets  # noqa: E402

EX = os.path.join(ROOT, "examples", "flare-ko-drum")


def _inputs():
    with open(os.path.join(EX, "flare-ko-drum-pid_model.json")) as f:
        pid = json.load(f)
    with open(os.path.join(EX, "flare_ko_drum_unit_routing_input.json")) as f:
        ri = json.load(f)
    with open(os.path.join(EX, "flare_piping.yaml")) as f:
        return pid, ri, yaml.safe_load(f)


@pytest.fixture(scope="module")
def flare():
    return Model3D(*_inputs()).build()


@pytest.fixture(scope="module")
def without():
    pid, ri, cfg = _inputs()
    return Model3D(pid, ri, {**cfg, "platforms": False}).build()


def _big(m):
    return next(c for c in m.components if c["type"] == "VALVE" and c["size"] == 26)


def _eqs(m):
    return [e for e in m.ri["equipment"] if e["type"] not in ("rack", "road")]


def test_no_part_of_a_line_stands_in_the_equipment(flare):
    assert not [i for i in flare.issues if i["level"] == "ERROR"]
    for c in flare.components:
        if c.get("ep2") is not None and c["type"] != "GASKET":
            assert deepest(points(c), _eqs(flare))[0] < 0.01, c["tag"]


def test_handwheel_in_its_own_drum_is_an_error(without):
    m = copy.copy(without)                          # the stem along the drum, as it once was
    m.components = copy.deepcopy(without.components)
    m.legs = [{**leg, "comps": []} for leg in without.legs]
    m.issues, m.notes = type(without.issues)(), []
    _big(m)["stem"] = [1, 0, 0]
    run_checks(m)
    hit = [i for i in m.issues if i["level"] == "ERROR" and "inside 30-D-0004" in i["text"]]
    assert len(hit) == 1 and "gate valve 26" in hit[0]["text"]


def test_every_valve_out_of_reach_has_a_platform(flare):
    want = targets(flare)
    assert len(want) >= 3 and all(v["platform"] for v in want)
    assert not [i for i in flare.issues if "handwheel" in i["text"]]
    marks = {p["mark"]: p for p in flare.platforms}
    for v in want:
        p, (w, n, W, _) = marks[v["platform"]], operator(v)
        x0, y0, x1, y1 = p["rect"]
        far = math.hypot(max(x0 - w[0], w[0] - x1, 0), max(y0 - w[1], w[1] - y1, 0))
        assert far <= S.access("reach") + 1e-3
        if v.get("role") not in ("vent", "drain") and not v.get("pos"):
            assert far <= S.access("reach_both") + 1e-3 or W <= 0.15
        lo = S.access("level_stem_2" if abs(n[2]) < 0.5 else "upright_stem_2")[0]
        hi = S.access("level_stem" if abs(n[2]) < 0.5 else "upright_stem_2")[1]
        assert lo - 1e-6 <= w[2] - p["floor_el"] <= hi + 1e-6
        assert abs(v["above_floor"] - (w[2] - p["floor_el"])) < 0.01
        assert deepest(points(v), _eqs(flare))[0] <= -0.0
        rim = S.access("wheel_clear") + deepest(w + (np.array([[0, 0, W / 2]]) * (1 - abs(n[2]))), _eqs(flare))[0]
        assert rim <= 0.002


def test_platform_is_clear_removable_and_complete(flare):
    P = np.concatenate([points(c) for c in flare.components if c.get("ep2") is not None and c["type"] not in ("GASKET", "VALVE")])
    for p in flare.platforms:
        names = " ".join(q["name"] for q in p["parts"])
        assert p["removable"] and "weld" not in names
        for part in ("grating", "channel frame, bolted", "posts with bolted", "guard rails, bolted", "toe plates", "ladder, bolted", "gate"):
            assert part in names
        x0, y0, x1, y1 = p["rect"]
        assert min(x1 - x0, y1 - y0) >= S.access("platform_width") and max(x1 - x0, y1 - y0) >= S.access("platform_length")
        for q in p["parts"]:
            for s in q["shapes"]:
                if s["k"] == "box":
                    lo, hi = np.array(s["c"]) - np.array(s["s"]) / 2, np.array(s["c"]) + np.array(s["s"]) / 2
                    assert not np.any(np.all((P > lo) & (P < hi), axis=1)), (p["mark"], q["name"])
                    for e in _eqs(flare):
                        g = np.array([[a, b, c] for a in (lo[0], hi[0]) for b in (lo[1], hi[1]) for c in (lo[2], hi[2])])
                        assert deepest(g, [e])[0] < 0, (p["mark"], q["name"], e["tag"])
        rungs = next(q for q in p["parts"] if q["name"].startswith("ladder"))["shapes"]
        z = sorted({round(s["o"][2], 3) for s in rungs if s["k"] == "lathe" and abs(s["u"][2]) < 0.1 and s["p"][1][0] > 0.4})
        assert all(0.25 <= b - a <= 0.36 for a, b in zip(z, z[1:]))


def test_platforms_in_the_lists_and_the_report(flare, tmp_path):
    a, b, rows, tot = write_mto(flare, str(tmp_path), "t")
    text = open(write_report(flare, str(tmp_path), "t", tot)).read()
    for p in flare.platforms:
        assert {r["description"] for r in rows if r["line"] == p["mark"]} >= {
            "removable platform: floor grating 30 mm", "removable platform: fixed ladder"}
        assert f"| {p['mark']} | EL" in text
    assert "OSHA 1910.29" in text and "ABS figure 30" in text and "assumed" in text
    with open(b) as f:
        q = {r["description"]: float(r["qty"]) for r in csv.DictReader(f) if r["category"] == "Platform"}
    assert abs(q["removable platform: floor grating 30 mm"] - sum(p["qty"]["grating"] for p in flare.platforms)) < 0.06
    assert len(json.loads(json.dumps(model_json(flare), default=float))["platforms"]) == len(flare.platforms)


def test_platforms_can_be_switched_off(flare, without):
    assert flare.platforms and not without.platforms
    assert any("platforms are switched off" in i["text"] for i in without.issues)
    assert model_json(without)["platforms"] == []


def test_valve_too_near_the_equipment_gets_a_spool():
    pid, ri, cfg = _inputs()
    for n in ri["nozzles"]:                         # the outlet right under the shell: no room for the actuator beside it
        if n["equipment"] == "30-D-0004" and n["id"] == "N6":
            n["N"], n["EL"] = 13.0, 1.85
    m = Model3D(pid, ri, {**cfg, "platforms": False}).build()
    assert any("m of pipe between the nozzle and its valve" in n for n in m.notes)
    assert not [i for i in m.issues if "inside" in i["text"]]


def test_every_access_value_names_its_source():
    for k, (_, src) in S.ACCESS.items():
        assert src.startswith(("ABS ", "OSHA 1910.", "EN ISO 14122-4:2016", "assumed")), k


def test_bodies_of_the_equipment():
    fp = [[0, 0], [10, 0], [10, 3], [0, 3]]
    drum = {"tag": "D", "type": "horizontal_vessel", "footprint": fp, "base_el": 1.0, "top_el": 4.0}
    assert deepest(np.array([[5, 1.5, 2.5]]), [drum]) == (1.5, "D")
    assert deepest(np.array([[5, 0.1, 3.9]]), [drum])[0] < 0            # the corner of its box is free
    assert deepest(np.array([[0.05, 0.2, 2.5]]), [drum])[0] < 0         # so is the corner at a dished head
    assert solids({**drum, "type": "rack"}) == []
