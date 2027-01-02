"""Steel under equipment that stands on a structure (on_structure in the layout).

Such an item used to be drawn with its saddles down to grade, straight through whatever stands below it.
frames() gives it four columns that miss the equipment below and its neighbours, a ring of beams and a beam
under each saddle. The steel is assumed, not designed: it shows the space and keeps the pipes out of it.
"""
from .router import Router
from .standards import RULES, flange, od_m, size_in

COLUMN, BEAM_W, BEAM_H, SADDLE = 0.25, 0.2, 0.25, 0.25          # m
MARGINS = (0.5, 0.75, 1.0, 1.25, 1.5)                          # columns outside the equipment, m


def _meets(a, b, gap=0.0):
    return a[0] < b[2] + gap and a[2] > b[0] - gap and a[1] < b[3] + gap and a[3] > b[1] - gap


def _saddles(e, box, nozzles):
    """Places of the two supports along the item, clear of its bottom nozzles."""
    x0, y0, x1, y1 = box
    i = 0 if x1 - x0 >= y1 - y0 else 1
    lo, hi = (x0, x1) if i == 0 else (y0, y1)
    own = [p["c"][i] for p in (e.get("vendor") or {}).get("parts", []) if p.get("name") == "saddle"]
    if own:
        return i, own
    L = (hi - lo) - (e["top_el"] - e["base_el"]) * 0.5
    down = [(n["E"] if i == 0 else n["N"], od_m(size_in(n.get("size"), 4)) / 2 + 0.2)
            for n in nozzles if n["equipment"] == e["tag"] and n["dir"][2] < -0.5]
    out = []
    for s in (-1, 1):
        at = [(lo + hi) / 2 + s * f * L for f in (0.3, 0.25, 0.35, 0.2, 0.4, 0.15)]
        out.append(next((p for p in at if all(abs(p - q) > r for q, r in down)), at[0]))
    return i, out


PIER = 0.3                      # m, along the vessel


def piers(ri):
    """Add e["saddles"] = [{c, size}] to every lying vessel on grade: two supports, clear of its bottom nozzles."""
    notes = []
    for e in ri["equipment"]:
        if e["type"] not in ("horizontal_vessel", "heat_exchanger") or e.get("vendor") or e.get("frame") or e.get("base_el", 0) < 0.05:
            continue
        x0, y0, x1, y1 = me = Router.bbox(e["footprint"])
        i = 0 if x1 - x0 >= y1 - y0 else 1
        D, mid = e["top_el"] - e["base_el"], (me[i] + me[i + 2]) / 2
        L = me[i + 2] - me[i] - D * 0.5
        down = [(n["E"] if i == 0 else n["N"], flange(size_in(n.get("size"), 4), None)["od"] / 2) for n in ri["nozzles"]
                if n["equipment"] == e["tag"] and n["dir"][2] < -0.5]
        room = lambda p: min([abs(p - q) - r - PIER / 2 for q, r in down] or [9.0])
        e["saddles"] = []
        for s in (-1, 1):
            at = [mid + s * f * L for f in (0.3, 0.27, 0.33, 0.24, 0.36, 0.21, 0.39, 0.18, 0.42, 0.15)]
            p = next((p for p in at if room(p) >= RULES["clear_vessel"]), None)
            if p is None:
                p = max(at, key=room)
                notes.append(f"{e['tag']}: no place for a saddle {RULES['clear_vessel'] * 1000:.0f} mm clear of the flanges below the vessel: "
                             "move a nozzle")
            z = e["base_el"] + D * 0.2                      # up into the round shell
            c, size = [0, 0, z / 2], [PIER, PIER, z]
            c[i], c[1 - i], size[1 - i] = p, (me[1 - i] + me[3 - i]) / 2, D * 0.8
            e["saddles"].append({"c": [round(v, 3) for v in c], "size": [round(v, 3) for v in size]})
    return notes


def frames(ri):
    """Add e["frame"] = {"parts": [{name, c, size}], "gap": saddle height} to every item on a structure."""
    notes = []
    eqs = [e for e in ri["equipment"] if e["type"] not in ("rack", "road")]
    for e in eqs:
        if not e.get("on_structure"):
            continue
        gap = 0.0 if e.get("vendor") else SADDLE            # a vendor item brings its own saddles
        top = e["base_el"] - gap
        if top < 1.0:
            continue
        me = Router.bbox(e["footprint"])
        below = [Router.bbox(o["footprint"]) for o in eqs if o is not e and o.get("base_el", 0) < top
                 and _meets(me, Router.bbox(o["footprint"]))]
        x0, y0, x1, y1 = (f(b[i] for b in [me] + below) for i, f in enumerate((min, min, max, max)))
        others = [Router.bbox(o["footprint"]) for o in ri["equipment"] if o is not e]
        h, best = COLUMN / 2, None
        for m in MARGINS:
            cols = [(x, y) for x in (x0 - m, x1 + m) for y in (y0 - m, y1 + m)]
            hits = sum(_meets((x - h, y - h, x + h, y + h), o, 0.1) for x, y in cols for o in others)
            if best is None or hits < best[0]:
                best = (hits, cols)
        hits, cols = best
        xs, ys = (cols[0][0], cols[3][0]), (cols[0][1], cols[3][1])
        zb = top - BEAM_H / 2
        mid, span = ((xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2), (xs[1] - xs[0], ys[1] - ys[0])
        parts = [{"name": "structure column", "c": [x, y, top / 2], "size": [COLUMN, COLUMN, top]} for x, y in cols]
        parts += [{"name": "structure beam", "c": [mid[0], y, zb], "size": [span[0] - COLUMN, BEAM_W, BEAM_H]} for y in ys]
        parts += [{"name": "structure beam", "c": [x, mid[1], zb], "size": [BEAM_W, span[1] - COLUMN, BEAM_H]} for x in xs]
        i, at = _saddles(e, me, ri["nozzles"])
        for p in at:
            c, size = ([p, mid[1], zb], [BEAM_W, span[1] - BEAM_W, BEAM_H]) if i == 0 else \
                      ([mid[0], p, zb], [span[0] - BEAM_W, BEAM_W, BEAM_H])
            parts.append({"name": "structure beam under the saddle", "c": c, "size": size})
            if gap:
                w = (me[3] - me[1] if i == 0 else me[2] - me[0]) * 0.8
                k = gap + (e["top_el"] - e["base_el"]) * 0.2    # up into the round shell
                parts.append({"name": "saddle", "c": [*((p, mid[1]) if i == 0 else (mid[0], p)), top + k / 2],
                              "size": [0.2, w, k] if i == 0 else [w, 0.2, k]})
                a = 1 - i
                parts[-1]["c"][a] = (me[a] + me[a + 2]) / 2
        for p in parts:
            p["c"], p["size"] = [round(v, 3) for v in p["c"]], [round(v, 3) for v in p["size"]]
        e["frame"] = {"parts": parts, "gap": gap}
        notes.append(f"{e['tag']}: stands on an assumed steel structure, top of steel EL {top:.2f}, columns at "
                     f"E {xs[0]:.2f} / {xs[1]:.2f}, N {ys[0]:.2f} / {ys[1]:.2f}; not designed and not in the material list"
                     + ("; a column meets other equipment: move the item" if hits else ""))
    return notes


def steel(ri):
    """(tag, low corner, high corner) of every column and beam, for clashes and routing."""
    return [(e["tag"], [c - s / 2 for c, s in zip(p["c"], p["size"])], [c + s / 2 for c, s in zip(p["c"], p["size"])])
            for e in ri["equipment"] for p in (e.get("frame") or {}).get("parts", []) if p["name"] != "saddle"]
