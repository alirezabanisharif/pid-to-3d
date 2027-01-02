"""What a valve really fills, and the bodies of the equipment: do they meet?

The distance checks between lines use the centrelines. A handwheel or a bonnet stands far off the centreline, and it
belongs to a line that ends at the vessel below it, so this looks at the drawn solids themselves, against every piece of
equipment, the line's own one too.
"""
import math

import numpy as np

from . import standards as S
from .router import Router, round_footprint
from .shapes import shapes, stem_axis, valve_size

TURN = np.linspace(0, 2 * math.pi, 16, endpoint=False)
VERTICAL = ("vertical_vessel", "column", "tank", "scrubber", "silo", "stack")
LYING = ("horizontal_vessel", "heat_exchanger")


def _ring(o, u, r):
    u = np.array(u, float)
    u /= np.linalg.norm(u)
    x = np.cross(u, [0, 0, 1.0] if abs(u[2]) < 0.9 else [1.0, 0, 0])
    x /= np.linalg.norm(x)
    y = np.cross(u, x)
    return np.array(o, float) + r * (np.cos(TURN)[:, None] * x + np.sin(TURN)[:, None] * y)


def points(c, stem=None):
    """Points on the surface of a component, n x 3. stem: the direction to try instead of its own."""
    c = {**c, "od": S.od_m(c["size"], c.get("cls"))}
    if stem is not None:
        c["stem"] = list(stem)
    out = []
    for s in shapes(c) or []:
        k = s["k"]
        if k == "lathe":
            o, u = np.array(s["o"], float), np.array(s["u"], float)
            p = s["p"]
            for (h0, r0), (h1, r1) in zip(p, p[1:] or p):
                n = max(1, int(abs(h1 - h0) / 0.1))
                for t in np.linspace(0, 1, n + 1):
                    out.append(_ring(o + u * (h0 + (h1 - h0) * t), u, r0 + (r1 - r0) * t))
        elif k == "disc":
            out += [_ring(q, np.subtract(s["b"], s["a"]), s["r"]) for q in (s["a"], s["b"])]
        elif k == "ring":
            out.append(_ring(s["c"], s["u"], s["R"] + s["r"]))
        elif k == "box":
            x, z = np.array(s["x"], float), np.array(s["z"], float)
            y = np.cross(z, x)
            g = np.array([[i, j, q] for i in (-.5, 0, .5) for j in (-.5, 0, .5) for q in (-.5, 0, .5)]) * s["s"]
            out.append(np.array(s["c"], float) + g @ np.array([x, y, z]))
    if not out:                                     # pipe and fittings: round their centreline
        a, b = np.array(c["ep1"], float), np.array(c["ep2"], float)
        L = float(np.linalg.norm(b - a))
        if L < 1e-6:
            return np.zeros((0, 3))
        way = [a, np.array(c["cp"], float), b] if c["type"] == "ELBOW" and c.get("cp") else [a, b]
        for p, q in zip(way, way[1:]):
            d = float(np.linalg.norm(q - p))
            if d > 1e-6:
                out += [_ring(p + (q - p) * t, q - p, c["od"] / 2) for t in np.linspace(0, 1, max(2, int(d / 0.1) + 1))]
    return np.concatenate(out)


def solids(e, skirt=False):
    """Bodies of one piece of equipment, without its nozzles and its skirt, which has openings for the pipes: ("cyl", a, b, r, dished) or ("box", low, high)."""
    if e["type"] in ("rack", "road"):
        return []
    if e.get("vendor"):
        out = []
        for p in e["vendor"]["parts"]:
            if p.get("layer") in ("inner", "sheet", "mark") or any(w in p["name"] for w in ("nozzle", "flange", "neck"))\
                    or "skirt" in p["name"] and not skirt:
                continue
            if p["shape"] in ("cyl", "cone") and p.get("a") is not None:
                out.append(("cyl", np.array(p["a"], float), np.array(p["b"], float), max(p["r"], p.get("r2") or 0), 0.0))
            elif p["shape"] == "box":
                out.append(("box", np.subtract(p["c"], np.array(p["size"]) / 2), np.add(p["c"], np.array(p["size"]) / 2)))
        return out
    x0, y0, x1, y1 = Router.bbox(e["footprint"])
    z0, z1 = e.get("base_el", 0.0), e["top_el"]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if e["type"] in LYING:
        r, zc = (z1 - z0) / 2, (z0 + z1) / 2
        i = 0 if x1 - x0 >= y1 - y0 else 1
        a, b = np.array([cx, cy, zc]), np.array([cx, cy, zc])
        half = ((x1 - x0) if i == 0 else (y1 - y0)) / 2 - r / 2
        a[i] -= half
        b[i] += half
        return [("cyl", a, b, r, r / 2)] + [("box", np.subtract(p["c"], np.array(p["size"]) / 2), np.add(p["c"], np.array(p["size"]) / 2))
                                            for p in e.get("saddles", [])]
    if e["type"] in VERTICAL or round_footprint(e):
        r = min(x1 - x0, y1 - y0) / 2
        z0 = e.get("bottom_el", z0)                 # above its skirt
        return [("cyl", np.array([cx, cy, z0]), np.array([cx, cy, z1]), r, 0.0)]
    return [("box", np.array([x0, y0, z0]), np.array([x1, y1, z1]))]


def depth(P, s):
    """How far each point is inside the body s, m; negative: outside."""
    if s[0] == "box":
        return np.min(np.concatenate([P - s[1], s[2] - P], axis=1), axis=1)
    _, a, b, r, dish = s
    L = float(np.linalg.norm(b - a))
    u = (b - a) / L
    t = (P - a) @ u
    rho = np.linalg.norm(P - a - t[:, None] * u, axis=1)
    over = np.maximum(-t, t - L)
    if dish:                                        # elliptical heads
        k = np.clip(over / dish, 0, 1)
        return np.where(over < dish, r * np.sqrt(1 - k * k) - rho, np.minimum(r - rho, -(over - dish)))
    return np.minimum(r - rho, -over)


def deepest(P, equipment):
    """(depth, tag) of the worst meeting of the points with the equipment."""
    best = (-9.0, None)
    for e in equipment:
        for s in e.get("_solids") if e.get("_solids") is not None else solids(e):
            d = float(depth(P, s).max()) if len(P) else -9.0
            if d > best[0]:
                best = (d, e["tag"])
    return best


def operator(v, stem=None):
    """Where the handwheel of a valve is: (centre of the wheel, direction of the stem, diameter, centre of the valve)."""
    a, b = np.array(v["ep1"], float), np.array(v["ep2"], float)
    u = (b - a) / max(float(np.linalg.norm(b - a)), 1e-9)
    n = np.array(stem if stem is not None else v.get("stem") or stem_axis(list(u)), float)
    z = valve_size(v.get("vtype"), v["size"], S.od_m(v["size"]), v.get("vdim"), v.get("small"))
    mid = (a + b) / 2
    return mid + n * z["wheel"], n, z["W"], mid


def wheel_points(v, stem=None):
    """Points on the rim of the handwheel (the tip of a lever)."""
    w, n, W, _ = operator(v, stem)
    return np.concatenate([_ring(w, n, W / 2), [w]])
