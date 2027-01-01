import json
import os
import re
from collections import Counter

import pytest

from pid23d import standards as S
from pid23d.build import Model3D
from pid23d.cli import main
from pid23d.export import write_pcf
from pid23d.pidgraph import PIDGraph

HERE = os.path.dirname(__file__)
EX = os.path.join(HERE, "..", "skills", "pid-to-3d", "examples", "flare-ko-drum")
PID = os.path.join(EX, "flare-ko-drum-pid_model.json")
LAY = os.path.join(EX, "flare_ko_drum_unit_routing_input.json")


def load(p):
    with open(p) as f:
        return json.load(f)


@pytest.fixture(scope="module")
def model():
    return Model3D(load(PID), load(LAY)).build()


def test_standard_tables():
    assert S.od_m(6) == pytest.approx(0.1683)
    assert S.elbow_a(4) == pytest.approx(0.152)            # B16.9 LR 90
    assert S.flange(4, "A1")["od"] == pytest.approx(0.2286)   # B16.5 class 150
    assert S.flange(4, "B1")["od"] == pytest.approx(0.254)    # class 300
    assert S.valve_ff("gate", 6, "A1") == pytest.approx(0.267)  # B16.10
    assert S.valve_ff("check", 6, "A1") == pytest.approx(0.356)
    assert S.size_in('1 1/2"') == 1.5 and S.size_in("DN150") == 6
    assert S.reducer_sizes('4"x3"') == (4.0, 3.0)


def test_pid_graph_networks_and_sizes():
    g = PIDGraph(load(PID))
    nets = g.networks()
    suction = [n for n in nets if len(n["terminals"]) == 3 and
               any(g.nodes[t].get("nkind") == "suction" for t in n["terminals"])]
    assert len(suction) == 1
    net = suction[0]
    drum = [t for t in net["terminals"] if g.nodes[t].get("label") == "N6"][0]
    pump = [t for t in net["terminals"] if g.nodes[t].get("nkind") == "suction"][0]
    items = g.items_on(net, g.path(net, drum, pump))
    kinds = [i["kind"] for i in items]
    assert kinds[:4] == ["onoff", "valve", "strainer", "reducer"]
    red = items[3]
    assert (red["size_before"], red["size_after"]) == (4.0, 3.0)


def test_example_has_no_errors(model):
    errs = [i for i in model.issues if i["level"] == "ERROR"]
    assert not errs, errs
    tags = model.line_tags()
    assert '26"-FLG-00907-A12NR-PT' in tags and '6"-FLL-00911-A12NR-E' in tags
    assert sum(1 for c in model.components if c["type"] == "TEE") >= 2


def test_every_pcf_component_is_connected(model, tmp_path):
    files = write_pcf(model, str(tmp_path), "t")
    pts, free_ok = Counter(), set()

    def key(xyz):
        return tuple(round(float(v)) for v in xyz)
    for fn in files:
        comp, buf = None, []
        lines = open(fn).read().splitlines() + ["END"]
        for ln in lines:
            if not ln.startswith(" ") and ln.strip():
                if comp:
                    eps = [key(b.split()[1:4]) for b in buf if b.strip().startswith("END-POINT")]
                    bps = [key(b.split()[1:4]) for b in buf if b.strip().startswith("BRANCH1-POINT")]
                    co = [key(b.split()[1:4]) for b in buf if b.strip().startswith("CO-ORDS")]
                    if comp == "GASKET" or comp == "SUPPORT":
                        pass
                    elif comp.startswith("END-CONNECTION") or comp in ("CAP", "FLANGE-BLIND"):
                        for p in eps + co:
                            pts[p] += 1
                            free_ok.add(p)
                    elif comp == "OLET":
                        for p in bps:
                            pts[p] += 1
                            if any("INSTRUMENT" in b for b in buf):
                                free_ok.add(p)
                    else:
                        for p in eps + bps:
                            pts[p] += 1
                comp, buf = ln.strip(), []
            else:
                buf.append(ln)
    free = [p for p, n in pts.items() if n == 1 and p not in free_ok]
    assert not free, f"unconnected component ends: {free[:5]}"


def test_clash_is_reported():
    cfg = {"tie_ins": {"FLARE HEADER": {"at": [0.3, 22.0, 8.0], "dir": [1, 0, 0]},
                       "LPS": {"at": [0.3, 22.0, 8.0], "dir": [1, 0, 0]}}}
    m = Model3D(load(PID), load(LAY), cfg).build()
    assert any(i["level"] == "ERROR" and "clash" in i["text"] for i in m.issues)


def test_cli_writes_outputs(tmp_path):
    rc = main(["--pid", PID, "--layout", LAY, "-o", str(tmp_path)])
    assert rc == 0
    names = os.listdir(tmp_path)
    for suffix in ("_3d_piping.html", "_3d_check.md", "_mto.csv", "_mto_total.csv", "_3d_model.json"):
        assert any(n.endswith(suffix) for n in names), suffix
    pcfs = os.listdir(os.path.join(tmp_path, "flare_ko_drum_unit_pcf"))
    assert len(pcfs) >= 10
    txt = open(os.path.join(tmp_path, "flare_ko_drum_unit_pcf", pcfs[0])).read()
    assert txt.startswith("ISOGEN-FILES") and re.search(r"PIPELINE-REFERENCE ", txt)


def test_bad_input_exit_code(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{}")
    assert main(["--pid", str(p), "--layout", LAY, "-o", str(tmp_path)]) == 2


def test_control_valve_station_gets_bypass_loop(tmp_path):
    d = os.path.join(HERE, "data")
    m = Model3D(load(os.path.join(d, "transfer-pid_model.json")),
                load(os.path.join(d, "transfer_unit_routing_input.json"))).build()
    assert not [i for i in m.issues if i["level"] == "ERROR"]
    valves = [c for c in m.components if c["type"] == "VALVE"]
    assert any(c.get("vtype") == "control" for c in valves)
    assert any(c.get("vtype") == "globe" and c.get("role") == "bypass" for c in valves)
    assert sum(1 for c in m.components if c["type"] == "ELBOW" and c.get("bypass")) == 2
    # station tees and bypass are one closed loop: every bypass end meets a tee branch point
    tees = [c for c in m.components if c["type"] == "TEE"]
    ends = [c["ep1"] for c in m.components if c.get("bypass") and c["type"] == "PIPE"] + \
           [c["ep2"] for c in m.components if c.get("bypass") and c["type"] == "PIPE"]
    for t in tees:
        assert any(sum(abs(a - b) for a, b in zip(t["bp"], e)) < 1e-3 for e in ends)


def test_step_file_is_valid(model, tmp_path):
    from pid23d.export import model_json
    from pid23d.step import model_to_step
    from pid23d.stepcheck import Check
    p = model_to_step(model_json(model), str(tmp_path / "m.step"), "test")
    txt = open(p).read()
    assert "AUTOMOTIVE_DESIGN" in txt and "TOROIDAL_SURFACE" in txt and "CONICAL_SURFACE" in txt
    ch = Check(p)
    assert ch.run() == []
    assert ch.n_solids > 200


def test_stepcheck_catches_a_bad_solid(tmp_path):
    from pid23d.step import StepWriter
    from pid23d.stepcheck import Check
    w = StepWriter(1000.0)
    w.group("x")
    w.elbow([0, 0, 0], [1, 0, 0], [1, 1, 0], 0.1)
    w.cylinder([0, 0, 0], [0, 0, 1], 0.1)
    p = w.write(str(tmp_path / "ok.step"))
    assert Check(p).run() == []
    bad = open(p).read().replace("ADVANCED_FACE('',(#", "ADVANCED_FACE('',(#", 1)
    import re
    m = re.search(r"CIRCLE\('',#(\d+),([\d.]+)\)", bad)
    bad = bad.replace(m.group(0), f"CIRCLE('',#{m.group(1)},{float(m.group(2)) + 7})", 1)
    q = tmp_path / "bad.step"
    q.write_text(bad)
    assert Check(str(q)).run()
