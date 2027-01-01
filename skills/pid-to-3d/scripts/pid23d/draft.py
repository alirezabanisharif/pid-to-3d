"""First equipment layout from a P&ID model, for a P&ID that has no plot plan yet.

    python3 -m pid23d.draft unit_model.json -o unit.yaml     # then: pid2layout unit.yaml -o out

A P&ID says which equipment there is, not where it stands. This draft puts pumps in a row along a
road, vessels and exchangers in a row behind them in the order of the drawing, and a pipe rack along
the north edge. Vessel sizes come from the P&ID's equipment data where it gives them; nozzle heights
and orientations follow the place where the P&ID draws the nozzle. Everything that is assumed is
listed at the top of the file: replace it with the vendor's drawings and the real plot plan.
"""
import argparse
import json
import re
import sys

from . import standards as S
from .pidgraph import PIDGraph

ROTATING = ("pump", "blower", "fan", "compressor")
TYPES = [("pump", "pump"), ("blower", "fan"), ("fan", "fan"), ("compressor", "compressor"), ("tank", "tank"),
         ("vessel_h", "horizontal_vessel"), ("vessel", "vertical_vessel"), ("hx", "heat_exchanger"),
         ("exchanger", "heat_exchanger"), ("kettle", "heat_exchanger")]
GAP = 3.0            # between items in the vessel row, m
PUMP_PITCH = 4.0     # centre to centre, m
ROTOR = {"pump": {"L": 1.6, "W": 0.7, "H": 0.75}, "fan": {"L": 1.8, "W": 1.0, "H": 1.3},
         "compressor": {"L": 4.0, "W": 2.0, "H": 2.0}}


def equipment_size(e, typ):
    """(diameter, length or height over the heads) in m from the text of the P&ID, None where not given."""
    t = str((e.get("callout") or {}).get("SIZE") or "")
    m = re.search(r"([\d.]+)\s*(?:mm\s*)?(?:ID|OD)?\s*[x×]\s*([\d.]+)\s*(?:mm\s*)?(T/T|H)?", t)
    if not m:
        return None, None
    d, h = float(m[1]) / 1000, float(m[2]) / 1000
    if typ != "tank" and m[3] != "H":
        h += d / 2                       # two 2:1 elliptical heads
    return round(d, 3), round(h, 3)


def _links(g, model):
    """(nozzle, nozzle, line tag) of every two nozzles joined by pipe; does not run through equipment."""
    adj = {}
    for e in model["edges"]:
        if not e.get("signal"):
            adj.setdefault(e["a"], []).append(e["b"])
            adj.setdefault(e["b"], []).append(e["a"])
    by = {n["id"]: n for n in model["nodes"]}
    out = []
    for n in model["nodes"]:
        if n["kind"] != "nozzle":
            continue
        seen, q = {n["id"]}, [n["id"]]
        while q:
            x = q.pop()
            for y in adj.get(x, []):
                if y in seen or by[y]["kind"] == "instrument":
                    continue
                seen.add(y)
                if by[y]["kind"] == "nozzle":
                    if by[y]["owner"] != n["owner"]:
                        out.append((n, by[y]))
                else:
                    q.append(y)
    return out, adj


def draft(model):
    """(layout input as a dict, list of what was assumed)"""
    g, said = PIDGraph(model), []
    links, adj = _links(g, model)
    noz = {}
    for n in model["nodes"]:
        if n["kind"] == "nozzle":
            noz.setdefault(n["owner"], []).append(n)

    def nsize(n):
        if n.get("size"):
            return S.size_in(n["size"], 2.0)
        for y in adj.get(n["id"], []):
            s = g.edge_size(n["id"], y)
            if s:
                return s
        return 2.0

    items, ids = {}, {}
    for tag, e in model["equipment"].items():
        kind = e.get("kind") or ""
        typ = next((t for k, t in TYPES if k in kind), None)
        if typ is None:
            said.append(f"{tag}: equipment kind '{kind}' is not known to the draft, drawn as a vertical vessel")
            typ = "vertical_vessel"
        if e.get("column"):
            typ = "column"
        d = {"tag": tag, "name": (e.get("callout") or {}).get("NAME") or tag, "type": typ}
        D, H = equipment_size(e, typ)
        if typ in ROTOR:
            d.update(ROTOR[typ], rot=90)
            said.append(f"{tag}: size {d['L']} x {d['W']} x {d['H']} m, suction at 0.45 m, discharge on top")
        else:
            if D is None:
                D, H = {"heat_exchanger": (0.6, 4.0), "horizontal_vessel": (1.4, 4.0),
                        "tank": (3.0, 4.0)}.get(typ, (1.2, 3.0))
                said.append(f"{tag}: {D} m diameter, {H} m long or high (no size on the P&ID)")
            d.update({"D": D, ("L" if typ in ("heat_exchanger", "horizontal_vessel") else "H"): H})
        items[tag] = d

    # heights
    fed = {}                             # vessel -> pumps that take suction from it
    for a, b in links:
        if a["nkind"] == "suction" and items[a["owner"]]["type"] == "pump":
            fed.setdefault(b["owner"], set()).add(a["owner"])
    above = {}
    for a, b in links:
        ea, eb = items[a["owner"]], items[b["owner"]]
        if ea["type"] == "heat_exchanger" and eb["type"] == "horizontal_vessel" and a["nkind"] == "outlet" \
                and "top" in str(b.get("side")) and "bottom" in str(a.get("side")):
            above[a["owner"]] = b["owner"]
    for tag, d in items.items():
        low = any("bottom" in str(n.get("side")) for n in noz.get(tag, []))
        if d["type"] == "tank":
            d["base_el"] = 0.3
        elif d["type"] in ("vertical_vessel", "column"):
            d["base_el"] = 3.0 if d["type"] == "column" else (2.0 if low else 0.5)
        elif d["type"] == "horizontal_vessel":
            d["cl_el"] = round((2.0 if tag in fed else 1.5) + d["D"] / 2, 2)
        elif d["type"] == "heat_exchanger" and tag not in above:
            d["cl_el"] = round(1.2 + d["D"] / 2, 2)
        else:
            continue
        said.append(f"{tag}: {'base' if 'base_el' in d else 'centreline'} at EL {d.get('base_el', d.get('cl_el'))} m")
    for tag, drum in above.items():
        d, v = items[tag], items[drum]
        d["cl_el"] = round(v["cl_el"] + v["D"] / 2 + 3.0 + d["D"] / 2, 2)
        d["on_structure"] = True
        said.append(f"{tag}: on a structure above {drum} at EL {d['cl_el']} m, so that it drains by gravity")

    # positions: pumps south, vessels behind them, rack north
    cx = {t: sum(model["equipment"][t]["box"][::2]) / 2 for t in items}
    row = sorted((t for t in items if items[t]["type"] not in ROTOR and t not in above), key=cx.get)
    x, dmax = 4.0, max([items[t]["D"] for t in row] + [1.0])
    ry = round(11.5 + dmax / 2, 2)
    for t in row:
        w = items[t].get("L") or items[t]["D"]
        w = max([w] + [items[u]["L"] for u, v in above.items() if v == t])
        items[t]["pos"] = [round(x + w / 2, 2), ry]
        x += w + GAP
    for t, v in above.items():
        items[t]["pos"] = list(items[v]["pos"])
    want = {}
    for t in items:
        if items[t]["type"] in ROTOR:
            src = [b["owner"] for a, b in links if a["owner"] == t and a["nkind"] == "suction" and "pos" in items[b["owner"]]]
            want[t] = items[src[0]]["pos"][0] if src else 4.0 + (cx[t] / 1300) * max(x - 4, 8)
    order = sorted(want, key=lambda t: (want[t], cx[t]))
    groups = []                          # items that want the same place stand around it
    for t in order:
        if groups and abs(want[groups[-1][0]] - want[t]) < 0.01:
            groups[-1].append(t)
        else:
            groups.append([t])
    px = 0.0
    for gr in groups:
        x0 = max(want[gr[0]] - (len(gr) - 1) * PUMP_PITCH / 2, px + PUMP_PITCH if px else 3.0)
        for k, t in enumerate(gr):
            px = round(x0 + k * PUMP_PITCH, 2)
            items[t]["pos"] = [px, 5.0]
    width = float(round(max(x + 1.0, px + 4.0, 18.0) + 0.49))
    rack_y = round(ry + dmax / 2 + 7.5, 1)

    for tag, d in items.items():
        d["nozzles"] = _nozzles(tag, d, model["equipment"][tag], noz.get(tag, []), nsize, ids, said)
    said.append("all positions, the rack, the road and the plot size: from the draft's own arrangement")
    conns, seen = [], set()
    for a, b in links:
        k = frozenset((a["id"], b["id"]))
        if a["id"] in ids and b["id"] in ids and k not in seen:
            seen.add(k)
            tg = next((g.edge_tag(a["id"], y) for y in adj[a["id"]] if g.edge_tag(a["id"], y)), None)
            conns.append({"line": tg or "untagged", "from": f"{a['owner']}.{ids[a['id']]}",
                          "to": f"{b['owner']}.{ids[b['id']]}"})
    dr = model.get("drawing") or {}
    eq = [{"tag": "PR-01", "name": "Pipe rack", "type": "rack", "pos": [width / 2, rack_y], "L": width, "W": 6.0,
           "bay": 6.0, "tiers": [6.0, 7.5]}, *items.values(), {"tag": "RD-01", "type": "road", "edge": "S", "W": 2.5}]
    return {"project": {"title": f"{dr.get('title') or 'Unit'} - equipment layout", "drawing_no": "LAYOUT-DRAFT",
                        "rev": "A", "status": "DRAFT - ASSUMED POSITIONS"},
            "plot": {"origin": [0, 0], "size": [width, round(rack_y + 4.0, 1)]},
            "equipment": eq, "connections": conns}, said


def _nozzles(tag, d, e, nodes, nsize, ids, said):
    out, used = [], []
    x0, y0, x1, y1 = e["box"]
    if d["type"] == "tank":                      # the box is the shell; the roof is above it
        pass
    for n in nodes:
        nk, lab = n["nkind"], n.get("label")
        z = {"id": lab or f"n{n['id']}", "size": f"DN{S.dn(nsize(n))}", "service": nk}
        fx = min(max((n["pos"][0] - x0) / (x1 - x0), 0.0), 1.0)
        fz = min(max((y1 - n["pos"][1]) / (y1 - y0), 0.0), 1.0)
        side = str(n.get("side") or "")
        if d["type"] in ROTOR:
            if nk not in ("suction", "discharge"):
                continue                         # casing vent and drain: by the vendor
            z["id"] = nk[0].upper()
            z.update({"face": "E", "elev": 0.45} if nk == "suction" else {"face": "top", "at": [round(0.28 * d["L"], 2), 0]})
        elif d["type"] in ("horizontal_vessel", "heat_exchanger"):
            if "top" in side or "bottom" in side:
                lim = d["L"] / 2 - (0.35 if d["type"] == "heat_exchanger" else d["D"] / 4 + 0.2)
                u = round(min(max((fx - 0.5) * d["L"], -lim), lim), 2)
                face = "top" if "top" in side else "bottom"
                while any(f == face and abs(u - v) < 0.4 for f, v in used):
                    u = round(u + (0.4 if u < 0 else -0.4), 2)
                used.append((face, u))
                z.update({"face": face, "at": [u, 0]})
            else:
                face = "W" if side == "left" else "E"
                v = round((fz if d["type"] == "horizontal_vessel" else 0.5) * d["D"], 2)
                while any(f == face and abs(v - q) < 0.35 for f, q in used) and v > 0.35:
                    v = round(v - 0.35, 2)
                used.append((face, v))
                z.update({"face": face, "elev": v})
        else:
            R = d["D"] / 2
            if "top" in side or ("bottom" in side and d["type"] != "tank"):
                u = round((fx - 0.5) * 2 * R * 0.75, 2)
                top = "top" in side
                while any(f == top and abs(u - v) < 0.35 for f, v in used):
                    u = round(u + 0.35, 2)
                used.append((top, u))
                z.update({"xyz": [u, 0, d["H"] + 0.15 if top else -0.15], "dir": [0, 0, 1 if top else -1]})
            else:
                head = 0.3 if d["type"] == "tank" else d["D"] / 4 + 0.15
                if "bottom" in side:             # a flat-bottomed tank has its low nozzles in the shell
                    v, ang = 0.3, 180
                    said.append(f"{tag}/{z['id']}: in the shell at 0.3 m, a flat-bottomed tank has no nozzle below")
                else:
                    v, ang = round(min(max(fz * d["H"], head), d["H"] - head), 2), 270 if side == "left" else 90
                while any(f == ang and abs(v - q) < 0.6 for f, q in used):
                    ang = (ang + 30) % 360
                used.append((ang, v))
                z.update({"face": "shell", "angle": ang, "elev": v})
        ids[n["id"]] = z["id"]
        out.append(z)
    if d["type"] not in ROTOR and out:
        said.append(f"{tag}: place and direction of {', '.join(z['id'] for z in out)} (from where the P&ID draws them)")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pid23d.draft", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pid", help="P&ID model (*_model.json of the P&ID generator)")
    ap.add_argument("-o", "--out", required=True, help="layout input to write (YAML for pid-to-layout)")
    a = ap.parse_args(argv)
    try:
        with open(a.pid) as f:
            m = json.load(f)
        if not any(n["kind"] == "nozzle" for n in m["nodes"]) or not any(e.get("tag") for e in m["edges"]):
            raise ValueError("this sheet has no line numbers or no equipment nozzles (a legend sheet?): nothing to lay out")
        d, said = draft(m)
    except (OSError, ValueError, KeyError) as e:
        print(f"input error: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    import yaml
    with open(a.out, "w") as f:
        f.write("# Draft from the P&ID. ASSUMED, replace with vendor drawings and the plot plan:\n")
        f.writelines(f"#   {s}\n" for s in said)
        yaml.safe_dump(d, f, sort_keys=False, allow_unicode=True, default_flow_style=None)
    print(f"{len(m['equipment'])} equipment, {len(said)} assumptions listed in {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
