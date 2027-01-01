"""What is inside the equipment: hollow shells, tube sheets, tubes, baffles, rods and partition plates.

From the vendor's drawing (config, units of the drawing; x, 'up' and 'right' as in equipment.py)::

    vendor_equipment:
      E-101:
        body:                                    # thk makes a cylinder hollow; bolts drills a flange
          - {x: [2, 98], od: 20, thk: 0.5}
          - {x: [-2, 0], od: 26, id: 19, bolts: {n: 16, d: 0.75, bc: 23}}
          - {x: [40, 50], od: 30, outer: [[40, 20], ...], inner: [[40, 19], ...]}      # [x, diameter]: expansion joint
        heads: [{x: -10, od: 20, depth: 5, thk: 0.25}, ...]
        internals:
          source: drawing and sheets
          tubesheets: [{x: [0, 2], od: 26, bolts: {n: 16, d: 0.75, bc: 23}}, ...]
          tubes: {od: 1, thk: 0.1, x: [0, 100], rows: [[right, [up, up, ...]], ...]}
          rods: [{name: tie rods, od: 0.375, x: [0, 80], rows: [[right, [up, ...]], ...]}]    # thk: a dummy tube
          baffles: [{x: [20, 20.25], od: 19, right: [-10, 5], up: [-9.5, 9.5]}]         # cut edges
          partitions: [{plane: up, at: 0, span: [-9, 9], x: [0, -13], depth: 4, half: 9, thk: 0.25}]
                      # plate across 'plane' at 'at', wide 'span', with an elliptical end of 'depth'

A column (x upwards; 'up' is angle 0 and 'right' angle 90 of the drawing)::

          trays:                                 # a list: one entry for each kind of tray
            - x: [1000, 1500, 2000]              # underside of every deck, from the bottom
              od: 1190
              thk: 5
              weir: 50                           # above the deck
              downcomer: {at: 430, below: 460, thk: 8}     # distance from the axis, length below the deck
              first: up                          # side of the lowest downcomer: up or down; they alternate
              ring: {w: 40, h: 10}               # support ring under the deck
              caps: {name: bubble caps, od: 100, h: 80, hole: 70, pitch: 140, count: 48}
                                                 # triangular pitch, or rows: [[right, [flow, ...]], ...] with the flow
                                                 # towards the downcomer; without od: holes only (sieve tray)

Without a drawing an exchanger gets an ILLUSTRATIVE bundle (illustrate) and a column ILLUSTRATIVE trays, as many and of
the type that the P&ID says (illustrate_column): usual proportions, for the page only, never in the STEP file, the
material list or the checks. An end-suction pump works the same way: internals of its sectional drawing in vendor_pumps
(vendor.py), else a usual rotor (illustrate_pump).
"""
import math
import re

from . import standards as S


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def part(name, shape, layer="inner"):
    return {"name": name, "kind": "vessel", "shape": "solid", "layer": layer, "shapes": [shape]}


def turn(f, pts, m="vessel"):
    """Solid of revolution about the axis of a closed section [(x, radius)], in metres."""
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
    return {"k": "turn", "o": f.at(0), "u": list(f.x), "ref": list(f.up), "m": m,
            "p": [[round(x, 5), round(max(r, 0.0005), 5)] for x, r in (pts if area > 0 else pts[::-1])]}


def plate(f, x0, t, holes, m, R=None, p=None):
    """Plate across the axis from x0, thickness t; outline a circle R or a polygon p; holes [(right, up, radius)]."""
    x, y = list(f.right), list(f.up)
    if sum(a * b for a, b in zip(_cross(x, y), f.x)) < 0:     # the frame of the shape must be right-handed
        o, z = f.at(x0 + t), -1
    else:
        o, z = f.at(x0), 1
    s = {"k": "plate", "o": o, "x": x, "y": y, "t": round(t, 5), "m": m,
         "h": [[round(v, 5) for v in h] for h in holes]}
    return {**s, **({"R": round(R, 5)} if R else {"p": [[round(a, 5), round(b, 5)] for a, b in p]})}


def bolt_holes(b, k):
    r = b["bc"] * k / 2
    return [(r * math.sin(2 * math.pi * (i + 0.5) / b["n"]), r * math.cos(2 * math.pi * (i + 0.5) / b["n"]),
             b["d"] * k / 2) for i in range(b["n"])]


def head(f, x, od, depth, thk, s, name="head"):
    """Hollow elliptical head from x, pointing along s = 1 or -1."""
    a = [math.pi / 2 * i / 12 for i in range(13)]
    q = [(x + s * depth * math.sin(t), od / 2 * math.cos(t)) for t in a]
    q += [(x + s * (depth - thk) * math.sin(t), (od / 2 - thk) * math.cos(t)) for t in reversed(a)]
    return part(name, turn(f, q), "outer")


def body(f, b, k, name):
    """One hollow or drilled piece of the body, or None when the drawing gave no wall."""
    x0, x1, R = min(b["x"]) * k, max(b["x"]) * k, b["od"] * k / 2
    if b.get("outer") or b.get("inner"):
        if not (b.get("outer") and b.get("inner")):
            raise ValueError("body: 'outer' and 'inner' belong together")
        q = [(x * k, d * k / 2) for x, d in b["outer"]] + [(x * k, d * k / 2) for x, d in reversed(b["inner"])]
        return part(name, turn(f, q), "outer")
    if "id" not in b and "thk" not in b:
        return None
    r = b["id"] * k / 2 if "id" in b else R - b["thk"] * k
    if not 0 < r < R:
        raise ValueError(f"body {b['x']}: the wall is thicker than the radius")
    if b.get("bolts"):
        return {**part(name, plate(f, x0, x1 - x0, [(0, 0, r)] + bolt_holes(b["bolts"], k), "vessel", R=R), "outer"),
                "section": turn(f, [(x0, r), (x1, r), (x1, R), (x0, R)])}
    return part(name, turn(f, [(x0, r), (x1, r), (x1, R), (x0, R)]), "outer")


def _at(rows, k):
    return [(r * k, u * k) for r, us in rows for u in us]


def _bites(p, holes):
    """Polygon p with the holes that cross one of its straight edges cut out of the edge; returns polygon, other holes."""
    out, left = [], list(holes)
    for a, b in zip(p, p[1:] + p[:1]):
        out.append(a)
        L = math.dist(a, b)
        if L < 0.02:
            continue
        d = [(b[0] - a[0]) / L, (b[1] - a[1]) / L]
        n = [-d[1], d[0]]                           # inwards: p runs counter-clockwise
        hit = []
        for h in left:
            s = (h[0] - a[0]) * d[0] + (h[1] - a[1]) * d[1]
            v = (h[0] - a[0]) * n[0] + (h[1] - a[1]) * n[1]
            w = math.sqrt(max(0.0, h[2] ** 2 - v * v))
            if abs(v) < h[2] - 1e-6 and s - w > 1e-6 and s + w < L - 1e-6:
                hit.append((s, v, w, h))
        for s, v, w, h in sorted(hit):
            left.remove(h)
            t0, t1 = math.atan2(-v, -w), math.atan2(-v, w)
            t0, t1 = t0 if t0 > 0 else t0 + 2 * math.pi, t1            # over the inner side, clockwise
            for i in range(9):
                t = t0 + (t1 - t0) * i / 8
                x, y = s + h[2] * math.cos(t), v + h[2] * math.sin(t)
                out.append((a[0] + d[0] * x + n[0] * y, a[1] + d[1] * x + n[1] * y))
    return out, left


def _away(c, a, b):
    """Distance of the point c from the segment a-b."""
    d = (b[0] - a[0], b[1] - a[1])
    t = ((c[0] - a[0]) * d[0] + (c[1] - a[1]) * d[1]) / (d[0] ** 2 + d[1] ** 2)
    t = min(1.0, max(0.0, t))
    return math.hypot(c[0] - a[0] - t * d[0], c[1] - a[1] - t * d[1])


def _disc(R, right, up):
    """Circle cut by the straight edges, counter-clockwise."""
    p = [(R * math.cos(math.radians(t)), R * math.sin(math.radians(t))) for t in range(0, 360, 4)]
    for i, (lo, hi) in ((0, right), (1, up)):
        for lim, s in ((lo, 1), (hi, -1)):
            q = []
            for a, b in zip(p, p[1:] + p[:1]):
                ia, ib = s * (a[i] - lim) >= 0, s * (b[i] - lim) >= 0
                if ia:
                    q.append(a)
                if ia != ib:
                    t = (lim - a[i]) / (b[i] - a[i])
                    q.append((a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
            p = [c for c, b in zip(q, q[1:] + q[:1]) if math.dist(c, b) > 1e-6]
    return p


def tubes(f, x0, x1, od, thk, at, m):
    return {"k": "tubes", "o": f.at(0), "u": list(f.x), "x": list(f.right), "y": list(f.up), "x0": round(x0, 5),
            "x1": round(x1, 5), "r": round(od / 2, 5), "ri": round(max(0.0, od / 2 - thk), 5) if thk else 0.0,
            "at": [[round(a, 5), round(b, 5)] for a, b in at], "m": m}


def bundle(d, k, f):
    """Parts of the config's 'internals' and one line that says what they are."""
    out, count = [], []
    span = lambda z: (min(z["x"]) * k, max(z["x"]) * k)
    bars = []                                       # (x0, x1, radius of the hole, points)
    t = d.get("tubes")
    if t:
        at = _at(t["rows"], k)
        if t.get("count", len(at)) != len(at):
            raise ValueError(f"internals: {len(at)} tubes in the rows, the drawing's list says {t['count']}")
        bars.append((*span(t), t["od"] * k / 2, at))
        out.append(part(f"{len(at)} tubes {t['od']:g} OD", tubes(f, *span(t), t["od"] * k, t.get("thk", 0) * k, at, "tube")))
        count.append(f"{len(at)} tubes")
    for r in d.get("rods", []):
        at = _at(r["rows"], k)
        bars.append((*span(r), r["od"] * k / 2, at))
        out.append({**part(f"{len(at)} {r.get('name', 'rods')} {r['od']:g} OD",
                           tubes(f, *span(r), r["od"] * k, r.get("thk", 0) * k, at, "rod")),
                    **({"note": r["note"]} if r.get("note") else {})})
        count.append(f"{len(at)} {r.get('name', 'rods')}")

    def through(x0, x1, blind):
        for a, b, r, at in bars:
            if a <= x0 + 1e-6 and b >= x1 - 1e-6 or not blind and a < x1 and b > x0:
                yield from ((p, q, r) for p, q in at)
    for z in d.get("tubesheets", []):
        x0, x1 = span(z)
        h = list(through(x0, x1, True)) + (bolt_holes(z["bolts"], k) if z.get("bolts") else [])
        out.append({**part("tube sheet", plate(f, x0, x1 - x0, h, "plate2", R=z["od"] * k / 2)), "layer": "sheet"})
    if d.get("tubesheets"):
        count.append(f"{len(d['tubesheets'])} tube sheets")
    for z in d.get("baffles", []):
        x0, x1 = span(z)
        R = z["od"] * k / 2
        lim = [[v * k for v in z.get(s, (-z["od"], z["od"]))] for s in ("right", "up")]
        p = _disc(R, *lim)
        p, h = _bites(p, list(through(x0, x1, False)))
        edge = lambda c: min(_away(c, a, b) for a, b in zip(p, p[1:] + p[:1]))
        h = [c for c in h if lim[0][0] < c[0] < lim[0][1] and lim[1][0] < c[1] < lim[1][1]
             and math.hypot(c[0], c[1]) < R and edge(c) > 0.9 * c[2]]
        h = [(*c[:2], min(c[2], edge(c) - 2e-4)) for c in h]        # a hole that touches the rim keeps a thin edge
        out.append(part("baffle", plate(f, x0, x1 - x0, h, "baffle", p=p)))
    if d.get("baffles"):
        count.append(f"{len(d['baffles'])} baffles")
    for z in d.get("partitions", []):
        out.append(part("pass partition plate", _partition(f, z, k)))
    trays = [(x * k, z) for z in d.get("trays", []) for x in z["x"]]
    side, caps = None, {}
    for i, (x, z) in enumerate(sorted(trays, key=lambda t: t[0])):
        if side is None:
            side = {"up": 1, "down": -1}[z.get("first", "up")]
        ps, n = tray(f, x, side * (-1) ** i, z, k)
        out += ps
        if z.get("caps"):
            nm = z["caps"].get("name", "holes")
            caps[nm] = caps.get(nm, 0) + n
            if z["caps"].get("count", n) != n:
                raise ValueError(f"internals: {n} {nm} on the tray at {z['x'][0]}, the drawing says {z['caps']['count']}")
    if trays:
        count.append(f"{len(trays)} trays")
        count += [f"{n} {nm}" for nm, n in caps.items()]
    if d.get("partitions"):
        count.append(f"{len(d['partitions'])} pass partition plates")
    return out, ", ".join(count)


def _pattern(c, R, at):
    """Triangular pitch over the active area: [(right, towards the downcomer)], in the units of the drawing."""
    p, half = c["pitch"], c.get("od", c["hole"]) / 2
    out, n = [], int(R / p) + 1
    for i in range(-n, n + 1):
        for j in range(-2 * n, 2 * n + 1):
            y, v = i * p * math.sqrt(3) / 2, (j + (i % 2) / 2) * p
            if math.hypot(y, v) < R - 1.6 * half and abs(v) < at - 1.4 * half:
                out.append((y, v))
    return out


def tray(f, x, s, z, k, m=("plate2", "baffle", "tube")):
    """Deck with its holes, downcomer with weir on the side s of 'up', support ring and caps; and their number."""
    R, t, dc = z["od"] * k / 2, z["thk"] * k, z["downcomer"]
    c, a = z.get("caps") or {}, dc["at"] * k
    if not 0 < a < R:
        raise ValueError("internals: the downcomer is outside the tray")
    ring = z.get("ring")
    free = R - (ring["w"] * k if ring else 0)
    at = _at(c["rows"], k) if c.get("rows") else [(p * k, q * k) for p, q in _pattern(c, free / k, dc["at"])] if c else []
    at = [(p, q * s) for p, q in at]
    dt = dc["thk"] * k
    edge = [-2 * R, a - dt / 2] if s > 0 else [dt / 2 - a, 2 * R]
    out = [part("tray deck", plate(f, x, t, [(p, q, c["hole"] * k / 2) for p, q in at], m[0],
                                   p=_disc(R, [-2 * R, 2 * R], edge)))]
    w = math.sqrt(free ** 2 - (a + dt / 2) ** 2)
    out.append(part("downcomer and weir", _partition(
        f, {"plane": "up", "at": s * a, "span": [-w, w], "x": [x - dc["below"] * k, x + t + z["weir"] * k],
            "thk": dt}, 1, m[1])))
    if ring:
        out.append(part("tray support ring", turn(f, [(x - ring["h"] * k, free), (x, free), (x, R), (x - ring["h"] * k, R)], m[0])))
    if at and c.get("od"):
        out.append(part(f"{len(at)} {c.get('name', 'caps')} {c['od']:g} OD",
                        tubes(f, x + t, x + t + c["h"] * k, c["od"] * k, 0, at, m[2])))
    return out, len(at)


def _partition(f, z, k, m="plate2"):
    x0, x1 = z["x"][0] * k, z["x"][1] * k           # x1 is where the head begins
    s, t = (1 if x1 > x0 else -1), z["thk"] * k
    a, b = z["span"][0] * k, z["span"][1] * k
    half, depth = z.get("half", max(abs(a), abs(b)) / k) * k, z.get("depth", 0) * k
    q = [(x0, a), (x0, b)]
    for i in range(25) if depth else (0, 24):
        w = b + (a - b) * i / 24
        q.append((x1 + s * depth * math.sqrt(max(0.0, 1 - (w / half) ** 2)), w))
    q = [c for c, n in zip(q, q[1:] + q[:1]) if math.dist(c, n) > 1e-6]
    if s > 0:
        q = q[::-1]
    across, off = (f.right, f.up) if z["plane"] == "up" else (f.up, f.right)
    n = _cross(f.x, across)
    side = sum(u * v for u, v in zip(n, off))
    o = f.at(0, *((z["at"] * k, 0) if z["plane"] == "up" else (0, z["at"] * k)))
    o = [round(c - v * t / 2, 5) for c, v in zip(o, n)]
    return {"k": "plate", "o": o, "x": list(f.x), "y": list(across), "t": round(t, 5), "m": m, "h": [],
            "p": [[round(u, 5), round(v, 5)] for u, v in q], "side": round(side)}


class _Axis:
    """The frame of an exchanger of the layout: x along its longer side."""

    def __init__(self, c, along):
        self.o, self.up = c, (0.0, 0.0, 1.0)
        self.x = (1.0, 0.0, 0.0) if along else (0.0, 1.0, 0.0)
        self.right = (self.x[1], -self.x[0], 0.0)

    @classmethod
    def vertical(cls, o, flow):
        f = cls(o, True)
        f.x, f.up, f.right = (0.0, 0.0, 1.0), tuple(flow), (flow[1], -flow[0], 0.0)
        return f

    def at(self, x, up=0.0, right=0.0):
        return [round(o + a * x + u * up + r * right, 5) for o, a, u, r in zip(self.o, self.x, self.up, self.right)]


ILLUSTRATIVE = "ILLUSTRATIVE: usual proportions, not from a drawing"


TRAYS = {"bubble": {"name": "bubble caps", "od": 0.1, "h": 0.07, "hole": 0.07, "pitch": 0.14},
         "valve": {"name": "valves", "od": 0.048, "h": 0.012, "hole": 0.039, "pitch": 0.1},
         "sieve": {"name": "holes", "hole": 0.025, "pitch": 0.09}}


def illustrate_column(e, nozzles, text=""):
    """A column of the layout without a vendor's drawing: hollow shell and usual trays, as many as the P&ID says."""
    text = str(text or "").lower()
    if "pack" in text:                              # a packed column has no trays: nothing is made up for it
        return None
    xs, ys = [p[0] for p in e["footprint"]], [p[1] for p in e["footprint"]]
    D, z0, z1 = min(max(xs) - min(xs), max(ys) - min(ys)), e.get("base_el") or 0.0, e["top_el"]
    if D < 0.3 or z1 - z0 < 3 * D:
        return None
    R, thk, lo, hi = D / 2, max(0.006, D * 0.008), z0 + D / 4, z1 - D / 4          # tangent lines
    mine = [n for n in nozzles if n["equipment"] == e["tag"] and abs(n["dir"][2]) < 0.5]
    big = [(n["EL"], S.od_m(S.size_in(n.get("size"), 4)) / 2, n) for n in mine if n.get("service") in ("inlet", "manway")]
    H = hi - lo
    inlets = [(z, r, n) for z, r, n in big if n["service"] == "inlet"]
    bottom = max([z + r for z, r, _ in inlets if z < lo + 0.3 * H] + [lo + 0.12 * H]) + 0.4
    reflux = [(z, n) for z, r, n in inlets if z > hi - 0.15 * H]
    top = min([z - 0.3 for z, _ in reflux] + [hi - 0.5])
    given = re.search(r"(\d+)", text)
    n = int(given[1]) if given else max(3, round((top - bottom) / 0.6) + 1)
    gaps = [z for z, r, _ in big if bottom + 0.3 < z < top - 0.3]
    extra = 0.3 if (top - bottom - 0.3 * len(gaps)) / max(1, n - 1) > 0.35 else 0.0
    step = (top - bottom - extra * len(gaps)) / max(1, n - 1)
    if n < 2 or step < 0.15:
        return None
    levels, z, left = [], bottom, sorted(gaps)
    for _ in range(n):
        levels.append(z)
        z += step
        while left and left[0] < z + extra / 2:
            left.pop(0)
            z += extra
    kind = next((v for w, v in TRAYS.items() if w in text or w == "bubble" and "cap" in text), TRAYS["valve"])
    c = dict(kind)
    while len(_pattern(c, R - thk - 0.04, 0.72 * R)) > 110:       # enough to see the pattern, light enough to turn
        c["pitch"] *= 1.1
    flow = reflux[0][1]["dir"] if reflux else [1.0, 0.0, 0.0]
    flow = [1.0, 0.0, 0.0] if abs(flow[0]) >= abs(flow[1]) else [0.0, 1.0, 0.0]
    f = _Axis.vertical([(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 0.0], flow)
    one = {"od": 2 * (R - thk) - 0.002, "thk": 0.004, "weir": 0.05, "ring": {"w": 0.03, "h": 0.01}, "caps": c}
    parts = [part("shell", turn(f, [(lo, R - thk), (hi, R - thk), (hi, R), (lo, R)]), "outer"),
             head(f, hi, D, R / 2, thk, 1), head(f, lo, D, R / 2, thk, -1)]
    # the reflux lands on the side away from the first downcomer: the top one lies opposite its nozzle
    s = -1 if reflux and sum(a * b for a, b in zip(reflux[0][1]["dir"], flow)) > 0 else 1
    s *= (-1) ** (n - 1)
    for i, x in enumerate(levels):
        fall = x - levels[i - 1] if i else step
        z = {**one, "downcomer": {"at": 0.72 * R, "below": fall - 0.044, "thk": 0.008}}   # ends 10 mm under the weir
        parts += tray(f, x, s * (-1) ** i, z, 1, ("guess", "guess2", "guess"))[0]
    for p in parts:
        p["illustrative"] = True
    said = f"{n} {kind['name'].rstrip('s') + ' ' if kind is not TRAYS['sieve'] else 'sieve '}trays"
    said = said.replace("bubble cap ", "bubble-cap ")
    return {"parts": parts, "illustrative": True,
            "note": f"{ILLUSTRATIVE}. {said}, " + (f"their number from the P&ID, {step * 1000:.0f} mm apart to fit the height"
                                                   if given else "their number is assumed too"),
            "axis": {"o": f.at((z0 + z1) / 2), "u": list(f.x), "up": list(f.up), "right": list(f.right)}}


def illustrate(e):
    """An exchanger of the layout without a vendor's drawing: shell and a typical bundle, {parts, note, axis}."""
    xs, ys = [p[0] for p in e["footprint"]], [p[1] for p in e["footprint"]]
    lx, ly = max(xs) - min(xs), max(ys) - min(ys)
    z0, z1 = e.get("base_el") or 0.0, e["top_el"]
    D, along = min(z1 - z0, min(lx, ly) * 1.2), lx >= ly
    L = max(lx, ly) - D / 2
    if D < 0.15 or L < 2 * D:
        return None
    f = _Axis([(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (z0 + z1) / 2], along)
    R, thk, ts = D / 2, max(0.006, D * 0.012), max(0.025, D * 0.06)
    a = -L / 2 + 0.6 * D                            # outer faces of the tube sheets
    od, pitch, Rb = 0.01905, 0.0238, R - thk - 0.006
    at, n = [], int(Rb / (pitch * math.sqrt(3) / 2)) + 1
    for i in range(-n, n + 1):
        for j in range(-n - 1, n + 2):
            p = (i * pitch * math.sqrt(3) / 2, (j + (i % 2) / 2) * pitch)
            if math.hypot(*p) < Rb - od and abs(p[1]) > od / 2 + 0.005:
                at.append(p)
    parts = [part("shell", turn(f, [(-L / 2, R - thk), (L / 2, R - thk), (L / 2, R), (-L / 2, R)]), "outer")]
    parts += [head(f, s * L / 2, D, R / 2, thk, s) for s in (-1, 1)]
    parts.append(part(f"{len(at)} tubes 19 mm OD", tubes(f, a, -a, od, 0.002, at, "guess")))
    for x in (a, -a - ts):
        parts.append({**part("tube sheet", plate(f, x, ts, [(p, q, od / 2) for p, q in at], "guess", R=R - thk)),
                      "layer": "sheet"})
    room = -2 * a - 2 * ts
    k = max(2, round(room / (0.6 * D)) - 1)
    for i in range(k):
        cut = [[-0.5 * R, 2 * R], [-2 * R, 0.5 * R]][i % 2]
        p, h = _bites(_disc(Rb, [-2 * R, 2 * R], cut), [(u, v, od / 2) for u, v in at])
        h = [c for c in h if cut[0] + od / 2 < c[1] < cut[1] - od / 2]
        parts.append(part("baffle", plate(f, a + ts + room * (i + 1) / (k + 1), 0.006, h, "guess", p=p)))
    parts.append(part("pass partition plate", _partition(
        f, {"plane": "up", "at": 0, "span": [-R + thk, R - thk], "x": [a, -L / 2], "depth": R / 2 - thk, "thk": 0.01}, 1)))
    for p in parts:
        p["illustrative"] = True
        if p["layer"] != "outer":
            p["shapes"][0]["m"] = "guess"
    return {"parts": parts, "note": f"{ILLUSTRATIVE}. {len(at)} tubes, {k} baffles", "illustrative": True,
            "axis": {"o": f.o, "u": list(f.x), "up": list(f.up), "right": list(f.right)}}


# ---------------------------------------------------------------- centrifugal pumps
def _ring(f, name, x0, x1, r0, r1, m, layer="inner"):
    return part(name, turn(f, [(x0, r0), (x1, r0), (x1, r1), (x0, r1)], m), layer)


def _rounded(x0, x1, r, R, c):
    """Outline of a casing half from the opening at x1 over the rim to the opening at x0."""
    q = [(x1, r)]
    q += [(x1 - c + c * math.cos(t), R - c + c * math.sin(t)) for t in (math.pi / 2 * i / 6 for i in range(7))]
    q += [(x0 + c - c * math.sin(t), R - c + c * math.cos(t)) for t in (math.pi / 2 * i / 6 for i in range(7))]
    return q + [(x0, r)]


def pump(f, g, z, guess=False):
    """Hollow casing, necks and bearing bracket of an end-suction pump and its rotor, in metres. f: x along the shaft
    towards the suction, origin on the shaft at the discharge centreline. g: {R, W, thk, s_x, s_r, s_fl: (radius, thk),
    d_h, d_r, d_fl, side, tail, br}; z: the config's internals, in metres."""
    m = ("guess", "guess2", "guess2", "guess", "guess2") if guess else ("tube", "tube", "rod", "baffle", "plate2")
    from . import pumpbody as B
    W, t = g["W"] / 2, g["thk"]
    imp, steps = z["impeller"], sorted(z["shaft"], key=lambda s: s[0])
    at = lambda x: next((s[2] / 2 for s in steps if s[0] - 1e-6 <= x <= s[1] + 1e-6), steps[-1][2] / 2)
    x0, x1 = min(imp["x"]), max(imp["x"])
    ri, bore = g["s_r"] * 0.9, at(-W) + 0.002
    if z.get("seal") and min(z["seal"]["x"]) < -W + t and max(z["seal"]["x"]) > -W:
        bore = z["seal"]["D"] / 2                   # the seal sits in the back wall
    R, throat = B.size_volute(g, imp["D"] / 2 + t + 0.004)
    if imp["D"] / 2 >= g["R"] - t or x0 < -W + t or x1 > W - t:
        raise ValueError("internals: the impeller does not fit in the casing")
    if not at(x0) < imp["eye"] / 2 < imp["D"] / 2:
        raise ValueError("internals: the eye must be larger than the shaft and smaller than the impeller")
    c = min(W, (R - max(ri, bore)) * 0.6)
    outer = [(x, max(r, ri if x > 0 else bore)) for x, r in _rounded(-W, W, 0, R, c)]
    inner = [(x, max(r, ri if x > 0 else bore)) for x, r in _rounded(-W + t, W - t, 0, R - t, max(c - t, 0.002))]
    scroll, _ = B.volute(f, g, R, throat)
    cov, tc = B.cover(f, g, R, bore + 0.001)
    out = [part("casing", turn(f, outer + inner[::-1], "casing"), "outer")] + scroll + B.suction(f, g, ri) + cov
    if not z.get("pulley"):                         # a belt drive has its own bearings
        s0 = max(at(-g["tail"]), at(-W), bore) + 0.002
        out += B.bracket(f, g, R, tc, s0, z.get("bearings", ()))
    # rotor: shaft, hub, shrouds, blades bent back against the rotation
    pts = [(steps[0][0], 0.0)]
    for a, b, d in steps:
        pts += [(a, d / 2), (b, d / 2)]
    parts = [part("shaft", turn(f, pts + [(steps[-1][1], 0.0)], m[2]))]
    n, r1, r2 = int(imp.get("vanes", 6)), imp["eye"] / 2, imp["D"] / 2
    if not 2 <= n <= 12:
        raise ValueError("internals: 2 to 12 vanes")
    th = imp.get("thk", max(0.003, imp["D"] * 0.02))
    b0, b1 = x0 + th, x1 - (th if imp.get("closed") else 0)
    if b1 - b0 < 0.002:
        raise ValueError("internals: the impeller is thinner than its shrouds")
    rs = at(x0)
    parts.append(_ring(f, "impeller, back shroud and hub", x0, b0, rs, r2, m[0]))
    hub = min(r1 * 0.98, rs + max(0.004, rs * 0.4))
    parts.append(_ring(f, "impeller hub", b0, b1, rs, hub, m[0]))
    if imp.get("closed"):
        parts.append(_ring(f, "impeller, front shroud", b1, x1, r1, r2, m[0]))
    wrap = math.radians(imp.get("wrap", 110))
    for i in range(n):
        mid = []
        for j in range(13):
            r = r1 * ((r2 - 0.6 * th) / r1) ** (j / 12)
            v = 2 * math.pi * i / n + wrap * j / 12
            mid.append((r * math.cos(v), r * math.sin(v)))
        left, right = [], []
        for j, p in enumerate(mid):
            a, b = mid[max(j - 1, 0)], mid[min(j + 1, 12)]
            L = math.dist(a, b)
            nx, ny = -(b[1] - a[1]) / L * th / 2, (b[0] - a[0]) / L * th / 2
            left.append((p[0] + nx, p[1] + ny))
            right.append((p[0] - nx, p[1] - ny))
        q = right + left[::-1]
        parts.append(part(f"vane {i + 1} of {n}", plate(f, b0, b1 - b0, [], m[1], p=q)))
    said = [f"impeller {imp['D'] * 1000:.0f} mm with {n} vanes"]
    if z.get("seal"):
        s = z["seal"]
        parts.append(_ring(f, "shaft seal", min(s["x"]), max(s["x"]), at(sum(s["x"]) / 2), s["D"] / 2, m[3]))
        said.append("shaft seal")
    for i, b in enumerate(z.get("bearings", [])):
        a0, a1, ro = min(b["x"]), max(b["x"]), b["D"] / 2
        ra = at((a0 + a1) / 2)
        if ro <= ra + 0.004:
            raise ValueError("internals: a bearing is not larger than the shaft")
        h = ro - ra
        parts += [_ring(f, f"bearing {i + 1}, inner ring", a0, a1, ra, ra + 0.28 * h, m[4]),
                  _ring(f, f"bearing {i + 1}, outer ring", a0, a1, ro - 0.28 * h, ro, m[4]),
                  _ring(f, f"bearing {i + 1}, rolling elements", a0 + (a1 - a0) * 0.25, a1 - (a1 - a0) * 0.25,
                        ra + 0.28 * h + 2e-4, ro - 0.28 * h - 2e-4, m[3])]
    if z.get("bearings"):
        said.append(f"{len(z['bearings'])} bearings")
    if z.get("pulley"):
        p = z["pulley"]
        a0, a1 = min(p["x"]), max(p["x"])
        parts.append(_ring(f, "belt pulley", a0, a1, at((a0 + a1) / 2), p["D"] / 2, "rod"))
        parts[-1]["layer"] = "sheet"
    return out + parts, ", ".join(said) + f", shaft {steps[0][2] * 1000:.0f} mm at the coupling"


def usual_rotor(g):
    """Usual proportions of the rotor for a casing without a sectional drawing."""
    from .pumpbody import size_volute
    R, W, t = size_volute(g)[0], g["W"], g["thk"]
    d = max(0.018, min(0.1, 0.13 * R + 0.012))
    D, T = 1.55 * R, -g["tail"]
    b = min(0.3 * W, W - 2 * t - 0.01)
    room = -W / 2 - T
    z = {"impeller": {"D": D, "x": [-b / 2, b / 2], "eye": max(min(1.6 * g["s_r"], 0.6 * D), 1.5 * d), "vanes": 6, "closed": True},
         "shaft": [[T, b / 2 + 0.3 * d, d]],
         "seal": {"x": [-W / 2 - 0.12 * room - 0.02, -W / 2 + t], "D": min(1.7 * d, 1.6 * g["br"])}}
    if room > 6 * d:
        z["bearings"] = [{"x": [a, a + 0.5 * d], "D": min(2.1 * d, 1.7 * g["br"])}
                         for a in (-W / 2 - 0.4 * room, T + 0.12 * room)]
    return z


NOT_END_SUCTION = re.compile(r"dos|meter|diaphragm|gear|screw|lobe|progress|peristal|vacuum|submers|sump|vertical|"
                             r"multi.?stage|split|positive|recipro|plunger|piston", re.I)


def illustrate_pump(e, nozzles):
    """An end-suction pump without a sectional drawing: hollow casing and usual rotor, or None."""
    from . import pumpbody as B
    from .standards import FLANGE, od_m, size_in
    v = e.get("vendor")
    if v:                                           # outside from the GA drawing, inside usual
        if not v.get("pump"):
            return None
        g, a = v["pump"], v["pump"]["axis"]
        f = _Axis(a["o"], True)
        f.x, f.right = tuple(a["u"]), tuple(a["right"])
        keep = [p for p in v["parts"] if p["kind"] in ("steel", "motor")]
    else:
        if NOT_END_SUCTION.search(f"{e.get('name') or ''} {e.get('kind') or ''}"):
            return None
        mine = [n for n in nozzles if n["equipment"] == e["tag"]]
        side = lambda w, ids: next((n for n in mine if w in (n.get("service") or "").lower() or n["id"].upper() in ids), None)
        s, d = side("suction", ("S", "SUC", "SUCTION")), side("discharge", ("D", "DIS", "DISCHARGE"))
        if not s or not d or abs(s["dir"][2]) > 0.1 or d["dir"][2] < 0.9:
            return None
        u = [round(c) for c in s["dir"]]
        if abs(u[0]) + abs(u[1]) != 1:
            return None
        f = _Axis([d["E"], d["N"], s["EL"]], True)
        f.x, f.right = tuple(float(c) for c in u), (float(u[1]), -float(u[0]), 0.0)
        s_x = (s["E"] - d["E"]) * u[0] + (s["N"] - d["N"]) * u[1]
        off = (s["E"] - d["E"]) * f.right[0] + (s["N"] - d["N"]) * f.right[1]
        f.o = [round(o + off * r, 5) for o, r in zip(f.o, f.right)]                # on the shaft
        along = [(p[0] - f.o[0]) * u[0] + (p[1] - f.o[1]) * u[1] for p in e["footprint"]]
        across = [(p[0] - f.o[0]) * f.right[0] + (p[1] - f.o[1]) * f.right[1] for p in e["footprint"]]
        lo, hi, base, d_h = min(along), max(along), e.get("base_el") or 0.0, d["EL"] - s["EL"]
        up, wide = s["EL"] - base, min(max(across), -min(across))
        so, do = od_m(size_in(s.get("size"), 4)) / 2, od_m(size_in(d.get("size"), 3)) / 2
        R = min(d_h * 0.72, up - 0.12, wide * 0.9, 0.45)
        R = min(R, max(4.6 * so, 0.12))
        W = min(0.75 * R, 1.3 * (s_x - 0.05))
        if R < max(0.08, 1.5 * so) or W < 0.06 or W < 2.1 * do * 0.8 or -lo < 1.5 * W + 0.5:
            return None
        fl = lambda n, q: next(((v[q][0] / 2000, v[q][1] / 1000) for v in [FLANGE[150]]), None)
        g = {"R": R, "W": W, "thk": max(0.006, R * 0.05), "s_x": s_x, "s_r": so, "d_h": d_h, "d_r": do, "side": off,
             "s_fl": fl(s, size_in(s.get("size"), 4)), "d_fl": fl(d, size_in(d.get("size"), 3)),
             "tail": W / 2 + min(0.3 * (-lo - W / 2), 0.6), "br": min(0.12, 0.55 * R)}
        L = -lo - g["tail"]
        mr = min(wide * 0.75, 0.75 * up, 0.2 * L + 0.06, 0.35, 0.95 * R)
        m0 = -g["tail"] - 0.16 * L
        mL = min(0.74 * L, 3.3 * mr)
        b = {"lo": max(lo, m0 - mL - 0.1), "hi": hi, "w": min(wide, max(1.2 * mr, 0.8 * R) + 0.1), "z0": -up, "H": 0.1}
        scroll = B.Scroll(g, *B.size_volute(g))
        keep = B.baseplate(f, b) + B.pump_feet(f, g, b, scroll) + B.drive(f, m0 - mL, m0, mr, b, end=-g["tail"])
    try:
        parts, said = pump(f, g, usual_rotor(g), guess=True)
    except ValueError:
        return None
    for p in parts:
        p["illustrative"] = True
    return {"parts": keep + parts, "illustrative": True,
            "note": f"{ILLUSTRATIVE}. {said}" + (". The outside is from the vendor drawing" if v else ""),
            "axis": {"o": f.at(0), "u": list(f.x), "up": list(f.up), "right": list(f.right)}}


def plain_pump(e, nozzles):
    """Outside of a pump that is not an end-suction pump with a top discharge, in usual proportions."""
    from . import pumpbody as B
    xs, ys = [p[0] for p in e["footprint"]], [p[1] for p in e["footprint"]]
    lx, ly = max(xs) - min(xs), max(ys) - min(ys)
    along = lx >= ly
    base = e.get("base_el") or 0.0
    h = e["top_el"] - base
    mine = [n for n in nozzles if n["equipment"] == e["tag"]]
    up = max(0.25 * h, 0.2)
    f = _Axis([(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, base + 0.5 * h if h > 0.4 else base + up], along)
    k = 0 if along else 1
    x = sum((n["E"], n["N"])[k] for n in mine) / len(mine) - f.o[k] if mine else 0.25 * max(lx, ly)
    if x < 0:
        f.x, f.right, x = tuple(-c for c in f.x), tuple(-c for c in f.right), -x
    L, w = max(lx, ly) / 2, min(lx, ly) / 2
    half = 0.32 * L
    r = min(0.75 * w, 0.75 * (f.o[2] - base), 0.4)
    return {"parts": B.barrel(f, -L, L, w, f.o[2] - base, min(max(x, 0.25 * L), L - half), r, half)}
