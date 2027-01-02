"""Piping layout checks on the 3D model (rule source in brackets in each finding)."""
import math

import numpy as np

from . import standards as S
from .envelope import LYING, VERTICAL, deepest, operator, points, wheel_points
from .router import NEAR, Router, round_footprint
from .shapes import stem_axis, valve_size

R = S.RULES


def _v(p):
    return np.array(p, float)


def seg_dist(p1, q1, p2, q2):
    """Shortest distance between two 3D segments."""
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = d1 @ d1, d2 @ d2, d2 @ r
    if a < 1e-12 and e < 1e-12:
        return float(np.linalg.norm(r))
    if a < 1e-12:
        s, t = 0.0, np.clip(f / e, 0, 1)
    else:
        c = d1 @ r
        if e < 1e-12:
            t, s = 0.0, np.clip(-c / a, 0, 1)
        else:
            b = d1 @ d2
            den = a * e - b * b
            s = np.clip((b * f - c * e) / den, 0, 1) if den > 1e-12 else 0.0
            t = (b * s + f) / e
            if t < 0:
                t, s = 0.0, np.clip(-c / a, 0, 1)
            elif t > 1:
                t, s = 1.0, np.clip((b - c) / a, 0, 1)
    return float(np.linalg.norm(p1 + d1 * s - (p2 + d2 * t)))


def _radius(c):
    """Outside radius incl. insulation (flanges/valves: flange OD)."""
    tag = c.get("tag") or ""
    ins = S.insulation_m(tag.split("-")[-1]) if tag.count("-") >= 4 else 0.0
    if c["type"] in ("FLANGE", "VALVE", "STRAINER", "MISC") and not c.get("small"):
        return S.flange(c["size"], c.get("cls"))["od"] / 2
    return S.od_m(c["size"]) / 2 + ins


def run_checks(m):
    iss = m.issues
    comps = [c for c in m.components if c.get("ep2") is not None and c["type"] not in ("GASKET",)]
    # ---------------------------------------------------------------- valve operation
    for leg in m.legs:
        for c in leg.get("comps", []):
            if c["type"] != "VALVE" or c.get("small"):
                continue
            a, b = _v(c["ep1"]), _v(c["ep2"])
            mid = (a + b) / 2
            u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
            if c.get("actuated") and c.get("vtype") != "check":
                continue
            hw_el = operator(c)[0][2] if c.get("vtype") != "check" else mid[2]
            c["handwheel_el"] = round(float(hw_el), 2)
            if hw_el > R["handwheel_max_el"] + 1e-6 and c.get("vtype") != "check":
                seldom = (c.get("pos") or "") in ("LO", "LC", "CSO", "CSC") or c.get("role") in ("vent", "drain")
                what = f'{c.get("vtype")} valve {c["size"]:g}" handwheel at EL {hw_el:.1f} m'
                if c.get("platform"):
                    m.notes.append(f'{c["tag"]}: {what} is worked from the removable platform {c["platform"]}, '
                                   f'{c["above_floor"]:.2f} m above its floor - ok')
                else:
                    why = (" (locked / car-sealed or vent / drain: not operated in normal running, "
                           "platform or portable access acceptable)") if seldom else ""
                    no = "no room was found for one" if "platform" in c else "platforms are switched off"
                    iss.add("INFO" if seldom else "WARN", c["tag"], f'{what}, above {R["handwheel_max_el"]:.1f} m: '
                            f"platform, extension stem or chain operator needed, {no}{why}",
                            "ABS Ergonomic Notations figures 29, 30; piping layout practice")
            if c.get("vtype") == "check" and abs(u[2]) > 0.5:
                # the component runs in the walking direction; with_flow says whether the
                # P&ID flow goes the same way
                flow_up = (u[2] > 0) == bool(c.get("with_flow"))
                if not flow_up:
                    iss.add("ERROR", c["tag"], "swing check valve in a vertical line with "
                            "downward flow: it will not close; put it in a horizontal run or "
                            "use a spring-loaded / dual-plate check", "API 594; valve vendor data")
    # ---------------------------------------------------------------- pump suction straight run
    for leg in m.legs:
        for t, from_start in ((leg["start"], True), (leg["end"], False)):
            if not t or not t.get("pump_suction"):
                continue
            pts = [_v(p) for p in leg["pts"]]
            if not from_start:
                pts = pts[::-1]
            first = float(np.linalg.norm(pts[1] - pts[0]))
            D = S.od_m(t["size"])
            fittings = sum(pl["e1"] - pl["e0"] for pl in leg.get("placed", [])
                           if (pl["walk"] > 0) == from_start and pl["kind"] == "reducer")
            need = R["pump_suction_straight"] * D
            clear = first - S.elbow_a(t.get("end_size", t["size"])) - fittings
            if clear + 1e-6 < need:
                iss.add("WARN", t["tag"] or leg["net"]["tag"], f"pump suction {m._tname(t)}: "
                        f"{clear:.2f} m straight before the nozzle, {need:.2f} m (5 D) recommended",
                        "ANSI/HI 9.6.6")
            else:
                m.notes.append(f"{m._tname(t)}: {clear:.2f} m straight run before the suction "
                               f"(5 D = {need:.2f} m) - ok")
    # ---------------------------------------------------------------- clashes between lines
    pipes = [c for c in comps if c["type"] in ("PIPE", "VALVE", "FLANGE", "STRAINER", "ELBOW",
                                               "REDUCER", "TEE", "MISC")]
    found = set()
    tees = [(_v(c["cp"]), S.tee_c(c["size"])) for c in m.components
            if c["type"] in ("TEE", "OLET") and c.get("cp")]
    blow = [_v(c["cp"]) for c in m.components if c.get("kind") == "psv" and c.get("cp")]     # body and outlet flange
    for i in range(len(pipes)):
        ci = pipes[i]
        a1, b1 = _v(ci["ep1"]), _v(ci["ep2"])
        for j in range(i + 1, len(pipes)):
            cj = pipes[j]
            if ci["tag"] == cj["tag"] or ci["leg"] == cj["leg"]:
                continue
            if _connected(ci, cj):
                continue
            a2, b2 = _v(cj["ep1"]), _v(cj["ep2"])
            d = seg_dist(a1, b1, a2, b2) - _radius(ci) - _radius(cj)
            if d < R["clear_pipe"] - 1e-6:
                if any(seg_dist(a1, b1, p, p) < 0.5 and seg_dist(a2, b2, p, p) < 0.5 for p in blow):
                    continue
                near_tee = any(min(seg_dist(a1, b1, cp, cp), seg_dist(a2, b2, cp, cp)) < 2 * C + 0.15
                               and seg_dist(a1, b1, cp, cp) < 2 * C + 0.35
                               and seg_dist(a2, b2, cp, cp) < 2 * C + 0.35 for cp, C in tees)
                if near_tee:
                    continue
                key = tuple(sorted((ci["tag"] or "", cj["tag"] or "")))
                if key in found:
                    continue
                found.add(key)
                iss.add("ERROR" if d < 0 else "WARN", f"{ci['tag']} / {cj['tag']}",
                        f"{'clash' if d < 0 else 'too close'}: {d * 1000:.0f} mm clear between "
                        f"{ci['type'].lower()} and {cj['type'].lower()} near "
                        f"E {a1[0]:.1f} N {a1[1]:.1f} EL {a1[2]:.1f} "
                        f"(min {R['clear_pipe'] * 1000:.0f} mm incl. insulation and flanges)",
                        "Bausbacher & Hunt: line spacing")
    # ---------------------------------------------------------------- room for the actuators
    for v in comps:
        if v["type"] != "VALVE" or not v.get("vendor"):
            continue
        a, b, d = _v(v["ep1"]), _v(v["ep2"]), v["vendor"]
        if d.get("rating") and S.parse_rating(d["rating"]) != S.rating_of(v.get("cls")):
            iss.add("INFO", v.get("item_tag") or v["tag"], f"the valve has {d['rating']} flanges, its line is "
                    f"{S.rating_text(v.get('cls'))}: the two flanges bolted to it are {d['rating']} too",
                    "ASME B16.5 / EN 1092-1: classes do not mate")
        u = (b - a) / np.linalg.norm(b - a)
        n = _v(v.get("stem") or stem_axis(list(u)))
        top = (a + b) / 2 + n * (d["match"] + d["H"])
        near = {c["tag"] for c in pipes if c is not v
                and seg_dist(top - n * d["H"] / 2, top, _v(c["ep1"]), _v(c["ep2"])) < d["D"] / 2 + _radius(c)}
        for e in m.ri["equipment"]:
            x0, y0, x1, y1 = Router.bbox(e["footprint"])
            gap = [max(lo - top[i], top[i] - hi, 0) for i, (lo, hi) in enumerate(((x0, x1), (y0, y1)))]
            if e["type"] not in ("rack", "road") and math.hypot(*gap) < d["D"] / 2 and e["top_el"] > top[2] - d["H"] / 2:
                near.add(e["tag"])
        for o in sorted(x or "pipe" for x in near):
            iss.add("ERROR", v.get("item_tag") or v["tag"], f"the actuator (top at EL {top[2]:.2f}) runs into {o}", "clash")
    # ---------------------------------------------------------------- room for the handwheels
    for v in comps:
        if v["type"] != "VALVE" or v.get("small") or v.get("actuated") or v.get("vendor") \
                or v.get("vtype") not in ("gate", "globe", "ball", "butterfly", "plug"):
            continue
        w, n, W, mid = operator(v)
        rim = wheel_points(v)
        near = {}
        for c in pipes:
            if c is v or c["tag"] == v["tag"] and _connected(c, v):
                continue
            d = min(seg_dist(p, p, _v(c["ep1"]), _v(c["ep2"])) for p in rim) - _radius(c) \
                if seg_dist(w, w, _v(c["ep1"]), _v(c["ep2"])) < W / 2 + _radius(c) + 0.1 else 9
            if d < S.access("wheel_clear") - 0.005:
                near[c["tag"] or "pipe"] = min(d, near.get(c["tag"] or "pipe", 9))
        for o, d in sorted(near.items()):
            iss.add("WARN" if d <= 0.02 else "INFO", v.get("item_tag") or v["tag"], f"the handwheel (diameter {W * 1000:.0f} mm, "
                    f"{math.dist(w, mid):.2f} m from the centreline) " + (f"touches {o}" if d <= 0 else f"is {d * 1000:.0f} mm "
                    f"from {o}, 75 mm needed for the hand") + ": turn the stem or move the valve",
                    "ABS Ergonomic Notations 4/10.3.5")
    # ---------------------------------------------------------------- what is drawn against every piece of equipment
    eqs = [e for e in m.ri["equipment"] if e["type"] not in ("rack", "road")]
    for c in comps:
        d, tag = deepest(points(c), eqs)
        name = f'{c.get("vtype") or ""} {c["type"].lower()} {c["size"]:g}"'.strip()
        if d > 0.01:
            iss.add("ERROR", c.get("item_tag") or c["tag"], f"the {name} stands {d * 1000:.0f} mm inside {tag} at "
                    f"{_at(c)}", "clash, drawn bodies")
        elif c["type"] == "VALVE" and not (c.get("small") or c.get("actuated") or c.get("vendor") or c.get("vtype") == "check"):
            d, tag = deepest(wheel_points(c), eqs)
            if d > -S.access("wheel_clear") + 0.002:
                iss.add("WARN", c.get("item_tag") or c["tag"], f"the handwheel of the {name} is {-d * 1000:.0f} mm from {tag} at "
                        f"{_at(c)}, 75 mm needed for the hand", "ABS Ergonomic Notations 4/10.3.5")
    _beside_vessels(m, [e for e in eqs if e["type"] in LYING + VERTICAL])
    _loops(m)
    _posts(m, pipes)
    # ---------------------------------------------------------------- equipment clearance
    for c in pipes:
        a, b = _v(c["ep1"]), _v(c["ep2"])
        for e in m.ri["equipment"]:
            if e["type"] in ("rack", "road"):
                continue
            if e["tag"] in _own_equipment(m, c):
                continue
            x0, y0, x1, y1 = Router.bbox(e["footprint"])
            lo = np.array([x0, y0, e.get("base_el", 0) if e.get("on_structure") else 0.0])
            hi = np.array([x1, y1, e["top_el"]])
            r, rd = _radius(c), round_footprint(e)
            for s in np.linspace(0, 1, 6):
                p = a + (b - a) * s
                if rd and math.hypot(p[0] - rd[0], p[1] - rd[1]) > rd[2] + r - 0.01:
                    continue
                if np.all(p >= lo - r + 0.01) and np.all(p <= hi + r - 0.01):
                    iss.add("ERROR", c["tag"], f"{c['type'].lower()} runs through {e['tag']} at "
                            f"E {p[0]:.1f} N {p[1]:.1f} EL {p[2]:.1f}", "clash")
                    break
            else:
                continue
            break
    # ---------------------------------------------------------------- steel under equipment
    from .structure import steel
    for tag, lo, hi in steel(m.ri):
        for c in pipes:
            a, b, r = _v(c["ep1"]), _v(c["ep2"]), _radius(c)
            for s in np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 0.05) + 1)):
                p = a + (b - a) * s
                if np.linalg.norm(np.maximum(0, np.maximum(np.array(lo) - p, p - np.array(hi)))) < r - 0.01:
                    iss.add("WARN", c["tag"], f"{c['type'].lower()} touches the assumed structure of {tag} at "
                            f"E {p[0]:.1f} N {p[1]:.1f} EL {p[2]:.1f}: move the steel or the pipe", "clash")
                    break
    # ---------------------------------------------------------------- headroom
    roads = [e for e in m.ri["equipment"] if e["type"] == "road"]
    for c in comps:
        if c["type"] != "PIPE":
            continue
        a, b = _v(c["ep1"]), _v(c["ep2"])
        if abs(a[2] - b[2]) > 1e-6:
            continue
        bop = a[2] - _radius(c)
        mid = (a + b) / 2
        for rd in roads:
            x0, y0, x1, y1 = Router.bbox(rd["footprint"])
            if x0 <= mid[0] <= x1 and y0 <= mid[1] <= y1 and bop < R["headroom_road"]:
                iss.add("ERROR", c["tag"], f"bottom of pipe EL {bop:.2f} over road {rd['tag']}: "
                        f"{R['headroom_road']:.1f} m headroom required", "plant roads")
        if 0 < bop < S.RULES["bop_min"] - 1e-3 and not c.get("underground"):
            iss.add("WARN", c["tag"], f"bottom of pipe EL {bop:.2f} m: below "
                    f"{R['bop_min']:.1f} m above grade", "grade piping on sleepers")
    # ---------------------------------------------------------------- level runs that block the way
    eqs = [Router.bbox(e["footprint"]) for e in m.ri["equipment"] if e["type"] not in ("rack", "road")]
    for leg in m.legs:
        low = leg.get("low")
        runs, z = 0.0, []
        for p, q in zip(leg["pts"], leg["pts"][1:]):
            p, q = _v(p), _v(q)
            if abs(p[2] - q[2]) > 1e-6 or p[2] < 0 or p[2] - S.od_m(leg["net"]["size"]) / 2 >= R["headroom_walkway"]:
                continue
            n = max(1, int(np.linalg.norm(q - p) / 0.1))
            for s in (np.arange(n) + 0.5) / n:
                x = p + (q - p) * s
                if low and seg_dist(x, x, low["a"], low["b"]) < NEAR + 0.05:
                    continue                            # the control-valve station belongs at grade, nobody walks beside it
                if any(x0 - NEAR <= x[0] <= x1 + NEAR and y0 - NEAR <= x[1] <= y1 + NEAR for x0, y0, x1, y1 in eqs):
                    continue
                runs += float(np.linalg.norm(q - p)) / n
                z.append(p[2])
        leg["blocks_way"] = round(runs, 2)
        suction = any(t and t.get("pump_suction") for t in (leg["start"], leg.get("end")))
        if runs > 2.0:
            iss.add("INFO" if suction else "WARN", (leg["start"].get("end_tag") or leg["net"]["tag"]), f"{runs:.1f} m of level pipe at EL "
                    f"{min(z):.2f} away from the equipment blocks the way: {R['headroom_walkway']:.1f} m clear is needed "
                    "over a walkway"
                    + (" (a pump suction stays low so that no gas pocket forms: give a step-over)" if suction else ""),
                    "OSHA 1910 / PIP PNE00003")
    # ---------------------------------------------------------------- flare / relief lines free-draining
    for tag, cs in m.line_tags().items():
        comm = (tag.split("-") + ["", ""])[1]
        if comm not in ("FLG", "FL", "PRV", "FLR", "RV"):
            continue
        legs = {c["leg"] for c in cs}
        for leg in m.legs:
            if not leg.get("comps") or leg["comps"][0]["leg"] not in legs:
                continue
            pts = [_v(p) for p in leg["pts"]]
            z = [p[2] for p in pts]
            if any((t or {}).get("lnoz", {}).get("relief") for t in (leg["start"], leg["end"])):
                seq = z if leg["start"].get("lnoz", {}).get("relief") else z[::-1]
                if any(b > a + 1e-6 for a, b in zip(seq, seq[1:])):
                    iss.add("ERROR", tag, "relief line has a pocket: it must fall continuously from the relief valve to the "
                            "header", "API 521: free-draining relief lines")
                else:
                    m.notes.append(f"{tag}: falls from the relief valve to the header (no pockets, API 521) - ok; slope "
                                   "the level runs 1:500 towards the header")
                continue
            ends_low = leg["end"] is not None and leg["end"]["kind"] == "nozzle"
            seq = z if ends_low else z[::-1]
            if leg["start"]["kind"] == "nozzle" and leg["end"] is not None \
                    and leg["end"]["kind"] == "offpage":
                # from the drum outwards: must not dip below the drum outlet on the way
                low = min(z[1:-1]) if len(z) > 2 else z[0]
                if low < z[0] - 1e-6:
                    iss.add("ERROR", tag, "relief line forms a low pocket after the drum outlet "
                            f"(EL {low:.2f} below the nozzle)", "API 521: free-draining relief lines")
                else:
                    m.notes.append(f"{tag}: rises from the drum and runs level to the battery "
                                   "limit, no pocket (API 521) - ok")
                continue
            pocket = any(seq[k + 1] > seq[k] + 1e-6 for k in range(len(seq) - 1))
            if pocket:
                iss.add("ERROR", tag, "relief line has a pocket: it must fall continuously "
                        "towards the knock-out drum", "API 521: free-draining relief lines")
            else:
                m.notes.append(f"{tag}: falls continuously towards the drum (no pockets, "
                               "API 521) - ok; slope the rack run 1:500 towards the drum")


def _beside_vessels(m, eqs):
    """Pipes too near a vessel or its saddles, the vessel they serve included. The straight pipe on a nozzle has to be near."""
    for leg in m.legs:
        pts = [_v(p) for p in leg["pts"]]
        ends = [(pts[0], pts[1])] + ([(pts[-1], pts[-2])] if (leg["end"] or {}).get("kind") == "nozzle" else [])
        found = set()
        for c in leg.get("comps", []):
            if c.get("ep2") is None or c["type"] not in ("PIPE", "ELBOW", "FLANGE", "REDUCER", "TEE") or c.get("small"):
                continue
            a, b = _v(c["ep1"]), _v(c["ep2"])
            on_nozzle = any(max(seg_dist(a, a, p, q), seg_dist(b, b, p, q)) < 0.01 for p, q in ends)
            tag = c.get("tag") or ""
            ins = S.insulation_m(tag.split("-")[-1]) if tag.count("-") >= 4 and c["type"] != "FLANGE" else 0.0
            P = points(c)
            for e in eqs:
                for s in e["_solids"]:
                    if on_nozzle and not (s[0] == "box" and e.get("saddles")):
                        continue
                    gap = -deepest(P, [{"tag": "", "_solids": [s]}])[0] - ins
                    if -0.01 < gap + 1e-9 and gap < R["clear_vessel"] - 0.005 and (e["tag"], s[0]) not in found:
                        found.add((e["tag"], s[0]))
                        what = f"a saddle of {e['tag']}" if s[0] == "box" else e["tag"]
                        iss = f"the {c['type'].lower()} {c['size']:g}\" passes {max(gap, 0) * 1000:.0f} mm from {what} at {_at(c)}, " \
                              f"{R['clear_vessel'] * 1000:.0f} mm needed"
                        m.issues.add("WARN", tag, iss, "piping layout practice")


def _loops(m):
    """A pipe that goes up and soon down again (or out and back) though nothing stands in the straight way."""
    eqs = [e for e in m.ri["equipment"] if e["type"] not in ("rack", "road")]
    for leg in m.legs:
        pts, own = [_v(p) for p in leg["pts"]], {id(c) for c in leg.get("comps", [])}
        last = len(pts) - 2 if (leg["end"] or {}).get("kind") == "nozzle" else len(pts) - 1
        for i in range(1, last - 2):
            p0, p1, p2, p3 = pts[i:i + 4]
            a, b, c = p1 - p0, p2 - p1, p3 - p2
            if a @ c > -1e-6 or np.linalg.norm(b) > 3.0 or np.linalg.norm(np.cross(a, c)) > 1e-6:
                continue
            k = min(np.linalg.norm(a), np.linalg.norm(c))
            low = leg.get("low")                        # down to a control-valve station, which is worked from grade
            if low and seg_dist(p1, p2, low["a"], low["a"]) < 0.05 and p1[2] - a[2] / np.linalg.norm(a) * k > 1.3:
                continue
            u, r = a / np.linalg.norm(a), _radius({"type": "PIPE", "size": leg["net"]["size"], "tag": leg["net"]["tag"]})
            x, y = p1 - u * k, p2 - u * k               # the straight way
            way = _ring_line(x, y, r)
            if deepest(way, eqs)[0] > -R["clear_vessel"] + 0.01:
                continue
            if any(o.get("ep2") is not None and id(o) not in own and o["type"] != "GASKET"
                   and seg_dist(x, y, _v(o["ep1"]), _v(o["ep2"])) < r + _radius(o) + R["clear_pipe"] for o in m.components):
                continue
            m.issues.add("WARN", leg["start"].get("end_tag") or leg["net"]["tag"], f"needless loop near E {p1[0]:.1f} N {p1[1]:.1f} EL {p1[2]:.1f}: the "
                         f"pipe goes {k:.2f} m {'up' if u[2] > 0.5 else 'down' if u[2] < -0.5 else 'aside'} and back, and nothing stands in the "
                         "straight way", "piping layout practice: fewest bends, no pockets")


def _ring_line(a, b, r):
    n = max(2, int(np.linalg.norm(b - a) / 0.1) + 1)
    return np.concatenate([a + (b - a) * t + r * np.vstack([np.eye(3), -np.eye(3)]) for t in np.linspace(0, 1, n)])


def _posts(m, pipes):
    """Posts of the supports that run into a pipe, flange or valve, or into equipment."""
    eqs = [e for e in m.ri["equipment"] if e["type"] not in ("rack", "road")]
    for s in m.supports:
        if not s.get("post"):
            continue
        x, y, z = s["at"]
        lo, hi = _v([x - 0.1, y - 0.1, 0]), _v([x + 0.1, y + 0.1, s["post"] - 0.02])
        hit = next((c for c in pipes if not (c["type"] == "PIPE" and c["tag"] == s["tag"] and seg_dist(_v(s["at"]), _v(s["at"]), _v(c["ep1"]),
                    _v(c["ep2"])) < 0.02) and deepest(points(c), [{"tag": "", "_solids": [("box", lo, hi)]}])[0] > 0.005), None)
        if hit:
            m.issues.add("ERROR", s["tag"], f"the post of support {s.get('mark')} runs into the {hit['type'].lower()} {hit['size']:g}\" of {hit['tag']} at "
                         f"{_at(hit)}", "clash, drawn bodies")
        g = np.array([[i, j, k] for i in (x - .1, x, x + .1) for j in (y - .1, y, y + .1) for k in np.linspace(0.05, s["post"], 30)])
        d, tag = deepest(g, eqs)
        if d > 0.005:
            m.issues.add("ERROR", s["tag"], f"the post of support {s.get('mark')} stands in {tag}", "clash, drawn bodies")


def _at(c):
    p = (_v(c["ep1"]) + _v(c["ep2"])) / 2
    return f"E {p[0]:.1f} N {p[1]:.1f} EL {p[2]:.1f}"


def _connected(a, b, tol=0.02):
    for p in (a["ep1"], a["ep2"]):
        for q in (b["ep1"], b["ep2"]):
            if math.dist(p, q) < tol:
                return True
    for c, d in ((a, b), (b, a)):
        if c.get("cp") and d.get("ep1") is not None:
            if math.dist(c["cp"], d["ep1"]) < 0.05 or math.dist(c["cp"], d["ep2"]) < 0.05:
                return True
    # a branch and the tee on the line it joins
    if a["type"] in ("TEE", "OLET") or b["type"] in ("TEE", "OLET"):
        t = a if a["type"] in ("TEE", "OLET") else b
        o = b if t is a else a
        if t.get("bp") and (math.dist(t["bp"], o["ep1"]) < 0.4 or math.dist(t["bp"], o["ep2"]) < 0.4):
            return True
    return False


def _own_equipment(m, c):
    leg = m.legs[0]
    for lg in m.legs:
        if lg.get("comps") and c in lg["comps"]:
            leg = lg
            break
    out = set()
    for t in (leg["start"], leg["end"]):
        if t and t.get("owner"):
            out.add(t["owner"])
    p = leg.get("parent")
    while p is not None:
        for t in (p["start"], p["end"]):
            if t and t.get("owner"):
                out.add(t["owner"])
        p = p.get("parent")
    # all equipment of the same network
    for t in leg["net"]["terms"]:
        if t.get("owner"):
            out.add(t["owner"])
    return out
