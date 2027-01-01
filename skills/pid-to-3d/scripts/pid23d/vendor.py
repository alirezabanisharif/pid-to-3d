"""Pumps from the vendor's general-arrangement (GA) drawing instead of assumed boxes.

Config, dimensions in mm as they stand on the drawing::

    vendor_pumps:
      P-101:
        maker: ...            # maker, model, drawing: text for the reports
        model: ...
        drawing: ...
        baseplate: {L: 1500, W: 600, H: 150, end_to_discharge: 300}   # suction-side end to discharge centreline
        shaft_el: 400         # shaft centreline above the underside of the baseplate
        suction: {size: '2"', rating: CL300, x: 120}      # face from the discharge centreline
        discharge: {size: '1 1/2"', rating: CL300, h: 200}   # face above the shaft centreline; offset: 230
                              # when it is beside the shaft (positive: left, looking from the motor to the suction)
        drain: {size: '3/4"', rating: CL300, x: 180, below: 120}     # optional
        shaft_end: 500        # discharge centreline to the pump's coupling end
        dbse: 140             # distance between shaft ends
        motor: {L: 450, D: 250}
        casing: {D: 300, W: 140}          # optional, not dimensioned on most GA drawings (drawn only); thk: the wall
        internals:                        # optional, from the sectional drawing (needs casing.thk); x as for the suction
          source: ...
          impeller: {D: 210, x: [-15, 15], eye: 80, vanes: 6, closed: true}      # closed: with a front shroud
          shaft: [[-500, -80, 32], [-80, 20, 24]]                                # [from, to, diameter]
          seal: {x: [-110, -60], D: 60}
          bearings: [{x: [-300, -280], D: 72}, {x: [-460, -440], D: 72}]
        foundation: 0         # optional: underside of the baseplate above the layout's base elevation
        pulley: {D: 120, W: 90}           # belt drive at the shaft end instead of dbse and motor
        loads: {suction: "...", discharge: "..."}     # optional text, repeated in the report

Horizontal end-suction pumps with a top discharge (API 610 OH1 / OH2). The discharge nozzle
stays at the point and the pump in the direction the layout gave them. Where the line on the P&ID is larger than the
nozzle, a reducer is put at the nozzle and said so: the P&ID has to show it too.
"""
import copy

from . import standards as S
from . import cad
from . import pumpbody as B
from .internals import _Axis, pump

SUCTION, DISCHARGE = ("S", "SUC", "SUCTION"), ("D", "DIS", "DISCHARGE")


def _find(nozzles, word, ids):
    for n in nozzles:
        if word in (n.get("service") or "").lower() or n["id"].upper() in ids:
            return n
    raise ValueError(f"no {word} nozzle in the layout")


def _need(d, *path):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            raise ValueError("'" + ".".join(path) + "' missing")
        d = d[k]
    return d


def _nozzle(d, name, *lengths):
    size = S.size_in(_need(d, name, "size"))
    if size not in S.DN:
        raise ValueError(f"{name}.size '{d[name]['size']}' not understood")
    return [size, S.parse_rating(_need(d, name, "rating"))] + [_need(d, name, k) / 1000 for k in lengths]


def _rtext(r):
    return r if isinstance(r, str) else f"CL{r}"


def _axes(n):
    d = [round(float(v), 6) for v in n["dir"]]
    if sorted(abs(v) for v in d) != [0, 0, 1] or d[2]:
        raise ValueError("the suction nozzle of the layout must point along E or N")
    return d


def apply(pid, ri, pumps, issues, notes):
    """Copies of the P&ID model and the layout with the vendor's pumps in them."""
    pid, ri = copy.deepcopy(pid), copy.deepcopy(ri)
    eqs = {e["tag"]: e for e in ri["equipment"]}
    for tag, d in pumps.items():
        try:
            if tag not in eqs:
                raise ValueError("not in the layout")
            _place(eqs[tag], [n for n in ri["nozzles"] if n["equipment"] == tag], ri, d, notes)
            _check_space(eqs[tag], ri["equipment"], issues)
            _reducers(pid, ri, tag, issues, notes)
        except (ValueError, TypeError) as e:
            raise ValueError(f"vendor_pumps {tag}: {e}") from None
    return pid, ri


def valves(given, nodes, issues, notes):
    """Control valves from the vendor's data sheets, metres: {tag: {...}}. Config, mm:

        vendor_valves:
          FV-101: {face_to_face: 300, below: 100, to_actuator: 200, actuator: {H: 550, D: 330},
                   rating: CL300, maker: ..., model: ...}

    below and to_actuator are from the pipe's centreline (to the lowest point of the body, and to the match line of the
    actuator); actuator H is from that match line to its top, D is the diameter of its casing."""
    tags = {n.get("tag") for n in nodes}
    out = {}
    for tag, d in given.items():
        try:
            if tag not in tags:
                raise ValueError("not on the P&ID")
            v = {"ff": _need(d, "face_to_face"), "below": _need(d, "below"), "match": _need(d, "to_actuator"),
                 "H": _need(d, "actuator", "H"), "D": _need(d, "actuator", "D")}
            if min(v.values()) <= 0:
                raise ValueError("dimensions must be positive")
        except (ValueError, TypeError) as e:
            raise ValueError(f"vendor_valves {tag}: {e}") from None
        out[tag] = {k: x / 1000 for k, x in v.items()}
        if d.get("rating"):
            out[tag]["rating"] = _rtext(S.parse_rating(d["rating"]))
        name = " ".join(str(d[k]) for k in ("maker", "model") if d.get(k)) or "vendor data"
        notes.append(f"{tag}: dimensions from the vendor ({name}): face to face {v['ff']:g} mm, "
                     f"top of the actuator {v['match'] + v['H']:g} mm above the centreline")
    return out


def relief_valves(given, nodes, notes):
    """Relief valves as angle bodies, metres: {tag: {...}}. Config, in mm or in (units):

        relief_valves:
          PSV-101: {units: in, inlet: {size: '3"', rating: CL300, face: 6}, outlet: {size: '4"', rating: CL150, face: 7},
                    H: 28, W: ..., source: API 526 3L4}

    face: centre of the valve to the face of the flange; H (optional): centre to the top of the cap or lever."""
    tags = {n.get("tag") for n in nodes}
    out = {}
    for tag, d in given.items():
        try:
            if tag not in tags:
                raise ValueError("not on the P&ID")
            k = {"mm": 0.001, "in": 0.0254}.get(d.get("units", "mm"))
            if k is None:
                raise ValueError(f"units '{d['units']}' not understood (mm or in)")
            v = {}
            for side in ("inlet", "outlet"):
                size, rating, face = _nozzle(d, side, "face")
                if face <= 0:
                    raise ValueError("dimensions must be positive")
                v[side] = {"size": size, "rating": rating, "face": face * 1000 * k}
            if d.get("H"):
                v["H"] = d["H"] * k
        except (ValueError, TypeError) as e:
            raise ValueError(f"relief_valves {tag}: {e}") from None
        out[tag] = v
        a, b = v["inlet"], v["outlet"]
        notes.append(f"{tag}: relief valve {S.size_text(a['size'], None)} {_rtext(a['rating'])} x "
                     f"{S.size_text(b['size'], None)} {_rtext(b['rating'])}, centre to face {a['face'] * 1000:.0f} and "
                     f"{b['face'] * 1000:.0f} mm" + (f" ({d['source']})" if d.get("source") else ""))
    return out


def _metres(v):
    """The lengths of an internals entry in metres; counts and switches stay."""
    if isinstance(v, dict):
        return {k: x if k in ("vanes", "closed", "wrap") else _metres(x) for k, x in v.items()}
    return [_metres(x) for x in v] if isinstance(v, list) else v / 1000


def _place(e, nozzles, ri, d, notes):
    ns, nd = _find(nozzles, "suction", SUCTION), _find(nozzles, "discharge", DISCHARGE)
    u = _axes(ns)                                   # from the motor to the suction flange
    own = cad.box(d["cad"]) if d.get("cad") else None                               # the maker's model itself
    if own and not d.get("baseplate"):
        L, W, H, end = own[1] - own[0], 2 * max(-own[2], own[3]), 0.0, own[1]
    else:
        L, W, H, end = (_need(d, "baseplate", k) / 1000 for k in ("L", "W", "H", "end_to_discharge"))
    s_size, s_rating, s_x = _nozzle(d, "suction", "x")
    d_size, d_rating, d_h = _nozzle(d, "discharge", "h")
    shaft = _need(d, "shaft_el") / 1000
    tail = -own[0] if own and "shaft_end" not in d else _need(d, "shaft_end") / 1000
    belt = d.get("pulley") if not d.get("motor") else None
    if own:
        dbse, mL, mD = 0.0, 0.0, 2 * own[5]
    elif belt:
        dbse, mL, mD = 0.0, 0.0, _need(belt, "D") / 1000
        _need(belt, "W")
    else:
        dbse, mL = _need(d, "dbse") / 1000, _need(d, "motor", "L") / 1000
        mD = d["motor"].get("D", 260) / 1000
    side = d["discharge"].get("offset", 0) / 1000
    z0 = e.get("base_el", 0.0) + d.get("foundation", 0) / 1000
    zs = z0 + shaft
    cx, cy = nd["E"], nd["N"]                       # pumps in a row stay in line at the discharge

    def at(x, z, y=0.0):                            # x along the shaft from the discharge centreline
        y -= side                                   # the shaft is beside the discharge, if at all
        return [round(cx + u[0] * x - u[1] * y, 4), round(cy + u[1] * x + u[0] * y, 4),
                round(z, 4)]

    def put(n, p, direction, size, rating):
        n.update({"E": p[0], "N": p[1], "EL": p[2], "dir": direction, "size": f"DN{S.dn(size)}",
                  "nps": size, "rating": _rtext(rating), "vendor": True})
    up = [0.0, 0.0, 1.0]
    put(ns, at(s_x, zs), u, s_size, s_rating)
    put(nd, at(0, zs + d_h, side), up, d_size, d_rating)
    if d.get("drain"):
        size, rating, x, below = _nozzle(d, "drain", "x", "below")
        n = next((n for n in nozzles if "drain" in (n.get("service") or "").lower()), None)
        if n is None:
            n = {"equipment": e["tag"], "id": "DR", "service": "casing drain"}
            ri["nozzles"].append(n)
            notes.append(f"{e['tag']}: casing drain {S.nps_text(size)} {_rtext(rating)} on the vendor drawing, "
                         "not on the P&ID")
        put(n, at(x, zs - below), u, size, rating)

    # ---------------------------------------------------------------- what is drawn
    cD, cW = (d.get("casing", {}).get(k, v) / 1000 for k, v in (("D", 300), ("W", 140)))
    parts = []

    def cyl(name, a, b, r, kind):
        parts.append({"name": name, "kind": kind, "shape": "cyl", "a": a, "b": b, "r": round(r, 4)})
    fs, fd = (S.FLANGE[r][z] for r, z in ((s_rating, s_size), (d_rating, d_size)))
    f = _Axis(at(0, zs), True)
    f.x, f.right = tuple(u), (u[1], -u[0], 0.0)
    g = {"R": cD / 2, "W": cW, "thk": d.get("casing", {}).get("thk", 0) / 1000 or max(0.006, cD * 0.025), "s_x": s_x,
         "s_r": S.OD[s_size] / 2000, "s_fl": (fs[0] / 2000, fs[1] / 1000), "d_h": d_h, "d_r": S.OD[d_size] / 2000,
         "d_fl": (fd[0] / 2000, fd[1] / 1000), "side": side, "tail": tail, "br": min(cD, 0.24) / 2}
    base = {"lo": end - L, "hi": end, "w": W / 2, "z0": -shaft, "H": H}
    motor = None if belt else (-tail - dbse - mL, -tail - dbse, mD / 2)
    axis = {"o": f.at(0), "u": list(f.x), "up": list(f.up), "right": list(f.right)}
    inside = ""
    if own:
        parts, bodies = cad.parts(d["cad"], axis["o"], f.x, f.up)
        ri.setdefault("bodies", {}).update(bodies)
        if any(p["layer"] == "inner" for p in parts):
            inside = f"from the CAD model ({d.get('drawing') or 'supplied'})"
        parts += B.baseplate(f, base) if H else []
        if d.get("foundation"):
            parts.append(B.plinth(f, base, d["foundation"] / 1000))
    elif d.get("internals"):
        if not d.get("casing", {}).get("thk"):
            raise ValueError("internals need the wall of the casing: casing.thk")
        z = d["internals"]
        try:
            m = _metres({k: z[k] for k in ("impeller", "shaft", "seal", "bearings") if k in z})
            if belt:
                m["pulley"] = _metres({"x": belt.get("x") or [-tail * 1000, -tail * 1000 + belt["W"]], "D": belt["D"]})
            more, inside = pump(f, g, m)
        except KeyError as x:
            raise ValueError(f"internals: {x} missing") from None
        parts += more
        inside += f" ({z.get('source') or d.get('drawing') or 'vendor drawing'})"
        parts += B.baseplate(f, base) + B.pump_feet(f, g, base, B.Scroll(g, *B.size_volute(g, m["impeller"]["D"] / 2 + g["thk"] + 0.004)))
        parts += B.drive(f, *motor, base, end=-tail) if motor else []
    else:
        parts += B.whole(f, g, base, motor)
        if belt:
            cyl("belt pulley", at(-tail, zs), at(-tail + belt["W"] / 1000, zs), mD / 2, "motor")

    # ---------------------------------------------------------------- layout record
    rect = [at(x, 0, y)[:2] for x, y in ((end, W / 2), (end, -W / 2), (end - L, -W / 2), (end - L, W / 2))]
    e.update({"footprint": rect, "pos": at(end - L / 2, 0)[:2], "top_el": round(zs + max(d_h, mD / 2), 3), "vendor": {
        "maker": d.get("maker", ""), "model": d.get("model", ""), "drawing": d.get("drawing", ""), "parts": parts,
        **({"inside": inside, "axis": axis} if inside else {"cad": True} if own else {"pump": {**g, "axis": axis}})}})
    if e.get("access"):
        c = e.get("clearance", 1.0)
        xs, ys = [p[0] for p in rect], [p[1] for p in rect]
        e["access"] = [[max(xs) + c, min(ys) - c], [max(xs) + c, max(ys) + c],
                       [min(xs) - c, max(ys) + c], [min(xs) - c, min(ys) - c]]
    name = " ".join(str(d[k]) for k in ("maker", "model") if d.get(k)) or "vendor data"
    notes.append(f"{e['tag']}: dimensions from the vendor {'model' if own else 'drawing'} ({name}, {d.get('drawing', 'no number given')}): "
                 f"suction {S.nps_text(s_size)} {_rtext(s_rating)}, discharge {S.nps_text(d_size)} "
                 f"{_rtext(d_rating)}, shaft {shaft * 1000:.0f} mm above the underside of the {'baseplate' if H else 'feet'}")
    for k, v in (d.get("loads") or {}).items():
        notes.append(f"{e['tag']}: allowable {k} nozzle loads from the vendor drawing, for the stress check: {v}")


def _check_space(e, eqs, issues):
    def span(q):
        return [(min(p[i] for p in q["footprint"]), max(p[i] for p in q["footprint"])) for i in (0, 1)]
    a = span(e)
    for o in eqs:
        if o is e or o["type"] in ("rack", "road") or not o.get("footprint"):
            continue
        b = span(o)
        gap = max(max(lo2 - hi1, lo1 - hi2) for (lo1, hi1), (lo2, hi2) in zip(a, b))
        if gap < 0:
            issues.add("ERROR", e["tag"], f"the vendor's equipment overlaps {o['tag']}: change the layout")
        elif gap < 0.9:
            issues.add("WARN", e["tag"], f"{gap:.2f} m between the vendor's equipment and {o['tag']}: "
                       "run the layout again with the real size")


def _edge_size(e):
    return S.size_in(e.get("size") or (e.get("tag") or "").split("-")[0])


def _reducers(pid, ri, tag, issues, notes):
    noz = [n for n in ri["nozzles"] if n["equipment"] == tag and n.get("vendor")]
    nodes = {n["id"]: n for n in pid["nodes"]}
    for node in [n for n in pid["nodes"] if n.get("kind") == "nozzle" and n.get("owner") == tag]:
        label, kind = (str(node.get(k) or "").upper() for k in ("label", "nkind"))
        found = [z for z in noz if z["id"].upper() == (label or kind)] or [
            z for z in noz if any(k and k in (z.get("service") or "").upper() for k in (label, kind))]
        n = found[0] if len(found) == 1 else None
        if len(found) > 1:
            issues.add("WARN", f"{tag}.{label or kind}", "not clear which nozzle of the vendor drawing this is: "
                       "its size was not compared with the line; give the P&ID and the layout the same id")
        for e in [e for e in pid["edges"] if node["id"] in (e["a"], e["b"])] if n else []:
            line, size = _edge_size(e), n["nps"]
            if line is None or abs(line - size) < 1e-6:
                continue
            forward = e["a"] == node["id"]          # drawn from the nozzle
            far = nodes[e["b"] if forward else e["a"]]
            name = f"{tag}.{n['id']}"
            if far["kind"] == "reducer":
                s = list(S.reducer_sizes(far["sizes"]))
                s[0 if forward else 1] = size
                far["sizes"] = "x".join(S.nps_text(v) for v in s)
                e["size"] = S.nps_text(size)
                issues.add("WARN", name, f"nozzle {S.nps_text(size)} on the vendor drawing, {S.nps_text(line)} on the "
                           f"P&ID: the reducer there is now {far['sizes']}; correct the P&ID")
                continue
            suction = "suction" in (n.get("service") or "").lower()
            new = {"id": max(nodes) + 1, "kind": "reducer", "tag": None, "ecc": "FOT" if suction else None,
                   "sizes": "x".join(S.nps_text(v) for v in ((size, line) if forward else (line, size)))}
            nodes[new["id"]] = new
            pid["nodes"].append(new)
            near = dict(e, size=S.nps_text(size))
            near["a" if not forward else "b"] = new["id"]
            e["a" if forward else "b"] = new["id"]
            pid["edges"].insert(pid["edges"].index(e) + (0 if forward else 1), near)
            issues.add("WARN", name, f"nozzle {S.nps_text(size)} on the vendor drawing, line {S.nps_text(line)} on the "
                       f"P&ID: {'eccentric (flat on top)' if suction else 'concentric'} reducer added at the "
                       "nozzle; add it to the P&ID or change the equipment")
