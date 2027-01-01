"""The outside of a horizontal pump: volute, bearing housing, coupling guard, motor and baseplate.

Dimensions that a drawing gives (baseplate, shaft height, nozzles, casing diameter, motor) are kept; what no general
arrangement drawing says (ribs, feet, terminal box, frame of the baseplate) has usual proportions. Everything is given as
the shapes of shapes.py and internals.py plus one of its own:

    loft   a round section that follows a path: c centres, t directions, r radii, w a direction square to the path

Lengths in metres; f is the frame of the pump: x along the shaft towards the suction, origin on the shaft at the
discharge centreline. g as in internals.pump."""
import math

from .internals import plate, turn


def _p(name, kind, shapes, layer="outer"):
    return {"name": name, "kind": kind, "shape": "solid", "layer": layer, "shapes": shapes}


def _ccw(p):
    return p if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1])) > 0 else p[::-1]


def _across(f, x0, t, p, m):
    """Outline p [(right, up)] with thickness t along the shaft from x0."""
    q = plate(f, x0, t, [], m, p=_ccw(p))
    return q


def _lathe(f, p, m):
    return {"k": "lathe", "o": f.at(0), "u": list(f.x), "p": [[round(x, 5), round(r, 5)] for x, r in sorted(p, key=lambda q: q[0])], "m": m}


def _brick(f, x0, x1, y0, y1, z0, z1, m):
    return {"k": "box", "c": f.at((x0 + x1) / 2, (z0 + z1) / 2, (y0 + y1) / 2), "x": list(f.x), "z": list(f.up), "m": m,
            "s": [round(abs(x1 - x0), 5), round(abs(y1 - y0), 5), round(abs(z1 - z0), 5)]}


# ---------------------------------------------------------------- casing
def size_volute(g, need=0.0):
    """Radius of the round part of the casing and of the scroll at its throat, inside the casing radius R of the drawing.
    need: smallest radius that leaves room for the impeller."""
    R = g["R"]
    rb = max(need, 0.7 * R, R - 1.8 * 1.05 * g["d_r"])
    return rb, max(0.012, min(1.05 * g["d_r"], (R - rb) / 1.8, 0.62 * g["W"]))


class Scroll:
    """Spiral around the casing: starts thin beside the discharge and grows once around the shaft."""

    def __init__(self, g, rb, throat):
        self.side = -g["side"]                      # the discharge, to the right of the shaft
        self.s = -1 if self.side < 0 else 1         # the side where the scroll runs up into the discharge
        self.rb, self.a0, self.r0, self.r1 = rb, math.radians(50), 0.4 * throat, throat

    def at(self, a):                                # a from a0 to 2 pi: radius of the centre line, of the section
        r = self.r0 + (self.r1 - self.r0) * (a - self.a0) / (2 * math.pi - self.a0)
        return self.rb + 0.8 * r, r

    def outer(self, a):
        return sum(self.at(a))


def _loft(f, path, m):
    """path [(right, up, radius)] in the plane of the discharge."""
    c, t = [], []
    for i, (y, z, _) in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, len(path) - 1)]
        if i in (0, len(path) - 1) and len(path) > 2:           # the end sections stand square to the path there
            k = 1 if i == 0 else -1
            p, q, r = path[i], path[i + k], path[i + 2 * k]
            d = [k * (-3 * p[j] + 4 * q[j] - r[j]) for j in (0, 1)]
        else:
            d = [b[0] - a[0], b[1] - a[1]]
        L = math.hypot(*d)
        c.append(f.at(0, z, y))
        t.append([round((d[0] * r_ + d[1] * u_) / L, 6) for r_, u_ in zip(f.right, f.up)])
    return {"k": "loft", "c": c, "t": t, "r": [round(p[2], 5) for p in path], "w": list(f.x), "m": m}


def volute(f, g, rb, throat):
    """Scroll and discharge neck with its flange."""
    s = Scroll(g, rb, throat)
    path = []
    for i in range(25):
        a = s.a0 + (2 * math.pi - s.a0) * i / 24
        rc, r = s.at(a)
        path.append((s.s * rc * math.cos(a), rc * math.sin(a), r))
    x0, top, side = path[-1][0], g["d_h"] - g["d_fl"][1], s.side
    neck, off = [], abs(x0 - side)
    if off < 1e-6 or top ** 2 / (4 * off) > 1.15 * max(throat, g["d_r"]):
        for i in range(13):
            t = i / 12
            y = x0 + (side - x0) * (3 * t * t - 2 * t ** 3)
            z = top * (3 * t * (1 - t) ** 2 * 0.45 + 3 * t * t * (1 - t) * 0.55 + t ** 3)
            neck.append((y, z, throat + (g["d_r"] - throat) * (3 * t * t - 2 * t ** 3)))
    else:                                           # no room for the bend: a neck straight down into the casing
        neck = [(side, math.sqrt(max(rb ** 2 - side ** 2, 0)) * 0.8 * (1 - t) + top * t, g["d_r"]) for t in (0, 0.5, 1)]
    out = [_p("volute", "casing", [_loft(f, path, "casing")]), _p("discharge neck", "casing", [_loft(f, neck, "casing")])]
    out.append({"name": "discharge flange", "kind": "casing", "shape": "cyl", "a": f.at(0, top, side), "b": f.at(0, g["d_h"], side),
                "r": round(g["d_fl"][0], 4)})
    return out, s


def suction(f, g, ri):
    """Neck that widens towards the casing, and the flange."""
    W, xf = g["W"] / 2, g["s_x"] - g["s_fl"][1]
    r = g["s_r"]
    big = min(1.25 * r, r + 0.4 * max(xf - W, 0))
    return [_p("suction neck", "casing", [turn(f, [(W - 0.002, ri), (xf, ri), (xf, r), (W + 0.6 * (xf - W), r), (W - 0.002, big)], "casing")]),
            _p("suction flange", "casing", [turn(f, [(xf, ri), (g["s_x"], ri), (g["s_x"], g["s_fl"][0]), (xf, g["s_fl"][0])], "casing")])]


def cover(f, g, rb, bore):
    """Bolted cover at the back of the casing, and how thick it is."""
    W = g["W"] / 2
    t = max(0.008, 0.07 * rb)
    R = 0.92 * rb - min(W, 0.3 * rb) * 0.35
    r0 = max(bore, 0.25 * rb)
    out = [_p("casing cover", "casing", [turn(f, [(-W - t, r0), (-W + 1e-4, r0), (-W + 1e-4, R), (-W - t, R)], "casing")])]
    d = max(0.008, 0.055 * rb)
    if R - 2 * d > max(g["br"], 0.6 * rb):
        out.append(_p("cover bolts", "casing", [{"k": "bolts", "a": f.at(-W - t), "b": f.at(-W + 0.6 * t), "d": round(d, 4),
                                               "s": round(1.6 * t + 2.4 * d, 4), "m": "bolt",
                                               "h": {"n": 8 if rb < 0.16 else 12, "bc": round(2 * R - 2.6 * d, 4), "d": d, "ref": list(f.up)}}], "skin"))
    return out, t


def bracket(f, g, rb, t, bore, bearings=(), hollow=True):
    """Bearing housing: flange at the casing cover, waist, barrel and end cover."""
    a1, T, br = -g["W"] / 2 - t - 1e-4, -g["tail"], g["br"]
    L = a1 - T
    if L < 0.06:
        return []
    a, w = min(0.03, L * 0.15), min(0.012, br * 0.15)
    rf, tf, xw = max(min(0.62 * rb, 1.5 * br), br), min(0.02, 0.1 * L), a1 - 0.32 * L
    rw = 0.74 * br
    if bore > rw - w - 0.002 or any(max(b["x"]) > xw - 0.3 * br and b["D"] / 2 > rw - w - 0.002 for b in bearings):
        rw = br * 0.98
    x2, xe = xw - (br - rw), T + a
    if x2 < xe + 0.02:
        rw, x2 = br * 0.98, xw - 0.02 * br
    outer = [(a1, rf), (a1 - tf, rf), (a1 - tf, rw), (xw, rw), (x2, br), (xe, br)]
    if hollow:
        inner = [(xe, bore), (xe + w, bore), (xe + w, br - w), (x2 + w * 0.4, br - w), (xw + w * 0.4, rw - w), (a1 - tf, rw - w), (a1 - tf, bore), (a1, bore)]
        body = turn(f, outer + inner, "casing")
        cap = turn(f, [(xe - 0.6 * a, bore), (xe, bore), (xe, 0.8 * br), (xe - 0.6 * a, 0.72 * br)], "casing")
    else:
        body, cap = _lathe(f, [(x, r) for x, r in reversed(outer)], "casing"), _lathe(f, [(xe - 0.6 * a, 0.72 * br), (xe, 0.8 * br)], "casing")
    return [_p("bearing housing", "casing", [body]), _p("bearing cover", "casing", [cap])]


# ---------------------------------------------------------------- what stands on the floor
def baseplate(f, b):
    """Frame of two channels with cross members and a deck. b: lo, hi along the shaft, w half width, z0 underside, H."""
    lo, hi, w, z0, H = (b[k] for k in ("lo", "hi", "w", "z0", "H"))
    z1 = z0 + H
    if H < 0.05 or w < 0.12:
        return [_p("baseplate", "steel", [_brick(f, lo, hi, -w, w, z0, z1, "steel")])]
    td = min(0.012, H * 0.12)
    zc, tw = z1 - td, min(0.012, 0.09 * H)
    c = min(0.075, 0.5 * H, 0.3 * w)
    shapes = []
    for s in (1, -1):
        p = [(w, z0), (w, z0 + tw), (w - c + tw, z0 + tw), (w - c + tw, zc - tw), (w, zc - tw), (w, zc), (w - c, zc), (w - c, z0)]
        shapes.append(_across(f, lo, hi - lo, [(s * y, z) for y, z in p], "steel"))
    k = max(2, round((hi - lo) / 0.6) + 1)
    for i in range(k):
        x = lo + (hi - lo - c * 0.4) * i / (k - 1)
        shapes.append(_brick(f, x, x + c * 0.4, -w + c, w - c, z0, zc, "steel"))
    return [_p("baseplate", "steel", shapes), _p("baseplate deck", "steel", [_brick(f, lo, hi, -w, w, zc, z1, "steel")])]


def plinth(f, b, h):
    """Foundation block under the baseplate."""
    return _p("foundation", "steel", [_brick(f, b["lo"] - 0.05, b["hi"] + 0.05, -b["w"] - 0.05, b["w"] + 0.05, b["z0"] - h, b["z0"], "steel")])


def _foot(f, x, t, half, za, radius, a0, a1, m):
    """Web from za up to the round body above it: radius(angle) from a0 to a1, angles from straight down."""
    arc = [(radius(a) * math.sin(a), -radius(a) * math.cos(a)) for a in (a0 + (a1 - a0) * i / 10 for i in range(11))]
    return _across(f, x - t / 2, t, [(-half, za), (half, za)] + arc[::-1], m)


def pump_feet(f, g, b, s):
    """Foot under the volute and one under the bearing housing."""
    za, out = b["z0"] + b["H"], []
    r = s.at(1.5 * math.pi)[1]
    t = max(0.03, min(1.5 * r, 0.8 * g["W"]))
    down = lambda a: s.outer(1.5 * math.pi + s.s * a) - 0.35 * r       # a to the right, the scroll may run the other way
    half = min(0.8 * s.rb, 0.85 * b["w"])
    if -za - s.outer(1.5 * math.pi) > 0.02:
        sole = min(0.02, 0.2 * (-za - s.outer(1.5 * math.pi)))
        out += [_p("pump foot", "steel", [_brick(f, -t, t, -half - 0.02, half + 0.02, za, za + sole, "steel"),
                                           _foot(f, 0, t, half, za + sole, down, -0.7, 0.7, "steel")])]
    T, br = -g["tail"], g["br"]
    L = -g["W"] / 2 - T
    if L > 0.15 and -za - br > 0.02:
        t, half = min(0.03, 0.1 * L), min(1.1 * br, 0.8 * b["w"])
        x = T + 0.25 * L
        out.append(_p("bearing housing foot", "steel", [_brick(f, x - 1.5 * t, x + 1.5 * t, -half - 0.01, half + 0.01, za, za + 0.012, "steel"),
                                                         _foot(f, x, t, half, za + 0.012, lambda a: 0.97 * br, -0.8, 0.8, "steel")]))
    return out


def drive(f, x0, x1, r, b, end=None, shaft=0.0):
    """Motor between x0 and x1 (drive end) with fins, fan cover, terminal box and feet; coupling guard to the pump's
    shaft end `end`."""
    L, za, out = x1 - x0, b["z0"] + b["H"], []
    body, n = 0.89 * r, 36
    fins = []
    for i in range(n):
        for k, q in ((-0.5, body), (-0.2, body), (-0.13, r), (0.13, r), (0.2, body)):
            a = 2 * math.pi * (i + k) / n
            fins.append((q * math.sin(a), q * math.cos(a)))
    e0, e1 = x0 + 0.16 * L, x1 - 0.07 * L
    c = 0.05 * L
    parts = [_across(f, e0, e1 - e0, fins, "motor"),
             _lathe(f, [(e1, 0.96 * r), (x1 - 0.02 * L, 0.96 * r), (x1 - 0.0199 * L, 0.55 * r), (x1, 0.35 * r)], "motor"),
             _lathe(f, [(x0, 0.72 * r), (x0 + 0.3 * c, 0.86 * r), (x0 + c, 0.95 * r), (e0, 0.95 * r)], "motor")]
    out.append(_p("motor", "motor", parts))
    bx, bl, bw = x1 - 0.36 * L, 0.3 * L, 0.42 * r
    lift = 0.88 * r
    out.append(_p("motor terminal box", "motor", [_brick(f, bx - bl / 2, bx + bl / 2, -bw, bw, lift, lift + 0.42 * r, "motor"),
                                                  _brick(f, bx - bl / 2 - 0.006, bx + bl / 2 + 0.006, -bw - 0.006, bw + 0.006, lift + 0.42 * r, lift + 0.48 * r, "motor")]))
    eye = 0.1 * r
    out.append(_p("lifting eye", "motor", [{"k": "ring", "c": f.at(x0 + 0.26 * L, r + 0.8 * eye), "u": list(f.right), "R": round(eye, 5), "r": round(0.28 * eye, 5), "m": "motor"}]))
    zf = max(za, -1.12 * r)
    feet = []
    for s in (1, -1):
        p = [(0.42 * r, -0.72 * r), (0.72 * r, -0.5 * r), (0.8 * r, zf + 0.1 * r), (1.02 * r, zf + 0.1 * r), (1.02 * r, zf), (0.42 * r, zf)]
        for x in (x0 + 0.24 * L, x1 - 0.26 * L):
            if zf < -0.75 * r:
                feet.append(_across(f, x, 0.13 * L, [(s * y, z) for y, z in p], "motor"))
        if zf - za > 0.004:                         # rails that lift the motor to the height of the shaft
            feet.append(_brick(f, x0 + 0.18 * L, x1 - 0.08 * L, s * 0.5 * r, s * 1.08 * r, za, zf, "steel"))
    if feet:
        out.append(_p("motor feet", "motor", feet))
    if end is not None and end - x1 > 0.02:
        gap = end - x1
        rg = min(0.62 * r, max(0.09, 0.45 * r), -za - 0.01)
        top = [(rg * math.cos(math.pi * i / 16), rg * math.sin(math.pi * i / 16)) for i in range(17)]
        d = shaft / 2 or max(0.012, 0.14 * r)
        out += [_p("shaft end", "steel", [_lathe(f, [(x1 - 0.002, d), (end + 0.002, d)], "bolt")]),
                _p("coupling guard", "steel", [_across(f, x1 + 0.08 * gap, 0.84 * gap, [(-rg, za + 0.006), (rg, za + 0.006)] + top, "guard"),
                                                 _brick(f, x1 + 0.08 * gap, end - 0.08 * gap, -rg - 0.03, rg + 0.03, za, za + 0.006, "guard")])]
    return out


def whole(f, g, b, motor=None):
    """The outside of an end-suction pump as solid bodies. motor: (x0, x1, r)."""
    rb, throat = size_volute(g)
    W = g["W"] / 2
    c = min(W, 0.45 * rb)
    rim = lambda s: [(s * (W - c + c * math.sin(math.pi / 2 * i / 6)), rb - c + c * math.cos(math.pi / 2 * i / 6)) for i in range(7)]
    v, s = volute(f, g, rb, throat)
    cov, t = cover(f, g, rb, 0.002)
    out = [_p("casing", "casing", [_lathe(f, rim(-1)[::-1] + rim(1), "casing")])] + v + suction(f, g, 0.9 * g["s_r"]) + cov
    out += bracket(f, g, rb, t, 0.002, hollow=False) + baseplate(f, b) + pump_feet(f, g, b, s)
    return out + (drive(f, *motor, b, end=-g["tail"]) if motor else [])


def barrel(f, lo, hi, w, up, x, r, half):
    """A pump of another kind (dosing, screw, side channel ...): a round body with covers at x, motor, baseplate."""
    b = {"lo": lo, "hi": hi, "w": w, "z0": -up, "H": min(0.1, 0.25 * up)}
    za = b["z0"] + b["H"]
    m1 = x - half - 0.1 * (x - lo)
    mr = min(0.75 * w, 0.75 * (-za), 0.25 * (m1 - lo) + 0.05)
    p = [(x - half, 0.8 * r), (x - 0.75 * half, 0.8 * r), (x - 0.7499 * half, r), (x - 0.6 * half, r), (x - 0.5999 * half, 0.86 * r),
         (x + 0.6 * half, 0.86 * r), (x + 0.6001 * half, r), (x + 0.75 * half, r), (x + 0.7501 * half, 0.8 * r), (x + half, 0.8 * r)]
    t = 0.12 * half
    foot = [_foot(f, x + s * 0.68 * half, t, 0.8 * r, za, lambda a: 0.95 * r, -0.7, 0.7, "steel") for s in (1, -1)] if -za > r + 0.01 else []
    out = [_p("pump body", "casing", [_lathe(f, p, "casing")])] + baseplate(f, b) + ([_p("pump feet", "steel", foot)] if foot else [])
    m0 = max(lo + 0.03, m1 - 3.2 * mr)
    return out + (drive(f, m0, m1, mr, b, end=x - half) if m1 - m0 > 0.12 and mr > 0.04 else [])
