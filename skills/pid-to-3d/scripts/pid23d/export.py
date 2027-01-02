"""Outputs: PCF per line (ISOGEN Piping Component File), MTO, check report, model JSON."""
import csv
import datetime as _dt
import json
import math
import os
from collections import OrderedDict, defaultdict

from . import platforms
from . import standards as S
from .internals import illustrate, illustrate_column, illustrate_pump, plain_pump
from .shapes import joints

SKEY = {"PIPE": None, "ELBOW": "ELBW", "TEE": "TEBW", "OLET": "WOBW", "FLANGE": "FLWN",
        "GASKET": None, "REDUCER-CONCENTRIC": "RCBW", "REDUCER-ECCENTRIC": "REBW", "CAP": "CPBW",
        "FLANGE-BLIND": "FBBL"}


SPINDLE = {(1, 0, 0): "EAST", (-1, 0, 0): "WEST", (0, 1, 0): "NORTH", (0, -1, 0): "SOUTH",
           (0, 0, 1): "UP", (0, 0, -1): "DOWN"}
MISC_NAME = {"fe": "FLOW ELEMENT", "flowelement": "FLOW ELEMENT", "ro": "RESTRICTION ORIFICE",
             "blind": "SPECTACLE BLIND", "specbreak": "SPEC BREAK", "spec": "SPEC BREAK",
             "trap": "STEAM TRAP", "steamtrap": "STEAM TRAP", "psv": "RELIEF VALVE"}


def _mm(p):
    return f"{p[0] * 1000:.1f} {p[1] * 1000:.1f} {p[2] * 1000:.1f}"


def write_pcf(m, outdir, name):
    """One PCF per pipeline reference (line tag), coordinates in mm, plant axes."""
    d = os.path.join(outdir, f"{name}_pcf")
    os.makedirs(d, exist_ok=True)
    files = []
    sup_by_tag = defaultdict(list)
    for s in getattr(m, "supports", []):
        sup_by_tag[s["tag"]].append(s)
    for tag, comps in m.line_tags().items():
        if not tag:
            continue
        cls = comps[0].get("cls", "")
        ins = tag.split("-")[-1] if tag.count("-") >= 4 else ""
        L = []
        L += ["ISOGEN-FILES ISOGEN.FLS", "UNITS-BORE MM", "UNITS-CO-ORDS MM", "UNITS-WEIGHT KGS",
              "UNITS-BOLT-DIA MM", "UNITS-BOLT-LENGTH MM"]
        L += [f"PIPELINE-REFERENCE {tag}", f"    PIPING-SPEC {cls}"]
        if cls in S.CLASS_RATING:          # a project class: its letter does not tell the pressure class
            L.append(f"    ATTRIBUTE1 {S.rating_text(cls, short=True)}")
        if cls in S.CLASS_SCHEDULE:        # pipe schedule, or the wall in mm
            L.append(f"    ATTRIBUTE2 {S.CLASS_SCHEDULE[cls]}")
        if ins:
            L.append(f"    INSULATION-SPEC {ins}")
        proj = m.ri.get("project", {})
        if proj.get("title"):
            L.append(f"    PROJECT-IDENTIFIER {proj.get('drawing_no', '')}")
        L.append(f"    DATE-DMY {_dt.date.today().strftime('%d/%m/%Y')}")
        for c in comps:
            t = c["type"]
            bore = S.dn(c["size"])
            if t == "PIPE":
                L += ["PIPE", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}"]
            elif t == "ELBOW":
                L += ["ELBOW", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}",
                      f"    CENTRE-POINT {_mm(c['cp'])}", "    SKEY ELBW", "    ANGLE 9000"]
            elif t == "TEE":
                bb = S.dn(c.get("branch_size", c["size"]))
                L += ["TEE", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}",
                      f"    CENTRE-POINT {_mm(c['cp'])}", f"    BRANCH1-POINT {_mm(c['bp'])} {bb}",
                      "    SKEY TEBW"]
            elif t == "OLET":
                bb = S.dn(c.get("branch_size", 0.75))
                L += ["OLET", f"    CENTRE-POINT {_mm(c['cp'])}", f"    BRANCH1-POINT {_mm(c['bp'])} {bb}",
                      "    SKEY WOBW"]
                if c.get("instrument"):
                    L.append(f"    ITEM-DESCRIPTION INSTRUMENT CONNECTION {c['instrument']}")
                if c.get("drain"):
                    L.append("    ITEM-DESCRIPTION DRAIN CONNECTION")
            elif t == "FLANGE":
                L += ["FLANGE", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}",
                      "    SKEY FLWN"]
            elif t == "GASKET":
                L += ["GASKET", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}"]
            elif t == "VALVE":
                L += ["VALVE", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}",
                      f"    SKEY {c.get('skey') or 'VVFL'}"]
                if c.get("stem"):
                    L.append("    SPINDLE-DIRECTION " + SPINDLE[tuple(int(x) for x in c["stem"])])
                desc = (c.get("vtype") or "").upper() + " VALVE"
                if c.get("item_tag"):
                    L.append(f"    TAG {c['item_tag']}")
                if c.get("actuated") and c.get("vtype") != "control":
                    desc += " ACTUATED"
                if c.get("pos"):
                    desc += f" {c['pos']}"
                L.append(f"    ITEM-DESCRIPTION {desc}")
                if c.get("instrument"):
                    L += ["END-CONNECTION-PIPELINE", f"    CO-ORDS {_mm(c['ep2'])} {bore}",
                          f"    CONNECTION-REFERENCE INSTRUMENT {c['instrument']}"]
            elif t == "STRAINER":
                L += ["FILTER", f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {bore}",
                      "    SKEY FIFL", "    ITEM-DESCRIPTION " + ("TEMPORARY STRAINER" if c.get("temporary") else "STRAINER")]
                if c.get("item_tag"):
                    L.append(f"    TAG {c['item_tag']}")
            elif t == "MISC":
                cp = [f"    CENTRE-POINT {_mm(c['cp'])}"] if c.get("cp") else []
                L += ["INSTRUMENT" if c.get("kind") in ("fe", "flowelement", "ro") else "MISC-COMPONENT",
                      f"    END-POINT {_mm(c['ep1'])} {bore}", f"    END-POINT {_mm(c['ep2'])} {S.dn(c.get('size2') or c['size'])}", *cp,
                      "    ITEM-DESCRIPTION " + MISC_NAME.get(c.get("kind"), "INLINE ITEM")]
                if c.get("item_tag"):
                    L.append(f"    TAG {c['item_tag']}")
            elif t == "REDUCER":
                big, small = (c["size"], c.get("size2", c["size"]))
                ecc = c.get("ecc")
                kw = "REDUCER-ECCENTRIC" if ecc else "REDUCER-CONCENTRIC"
                L += [kw, f"    END-POINT {_mm(c['ep1'])} {S.dn(big)}",
                      f"    END-POINT {_mm(c['ep2'])} {S.dn(small)}",
                      f"    SKEY {'REBW' if ecc else 'RCBW'}"]
                if ecc:
                    L.append("    FLAT-DIRECTION " + ("UP" if ecc.upper() == "FOT" else "DOWN"))
            elif t == "CAP":
                L += ["CAP", f"    END-POINT {_mm(c['ep1'])} {bore}", "    SKEY CPBW"]
            elif t == "BLIND":
                L += ["FLANGE-BLIND", f"    END-POINT {_mm(c['ep1'])} {bore}", "    SKEY FBBL"]
            elif t == "NOZZLE-END":
                L += ["END-CONNECTION-EQUIPMENT", f"    CO-ORDS {_mm(c['ep1'])} {bore}",
                      f"    CONNECTION-REFERENCE {c.get('equipment')}/{c.get('nozzle')}"]
            elif t == "BATTERY-LIMIT":
                L += ["END-CONNECTION-PIPELINE", f"    CO-ORDS {_mm(c['ep1'])} {bore}",
                      f"    CONNECTION-REFERENCE {c.get('text') or 'BATTERY LIMIT'}"
                      + (f" ({c['dwg']})" if c.get("dwg") else "")]
            elif t == "UNDERGROUND":
                L += ["END-CONNECTION-NULL", f"    CO-ORDS {_mm(c['ep1'])} {bore}",
                      f"    CONNECTION-REFERENCE {c.get('text') or 'UNDERGROUND'}"]
            if c.get("rating") and t in ("FLANGE", "GASKET", "VALVE"):     # not the class of the line
                L.append(f"    COMPONENT-ATTRIBUTE1 {S.rating_text(cls, True, c['rating'])}")
        for s in sup_by_tag.get(tag, []):
            L += ["SUPPORT", f"    CO-ORDS {_mm(s['at'])} {S.dn(s['size'])}", "    SKEY 01HG",
                  f"    NAME {s['type'].upper()}", f"    TAG {s['mark']}"]
        fn = os.path.join(d, tag.replace('"', "in").replace("/", "_") + ".pcf")
        with open(fn, "w") as f:
            f.write("\n".join(L) + "\n")
        files.append(fn)
    return files


def mto(m):
    """Material take-off rows (per line and in total)."""
    rows = []
    bolting = {id(m.components[i]): j for i, j in joints(m.components).items()}
    for tag, comps in m.line_tags().items():
        cls = comps[0].get("cls", "")
        n = S.std_names(cls)
        r = S.rating_text(cls)

        def sz(v):
            return S.size_text(v, cls)
        agg = OrderedDict()

        def add(key, qty, unit):
            if key not in agg:
                agg[key] = [0.0, unit]
            agg[key][0] += qty
        for c in comps:
            t, s = c["type"], c["size"]
            if t == "PIPE":
                L = math.dist(c["ep1"], c["ep2"])
                add(("Pipe", f"{sz(s)} {S.wall_text(s, cls)}, BE ({n['pipe']})", s), L, "m")
            elif t == "ELBOW":
                add(("Elbow", f"{sz(s)} 90 deg {'3D' if S.is_pn(cls) else 'LR'}, BW ({n['fitting']})", s), 1, "pc")
            elif t == "TEE":
                b = c.get("branch_size", s)
                d = f"{sz(s)} equal tee" if abs(b - s) < 1e-6 else f"{sz(s)} x {sz(b)} reducing tee"
                add(("Tee", d + f", BW ({n['fitting']})", s), 1, "pc")
            elif t == "OLET":
                b = c.get("branch_size", 0.75)
                add(("Olet", f"{sz(s)} x {sz(b)} weldolet (MSS SP-97)", s), 1, "pc")
            elif t == "REDUCER":
                b2 = c.get("size2", s)
                big, small = max(s, b2), min(s, b2)
                kind = "eccentric" if c.get("ecc") else "concentric"
                add(("Reducer", f"{sz(big)} x {sz(small)} {kind}, BW ({n['fitting']})", big), 1, "pc")
            elif t == "FLANGE":
                rt = c.get("rating")
                add(("Flange", f"{sz(s)} WN RF {S.rating_text(cls, rating=rt)} "
                               f"({S.std_names(cls, rt)['flange']})", s), 1, "pc")
            elif t == "GASKET":
                rt = c.get("rating")
                rr = S.rating_text(cls, rating=rt)
                add(("Gasket", f"{sz(s)} spiral wound, {rr} ({S.std_names(cls, rt)['gasket']})", s), 1, "pc")
                j = bolting[id(c)]
                if j:                               # None: the bolts are those of the other side of a wafer item
                    add(("Bolting", f"{sz(s)} {rr}: {j['n']} stud bolts {j['bolt']} x {j['stud'] * 1000:.0f} mm "
                                    "with 2 nuts each (set)", s), 1, "set")
            elif t == "VALVE":
                vt, r = c.get("vtype", "gate"), S.rating_text(cls, rating=c.get("rating"))
                ff = math.dist(c["ep1"], c["ep2"]) * 1000
                extra = f" {c['item_tag']}" if c.get("item_tag") else ""
                if c.get("small"):
                    add(("Valve", f"{sz(s)} {vt} valve{extra}, " + ("small bore, per piping class"
                         if S.is_pn(cls) else "socket weld / threaded, Class 800 (API 602)"), s), 1, "pc")
                elif vt == "control":
                    add(("Valve", f"{sz(s)} control valve{extra}, {r}, F-F {ff:.0f} mm "
                                  f"({n['control']})", s), 1, "pc")
                else:
                    std = n["butterfly" if vt == "butterfly" else "valve"]
                    act = " actuated (on-off)" if c.get("actuated") else ""
                    add(("Valve", f"{sz(s)} {vt} valve{act}{extra}, {'wafer' if vt == 'butterfly' else 'flanged RF'} "
                                  f"{r}, F-F {ff:.0f} mm ({std})", s), 1, "pc")
            elif t == "STRAINER":
                add(("Strainer", f"{sz(s)} {'temporary cone strainer in spool' if c.get('temporary') else 'strainer'}"
                                 f" {c.get('item_tag') or ''}".rstrip(), s), 1, "pc")
            elif t == "MISC":
                two = f" x {sz(c['size2'])}" if c.get("size2") else ""
                add(("Inline item", f"{sz(s)}{two} {MISC_NAME.get(c.get('kind'), 'inline item').lower()}"
                                    f" {c.get('item_tag') or ''}".rstrip(), s), 1, "pc")
            elif t == "CAP":
                add(("Cap", f"{sz(s)} cap / plug", s), 1, "pc")
            elif t == "BLIND":
                add(("Blind", f"{sz(s)} blind flange RF {r} ({n['blind']})", s), 1, "pc")
        for s_ in getattr(m, "supports", []):
            if s_["tag"] == tag:
                add(("Support", s_["type"], s_["size"]), 1, "pc")
                if s_.get("post"):
                    add(("Support", "post of the supports, grade to underside of pipe", ""), s_["post"], "m")
        for (cat, desc, s), (q, u) in agg.items():
            rows.append({"line": tag, "class": cls, "category": cat, "description": desc,
                         "size_in": s, "qty": round(q, 2) if u == "m" else int(round(q)), "unit": u})
    for mark, desc, q, u in platforms.rows(getattr(m, "platforms", [])):
        rows.append({"line": mark, "class": "", "category": "Platform", "description": desc, "size_in": "",
                     "qty": q if u != "pc" else int(round(q)), "unit": u})
    return rows


def write_mto(m, outdir, name):
    rows = mto(m)
    fn = os.path.join(outdir, f"{name}_mto.csv")
    with open(fn, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["line", "class", "category", "description", "size_in", "qty", "unit"])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    # totals
    tot = OrderedDict()
    for r in rows:
        k = (r["category"], r["description"], r["unit"])
        tot[k] = tot.get(k, 0) + r["qty"]
    fn2 = os.path.join(outdir, f"{name}_mto_total.csv")
    with open(fn2, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["category", "description", "qty", "unit"])
        for (c, d, u), q in sorted(tot.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            w.writerow([c, d, round(q, 1) if u != "pc" and u != "set" else int(q), u])
    return fn, fn2, rows, tot


def line_table(m):
    out = []
    for tag, comps in m.line_tags().items():
        L = sum(math.dist(c["ep1"], c["ep2"]) for c in comps if c["type"] == "PIPE")
        el = sum(1 for c in comps if c["type"] == "ELBOW")
        vv = [c for c in comps if c["type"] == "VALVE" and not c.get("small")]
        ends = [f"{c['equipment']}.{c['nozzle']}" for c in comps if c["type"] == "NOZZLE-END"]
        ends += [f"{c.get('text')} (BL)" for c in comps if c["type"] == "BATTERY-LIMIT"]
        ends += [f"{c.get('text')} (underground)" for c in comps if c["type"] == "UNDERGROUND"]
        out.append({"tag": tag, "size": max(c["size"] for c in comps), "class": comps[0].get("cls", ""),
                    "pipe_m": L, "elbows": el, "valves": len(vv), "ends": ends})
    out.sort(key=lambda r: (-r["size"], r["tag"]))
    return out


def write_report(m, outdir, name, mto_tot):
    lv = {"ERROR": 0, "WARN": 0, "INFO": 0}
    for i in m.issues:
        lv[i["level"]] = lv.get(i["level"], 0) + 1
    proj = m.ri.get("project", {})
    title = (proj.get("title") or name).replace(" - equipment layout", "")
    L = [f"# 3D piping check - {title}", "",
         f"P&ID: {m.g.model.get('drawing', {}).get('number', '')} rev "
         f"{m.g.model.get('drawing', {}).get('rev', '')} ({m.g.model.get('drawing', {}).get('title', '')})  ",
         f"Layout: {proj.get('drawing_no', '')} rev {proj.get('rev', '')}", "",
         f"**{lv['ERROR']} error(s), {lv['WARN']} warning(s), {lv['INFO']} note(s) to review.**", ""]
    L += ["## Findings", "", "| Level | Line / item | Finding | Rule |", "|---|---|---|---|"]
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    for i in sorted(m.issues, key=lambda x: order.get(x["level"], 3)):
        L.append(f"| {i['level']} | {i['where'] or ''} | {i['text']} | {i['rule']} |")
    if not m.issues:
        L.append("| - | - | none | - |")
    L += ["", "## Checks passed and notes", ""]
    L += [f"- {n}" for n in m.notes] or ["- none"]
    L += _brought_down(m) + _platforms(m)
    L += ["", "## Lines", "", "| Line | Size | Class | Pipe (m) | Elbows | Valves | Equipment ends |",
          "|---|---|---|---|---|---|---|"]
    for r in line_table(m):
        L.append(f"| `{r['tag']}` | {S.size_text(r['size'], r['class'])} | {r['class']} | {r['pipe_m']:.1f} | {r['elbows']} | "
                 f"{r['valves']} | {', '.join(r['ends'])} |")
    L += ["", "## Material take-off (total)", "", "| Category | Description | Qty | Unit |", "|---|---|---|---|"]
    for (c, d, u), q in sorted(mto_tot.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        L.append(f"| {c} | {d} | {q:.1f} | {u} |" if u in ("m", "m2") else f"| {c} | {d} | {int(q)} | {u} |")
    L += ["", "## Basis", "",
          "- Line topology, branches and every inline item in flow order: the P&ID model.",
          "- Equipment, nozzles, rack and roads: the layout (`*_routing_input.json`).",
          "- Dimensions, ASME classes: pipe ASME B36.10M; fittings ASME B16.9 (LR elbows); flanges ASME B16.5 "
          "(NPS 26 and 30: B16.47 Series A); valves ASME B16.10; butterfly valves API 609 / EN 558; control valves "
          "ISA-75.08. PN classes: EN 10220, EN 10253-2 (3D elbows), EN 1092-1 type 11, EN 558.",
          "- " + _class_basis(m),
          "- Insulation thickness from the insulation code (H 50 mm, PT 25 mm, E 40 mm) - replace with the "
          "project piping class and insulation schedule.",
          "- Rules: operating valves within 2.0 m of grade or with a platform (ABS Ergonomic Notations 2021, OSHA 1910 subpart D); 5 D straight before end-suction pumps "
          "(ANSI/HI 9.6.6); swing checks not in downward flow; 25 mm clear between lines incl. flanges and "
          "insulation; relief lines free-draining (API 521); support spans ASME B31.1 Table 121.5; "
          "5 m headroom over roads.",
          "- Preliminary piping model for layout review and quantities. Not stress-checked, not issued for "
          "construction: piping stress analysis, a piping designer's review and the project's piping "
          "specification govern."]
    fn = os.path.join(outdir, f"{name}_3d_check.md")
    with open(fn, "w") as f:
        f.write("\n".join(L) + "\n")
    return fn


def _brought_down(m):
    """Report section on the valves that came down along their line, and on those that stay up."""
    L = ["", "## Valves brought down", "",
         "| Line | Valve | Was at | Now at | Pipe from the nozzle or end to the valve |", "|---|---|---|---|---|"]
    for v in m.lowered:
        L.append(f"| {v['line']} | {v['type']} {S.size_text(v['size'], '')} | EL {v['from_el']:.2f} | EL {v['to_el']:.2f} | {v['pipe']:.1f} m |")
    L = L + ["", "They are worked from grade now. The pipe up to the valve cannot be shut off at the vessel any more: where the process or the "
             "site rules ask for a valve at the nozzle, list its line number or tag under `valves_at_nozzle`."] if m.lowered else []
    stay = {}
    for c in m.components:
        if c["type"] == "VALVE" and c.get("platform"):
            stay.setdefault(c.get("stays") or "its line runs from above to a nozzle above grade: bringing the valve down would take a loop with a low point", []).append(
                f"{c['tag']} {S.size_text(c['size'], '')}")
    if stay:
        L += ["", "## Valves that stay up", ""] + [f"- {', '.join(sorted(set(v)))}: {k}." for k, v in stay.items()]
    return L


def _platforms(m):
    """Report section on the access to the valves above the reach from grade."""
    ps = getattr(m, "platforms", [])
    if not ps:
        return []
    A = S.access
    L = ["", "## Removable platforms", "",
         "A handwheel above the reach from grade that could not come down gets a platform. All its joints are bolted, so it can be "
         "taken away for maintenance. Beside other equipment it stands on its own posts and nothing is welded to the equipment; on a column or "
         "a vertical vessel the shell carries it: the brackets are bolted to clips that the vessel maker welds on. "
         "Switch: `platforms: false` in the config.", "",
         "| Platform | Floor | Size | Stands on | Valve | Handwheel above the floor | Reach |", "|---|---|---|---|---|---|---|"]
    for p in ps:
        for k, v in enumerate(p["valves"]):
            head = f"| {p['mark']} | EL {p['floor_el']:.2f} | {p['size'][0]:.2f} x {p['size'][1]:.2f} m | {p['on']} " if not k else "| | | | "
            L.append(head + f"| {v['item'] or v['line']} {v['type']} {S.size_text(v['size'], '')} | {v['above_floor']:.2f} m | "
                     f"{v['reach']:.2f} m |")
        if not p["valves"]:
            L.append(f"| {p['mark']} | EL {p['floor_el']:.2f} | {p['size'][0]:.2f} x {p['size'][1]:.2f} m | {p['on']} | {p['use']} | | |")
    L.append("")
    if any(p["posts"] == "ring" for p in ps):
        L.append("- Loads of the platforms and ladders on the shell and its clips go to the vessel maker.")
    for p in ps:
        if p["open_edge"] > 0.1:
            L.append(f"- {p['mark']}: {p['open_edge']:.1f} m of its edge has no top rail because the handwheel, a pipe or the equipment "
                     "stands there: close what is left of the opening on site (chain or removable bar).")
        if p["posts"] == "posts" and p["floor_el"] > 5:
            L.append(f"- {p['mark']}: {p['floor_el']:.1f} m high on a small base: tie its posts to a structure or foundation beside it, "
                     "the structural engineer decides.")
        if p.get("flight", p["floor_el"]) > A("ladder_fall_arrest"):
            L.append(f"- {p['mark']}: the ladder is over {A('ladder_fall_arrest')} m: fall arrest or a ladder safety system is needed "
                     "(OSHA 1910.28(b)(9)).")
        if p.get("flight", p["floor_el"]) > A("ladder_landing"):
            L.append(f"- {p['mark']}: the ladder is over {A('ladder_landing'):g} m: add an intermediate landing (ABS 4/3.5), not drawn.")
    used = ("level_stem", "level_stem_2", "upright_stem", "upright_stem_2", "large_wheel", "wheel_clear", "reach", "reach_both", "headroom",
            "passage", "platform_width", "platform_length", "rail", "midrail", "toeboard", "rail_posts", "rung", "ladder_width",
            "ladder_back", "ladder_side", "ladder_front", "ladder_top", "ladder_flare", "gate", "load", "gap", "floor_depth") + (("post_span", "overhang") if any(p["posts"] != "ring" for p in ps) else ()) + (
                ("ladder_landing", "cage_from", "cage_start", "cage_hoops", "cage_size", "bracket_span") if any(p["posts"] == "ring" for p in ps) else ())
    L += ["- Steel sections and posts are assumed; a structural engineer designs them and the anchors.", "",
          "| Rule | Value (m; load in kN/m2) | Source |", "|---|---|---|"]
    for k in used:
        v, src = S.ACCESS[k]
        v = " to ".join(f"{x:g}" for x in v) if isinstance(v, tuple) else f"{v:g}" if v else "-"
        L.append(f"| {k.replace('_', ' ')} | {v} | {src} |")
    return L


def _class_basis(m):
    used = sorted({c.get("cls") or "" for c in m.components} - {""})
    given = [c for c in used if c in S.CLASS_RATING]
    rest = [c for c in used if c not in S.CLASS_RATING]
    out = []
    if given:
        out.append("Pressure class and wall as given for the piping classes: "
                   + ", ".join(f"{c} = {S.rating_text(c)}, {_wall_basis(c)}" for c in given))
    if rest:
        out.append("Pressure class from the first letter of the piping class in the line tag (A = 150, B = 300, ...), "
                   "standard wall: " + ", ".join(rest))
    return ". ".join(out) + "."


def _wall_basis(cls):
    sch = S.CLASS_SCHEDULE.get(cls)
    if sch is not None:
        return f"{sch:g} mm wall" if isinstance(sch, (int, float)) else f"schedule {sch}"
    return "wall of the EN 1092-1 flange neck (assumed)" if S.is_pn(cls) else "standard wall (assumed)"


def model_json(m):
    eqs = []
    for e in m.ri["equipment"]:                     # no drawing: a typical inside, for the X-ray view of the page only
        pid = (m.g.model.get("equipment") or {}).get(e["tag"]) or {}
        trays = (pid.get("callout") or {}).get("TRAYS")
        inside = None
        if e["type"] == "heat_exchanger" and not e.get("vendor"):
            inside = illustrate(e)
        elif (e["type"] == "column" or trays) and not e.get("vendor"):
            inside = illustrate_column(e, m.ri["nozzles"], trays)
        elif e["type"] == "pump" and not (e.get("vendor") or {}).get("axis"):
            inside = illustrate_pump(e, m.ri["nozzles"])
        if e["type"] == "pump" and not inside and not e.get("vendor"):
            e = {**e, "outside": plain_pump(e, m.ri["nozzles"])}
        eqs.append({**e, "inside": inside} if inside else e)
    comps = []
    for c in m.components:
        d = {k: v for k, v in c.items() if k not in ("leg",)}
        d["od"] = round(S.od_m(c["size"], c.get("cls")), 4)
        ins = (c.get("tag") or "").split("-")[-1] if (c.get("tag") or "").count("-") >= 4 else ""
        d["ins"] = S.insulation_m(ins)
        if c["type"] in ("FLANGE", "VALVE", "STRAINER", "BLIND", "GASKET"):
            f = S.flange(c["size"], c.get("cls"), c.get("rating"))
            d["fod"] = f["od"]
            d["fthk"] = f["thk"]
        if c["type"] == "ELBOW":
            d["A"] = S.elbow_a(c["size"])
        if c["type"] == "REDUCER":
            d["od2"] = round(S.od_m(c.get("size2", c["size"]), c.get("cls")), 4)
        comps.append(d)
    return {"project": m.ri.get("project", {}), "plot": m.ri["plot"], "equipment": eqs,
            "nozzles": m.ri["nozzles"], "bodies": m.ri.get("bodies", {}), "components": comps, "supports": getattr(m, "supports", []),
            "platforms": [{k: v for k, v in p.items() if k != "solid"} for p in getattr(m, "platforms", [])],
            "issues": m.issues, "notes": m.notes,
            "lines": [{"tag": r["tag"], "size": r["size"], "class": r["class"],
                       "pipe_m": round(r["pipe_m"], 1), "elbows": r["elbows"], "valves": r["valves"]}
                      for r in line_table(m)],
            "pid": m.g.model.get("drawing", {})}


def write_json(m, outdir, name):
    fn = os.path.join(outdir, f"{name}_3d_model.json")
    d = model_json(m)
    d["bodies"] = {k: b["file"] for k, b in d["bodies"].items()}        # their triangles stay in their own files
    with open(fn, "w") as f:
        json.dump(d, f, indent=1, default=float)
    return fn
