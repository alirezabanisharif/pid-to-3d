"""Turn the reading of an existing P&ID (PDF or scan) into the P&ID model pid23d builds from.

A reading is the ``sheets/page_NN.json`` file of the pid-generator reader (``reader/READING.md``
there): items, lines in flow order, signals. It says what is drawn. Four optional additions
carry what a piping model needs and a rule check does not:

* line ``from_nozzle`` / ``to_nozzle``: nozzle label at an equipment end ("N1");
* line ``size``: nominal size when the line number does not give it ("DN25", '2"');
* reducer ``data.sizes``: sizes in flow order ("DN80xDN50");
* sheet ``line_format``: a regular expression with named groups (area, seq, fluid, size, cls)
  for the project's line numbers, and ``classes``: {"HF01B1": {"rating": "PN10"}}.

    python3 -m pid23d.reading sheets/page_01.json -o unit_model.json [--layout-draft unit.yaml]

Nothing is guessed silently: every assumption is listed in the model's ``assumptions``.
"""
import argparse
import json
import re
import sys

from . import standards as S

VALVES = {"gate_valve": "gate", "globe_valve": "globe", "ball_valve": "ball", "plug_valve": "plug",
          "butterfly_valve": "butterfly", "needle_valve": "needle", "diaphragm_valve": "globe",
          "knife_gate_valve": "gate", "three_way_valve": "ball"}
KINDS = {"check_valve": "check", "control_valve": "cv", "regulator": "regulator",
         "on_off_valve": "onoff", "motor_operated_valve": "onoff", "solenoid_valve": "onoff",
         "relief_valve": "psv", "rupture_disc": "psv", "reducer": "reducer", "strainer": "strainer",
         "blind": "blind", "spectacle_blind": "blind", "orifice": "fe",
         "flow_element": "fe", "steam_trap": "trap"}
PUMPS = ("pump", "compressor", "blower", "fan")
CANON = re.compile(r'^[\d\s/]+"-[A-Z0-9]+-[A-Z0-9.]+-[A-Z0-9]+(-[A-Z0-9]+)?$')


class ReadingError(ValueError):
    pass


def nps(text):
    """'DN80', '80', 80 (mm) or '3"' -> '3"' (inch text used by the model)."""
    if text in (None, ""):
        return None
    t = str(text).strip()
    if re.fullmatch(r"\d+", t):
        t = "DN" + t
    v = S.size_in(t)
    if v is None:
        raise ReadingError(f"size '{text}' not understood")
    near = min(S.NPS, key=lambda s: abs(s - v))
    if abs(near - v) > 0.15 * v:                   # '6' read as DN6: the inch mark was lost
        raise ReadingError(f"size '{text}' is not a pipe size: write 6\" or DN150")
    v = near
    return S.nps_text(v)


def line_tag(number, fmt, size=None, insulation=None):
    """The project's line number as size-fluid-sequence-class[-insulation]."""
    if not number:
        return None
    if CANON.match(number) and not (size or insulation):
        return number
    m = re.match(fmt, number) if fmt else None
    if not m:
        raise ReadingError(f"line number '{number}' does not fit the format: give sheet.line_format")
    d = {k: v for k, v in m.groupdict().items() if v}
    clean = lambda s: re.sub(r"[^A-Z0-9.]", "", s.upper())
    seq = clean((d["area"] + "." if d.get("area") else "") + d["seq"])
    tag = f'{nps(size or d["size"])}-{clean(d["fluid"])}-{seq}-{clean(d["cls"])}'
    return tag + (f"-{clean(insulation)}" if insulation else "")


def convert(reading):
    """Reading (dict) -> P&ID model (dict, format of the pid-generator ``*_model.json``)."""
    sh = reading.get("sheet", {})
    fmt = sh.get("line_format")
    items = {i["id"]: i for i in reading.get("items", [])}
    lines = {ln["id"]: ln for ln in reading.get("lines", [])}
    if len(items) != len(reading.get("items", [])) or len(lines) != len(reading.get("lines", [])):
        raise ReadingError("item or line ids are not unique")
    nodes, edges, notes, assume, connectors = [], [], [], [], []

    def node(kind, **kw):
        nodes.append({"id": len(nodes) + 1, "kind": kind, **kw})
        return nodes[-1]["id"]

    def item(ref, where):
        if ref not in items:
            raise ReadingError(f"{where}: '{ref}' is not an item of the reading")
        return items[ref]

    # ---- what hangs on each line, by the item it comes after (None = start of the line)
    slots = {lid: {None: []} for lid in lines}
    for lid, ln in lines.items():
        for v in ln.get("via", []):
            slots[lid][v] = []

    def slot(ref, where):
        lid, after = ref.get("line"), ref.get("after")
        if lid not in lines:
            raise ReadingError(f"{where}: no line '{lid}'")
        if after not in slots[lid]:
            raise ReadingError(f"{where}: '{after}' is not on line {lid}")
        return slots[lid][after]

    tees = {}
    for lid, ln in lines.items():
        for end in ("from", "to"):
            if isinstance(ln[end], dict):
                n = node("tee", name=f"{lid}.{end}")
                tees[lid, end] = n
                slot(ln[end], f"line {lid}").append(n)
    for it in items.values():
        on = it.get("on")
        if it.get("type") == "instrument" and isinstance(on, dict):
            slot(on, it["id"]).append(node("tap", inst=it.get("tag") or it["id"]))

    # ---- line ends
    nozzles, ends = {}, {}

    def end_node(lid, ln, end):
        if (lid, end) in tees:
            return tees[lid, end]
        it = item(ln[end], f"line {lid}")
        typ, key = it.get("type"), ln[end]
        if typ == "equipment":
            lab = ln.get(f"{end}_nozzle")
            rot = any(p in it.get("kind", "") for p in PUMPS)
            nk = ("suction" if end == "to" else "discharge") if rot else \
                 ("inlet" if end == "to" else "outlet")
            if not lab:
                lab = ("S" if end == "to" else "D") if rot else f"{lid}{'i' if end == 'to' else 'o'}"
                assume.append(f"{key}: nozzle of line {lid} has no label on the drawing, called {lab}")
            if (key, lab) in nozzles:
                raise ReadingError(f"line {lid}: nozzle {key}/{lab} is already used by line "
                                   f"{nozzles[key, lab][1]}; join the lines with a branch")
            n = node("nozzle", owner=key, label=lab, nkind=nk)
            nozzles[key, lab] = (n, lid)
            return n
        if typ in ("connector", "boundary"):
            text = it.get("text") or key
            if typ == "boundary" and text.upper() in ("DRAIN", "VENT"):
                return node("end", role=text.lower())
            if key not in ends:
                kw = dict(text=text, dwg=it.get("drawing"), utility=typ == "boundary",
                          incoming=it.get("direction") in ("in", "source"))
                ends[key] = node("offpage", **kw)
                connectors.append({"node": ends[key], **kw})
            return ends[key]
        if typ == "instrument":
            return node("end", role="instrument", inst=it.get("tag") or key)
        raise ReadingError(f"line {lid}: '{key}' ({typ}) cannot be a line end")

    # ---- inline items
    used = {}

    def via_node(lid, v):
        it = item(v, f"line {lid}")
        if v in used:
            raise ReadingError(f"'{v}' is on line {used[v]} and on line {lid}")
        used[v] = lid
        k, data = it.get("kind"), it.get("data") or {}
        kw = {"tag": it.get("tag")}
        if k in VALVES:
            return node("valve", vtype=VALVES[k], vpos=it.get("position"), **kw)
        if k == "reducer":
            a, _, b = str(data.get("sizes", "")).partition("x")
            if not b:
                raise ReadingError(f"reducer {v}: give data.sizes in flow order, e.g. DN80xDN50")
            return node("reducer", sizes=f"{nps(a)}x{nps(b)}", ecc=data.get("ecc"), **kw)
        if k == "spec_break":                  # a limit of the line's data, not a piece of pipe
            if data.get("number"):
                return node("specbreak", newtag=line_tag(str(data["number"]), fmt, None,
                                                         data.get("insulation") or lines[lid].get("insulation")))
            if data.get("class"):
                return node("specbreak", after=str(data["class"]).upper())
            assume.append(f"line {lid}: spec / insulation limit {v} is not placed; the whole line keeps one class "
                          "(give data.number or data.class: the line after it)")
            return node("point")
        if k in KINDS:
            if KINDS[k] == "cv":
                kw["fail"] = it.get("fail")
            return node(KINDS[k], **kw)
        if it.get("type") == "instrument":
            return node("fe", **kw)
        notes.append(f"{v} ({k}) on line {lid} is not modelled in 3D")
        return node("point")

    # ---- runs
    header = {}

    def tag_of(lid, seen=()):
        ln = lines[lid]
        if ln.get("number"):
            return line_tag(ln["number"], fmt, ln.get("size"), ln.get("insulation"))
        for end in ("from", "to"):                         # an unnumbered branch: its header's
            if isinstance(ln[end], dict) and ln[end]["line"] not in seen:
                t = tag_of(ln[end]["line"], seen + (lid,))
                if t:
                    header[lid] = t
                    return t
        return None

    for lid, ln in lines.items():
        joins = [ln[e]["line"] if isinstance(ln[e], dict) else None for e in ("from", "to")]
        chain = [end_node(lid, ln, "from")] + slots[lid][None]
        for v in ln.get("via", []):
            if joins[0] and joins[0] == joins[1] and items.get(v, {}).get("kind") == "spec_break":
                used[v] = lid                          # on a bypass the break is at its valve
                continue
            chain += [via_node(lid, v)] + slots[lid][v]
        chain.append(end_node(lid, ln, "to"))
        if joins[0] and joins[0] == joins[1]:         # leaves a line and comes back to it
            if len(chain) != 3 or nodes[chain[1] - 1]["kind"] != "valve":
                raise ReadingError(f"line {lid}: a bypass has one valve and no branches (via: [the valve])")
            nodes[chain[1] - 1]["role"] = "bypass"
        tag = tag_of(lid)
        size = nps(ln.get("size"))
        if lid in header:
            if size:
                tag = size + tag[tag.index('"') + 1:]
            assume.append(f"line {lid} has no number on the drawing: taken as part of {tag}")
        elif tag is None:
            assume.append(f"line {lid} has no number on the drawing")
        # size of every piece of the run: the line's own, and either side of each reducer
        sizes = [size] * (len(chain) - 1)
        for i, n in enumerate(chain):
            if nodes[n - 1]["kind"] == "reducer":
                s1, s2 = nodes[n - 1]["sizes"].split("x")
                j = i - 1
                while j >= 0:
                    sizes[j] = s1
                    if nodes[chain[j] - 1]["kind"] == "reducer":
                        break
                    j -= 1
                sizes[i:] = [s2] * (len(sizes) - i)
        for a, b, sz in zip(chain, chain[1:], sizes):
            e = {"a": a, "b": b, "run": lid, "minor": False, "signal": False, "tag": tag}
            if sz:
                e["size"] = sz
            edges.append(e)
    for it in items.values():
        if it.get("type") in ("valve", "fitting") and it["id"] not in used:
            notes.append(f"{it['id']} is on no line: not in the 3D model")
    eq = {i["id"]: {"tag": i["id"], "kind": i.get("kind"), "name": i.get("name"),
                    "data": i.get("data") or {}} for i in items.values() if i.get("type") == "equipment"}
    return {"format": "pid-model/1", "source": "reading",
            "drawing": {"number": sh.get("number"), "title": sh.get("title"), "rev": sh.get("revision")},
            "equipment": eq, "nodes": nodes, "edges": edges, "connectors": connectors, "signals": [],
            "classes": sh.get("classes", {}), "notes": notes, "assumptions": assume}


# ------------------------------------------------------------------ first layout input
LAYOUT_TYPES = [("pump", "pump"), ("compressor", "compressor"), ("exchanger", "heat_exchanger"),
                ("column", "column"), ("tank", "tank"), ("drum", "horizontal_vessel")]


def layout_draft(model):
    """Layout input (pid-to-layout YAML, as a dict) with what the P&ID gives; the rest is assumed.
    Returns (dict, assumptions). A P&ID has no positions and no nozzle elevations."""
    said, eqs, conns = [], [], []
    noz = {}
    size = {}
    for e in model["edges"]:
        for a in (e["a"], e["b"]):
            size[a] = e.get("size") or (e["tag"].split("-")[0] if e.get("tag") else None)
    for n in model["nodes"]:
        if n["kind"] == "nozzle":
            noz.setdefault(n["owner"], []).append(n)
    for tag, e in model["equipment"].items():
        typ = next((t for k, t in LAYOUT_TYPES if k in (e["kind"] or "")), "vertical_vessel")
        d = {"tag": tag, "name": e.get("name") or e["kind"], "type": typ}
        mm = {k: float(re.sub(r"[^\d.]", "", str(e["data"][k]))) / 1000 for k in ("D", "H", "L")
              if e["data"].get(k)}
        std = {"pump": {"L": 1.4, "W": 0.6, "H": 0.7}, "compressor": {"L": 4, "W": 2, "H": 2},
               "heat_exchanger": {"L": 3.0, "D": 0.5}, "horizontal_vessel": {"L": 4.0, "D": 1.5}
               }.get(typ, {"D": 1.5, "H": 3.0})
        for k, v in std.items():
            d[k] = mm.get(k, v)
            if k not in mm:
                said.append(f"{tag}: {k} = {v} m")
        ns, side = [], 0
        for n in noz.get(tag, []):
            z = {"id": n["label"], "size": "DN%d" % S.dn(S.size_in(n.get("size") or size[n["id"]], 2)),
                 "service": n["nkind"]}
            where = (e["data"].get("nozzles") or {}).get(n["label"], {})
            if typ in ("pump", "compressor"):
                z.update({"face": "E", "elev": 0.45} if n["nkind"] == "suction"
                         else {"face": "top", "at": [0.35, 0]})
            elif where:
                z.update(where)
            elif typ == "horizontal_vessel":
                z.update({"face": "top" if n["nkind"] == "inlet" else "bottom", "at": [side * 0.8, 0]})
            elif typ == "heat_exchanger":
                z.update({"face": "top" if side % 2 else "bottom", "at": [side * 0.6 - 0.9, 0]})
            else:
                z.update({"face": "shell", "angle": (90 * side) % 360,
                          "elev": round(d["H"] * (0.75 if n["nkind"] == "inlet" else 0.15), 2)})
            side += 1
            said.append(f"{tag}/{n['label']}: orientation and elevation")
            ns.append(z)
        if typ in ("vertical_vessel", "column", "tank"):
            low = any(z["face"] == "bottom" for z in ns)
            d["base_el"] = 1.8 if low else 0.3
            said.append(f"{tag}: base EL {d['base_el']} m")
        d["nozzles"] = ns
        eqs.append(d)
    # equipment joined by pipe, through any fitting: drives the placement
    by = {n["id"]: n for n in model["nodes"]}
    adj = {}
    for e in model["edges"]:
        adj.setdefault(e["a"], []).append((e["b"], e["tag"]))
    for ns in noz.values():
        for n in ns:
            seen, q = {n["id"]}, [(n["id"], None)]
            while q:
                x, tg = q.pop()
                for y, t in adj.get(x, []):
                    if y in seen:
                        continue
                    seen.add(y)
                    if by[y]["kind"] == "nozzle":
                        conns.append({"line": tg or t, "from": f'{n["owner"]}.{n["label"]}',
                                      "to": f'{by[y]["owner"]}.{by[y]["label"]}'})
                    else:
                        q.append((y, tg or t))
    said.append("all equipment positions: placed by pid-to-layout, not given by the P&ID")
    dr = model["drawing"]
    return {"project": {"title": f'{dr.get("title") or "Unit"} - equipment layout',
                        "drawing_no": f'{dr.get("number") or "PID"}-LAY', "rev": "A",
                        "status": "PRELIMINARY - ASSUMED DIMENSIONS"},
            "equipment": eqs, "connections": conns}, said


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pid23d.reading", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reading", help="sheets/page_NN.json of the P&ID reader")
    ap.add_argument("-o", "--out", required=True, help="P&ID model to write (*_model.json)")
    ap.add_argument("--layout-draft", help="also write a first pid-to-layout input (YAML)")
    a = ap.parse_args(argv)
    try:
        with open(a.reading) as f:
            m = convert(json.load(f))
    except (OSError, ValueError, KeyError) as e:
        print(f"input error: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    with open(a.out, "w") as f:
        json.dump(m, f, indent=1)
    n = sum(1 for x in m["nodes"] if x["kind"] not in ("nozzle", "offpage", "tee", "end", "point"))
    print(f"{len(m['equipment'])} equipment, {n} inline items, "
          f"{len({e['tag'] for e in m['edges'] if e['tag']})} line tags -> {a.out}")
    for t in m["notes"] + m["assumptions"]:
        print("note:", t)
    if a.layout_draft:
        import yaml
        d, said = layout_draft(m)
        with open(a.layout_draft, "w") as f:
            f.write("# Draft from the P&ID. ASSUMED, replace with vendor drawings and the plot plan:\n")
            f.writelines(f"#   {s}\n" for s in said)
            yaml.safe_dump(d, f, sort_keys=False, allow_unicode=True)
        print(f"layout draft, {len(said)} assumptions listed in it -> {a.layout_draft}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
