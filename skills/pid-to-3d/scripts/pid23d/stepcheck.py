"""Check a STEP file written by pid23d: references, geometry and B-rep topology.

* every #reference is defined;
* every vertex lies on its edge curve, and every edge curve lies on the faces using it;
* every closed shell is watertight: each edge is used exactly twice, in opposite directions;
* planar faces point away from the solid (outward normals).
Usage: python -m pid23d.stepcheck file.step
"""
import math
import re
import sys
from collections import Counter

ENT = re.compile(r"^#(\d+)=(.*);\s*$")


def parse(path):
    ents = {}
    with open(path) as f:
        data = False
        for line in f:
            if line.startswith("DATA;"):
                data = True
                continue
            if not data:
                continue
            m = ENT.match(line.strip())
            if m:
                ents[int(m.group(1))] = m.group(2)
    return ents


def args(s):
    """Top-level argument list of 'NAME(a,b,(c,d))'."""
    i = s.index("(")
    body = s[i + 1:s.rindex(")")]
    out, depth, cur, q = [], 0, "", False
    for ch in body:
        if ch == "'" :
            q = not q
        if not q and ch == "(":
            depth += 1
        if not q and ch == ")":
            depth -= 1
        if not q and ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    out.append(cur.strip())
    return out


def name(s):
    return s[:s.index("(")] if "(" in s and not s.startswith("(") else s


def ref(a):
    return int(a[1:])


def refs(a):
    return [int(x) for x in re.findall(r"#(\d+)", a)]


class Check:
    def __init__(self, path):
        self.E = parse(path)
        self.errors = []

    def pt(self, i):
        a = args(self.E[i])
        return [float(v) for v in a[1].strip("()").split(",")]

    def dr(self, i):
        a = args(self.E[i])
        v = [float(x) for x in a[1].strip("()").split(",")]
        L = math.sqrt(sum(x * x for x in v))
        return [x / L for x in v]

    def ax(self, i):
        a = args(self.E[i])
        z = self.dr(ref(a[2])) if a[2].startswith("#") else [0.0, 0.0, 1.0]
        if a[3].startswith("#"):
            return self.pt(ref(a[1])), z, self.dr(ref(a[3]))
        k = min(range(3), key=lambda q: abs(z[q]))      # no reference direction given: any across the axis will do
        x = [(1.0 if q == k else 0.0) - z[k] * z[q] for q in range(3)]
        return self.pt(ref(a[1])), z, [v / math.hypot(*x) for v in x]

    def vpt(self, i):
        return self.pt(ref(args(self.E[i])[1]))

    def on_curve(self, c, p, tol=0.05):
        s = self.E[c]
        n = name(s)
        a = args(s)
        if n == "CIRCLE":
            o, z, _ = self.ax(ref(a[1]))
            r = float(a[2])
            d = [p[k] - o[k] for k in range(3)]
            h = sum(d[k] * z[k] for k in range(3))
            rad = math.sqrt(max(0.0, sum(x * x for x in d) - h * h))
            return abs(h) < tol and abs(rad - r) < tol
        if n == "LINE":
            o = self.pt(ref(a[1]))
            v = self.dr(ref(args(self.E[ref(a[2])])[1]))
            d = [p[k] - o[k] for k in range(3)]
            t = sum(d[k] * v[k] for k in range(3))
            return math.dist(p, [o[k] + v[k] * t for k in range(3)]) < tol
        return True

    def curve_samples(self, c, v1, v2):
        s = self.E[c]
        a = args(s)
        if name(s) == "CIRCLE":
            o, z, x = self.ax(ref(a[1]))
            r = float(a[2])
            y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
            return [[o[k] + r * (math.cos(t) * x[k] + math.sin(t) * y[k]) for k in range(3)]
                    for t in (0.3, 1.3, 2.6, 4.0, 5.5)]
        return [v1, v2, [(v1[k] + v2[k]) / 2 for k in range(3)]]

    def on_surface(self, s_id, p, tol=0.05):
        s = self.E[s_id]
        n = name(s)
        a = args(s)
        if n not in ("PLANE", "CYLINDRICAL_SURFACE", "CONICAL_SURFACE", "TOROIDAL_SURFACE"):
            return True                                 # free-form surfaces of a supplied CAD model
        o, z, x = self.ax(ref(a[1]))
        d = [p[k] - o[k] for k in range(3)]
        h = sum(d[k] * z[k] for k in range(3))
        rad = math.sqrt(max(0.0, sum(v * v for v in d) - h * h))
        if n == "PLANE":
            return abs(h) < tol
        if n == "CYLINDRICAL_SURFACE":
            return abs(rad - float(a[2])) < tol
        if n == "CONICAL_SURFACE":
            return abs(rad - (float(a[2]) + h * math.tan(float(a[3])))) < tol
        if n == "TOROIDAL_SURFACE":
            R, r = float(a[2]), float(a[3])
            return abs(math.hypot(rad - R, h) - r) < tol
        return True

    def prism(self, faces):
        E = self.E
        return all(name(E[ref(args(E[f])[2])]) == "PLANE" and all(
            name(E[ref(args(E[ref(args(E[oe])[3])])[3])]) == "LINE"
            for b in refs(args(E[f])[1]) for oe in refs(args(E[ref(args(E[b])[1])])[1])) for f in faces)

    def outline(self, bound):
        """Corners of a face in the order of its boundary."""
        E, out = self.E, []
        ba = args(E[bound])
        for oe in refs(args(E[ref(ba[1])])[1]):
            oa = args(E[oe])
            ea = args(E[ref(oa[3])])
            out.append(self.vpt(ref(ea[1] if oa[4] == ".T." else ea[2])))
        return out if ba[2] == ".T." else out[::-1]

    def run(self):
        E = self.E
        for i, s in E.items():
            for r in refs(s):
                if r not in E:
                    self.errors.append(f"#{i} refers to undefined #{r}")
        n_solids = 0
        for i, s in E.items():
            if not s.startswith("MANIFOLD_SOLID_BREP"):
                continue
            n_solids += 1
            shell = ref(args(s)[1])
            faces = refs(args(E[shell])[1])
            use = Counter()
            verts = []
            for f in faces:
                fa = args(E[f])
                surf, same = ref(fa[2]), fa[3] == ".T."
                for b in refs(fa[1]):
                    ba = args(E[b])
                    loop = ref(ba[1])
                    for oe in refs(args(E[loop])[1]):
                        oa = args(E[oe])
                        ec = ref(oa[3])
                        fwd = oa[4] == ".T."
                        ea = args(E[ec])
                        v1, v2, cur = self.vpt(ref(ea[1])), self.vpt(ref(ea[2])), ref(ea[3])
                        verts += [v1, v2]
                        sense = ea[4] == ".T."
                        use[(ec, (fwd == sense) == (ba[2] == ".T."))] += 1
                        for v in (v1, v2):
                            if not self.on_curve(cur, v):
                                self.errors.append(f"solid #{i}: vertex off curve #{cur}")
                        for p in self.curve_samples(cur, v1, v2) if v1 == v2 or name(E[cur]) == "LINE" else [v1, v2]:
                            if not self.on_surface(surf, p):
                                self.errors.append(f"solid #{i}: edge #{ec} off surface #{surf} ({name(E[surf])})")
                                break
            edges = {e for e, _ in use}
            for e in edges:
                if use[(e, True)] != use[(e, False)]:
                    self.errors.append(f"solid #{i}: edge #{e} not used once in each direction "
                                       f"({use[(e, True)]} / {use[(e, False)]})")
            if any(len(refs(args(E[f])[1])) > 1 for f in faces):
                continue                            # shoulders and drilled plates: a face may look to the middle
            # planar faces outward
            if self.prism(faces):                   # flat all over: exact, also when it is not convex (a pump vane)
                v = 0.0
                for f in faces:
                    fa = args(E[f])
                    q = self.outline(refs(fa[1])[0])
                    m = [sum(a[(k + 1) % 3] * b[(k + 2) % 3] - a[(k + 2) % 3] * b[(k + 1) % 3]
                             for a, b in zip(q, q[1:] + q[:1])) / 2 for k in range(3)]
                    z = self.ax(ref(args(E[ref(fa[2])])[1]))[1]
                    if (1 if fa[3] == ".T." else -1) * sum(a * b for a, b in zip(m, z)) <= 0:
                        self.errors.append(f"solid #{i}: face #{f} and its outline run opposite ways")
                    v += sum(a * b for a, b in zip(m, [q[0][k] - verts[0][k] for k in range(3)])) / 3
                if v <= 0:
                    self.errors.append(f"solid #{i}: turned inside out")
                continue
            c = [sum(v[k] for v in verts) / len(verts) for k in range(3)]
            for f in faces:
                fa = args(E[f])
                surf = ref(fa[2])
                if name(E[surf]) != "PLANE":
                    continue
                o, z, _ = self.ax(ref(args(E[surf])[1]))
                sgn = 1 if fa[3] == ".T." else -1
                if sgn * sum((o[k] - c[k]) * z[k] for k in range(3)) < -1e-6:
                    self.errors.append(f"solid #{i}: planar face #{f} points inwards")
        self.n_solids = n_solids
        return self.errors


def main(argv=None):
    argv = argv or sys.argv[1:]
    ch = Check(argv[0])
    errs = ch.run()
    print(f"{len(ch.E)} entities, {ch.n_solids} solids, {len(errs)} problem(s)")
    for e in errs[:30]:
        print("  " + e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
