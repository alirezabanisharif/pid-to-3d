"""Inside an exchanger: from a drawing (all numbers here are made up) and illustrative without one."""
import copy
import math

import pytest

from pid23d.build import Model3D
from pid23d.export import model_json
from pid23d.internals import _Axis, bundle, illustrate, illustrate_column
from pid23d.reading import convert
from pid23d.step import model_to_step
from pid23d.stepcheck import Check
from test_equipment import EXCHANGER
from test_reading import reading, routing_input

BOLTS = {"n": 12, "d": 0.8, "bc": 23}
INSIDE = {**EXCHANGER,
          "body": [{"x": [2, 98], "od": 20, "thk": 0.5}, {"x": [-1.5, 0], "od": 25, "id": 19, "bolts": BOLTS},
                   {"x": [-10, -1.5], "od": 20, "thk": 0.5}, {"x": [98, 100], "od": 20, "thk": 0.5}],
          "heads": [{"x": -10, "od": 20, "depth": 5, "thk": 0.5}, {"x": 100, "od": 20, "depth": 5, "thk": 0.5}],
          "internals": {"source": "drawing 1 sheet 2",
                        "tubesheets": [{"x": [0, 2], "od": 25, "bolts": BOLTS}, {"x": [96, 98], "od": 19}],
                        "tubes": {"od": 1, "thk": 0.1, "count": 9, "x": [0, 98],
                                  "rows": [[-4, [-3, 0, 3]], [0, [-3, 0, 3]], [5, [-3, 0, 3]]]},
                        "rods": [{"name": "tie rods", "od": 0.5, "x": [0, 60], "rows": [[2, [-8, 8]]]}],
                        "baffles": [{"x": [30, 30.25], "od": 18.8, "right": [-9.4, 5.2]},
                                    {"x": [70, 70.25], "od": 18.8, "right": [-2, 9.4]}],
                        "partitions": [{"plane": "up", "at": 1.5, "span": [-9.4, 9.4], "x": [0, -10], "depth": 4.4,
                                        "half": 9.41, "thk": 0.25}]}}


def model(vendor):
    ri = routing_input()
    ri["equipment"][1]["rot"] = 0
    return Model3D(convert(reading()), ri, {"vendor_equipment": {"R1": vendor}})


def test_internals_of_the_drawing_are_real_solids(tmp_path):
    m = model(INSIDE)
    e = m.eq["R1"]
    parts = {p["name"]: p for p in e["vendor"]["parts"]}
    assert e["vendor"]["inside"].startswith("9 tubes, 2 tie rods, 2 tube sheets, 2 baffles, 1 pass partition")
    sheets = [p["shapes"][0] for p in e["vendor"]["parts"] if p["name"] == "tube sheet"]
    assert [len(s["h"]) for s in sheets] == [9 + 2 + 12, 9]                  # the rods end before the second sheet
    b1, b2 = [p["shapes"][0] for p in e["vendor"]["parts"] if p["name"] == "baffle"]
    assert len(b1["h"]) == 6 + 2 and len(b2["h"]) == 6                       # tubes at the edge of b1 leave a notch
    edge = 5.2 * 0.0254
    assert sum(1 for x, y in b1["p"] if edge - 0.02 < x < edge - 1e-4) >= 3 * 6
    assert parts["9 tubes 1 OD"]["shapes"][0]["ri"] == pytest.approx(0.4 * 0.0254, abs=1e-5)
    plate = parts["pass partition plate"]["shapes"][0]                       # centred on its height
    n = [plate["x"][1] * plate["y"][2] - plate["x"][2] * plate["y"][1], 0,
         plate["x"][0] * plate["y"][1] - plate["x"][1] * plate["y"][0]]
    assert plate["o"][2] + n[2] * plate["t"] / 2 == pytest.approx(e["base_el"] + 41.5 * 0.0254, abs=1e-3)
    mj = {**model_json(m), "components": [], "supports": []}
    model_to_step(mj, str(tmp_path / "a.step"))
    c = Check(str(tmp_path / "a.step"))
    assert not c.run()
    txt = (tmp_path / "a.step").read_text()
    assert txt.count("R1 9 tubes") == 9 and "opening" not in txt


def test_wrong_internals_are_refused():
    bad = copy.deepcopy(INSIDE)
    bad["internals"]["tubes"]["count"] = 10
    with pytest.raises(ValueError, match="9 tubes in the rows"):
        model(bad)
    solid = {**copy.deepcopy(INSIDE), "body": EXCHANGER["body"], "heads": []}
    with pytest.raises(ValueError, match="hollow"):
        model(solid)


def test_an_exchanger_without_a_drawing_is_illustrative_and_stays_out_of_the_step_file(tmp_path):
    e = {"tag": "E-1", "type": "heat_exchanger", "footprint": [[0, 0], [4, 0], [4, 0.6], [0, 0.6]], "base_el": 1,
         "top_el": 1.6, "pos": [2, 0.3]}
    i = illustrate(e)
    assert i["note"].startswith("ILLUSTRATIVE") and all(p["illustrative"] for p in i["parts"])
    t = next(p["shapes"][0] for p in i["parts"] if "tubes" in p["name"])
    assert all(math.hypot(*c) + t["r"] < 0.3 for c in t["at"]) and len(t["at"]) > 200
    model_to_step({"equipment": [{**e, "inside": i}], "components": [], "nozzles": []}, str(tmp_path / "b.step"))
    assert "tubes" not in (tmp_path / "b.step").read_text()


COLUMN = {"tag": "C-1", "type": "column", "footprint": [[0, 0], [1.2, 0], [1.2, 1.2], [0, 1.2]], "base_el": 3, "top_el": 21.6,
          "pos": [0.6, 0.6]}
SIDES = [{"equipment": "C-1", "id": i, "size": s, "service": v, "E": 0, "N": 0, "EL": z, "dir": d} for i, s, v, z, d in (
    ("N1", "DN250", "inlet", 6.5, [1, 0, 0]), ("N2", "DN100", "inlet", 13.8, [-1, 0, 0]), ("N3", "DN80", "inlet", 20.8, [1, 0, 0]))]


def test_a_column_without_a_drawing_gets_the_trays_that_the_pid_says(tmp_path):
    i = illustrate_column(COLUMN, SIDES, "30 valve trays")
    decks = [p["shapes"][0] for p in i["parts"] if p["name"] == "tray deck"]
    z = [d["o"][2] for d in decks]
    assert len(decks) == 30 and z == sorted(z) and min(z) > 6.5 and max(z) < 20.8
    assert "30 valve trays" in i["note"] and "from the P&ID" in i["note"] and all(p["illustrative"] for p in i["parts"])
    gap = [b - a for a, b in zip(z, z[1:]) if a < 13.8 < b]
    assert gap[0] > min(b - a for a, b in zip(z, z[1:])) + 0.2               # room for the feed
    walls = [p["shapes"][0] for p in i["parts"] if p["name"] == "downcomer and weir"]
    for k in range(1, 30):                                                   # each ends just above the deck below, under its weir
        assert 0 < min(q[0] for q in walls[k]["p"]) - z[k - 1] < 0.004 + 0.05
        assert (walls[k]["o"][0] - 0.6) * (walls[k - 1]["o"][0] - 0.6) < 0    # on the other side
    assert illustrate_column(COLUMN, SIDES, "2 beds, random packing") is None
    model_to_step({"equipment": [{**COLUMN, "inside": i}], "components": [], "nozzles": []}, str(tmp_path / "c.step"))
    assert "tray" not in (tmp_path / "c.step").read_text()


def test_trays_of_a_drawing_are_solids_and_counted(tmp_path):
    f = _Axis.vertical([0, 0, 0], [0, 1, 0])
    z = {"x": [1000, 1600, 2200], "od": 1000, "thk": 5, "weir": 40, "first": "down", "downcomer": {"at": 350, "below": 570, "thk": 6},
         "ring": {"w": 30, "h": 8}, "caps": {"name": "bubble caps", "od": 80, "h": 60, "hole": 50, "pitch": 120}}
    parts, text = bundle({"trays": [z]}, 0.001, f)
    n = len(next(p for p in parts if p["name"] == "tray deck")["shapes"][0]["h"])
    assert text == f"3 trays, {3 * n} bubble caps" and n > 20
    ys = [p["shapes"][0]["o"][1] for p in parts if p["name"] == "downcomer and weir"]
    assert ys[0] < 0 < ys[1] and ys[2] < 0
    e = {**COLUMN, "vendor": {"parts": parts}}
    model_to_step({"equipment": [e], "components": [], "nozzles": []}, str(tmp_path / "d.step"))
    assert not Check(str(tmp_path / "d.step")).run()
    with pytest.raises(ValueError, match="the drawing says 7"):
        bundle({"trays": [{**z, "caps": {**z["caps"], "count": 7}}]}, 0.001, f)
