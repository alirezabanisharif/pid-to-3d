"""Orthogonal 3D pipe routing on a grid (A*), rack-preferred, elbow-penalised.

Built on the stage-2 router of pid-layout-3d-iso, extended for P&ID-driven piping:

* every terminal leaves its nozzle straight for a required length (room for the
  valves and fittings the P&ID puts there, and 5 D before a pump suction);
* between two bends there is room for both elbows, and between a bend and a tee for the elbow and
  the tee;
* a nozzle that points between E and N is left straight, then up or down; from there the line is
  orthogonal;
* a branch is routed to the nearest free point of the line it joins and meets it
  at right angles (a tee), never inside another terminal's valve zone or at a bend;
* equipment (with clearance), rack columns and steel, road headroom and the pipes
  already routed (with their outside diameter and insulation) are obstacles;
* running along a rack tier is cheap, so long lines go to the rack; walkways and
  bundle-pull areas at grade are expensive.
"""
import heapq
import math

import numpy as np

STEP_XY, STEP_Z, Z0 = 0.5, 0.5, 0.25
DIRS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
HEADROOM_ROAD = 5.0
HEADROOM_ACCESS = 2.2
PULL_HEIGHT = 3.0
NEAR = 0.5
WALK_FACTOR = 3.0           # a level run lower than head height, away from the equipment
CLIMB_FACTOR = 4.0          # a pump suction that rises towards the pump: a pocket for gas
LANE_FACTOR = 0.35
SOFT_FACTOR = 5.0
ALOFT_FACTOR = 1.6          # higher than the racks and not beside the tall vessel that could carry the pipe
BESIDE = 1.0                # m from the shell: still carried by it
BEND = 2.5
SKEW = 6                    # direction "index" of a nozzle that points between E and N
CLEAR = 0.35


def dir_index(d):
    t = tuple(int(round(v)) for v in d)
    return DIRS.index(t) if t in DIRS else 4


class Router:
    def __init__(self, ri, extra_points=(), z_max=None):
        self.ri = ri
        eqs = ri["equipment"]
        (ox, oy), (w, h) = ri["plot"]["origin"], ri["plot"]["size"]
        top = max([e.get("top_el", 0) for e in eqs] + [8.0])
        z_max = z_max or top + 4.0
        pts = [(n["E"], n["N"], n["EL"]) for n in ri["nozzles"]] + list(extra_points)
        self.xs = _axis(np.arange(ox, ox + w + 1e-6, STEP_XY), [p[0] for p in pts])
        self.ys = _axis(np.arange(oy, oy + h + 1e-6, STEP_XY), [p[1] for p in pts])
        self.zs = _axis(np.arange(Z0, z_max + 1e-6, STEP_Z), [p[2] for p in pts if p[2] >= 0.1])
        shape = (len(self.xs), len(self.ys), len(self.zs))
        self.nx, self.ny, self.nz = shape
        self.solid = np.zeros(shape, bool)
        self.owner = np.full(shape, -1, np.int16)
        self.soft = np.full(shape, -1, np.int16)
        self.lane = np.zeros(shape, np.int8)
        self.pipe = np.full(shape, -1, np.int16)
        self.gap = np.full(shape, 9.0, np.float32)  # m from the nearest vessel or its saddles, for its own lines too
        self.eq_index = {e["tag"]: k for k, e in enumerate(eqs)}
        self.racks = [e for e in eqs if e["type"] == "rack"]
        self._build()
        self.aloft = self._aloft()
        self.near_eq = np.zeros(shape[:2], bool)    # over and right beside equipment nobody walks
        for e in eqs:
            if e["type"] not in ("rack", "road"):
                x0, y0, x1, y1 = self.bbox(e["footprint"])
                self.near_eq[self._box(x0 - NEAR, y0 - NEAR, x1 + NEAR, y1 + NEAR, 0, 0)[:2]] = True

    # ------------------------------------------------------------ grid helpers
    @staticmethod
    def _near(arr, v):
        i = int(np.searchsorted(arr, v))
        if i <= 0:
            return 0
        if i >= len(arr):
            return len(arr) - 1
        return i if abs(arr[i] - v) < abs(arr[i - 1] - v) else i - 1

    def node(self, p):
        return (self._near(self.xs, p[0]), self._near(self.ys, p[1]), self._near(self.zs, p[2]))

    def xyz(self, n):
        return (float(self.xs[n[0]]), float(self.ys[n[1]]), float(self.zs[n[2]]))

    @staticmethod
    def _span(arr, lo, hi):
        a = int(np.searchsorted(arr, lo - 1e-9, side="left"))
        b = int(np.searchsorted(arr, hi + 1e-9, side="right"))
        return slice(a, max(a, b))

    def _box(self, x0, y0, x1, y1, z0, z1):
        return self._span(self.xs, x0, x1), self._span(self.ys, y0, y1), self._span(self.zs, z0, z1)

    @staticmethod
    def bbox(poly):
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        return min(xs), min(ys), max(xs), max(ys)

    def _aloft(self):
        """Cells above the racks where nothing carries a pipe, on a plot with a tall vertical vessel: a line from its top
        comes down along the shell, not on a post of that height."""
        from .envelope import VERTICAL
        out = np.zeros(self.solid.shape, bool)
        level = max([max(r["tiers"]) for r in self.racks] + [6.0]) + 1.5
        tall = [e for e in self.ri["equipment"] if e["type"] in VERTICAL and e["top_el"] > level]
        if not tall:
            return out
        gx, gy = np.meshgrid(self.xs, self.ys, indexing="ij")
        for k, z in enumerate(self.zs):
            if z <= level:
                continue
            out[:, :, k] = True
            for e in tall:
                x0, y0, x1, y1 = self.bbox(e["footprint"])
                if z <= e["top_el"] + 1.5:
                    d = np.hypot(gx - (x0 + x1) / 2, gy - (y0 + y1) / 2) - min(x1 - x0, y1 - y0) / 2
                    out[:, :, k] &= d > BESIDE
        return out

    # ------------------------------------------------------------ obstacles
    def _build(self):
        for k, e in enumerate(self.ri["equipment"]):
            x0, y0, x1, y1 = self.bbox(e["footprint"])
            t = e["type"]
            if t == "road":
                sl = self._box(x0, y0, x1, y1, 0, HEADROOM_ROAD - 0.01)
                self.solid[sl] = True
                self.owner[sl] = -2
            elif t == "rack":
                self._rack(e)
            else:
                z_lo = max(0.0, e["base_el"] - CLEAR) if e.get("on_structure") else 0.0
                sl = self._box(x0 - CLEAR, y0 - CLEAR, x1 + CLEAR, y1 + CLEAR, z_lo,
                               e["top_el"] + CLEAR)
                rd = round_footprint(e)
                hit = np.ones(self.solid[sl].shape, bool)
                if rd:
                    gx, gy = np.meshgrid(self.xs[sl[0]], self.ys[sl[1]], indexing="ij")
                    hit &= (np.hypot(gx - rd[0], gy - rd[1]) <= rd[2] + CLEAR)[:, :, None]
                self.solid[sl] |= hit
                self.owner[sl] = np.where(hit, k, self.owner[sl])
                if e.get("access") and e.get("clearance", 0) > 0:
                    ax0, ay0, ax1, ay1 = self.bbox(e["access"])
                    sl = self._box(ax0, ay0, ax1, ay1, 0, HEADROOM_ACCESS)
                    self.soft[sl] = np.where(self.solid[sl], self.soft[sl], k)
                for z in e.get("keep_clear", []):
                    px0, py0, px1, py1 = self.bbox(z)
                    sl = self._box(px0, py0, px1, py1, 0, PULL_HEIGHT)
                    self.soft[sl] = np.where(self.solid[sl], self.soft[sl], k)

        from .envelope import LYING, VERTICAL, depth, solids
        for e in self.ri["equipment"]:
            if e["type"] not in LYING + VERTICAL:
                continue
            x0, y0, x1, y1 = self.bbox(e["footprint"])
            z = 0.0 if e.get("saddles") else e.get("base_el", 0.0) - 0.6
            sl = self._box(x0 - 0.6, y0 - 0.6, x1 + 0.6, y1 + 0.6, z, e["top_el"] + 0.6)
            P = np.stack(np.meshgrid(self.xs[sl[0]], self.ys[sl[1]], self.zs[sl[2]], indexing="ij"), axis=-1)
            for s in solids(e):
                if P.size:
                    self.gap[sl] = np.minimum(self.gap[sl], -depth(P.reshape(-1, 3), s).reshape(P.shape[:3]))
        from .structure import steel
        for _, lo, hi in steel(self.ri):
            sl = self._box(lo[0] - 0.2, lo[1] - 0.2, hi[0] + 0.2, hi[1] + 0.2, max(0.0, lo[2] - 0.2), hi[2] + 0.2)
            self.solid[sl] = True
            self.owner[sl] = -4

    def rack_geometry(self, e):
        x0, y0, x1, y1 = self.bbox(e["footprint"])
        along_x = (x1 - x0) >= (y1 - y0)
        nb = max(1, round(e["L"] / e.get("bay", 6.0)))
        cols = []
        for b in range(nb + 1):
            u = b / nb
            for side in (0, 1):
                cols.append((x0 + u * (x1 - x0), (y0, y1)[side]) if along_x
                            else ((x0, x1)[side], y0 + u * (y1 - y0)))
        return x0, y0, x1, y1, along_x, cols

    def _rack(self, e):
        x0, y0, x1, y1, along_x, cols = self.rack_geometry(e)
        top = max(e["tiers"])
        for cx, cy in cols:
            sl = self._box(cx - 0.3, cy - 0.3, cx + 0.3, cy + 0.3, 0, top + 0.2)
            self.solid[sl] = True
            self.owner[sl] = -4
        for t in e["tiers"]:
            sl = self._box(x0, y0, x1, y1, t - 0.3, t + 0.2)
            self.solid[sl] = True
            self.owner[sl] = -4
            sl = self._box(x0 + 0.4, y0 + 0.4, x1 - 0.4, y1 - 0.4, t + 0.5, t + 0.5)
            self.lane[sl] = 1 if along_x else 2

    # ------------------------------------------------------------ search
    def passable(self, n, owners, near_pts, clear=0.06):
        i, j, k = n
        if self.pipe[i, j, k] >= 0:
            if not near_pts or min(_man(self.xyz(n), p) for p in near_pts) > 0.6:
                return False
        if not self.solid[i, j, k]:
            return True
        if self.owner[i, j, k] in owners:
            d = min((_man(self.xyz(n), p) for p in near_pts), default=9.0)
            return d <= 3.0 and self.gap[i, j, k] >= (clear if d > 0.01 else 0.06)
        return False

    def search(self, start, d0, goals, owners, near_pts, max_pops=900000, min_leg=0.0, min_end=0.0, low=0.0,
               walk=0.0, rise=0, clear=0.06):
        """A* from `start` (leaving along d0) to any node in `goals`
        ({node: set of allowed arrival direction indices, or None for any}). `min_leg`: length
        between two bends; `min_end`: length between the last bend and the goal; `low`: elevation
        below which the pipe is too near grade; `walk`: elevation below which a level run blocks the
        way; `rise`: vertical direction (+1 / -1) to avoid; `clear`: from the centreline to the vessel it serves."""
        # plain Python values: reading single cells of numpy arrays is what a search spends its time on
        X, Y, Z = self.xs.tolist(), self.ys.tolist(), self.zs.tolist()
        nx, ny, nz = self.nx, self.ny, self.nz
        open_ = ((self.pipe < 0) & ~self.solid).tobytes()
        lane = self.lane.astype(np.uint8).tobytes()
        soft = ((self.soft >= 0) & ~np.isin(self.soft, list(owners))).tobytes()
        near_eq = self.near_eq.tobytes()
        aloft = self.aloft.tobytes()
        far = {}
        gpts = np.array([self.xyz(g) for g in goals])
        lo, hi = gpts.min(0).tolist(), gpts.max(0).tolist()

        def h(n):
            v = far.get(n)
            if v is None:
                v = far[n] = rest(n)
            return v

        def rest(n):
            x, y, z = X[n[0]], Y[n[1]], Z[n[2]]
            dx = max(lo[0] - x, 0, x - hi[0])
            dy = max(lo[1] - y, 0, y - hi[1])
            dz = max(lo[2] - z, 0, z - hi[2])
            return LANE_FACTOR * (dx + dy) + dz

        sd = dir_index(d0) if on_axis(d0) else SKEW
        best = {(start, sd): 0.0}
        came = {}
        heap = [(h(start), 0.0, start, sd)]
        pops = 0
        while heap:
            f, g, n, dp = heapq.heappop(heap)
            if g > best.get((n, dp), 1e18) + 1e-9:
                continue
            if n in goals and n != start:
                allowed = goals[n]
                if allowed is None or dp % 10 in allowed:
                    path = [n]
                    st = (n, dp)
                    while st in came:
                        st = came[st]
                        path.append(st[0])
                    return path[::-1]
            pops += 1
            if pops > max_pops:
                return None
            if dp >= 10:
                continue                            # a last leg too short to bend again
            for kd, (dx, dy, dz) in enumerate(DIRS):
                if kd ^ 1 == dp or (dp == SKEW and not dz):
                    continue
                # a bend is followed by the whole of its minimum leg in one move
                bend = kd != dp
                upright = dz and dz == rise
                c, run, p, m = g + (BEND if bend else 0.0), 0.0, n, n
                while True:
                    m = (p[0] + dx, p[1] + dy, p[2] + dz)
                    if not (0 <= m[0] < nx and 0 <= m[1] < ny and 0 <= m[2] < nz):
                        break
                    ij = m[0] * ny + m[1]
                    q = ij * nz + m[2]
                    if not open_[q] and not self.passable(m, owners, near_pts, clear):
                        break
                    step = abs(X[m[0]] - X[p[0]]) if dx else abs(Y[m[1]] - Y[p[1]]) if dy else abs(Z[m[2]] - Z[p[2]])
                    run += step
                    ln = lane[q]
                    if ln and ((ln == 1 and dx) or (ln == 2 and dy)):
                        step *= LANE_FACTOR
                    if soft[q] or Z[m[2]] < low:
                        step *= SOFT_FACTOR
                    elif not dz and Z[m[2]] < walk and not near_eq[ij]:
                        step *= WALK_FACTOR
                    elif upright:
                        step *= CLIMB_FACTOR
                    elif aloft[q]:
                        step *= ALOFT_FACTOR
                    c += step
                    full = not bend or run >= min_leg - 1e-6
                    if full or (m in goals and run >= min_end - 1e-6):
                        st = (m, kd if full else kd + 10)
                        if c < best.get(st, 1e18) - 1e-9:
                            best[st] = c
                            came[st] = (n, dp)
                            heapq.heappush(heap, (c + h(m), c, *st))
                    if full:
                        break
                    p = m
        return None

    def occupy(self, pts, od, idx, keep_free=()):
        """Mark the cells along an orthogonal polyline (with OD) as taken by line idx."""
        r = od / 2 + 0.3
        for p, q in zip(pts, pts[1:]):
            if not on_axis([b - a for a, b in zip(p, q)]):
                self._occupy_skew(p, q, r, idx, keep_free)
                continue
            n1, n2 = self.node(p), self.node(q)
            ax = [a for a in range(3) if n1[a] != n2[a]]
            ax = ax[0] if ax else 2
            lo, hi = sorted((n1[ax], n2[ax]))
            for t in range(lo, hi + 1):
                c = list(n1)
                c[ax] = t
                cxyz = self.xyz(c)
                if any(_man(cxyz, k) < 0.3 for k in keep_free):
                    continue
                others = [a for a in range(3) if a != ax]
                rng = [range(max(0, c[a] - 2), min((self.nx, self.ny, self.nz)[a], c[a] + 3))
                       for a in others]
                for u in rng[0]:
                    for v in rng[1]:
                        cc = list(c)
                        cc[others[0]], cc[others[1]] = u, v
                        d = math.dist(self.xyz(cc), cxyz)
                        if d <= r + 1e-6 and self.pipe[tuple(cc)] < 0:
                            self.pipe[tuple(cc)] = idx


    def _occupy_skew(self, p, q, r, idx, keep_free):
        sl = [self._span(ax, min(a, b) - r, max(a, b) + r) for ax, a, b in zip((self.xs, self.ys, self.zs), p, q)]
        G = np.stack(np.meshgrid(self.xs[sl[0]], self.ys[sl[1]], self.zs[sl[2]], indexing="ij"), -1)
        a, u = np.array(p, float), np.array(q, float) - np.array(p, float)
        t = np.clip(((G - a) @ u) / (u @ u), 0, 1)
        hit = np.linalg.norm(G - (a + t[..., None] * u), axis=-1) <= r + 1e-6
        for k in keep_free:
            hit &= np.abs(G - np.array(k)).sum(-1) >= 0.3
        cells = self.pipe[tuple(sl)]
        cells[hit & (cells < 0)] = idx


def round_footprint(e):
    """(x, y, radius) of a vertical vessel's footprint, None for other shapes."""
    pts = e["footprint"]
    if len(pts) < 8:
        return None
    x, y = (sum(p[i] for p in pts) / len(pts) for i in (0, 1))
    r = [math.hypot(p[0] - x, p[1] - y) for p in pts]
    return (x, y, max(r)) if max(r) - min(r) < 0.05 * max(r) else None


def on_axis(d):
    """True when the vector runs along E, N or up / down."""
    L = math.sqrt(sum(float(v) ** 2 for v in d))
    return L < 1e-9 or max(abs(float(v)) for v in d) / L > 0.99999


def _man(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])


def _axis(regular, extra, tol=0.04):
    """Grid lines: every nozzle / tie-in coordinate exactly, and the regular lines not beside one."""
    exact = sorted(set(round(float(v), 3) for v in extra))
    near = np.array(exact) if exact else np.array([np.inf])
    out = exact + [round(float(v), 3) for v in regular if np.min(np.abs(near - v)) > tol]
    return np.array(sorted(out))


def simplify(pts):
    """Make every segment axis-aligned and drop collinear / zero-length points."""
    out = [tuple(pts[0])]
    for q in pts[1:]:
        p = out[-1]
        diff = [abs(q[i] - p[i]) > 1e-6 for i in range(3)]
        if sum(diff) > 1:
            cur = list(p)
            for ax in (2, 0, 1):
                if diff[ax]:
                    cur[ax] = q[ax]
                    out.append(tuple(cur))
        else:
            out.append(tuple(q))
    res = [out[0]]
    for q in out[1:]:
        if math.dist(res[-1], q) < 1e-6:
            continue
        if len(res) >= 2:
            a, b = res[-2], res[-1]
            u = [b[i] - a[i] for i in range(3)]
            v = [q[i] - b[i] for i in range(3)]
            cr = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            if max(abs(c) for c in cr) < 1e-9 and sum(u[i] * v[i] for i in range(3)) > 0:
                res[-1] = q
                continue
        res.append(q)
    return res
