"""STEP AP214 writer (ISO 10303-214) with exact B-rep solids, no CAD kernel needed.

Solids: cylinder, cone frustum, solid of revolution, drilled plate, 90 degree torus segment (elbow), torus, hexagon,
box. Each solid is a
MANIFOLD_SOLID_BREP with analytic surfaces (CYLINDRICAL / CONICAL / TOROIDAL / PLANE) and
circle / line edges; solids are grouped in products (one per line or equipment item) under one
assembly and coloured with AP214 presentation styles. Units: millimetres.
"""
import datetime as _dt
import math

from .shapes import dress


def _v(a):
    return [float(x) for x in a]


def _sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def _add(a, b, s=1.0):
    return [a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a):
    L = math.sqrt(_dot(a, a))
    return [a[0] / L, a[1] / L, a[2] / L] if L > 1e-12 else [0.0, 0.0, 1.0]


def _perp(u):
    t = [1.0, 0.0, 0.0] if abs(u[0]) < 0.9 else [0.0, 1.0, 0.0]
    return _norm(_cross(u, t))


def _f(x):
    s = f"{x:.6f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


_Q = "''"


def hole_centres(o, u, holes):
    """Centres of a circle of holes about o in the plane across u, the first half a pitch from the direction ref."""
    x = _norm(_v(holes["ref"]))
    y = _cross(_norm(u), x)
    n, R = holes["n"], holes["bc"] / 2
    return [_add(_add(o, x, R * math.cos(2 * math.pi * (i + 0.5) / n)), y, R * math.sin(2 * math.pi * (i + 0.5) / n))
            for i in range(n)]


class StepWriter:
    def __init__(self, scale=1000.0):
        """scale: input length unit -> mm (1000 when the model is in metres)."""
        self.k = scale
        self.ents = []
        self.groups = []                    # (name, [solid ids], colour)
        self._cur = None
        self.styled = []
        self._colours = {}
        self.body_files, self.bodies = {}, {}       # CAD models used as they are (cad.py)

    # ------------------------------------------------------------ low level
    def e(self, text):
        self.ents.append(text)
        return len(self.ents)

    def pt(self, p):
        p = [c * self.k for c in p]
        return self.e(f"CARTESIAN_POINT('',({_f(p[0])},{_f(p[1])},{_f(p[2])}))")

    def dr(self, d):
        d = _norm(d)
        return self.e(f"DIRECTION('',({_f(d[0])},{_f(d[1])},{_f(d[2])}))")

    def ax2(self, p, z, x):
        return self.e(f"AXIS2_PLACEMENT_3D('',#{self.pt(p)},#{self.dr(z)},#{self.dr(x)})")

    def vertex(self, p):
        return self.e(f"VERTEX_POINT('',#{self.pt(p)})")

    def circle(self, c, axis, ref, r):
        return self.e(f"CIRCLE('',#{self.ax2(c, axis, ref)},{_f(r * self.k)})")

    def line(self, p, d):
        vec = self.e(f"VECTOR('',#{self.dr(d)},1.)")
        return self.e(f"LINE('',#{self.pt(p)},#{vec})")

    def edge(self, v1, v2, curve, sense=True):
        return self.e(f"EDGE_CURVE('',#{v1},#{v2},#{curve},{'.T.' if sense else '.F.'})")

    def oe(self, edge, orient=True):
        return self.e(f"ORIENTED_EDGE('',*,*,#{edge},{'.T.' if orient else '.F.'})")

    def face(self, oedges, surface, same=True, outer=True):
        loop = self.e("EDGE_LOOP('',(" + ",".join(f"#{x}" for x in oedges) + "))")
        kind = "FACE_OUTER_BOUND" if outer else "FACE_BOUND"
        b = self.e(f"{kind}('',#{loop},.T.)")
        return self.e(f"ADVANCED_FACE('',(#{b}),#{surface},{'.T.' if same else '.F.'})")

    def plane(self, p, n, x):
        return self.e(f"PLANE('',#{self.ax2(p, n, x)})")

    def solid(self, faces, name=""):
        sh = self.e("CLOSED_SHELL('',(" + ",".join(f"#{x}" for x in faces) + "))")
        s = self.e(f"MANIFOLD_SOLID_BREP('{_esc(name)}',#{sh})")
        if self._cur is not None:
            self._cur[1].append(s)
        return s

    # ------------------------------------------------------------ groups
    def group(self, name, colour=(0.6, 0.6, 0.6)):
        self._cur = (name, [], colour)
        self.groups.append(self._cur)

    # ------------------------------------------------------------ solids
    def cylinder(self, p0, p1, r, name=""):
        p0, p1 = _v(p0), _v(p1)
        if r <= 0 or math.dist(p0, p1) < 1e-6:
            return None
        return self.cone(p0, p1, r, r, name)

    def cone(self, p0, p1, r0, r1, name=""):
        """Frustum from p0 (radius r0) to p1 (radius r1); a cylinder when r0 == r1."""
        p0, p1 = _v(p0), _v(p1)
        L = math.dist(p0, p1)
        if L < 1e-6 or max(r0, r1) <= 0:
            return None
        if r1 < r0 - 1e-9:                  # place at the small end, axis towards the big end
            p0, p1, r0, r1 = p1, p0, r1, r0
        u = _norm(_sub(p1, p0))
        x = _perp(u)
        r0 = max(r0, 1e-4)
        va, vb = self.vertex(_add(p0, x, r0)), self.vertex(_add(p1, x, r1))
        c0 = self.circle(p0, u, x, r0)
        c1 = self.circle(p1, u, x, r1)
        e0 = self.edge(va, va, c0)
        e1 = self.edge(vb, vb, c1)
        seam = self.edge(va, vb, self.line(_add(p0, x, r0), _sub(_add(p1, x, r1), _add(p0, x, r0))))
        if abs(r1 - r0) < 1e-9:
            surf = self.e(f"CYLINDRICAL_SURFACE('',#{self.ax2(p0, u, x)},{_f(r0 * self.k)})")
        else:
            ang = math.atan((r1 - r0) / L)
            surf = self.e(f"CONICAL_SURFACE('',#{self.ax2(p0, u, x)},{_f(r0 * self.k)},{_f(ang)})")
        side = self.face([self.oe(e0, True), self.oe(seam, True), self.oe(e1, False),
                          self.oe(seam, False)], surf)
        bottom = self.face([self.oe(e0, False)], self.plane(p0, [-c for c in u], x))
        top = self.face([self.oe(e1, True)], self.plane(p1, u, x))
        return self.solid([side, bottom, top], name)

    def elbow(self, ep1, cp, ep2, r, name=""):
        """90 degree torus segment: ends ep1, ep2, corner (centre point) cp, tube radius r."""
        ep1, cp, ep2 = _v(ep1), _v(cp), _v(ep2)
        u_in = _norm(_sub(cp, ep1))
        u_out = _norm(_sub(ep2, cp))
        A = math.dist(ep1, cp)
        if A < 1e-6 or r <= 0:
            return None
        C = _add(ep1, u_out, A)             # centre of curvature
        ax = _norm(_sub(ep1, C))            # = -u_out
        ay = _norm(_sub(ep2, C))            # = u_in
        z = _norm(_cross(ax, ay))
        R = A
        r = min(r, R * 0.999)
        tor = self.e(f"TOROIDAL_SURFACE('',#{self.ax2(C, z, ax)},{_f(R * self.k)},{_f(r * self.k)})")
        v1 = self.vertex(_add(ep1, ax, r))
        v2 = self.vertex(_add(ep2, ay, r))
        c1 = self.circle(ep1, ay, ax, r)          # tube circle at the start (axis = tangent)
        c2 = self.circle(ep2, [-c for c in ax], ay, r)
        e1 = self.edge(v1, v1, c1)
        e2 = self.edge(v2, v2, c2)
        arc = self.circle(C, z, ax, R + r)        # outer seam from start to end
        seam = self.edge(v1, v2, arc)
        side = self.face([self.oe(e1, True), self.oe(seam, True), self.oe(e2, False),
                          self.oe(seam, False)], tor)
        cap1 = self.face([self.oe(e1, False)], self.plane(ep1, [-c for c in ay], ax))
        cap2 = self.face([self.oe(e2, True)], self.plane(ep2, [-c for c in ax], ay))
        return self.solid([side, cap1, cap2], name)

    def box(self, c, size, xdir=(1, 0, 0), zdir=(0, 0, 1), name=""):
        """Box centred at c with size (along x, y, z of the local frame)."""
        c = _v(c)
        X, Z = _norm(_v(xdir)), _norm(_v(zdir))
        Y = _norm(_cross(Z, X))
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        if min(hx, hy, hz) <= 0:
            return None
        P = {}
        for i in (0, 1):
            for j in (0, 1):
                for k in (0, 1):
                    p = _add(_add(_add(c, X, (2 * i - 1) * hx), Y, (2 * j - 1) * hy), Z, (2 * k - 1) * hz)
                    P[(i, j, k)] = (p, self.vertex(p))
        E = {}

        def edge(a, b):
            if (b, a) in E:
                return E[(b, a)], False
            if (a, b) not in E:
                pa, pb = P[a][0], P[b][0]
                E[(a, b)] = self.edge(P[a][1], P[b][1], self.line(pa, _sub(pb, pa)))
            return E[(a, b)], True
        faces = []
        # each face: 4 corners counter-clockwise seen from outside, outward normal
        quads = [([(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], [-c for c in Z]),
                 ([(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], Z),
                 ([(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], [-c for c in Y]),
                 ([(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)], Y),
                 ([(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)], [-c for c in X]),
                 ([(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)], X)]
        for q, n in quads:
            oes = []
            for a, b in zip(q, q[1:] + q[:1]):
                ed, fwd = edge(a, b)
                oes.append(self.oe(ed, fwd))
            xref = _norm(_sub(P[q[1]][0], P[q[0]][0]))
            faces.append(self.face(oes, self.plane(P[q[0]][0], n, xref)))
        return self.solid(faces, name)

    def face_holes(self, outer, inner, surface):
        """Plane face with an outer loop and holes; each loop is one oriented circle."""
        bs = [self.e(f"{'FACE_BOUND' if i else 'FACE_OUTER_BOUND'}('',#{self.e(f'EDGE_LOOP({_Q},(#{o}))')},.T.)")
              for i, o in enumerate([outer] + inner)]
        return self.e("ADVANCED_FACE('',(" + ",".join(f"#{b}" for b in bs) + f"),#{surface},.T.)")

    def _side(self, o, u, x, h0, r0, h1, r1, v0, e0, v1, e1, hole=False):
        """Cylinder or cone face between two circles; hole: the material is outside."""
        p0, p1 = _add(o, u, h0), _add(o, u, h1)
        a, b = _add(p0, x, r0), _add(p1, x, r1)
        seam = self.edge(v0, v1, self.line(a, _sub(b, a)))
        if abs(r1 - r0) < 1e-9:
            surf = self.e(f"CYLINDRICAL_SURFACE('',#{self.ax2(p0, u, x)},{_f(r0 * self.k)})")
        else:                                       # placed at the small end, its axis towards the big one
            ang = math.atan(abs(r1 - r0) / (h1 - h0))
            p, z, r = (p0, u, r0) if r1 > r0 else (p1, [-c for c in u], r1)
            surf = self.e(f"CONICAL_SURFACE('',#{self.ax2(p, z, x)},{_f(r * self.k)},{ang:.12f})")
        if hole:
            return self.face([self.oe(e0, False), self.oe(seam, True), self.oe(e1, True), self.oe(seam, False)], surf,
                             same=False)
        return self.face([self.oe(e0, True), self.oe(seam, True), self.oe(e1, False), self.oe(seam, False)], surf)

    def revolve(self, o, u, pts, name=""):
        """Solid of revolution about o + u: pts = [(height, radius)] upwards; two points at one height are a shoulder."""
        o, u = _v(o), _norm(_v(u))
        q = []
        for h, r in pts:
            r = max(r, 5e-4)
            if q and h < q[-1][0] + 1e-6:
                h = q[-1][0]
                if abs(r - q[-1][1]) < 1e-6:
                    continue
                if len(q) > 1 and q[-2][0] == h:    # a third point at this height
                    q.pop()
            q.append((h, r))
        while len(q) > 1 and q[1][0] == q[0][0]:
            q.pop(0)
        while len(q) > 1 and q[-2][0] == q[-1][0]:
            q.pop()
        if len(q) < 2:
            return None
        x = _perp(u)
        V = [self.vertex(_add(_add(o, u, h), x, r)) for h, r in q]
        E = [self.edge(v, v, self.circle(_add(o, u, h), u, x, r)) for v, (h, r) in zip(V, q)]
        down = [-c for c in u]
        faces = [self.face([self.oe(E[0], False)], self.plane(_add(o, u, q[0][0]), down, x))]
        for i, ((h0, r0), (h1, r1)) in enumerate(zip(q, q[1:])):
            if h1 > h0:
                faces.append(self._side(o, u, x, h0, r0, h1, r1, V[i], E[i], V[i + 1], E[i + 1]))
                continue
            low, high = self.oe(E[i], True), self.oe(E[i + 1], False)
            faces.append(self.face_holes(low, [high], self.plane(_add(o, u, h0), u, x)) if r0 > r1 else
                         self.face_holes(high, [low], self.plane(_add(o, u, h0), down, x)))
        faces.append(self.face([self.oe(E[-1], True)], self.plane(_add(o, u, q[-1][0]), u, x)))
        return self.solid(faces, name)

    def drilled(self, a, b, r, holes, name=""):
        """Round plate from a to b with a circle of holes {n, d, bc, ref} that straddle the direction ref."""
        a, b = _v(a), _v(b)
        t = math.dist(a, b)
        u = _norm(_sub(b, a))
        x = _norm(_v(holes["ref"]))

        def ends(o, rad):
            v = [self.vertex(_add(_add(o, u, h), x, rad)) for h in (0, t)]
            return v, [self.edge(w, w, self.circle(_add(o, u, h), u, x, rad)) for w, h in zip(v, (0, t))]
        V, E = ends(a, r)
        faces = [self._side(a, u, x, 0, r, t, r, V[0], E[0], V[1], E[1])]
        low, high = [], []
        for c in hole_centres(a, u, holes):
            v, e = ends(c, holes["d"] / 2)
            faces.append(self._side(c, u, x, 0, holes["d"] / 2, t, holes["d"] / 2, v[0], e[0], v[1], e[1], hole=True))
            low.append(self.oe(e[0], True))
            high.append(self.oe(e[1], False))
        faces.append(self.face_holes(self.oe(E[0], False), low, self.plane(a, [-c for c in u], x)))
        faces.append(self.face_holes(self.oe(E[1], True), high, self.plane(b, u, x)))
        return self.solid(faces, name)

    def turned(self, o, u, pts, name=""):
        """Solid of revolution about o + u of a closed section [(height, radius)], counter-clockwise, off the axis."""
        o, u = _v(o), _norm(_v(u))
        q = [p for p, n in zip(pts, pts[1:] + pts[:1]) if math.dist(p, n) > 1e-6]
        x = _perp(u)
        down = [-c for c in u]
        V = [self.vertex(_add(_add(o, u, h), x, r)) for h, r in q]
        E = [self.edge(v, v, self.circle(_add(o, u, h), u, x, r)) for v, (h, r) in zip(V, q)]
        faces = []
        for i, (h0, r0) in enumerate(q):
            j = (i + 1) % len(q)
            h1, r1 = q[j]
            if abs(h1 - h0) < 1e-7:                 # flat ring: on the far end the section runs outwards
                far = r1 > r0
                big, small = (E[j], E[i]) if far else (E[i], E[j])
                faces.append(self.face_holes(self.oe(big, far), [self.oe(small, not far)],
                                             self.plane(_add(o, u, h0), u if far else down, x)))
            elif h1 > h0:                           # inside
                faces.append(self._side(o, u, x, h0, r0, h1, r1, V[i], E[i], V[j], E[j], hole=True))
            else:
                faces.append(self._side(o, u, x, h1, r1, h0, r0, V[j], E[j], V[i], E[i]))
        return self.solid(faces, name)

    def plate(self, o, x, y, t, holes, R=None, p=None, name=""):
        """Plate of thickness t along x cross y; outline a circle R or a polygon p, holes [(x, y, radius)]."""
        o, x, y = _v(o), _norm(_v(x)), _norm(_v(y))
        u = _cross(x, y)
        down = [-c for c in u]
        at = lambda a, b, h=0.0: _add(_add(_add(o, x, a), y, b), u, h)

        def rim(a, b, r):
            v = [self.vertex(at(a + r, b, h)) for h in (0, t)]
            return v, [self.edge(w, w, self.circle(at(a, b, h), u, x, r)) for w, h in zip(v, (0, t))]
        faces, low, high = [], [], []
        if R:
            v, e = rim(0, 0, R)
            faces.append(self._side(o, u, x, 0, R, t, R, v[0], e[0], v[1], e[1]))
            low.append([self.oe(e[0], False)])
            high.append([self.oe(e[1], True)])
        else:
            n = len(p)
            P = [[at(a, b, h) for a, b in p] for h in (0, t)]
            V = [[self.vertex(c) for c in q] for q in P]
            E = [[self.edge(V[k][i], V[k][(i + 1) % n], self.line(P[k][i], _sub(P[k][(i + 1) % n], P[k][i])))
                  for i in range(n)] for k in (0, 1)]
            up = [self.edge(V[0][i], V[1][i], self.line(P[0][i], u)) for i in range(n)]
            for i in range(n):
                j = (i + 1) % n
                d = _norm(_sub(P[0][j], P[0][i]))
                faces.append(self.face([self.oe(E[0][i], True), self.oe(up[j], True), self.oe(E[1][i], False),
                                        self.oe(up[i], False)], self.plane(P[0][i], _cross(d, u), d)))
            low.append([self.oe(c, False) for c in reversed(E[0])])
            high.append([self.oe(c, True) for c in E[1]])
        for a, b, r in holes:
            v, e = rim(a, b, r)
            faces.append(self._side(at(a, b), u, x, 0, r, t, r, v[0], e[0], v[1], e[1], hole=True))
            low.append([self.oe(e[0], True)])
            high.append([self.oe(e[1], False)])
        for loops, surf in ((low, self.plane(o, down, x)), (high, self.plane(_add(o, u, t), u, x))):
            bs = []
            for i, q in enumerate(loops):
                loop = self.e("EDGE_LOOP('',(" + ",".join(f"#{c}" for c in q) + "))")
                bs.append(self.e(f"{'FACE_BOUND' if i else 'FACE_OUTER_BOUND'}('',#{loop},.T.)"))
            faces.append(self.e("ADVANCED_FACE('',(" + ",".join(f"#{b}" for b in bs) + f"),#{surf},.T.)"))
        return self.solid(faces, name)

    def loft(self, s, name="", n=12):
        """Round section along a path (pumpbody.py), as flat triangles between sections of n corners."""
        w, P = _norm(_v(s["w"])), []
        for c, t, r in zip(s["c"], s["t"], s["r"]):
            y = _cross(_norm(_v(t)), w)
            P.append([_add(_add(_v(c), w, r * math.cos(2 * math.pi * j / n)), y, r * math.sin(2 * math.pi * j / n)) for j in range(n)])
        V, E = [[self.vertex(p) for p in q] for q in P], {}

        def edge(a, b):                             # oriented edge from corner a to corner b
            if (b, a) in E:
                return self.oe(E[b, a], False)
            if (a, b) not in E:
                p, q = P[a[0]][a[1]], P[b[0]][b[1]]
                E[a, b] = self.edge(V[a[0]][a[1]], V[b[0]][b[1]], self.line(p, _sub(q, p)))
            return self.oe(E[a, b], True)

        def flat(q):
            p = [P[i][j] for i, j in q]
            x = _sub(p[1], p[0])
            return self.face([edge(a, b) for a, b in zip(q, q[1:] + q[:1])], self.plane(p[0], _cross(x, _sub(p[2], p[0])), x))
        faces = [flat([(0, j) for j in reversed(range(n))]), flat([(len(P) - 1, j) for j in range(n)])]
        for i in range(len(P) - 1):
            for j in range(n):
                k = (j + 1) % n
                faces += [flat([(i, j), (i, k), (i + 1, k)]), flat([(i, j), (i + 1, k), (i + 1, j)])]
        return self.solid(faces, name)

    def ring(self, c, u, R, r, name=""):
        """Whole torus."""
        c, u = _v(c), _norm(_v(u))
        x = _perp(u)
        y = _cross(u, x)
        v = self.vertex(_add(c, x, R + r))
        big = self.edge(v, v, self.circle(c, u, x, R + r))
        small = self.edge(v, v, self.circle(_add(c, x, R), [-k for k in y], x, r))
        surf = self.e(f"TOROIDAL_SURFACE('',#{self.ax2(c, u, x)},{_f(R * self.k)},{_f(r * self.k)})")
        return self.solid([self.face([self.oe(big, True), self.oe(small, True), self.oe(big, False),
                                      self.oe(small, False)], surf)], name)

    def hexagon(self, o, u, x, flats, h, name=""):
        """Hexagon nut of height h from o along u."""
        o, u, x = _v(o), _norm(_v(u)), _norm(_v(x))
        y = _cross(u, x)
        R = flats / math.sqrt(3)
        P = [[_add(_add(_add(o, u, z), x, R * math.cos(math.pi / 3 * i)), y, R * math.sin(math.pi / 3 * i))
              for i in range(6)] for z in (0, h)]
        V = [[self.vertex(p) for p in q] for q in P]
        E = [[self.edge(V[k][i], V[k][(i + 1) % 6], self.line(P[k][i], _sub(P[k][(i + 1) % 6], P[k][i])))
              for i in range(6)] for k in (0, 1)]
        up = [self.edge(V[0][i], V[1][i], self.line(P[0][i], u)) for i in range(6)]
        faces = [self.face([self.oe(e, False) for e in reversed(E[0])], self.plane(o, [-c for c in u], x)),
                 self.face([self.oe(e, True) for e in E[1]], self.plane(_add(o, u, h), u, x))]
        for i in range(6):
            j = (i + 1) % 6
            side = _norm(_sub(P[0][j], P[0][i]))
            faces.append(self.face([self.oe(E[0][i], True), self.oe(up[j], True), self.oe(E[1][i], False),
                                    self.oe(up[i], False)], self.plane(P[0][i], _cross(side, u), side)))
        return self.solid(faces, name)

    def shape(self, s, name=""):
        """One solid of shapes.py; a set of bolts is one solid for every stud and nut."""
        k = s["k"]
        if k == "lathe":
            self.revolve(s["o"], s["u"], s["p"], name)
        elif k == "disc":
            self.drilled(s["a"], s["b"], s["r"], s["h"], name)
        elif k == "ring":
            self.ring(s["c"], s["u"], s["R"], s["r"], name)
        elif k == "box":
            self.box(s["c"], s["s"], s["x"], s["z"], name)
        elif k == "turn":
            self.turned(s["o"], s["u"], s["p"], name)
        elif k == "plate":
            self.plate(s["o"], s["x"], s["y"], s["t"], s["h"], s.get("R"), s.get("p"), name)
        elif k == "mesh":
            if s["j"] == 0:                         # the exact solids stand for all colours of the part
                from . import cad
                cad.solids(self, self.body_files[s["b"]], s["i"], s, _esc(name))
        elif k == "loft":
            self.loft(s, name)
        elif k == "tubes":
            u, x, y = (_v(s[c]) for c in "uxy")
            for a, b in s["at"]:
                o = _add(_add(_v(s["o"]), x, a), y, b)
                if s["ri"]:
                    self.turned(o, u, [(s["x0"], s["ri"]), (s["x1"], s["ri"]), (s["x1"], s["r"]), (s["x0"], s["r"])], name)
                else:
                    self.cylinder(_add(o, u, s["x0"]), _add(o, u, s["x1"]), s["r"], name)
        elif k == "bolts" and not s.get("lite"):
            a, b, d = _v(s["a"]), _v(s["b"]), s["d"]
            u, grip = _norm(_sub(b, a)), math.dist(a, b)
            for c in hole_centres(a, u, s["h"]):
                over = (s["s"] - grip) / 2
                self.revolve(c, u, [(-over, d / 2), (grip + over, d / 2)], name + " stud")
                for z in (-d, grip):
                    self.hexagon(_add(c, u, z), u, s["h"]["ref"], 1.5 * d + 0.003, d, name + " nut")

    # ------------------------------------------------------------ file
    def write(self, path, name="model", author="", org=""):
        body = list(self.ents)
        n = len(body)

        def add(t):
            body.append(t)
            return len(body)
        ctxa = add("APPLICATION_CONTEXT('automotive design')")
        add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,#{ctxa})")
        pctx = add(f"PRODUCT_CONTEXT('',#{ctxa},'mechanical')")
        pdctx = add(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{ctxa},'design')")
        mm = add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
        rad = add("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
        sr = add("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
        unc = add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-03),#{mm},'distance_accuracy_value','')")
        gctx = add(f"(GEOMETRIC_REPRESENTATION_CONTEXT(3)GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{unc}))"
                   f"GLOBAL_UNIT_ASSIGNED_CONTEXT((#{mm},#{rad},#{sr}))REPRESENTATION_CONTEXT('Context3D','3D'))")

        def origin():
            p = add("CARTESIAN_POINT('',(0.,0.,0.))")
            z = add("DIRECTION('',(0.,0.,1.))")
            x = add("DIRECTION('',(1.,0.,0.))")
            return add(f"AXIS2_PLACEMENT_3D('',#{p},#{z},#{x})")

        def product(nm):
            pr = add(f"PRODUCT('{_esc(nm)}','{_esc(nm)}','',(#{pctx}))")
            add(f"PRODUCT_RELATED_PRODUCT_CATEGORY('part',$,(#{pr}))")
            pf = add(f"PRODUCT_DEFINITION_FORMATION('','',#{pr})")
            pd = add(f"PRODUCT_DEFINITION('design','',#{pf},#{pdctx})")
            return pd
        root_pd = product(name)
        root_ax = origin()
        root_sr = add(f"SHAPE_REPRESENTATION('',(#{root_ax}),#{gctx})")
        root_pds = add(f"PRODUCT_DEFINITION_SHAPE('','',#{root_pd})")
        add(f"SHAPE_DEFINITION_REPRESENTATION(#{root_pds},#{root_sr})")
        styled = []
        for i, (gname, solids, col) in enumerate(self.groups, 1):
            if not solids:
                continue
            pd = product(gname)
            ax = origin()
            rep = add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('{_esc(gname)}',(#{ax}," +
                      ",".join(f"#{s}" for s in solids) + f"),#{gctx})")
            pds = add(f"PRODUCT_DEFINITION_SHAPE('','',#{pd})")
            add(f"SHAPE_DEFINITION_REPRESENTATION(#{pds},#{rep})")
            nauo = add(f"NEXT_ASSEMBLY_USAGE_OCCURRENCE('{i}','{_esc(gname)}','',#{root_pd},#{pd},$)")
            npds = add(f"PRODUCT_DEFINITION_SHAPE('','',#{nauo})")
            idt = add(f"ITEM_DEFINED_TRANSFORMATION('','',#{ax},#{root_ax})")
            rr = add(f"(REPRESENTATION_RELATIONSHIP('','',#{rep},#{root_sr})"
                     f"REPRESENTATION_RELATIONSHIP_WITH_TRANSFORMATION(#{idt})SHAPE_REPRESENTATION_RELATIONSHIP())")
            add(f"CONTEXT_DEPENDENT_SHAPE_REPRESENTATION(#{rr},#{npds})")
            # colour
            r_, g_, b_ = col
            rgb = add(f"COLOUR_RGB('',{_f(r_)},{_f(g_)},{_f(b_)})")
            fac = add(f"FILL_AREA_STYLE_COLOUR('',#{rgb})")
            fas = add(f"FILL_AREA_STYLE('',(#{fac}))")
            ssf = add(f"SURFACE_STYLE_FILL_AREA(#{fas})")
            sss = add(f"SURFACE_SIDE_STYLE('',(#{ssf}))")
            ssu = add(f"SURFACE_STYLE_USAGE(.BOTH.,#{sss})")
            psa = add(f"PRESENTATION_STYLE_ASSIGNMENT((#{ssu}))")
            for s in solids:
                styled.append(add(f"STYLED_ITEM('color',(#{psa}),#{s})"))
        if styled:
            add("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION('',(" +
                ",".join(f"#{s}" for s in styled) + f"),#{gctx})")
        now = _dt.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        head = ["ISO-10303-21;", "HEADER;",
                "FILE_DESCRIPTION(('3D piping model'),'2;1');",
                f"FILE_NAME('{_esc(name)}','{now}',('{_esc(author)}'),('{_esc(org)}'),"
                "'pid23d STEP writer','pid23d','');",
                "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));", "ENDSEC;", "DATA;"]
        with open(path, "w", encoding="ascii", errors="replace") as f:
            f.write("\n".join(head) + "\n")
            for i, t in enumerate(body, 1):
                f.write(f"#{i}={t};\n")
            f.write("ENDSEC;\nEND-ISO-10303-21;\n")
        return path


def _esc(s):
    return str(s).replace("'", "''").replace("\\", "/").encode("ascii", "replace").decode()


# ---------------------------------------------------------------- piping model -> STEP
SERVICE = [("FLG FL PRV FLR", (0.82, 0.33, 0.23)), ("LPS MPS HPS ST", (0.56, 0.27, 0.68)),
           ("LPC MPC COND", (0.61, 0.42, 0.70)), ("CWS CWR CW", (0.12, 0.62, 0.42)),
           ("HCD OD AD CD", (0.54, 0.42, 0.26)), ("FG NG G N IA PA", (0.85, 0.60, 0.09)),
           ("HO HM", (0.75, 0.22, 0.17))]
LIQUID = (0.18, 0.44, 0.69)
STEEL = (0.49, 0.53, 0.58)
VESSEL = (0.79, 0.83, 0.87)
# solids of flanges, valves and bolting: material -> (layer name, colour); see shapes.py
MATERIAL = {"flange": ("flanges", (0.56, 0.60, 0.65)), "bolt": ("bolting", (0.25, 0.27, 0.30)),
            "valve": ("valves", (0.42, 0.45, 0.50)), "wheel": ("handwheels", (0.75, 0.22, 0.17)),
            "actuator": ("actuators", (0.95, 0.76, 0.19)), "plate": ("plates", (0.93, 0.93, 0.93))}


def service_colour(tag):
    parts = (tag or "").split("-")
    c = parts[1] if len(parts) > 1 else ""
    for codes, col in SERVICE:
        if c in codes.split():
            return col
    return LIQUID


def add_component(w, c):
    """One piping component (pid23d / PCF component dict, metres) as solids."""
    t = c["type"]
    r = c.get("od", 0.06) / 2
    ep1, ep2 = c.get("ep1"), c.get("ep2")
    nm = f"{c.get('tag') or ''} {t}".strip()
    if t == "PIPE":
        w.cylinder(ep1, ep2, r, nm)
    elif t == "ELBOW" and c.get("cp"):
        w.elbow(ep1, c["cp"], ep2, r, nm)
    elif t == "TEE":
        w.cylinder(ep1, ep2, r * 1.02, nm)
        if c.get("bp"):
            w.cylinder(c["cp"], c["bp"], r * 0.98, nm + " branch")
    elif t == "OLET" and c.get("bp"):
        w.cylinder(c["cp"], c["bp"], 0.018, nm)
    elif t == "REDUCER":
        w.cone(ep1, ep2, r, c.get("od2", c.get("od", 0.06)) / 2, nm)
    elif t == "CAP":
        a = _v(ep1)
        b = _v(ep2) if ep2 else a
        if math.dist(a, b) < 1e-4:
            b = _add(a, [0, 0, -1], 0.03)
        w.cylinder(a, b, r * 1.05, nm)


def add_equipment(w, e):
    xs = [p[0] for p in e["footprint"]]
    ys = [p[1] for p in e["footprint"]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cx, cy, lx, ly = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    z0, z1 = e.get("base_el", 0.0), e["top_el"]
    t = e["type"]
    if t == "road":
        return
    drawn = e.get("vendor") or e.get("outside") or (t == "pump" and e.get("inside"))
    if drawn:
        own = [q["col"] for p in drawn["parts"] for q in p.get("shapes", ()) if q.get("col") and not q["j"]]
        if own and w._cur:                          # the colour of the maker's model, one for the whole equipment
            c = max(own, key=own.count)
            w._cur = w.groups[-1] = (*w._cur[:2], tuple(int(c[k:k + 2], 16) / 255 for k in (1, 3, 5)))
        for p in drawn["parts"]:
            if p.get("layer") == "mark" or p.get("illustrative") and p.get("layer") in ("inner", "sheet"):
                continue                            # an assumed inside is for the page only
            if p.get("shapes"):
                for q in p["shapes"]:
                    w.shape(q, f"{e['tag']} {p['name']}")
            elif p["shape"] == "box":
                w.box(p["c"], p["size"], name=f"{e['tag']} {p['name']}")
            elif p["shape"] == "cone":
                w.cone(p["a"], p["b"], p["r"], p["r2"], f"{e['tag']} {p['name']}")
            else:
                w.cylinder(p["a"], p["b"], p["r"], f"{e['tag']} {p['name']}")
        return
    if t == "rack":
        along = lx >= ly
        L = lx if along else ly
        bay = e.get("bay", 6.0)
        nb = max(1, round(L / bay))
        top = max(e["tiers"])
        for i in range(nb + 1):
            u = i / nb
            for s in (0, 1):
                px = x0 + u * lx if along else (x1 if s else x0)
                py = (y1 if s else y0) if along else y0 + u * ly
                w.box([px, py, top / 2], (0.3, 0.3, top), name=f"{e['tag']} column")
            for tz in e["tiers"]:
                px = x0 + u * lx if along else cx
                py = cy if along else y0 + u * ly
                w.box([px, py, tz - 0.15], (0.25, ly, 0.3) if along else (lx, 0.25, 0.3),
                      name=f"{e['tag']} beam")
        for tz in e["tiers"]:
            for s in (0, 1):
                if along:
                    w.box([cx, y1 if s else y0, tz - 0.15], (lx, 0.2, 0.3), name=f"{e['tag']} stringer")
                else:
                    w.box([x1 if s else x0, cy, tz - 0.15], (0.2, ly, 0.3), name=f"{e['tag']} stringer")
        return
    if t in ("horizontal_vessel", "heat_exchanger"):
        along = lx >= ly
        D = z1 - z0
        r = D / 2
        L = (lx if along else ly) - D * 0.5
        zc = (z0 + z1) / 2
        a = [cx - L / 2, cy, zc] if along else [cx, cy - L / 2, zc]
        b = [cx + L / 2, cy, zc] if along else [cx, cy + L / 2, zc]
        u = [1, 0, 0] if along else [0, 1, 0]
        w.cylinder(a, b, r, e["tag"] + " shell")
        w.cone(_add(a, u, -D * 0.25), a, r * 0.55, r, e["tag"] + " head")
        w.cone(b, _add(b, u, D * 0.25), r, r * 0.55, e["tag"] + " head")
        if z0 > 0.05 and not e.get("frame"):
            for f in (-0.3, 0.3):
                p = _add([cx, cy, z0 / 2], u, f * L)
                w.box(p, (0.3, D * 0.8, z0) if along else (D * 0.8, 0.3, z0), name=e["tag"] + " saddle")
        return
    if t in ("vertical_vessel", "column", "tank", "scrubber", "silo", "stack"):
        r = min(lx, ly) / 2
        w.cylinder([cx, cy, z0], [cx, cy, z1], r, e["tag"] + " shell")
        if z0 > 0.05:
            w.cylinder([cx, cy, z0 - e["frame"]["gap"] if e.get("frame") else 0], [cx, cy, z0], r * 0.95, e["tag"] + " skirt")
        return
    w.box([cx, cy, (z0 + z1) / 2], (lx, ly, z1 - z0), name=e["tag"])


def model_to_step(model, path, name="piping", equipment=True):
    """model: pid23d *_3d_model.json dict (metres)."""
    model = dress(model)
    w = StepWriter(scale=1000.0)
    w.body_files = {k: b["file"] for k, b in (model.get("bodies") or {}).items()}
    if equipment:
        for e in model.get("equipment", []):
            if e["type"] == "road":
                continue
            w.group(e["tag"], STEEL if e["type"] == "rack" else VESSEL)
            add_equipment(w, e)
            if e.get("frame"):
                w.group(e["tag"] + " STRUCTURE", STEEL)
                for p in e["frame"]["parts"]:
                    w.box(p["c"], p["size"], name=f"{e['tag']} {p['name']}")
        w.group("NOZZLES", VESSEL)
        pumps = {e["tag"] for e in model.get("equipment", []) if e["type"] == "pump"}
        for n in model.get("nozzles", []):
            d, stub = n["dir"], 0.01 if n["equipment"] in pumps else 0.15           # a pump has necks of its own
            from .standards import od_m, size_in
            r = od_m(size_in(n.get("size"), 4)) / 2 + 0.005
            w.cylinder([n["E"] - d[0] * stub, n["N"] - d[1] * stub, n["EL"] - d[2] * stub],
                       [n["E"], n["N"], n["EL"]], r, f"{n['equipment']}.{n['id']}")
            for q in n.get("shapes", []):
                w.shape(q, f"{n['equipment']}.{n['id']} flange")
    by_line = {}
    for c in model["components"]:
        by_line.setdefault(c.get("tag") or "untagged", []).append(c)
    for tag, cs in by_line.items():
        w.group(tag, service_colour(tag))
        for c in cs:
            if not c.get("shapes"):
                add_component(w, c)
        for mat, (layer, colour) in MATERIAL.items():
            w.group(f"{tag} {layer}", colour)
            for c in cs:
                for q in c.get("shapes") or []:
                    if q["m"] == mat:
                        w.shape(q, f"{c.get('item_tag') or tag} {c.get('vtype') or ''} {c['type']}".replace("  ", " "))
    if model.get("supports"):
        w.group("SUPPORTS", STEEL)
        for s in model["supports"]:
            p = s["at"]
            if s.get("shapes"):
                for q in s["shapes"]:
                    w.shape(q, s["type"])
                continue
            from .standards import od_m
            r = od_m(s["size"]) / 2
            w.box([p[0], p[1], p[2] - r - 0.05], (0.25, 0.25, 0.1), name="support shoe")
            if "rack" not in s["type"]:
                h = p[2] - r - 0.1
                if h > 0.05:
                    w.box([p[0], p[1], h / 2], (0.15, 0.15, h), name="support post")
    for p in model.get("platforms") or []:
        for layer, mats, colour in (("steel", ("steel", "bolt"), STEEL), ("grating", ("grate",), (0.62, 0.66, 0.70)),
                                    ("rails and ladder", ("guard", "wheel"), (0.89, 0.70, 0.24))):
            w.group(f"{p['mark']} REMOVABLE PLATFORM {layer}", colour)
            for q in p["parts"]:
                for s in q["shapes"]:
                    if s["m"] in mats:
                        w.shape(s, f"{p['mark']} {q['name']}")
    proj = model.get("project", {})
    return w.write(path, name, org=proj.get("company", ""))
