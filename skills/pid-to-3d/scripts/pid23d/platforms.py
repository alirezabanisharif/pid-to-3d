"""Removable platforms for the valves that nobody reaches from grade.

A handwheel above the reach of a person on the ground gets a platform: grating on a channel frame, guard rails, toe plates
and a fixed ladder, on its own posts beside the equipment. All joints are bolted and nothing is welded to the vessel or the
pipes, so it can be taken away for maintenance. At a column or another vertical vessel the shell carries it instead: see rings.

The heights, reaches, rails and ladders follow the sources named in standards.ACCESS. The steel is a layout, not a design:
sections and posts are assumed, the load to design for is given in the report.
"""
import itertools
import math

import numpy as np

from . import rings, standards as S
from .envelope import LYING, VERTICAL, operator, solids
from .router import Router
from .shapes import valve_size

A = S.access
CELL = 0.05                         # m, raster of the free-space search
LOCKED = ("LO", "LC", "CSO", "CSC")
MAX_POST = 9.0                      # m, highest floor on free-standing posts (assumed)
PREFERRED = {"W": 1.2, "depths": (0.8, 0.95, 1.1, 1.3, 1.5, 1.8, 2.1)}


class _Space:
    """What stands in the way, for any band of heights, on a raster in plan."""

    def __init__(self, m, x0, y0, x1, y1, skip=()):
        self.x = np.arange(x0, x1 + CELL / 2, CELL) + CELL / 2
        self.y = np.arange(y0, y1 + CELL / 2, CELL) + CELL / 2
        self.X, self.Y = np.meshgrid(self.x, self.y, indexing="ij")
        self.o = (x0, y0)
        self.cache = {}
        self.items = []
        skip = {id(c) for c in skip}
        for c in m.components:
            if c.get("ep2") is None or c["type"] == "GASKET":
                continue
            tag = c.get("tag") or ""
            r = S.od_m(c["size"]) / 2 + (S.insulation_m(tag.split("-")[-1]) if tag.count("-") >= 4 else 0.0)
            if c["type"] in ("FLANGE", "VALVE", "STRAINER", "MISC", "BLIND") and not c.get("small"):
                r = max(r, S.flange(c["size"], c.get("cls"))["od"] / 2)
            way = [c["ep1"], c["cp"], c["ep2"]] if c["type"] == "ELBOW" and c.get("cp") else [c["ep1"], c["ep2"]]
            self.items += [("seg", np.array(p, float), np.array(q, float), r) for p, q in zip(way, way[1:])]
            if c["type"] == "VALVE" and id(c) not in skip:
                self.items += [("box", *b) for b in overhang(c)]
        for s in getattr(m, "supports", []):
            if s.get("post"):
                x, y, z = s["at"]
                self.items.append(("box", np.array([x - .1, y - .1, 0]), np.array([x + .1, y + .1, z])))
            elif s.get("arm"):
                p, q = np.array(s["arm"], float)
                self.items.append(("box", np.minimum(p, q) - [.05, .05, .1], np.maximum(p, q) + .05))
        for e in m.ri["equipment"]:
            bx = Router.bbox(e["footprint"])
            if e["type"] == "road":
                self.items.append(("box", np.array([bx[0], bx[1], -1]), np.array([bx[2], bx[3], S.RULES["headroom_road"]])))
            elif e["type"] == "rack":
                self.items += _rack(e, bx)
            else:
                self.items += solids(e, skirt=True)
                if e["type"] in LYING and not e.get("vendor") and not e.get("frame"):        # its saddles
                    i = 0 if bx[2] - bx[0] >= bx[3] - bx[1] else 1
                    lo, hi = np.array([bx[0], bx[1], 0.0]), np.array([bx[2], bx[3], e["base_el"]])
                    L, mid = (hi - lo)[i] - (e["top_el"] - e["base_el"]) * 0.5, (lo[i] + hi[i]) / 2
                    for f in (-0.3, 0.3):
                        a, b = lo.copy(), hi.copy()
                        a[i], b[i] = mid + f * L - 0.15, mid + f * L + 0.15
                        self.items.append(("box", a, b))
                if e["type"] in VERTICAL and e.get("bottom_el", e.get("base_el", 0)) > 0 and not e.get("frame"):
                    c = [(bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2]
                    self.items.append(("cyl", np.array([*c, 0.0]), np.array([*c, e.get("bottom_el", e["base_el"])]), (bx[2] - bx[0]) / 2, 0))
            for p in (e.get("frame") or {}).get("parts", []):
                self.items.append(("box", np.subtract(p["c"], np.array(p["size"]) / 2), np.add(p["c"], np.array(p["size"]) / 2)))
        for p in getattr(m, "platforms", []):
            self.items += [("box", np.array(lo, float), np.array(hi, float)) for lo, hi in p["solid"]]

    def plan(self, z0, z1, grow=0.0):
        """True where something stands between the heights z0 and z1."""
        key = (round(z0, 3), round(z1, 3), grow)
        if key in self.cache:
            return self.cache[key]
        B = np.zeros(self.X.shape, bool)
        for s in self.items:
            if s[0] == "box":
                if s[2][2] > z0 and s[1][2] < z1:
                    B |= ((self.X > s[1][0] - grow) & (self.X < s[2][0] + grow) & (self.Y > s[1][1] - grow)
                          & (self.Y < s[2][1] + grow))
                continue
            a, b, r = s[1], s[2], s[3]
            lying = abs(a[2] - b[2]) < 1e-6
            if lying:
                d = max(z0 - a[2], a[2] - z1, 0.0)
                if d >= r + grow:
                    continue
                if s[0] == "cyl":                   # with its dished ends
                    L = float(np.linalg.norm(b - a))
                    ux, uy = (b - a)[:2] / L
                    t = (self.X - a[0]) * ux + (self.Y - a[1]) * uy
                    w = np.abs((self.Y - a[1]) * ux - (self.X - a[0]) * uy)
                    k = np.sqrt(np.clip(1 - (d * d + w * w) / ((r + grow) ** 2), 0, 1))
                    B |= (k > 0) & (np.maximum(-t, t - L) < (s[4] + grow) * k)
                    continue
                if d >= r:
                    continue
                r = math.sqrt(r * r - d * d)
                p, q = a[:2], b[:2]
            else:
                lo, hi = sorted((a[2], b[2]))
                if hi + (0 if s[0] == "cyl" else 0.0) <= z0 or lo >= z1:
                    continue
                t = [min(1, max(0, (z - a[2]) / (b[2] - a[2]))) for z in (z0, z1)]
                p, q = (a + (b - a) * t[0])[:2], (a + (b - a) * t[1])[:2]
            ab = q - p
            L2 = float(ab @ ab)
            k = np.clip(((self.X - p[0]) * ab[0] + (self.Y - p[1]) * ab[1]) / L2, 0, 1) if L2 > 1e-12 else 0.0
            B |= np.hypot(self.X - p[0] - k * ab[0], self.Y - p[1] - k * ab[1]) < r + grow
        self.cache[key] = B
        return B

    def sums(self, z0, z1, grow=0.0):
        key = ("sum", round(z0, 3), round(z1, 3), grow)
        if key not in self.cache:
            B = self.plan(z0, z1, grow)
            T = np.zeros((B.shape[0] + 1, B.shape[1] + 1), int)
            T[1:, 1:] = B.cumsum(0).cumsum(1)
            self.cache[key] = T.tolist()            # reading single cells of an array is slow
        return self.cache[key]

    def free(self, T, x0, y0, x1, y1):
        ox, oy = self.o
        i0, i1 = int((x0 - ox) / CELL + 0.5), int((x1 - ox) / CELL + 0.5)
        j0, j1 = int((y0 - oy) / CELL + 0.5), int((y1 - oy) / CELL + 0.5)
        if x0 < ox or y0 < oy or i1 >= len(T) or j1 >= len(T[0]) or i1 <= i0 or j1 <= j0:
            return False
        return T[i1][j1] - T[i0][j1] - T[i1][j0] + T[i0][j0] == 0


def _rack(e, bx):
    """Columns and tiers of a pipe rack."""
    x0, y0, x1, y1 = bx
    along = x1 - x0 >= y1 - y0
    top = max(e.get("tiers") or [e["top_el"]])
    n = max(1, round(((x1 - x0) if along else (y1 - y0)) / e.get("bay", 6.0)))
    out = []
    for i in range(n + 1):
        for s in (0, 1):
            x = x0 + i / n * (x1 - x0) if along else (x0, x1)[s]
            y = (y0, y1)[s] if along else y0 + i / n * (y1 - y0)
            out.append(("box", np.array([x - .15, y - .15, 0]), np.array([x + .15, y + .15, top])))
    for t in e.get("tiers") or []:
        out.append(("box", np.array([x0, y0, t - 0.3]), np.array([x1, y1, t])))
    return out


def overhang(v, stem=None):
    """Boxes round the stem and the handwheel of a valve."""
    w, n, W, mid = operator(v, stem)
    if v.get("vtype") == "check":
        return []
    a = np.minimum(mid, w) - 0.04 - 0.02 * abs(n)
    b = np.maximum(mid, w) + 0.04 + 0.02 * abs(n)
    half = np.where(abs(n) > 0.5, 0.05, W / 2)
    return [(a, b), (w - half, w + half)]


def targets(m):
    """Valves worked by hand whose handwheel is out of reach from grade."""
    opt = m.cfg.get("platforms")
    if opt is False:
        return []
    normal = isinstance(opt, dict) and opt.get("normal_only")
    out = []
    for c in m.components:
        if c["type"] != "VALVE" or c.get("small") or c.get("actuated") or c.get("vtype") == "check" or c.get("ep2") is None:
            continue
        seldom = (c.get("pos") or "") in LOCKED or c.get("role") in ("vent", "drain")
        if operator(c)[0][2] > S.RULES["handwheel_max_el"] + 1e-6 and not (normal and seldom):
            out.append(c)
    return out


def _heights(v, n):
    """(lowest, highest, best) height of the handwheel above the floor."""
    level = abs(n[2]) < 0.5
    seldom = (v.get("pos") or "") in LOCKED or v.get("role") in ("vent", "drain")
    W = valve_size(v.get("vtype"), v["size"], S.od_m(v["size"]), v.get("vdim"))["W"]
    lo, hi = A("level_stem" if level else "upright_stem")
    a, b = lo, hi
    if seldom or W > A("large_wheel"):
        a, b = A("level_stem_2" if level else "upright_stem_2")
        b = max(b, hi)
    return a, b, (1.3 if level else 1.0, lo, hi)


def _reach(v):
    seldom = (v.get("pos") or "") in LOCKED or v.get("role") in ("vent", "drain")
    return A("reach") if seldom or operator(v)[2] <= 0.15 else A("reach_both")


def _search(m, group, options):
    """Best platform for the valves of the group: (cost, dict) or None. options: {id(valve): stems it may have}."""
    at = np.array([operator(v)[3] for v in group])
    x0, y0 = np.floor(at[:, 0].min() - 5), np.floor(at[:, 1].min() - 5)
    sp = _Space(m, x0, y0, np.ceil(at[:, 0].max() + 5), np.ceil(at[:, 1].max() + 5), skip=group)
    shell = rings.shell_of(m, group, sp)
    if shell:
        got = rings.search(m, shell, group, options, _heights, _reach)
        if got:
            return got
    own = [[int(q) for q in operator(v)[1].round()] for v in group]
    sides = [own]                                   # each valve may turn its stem, so that one platform serves them all
    for pick in itertools.islice(itertools.product(*[[o] + [s for s in options.get(id(v), []) if s != o]
                                                     for v, o in zip(group, own)]), 1, 256):
        sides.append([list(s) for s in pick])
    cands = []
    reaches = [_reach(v) for v in group]
    for stems in sides:
        ops = [operator(v, s) for v, s in zip(group, stems)]
        W = [o[0].tolist() for o in ops]
        H = [_heights(v, n) for v, (_, n, _, _) in zip(group, ops)]
        lo = max(o[0][2] - h[1] for o, h in zip(ops, H))
        hi = min(o[0][2] - h[0] for o, h in zip(ops, H))
        if hi < lo - 1e-9 or max(math.dist(p[:2], q[:2]) for p in W for q in W) > 6:
            continue
        over = [b for v, s in zip(group, stems) for b in overhang(v, s)]
        for z in np.arange(math.ceil(lo * 20) / 20, hi + 1e-6, 0.05):
            z = round(float(z), 2)
            if z < 0.5:
                continue
            T = sp.sums(z - A("floor_depth"), z + A("headroom"), A("gap"))
            soft = [(a, b) for a, b in over if b[2] > z - 0.13 and a[2] < z + A("headroom")]
            high = sum(abs(o[0][2] - z - h[2][0]) + (0 if h[2][1] <= o[0][2] - z <= h[2][2] else 1) for o, h in zip(ops, H))
            for ax in (0, 1):                       # the long side runs along ax
                ay = 1 - ax
                for d in PREFERRED["depths"]:
                    y_lo = max(w[ay] - r for w, r in zip(W, reaches)) - d
                    y_hi = min(w[ay] + r for w, r in zip(W, reaches))
                    for y in np.arange(math.ceil(y_lo / CELL) * CELL, y_hi + 1e-6, CELL).tolist():
                        dy = [max(y - w[ay], w[ay] - y - d, 0.0) for w in W]
                        if any(q > r for q, r in zip(dy, reaches)):
                            continue
                        dx = [math.sqrt(r * r - q * q) for q, r in zip(dy, reaches)]
                        a, b = min(w[ax] + q for w, q in zip(W, dx)), max(w[ax] - q for w, q in zip(W, dx))
                        L = max(A("platform_length") + 0.275, b - a)
                        L = math.ceil(L / CELL - 1e-6) * CELL
                        cen = (sum(w[ax] for w in W)) / len(W)
                        for s in {min(max(cen - L / 2 + k, b - L), a) for k in (0, -0.3, 0.3, -0.6, 0.6)}:
                            s = round(s / CELL) * CELL
                            rect = (s, y, s + L, y + d) if ax == 0 else (y, s, y + d, s + L)
                            if not sp.free(T, *rect):
                                continue
                            far = [math.hypot(max(rect[0] - w[0], w[0] - rect[2], 0), max(rect[1] - w[1], w[1] - rect[3], 0))
                                   for w in W]
                            if any(q > r + 1e-6 for q, r in zip(far, reaches)):
                                continue
                            if not all(_passes(p, q, rect, ay, z) for p, q in soft):
                                continue
                            cost = 0.6 * L * d + 1.0 * high + 0.15 * z + sum(far)
                            cands.append((cost, z, rect, ax, stems, far))
    cands.sort(key=lambda c: c[0])
    tried = 0
    seen = set()
    for cost, z, rect, ax, stems, far in cands:
        key = (round(z, 1), tuple(round(v * 5) for v in rect))
        if key in seen:
            continue
        seen.add(key)
        tried += 1
        if tried > 600:
            break
        ops = [operator(v, s) for v, s in zip(group, stems)]
        over = [b for v, s in zip(group, stems) for b in overhang(v, s)]
        posts = _posts(m, sp, z, rect, ax)
        if posts is None:
            continue
        ladder = _ladder(sp, z, rect, over)
        if ladder is None:
            continue
        return cost + 6, {"z": z, "rect": rect, "ax": ax, "stems": stems, "posts": posts, "ladder": ladder, "over": over,
                          "sp": sp, "far": far, "above": [float(o[0][2] - z) for o in ops]}
    return None


def _passes(a, b, rect, ay, z):
    """A handwheel that reaches over the floor leaves a passage beside it."""
    lo, hi = (rect[0], rect[1]), (rect[2], rect[3])
    if any(b[i] <= lo[i] or a[i] >= hi[i] for i in (0, 1)):
        return True
    return max(a[ay] - lo[ay], hi[ay] - b[ay]) >= A("passage") - 1e-6


def _posts(m, sp, z, rect, ax):
    """("posts", [(x, y)]) to grade, or ("brackets", tag, [(from, to)]) on a vertical vessel."""
    ay = 1 - ax
    lo, hi = [rect[0], rect[1]], [rect[2], rect[3]]
    near = None
    for e in m.ri["equipment"]:
        if e["type"] in VERTICAL and e["top_el"] > z - 0.5:
            bx = Router.bbox(e["footprint"])
            c, r = ((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2), (bx[2] - bx[0]) / 2
            q = [min(max(c[i], lo[i]), hi[i]) for i in (0, 1)]
            g = math.dist(q, c) - r
            if g < 0.6:
                near = (e["tag"], c, r)
    if z <= MAX_POST:
        T = sp.sums(0.05, z - A("floor_depth"), 0.08)
        L = hi[ax] - lo[ax]
        n = max(1, math.ceil((L - 0.2) / A("post_span") - 1e-6))
        rows_ = []
        for y0, step in ((lo[ay] + 0.05, 1), (hi[ay] - 0.05, -1)):      # a row moves in under the floor where it has to
            for k in np.arange(0, A("overhang") + 1e-6, CELL):
                row = _row(sp, T, lo[ax], hi[ax], y0 + step * k, ax, n)
                if row:
                    rows_.append(row)
                    break
        if len(rows_) == 2 and rows_[1][0][ay] - rows_[0][0][ay] >= 0.45:
            return ("posts", rows_[0] + rows_[1])
    if near:
        tag, c, r = near
        arms = []
        for f in (0.15, 0.85):
            p = [0, 0]
            p[ax] = min(max(lo[ax] + (hi[ax] - lo[ax]) * f, c[ax] - 0.6 * r), c[ax] + 0.6 * r)      # meets the shell squarely
            if not lo[ax] < p[ax] < hi[ax]:
                return None
            far = hi[ay] if abs(hi[ay] - c[ay]) > abs(lo[ay] - c[ay]) else lo[ay]
            p[ay] = far
            dx = p[ax] - c[ax]
            if abs(dx) >= r * 0.95:
                return None
            w = [0, 0]
            w[ax] = p[ax]
            w[ay] = c[ay] + math.copysign(math.sqrt(r * r - dx * dx), far - c[ay])
            arms.append((tuple(w), tuple(p)))
        return ("brackets", tag, arms)
    return None


def _row(sp, T, lo, hi, y, ax, n):
    """n + 1 posts along the long side at y, each moved along to where it is free; None if one finds no place."""
    row = []
    for i in range(n + 1):
        x = lo + 0.05 + (hi - lo - 0.1) * i / n
        for s in sorted(np.arange(-A("overhang"), A("overhang") + 1e-6, CELL), key=abs):
            p = [0, 0]
            p[ax], p[1 - ax] = x + s, y
            if lo + 0.04 <= p[ax] <= hi - 0.04 and sp.free(T, p[0] - .05, p[1] - .05, p[0] + .05, p[1] + .05):
                row.append((round(float(p[0]), 3), round(float(p[1]), 3)))
                break
        else:
            return None
    at = [p[ax] for p in row]
    return row if min(b - a for a, b in zip(at, at[1:])) >= 0.5 and \
        max(b - a for a, b in zip(at, at[1:])) <= A("post_span") + 0.5 else None


def _ladder(sp, z, rect, over):
    """(x, y) of the middle of the ladder on the edge, and its direction outwards."""
    half, front, back = max(A("ladder_side"), A("ladder_width") / 2 + 0.1, A("ladder_flare") / 2 + 0.04), A("ladder_front"), A("ladder_back")
    T = sp.sums(0.05, z + A("headroom"), 0.0)
    best = None
    for n in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        i = 0 if n[0] else 1
        k = 1 - i
        edge = rect[i + 2] if n[i] > 0 else rect[i]
        for t in np.arange(rect[k] + 0.4, rect[k + 2] - 0.4 + 1e-6, CELL):
            lo, hi = [0, 0], [0, 0]
            lo[k], hi[k] = t - half, t + half
            e2 = edge + n[i] * (back + front)
            lo[i], hi[i] = min(edge, e2), max(edge, e2)
            box = [round(v / CELL) * CELL for v in (*lo, *hi)]
            if not sp.free(T, *box):
                continue
            if any(a[0] < hi[0] and b[0] > lo[0] and a[1] < hi[1] and b[1] > lo[1] and a[2] < z + 2.1 for a, b in over):
                continue
            p = [0, 0]
            p[i], p[k] = edge, t
            inner = [p[0] - n[0] * 0.4, p[1] - n[1] * 0.4]      # where one steps off: clear of the handwheels
            clear = min((math.hypot(max(a[0] - inner[0], inner[0] - b[0], 0), max(a[1] - inner[1], inner[1] - b[1], 0))
                         for a, b in over if b[2] > z and a[2] < z + 2.1), default=9)
            if clear < 0.35:
                continue
            short = rect[k + 2] - rect[k] < rect[i + 2] - rect[i]
            score = (0 if short else 0.5) + abs(t - (rect[k] + rect[k + 2]) / 2) * 0.3 - min(clear, 2) * 0.2
            if best is None or score < best[0]:
                best = (score, (round(p[0], 3), round(p[1], 3)), n)
    return best and best[1:]


# ---------------------------------------------------------------- what is built
def _bar(a, b, r, m):
    d = [q - p for p, q in zip(a, b)]
    L = math.sqrt(sum(x * x for x in d))
    return {"k": "lathe", "o": [float(x) for x in a], "u": [float(x / L) for x in d], "p": [(0, r), (L, r)], "m": m}


def _box(lo, hi, m):
    return {"k": "box", "c": [float((p + q) / 2) for p, q in zip(lo, hi)], "s": [float(abs(q - p)) for p, q in zip(lo, hi)],
            "x": [1.0, 0.0, 0.0], "z": [0.0, 0.0, 1.0], "m": m}


def _build(mark, f, group):
    z, (x0, y0, x1, y1), (lp, ln) = f["z"], [round(float(q), 3) for q in f["rect"]], f["ladder"]
    parts, qty, solid = [], {}, []

    def part(name, shapes):
        parts.append({"name": name, "shapes": shapes})

    def count(what, n):
        qty[what] = round(float(qty.get(what, 0) + n), 2)
    t, D = 0.03, A("floor_depth")
    part("grating", [_box([x0, y0, z - t], [x1, y1, z], "grate")])
    count("grating", (x1 - x0) * (y1 - y0))
    solid.append(([x0, y0, z - D], [x1, y1, z + A("rail")]))
    zb, w = z - D, 0.05
    frame = [([x0, y0], [x1, y0 + w]), ([x0, y1 - w], [x1, y1]), ([x0, y0 + w], [x0 + w, y1 - w]), ([x1 - w, y0 + w], [x1, y1 - w])]
    ax = f["ax"]
    L = (x1 - x0) if ax == 0 else (y1 - y0)
    for i in range(1, math.ceil(L / 1.0)):
        s = i * L / math.ceil(L / 1.0)
        frame.append(([x0 + s - w / 2, y0 + w], [x0 + s + w / 2, y1 - w]) if ax == 0 else ([x0 + w, y0 + s - w / 2], [x1 - w, y0 + s + w / 2]))
    part("channel frame, bolted", [_box([*a, zb], [*b, z - t], "steel") for a, b in frame])
    count("frame", sum(max(b[0] - a[0], b[1] - a[1]) for a, b in frame))
    if f["posts"][0] == "posts":
        h = 0.05 if z < 5 else 0.075
        P = f["posts"][1]
        part("posts with bolted head and base plates", [_box([x - h, y - h, 0.015], [x + h, y + h, zb - 0.012], "steel") for x, y in P]
             + [_box([x - 0.11, y - 0.11, 0], [x + 0.11, y + 0.11, 0.015], "steel") for x, y in P]
             + [_box([x - 0.08, y - 0.08, zb - 0.012], [x + 0.08, y + 0.08, zb], "steel") for x, y in P])
        braces = []
        if z > 2.5:                                 # a tall one is braced, where nothing is in the way
            n = len(P) // 2
            for a, b in [(0, n - 1), (n, 2 * n - 1), (0, n), (n - 1, 2 * n - 1)]:
                (xa, ya), (xb, yb) = P[a], P[b]
                bays = max(1, round((zb - 0.3) / 2.0))
                for g in range(bays):
                    za, zc = 0.2 + (zb - 0.3) * g / bays, 0.2 + (zb - 0.3) * (g + 1) / bays
                    T = f["sp"].plan(za, zc - 0.05, 0.06)
                    way = [(xa + (xb - xa) * t, ya + (yb - ya) * t) for t in np.linspace(0, 1, 15)]
                    if any(T[int((x - f["sp"].o[0]) / CELL), int((y - f["sp"].o[1]) / CELL)] for x, y in way):
                        continue
                    p, q = ((xa, ya), (xb, yb)) if g % 2 else ((xb, yb), (xa, ya))
                    braces.append(_bar([*p, za], [*q, zc - 0.05], 0.02, "steel"))
                    count("bracing", math.dist((*p, za), (*q, zc)))
        if braces:
            part("bracing, bolted", braces)
        part("anchor and head bolts", [_bar([x + i * 0.085, y + j * 0.085, 0.015], [x + i * 0.085, y + j * 0.085, 0.05], 0.008, "bolt")
                                       for x, y in P for i in (-1, 1) for j in (-1, 1)])
        count("posts", len(P) * zb)
        count("anchors", 4 * len(P))
        solid += [([x - 0.11, y - 0.11, 0], [x + 0.11, y + 0.11, zb]) for x, y in P]
        on = f"{len(P)} posts on grade, anchored"
    else:
        _, tag, arms = f["posts"]
        sh = []
        for a, b in arms:
            n = [b[0] - a[0], b[1] - a[1]]
            l = math.hypot(*n)
            n = [c / l for c in n]
            s = [a[0] + n[0] * 0.02, a[1] + n[1] * 0.02]
            sh += [_bar([*s, zb - 0.05], [*b, zb - 0.05], 0.045, "steel"),
                   _bar([*s, zb - 0.05 - l * 0.8], [a[0] + n[0] * l * 0.85, a[1] + n[1] * l * 0.85, zb - 0.09], 0.035, "steel")]
            count("brackets", 1)
        part(f"brackets bolted to clips of {tag}", sh)
        on = f"{len(arms)} brackets bolted to clips of {tag}"
    # guard rails: open at the ladder and where the valve, a pipe or the vessel itself stands at the edge
    r, top, mid = A("rail_tube") / 2, z + A("rail") - A("rail_tube") / 2, z + A("midrail")
    sp = f["sp"]
    i = 0 if ln[0] else 1
    e = 0.03
    rails, toes, length, around = [], [], 0.0, 0.0

    def runs(a, u, LL, k, up):
        """Free stretches of one edge for what stands up to the height `up`."""
        busy = sp.plan(z + 0.02, z + up, 0.04)
        n, ok = max(2, int(LL / 0.025)), []
        for s in np.linspace(0, LL, n + 1):
            p = a + u * s
            ladder = k == 1 - i and abs(p[i] - lp[i]) < 0.05 and abs(p[1 - i] - lp[1 - i]) < A("ladder_flare") / 2 + 0.03
            c = tuple(min(max(int((p[q] - sp.o[q]) / CELL), 0), busy.shape[q] - 1) for q in (0, 1))
            wheel = any(q[0] - 0.08 < p[0] < v[0] + 0.08 and q[1] - 0.08 < p[1] < v[1] + 0.08 and q[2] < z + up + 0.08 and v[2] > z
                        for q, v in f["over"])
            ok.append(not (ladder or wheel or busy[c]))
        out, start = [], None
        for j, o in enumerate(ok + [False]):
            if o and start is None:
                start = j
            if not o and start is not None:
                if (j - 1 - start) * LL / n >= 0.15:
                    out.append((start * LL / n, (j - 1) * LL / n))
                start = None
        return out
    for a, b, k in (((x0 + e, y0 + e), (x1 - e, y0 + e), 0), ((x1 - e, y0 + e), (x1 - e, y1 - e), 1),
                    ((x1 - e, y1 - e), (x0 + e, y1 - e), 0), ((x0 + e, y1 - e), (x0 + e, y0 + e), 1)):
        a, b = np.array(a), np.array(b)
        LL = float(np.linalg.norm(b - a))
        u = (b - a) / LL
        around += LL
        full = runs(a, u, LL, k, A("rail"))
        for up, h in ((A("rail"), top), (A("midrail") + r, mid)):       # the midrail goes on under a handwheel
            for s0, s1 in runs(a, u, LL, k, up):
                p, q = a + u * s0, a + u * s1
                rails.append(_bar([*p, h], [*q, h], r, "guard"))
                m = max(1, math.ceil((s1 - s0) / A("rail_posts") - 1e-6))
                for g in range(m + 1):
                    s = s0 + (s1 - s0) * g / m
                    if h == top or not any(f0 - 0.1 <= s <= f1 + 0.1 for f0, f1 in full):
                        rails.append(_bar([*(a + u * s), z], [*(a + u * s), h], r, "guard"))
                length += (s1 - s0) if h == top else 0
        out = np.array([u[1], -u[0]]) * 0.027
        for s0, s1 in runs(a, u, LL, k, A("toeboard")):
            p, q = a + u * s0, a + u * s1
            lo, hi = np.minimum(p + out - 0.003, q + out - 0.003), np.maximum(p + out + 0.003, q + out + 0.003)
            toes.append(_box([*lo, z + 0.003], [*hi, z + A("toeboard")], "guard"))
    part("guard rails, bolted", rails)
    part("toe plates", toes)
    count("rail", length)
    # ladder with side rails up to the height of the guard rail, and the gate at its head
    half, back = A("ladder_width") / 2 + 0.02, A("ladder_back")
    c = [lp[0] + ln[0] * back, lp[1] + ln[1] * back]
    s = (0, 1) if ln[0] else (1, 0)
    wide = A("ladder_flare") / 2 + 0.02
    lad = [_box([c[0] - .01 + g * half * s[0] - 0.02 * abs(ln[0]), c[1] - .01 + g * half * s[1] - 0.02 * abs(ln[1]), 0],
                [c[0] + .01 + g * half * s[0] + 0.02 * abs(ln[0]), c[1] + .01 + g * half * s[1] + 0.02 * abs(ln[1]), z],
                "guard") for g in (-1, 1)]
    for g in (-1, 1):                               # wider above the floor, to step through
        way = [[c[0] + g * h * s[0], c[1] + g * h * s[1], q] for h, q in ((half, z - 0.02), (wide, z + 0.15), (wide, z + A("ladder_top")))]
        lad += [_bar(p, q, 0.018, "guard") for p, q in zip(way, way[1:])]
    nr = max(1, round(z / A("rung")))
    lad += [_bar([c[0] - s[0] * (half - .008), c[1] - s[1] * (half - .008), z * g / nr],
                 [c[0] + s[0] * (half - .008), c[1] + s[1] * (half - .008), z * g / nr], 0.011, "guard") for g in range(1, nr + 1)]
    for zz in (z - 0.08, z + A("rail") - 0.1):      # held at the frame and at the guard rail
        for g in (-1, 1):
            h = half if zz < z else wide
            p = [lp[0] - ln[0] * 0.03 + g * h * s[0], lp[1] - ln[1] * 0.03 + g * h * s[1]]
            lad.append(_bar([*p, zz], [c[0] + g * h * s[0], c[1] + g * h * s[1], zz], 0.012, "guard"))
    part("ladder, bolted", lad)
    g0 = [lp[q] - ln[q] * 0.03 - s[q] * (wide + 0.01) for q in (0, 1)]
    g1 = [lp[q] - ln[q] * 0.03 + s[q] * (wide + 0.01) for q in (0, 1)]
    part("self-closing gate at the ladder", [_bar([*g0, h], [*g1, h], 0.014, "wheel") for h in (top, mid)])
    count("ladder", z + A("ladder_top"))
    lo = [min(lp[q], c[q]) - s[q] * wide - 0.03 for q in (0, 1)]
    hi = [max(lp[q], c[q]) + s[q] * wide + 0.03 for q in (0, 1)]
    solid.append(([*lo, 0], [*hi, z + A("ladder_top")]))
    valves = []
    for v, h, far in zip(group, f["above"], f["far"]):
        v["platform"], v["above_floor"] = mark, round(h, 2)
        valves.append({"line": v["tag"], "item": v.get("item_tag"), "type": v.get("vtype"), "size": v["size"],
                       "above_floor": round(h, 2), "reach": round(far, 2)})
    return {"mark": mark, "removable": True, "floor_el": z, "rect": [x0, y0, x1, y1],
            "size": [round(x1 - x0, 2), round(y1 - y0, 2)], "on": on, "valves": valves, "posts": f["posts"][0],
            "open_edge": round(float(max(0, around - length - A("ladder_flare") - 0.3)), 2), "qty": qty, "parts": parts, "solid": solid}


def add(m, options):
    """Give the model its platforms: m.platforms. options: stems that each valve may have, {id(valve): [direction, ...]}."""
    m.platforms = []
    for v in targets(m):                            # often it is enough to turn the stem to the side
        low = [s for s in options.get(id(v), []) if operator(v, s)[0][2] <= S.RULES["handwheel_max_el"]]
        if low:
            v["stem"] = [int(k) for k in low[0]]
    want = targets(m)
    groups = []
    for v in want:
        got = _search(m, [v], options)
        groups.append([[v], got])
    merged = True
    while merged:                                   # one platform for two where that costs less than two with two ladders
        merged, best = False, None
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                if groups[i][1] is None and groups[j][1] is None:
                    continue
                d = min(math.dist(operator(a)[3], operator(b)[3]) for a in groups[i][0] for b in groups[j][0])
                if d > 7:
                    continue
                key = (frozenset(id(v) for v in groups[i][0] + groups[j][0]))
                if key not in options.setdefault("_tried", {}):
                    options["_tried"][key] = _search(m, groups[i][0] + groups[j][0], options)
                got = options["_tried"][key]
                if got and (gain := sum(g[1][0] if g[1] else 50 for g in (groups[i], groups[j])) - got[0]) > 0 and (best is None or gain > best[0]):
                    best = (gain, i, j, got)
        if best:
            _, i, j, got = best
            groups[i] = [groups[i][0] + groups[j][0], got]
            del groups[j]
            merged = True
    groups.sort(key=lambda g: -len(g[0]))
    for vs, got in groups:
        if got is not None and m.platforms:         # with the platforms that stand by now
            got = _search(m, vs, options)
        if got is None:
            for v in vs:
                v["platform"] = None
            continue
        for v, s in zip(vs, got[1]["stems"]):
            v["stem"] = [int(round(q)) for q in s]
        if got[1].get("ring"):
            m.platforms += rings.floors(len(m.platforms) + 1, got[1], vs)
            continue
        m.platforms.append(_build(f"PF-{len(m.platforms) + 1:02d}", got[1], vs))
    return m.platforms


def rows(platforms):
    """Material take-off of the platforms: (mark, description, quantity, unit)."""
    text = {"grating": ("floor grating 30 mm", "m2"), "frame": ("channel frame 100 mm (assumed)", "m"),
            "posts": ("posts (section assumed)", "m"), "anchors": ("anchor bolts of the posts", "pc"),
            "bracing": ("bracing of the posts (assumed)", "m"), "brackets": ("brackets with clips, bolted", "pc"), "rail": ("guard rail with midrail and toe plate", "m"),
            "ring_brackets": ("brackets on the shell, each with 2 clips for the vessel maker to weld on", "pc"),
            "ladder": ("fixed ladder", "m"), "cage": ("ladder cage", "m")}
    return [(p["mark"], "removable platform: " + text[k][0], q, text[k][1]) for p in platforms for k, q in p["qty"].items()]
