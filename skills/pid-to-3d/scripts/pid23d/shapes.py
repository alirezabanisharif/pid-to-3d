"""What flanges, bolts and valves look like: one description for the 3D page and the STEP file.

shapes(component) gives simple solids in plant coordinates, metres:

    lathe  o, u, p        solid of revolution about the axis o + u; p = [(distance along u, radius), ...]
    disc   a, b, r, h     round plate from a to b with holes h = {n, d, bc, ref}; the first hole is half a pitch
                          from the direction ref, so that the holes straddle the centrelines
    bolts  a, b, h, d, s  stud bolts of length s with two nuts through the flanges between a and b
    ring   c, u, R, r     round bar bent to a circle (rim of a handwheel)
    box    c, s, x, z     box, size s along x, z cross x and z
    turn   o, u, p, ref   solid of revolution of the closed section p = [(distance along u, radius), ...], off the axis
    plate  o, x, y, t, h  plate of thickness t along x cross y; outline R (circle) or p (polygon), h = [(x, y, radius)]
    tubes  o, u, x, y, at tubes along u from x0 to x1 at the points at = [(x, y), ...]; r and ri outside and inside

Each has a material m: pipe, flange, bolt, valve, wheel, actuator or plate; inside equipment vessel, tube, plate2,
baffle, rod or guess (illustrative).

Bolt circles, holes, bolts and raised faces are those of the flange standard. The bodies of the valves show the type;
only the face to face length, and height and handwheel where the configuration gives them (valve_sizes), are dimensions.
"""
import math

from . import standards as S

RF_STEP = 0.002                     # height of the raised face as drawn
SMALL = 800                         # class of socket-weld and threaded valves (API 602)
LEVER = ("ball", "plug", "butterfly")
VALVE_TYPES = ("gate", "globe", "check", "ball", "plug", "butterfly", "control", "psv")
THIN = ("fe", "flowelement", "ro", "blind")         # plates clamped between two flanges


def _add(a, *terms):
    return [a[i] + sum(v[i] * s for v, s in terms) for i in range(3)]


def _unit(a, b):
    d = [b[i] - a[i] for i in range(3)]
    n = math.sqrt(sum(x * x for x in d))
    return ([x / n for x in d], n) if n > 1e-9 else ([0.0, 0.0, 1.0], 0.0)


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def reference(u):
    """Direction the bolt holes straddle: up, on a vertical pipe north. The same for both flanges of a joint."""
    t = [0.0, 1.0, 0.0] if abs(u[2]) > 0.9 else [0.0, 0.0, 1.0]
    k = sum(x * y for x, y in zip(t, u))
    v = [x - k * y for x, y in zip(t, u)]
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v]


def stem_axis(u):
    """Side the stem of a valve points to unless the component says so (stem): up, on a vertical pipe east."""
    if abs(u[2]) < 0.5:
        return reference(u)
    return [1.0, 0.0, 0.0] if abs(u[0]) < 0.5 else [0.0, 1.0, 0.0]


def valve_sizes(given):
    """Height and handwheel of the valves from a catalogue: {(type, rating, size): {H, W}}, metres. Config:

        valve_sizes:
          units: mm                       # or in
          gate:
            CL150: {4: {H: 600, W: 250}, 6: {H: 800, W: 350}}

    H is from the pipe's centreline to the highest point (gate: the stem of the open valve), W the diameter of the
    handwheel (control valve: of the diaphragm casing). A ball, plug or butterfly valve with a lever takes R, from the
    stem to the end of the lever, instead of W; `pieces: 3` draws the bolted three-piece body of a ball valve. The class CL800 is for socket-weld and threaded valves; there L,
    the length of the valve, can be given too. Types: gate, globe, check, ball, plug, butterfly, control, psv."""
    out = {}
    k = {"mm": 0.001, "in": 0.0254}.get(given.get("units", "mm"))
    if k is None:
        raise ValueError(f"valve_sizes: units '{given['units']}' not understood (mm or in)")
    for vt, ratings in given.items():
        if vt == "units":
            continue
        if vt not in VALVE_TYPES:
            raise ValueError(f"valve_sizes: '{vt}' is not a valve type ({', '.join(VALVE_TYPES)})")
        for rating, sizes in ratings.items():
            for size, d in sizes.items():
                name = f"valve_sizes {vt} {rating} {size}"
                s = S.size_in(size)
                if s is None and str(size).replace(".", "", 1).isdigit():       # the keys of a JSON file are text
                    s = float(size)
                if s not in S.DN:
                    raise ValueError(f"{name}: size not understood")
                try:
                    if "H" not in d:
                        raise ValueError("H missing")
                    v = {q: d[q] * k for q in ("H", "W", "L", "R") if q in d}
                    if "R" in v and vt not in LEVER:
                        raise ValueError("R is the length of a lever: ball, plug and butterfly valves only")
                    small = str(rating).upper().replace(" ", "") in ("800", "CL800")
                    if "L" in v and not small:
                        raise ValueError("the length of a flanged valve is that of the standard: L is for CL800 only")
                    low = S.od_m(s) / 2 + (s * 0.0254 if vt == "gate" else 0)
                    if v["H"] <= low or min(v.values()) <= 0:
                        raise ValueError(f"H is from the centreline and must be above {low / k:.4g}")
                except (ValueError, TypeError) as e:
                    raise ValueError(f"{name}: {e}") from None
                if d.get("pieces"):
                    v["pieces"] = d["pieces"]
                out[(vt, SMALL if small else S.parse_rating(rating), s)] = v
    return out


def valve_size(vtype, size, od, given=None, small=False):
    """Heights above the centreline and width across the operator, m: {wheel, top, W}, with a lever its length R too.
    Assumed unless given."""
    given = given or {}
    if vtype in LEVER and not small and ("R" in given or size < 8 and "W" not in given):
        ball = vtype != "butterfly"                 # usual proportions of lever-operated valves up to 6"
        top = given.get("H") or (0.045 + 1.1 * od if ball else 0.1 + 0.8 * od)
        return {"wheel": top - 0.01, "top": top, "W": 0.03 + 0.1 * od,
                "R": given.get("R") or (0.045 + 3 * od if ball else 0.1 + 1.2 * od)}
    if small and given:
        return {"wheel": given["H"] - 0.012, "top": given["H"], "W": given.get("W", 0.06 + od)}
    if small:
        h = 0.08 + od
        return {"wheel": h, "top": h + 0.01, "W": 0.06 + od}
    rise = size * 0.0254 if vtype == "gate" else 0.03         # an open gate valve shows its stem
    wheel, W = 0.25 + 2.4 * od, 0.16 + 1.1 * od
    if vtype == "check":
        wheel = 1.6 * od + 0.03
        rise = 0.0
    if given:
        wheel, W = given["H"] - rise, given.get("W", W)
    return {"wheel": wheel, "top": wheel + rise, "W": W}


def sized(comps, sizes):
    """Give the valves the catalogue dimensions of their type, class and size (vdim)."""
    for c in comps:
        vt = c.get("kind") if c["type"] == "MISC" else c.get("vtype") if c["type"] == "VALVE" else None
        d = sizes.get((vt, SMALL if c.get("small") else c.get("rating") or S.rating_of(c.get("cls")), c["size"]))
        if d and not c.get("vendor"):
            c["vdim"] = d


def flange_disc(face, u, dr, thk=None):
    """Drilled flange: gasket face at `face`, u points into the flange."""
    t = thk or dr["thk"]
    return [{"k": "lathe", "o": face, "u": u, "p": [(0, dr["rf"] / 2), (RF_STEP, dr["rf"] / 2)], "m": "flange"},
            {"k": "disc", "a": _add(face, (u, RF_STEP)), "b": _add(face, (u, t)), "r": dr["od"] / 2,
             "h": {"n": dr["n"], "d": dr["hole"], "bc": dr["bc"], "ref": reference(u)}, "m": "flange"}]


def bolts(a, b, u, dr, stud):
    return {"k": "bolts", "a": a, "b": b, "d": dr["d"], "s": stud, "m": "bolt",
            "h": {"n": dr["n"], "d": dr["hole"], "bc": dr["bc"], "ref": reference(u)}}


class _Valve:
    """Collects the solids of one valve in its own frame: u along the pipe, n to the stem, w across."""

    def __init__(self, c, a, b, u=None):
        self.u, self.L = _unit(a, b)
        self.a, self.b = a, b
        self.u = u or self.u
        self.c = [(p + q) / 2 for p, q in zip(a, b)]
        self.n = list(c.get("stem") or stem_axis(self.u))
        self.w = _cross(self.u, self.n)
        self.r = c["od"] / 2
        self.out = []

    def at(self, n=0.0, u=0.0, w=0.0):
        return _add(self.c, (self.n, n), (self.u, u), (self.w, w))

    def lathe(self, p, axis=None, o=None, m="valve"):
        self.out.append({"k": "lathe", "o": o or self.c, "u": axis or self.n, "p": p, "m": m})

    def bar(self, a, b, r, m="valve"):
        u, L = _unit(a, b)
        self.lathe([(0, r), (L, r)], u, a, m)

    def box(self, c, s, m="valve", x=None, z=None):
        self.out.append({"k": "box", "c": c, "s": s, "x": x or self.u, "z": z or self.n, "m": m})

    def along(self, p, t):
        """Body along the pipe between the end flanges (t thick): p = [(share of the half length, radius / pipe)]."""
        half = self.L / 2 - t
        left = [(-half * (1 - s), k * self.r) for s, k in p]
        self.lathe(left + [(-h, r) for h, r in reversed(left) if h < -1e-9], self.u)

    def wheel(self, h, W, axis=None, o=None):
        ax, c = axis or self.n, o or self.at(h)
        t = 0.006 + W * 0.025
        R = W / 2 - t
        x = self.u
        y = _cross(ax, x)
        self.out.append({"k": "ring", "c": c, "u": ax, "R": R, "r": t, "m": "wheel"})
        self.lathe([(-t * 1.5, W * 0.09), (t * 1.5, W * 0.09)], ax, c, "wheel")
        for i in range(2):
            d = x if i else y
            self.bar(_add(c, (d, -R)), _add(c, (d, R)), t * 0.6, "wheel")

    def joint(self, h, r, t):
        """Bolted bonnet or cover joint at height h."""
        self.lathe([(h - t, r), (h - t * 0.06, r), (h - t * 0.06, r * 0.8), (h + t * 0.06, r * 0.8), (h + t * 0.06, r),
                    (h + t, r)])
        self.out.append({"k": "bolts", "a": self.at(h - t), "b": self.at(h + t), "d": max(0.008, t * 0.55),
                         "s": 2 * t + max(0.008, t * 0.55) * 2.4, "m": "bolt", "lite": True,
                         "h": {"n": 8, "d": 0, "bc": r * 1.75, "ref": self.u}})

    def yoke(self, h0, h1, spread, r):
        for s in (-1, 1):
            self.bar(self.at(h0, w=s * spread), self.at(h1, w=s * spread * 0.45), r)
        self.lathe([(h1 - r * 1.5, spread * 0.6), (h1 + r, spread * 0.6)])

    def lever(self, h, L, low=None):
        """Lever whose top is at height h and that ends L from the stem; from a stem that ends at height low it is cranked."""
        t, w = 0.008, 0.02 + self.r * 0.25
        if low is None or h - low < 0.02:
            self.bar(self.at(0), self.at(h), self.r * 0.3 + 0.004)
            self.box(self.at(h - t / 2, u=L * 0.45), [L * 1.1, w, t], "wheel")
            return
        a, d = low + t / 2, w * 0.5 + 0.004                   # flat over the stem, sloping, flat to the end
        rise, e = h - t - low, w * 0.5 + 0.004 + min(0.7 * (h - low), L * 0.3)
        self.bar(self.at(0), self.at(low + t + 0.008), self.r * 0.12 + 0.005)
        self.box(self.at(a), [2 * d, w, t], "wheel")
        s = [e - d, rise]
        q = math.hypot(*s)
        x, z = _add([0, 0, 0], (self.u, s[0] / q), (self.n, s[1] / q)), _add([0, 0, 0], (self.n, s[0] / q), (self.u, -s[1] / q))
        self.box(self.at(low + t / 2 + rise / 2, u=(d + e) / 2), [q + t * 0.8, w, t], "wheel", x, z)
        self.box(self.at(h - t / 2, u=(e + L) / 2), [L - e, w, t], "wheel")


def _valve(c, dr):
    a, b = c["ep1"], c["ep2"]
    vt = {"needle": "globe"}.get(c.get("vtype") or "gate", c.get("vtype") or "gate")
    if c["type"] == "MISC":
        vt = c.get("kind")
    v = _Valve(c, a, b)
    r = v.r
    z = valve_size(vt, c["size"], c["od"], c.get("vdim"), c.get("small"))
    hw, top, W = z["wheel"], z["top"], z["W"]
    if c.get("small"):                              # socket weld or threaded: forged body, no flanges
        v.lathe([(-v.L / 2, r * 1.7), (-v.L * 0.28, r * 1.7), (-v.L * 0.28, r * 1.45), (v.L * 0.28, r * 1.45),
                 (v.L * 0.28, r * 1.7), (v.L / 2, r * 1.7)], v.u)
        if vt == "ball":
            v.lathe([(0, r * 1.3), (r * 2.2, r * 1.3)])
            v.lever(r * 2.2 + 0.015, 0.09 + 2 * r)
        else:
            v.lathe([(0, r * 1.5), (hw * 0.45, r * 1.5), (hw * 0.5, r * 0.8), (hw * 0.75, r * 0.7)])
            v.bar(v.at(hw * 0.7), v.at(top), 0.004 + r * 0.1)
            v.wheel(hw, W)
        return v.out
    if vt == "psv":
        return _relief(c, dr)
    if vt == "butterfly":
        R = (dr["bc"] - dr["hole"]) / 2 - 0.002
        v.lathe([(-v.L / 2, R), (v.L / 2, R)], v.u)
        neck = dr["od"] / 2 + 0.05
        v.bar(v.at(R * 0.9), v.at(neck), r * 0.25 + 0.01)
        if "R" not in z:
            _gear(v, neck, W)
        else:
            neck = max(min(neck, top - 0.03), dr["od"] / 2 + 0.01)
            v.lathe([(neck, r * 0.7), (neck + 0.01, r * 0.7)])
            v.lever(max(top, neck + 0.02), z["R"], neck + 0.01)
        return v.out
    t = min(dr["thk"], v.L * 0.3)
    v.out += flange_disc(a, v.u, dr, t) + flange_disc(b, [-x for x in v.u], dr, t)
    fr = dr["od"] / 2
    if vt == "gate":                                # straight body, flat wedge housing, tall bonnet, rising stem
        v.along([(0, 1.35), (0.3, 1.12), (1, 1.12)], t)
        hb = max(hw * 0.36, r * 1.7)
        tb = 0.006 + r * 0.16
        flat = v.L * 0.47 < r * 1.75                # large sizes: short for their bore, so a flat housing and a long bonnet joint
        if flat:
            s = v.L - 2 * t
            v.box(v.at((hb - tb - r * 1.3) / 2), [s * 0.62, r * 2.5, hb - tb + r * 1.3])
            v.box(v.at(hb - tb * 0.53), [v.L * 0.94, r * 3.3, tb * 0.94])
            v.box(v.at(hb + tb * 0.53), [v.L * 0.94, r * 3.3, tb * 0.94])
            v.box(v.at(hb), [v.L * 0.75, r * 2.6, tb * 0.3])
        else:
            v.lathe([(-r * 1.55, r * 0.8), (-r * 1.3, r * 1.25), (hb - tb, r * 1.25)])
            v.joint(hb, r * 1.75 + 0.008, tb)
        hy = hb + (hw - hb) * 0.35
        k = min(1.0, v.L * 0.4 / (r * 1.15))
        v.lathe([(hb + tb, r * 1.15 * k), (hy, r * 0.5), (hy, r * 0.75), (hy + tb, r * 0.75)])
        v.yoke(hb + tb, hw - 0.03, r * 1.15, 0.004 + r * 0.14)
        v.bar(v.at(hy), v.at(top), 0.004 + r * 0.11)
        v.wheel(hw, W)
    elif vt == "globe":                             # round, bulging body, short yoke, stem that hardly rises
        k = max(1.5, min(1.95, fr * 0.93 / r))
        v.along([(0, 1.3), (0.12, 1.2), (0.3, k * 0.72), (0.5, k * 0.9), (0.75, k * 0.98), (1, k)], t)
        hb = max(hw * 0.42, r * (k + 0.25))
        tb = 0.006 + r * 0.16
        v.lathe([(-r * (k + 0.25), r * 0.8), (-r * k * 0.8, r * 1.2), (hb - tb, r * 1.2)])
        v.joint(hb, r * 1.65 + 0.008, tb)
        hy = hb + (hw - hb) * 0.4
        v.lathe([(hb + tb, r * 1.0), (hy, r * 0.6), (hy, r * 0.8), (hy + tb, r * 0.8)])
        v.yoke(hb + tb, hw - 0.02, r * 0.95, 0.004 + r * 0.14)
        v.bar(v.at(hy), v.at(top), 0.004 + r * 0.13)
        v.wheel(hw, W)
    elif vt == "check":                             # bolted cover, hinge pin, no operator; arrow with the flow
        v.along([(0, 1.35), (0.25, 1.2), (0.5, 1.5), (1, 1.55)], t)
        tb = 0.006 + r * 0.16
        hc = max(top - tb, r * 1.75)
        v.lathe([(0, r * 1.45), (hc - tb, r * 1.45)])
        v.joint(hc, r * 1.95 + 0.006, tb)
        v.bar(v.at(r * 1.25, w=-r * 1.75, u=-r * 0.6), v.at(r * 1.25, w=r * 1.75, u=-r * 0.6), r * 0.22 + 0.004)
        if c.get("with_flow") is not None:
            s = 1 if c["with_flow"] else -1
            for side in (-1, 1):
                p, q = v.at(w=side * r * 1.6, u=-s * r * 0.9), v.at(w=side * r * 1.6, u=s * r * 0.3)
                v.bar(p, q, r * 0.12, "plate")
                v.lathe([(0, r * 0.34), (r * 0.7, 0.0005)], [x * s for x in v.u], q, "plate")
    elif vt in ("ball", "plug"):
        if vt == "ball" and (c.get("vdim") or {}).get("pieces") == 3:    # middle piece between two bolted ends
            b, w = min(r * 1.3, (v.L / 2 - t) * 0.62), r * 0.24
            v.along([(0, 1.1), (1, 1.1)], t)
            v.lathe([(-b, r * 1.62), (b, r * 1.62)], v.u)
            for s in (-1, 1):
                v.lathe([(s * b - w / 2, r * 1.95), (s * b + w / 2, r * 1.95)], v.u)
            for i in range(4):
                q = (r * 1.72 * math.cos(math.pi / 4 + i * math.pi / 2), r * 1.72 * math.sin(math.pi / 4 + i * math.pi / 2))
                v.bar(v.at(q[0], -b - w, q[1]), v.at(q[0], b + w, q[1]), 0.004 + r * 0.09, "bolt")
        elif vt == "ball":                          # two-piece body
            v.along([(0, 1.3), (0.2, 1.3), (0.4, 1.7), (1, 1.75)], t)
            v.lathe([(r * 0.5, r * 2.0), (r * 0.9, r * 2.0)], v.u)
        else:                                       # tapered plug standing across the pipe
            v.along([(0, 1.3), (0.4, 1.2), (1, 1.2)], t)
            v.lathe([(-r * 1.7, r * 1.2), (r * 1.7, r * 1.5), (r * 1.7, r * 1.75), (r * 1.95, r * 1.75)])
        if c.get("actuated"):                       # piston actuator across the stem
            h = r * 2 + 0.05
            v.bar(v.at(r * 1.6), v.at(h + 0.02), r * 0.3 + 0.01)
            v.box(v.at(h), [r * 1.6, r * 1.6, 0.02])
            R, L2 = r * 0.9 + 0.04, r * 3.2 + 0.14
            o = v.at(h + 0.01 + R, u=-L2)
            v.lathe([(0, R * 1.12), (0.02, R * 1.12), (0.02, R), (2 * L2 - 0.02, R), (2 * L2 - 0.02, R * 1.12),
                     (2 * L2, R * 1.12)], v.u, o, "actuator")
            v.box(v.at(h + 0.05 + 2 * R), [0.1, 0.08, 0.08], "plate")
        elif "R" not in z:
            _gear(v, max(r * 2.1, top - 0.05 - r * 0.7) if c.get("vdim") else r * 2.1, W)
        else:
            low = min(r * 1.95, top - 0.03)
            v.lathe([(r * 1.6, r * 0.6), (max(low, r * 1.65), r * 0.6)])
            v.lever(max(top, r * 1.65 + 0.02), z["R"], max(low, r * 1.65))
    elif vt == "control":                           # globe body, open yoke, diaphragm casing
        d = c.get("vendor") or {"below": 1.9 * r, "match": 2.6 * r + 0.03, "D": W + 0.12 if c.get("vdim") is None else W,
                                "H": (0.45 + 1.4 * c["od"]) if c.get("vdim") is None else top - 2.6 * r - 0.03}
        k = max(1.4, min(1.9, fr * 0.9 / r))
        v.along([(0, 1.3), (0.15, 1.2), (0.4, k * 0.85), (0.7, k * 0.97), (1, k)], t)
        mt, tb = d["match"], 0.005 + r * 0.14
        v.lathe([(-d["below"], r * 0.7), (-d["below"] * 0.75, r * 1.15), (mt * 0.72 - tb, r * 1.25)])
        v.joint(mt * 0.72, r * 1.7 + 0.006, tb)
        v.lathe([(mt * 0.72 + tb, r * 0.9), (mt, r * 0.55)])
        D, H = d["D"], d["H"]
        cs = min(D * 0.45, H * 0.4)
        cb, e = mt + H - cs, mt + H
        y1 = mt + (cb - mt) * 0.62
        for s in (-1, 1):                           # cast yoke: two legs and the spring barrel
            v.bar(v.at(mt, w=s * D * 0.09), v.at(y1, w=s * D * 0.16), D * 0.035, "actuator")
        v.lathe([(mt - 0.004, D * 0.13), (mt + D * 0.04, D * 0.13)], m="actuator")
        v.bar(v.at(mt), v.at(y1), 0.004 + r * 0.12)
        v.lathe([(y1 - D * 0.03, D * 0.2), (cb, D * 0.17)], m="actuator")
        v.lathe([(cb, D * 0.2), (cb + cs * 0.3, D * 0.44), (cb + cs * 0.38, D * 0.44), (cb + cs * 0.38, D / 2),
                 (cb + cs * 0.52, D / 2), (cb + cs * 0.52, D * 0.44), (cb + cs * 0.6, D * 0.44), (cb + cs * 0.92, D * 0.2),
                 (e, D * 0.08)], m="actuator")
        v.box(v.at((mt + y1) / 2 + D * 0.05, u=D * 0.13), [D * 0.2, D * 0.3, D * 0.3], "plate")
    else:
        v.along([(0, 1.3), (0.3, 1.5), (1, 1.5)], t)
    return v.out


def _gear(v, h, W):
    """Gear box with a handwheel at the side."""
    g = 0.05 + v.r * 0.7
    v.box(v.at(h + g / 2), [g * 1.6, g * 1.3, g])
    p, q = v.at(h + g / 2), v.at(h + g / 2, w=g * 0.65 + 0.12)
    v.bar(p, q, 0.012)
    v.wheel(0, W, v.w, q)


def _relief(c, dr):
    """Spring-loaded relief valve: spring bonnet, cap and lever. As an angle valve (cp) the outlet turns off."""
    a, b = c["ep1"], c["ep2"]
    cp = c.get("cp")
    u, L = _unit(a, cp or b)
    v = _Valve(c, a, [a[i] + u[i] * 2 * L for i in range(3)] if cp else b)
    r = v.r
    t = min(dr["thk"], L * 0.3)
    ax = u if cp else v.n
    y = [-x for x in _unit(cp, b)[0]] if cp else _cross(ax, v.u)
    v.out += flange_disc(a, u, dr, t)
    if cp:
        o, Lo = _unit(cp, b)
        r2, d2 = r, dr
        if c.get("size2"):
            r2, d2 = S.od_m(c["size2"]) / 2, S.drilling(c["size2"], c.get("cls"), c.get("rating2") or c.get("rating"))
        v.out += flange_disc(b, [-x for x in o], d2, min(d2["thk"], Lo * 0.3))
        v.lathe([(t, r * 1.3), (L * 0.55, r * 1.15), (L * 0.75, r * 1.6), (L + r * 1.6, r * 1.6)], u, a)
        v.lathe([(0, r * 1.25), (Lo * 0.45, r * 1.25), (Lo * 0.75, r2 * 1.15), (Lo - min(d2["thk"], Lo * 0.3), r2 * 1.15)], o, cp)
        c0 = cp
    else:
        v.out += flange_disc(b, [-x for x in u], dr, t)
        v.along([(0, 1.3), (0.3, 1.2), (0.6, 1.6), (1, 1.6)], t)
        c0 = v.c
        v.lathe([(0, r * 1.45), (r * 1.6, r * 1.45)])
    h = r * 1.6
    top = (c.get("vdim") or {}).get("H") or 0.3 + 3.6 * c["od"]
    f = 0.008 + r * 0.2
    v.lathe([(h, r * 1.95), (h + 2 * f, r * 1.95), (h + 2 * f, r * 1.15), (h + (top - h) * 0.6, r * 1.05),
             (h + (top - h) * 0.68, r * 0.6), (top - 0.02, r * 0.6), (top, r * 0.35)], ax, c0)
    k = _add(c0, (ax, top - 0.05))
    v.bar(k, _add(k, (y, r * 2.4 + 0.05), (ax, -r)), 0.006 + r * 0.05, "wheel")
    return v.out


def _plate(c, dr):
    """Orifice plate or spectacle blind between two flanges, with its handle."""
    a, b = c["ep1"], c["ep2"]
    u, L = _unit(a, b)
    n = stem_axis(u)
    R = (dr["bc"] - dr["hole"]) / 2 - 0.002
    t = max(L, 0.004)
    m = [(p + q) / 2 for p, q in zip(a, b)]
    out = [{"k": "lathe", "o": a, "u": u, "p": [(0, R), (t, R)], "m": "plate"}]
    h0, h1 = R * 0.95, dr["od"] / 2 + 0.07
    out.append({"k": "box", "c": _add(m, (n, (h0 + h1) / 2)), "s": [t * 0.9, 0.03 + dr["rf"] * 0.1, h1 - h0], "x": u,
                "z": n, "m": "plate"})
    if c.get("kind") == "blind":
        out.append({"k": "lathe", "o": _add(a, (n, h1 + R * 0.9)), "u": u, "p": [(0, R), (t, R)], "m": "plate"})
    return out


def shapes(c):
    """Solids of one component dict (metres, od and size set); None: the caller draws it (pipe, elbow, tee, ...)."""
    t = c["type"]
    if t not in ("FLANGE", "VALVE", "MISC", "BLIND", "STRAINER") or not c.get("ep2"):
        return None
    if not (t == "VALVE" and c.get("small")):
        dr = S.drilling(c["size"], c.get("cls"), c.get("rating"))
    else:
        dr = None
    a, b = c["ep1"], c["ep2"]
    u, L = _unit(a, b)
    r = c["od"] / 2
    if t == "FLANGE":
        face, back = (a, b) if c.get("face") == "ep1" else (b, a)
        v, _ = _unit(face, back)
        return flange_disc(face, v, dr) + [
            {"k": "lathe", "o": face, "u": v, "m": "flange",
             "p": [(dr["thk"], min(r * 1.45, dr["bc"] / 2 - dr["d"])), (dr["thk"] + (L - dr["thk"]) * 0.8, r * 1.04), (L, r)]}]
    if t == "BLIND":
        return flange_disc(a, u, dr)
    if t == "MISC" and c.get("kind") in THIN:
        return _plate(c, dr)
    if t == "VALVE" or c.get("kind") == "psv":
        return _valve(c, dr)
    v = _Valve(c, a, b)                             # strainer, steam trap
    tf = min(dr["thk"], L * 0.3)
    v.out += flange_disc(a, u, dr, tf) + flange_disc(b, [-x for x in u], dr, tf)
    if t == "STRAINER" and not c.get("temporary"):  # Y type: basket leg down along the flow
        v.along([(0, 1.3), (0.3, 1.25), (1, 1.4)], tf)
        k = math.sqrt(0.5)
        leg = [k * (x - y) for x, y in zip(u, v.n)]
        v.lathe([(0, r * 1.1), (r * 3.0, r * 1.1), (r * 3.0, r * 1.5), (r * 3.4, r * 1.5)], leg)
    else:
        v.along([(0, 1.0), (1, 1.0)], tf)
        if t != "STRAINER":
            v.lathe([(-r * 2.4, r * 1.7), (r * 1.6, r * 1.7), (r * 2.0, r * 1.0)])
    return v.out


# ---------------------------------------------------------------- bolted joints
def _key(p):
    return tuple(round(x * 500) for x in p)


def joints(components):
    """Bolting of every gasket: {index: None or {n, bolt, stud, shapes}}. A plate or wafer valve between two flanges has
    two gaskets but one set of longer bolts, counted at the first."""
    ends = {}
    for i, c in enumerate(components):
        if c["type"] in ("FLANGE", "VALVE", "MISC", "BLIND", "STRAINER") and c.get("ep2") and not c.get("small"):
            for p, q in (("ep1", "ep2"), ("ep2", "ep1")):
                ends.setdefault(_key(c[p]), []).append((i, c[p], c.get("cp") or c[q]))
    out, wafer = {}, {}
    for g, c in enumerate(components):
        if c["type"] != "GASKET":
            continue
        dr = S.drilling(c["size"], c.get("cls"), c.get("rating"))
        near = ends.get(_key(c["ep1"]), [])
        body = next((e for e in near if components[e[0]].get("vtype") == "butterfly"
                     or components[e[0]].get("kind") in THIN), None)
        if body and wafer.setdefault(body[0], g) != g:
            out[g] = None
            continue
        e = body or (near[0] if near else (None, c["ep1"], _add(c["ep1"], ([0, 0, 1], 1))))
        u, L = _unit(e[1], e[2])
        L = L if body else 0.0
        stud = dr["stud"] + (math.ceil((L + S.GASKET_T) * 200) / 200 if body else 0)
        a, b = _add(c["ep1"], (u, -dr["thk"])), _add(c["ep1"], (u, L + dr["thk"]))
        out[g] = {"n": dr["n"], "bolt": dr["bolt"], "stud": stud, "shapes": [bolts(a, b, u, dr, stud)]}
    return out


def dress(model):
    """Copy of the model in which every component, nozzle and vendor's flange carries its solids ('shapes')."""
    comps = [dict(c) for c in model["components"]]
    for c in comps:
        s = shapes(c)
        if s:
            c["shapes"] = s
    faces = {}
    for i, j in joints(comps).items():
        g = comps[i]
        faces[_key(g["ep1"])] = g
        if j:
            g.update(shapes=j["shapes"], bolting=f"{j['n']} x {j['bolt']} x {j['stud'] * 1000:.0f} mm")
    eqs, nozzles = [], []
    at = {}
    for n in model.get("nozzles", []):
        n = dict(n)
        nozzles.append(n)
        p = [n["E"], n["N"], n["EL"]]
        g = faces.get(_key(p))
        size = n.get("nps") or (g and g["size"]) or S.size_in(n.get("size"), None)
        if size not in S.DN:
            continue
        rating = S.parse_rating(n["rating"]) if n.get("rating") else None
        if rating is None and g is None:
            continue                                # nothing says which flange it has
        dr = S.drilling(size, g.get("cls") if g else None, rating or g.get("rating"))
        s = flange_disc(p, [-x for x in _unit([0, 0, 0], n["dir"])[0]], dr)
        if n.get("vendor"):
            at[_key(p)] = s
        else:
            n["shapes"] = s
    for e in model.get("equipment", []):
        if e.get("vendor"):
            parts = []
            for p in e["vendor"]["parts"]:
                s = at.get(_key(p["b"])) if p["shape"] == "cyl" and p["name"].endswith(" flange") else None
                parts.append({**p, "shapes": s} if s else p)
            e = {**e, "vendor": {**e["vendor"], "parts": parts}}
        eqs.append(e)
    return {**model, "components": comps, "equipment": eqs, "nozzles": nozzles}
