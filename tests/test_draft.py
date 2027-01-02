"""P&ID models straight from the generator, without a plot plan: layout draft, relief valve between two lines,
bypass of an on-off valve, line numbers across a reducer, open vents, and the count check of the isometrics."""
import copy

from pid23d import bomcheck
from pid23d.build import Model3D
from pid23d.draft import draft, equipment_size, main
from pid23d.pidgraph import PIDGraph


def model():
    n = lambda i, k, **kw: {"id": i, "kind": k, "pos": [0, 0], **kw}
    z = lambda i, lab, nk, size, side, pos: n(i, "nozzle", owner="V-1", label=lab, nkind=nk, size=size, side=side) | {"pos": pos}
    e = lambda a, b, run, tag=None, minor=False: {"a": a, "b": b, "run": run, "tag": tag, "minor": minor, "signal": False}
    return {
        "format": "pid-model/1", "drawing": {"title": "Test"}, "connectors": [],
        "equipment": {"V-1": {"tag": "V-1", "kind": "vessel_v", "box": [100, 100, 200, 400],
                              "callout": {"NAME": "Drum", "SIZE": "1600 ID x 4000 T/T mm"}},
                      "P-1": {"tag": "P-1", "kind": "pump_c", "box": [300, 500, 340, 540], "callout": None}},
        "nodes": [z(1, "N1", "psv", '3"', "top", [120, 90]), n(2, "psv", tag="PSV-1", size="2 J 3"), n(3, "offpage", text="FLARE", incoming=False),
                  z(4, "N2", "outlet", '4"', "right", [210, 200]), n(5, "tee"), n(6, "onoff", tag="XV-1"), n(7, "tee"),
                  n(8, "valve", vtype="gate"), n(9, "point"), n(10, "offpage", text="UNIT 2", incoming=False),
                  z(11, "N3", "vent", '2"', "top", [180, 90]), n(12, "point"),
                  z(13, "N4", "outlet", '4"', "bottom", [150, 410]),
                  n(14, "nozzle", owner="P-1", nkind="suction"), n(15, "nozzle", owner="P-1", nkind="discharge"),
                  n(16, "branch"), n(17, "valve", vtype="gate", role="drain"), n(18, "end", role="drain"),
                  n(19, "reducer", sizes='3"x2"'), n(20, "check"), n(21, "offpage", text="UNIT 3", incoming=False)],
        "edges": [e(1, 2, []), e(2, 3, 2, '4"-FL-101-A1'),                          # relief valve on its nozzle: no run
                  e(4, 5, 3, '4"-P-102-A1'), e(5, 6, 3), e(6, 7, 3), e(7, 10, 3),
                  e(5, 8, 4, minor=True), e(8, 9, 4, minor=True), e(9, 7, 5, minor=True),
                  e(11, 12, 6), e(13, 14, 7, '4"-P-103-A1'),
                  e(15, 16, 8, '3"-P-104-A1'), e(16, 17, 8, minor=True), e(17, 18, 8, minor=True), e(16, 19, 9),
                  e(19, 20, 9), e(20, 21, 9)]}


def routing(d):
    """What pid-to-layout makes of the draft, for the few shapes used here."""
    out = {"project": {}, "plot": d["plot"], "equipment": [], "nozzles": []}
    for q in d["equipment"]:
        if q["type"] == "road":
            continue
        x, y = q["pos"]
        w, h = (q["L"], q["W"]) if q["type"] == "rack" else (q["W"], q["L"]) if q["type"] == "pump" else (q["D"], q["D"])
        fp = [[x - w / 2, y - h / 2], [x + w / 2, y - h / 2], [x + w / 2, y + h / 2], [x - w / 2, y + h / 2]]
        base = q.get("base_el", 0.0)
        top = q["tiers"][-1] if q["type"] == "rack" else base + q["H"]
        out["equipment"].append({**{k: q[k] for k in ("tag", "type", "L", "bay", "tiers") if k in q}, "footprint": fp,
                                 "base_el": base, "top_el": top})
        for z in q.get("nozzles", []):
            if "xyz" in z:
                p, dr = [x + z["xyz"][0], y, base + z["xyz"][2]], z["dir"]
            elif z["face"] == "shell":
                s = 1 if z["angle"] == 90 else -1
                p, dr = [x + s * (q["D"] / 2 + 0.15), y, base + z["elev"]], [s, 0, 0]
            elif z["face"] == "E":              # the pump is turned by 90 degrees
                p, dr = [x, y + q["L"] / 2, z["elev"]], [0, 1, 0]
            else:
                p, dr = [x, y + z["at"][0], q["H"]], [0, 0, 1]
            out["nozzles"].append({"equipment": q["tag"], "id": z["id"], "size": z["size"], "service": z["service"],
                                   "E": round(p[0], 3), "N": round(p[1], 3), "EL": round(p[2], 3), "dir": dr})
    return out


def built():
    m = model()
    d, _ = draft(copy.deepcopy(m))
    return Model3D(m, routing(d), {"tie_ins": {"FLARE": {"at": [17.7, 21.0, 6.5], "dir": [-1, 0, 0]}}}).build()


def test_draft_takes_sizes_from_the_pid_and_lists_what_it_assumes():
    d, said = draft(model())
    v = next(q for q in d["equipment"] if q["tag"] == "V-1")
    assert (v["D"], v["H"]) == (1.6, 4.8)                       # tangent to tangent plus two elliptical heads
    assert {z["id"] for z in v["nozzles"]} == {"N1", "N2", "N3", "N4"}
    assert any("P-1: size" in s for s in said) and any("positions" in s for s in said)
    assert {"line": '4"-P-103-A1', "from": "V-1.N4", "to": "P-1.S"} in d["connections"]
    assert equipment_size({"callout": {"SIZE": "3000 ID x 4500 H mm"}}, "tank") == (3.0, 4.5)


def test_a_legend_sheet_is_refused(tmp_path, capsys):
    p = tmp_path / "legend.json"
    p.write_text('{"nodes": [{"id": 1, "kind": "valve"}], "edges": [], "equipment": {}}')
    assert main([str(p), "-o", str(tmp_path / "x.yaml")]) == 2 and "legend" in capsys.readouterr().err


def test_relief_valve_between_two_lines_is_an_angle_body():
    m = built()
    assert not [i for i in m.issues if i["level"] == "ERROR"], m.issues
    assert any("valve size 2 J 3" in i["text"] for i in m.issues)               # its lines are 3" and 4"
    v = next(c for c in m.components if c.get("kind") == "psv")
    assert v["size"] == 3 and v["size2"] == 4 and v["cp"][2] > v["ep1"][2]
    assert abs(v["ep2"][2] - v["cp"][2]) < 1e-6                 # the outlet is level
    line = [c for c in m.components if c["tag"] == '4"-FL-101-A1']
    assert min(sum((a - b) ** 2 for a, b in zip(c["ep1"], v["ep2"])) for c in line) < 1e-6       # starts at the outlet
    assert all(c["size"] == 4 for c in line)


def test_bypass_without_a_role_and_open_vent():
    m = built()
    assert sum(c["type"] == "VALVE" and c["tag"] == '4"-P-102-A1' for c in m.components) == 2
    assert not [c for c in m.components if c["type"] == "BLIND"]        # the vent is open, the drain has a cap
    assert any("open to the atmosphere" in n for n in m.notes)


def test_line_number_goes_on_behind_a_drain_and_a_reducer():
    g = PIDGraph(model())
    assert g.edge_tag(20, 21) == '3"-P-104-A1' and g.edge_size(20, 21) == 2 and g.edge_size(15, 16) == 3


def test_bom_check(tmp_path):
    """The two cases a user found: a valve on the wrong line, and a PN 16 check valve listed as a PN 10 gate valve."""
    bom, mto = tmp_path / "bom.csv", tmp_path / "mto.csv"
    iso = ['I1,L1,1,"PIPE, SMLS, BE, 88.9 x 3.2 MM, EN 10220",DN80,2.5,M', 'I1,L1,2,"CHECK VALVE, FL RF PN16, EN 558",DN80,1,EA',
           'I1,L1,3,"GATE VALVE HV-1, FL RF PN16, EN 558",DN80,1,EA', 'I1,L1,4,"STUD BOLT SET 8 x M16 x 90 MM, 2 NUTS EACH",DN80,4,SET',
           'I2,L2,1,"PIPE, SMLS, BE, 88.9 x 3.2 MM, EN 10220",DN80,1.0,M', 'I2,L2,2,"REDUCER ECC., BW, EN 10253-2",DN80xDN50,1,EA',
           'I2,L2,3,"PIPE SUPPORT (T-POST / STEEL): PS-1, PS-2",DN80,2,EA']
    mto.write_text('line,class,category,description,size_in,qty,unit\n'
                   'L1,P,Pipe,"DN80 88.9 x 3.2 mm, BE (EN 10220)",3,2.49,m\n'
                   'L1,P,Valve,"DN80 check valve, flanged RF PN 16, F-F 310 mm (EN 558)",3,1,pc\n'
                   'L1,P,Valve,"DN80 gate valve HV-1, flanged RF PN 16, F-F 180 mm (EN 558)",3,1,pc\n'
                   'L1,P,Bolting,DN80 PN 16: 8 stud bolts M16 x 90 mm with 2 nuts each (set),3,4,set\n'
                   'L2,P,Pipe,"DN80 88.9 x 3.2 mm, BE (EN 10220)",3,1.0,m\n'
                   'L2,P,Reducer,"DN80 x DN50 eccentric, BW (EN 10253-2)",3,1,pc\n'
                   'L2,P,Support,pipe support (T-post / steel),3,2,pc\n'
                   'L2,P,Support,"post of the supports, grade to underside of pipe",,3.1,m\n')

    def off(*change):
        bom.write_text("\n".join(["iso,line,pt,description,size,qty,unit"] + iso).replace(*change) + "\n")
        rows = bomcheck.compare(bom, mto)
        bad = bomcheck.differences(rows)
        bomcheck.write(tmp_path / "check.md", rows, bad)
        return [(r["line"], r["item"], r["size"], r["rating"], r["tag"], r["iso"] - r["takeoff"]) for r in bad]
    assert off("", "") == [] and "All items agree" in (tmp_path / "check.md").read_text()
    assert off('I1,L1,2,"CHECK', 'I2,L2,9,"CHECK') == [("L1", "Check valve", "DN80", "PN 16", "", -1),
                                                       ("L2", "Check valve", "DN80", "PN 16", "", 1)]
    assert off("CHECK VALVE, FL RF PN16", "GATE VALVE, FL RF PN10") == [("L1", "Check valve", "DN80", "PN 16", "", -1),
                                                                     ("L1", "Gate valve", "DN80", "PN 10", "", 1)]
    assert "## Differences" in (tmp_path / "check.md").read_text()
    assert [d[4] for d in off("HV-1", "HV-2")] == ["HV-1", "HV-2"]
    assert len(off("3.2 MM", "4 MM")) == 4 and len(off("8 x M16", "4 x M16")) == 2 and len(off("ECC.", "CONC.")) == 2


def test_relief_valve_to_the_open_keeps_the_size_and_number_of_its_outlet():
    m = model()
    m["nodes"][2] = {"id": 3, "kind": "point", "pos": [0, 0]}
    m["edges"][0]["tag"] = '3"-VG-100-A1'
    d, _ = draft(copy.deepcopy(m))
    b = Model3D(m, routing(d), {}).build()
    v = next(c for c in b.components if c.get("kind") == "psv")
    assert (v["size"], v["size2"], v["tag"]) == (3, 4, '3"-VG-100-A1')
    assert {c["type"] for c in b.components if c["tag"] == '4"-FL-101-A1'} == {"GASKET", "FLANGE", "PIPE"}


def test_steel_under_an_item_on_a_structure_misses_what_is_below():
    from pid23d import structure

    def item(tag, w, base, top, **k):
        return {"tag": tag, "type": "heat_exchanger", "pos": [5, 5], "base_el": base, "top_el": top, **k,
                "footprint": [[5 - w, 4.5], [5 + w, 4.5], [5 + w, 5.5], [5 - w, 5.5]]}
    ri = {"equipment": [item("E-1", 2.0, 6.0, 7.0, on_structure=True), item("D-1", 2.5, 1.5, 3.0)],
          "nozzles": [{"equipment": "E-1", "id": "N2", "size": "DN150", "E": 6.05, "N": 5, "EL": 5.9, "dir": [0, 0, -1]}]}
    notes = structure.frames(ri)
    assert len(notes) == 1 and "frame" not in ri["equipment"][1]
    low = [s for s in structure.steel(ri) if s[1][2] < 3.0]
    assert len(low) == 4                                                    # the columns only
    for _, lo, hi in low:
        assert hi[0] < 2.5 or lo[0] > 7.5 or hi[1] < 4.5 or lo[1] > 5.5
    for p in ri["equipment"][0]["frame"]["parts"]:
        if p["name"] != "structure column":
            assert p["c"][2] > 5.0
        if p["name"].endswith("saddle"):
            assert abs(p["c"][0] - 6.05) > 0.25                             # clear of the bottom nozzle
