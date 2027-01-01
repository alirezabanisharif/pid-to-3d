"""A column: valves come down where their line does, platforms hang on the shell, pipes too. Invented data."""
import math
import os
import sys

import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..", "skills", "pid-to-3d")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from pid23d import standards as S  # noqa: E402
from pid23d.build import Model3D  # noqa: E402
from pid23d.envelope import operator, points  # noqa: E402
from pid23d.export import write_mto, write_report  # noqa: E402
from pid23d.stepcheck import Check  # noqa: E402
from pid23d.step import model_to_step  # noqa: E402
from pid23d.export import model_json  # noqa: E402

LINE = '3"-P-100-A1-N'
C, R, TOP = (10.0, 10.0), 0.8, 18.0


def _inputs():
    noz = [("N1", "inlet", '3"', [C[0] - R - 0.15, C[1], 14.0], [-1, 0, 0]), ("V", "vent", '2"', [C[0], C[1], TOP + 0.15], [0, 0, 1]),
           ("D", "drain", '2"', [C[0], C[1], 2.9], [0, 0, -1]), ("MH", "manway", '24"', [C[0], C[1] - R - 0.15, 13.0], [0, -1, 0])]
    nodes = [{"id": k + 1, "kind": "nozzle", "owner": "C-1", "label": n[0], "nkind": n[1], "size": n[2], "pos": [0, 0]} for k, n in enumerate(noz)]
    nodes += [{"id": 10, "kind": "offpage", "text": "FEED", "incoming": True, "utility": False, "pos": [0, 0]}]
    nodes += [{"id": 10 + k, "kind": "valve", "vtype": "gate", "tag": None, "vpos": None, "pos": [0, 0]} for k in (1, 2, 3)]
    nodes += [{"id": 22, "kind": "end", "pos": [0, 0]}, {"id": 23, "kind": "end", "pos": [0, 0]}]
    edge = lambda a, b, tag=None: {"a": a, "b": b, "run": a, "minor": False, "signal": False, "tag": tag}
    pid = {"drawing": {}, "equipment": {}, "nodes": nodes, "signals": [], "connectors": [], "notes": [],
           "edges": [edge(10, 11, LINE), edge(11, 1), edge(2, 12), edge(12, 22), edge(3, 13), edge(13, 23)]}
    x0, y0, x1, y1 = C[0] - R, C[1] - R, C[0] + R, C[1] + R
    ri = {"project": {}, "plot": {"origin": [0, 0], "size": [20, 20]}, "connections": [],
          "equipment": [{"tag": "C-1", "name": "column", "type": "column", "pos": list(C), "rot": 0, "base_el": 2.5, "top_el": TOP, "clearance": 0,
                         "footprint": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "access": [], "keep_clear": [], "on_structure": False}],
          "nozzles": [{"equipment": "C-1", "id": n[0], "size": "DN80", "service": n[1], "E": n[3][0], "N": n[3][1], "EL": n[3][2], "dir": n[4]} for n in noz]}
    return pid, ri, {"tie_ins": {"FEED": {"at": [3, 10, 0.75], "dir": [1, 0, 0]}}}


@pytest.fixture(scope="module")
def column():
    return Model3D(*_inputs()).build()


def _valve(m, tag):
    return next(c for c in m.components if c["type"] == "VALVE" and c["tag"] == tag)


def test_valve_comes_down_along_its_line(column):
    assert operator(_valve(column, LINE))[0][2] <= S.RULES["handwheel_max_el"]
    assert {v["line"]: v["from_el"] for v in column.lowered}[LINE] > 13
    pid, ri, cfg = _inputs()
    kept = Model3D(pid, ri, {**cfg, "valves_at_nozzle": [LINE]}).build()
    assert operator(_valve(kept, LINE))[0][2] > 13 and _valve(kept, LINE)["platform"]


def test_drain_valve_stands_outside_the_skirt(column):
    v = _valve(column, "C-1-D")
    assert operator(v)[0][2] <= S.RULES["handwheel_max_el"] and "platform" not in v
    assert np.hypot(*(points(v)[:, :2] - C).T).min() > R + 0.05


def test_platforms_hang_on_the_shell(column):
    v = _valve(column, "C-1-V")
    ps = column.platforms
    assert v["platform"] == ps[0]["mark"] and "vent" in v["stays"]
    assert all(p["posts"] == "ring" and "shell of C-1" in p["on"] and p["removable"] for p in ps)
    # flights of at most 6 m, one after the other down to grade
    levels = [p["floor_el"] for p in ps] + [0.0]
    assert all(2.1 < a - b <= S.access("ladder_landing") + 1e-6 for a, b in zip(levels, levels[1:]))
    assert any("manway MH" in p.get("use", "") for p in ps)
    for p in ps:
        g = p["ring"]
        assert R < g["r0"] < R + 0.2 and g["r1"] - g["r0"] >= S.access("platform_width")
        assert (g["a"] - g["b"]) < 0 and {"grating", "ring_brackets", "rail", "ladder", "cage"} <= set(p["qty"])


def test_platforms_keep_clear_of_the_pipes(column):
    P = np.concatenate([points(c) for c in column.components if c.get("ep2") is not None and c["type"] != "GASKET"])
    for p in column.platforms:
        g, z = p["ring"], p["floor_el"]
        rho, a = np.hypot(P[:, 0] - C[0], P[:, 1] - C[1]), np.arctan2(P[:, 1] - C[1], P[:, 0] - C[0])
        inside = (rho > g["r0"]) & (rho < g["r1"]) & ((a - g["a"]) % (2 * math.pi) < g["b"] - g["a"]) & (P[:, 2] > z - 0.13) & (P[:, 2] < z)
        assert not inside.any(), p["mark"]


def test_the_shell_carries_the_riser(column):
    mine = [s for s in column.supports if s["tag"] == LINE and s["at"][2] > S.RULES["shell_support_from"]]
    assert mine and all(s["on"] == "C-1" and "post" not in s for s in mine)


def test_lists_report_and_step(column, tmp_path):
    _, _, rows, tot = write_mto(column, str(tmp_path), "t")
    assert any("brackets on the shell" in r["description"] for r in rows)
    text = open(write_report(column, str(tmp_path), "t", tot)).read()
    for w in ("## Valves brought down", "## Valves that stay up", "EN ISO 14122-4", "vessel maker", "landing of the ladder"):
        assert w in text
    f = str(tmp_path / "t.step")
    model_to_step(model_json(column), f)
    assert Check(f).run() == []
