"""A CAD model of the equipment itself, in place of the drawn shape.

    pip install cadquery-ocp                                       (OpenCascade; needed for these two commands only)
    python3 -m pid23d.cad list pump.step                           names, colours and boxes of the parts, in mm
    python3 -m pid23d.cad take pump.step -o pump.body.json --datum 0,120,350 --x 1,0,0 --up 0,0,1
                               [--only REGEX] [--skip REGEX] [--inner REGEX] [--rods REGEX] [--triangles 40000]

`take` turns the model into the frame of the equipment and writes one file that holds a light mesh for the 3D page and
the exact solids for the STEP output. The datum is the point that the dimensions of the entry are measured from: for a
pump the shaft at the discharge centreline with x towards the suction, for a horizontal vessel the axis at the datum line,
for a vertical one the centre at the datum with x up. --inner names the parts that the X-ray view shows inside the others,
--rods the studs whose threads make the file heavy: they become plain round bars.

The entry in vendor_pumps, vendor_equipment or the library then has `cad: pump.body.json` (path from that file). Its
dimensions still place the nozzles, so they must be those of the model."""
import argparse
import json
import math
import os
import re
import sys
import zlib

FORMAT = "pid23d body 1"
TOPS = ("MANIFOLD_SOLID_BREP", "BREP_WITH_VOIDS", "SHELL_BASED_SURFACE_MODEL")


# ---------------------------------------------------------------- using a body
def load(path):
    try:
        with open(path) as f:
            b = json.load(f)
    except (OSError, ValueError) as e:
        raise ValueError(f"body {path}: {e}") from None
    if not isinstance(b, dict) or b.get("format") != FORMAT:
        raise ValueError(f"body {path}: not a file of 'python3 -m pid23d.cad take'")
    return b


def parts(path, o, x, up):
    """Parts for the page and the STEP file. o: the datum in the plant, x and up: directions of the body's frame."""
    b = load(path)
    x, up = [float(c) for c in x], [float(c) for c in up]
    y = [up[1] * x[2] - up[2] * x[1], up[2] * x[0] - up[0] * x[2], up[0] * x[1] - up[1] * x[0]]
    key = f"{os.path.basename(path)}-{zlib.crc32(os.path.abspath(path).encode()):08x}"
    out = [{"name": p["name"], "kind": "vessel", "shape": "solid", "layer": "inner" if p.get("inner") else "outer",
            "shapes": [{"k": "mesh", "b": key, "i": i, "j": j, "o": list(o), "x": x, "y": y, "z": up,
                        "m": "tube" if p.get("inner") else "casing", **({"col": q["col"]} if q.get("col") else {})}
                       for j, q in enumerate(p["mesh"])]} for i, p in enumerate(b["parts"])]
    return out, {key: {"file": os.path.abspath(path), "parts": [[{"v": q["v"], "f": q["f"]} for q in p["mesh"]] for p in b["parts"]]}}


def box(path):
    """Extent of the model in its own frame, metres: [x0, x1, y0, y1, z0, z1], y to the left looking along x."""
    v = [q["v"] for p in load(path)["parts"] for q in p["mesh"]]
    return [g(g(a[k::3]) for a in v) / 10000 for k in range(3) for g in (min, max)]


def files(cfg, folder, sections=("vendor_pumps", "vendor_equipment")):
    """The config with the paths of `cad` taken from its own folder."""
    for s in sections:
        for d in (cfg.get(s) or {}).values():
            if isinstance(d, dict) and d.get("cad"):
                d["cad"] = os.path.join(folder, d["cad"])
    return cfg


_REF = re.compile(r"#(\d+)")


def solids(w, path, i, s, name):
    """Write the exact solids of part i with the step writer w; or the loose surfaces the model gives in their place."""
    if path not in w.bodies:
        w.bodies[path] = load(path)
    b = w.bodies[path]
    ents, new = b["ents"], {}

    def point(t):
        p = [float(c) for c in t.split(",")]
        return [s["o"][k] * w.k + s["x"][k] * p[0] + s["y"][k] * p[1] + s["z"][k] * p[2] for k in range(3)]

    def copy(n):                                    # children first, without recursion
        todo = [n]
        while todo:
            n = todo[-1]
            if n in new:
                todo.pop()
                continue
            text = ents[str(n)]
            missing = [int(r) for r in _REF.findall(text) if int(r) not in new]
            if missing:
                todo += missing
                continue
            m = re.match(r"(CARTESIAN_POINT|DIRECTION)\(('[^']*'),\(([^()]*)\)\)$", text)
            if m and m.group(3).count(",") == 2:
                q = point(m.group(3)) if m.group(1) == "CARTESIAN_POINT" else [
                    sum(s[a][k] * float(c) for a, c in zip("xyz", m.group(3).split(","))) for k in range(3)]
                new[n] = w.e(f"{m.group(1)}('',({','.join(num(c) for c in q)}))")
            else:
                new[n] = w.e(_REF.sub(lambda r: f"#{new[int(r.group(1))]}", text))
            todo.pop()
        return new[n]

    num = lambda c: f"{c:.7f}".rstrip("0") if abs(c) > 5e-8 else "0."
    for n in b["parts"][i]["solids"]:
        k = copy(n)
        w.ents[k - 1] = re.sub(r"^(\w+)\('[^']*'", lambda m: f"{m.group(1)}('{name}'", w.ents[k - 1], count=1)
        if w._cur is not None:
            w._cur[1].append(k)


# ---------------------------------------------------------------- reading a STEP file (OpenCascade)
def _read(path):
    """[(name, colour or None, shape, colours of its faces)] of every part, placed in the assembly, in mm."""
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.Quantity import Quantity_Color
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDF import TDF_Label
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFDoc import XCAFDoc_ColorTool, XCAFDoc_ColorType, XCAFDoc_DocumentTool, XCAFDoc_ShapeTool
    try:
        from OCP.TDF import TDF_LabelSequence as Labels
    except ImportError:                             # OpenCascade 8
        from OCP.collections import Sequence_TDF_Label as Labels
    doc = TDocStd_Document(TCollection_ExtendedString("x"))
    r = STEPCAFControl_Reader()
    r.SetNameMode(True)
    r.SetColorMode(True)
    if r.ReadFile(path) != IFSelect_RetDone or not r.Transfer(doc):
        raise ValueError(f"{path}: OpenCascade cannot read it")
    st, ct = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main()), XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def name(lab):
        n = TDataStd_Name()
        return n.Get().ToExtString() if lab.FindAttribute(TDataStd_Name.GetID_s(), n) else ""

    def colour(x):
        c = Quantity_Color()
        for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
            if (XCAFDoc_ColorTool.GetColor_s if isinstance(x, TDF_Label) else ct.GetColor)(x, t, c):
                return tuple(round(v ** (1 / 2.2), 3) for v in (c.Red(), c.Green(), c.Blue()))
        return None
    out = []

    def walk(lab, loc, col, title):
        ref = TDF_Label()
        if XCAFDoc_ShapeTool.IsReference_s(lab):
            XCAFDoc_ShapeTool.GetReferredShape_s(lab, ref)
            loc = loc.Multiplied(XCAFDoc_ShapeTool.GetLocation_s(lab))
            return walk(ref, loc, colour(lab) or col, name(lab) or title)
        col, title = colour(lab) or col, name(lab) or title
        if XCAFDoc_ShapeTool.IsAssembly_s(lab):
            q = Labels()
            XCAFDoc_ShapeTool.GetComponents_s(lab, q, False)
            for i in range(1, q.Length() + 1):
                walk(q.Value(i), loc, col, title)
            return
        s = XCAFDoc_ShapeTool.GetShape_s(lab)
        col = col or _sub_colour(s, colour)
        out.append((title, col, s.Moved(loc), [colour(q) or col for q in _each(s, TopAbs_FACE)]))
    q = Labels()
    st.GetFreeShapes(q)
    for i in range(1, q.Length() + 1):
        walk(q.Value(i), TopLoc_Location(), None, "")
    return out


def _each(shape, kind):
    from OCP.TopExp import TopExp_Explorer
    x = TopExp_Explorer(shape, kind)
    while x.More():
        yield x.Current()
        x.Next()


def _sub_colour(s, colour):
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    n = {}
    for kind in (TopAbs_SOLID, TopAbs_FACE):
        for q in _each(s, kind):
            c = colour(q)
            if c:
                n[c] = n.get(c, 0) + 1
        if n:
            return max(n, key=n.get)
    return None


def _box(s):
    from OCP.Bnd import Bnd_Box
    from OCP.BRepBndLib import BRepBndLib
    b = Bnd_Box()
    BRepBndLib.AddOptimal_s(s, b, False, False)
    if b.IsVoid():
        return None
    a = b.Get()
    return list(a) if isinstance(a, tuple) else [a.Xmin, a.Ymin, a.Zmin, a.Xmax, a.Ymax, a.Zmax]


def _mesh(s, tol, cols):
    """{colour: (corners in tenths of a mm, triangles)}; corners at one point are shared. cols: colour of every face."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS
    BRepTools.Clean_s(s)
    BRepMesh_IncrementalMesh(s, tol, False, min(0.9, 0.25 + 0.12 * tol), True)
    face = getattr(TopoDS, "Face_s", None) or TopoDS.Face
    out = {}
    for n, q in enumerate(_each(s, TopAbs_FACE)):
        at, v, f = out.setdefault(cols[n] if n < len(cols) else None, ({}, [], []))
        loc = TopLoc_Location()
        t = BRep_Tool.Triangulation_s(face(q), loc)
        if t is None:
            continue
        tr, idx = loc.Transformation(), []
        for i in range(1, t.NbNodes() + 1):
            p = t.Node(i).Transformed(tr)
            k = (round(p.X() * 10), round(p.Y() * 10), round(p.Z() * 10))
            if k not in at:
                at[k] = len(v) // 3
                v.extend(k)
            idx.append(at[k])
        for i in range(1, t.NbTriangles() + 1):
            a, b, c = (idx[n - 1] for n in t.Triangle(i).Get())
            if len({a, b, c}) == 3:
                f += [a, c, b] if q.Orientation() == TopAbs_REVERSED else [a, b, c]
    return {c: (v, f) for c, (_, v, f) in out.items() if f}


def _quiet(f, *a):
    """OpenCascade prints a page of statistics for every solid it writes."""
    sys.stdout.flush()
    keep, null = os.dup(1), os.open(os.devnull, os.O_WRONLY)
    os.dup2(null, 1)
    try:
        return f(*a)
    finally:
        os.dup2(keep, 1)
        os.close(keep)
        os.close(null)


def _entities(shapes):
    """{number: text} of the STEP entities behind the solids, and the solids of every shape. What the model gives as loose
    surfaces stays a surface model."""
    import tempfile
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_StepModelType as Kind
    from OCP.STEPControl import STEPControl_Writer
    from OCP.TopAbs import TopAbs_SOLID
    ents, found = {}, []
    with tempfile.TemporaryDirectory() as d:
        for s in shapes:
            w = STEPControl_Writer()
            Interface_Static.SetIVal_s("write.surfacecurve.mode", 0)
            Interface_Static.SetCVal_s("write.step.unit", "MM")
            some = list(_each(s, TopAbs_SOLID))
            for q in some or [s]:
                _quiet(w.Transfer, q, Kind.STEPControl_ManifoldSolidBrep if some else Kind.STEPControl_ShellBasedSurfaceModel)
            fn = os.path.join(d, "a.step")
            _quiet(w.Write, fn)
            if not os.path.exists(fn):
                found.append([])
                continue
            with open(fn, encoding="latin-1") as f:
                text = f.read().split("DATA;", 1)[1].rsplit("ENDSEC;", 1)[0]
            raw = {int(n): re.sub(r"\s*\n\s*", "", t) for n, t in re.findall(r"#(\d+)\s*=\s*(.*?);\s*\n", text, re.S)}
            tops = [n for n, t in raw.items() if t.startswith(TOPS)]
            base, seen, todo = max(ents, default=0), set(), list(tops)
            while todo:
                n = todo.pop()
                if n not in seen:
                    seen.add(n)
                    todo += [int(r) for r in _REF.findall(raw[n])]
            for n in seen:
                ents[n + base] = _short(_REF.sub(lambda r: f"#{int(r.group(1)) + base}", raw[n]))
            found.append([n + base for n in tops])
            os.remove(fn)
    return ents, found


def _short(t):
    """Coordinates to a tenth of a micron, no longer names."""
    if t.startswith(("CARTESIAN_POINT", "DIRECTION")):
        return re.sub(r"-?\d+\.\d{7,}(?:E[-+]?\d+)?", lambda m: f"{float(m.group()):.7f}".rstrip("0"), t)
    return t


def _rod(s):
    """A plain round bar in the place of a part with threads, along its longest side."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    b = _box(s)
    d = [b[k + 3] - b[k] for k in range(3)]
    k = d.index(max(d))
    r = sum(d[j] for j in range(3) if j != k) / 4
    p = [(b[j] + b[j + 3]) / 2 for j in range(3)]
    p[k] = b[k]
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p), gp_Dir(*(1.0 if j == k else 0.0 for j in range(3)))), r, d[k]).Shape()


def _coarse(v, f, g):
    """The mesh with the corners within one cell of g tenths of a mm taken together."""
    at, new, out = {}, [], []
    idx = []
    for i in range(0, len(v), 3):
        k = (v[i] // g, v[i + 1] // g, v[i + 2] // g)
        if k not in at:
            at[k] = len(new) // 3
            new += v[i:i + 3]
        idx.append(at[k])
    seen = set()
    for i in range(0, len(f), 3):
        t = [idx[n] for n in f[i:i + 3]]
        k = tuple(sorted(t))
        if len(set(t)) == 3 and k not in seen:
            seen.add(k)
            out += t
    return new, out


def take(path, datum, x, up, only=None, skip=None, inner=None, rods=None, triangles=40000, source=""):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Ax3, gp_Dir, gp_Pnt, gp_Trsf
    frame, t = gp_Ax3(gp_Pnt(*datum), gp_Dir(*up), gp_Dir(*x)), gp_Trsf()
    if abs(sum(a * b for a, b in zip(x, up))) > 1e-6 * math.hypot(*x) * math.hypot(*up):
        raise ValueError("--x and --up must be square to each other")
    t.SetTransformation(frame)                      # world to the frame of the equipment
    found = []
    for name, col, s, cols in _read(path):
        if (only and not re.search(only, name, re.I)) or (skip and re.search(skip, name, re.I)):
            continue
        if rods and re.search(rods, name, re.I):
            s, cols = _rod(s), [col] * 3
        name = re.sub(r"[^\x20-\x7e]", "", name)
        found.append((name, col, BRepBuilderAPI_Transform(s, t, True).Shape(), cols))
    if not found:
        raise ValueError("no part of the model left")
    count = lambda m: sum(len(f) for q in m for _, f in q.values()) // 3
    for tol in (0.4, 0.8, 1.6):
        mesh = [_mesh(s, tol, cols) for _, _, s, cols in found]
        if count(mesh) <= triangles:
            break
    fine, g = mesh, 10
    while count(mesh) > triangles and g < 200:      # still too many: many small rounds and holes
        mesh, tol, g = [{c: _coarse(v, f, g) for c, (v, f) in q.items()} for q in fine], g / 10, round(g * 1.4)
    n = count(mesh)
    ents, tops = _entities([s for _, _, s, _ in found])
    out = []
    web = lambda c: "#" + "".join(f"{round(255 * min(1, q)):02x}" for q in c) if c else None
    for (name, _, _, _), q, k in zip(found, mesh, tops):
        if any(f for _, f in q.values()):
            q = sorted(q.items(), key=lambda t: -len(t[1][1]))          # the main colour first
            out.append({"name": name, "solids": k,
                        "mesh": [{**({"col": web(c)} if c else {}), "v": v, "f": f} for c, (v, f) in q if f],
                        **({"inner": True} if inner and re.search(inner, name, re.I) else {})})
    return {"format": FORMAT, "source": source, "triangles": n, "deviation_mm": round(tol, 2), "parts": out,
            "ents": {str(k): v for k, v in ents.items()}}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pid23d.cad", description="Use a CAD model of the equipment itself")
    ap.add_argument("what", choices=("list", "take"))
    ap.add_argument("file")
    vec = lambda s: [float(c) for c in s.split(",")]
    ap.add_argument("-o", "--out")
    ap.add_argument("--datum", type=vec, default=[0, 0, 0])
    ap.add_argument("--x", type=vec, default=[1, 0, 0])
    ap.add_argument("--up", type=vec, default=[0, 0, 1])
    ap.add_argument("--only")
    ap.add_argument("--skip")
    ap.add_argument("--inner")
    ap.add_argument("--rods")
    ap.add_argument("--source", default="")
    ap.add_argument("--triangles", type=int, default=40000)
    a = ap.parse_args(argv)
    try:
        if a.what == "list":
            for name, col, s, _ in _read(a.file):
                b = _box(s)
                if b:
                    print(f"{name[:60]:60} " + " ".join(f"{b[k]:.1f}..{b[k + 3]:.1f}" for k in range(3)) + (f"  {col}" if col else ""))
            return 0
        b = take(a.file, a.datum, a.x, a.up, a.only, a.skip, a.inner, a.rods, a.triangles, a.source)
        out = a.out or os.path.splitext(a.file)[0] + ".body.json"
        with open(out, "w") as f:
            json.dump(b, f, separators=(",", ":"))
    except ModuleNotFoundError as e:
        print(f"{e}: pip install cadquery-ocp", file=sys.stderr)
        return 2
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{out}: {len(b['parts'])} parts, {b['triangles']} triangles within {b['deviation_mm']} mm, {os.path.getsize(out) / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
