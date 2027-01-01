"""Exchangers, drums and columns from the vendor's general-arrangement drawing.

Config, in the units of the drawing (``units: mm`` or ``in``)::

    vendor_equipment:
      E-101:                         # horizontal: exchanger, drum on saddles
        shape: horizontal
        units: in
        maker: ...                   # maker, model, drawing: text for the reports
        axis_el: 30                  # centreline above the underside of the saddles
        body:                        # cylinders along the axis, x from the drawing's datum
          - {x: [-10, 120], od: 20}
          - {x: [-2, 2], od: 26}                     # flanges, tube sheets, expansion joint
        heads: [{x: -10, od: 20, depth: 5}, {x: 120, od: 20, depth: 5}]
        saddles: [{x: 25, L: 6, W: 18}, {x: 95, L: 6, W: 18}]
        nozzles:
          T1: {size: '4"', rating: CL300, x: -6, angle: 180, reach: 17, right: 3, service: inlet}
        nozzle_ids: {N1: T1}         # P&ID / layout id: id on the drawing, where they differ
        reverse: false               # true: x runs against the layout's direction
        bundle_pull: {end: low, L: 100}      # optional space to pull or clean the tubes
      C-101:                         # vertical: column or drum on a skirt
        shape: vertical
        units: in
        datum_el: 90                 # datum (bottom tangent line) above the underside of the base ring
        body: [{x: [0, 600], od: 100}]               # x is the height above the datum
        heads: [{x: 0, od: 100, depth: 25}, {x: 600, od: 100, depth: 25}]
        skirt: {od: 99, ring_od: 110, ring_thk: 1.5}         # or legs: {n: 4, w: 6, radius: 48, angle: 45, top: 10}
        nozzles:
          N1: {size: '8"', rating: CL300, x: 580, angle: 90, reach: 60}
          N2: {size: '12"', rating: CL300, face: 635, up: true}
          N3: {size: '8"', rating: CL300, face: -40, up: false}

Nozzle on the shell: ``x`` along the axis, ``angle``, and ``reach`` from the axis to the flange face.
Angles, horizontal: 0 is up and 90 is to the right when looking along +x; ``right`` is the offset of
the nozzle's centreline from the axis in that view. Vertical: 0 is the layout's north, clockwise seen
from above. A nozzle on a head has ``face`` (position of the flange face along the axis) and ``up`` (vertical) or
``end`` (``low`` / ``high``, horizontal), with ``radius`` and ``angle`` when it is off the axis. ``flange: {od, thk}`` for
a flange that is not to the standard, or larger than its tables.
Walls and what is inside (tubes, baffles, tube sheets): internals.py.
"""
import math

from . import cad, internals
from . import standards as S
from .vendor import _check_space, _need, _reducers, _rtext

UNITS = {"mm": 0.001, "in": 0.0254}


def apply(pid, ri, equipment, issues, notes):
    """Put the drawings' equipment into the (already copied) P&ID model and layout."""
    eqs = {e["tag"]: e for e in ri["equipment"]}
    for tag, d in equipment.items():
        try:
            if tag not in eqs:
                raise ValueError("not in the layout")
            _place(eqs[tag], ri, d, issues, notes)
            _check_space(eqs[tag], ri["equipment"], issues)
            _reducers(pid, ri, tag, issues, notes)
        except (ValueError, TypeError) as e:
            raise ValueError(f"vendor_equipment {tag}: {e}") from None


def _dot(a, b):
    return sum(p * q for p, q in zip(a, b))


class _Frame:
    """Axis, 'up' and 'right' directions of the drawing in plant coordinates, metres."""

    def __init__(self, e, d, k, mid):
        rot = float(e.get("rot") or 0.0)
        a = math.radians(rot)
        z0 = e.get("base_el", 0.0) if not d.get("foundation") else e.get("base_el", 0.0) + d["foundation"] * k
        cx, cy = e["pos"]
        self.z0 = z0
        self.vertical = _need(d, "shape") == "vertical"
        if self.vertical:
            self.x = (0.0, 0.0, 1.0)
            self.up = (-math.sin(a), math.cos(a), 0.0)                      # angle 0: north
            self.right = (math.cos(a), math.sin(a), 0.0)                    # 90, clockwise from above
            self.o = (cx, cy, z0 + _need(d, "datum_el") * k)
        elif d["shape"] == "horizontal":
            if abs(rot / 90 - round(rot / 90)) > 1e-6:
                raise ValueError("horizontal equipment must lie along E or N in the layout")
            s = -1.0 if d.get("reverse") else 1.0
            self.x = (s * round(math.cos(a)), s * round(math.sin(a)), 0.0)
            self.up = (0.0, 0.0, 1.0)
            self.right = (self.x[1], -self.x[0], 0.0)                       # looking along +x
            self.o = (cx - self.x[0] * mid, cy - self.x[1] * mid, z0 + _need(d, "axis_el") * k)
        else:
            raise ValueError(f"shape '{d['shape']}': use horizontal or vertical")

    def at(self, x, up=0.0, right=0.0):
        return [round(o + a * x + u * up + r * right, 4)
                for o, a, u, r in zip(self.o, self.x, self.up, self.right)]

    def radial(self, angle):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        return [round(u * c + r * s, 6) + 0.0 for u, r in zip(self.up, self.right)]


def _place(e, ri, d, issues, notes):
    unit = d.get("units", "mm")
    if unit not in UNITS:
        raise ValueError(f"units '{unit}': use mm or in")
    k = UNITS[unit]
    body = [(min(b["x"]) * k, max(b["x"]) * k, b["od"] * k) for b in _need(d, "body")]
    heads = [(h["x"] * k, h["od"] * k, h["depth"] * k) for h in d.get("heads", [])]
    lo, hi = min(b[0] for b in body), max(b[1] for b in body)
    mid = (lo + hi) / 2
    ends = [x + (depth if x > mid else -depth) for x, _, depth in heads]
    x0, x1 = min([lo] + ends), max([hi] + ends)
    f = _Frame(e, d, k, (x0 + x1) / 2)
    parts = []

    def cyl(name, a, b, r, kind="vessel", r2=None):
        parts.append({"name": name, "kind": kind, "shape": "cone" if r2 is not None else "cyl",
                      "a": a, "b": b, "r": round(r, 4), **({"r2": round(r2, 4)} if r2 is not None else {})})

    def box(name, a, b, kind="steel"):
        parts.append({"name": name, "kind": kind, "shape": "box", "c": [(p + q) / 2 for p, q in zip(a, b)],
                      "size": [round(abs(q - p), 4) for p, q in zip(a, b)]})
    main = max(body, key=lambda b: b[1] - b[0])
    for (b0, b1, od), given in zip(body, d["body"]):
        name = given.get("name") or ("shell" if (b0, b1, od) == main else "flange / ring")
        hollow = internals.body(f, given, k, name)
        if hollow:
            parts.append(hollow)
        else:
            cyl(name, f.at(b0), f.at(b1), od / 2)
    for (x, od, depth), given in zip(heads, d.get("heads", [])):
        s = 1 if x > mid else -1
        if given.get("thk"):
            parts.append(internals.head(f, x, od, depth, given["thk"] * k, s))
            continue
        # ellipse in five frustums
        t = [math.sin(math.pi / 2 * i / 5) for i in range(6)]
        r = [od / 2 * math.sqrt(max(0.0, 1 - v * v)) for v in t]
        for i in range(5):
            cyl("head", f.at(x + s * depth * t[i]), f.at(x + s * depth * t[i + 1]), r[i], r2=max(r[i + 1], 0.002))
    _nozzles(e, ri, d, k, f, body, cyl, parts)

    inside = ""
    if d.get("internals"):
        if not any(p.get("layer") == "outer" for p in parts):
            raise ValueError("internals need a hollow body: give the wall as thk or id")
        try:
            more, inside = internals.bundle(d["internals"], k, f)
        except KeyError as x:
            raise ValueError(f"internals: {x} missing") from None
        parts += more
        inside += f" ({d['internals'].get('source') or d.get('drawing') or 'vendor drawing'})"

    if d.get("cad"):                                # the maker's model itself: only its nozzles come from above
        parts, bodies = cad.parts(d["cad"], f.at(0), f.x, f.up)
        ri.setdefault("bodies", {}).update(bodies)
        inside = f"from the CAD model ({d.get('drawing') or 'supplied'})" if any(p["layer"] == "inner" for p in parts) else ""

    # ---------------------------------------------------------------- supports, footprint
    if f.vertical:
        sk = d.get("skirt")
        wide = max(b[2] for b in body)
        if sk:
            ring = sk.get("ring_od", sk["od"]) * k
            tr = sk.get("ring_thk", 0) * k
            cyl("skirt", [*f.o[:2], round(f.z0 + tr, 4)], f.at(lo), sk["od"] * k / 2, "steel")
            if tr:
                cyl("base ring", [*f.o[:2], round(f.z0, 4)], [*f.o[:2], round(f.z0 + tr, 4)], ring / 2, "steel")
            wide = max(wide, ring)
        lg = d.get("legs")
        if lg:
            n, w, r = _need(lg, "n"), _need(lg, "w") * k, _need(lg, "radius") * k
            for i in range(n):
                q = f.radial(lg.get("angle", 45) + 360 * i / n)
                c = [f.o[0] + q[0] * r, f.o[1] + q[1] * r]
                box("leg", [c[0] - w / 2, c[1] - w / 2, f.z0], [c[0] + w / 2, c[1] + w / 2, f.o[2] + _need(lg, "top") * k])
            wide = max(wide, 2 * r + w)
        rect = [[round(f.o[0] + wide / 2 * math.cos(math.radians(t)), 3),
                 round(f.o[1] + wide / 2 * math.sin(math.radians(t)), 3)] for t in range(0, 360, 15)]
        top = f.o[2] + x1
    else:
        axis = -(f.z0 - f.o[2])
        for s in d.get("saddles", []):
            box("saddle", f.at(s["x"] * k - s["L"] * k / 2, -axis, -s["W"] * k / 2),
                f.at(s["x"] * k + s["L"] * k / 2, -main[2] * 0.35, s["W"] * k / 2))
        w = max(b[2] for b in body)
        rect = [f.at(x, 0, r)[:2] for x, r in ((x0, -w / 2), (x1, -w / 2), (x1, w / 2), (x0, w / 2))]
        top = f.o[2] + w / 2
        pull = d.get("bundle_pull")
        if pull:
            L = pull["L"] * k
            a, b = (x0 - L, x0) if pull.get("end", "low") == "low" else (x1, x1 + L)
            e["keep_clear"] = [[f.at(x, 0, r)[:2] for x, r in ((a, -w / 2), (b, -w / 2), (b, w / 2), (a, w / 2))]]
    if d.get("cad"):                                # its own feet, saddles and skirt too
        parts = [p for p in parts if p.get("shapes") and p["shapes"][0]["k"] == "mesh"]
    e.update({"footprint": rect, "top_el": round(top, 3), "vendor": {
        "maker": d.get("maker", ""), "model": d.get("model", ""), "drawing": d.get("drawing", ""), "parts": parts,
        **({"inside": inside, "axis": {"o": f.at(0), "u": list(f.x), "up": list(f.up), "right": list(f.right)}}
           if inside else {})}})
    if e.get("access"):
        c = e.get("clearance", 1.0)
        xs, ys = [p[0] for p in rect], [p[1] for p in rect]
        e["access"] = [[max(xs) + c, min(ys) - c], [max(xs) + c, max(ys) + c],
                       [min(xs) - c, max(ys) + c], [min(xs) - c, min(ys) - c]]
    name = " ".join(str(d[n]) for n in ("maker", "model") if d.get(n)) or "vendor data"
    notes.append(f"{e['tag']}: dimensions from the vendor drawing ({name}, {d.get('drawing', 'no number given')}): "
                 f"{len(d['nozzles'])} nozzles, {(x1 - x0):.3f} m over the heads")


def _nozzles(e, ri, d, k, f, body, cyl, parts):
    ids = {v: n for n, v in (d.get("nozzle_ids") or {}).items()}
    drawn = _need(d, "nozzles")
    for v in ids:
        if v not in drawn:
            raise ValueError(f"nozzle_ids: '{v}' is not a nozzle of the drawing")
    old = {n["id"]: n for n in ri["nozzles"] if n["equipment"] == e["tag"]}
    missing = [i for i in old if i not in {ids.get(v, v) for v in drawn}]
    if missing:
        raise ValueError(f"layout nozzle(s) {', '.join(missing)} not on the drawing: add them to nozzle_ids")
    for mark, z in drawn.items():
        size = S.size_in(_need(z, "size"))
        if size not in S.DN:
            raise ValueError(f"{mark}: size '{z['size']}' not understood")
        rating = S.parse_rating(_need(z, "rating"))
        fl = S.lookup(S.FLANGE[rating], size, "flange")
        if z.get("flange"):                          # its own flange: beyond the standard's sizes, or not to it
            fl = (_need(z, "flange", "od") * k * 1000, _need(z, "flange", "thk") * k * 1000)
        if "face" in z:                              # on a head
            if "up" not in z and "end" not in z:
                raise ValueError(f"{mark}: 'up' or 'end' missing")
            s = 1 if z.get("up", z.get("end") == "high") else -1
            rad = f.radial(z.get("angle", 0))
            r = z.get("radius", 0) * k
            p = [round(c + q * r, 4) for c, q in zip(f.at(z["face"] * k), rad)]
            u = [round(s * c, 6) + 0.0 for c in f.x]
            edge = max(b[1] for b in body) if s > 0 else min(b[0] for b in body)
            back = abs(z["face"] * k - edge)
        else:
            u = f.radial(_need(z, "angle"))
            x, reach = _need(z, "x") * k, _need(z, "reach") * k
            here = [od for b0, b1, od in body if b0 - 1e-6 <= x <= b1 + 1e-6]
            if not here:
                raise ValueError(f"{mark}: x = {z['x']} is beyond the shell")
            if reach <= min(here) / 2 + fl[1] / 1000:
                raise ValueError(f"{mark}: the flange face is inside the shell: reach is measured from the axis")
            if z.get("right") and abs(_dot(u, f.right)) > 1e-6:
                raise ValueError(f"{mark}: 'right' is for nozzles that point up or down")
            p = [round(c + v * reach, 4) for c, v in zip(f.at(x, 0, z.get("right", 0) * k), u)]
            back = reach - min(here) / 2 * 0.8
            wall = next((b for b in d["body"] if b.get("thk") and min(b["x"]) * k <= x <= max(b["x"]) * k), None)
            if wall:                                 # hollow: the neck ends at the inside of the wall
                back = reach - math.sqrt((wall["od"] / 2 - wall["thk"]) ** 2 - z.get("right", 0) ** 2) * k
        nid = ids.get(mark, mark)
        n = old.get(nid)
        if n is None:
            n = {"equipment": e["tag"], "id": nid, "service": z.get("service", "")}
            ri["nozzles"].append(n)
        n.update({"E": p[0], "N": p[1], "EL": p[2], "dir": u, "size": f"DN{S.dn(size)}", "nps": size,
                  "rating": _rtext(rating), "vendor": True, **({"mark": mark} if mark != nid else {})})
        q = [round(c - v * fl[1] / 1000, 4) for c, v in zip(p, u)]
        cyl(mark + " flange", q, p, fl[0] / 2000)
        cyl(mark + " neck", [round(c - v * back, 4) for c, v in zip(p, u)], q, S.OD[size] / 2000)
        if "face" not in z and wall:                 # the opening in the wall, a dark mark on the page only
            ri_, off, r = wall["od"] / 2 * k - wall["thk"] * k, abs(z.get("right", 0)) * k, S.OD[size] / 2000 * 0.85
            low = math.sqrt(max(ri_ ** 2 - (off + r) ** 2, (0.8 * ri_) ** 2))
            c0 = [c - v * reach for c, v in zip(p, u)]
            cyl(mark + " opening", [round(c + v * low, 4) for c, v in zip(c0, u)],
                [round(c + v * wall["od"] / 2 * k, 4) for c, v in zip(c0, u)], r)
            parts[-1]["layer"] = "mark"
