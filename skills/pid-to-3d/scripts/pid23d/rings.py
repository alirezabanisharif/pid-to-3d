"""Platforms on a column or a vertical vessel: segments of a ring carried by the shell.

Nobody stands a tower of posts beside a column. The floor is a segment round the shell, on brackets that are bolted to clips
of the vessel; the vessel maker welds the clips on, everything else can be taken away. A climb above ladder_landing is cut
into flights that are set off against each other, each with its own landing, and a flight above cage_from has a cage.
"""
import math

import numpy as np

from . import standards as S
from .envelope import VERTICAL, operator
from .router import Router

A = S.access
STEP = math.radians(5)
DEPTHS = (0.9, 1.05, 1.2, 1.35)


class Shell:
    """Vertical vessel that carries platforms, with its raster of the free space."""

    def __init__(self, e, sp, manways=()):
        x0, y0, x1, y1 = Router.bbox(e["footprint"])
        self.e, self.sp, self.manways = e, sp, manways
        self.c = ((x0 + x1) / 2, (y0 + y1) / 2)
        self.r = min(x1 - x0, y1 - y0) / 2
        self.ri = self.r + A("gap") + 0.05
        self.lo, self.hi = e.get("bottom_el", e["base_el"]) + 0.6, e["top_el"] - self.r / 2 - 0.1      # below its head
        self.n = round(2 * math.pi / STEP)
        self.cache = {}

    def taken(self, pts, z0, z1, grow=0.0):
        """For each point (.., 2): does something stand there between z0 and z1? Outside the raster counts as taken."""
        B = self.sp.plan(z0, z1, grow)
        i = np.floor((pts[..., 0] - self.sp.o[0]) / 0.05 + 1e-9).astype(int)
        j = np.floor((pts[..., 1] - self.sp.o[1]) / 0.05 + 1e-9).astype(int)
        ok = (i >= 0) & (j >= 0) & (i < B.shape[0]) & (j < B.shape[1])
        out = np.ones(i.shape, bool)
        out[ok] = B[i[ok], j[ok]]
        return out

    def free(self, z, depth):
        """Steps of the circle over which a floor at z has room, with the head room above it."""
        key = (round(z, 2), depth)
        if key not in self.cache:
            a = (np.arange(self.n)[:, None, None] + np.linspace(0, 1, 5)[None, :, None]) * STEP
            line = np.linspace(self.ri + 0.02, self.ri + depth, 28)
            rho = line[None, None, :]
            pts = np.stack([self.c[0] + rho * np.cos(a), self.c[1] + rho * np.sin(a)], -1)
            floor = ~self.taken(pts, z - A("floor_depth"), z + 0.15, A("gap")).any(axis=(1, 2))
            # a nozzle or a valve may stand over the floor as long as one passes beside it
            head = self.taken(pts, z + 0.15, z + A("headroom"), 0.0).any(axis=1)
            need = math.ceil(A("passage") / (line[1] - line[0]))
            wide = np.array([any(not h[q:q + need].any() for q in (0, len(h) - need)) for h in head])
            self.cache[key] = floor & wide
        return self.cache[key]

    def sector(self, z, depth, i, j):
        """Is every step from i to j (any whole numbers, i < j) free?"""
        f = self.free(z, depth)
        return j - i < self.n - 6 and all(f[k % self.n] for k in range(i, j))

    def ladder_free(self, k, s, rho, z0, z1):
        """Room for a ladder beyond the end of a floor at step k, on its side s, from z0 up to z1 and the head room over it."""
        key = ("ladder", round(rho, 3))
        dz = 0.25
        if key not in self.cache:
            phi = np.arange(self.n) * STEP
            t = np.linspace(0.03, A("ladder_back") + A("ladder_front"), 21)[None, None, None, :]
            w = np.linspace(-A("ladder_side"), A("ladder_side"), 17)[None, None, :, None]
            c, q = np.cos(phi)[:, None, None, None], np.sin(phi)[:, None, None, None]
            side = np.array([-1, 1])[None, :, None, None]
            pts = np.stack([self.c[0] + c * (rho + w) - q * side * t, self.c[1] + q * (rho + w) + c * side * t], -1)
            top = math.ceil((self.e["top_el"] + 2.5) / dz)
            hit = [self.taken(pts, max(g * dz, 0.02), (g + 1) * dz).any(axis=(2, 3)) for g in range(top)]
            self.cache[key] = np.concatenate([np.zeros((1, self.n, 2), int), np.cumsum(hit, axis=0)])
        C = self.cache[key]
        g0, g1 = int((z0 + 0.05) / dz), min(math.ceil((z1 + A("headroom")) / dz), len(C) - 1)
        i = 0 if s < 0 else 1
        return C[g1, k % self.n, i] == C[g0, k % self.n, i]

    def dist(self, p, i, j, depth):
        """Plan distance of a point to the floor from step i to step j."""
        d, a = math.hypot(p[0] - self.c[0], p[1] - self.c[1]), math.atan2(p[1] - self.c[1], p[0] - self.c[0])
        lo, hi = i * STEP, j * STEP
        a = lo + (a - lo) % (2 * math.pi)
        if a <= hi:
            return max(self.ri - d, d - self.ri - depth, 0.0)
        best = 9.0
        for e in (lo, hi):
            u = (math.cos(e), math.sin(e))
            k = min(max((p[0] - self.c[0]) * u[0] + (p[1] - self.c[1]) * u[1], self.ri), self.ri + depth)
            best = min(best, math.hypot(p[0] - self.c[0] - u[0] * k, p[1] - self.c[1] - u[1] * k))
        return best


def shell_of(m, group, sp):
    """The vertical vessel at which all handwheels of the group stand, or None."""
    for e in m.ri["equipment"]:
        if e["type"] not in VERTICAL or e["type"] == "tank":
            continue
        ways = []
        for n in m.ri["nozzles"]:
            if n["equipment"] == e["tag"] and n.get("service") in ("manway", "manhole") and abs(n["dir"][2]) < 0.1:
                ways.append((math.atan2(n["dir"][1], n["dir"][0]), n["EL"], n["id"]))
        sh = Shell(e, sp, ways)
        if all(math.dist(operator(v)[3][:2], sh.c) < sh.ri + 1.35 + 0.9 and operator(v)[3][2] < e["top_el"] + 2.2 for v in group):
            return sh
    return None


def flights(sh, z, depth, i, j, s, budget):
    """Ladder from the end of the floor i..j at z (s = +1: its end j, -1: its end i) down to grade:
    [(floor, i, j, side)] of the landings, or None. A landing goes on round the shell, or back under the floor above it."""
    budget[0] -= 1
    if budget[0] < 0:
        return None
    k0, rho = (j if s > 0 else i), ladder_rho(sh, depth)
    top = A("ladder_landing")
    if z <= top and sh.ladder_free(k0, s, rho, 0.0, z):
        return []
    n = math.ceil(z / top - 1e-9)
    if n < 2:
        n = 2
    foot = math.atan2(A("ladder_back") + 0.62, rho)             # where one stands before the ladder
    want = z - z / n
    levels = np.arange(max(z - top, A("headroom") + 0.3), min(z - A("headroom") - 0.3, (n - 1) * top) + 1e-6, 0.2)
    order = []
    for z2 in levels:
        for ang, el, _ in sh.manways:
            if 0.6 <= el - z2 <= 1.2:                           # a landing that also serves the manway
                order.append((abs(z2 - el + 0.9) - 9, z2, ang))
        order.append((abs(z2 - want), z2, None))
    for _, z2, ang in sorted(order, key=lambda q: q[0]):
        z2 = round(float(z2), 2)
        if not sh.lo <= z2 <= sh.hi:
            continue
        reach_ = math.ceil(foot / STEP) + 1
        spans = []
        if ang is None:
            spans += [(k0, k0 + s * (reach_ + extra), s) for extra in (0, 1, 2, 3, 5, 7)]
            if depth >= 1.3:                                    # back under the floor above, past the ladder
                spans += [(k0 + s * reach_, k0 - s * back, -s) for back in (3, 5, 7, 9)]
        else:                                                   # the landing has to reach the manway
            half = math.ceil(0.45 / (sh.ri + depth / 2) / STEP)
            a = k0 + (round(ang / STEP) - k0 + sh.n // 2) % sh.n - sh.n // 2
            lo, hi = min(a - half, k0, k0 + s * reach_), max(a + half, k0, k0 + s * reach_)
            past = lo < k0 if s > 0 else hi > k0
            if depth >= 1.3 or not past:
                spans += [(lo, hi, 1), (hi, lo, -1)] if depth >= 1.3 else [(lo, hi, 1) if s > 0 else (hi, lo, -1)]
        for a, b, s2 in spans:
            a, b = min(a, b), max(a, b)
            if not sh.sector(z2, depth, a, b) or not sh.ladder_free(k0, s, rho, z2, z):
                continue
            rest = flights(sh, z2, depth, a, b, s2, budget)
            if rest is not None:
                return [(z2, a, b, s2)] + rest
    return None


def ladder_rho(sh, depth):
    """Distance of the middle of the ladders from the axis: outside, so that one passes them on a deep landing."""
    return sh.ri + (depth - 0.33 if depth >= 1.3 else depth / 2)


def search(m, sh, group, options, heights, reach):
    """(cost, plan) of the cheapest ring platform for the valves, or None. heights(v, n) and reach(v) as in platforms."""
    import itertools
    own = [[int(q) for q in operator(v)[1].round()] for v in group]
    picks = itertools.islice(itertools.product(*[[o] + [s for s in options.get(id(v), []) if s != o] for v, o in zip(group, own)]), 256)
    from .platforms import overhang
    reaches = [reach(v) for v in group]
    cands = []
    for pick in picks:
        ops = [operator(v, s) for v, s in zip(group, pick)]
        W = [o[0].tolist() for o in ops]
        H = [heights(v, n) for v, (_, n, _, _) in zip(group, ops)]
        lo = max([w[2] - h[1] for w, h in zip(W, H)] + [sh.lo, 2.5])
        hi = min([w[2] - h[0] for w, h in zip(W, H)] + [sh.hi])
        over = [b for v, s in zip(group, pick) for b in overhang(v, s)]
        for z in np.arange(math.ceil(lo * 20 - 1e-6) / 20, hi + 1e-6, 0.05):
            z = round(float(z), 2)
            high = sum(abs(w[2] - z - h[2][0]) + (0 if h[2][1] <= w[2] - z <= h[2][2] else 1) for w, h in zip(W, H))
            for depth in DEPTHS:
                f = sh.free(z, depth).copy()
                mid = sh.ri + depth / 2
                for a, b in over:                               # a handwheel over the floor leaves a passage beside it
                    if b[2] < z or a[2] > z + A("headroom"):
                        continue
                    near = math.hypot(*[max(a[q] - sh.c[q], sh.c[q] - b[q], 0) for q in (0, 1)])
                    far = max(math.hypot(x - sh.c[0], y - sh.c[1]) for x in (a[0], b[0]) for y in (a[1], b[1]))
                    if max(near - sh.ri, sh.ri + depth - far) >= A("passage") or near > sh.ri + depth:
                        continue
                    for k in range(sh.n):
                        p = [sh.c[q] + mid * (math.cos, math.sin)[q]((k + .5) * STEP) for q in (0, 1)]
                        if all(a[q] - 0.1 < p[q] < b[q] + 0.1 for q in (0, 1)):
                            f[k] = False
                short = math.ceil(max(1.2, A("platform_length")) / mid / STEP)
                aim = round(math.atan2(sum(w[1] for w in W) / len(W) - sh.c[1], sum(w[0] for w in W) / len(W) - sh.c[0]) / STEP)
                for L in range(short, min(sh.n - 8, short + 20)):
                    for i in range(aim - L - 12, aim + 13):
                        if not all(f[k % sh.n] for k in range(i, i + L)):
                            continue
                        far = [sh.dist(w, i, i + L, depth) for w in W]
                        if any(q > r for q, r in zip(far, reaches)):
                            continue
                        cands.append((0.6 * L * STEP * mid * depth + high + sum(far) + 0.3 * abs(i + L / 2 - aim) * STEP, z, depth, i, i + L, pick, far))
    cands.sort(key=lambda c: c[0])
    best, budget, tried = None, [6000], 0
    for cost, z, depth, i, j, pick, far in cands:
        if budget[0] < 0 or tried > 1200 or (best and cost > best[0]):
            break
        tried += 1
        over = [b for v, s in zip(group, pick) for b in overhang(v, s)]
        for s in (1, -1):
            phi = (j if s > 0 else i) * STEP
            p = [sh.c[q] + ladder_rho(sh, depth) * (math.cos, math.sin)[q](phi - s * 0.3) for q in (0, 1)]
            if any(b[2] > z and a[2] < z + 2.1 and math.hypot(*[max(a[q] - p[q], p[q] - b[q], 0) for q in (0, 1)]) < 0.3 for a, b in over):
                continue
            way = flights(sh, z, depth, i, j, s, budget)
            if way is None:
                continue
            serves = [w for w in sh.manways if any(0.6 <= w[1] - q[0] <= 1.2 and q[1] * STEP - 1e-6 <= q[1] * STEP + (w[0] - q[1] * STEP) % (2 * math.pi)
                                                   <= q[2] * STEP for q in way)]
            total = cost + 2.0 * len(way) - 6.0 * len(serves)
            if best is None or total < best[0]:
                ops = [operator(v, q) for v, q in zip(group, pick)]
                best = (total, {"ring": sh, "z": z, "depth": depth, "i": i, "j": j, "s": s, "stems": pick, "way": way, "over": over,
                                "far": far, "above": [float(o[0][2] - z) for o in ops]})
    return best and (best[0] + 6, best[1])


# ---------------------------------------------------------------- what is built
def _poly(pts, z, t, m):
    return {"k": "plate", "o": [0.0, 0.0, round(z, 4)], "x": [1.0, 0.0, 0.0], "y": [0.0, 1.0, 0.0], "t": t, "h": [], "m": m,
            "p": [[round(float(x), 4), round(float(y), 4)] for x, y in pts]}


def floors(mark0, f, group):
    """The platform at the valves and the landings below it, top first, as platform records."""
    sh, out = f["ring"], []
    levels = [(f["z"], f["i"], f["j"], f["s"])] + f["way"]
    for k, (z, i, j, s) in enumerate(levels):
        below = levels[k + 1][0] if k + 1 < len(levels) else 0.0
        out.append(_floor(f"PF-{mark0 + k:02d}", sh, z, f["depth"], i, j, s, below, f["over"] if not k else [],
                          came=levels[k - 1][2 if s > 0 else 1] if k else None))
    for v, h, far in zip(group, f["above"], f["far"]):
        v["platform"], v["above_floor"] = out[0]["mark"], round(h, 2)
        out[0]["valves"].append({"line": v["tag"], "item": v.get("item_tag"), "type": v.get("vtype"), "size": v["size"],
                                 "above_floor": round(h, 2), "reach": round(far, 2)})
    for p in out[1:]:
        ways = [w[2] for w in sh.manways if 0.6 <= w[1] - p["floor_el"] <= 1.2 and (w[0] - p["ring"]["a"]) % (2 * math.pi) <= p["ring"]["b"] - p["ring"]["a"]]
        p["use"] = f"landing of the ladder to {out[0]['mark']}" + (f", manway {ways[0]}" if ways else "")
    return out


def _floor(mark, sh, z, depth, i, j, s, below, over, came=None):
    from .platforms import _bar, _box
    cx, cy = sh.c
    a, b, r0, r1 = i * STEP, j * STEP, sh.ri, sh.ri + depth
    at = lambda rho, phi, h: [cx + rho * math.cos(phi), cy + rho * math.sin(phi), h]
    n = max(2, j - i)
    arc = [a + (b - a) * k / n for k in range(n + 1)]
    band = lambda p, q: [at(q, t, 0)[:2] for t in arc] + [at(p, t, 0)[:2] for t in reversed(arc)]
    parts, qty = [], {}

    def count(what, v):
        qty[what] = round(float(qty.get(what, 0) + v), 2)
    t, D, zb = 0.03, A("floor_depth"), z - A("floor_depth")
    parts.append({"name": "grating", "shapes": [_poly(band(r0, r1), z - t, t, "grate")]})
    count("grating", (r1 * r1 - r0 * r0) / 2 * (b - a))
    # channels rolled along both edges, and radial ones over the brackets
    frame = [_poly(band(r0, r0 + 0.05), zb, D - t, "steel"), _poly(band(r1 - 0.05, r1), zb, D - t, "steel")]
    mid = (r0 + r1) / 2
    k = max(1, math.ceil((b - a) * r1 / A("bracket_span") - 1e-6))
    inset = 0.10 / mid
    arms = [a + inset + (b - a - 2 * inset) * q / k for q in range(k + 1)]

    def radial(phi, p, q, half, h0, h1, mat="steel"):
        u, v = (math.cos(phi), math.sin(phi)), (-math.sin(phi), math.cos(phi))
        c = [cx + u[0] * (p + q) / 2, cy + u[1] * (p + q) / 2, (h0 + h1) / 2]
        return {"k": "box", "c": c, "s": [q - p, 2 * half, h1 - h0], "x": [*u, 0.0], "z": [0.0, 0.0, 1.0], "m": mat}
    ends = [a + 0.025 / mid, b - 0.025 / mid]
    frame += [radial(phi, r0 + 0.05, r1 - 0.05, 0.025, zb, z - t) for phi in sorted(ends + arms[1:-1])]
    parts.append({"name": "channel frame, bolted", "shapes": frame})
    count("frame", (r0 + r1) * (b - a) + depth * (len(arms)))
    br, l = [], r1 - 0.06 - sh.r
    clips, bolts = [], []
    foot = max(zb - 0.1 - max(0.5, l * 0.9), sh.lo - 0.5)
    for phi in arms:
        clips += [radial(phi, sh.r - 0.005, sh.r + 0.03, 0.07, zb - 0.16, zb - 0.01), radial(phi, sh.r - 0.005, sh.r + 0.03, 0.07, foot - 0.08, foot + 0.1)]
        br += [radial(phi, sh.r + 0.03, r1 - 0.06, 0.04, zb - 0.09, zb), _bar(at(sh.r + 0.035, phi, foot), at(sh.r + l * 0.85, phi, zb - 0.1), 0.035, "steel")]
        for h in (zb - 0.13, foot + 0.07):
            bolts += [_bar(at(sh.r + 0.03, phi + g * 0.045 / sh.r, h), at(sh.r + 0.055, phi + g * 0.045 / sh.r, h), 0.01, "bolt") for g in (-1, 1)]
        count("ring_brackets", 1)
    parts += [{"name": f"clips welded to {sh.e['tag']} by the vessel maker", "shapes": clips},
              {"name": "brackets, bolted to the clips", "shapes": br}, {"name": "bracket bolts", "shapes": bolts}]
    # rails: round the outside and over both ends, open at the ladder that goes down and where a valve or a pipe stands
    tube, top, half = A("rail_tube") / 2, z + A("rail") - A("rail_tube") / 2, z + A("midrail")
    rho = ladder_rho(sh, depth)
    wide = A("ladder_flare") / 2 + 0.03
    busy = lambda p, up: sh.taken(np.array([p[:2]]), z + 0.02, z + up, 0.03)[0] or any(
        q[0] - .08 < p[0] < v[0] + .08 and q[1] - .08 < p[1] < v[1] + .08 and q[2] < z + up + .08 and v[2] > z for q, v in over)
    open_end, other = (b, a) if s > 0 else (a, b)
    e = 0.03
    sides = [[at(r1 - e, a + e / r1 + (b - a - 2 * e / r1) * q / n, 0) for q in range(n + 1)]]
    cut = lambda phi, p, q, inward: [[at(p, phi, 0)[w] + inward * e * (-math.sin(phi), math.cos(phi))[w] if w < 2 else 0 for w in range(3)],
                                     [at(q, phi, 0)[w] + inward * e * (-math.sin(phi), math.cos(phi))[w] if w < 2 else 0 for w in range(3)]]
    sides.append(cut(other, r0 + e, r1 - e, 1 if other == a else -1))
    for p, q in ((r0 + e, rho - wide), (rho + wide, r1 - e)):
        if q - p > 0.08:
            sides.append(cut(open_end, p, q, 1 if open_end == a else -1))
    rails, toes, length, full = [], [], 0.0, 0.0
    for way in sides:
        fine = []
        for p, q in zip(way, way[1:]):
            m = max(1, math.ceil(math.dist(p, q) / 0.06))
            fine += [[p[w] + (q[w] - p[w]) * g / m for w in range(3)] for g in range(m)]
        fine.append(way[-1])
        full += sum(math.dist(p, q) for p, q in zip(fine, fine[1:]))
        for up, h in ((A("rail"), top), (A("midrail") + tube, half), (A("toeboard"), None)):
            run = []
            for p in fine + [None]:
                if p is not None and not busy(p, up):
                    run.append(p)
                    continue
                if len(run) > 1:
                    L = sum(math.dist(x, y) for x, y in zip(run, run[1:]))
                    keep = [x for g, x in enumerate(run) if g in (0, len(run) - 1) or any(math.dist(x, y) < 1e-6 for y in way)]
                    if h is None:
                        for x, y in zip(keep, keep[1:]):
                            d = math.dist(x, y)
                            if d > 0.02:
                                u = [(y[w] - x[w]) / d for w in (0, 1)]
                                toes.append({"k": "box", "c": [(x[0] + y[0]) / 2, (x[1] + y[1]) / 2, z + A("toeboard") / 2 + 0.002],
                                             "s": [d, 0.006, A("toeboard") - 0.004], "x": [*u, 0.0], "z": [0.0, 0.0, 1.0], "m": "guard"})
                    elif L > 0.1:
                        rails += [_bar([*x[:2], h], [*y[:2], h], tube, "guard") for x, y in zip(keep, keep[1:]) if math.dist(x, y) > 0.02]
                        if h == top:
                            length += L
                            m = max(1, math.ceil(L / A("rail_posts") - 1e-6))
                            for g in range(m + 1):
                                x = run[min(len(run) - 1, round(g * (len(run) - 1) / m))]
                                rails.append(_bar([*x[:2], z], [*x[:2], h], tube, "guard"))
                run = []
    parts += [{"name": "guard rails, bolted", "shapes": rails}, {"name": "toe plates", "shapes": toes}]
    count("rail", length)
    parts += _ladder(sh, z, below, open_end, s, rho, count)
    solid = []
    for k in range(i, j):
        q = np.array([at(p, x, 0)[:2] for p in (r0, r1) for x in (k * STEP, (k + 1) * STEP)])
        solid.append(([*q.min(0).tolist(), zb], [*q.max(0).tolist(), z + A("rail")]))
    q = np.array([[at(rho + w, open_end, 0)[g] + s * d * (-math.sin(open_end), math.cos(open_end))[g] for g in (0, 1)]
                  for w in (-0.36, 0.36) for d in (0.15, 0.96)])
    solid.append(([*q.min(0).tolist(), below], [*q.max(0).tolist(), z + A("ladder_top")]))
    box = np.array([at(p, x, 0)[:2] for p in (r0, r1) for x in arc])
    return {"mark": mark, "removable": True, "floor_el": z, "rect": [round(float(q), 3) for q in (*box.min(0), *box.max(0))],
            "ring": {"c": [round(cx, 4), round(cy, 4)], "r0": round(r0, 4), "r1": round(r1, 4), "a": round(a, 5), "b": round(b, 5)},
            "size": [round((b - a) * mid, 2), round(depth, 2)], "on": f"{len(arms)} brackets on the shell of {sh.e['tag']}",
            "valves": [], "posts": "ring", "flight": round(z - below, 2), "ladder_from": round(below, 2),
            "open_edge": round(max(0.0, full - length - 0.15), 2), "qty": qty, "parts": parts, "solid": solid}


def _ladder(sh, z, z0, phi, s, rho, count):
    """One flight, from z0 up through the end phi of the floor at z, with its cage and its gate."""
    from .platforms import _bar
    R, T = (math.cos(phi), math.sin(phi)), (-math.sin(phi) * s, math.cos(phi) * s)
    at = lambda w, t, h: [sh.c[0] + R[0] * (rho + w) + T[0] * t, sh.c[1] + R[1] * (rho + w) + T[1] * t, h]
    half, wide, back, up = A("ladder_width") / 2 + 0.02, A("ladder_flare") / 2 + 0.02, A("ladder_back"), z + A("ladder_top")
    lad = []
    for g in (-1, 1):
        lad.append({"k": "box", "c": at(g * half, back, (z0 + z) / 2), "s": [0.02, 0.04, z - z0], "x": [*R, 0.0], "z": [0.0, 0.0, 1.0], "m": "guard"})
        way = [at(g * half, back, z - 0.02), at(g * wide, back, z + 0.15), at(g * wide, back, up)]
        lad += [_bar(p, q, 0.018, "guard") for p, q in zip(way, way[1:])]
        for h, w in ((z - 0.08, half), (z + A("rail") - 0.1, wide)):
            lad.append(_bar(at(g * w, -0.02, h), at(g * w, back, h), 0.012, "guard"))
    n = max(1, round((z - z0) / A("rung")))
    lad += [_bar(at(-half + .008, back, z0 + (z - z0) * k / n), at(half - .008, back, z0 + (z - z0) * k / n), 0.011, "guard") for k in range(1, n + 1)]
    count("ladder", up - z0)
    out = [{"name": "ladder, bolted", "shapes": lad},
           {"name": "self-closing gate at the ladder", "shapes": [_bar(at(-wide, -0.03, h), at(wide, -0.03, h), 0.014, "wheel")
                                                                  for h in (z + A("rail") - A("rail_tube") / 2, z + A("midrail"))]}]
    if z - z0 >= A("cage_from"):
        low, D = z0 + A("cage_start"), A("cage_size")
        m = max(1, math.ceil((up - low) / A("cage_hoops") - 1e-6))
        # a hoop: from one stile round the back of the climber to the other
        bow = [(-wide, 0.0), (-D / 2, 0.15)] + [(-D / 2 * math.cos(q), D / 2 + D / 2 * math.sin(q)) for q in np.linspace(0, math.pi, 9)] + [(D / 2, 0.15), (wide, 0.0)]
        cage = []
        for k in range(m + 1):
            h = low + (up - low) * k / m
            cage += [_bar(at(*(p[0], back + p[1]), h), at(*(q[0], back + q[1]), h), 0.01, "guard") for p, q in zip(bow, bow[1:])]
        cage += [_bar(at(p[0], back + p[1], low), at(p[0], back + p[1], up), 0.008, "guard") for p in bow[2:-2:2]]
        out.append({"name": "ladder cage, bolted", "shapes": cage})
        count("cage", up - low)
    return out
