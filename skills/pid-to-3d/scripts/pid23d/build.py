"""Build the 3D piping model: P&ID topology + layout positions -> routed lines with
fittings, flanges, valves and instruments at standard dimensions."""
import copy
import json
import math
import re

import numpy as np

from . import standards as S
from . import equipment, structure, vendor
from .pidgraph import BREAKS, INLINE, PIDGraph, parse_tag
from .envelope import VERTICAL, deepest, points, solids, wheel_points
from .router import BEND, DIRS, Router, dir_index, on_axis, simplify
from .shapes import SMALL, sized, valve_size, valve_sizes

UNDERGROUND_TEXT = re.compile(r"\b(HCD|CD|OD|AD|OWS|SEWER|DRAIN)\b", re.I)
FLANGED = {"valve", "check", "onoff", "control", "cv", "regulator", "strainer", "fe",
           "flowelement", "ro", "blind", "psv", "trap", "steamtrap"}


def vec(p):
    return np.array(p, float)


def unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def r3(p):
    return [round(float(v), 4) for v in p]


class Issue(list):
    def add(self, level, where, text, rule=""):
        self.append({"level": level, "where": where, "text": text, "rule": rule})


class Model3D:
    def __init__(self, pid_model, routing_input, config=None, spools=None):
        self.cfg = config or {}
        self.spools = {**(self.cfg.get("spools") or {}), **(spools or {})}      # nozzle node: pipe between nozzle and valve, m
        self._again = None if spools else (copy.deepcopy(pid_model), copy.deepcopy(routing_input), config)
        S.clear_classes()
        for src in (pid_model.get("classes"), self.cfg.get("classes")):
            S.set_classes(src)
        self.issues = Issue()
        self.notes = []
        self._drop, self.lowered = {}, []          # valves placed further along their line, nearer to grade
        if self.cfg.get("vendor_pumps") or self.cfg.get("vendor_equipment"):
            pid_model, routing_input = vendor.apply(pid_model, routing_input, self.cfg.get("vendor_pumps") or {},
                                                    self.issues, self.notes)
            equipment.apply(pid_model, routing_input, self.cfg.get("vendor_equipment") or {},
                            self.issues, self.notes)
        self.notes += structure.frames(routing_input)
        self.notes += structure.piers(routing_input)
        self.valves = vendor.valves(self.cfg.get("vendor_valves") or {}, pid_model["nodes"], self.issues, self.notes)
        self.reliefs = vendor.relief_valves(self.cfg.get("relief_valves") or {}, pid_model["nodes"], self.notes)
        self.valve_sizes = valve_sizes(self.cfg.get("valve_sizes") or {})
        self.g = PIDGraph(pid_model)
        self.ri = routing_input
        self.components = []          # every component of every line
        self.legs = []                # routed polylines with their items
        self.lines = {}               # line tag -> info
        self.eq = {e["tag"]: e for e in self.ri["equipment"]}
        self.noz = {}
        for n in self.ri["nozzles"]:
            self.noz.setdefault(n["equipment"], []).append(n)
            e = self.eq.get(n["equipment"])
            if e and e["type"] in VERTICAL and n["dir"][2] < -0.9 and n["EL"] > e.get("base_el", 0.0) + 0.05 and not e.get("vendor"):
                e["bottom_el"] = round(n["EL"] + 0.02, 3)            # the layout gives the skirt: the shell starts at the bottom nozzle

    # ================================================================ mapping
    def map_nozzle(self, node):
        tag, lab, nk = node.get("owner"), node.get("label"), node.get("nkind")
        cands = self.noz.get(tag, [])
        if not cands:
            return None
        explicit = self.cfg.get("nozzle_map", {}).get(f"{tag}.{lab or nk}")
        if explicit:
            for c in cands:
                if c["id"] == explicit:
                    return c
        for c in cands:
            if lab and c["id"] == lab:
                return c
        for c in cands:                                   # nozzle without a label: id of the layout draft
            if c["id"] == f"n{node['id']}":
                return c
        alias = {"suction": ("S", "SUC", "SUCTION"), "discharge": ("D", "DIS", "DISCHARGE")}
        for c in cands:
            if nk in alias and c["id"].upper() in alias[nk]:
                return c
        for c in cands:
            if nk and nk in (c.get("service") or "").lower():
                return c
        return None

    def tie_in(self, node, other_pts, size):
        """Battery-limit point of an off-page connector: from the config, else at a rack end."""
        text = node.get("text", "")
        cfg = self.cfg.get("tie_ins", {}).get(text)
        if cfg:
            if cfg.get("underground"):
                return {"underground": True}
            return {"F": np.round(vec(cfg["at"]), 3), "d": unit(vec(cfg.get("dir", [1, 0, 0]))), "text": text}
        if UNDERGROUND_TEXT.search(text) and node.get("utility"):
            return {"underground": True}
        racks = [e for e in self.ri["equipment"] if e["type"] == "rack"]
        if not racks:
            (ox, oy), (w, h) = self.ri["plot"]["origin"], self.ri["plot"]["size"]
            c = np.mean(other_pts, 0) if other_pts else vec([ox + w / 2, oy + h / 2, 3])
            cands = [(abs(c[0] - ox), [ox + 0.3, c[1], 3.5], [1, 0, 0]),
                     (abs(ox + w - c[0]), [ox + w - 0.3, c[1], 3.5], [-1, 0, 0]),
                     (abs(c[1] - oy), [c[0], oy + 0.3, 3.5], [0, 1, 0]),
                     (abs(oy + h - c[1]), [c[0], oy + h - 0.3, 3.5], [0, -1, 0])]
            _, at, d = min(cands, key=lambda t: t[0])
            return {"F": vec(at), "d": vec(d), "text": text}
        rk = racks[0]
        xs = [p[0] for p in rk["footprint"]]
        ys = [p[1] for p in rk["footprint"]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        along_x = (x1 - x0) >= (y1 - y0)
        tiers = sorted(rk["tiers"])
        flare = bool(re.search(r"FLARE|FLG|FL\b", text, re.I))
        util = node.get("utility") or flare
        tier = tiers[-1] if util else tiers[0]
        z = tier + 0.5
        used = self._used_ties()
        step = 0.75
        first = node.get("incoming", False)
        for k in range(12):
            off = [0, 1, -1, 2, -2, 3, -3, 4, -4, 5, -5, 6][k] * step
            if along_x:
                P = vec([x0 + 0.3 if first else x1 - 0.3, (y0 + y1) / 2 + off, z])
                d = vec([1, 0, 0] if first else [-1, 0, 0])
                lo, hi = y0 + 0.4, y1 - 0.4
                q = P[1]
            else:
                P = vec([(x0 + x1) / 2 + off, y0 + 0.3 if first else y1 - 0.3, z])
                d = vec([0, 1, 0] if first else [0, -1, 0])
                lo, hi = x0 + 0.4, x1 - 0.4
                q = P[0]
            if not (lo <= q <= hi):
                continue
            if all(np.linalg.norm(P - u) > max(0.75, S.od_m(size) / 2 + 0.45) for u in used):
                break
        self._ties.append(P)
        return {"F": P, "d": d, "text": text}

    def _used_ties(self):
        pts = list(self._ties)
        for t in self.cfg.get("tie_ins", {}).values():
            if isinstance(t, dict) and t.get("at"):
                pts.append(vec(t["at"]))
        return pts

    # ================================================================ items
    def item_block(self, it, cls):
        """Length along the pipe of an inline item (without its flanges), m."""
        node, k = it["node"], it["kind"]
        s, cls = max(it["size_before"], it["size_after"]), self._icls(it, cls)
        if node.get("tag") in self.valves:
            return self.valves[node["tag"]]["ff"]
        if k in ("valve",):
            return S.valve_ff(node.get("vtype", "gate"), s, cls)
        if k == "check":
            return S.valve_ff("check", s, cls)
        if k in ("onoff",):
            return S.valve_ff("ball", s, cls)
        if k in ("control", "cv", "regulator"):
            return S.cv_ff(s, cls)
        if k == "strainer":
            return round(max(0.15, 1.5 * S.od_m(s)), 3)
        if k == "reducer":
            return S.reducer_h(s)
        if k in BREAKS:
            return 0.0
        if k == "psv" and node.get("tag") in self.reliefs:
            v = self.reliefs[node["tag"]]
            return v["inlet"]["face"] + v["outlet"]["face"]
        if k == "psv":
            return S.valve_ff("globe", s, cls)
        if k == "flange":
            return 2 * S.flange(s, cls)["y"]
        if k in ("fe", "flowelement", "ro"):
            return 0.01
        if k in ("tap", "stub"):
            return 0.0
        if k in ("bp_open", "bp_close"):
            return 2 * S.tee_c(s)
        return 0.1

    def _icls(self, it, cls):
        """Piping class of an inline item: of its own line number, else of the network."""
        tag = it.get("tag_after") or it.get("tag_before")
        return self._cls(tag) if parse_tag(tag) else cls

    def _high(self, classes):
        """The class with the highest pressure rating."""
        num = lambda c: float(re.sub(r"\D", "", str(S.rating_of(c))) or 0)
        return max(classes, key=num)

    def _irating(self, it, cls):
        """Rating of a vendor's valve when it differs from the class of its line, else None."""
        r = self.valves.get(it["node"].get("tag"), {}).get("rating") \
            or self.reliefs.get(it["node"].get("tag"), {}).get("inlet", {}).get("rating")
        r = S.parse_rating(r) if r else None
        return r if r != S.rating_of(self._icls(it, cls)) else None

    def bypass_min(self, size, cls):
        """Distance between the two station tee centres needed for the bypass loop."""
        return (2 * S.elbow_a(size) + S.valve_ff("globe", size, cls)
                + 2 * S.flange(size, cls)["y"] + 0.1)

    def zone_length(self, items, cls):
        L = 0.0
        prev_fl = False
        for it in items:
            b = self.item_block(it, cls)
            s = max(it["size_before"], it["size_after"])
            if it["kind"] in FLANGED:
                y = S.flange(s, self._icls(it, cls), self._irating(it, cls))["y"]
                mate = (s, self._irating(it, cls) or S.rating_of(self._icls(it, cls)))
                L += b + (0 if prev_fl == mate else 2 * y + (0.05 if prev_fl else 0))
                prev_fl = mate
            else:
                L += b + (0.16 if it["kind"] in ("tap", "stub") else 0.05)
                prev_fl = False
        return L

    # ================================================================ build
    def build(self):
        self._ties = []
        self._left_out = set()
        blow = self._relief_valves()
        nets = self.g.networks()
        plans = []
        for ni, net in enumerate(nets):
            seen_notes = len(self.notes)
            if any(n in blow for n in net["nodes"]):          # built already: the valve stands on its nozzle
                continue
            p = self._plan(ni, net)
            if p:
                plans.append(p)
            elif len(self.notes) > seen_notes:      # vendor's vent / drain, said so in a note
                self._left_out.update(net["nodes"])
        extra = []
        for p in plans:
            for t in p["terms"]:
                if "F" in t:
                    extra += [tuple(t["F"])] + ([tuple(t["P"])] if "P" in t else [])
        for leg in self.legs:
            extra += leg["pts"]
        self.router = Router(self.ri, extra_points=extra)
        for i, leg in enumerate(self.legs):
            self.router.occupy(leg["pts"], S.od_m(leg["net"]["size"]) + 0.1, len(nets) + 10 + i)
            self.router.eq_index[leg["net"]["relief_line"]] = self.router.eq_index.get(leg["start"]["owner"], -9)
        done = len(self.legs)
        for p in plans:                             # nobody passes right in front of an end still to be routed
            for t in p["terms"]:
                if p["kind"] == "routed" and "P" in t and on_axis(t["d"]):
                    self.router.occupy([tuple(t["F"]), tuple(t["P"] + t["d"] * 0.5)], S.od_m(t["size"]), p["idx"])
        plans.sort(key=lambda p: -p["size"])
        for p in plans:
            if p["kind"] == "stub":
                self._stub_network(p)
            elif p["kind"] == "underground":
                self._underground(p)
            else:
                self._route_network(p)
        for leg in self.legs[done:]:
            self._geometry(leg)
        self._complete()
        self._supports()
        self._number_supports()
        if self._checks() is False:                 # built again with a spool under a valve
            return self
        for (what, cls, size), used in S.GAPS.items():
            self.issues.add("WARN", cls or what, f"no {what} {S.size_text(size, cls)} in the "
                            f"{S.rating_text(cls) + ' ' if cls else ''}table: the dimension of "
                            f"{S.size_text(used, cls)} was used; get the vendor's", "dims.py")
        return self

    def _relief_valves(self):
        """Relief valves that stand on a nozzle pointing up and blow into a line: the inlet pipe and the angle body are
        built first, then the outlet flange is a nozzle where the outlet line starts. Returns the nodes built."""
        built = set()
        for r in [n["id"] for n in self.g.nodes.values() if n.get("kind") == "psv" and n["id"] in self.g.adj]:
            node = self.g.nodes[r]
            start = next((n for n in self._chain(r) if self.g.kind(n) == "nozzle"), None)
            ln = self.map_nozzle(self.g.nodes[start]) if start is not None else None
            if ln is None or ln["dir"][2] < 0.99:
                continue
            cut = self.g.cut_relief(r)
            if cut is None:                         # to the open: the outlet pipe keeps its own size and number
                self._open_relief(r, start)
                continue
            _, out, s_in, s_out = cut
            tag = node.setdefault("tag", f"PSV-{r}")
            if tag not in self.reliefs:
                cls = self._cls(self.g.edge_tag(*next((r, m) for m in self.g.adj[r])))
                self.reliefs[tag] = {"assumed": True, **{
                    k: {"size": z, "rating": S.rating_of(cls), "face": max(S.valve_ff("globe", z, cls) / 2, S.flange(s_in + s_out - z, cls)["od"] / 2 + 0.06)}
                    for k, z in (("inlet", s_in), ("outlet", s_out))}}
            net = next(n for n in self.g.networks() if r in n["nodes"])
            p = self._plan(-1, net)
            if not p or p["kind"] != "stub":
                self.issues.add("ERROR", tag, "the relief valve does not stand upright on its nozzle: not built", "API 521")
                continue
            line = next((n for n in self.g.networks() if out in n["nodes"]), None)
            F = vec([ln["E"], ln["N"], ln["EL"]])
            side = self._relief_side(F, line, ln)
            p["relief_side"], p["relief_line"] = side, tag
            self._stub_network(p)
            self._geometry(self.legs[-1])
            v = next((c for c in self.legs[-1]["comps"] if c.get("kind") == "psv"), None)
            built.update(net["nodes"])
            if v is None:
                continue
            f = v["ep2"]
            self.legs[-1]["pts"] = [tuple(F), tuple(v["cp"])]
            self.noz[tag] = [{"id": "OUT", "equipment": tag, "E": f[0], "N": f[1], "EL": f[2], "dir": list(side),
                              "vendor": True, "rating": self.reliefs[tag]["outlet"]["rating"], "relief": True}]
        return built

    def _open_relief(self, r, start):
        g, tag = self.g, self.g.nodes[r].get("tag")
        path = g.path({"adj": g.adj}, start, r)
        out = [m for m in g.adj[r] if m not in path]
        if not tag or tag in self.reliefs or len(out) != 1:
            return
        e_in, e_out = g.adj[r][path[-2]], g.adj[r][out[0]]
        s_in, s_out = g.edge_size(path[-2], r), g.edge_size(r, out[0])
        if s_in == s_out:
            return
        cls = self._cls(e_in.get("_tag"))
        self.reliefs[tag] = {"assumed": True, "line": e_out.get("_tag"), **{
            k: {"size": z, "rating": S.rating_of(cls), "face": max(S.valve_ff("globe", z, cls) / 2,
                                                                   S.flange(s_in + s_out - z, cls)["od"] / 2 + 0.06)}
            for k, z in (("inlet", s_in), ("outlet", s_out))}}
        e_out["_tag"], e_out["_size"] = e_in.get("_tag"), s_in

    def _chain(self, r):
        """Nodes on both sides of r up to the first junction or end."""
        out = []
        for m in self.g.adj[r]:
            prev, n = r, m
            out.append(n)
            while len(self.g.adj[n]) == 2:
                prev, n = n, next(x for x in self.g.adj[n] if x != prev)
                out.append(n)
        return out

    def _relief_side(self, F, line, ln):
        """Direction of the outlet: towards the end of its line, clear of the pipes of the nozzles beside it."""
        to = [t for t in (line or {}).get("terminals", []) if self.g.kind(t) == "offpage"]
        at = None
        for t in to:
            c = self.cfg.get("tie_ins", {}).get(self.g.nodes[t].get("text")) or {}
            at = c.get("at")
        if at is None:
            rk = [e for e in self.ri["equipment"] if e["type"] == "rack"]
            at = np.mean(rk[0]["footprint"], 0) if rk else F
        want = vec([at[0] - F[0], at[1] - F[1], 0.0])
        others = [vec([n["E"], n["N"], 0]) - vec([F[0], F[1], 0]) for n in self.noz.get(ln["equipment"], [])
                  if n is not ln and n["dir"][2] > 0.5]
        best = None
        for d in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]):
            d = vec(d)
            hit = any(o @ d > 0 and np.linalg.norm(o - d * (o @ d)) < 0.5 for o in others)
            c = (hit, -float(want @ d))
            if best is None or c < best[0]:
                best = (c, d)
        return best[1]

    def _complete(self):
        """Every inline item of the P&ID must be in the 3D model: say so when one is not."""
        done = set(self._left_out)
        for leg in self.legs:
            for pl in leg.get("placed", []):
                done.add(pl["id"])
                for items, end, _ in pl.get("stubs") or []:
                    done.update(i["id"] for i in items)
                    done.add(end["id"])
        for st in self.g.station_of.values():
            done.add(st["valve"]["id"])
        for n in self.g.nodes.values():
            if n.get("kind") in INLINE and n["id"] in self.g.adj and n["id"] not in done:
                name = n.get("tag") or n.get("inst") or n.get("vtype") or n["kind"]
                tag = next((e.get("_tag") for e in self.g.adj[n["id"]].values() if e.get("_tag")), None)
                self.issues.add("ERROR", tag or "", f"P&ID item {name} ({n['kind']}) is not in the "
                                "3D model", "P&ID is the master")

    def _middle(self, leg, segs, s_cum, blocks, placed, cls):
        """Items between two branches of a line: placed between those tees, in P&ID order."""
        net = leg["net"].get("net")
        path = leg.get("nodes") or []
        if not net or not path or not net["junctions"]:
            return []
        on = [n for n in path if n in net["junctions"]]
        # arc length of each junction: the tee of the branch that hangs on it
        at = {}
        for te in leg["tees"]:
            if te["child"]["nodes"][-1] in on:
                at.setdefault(te["child"]["nodes"][-1], te["s"])
        if leg["parent"] is not None and on:        # a branch ends at the line it joins
            at[on[-1]] = s_cum[-1]
        known = [at[j] for j in on if j in at]
        if known != sorted(known):
            self.issues.add("WARN", leg["net"]["tag"], "branches join the header in another order "
                            "than on the P&ID", "P&ID is the master")
        out = []
        for j1, j2 in zip(on, on[1:]):
            seg = path[path.index(j1):path.index(j2) + 1]
            items = [i for i in self.g.items_on(net, seg)]
            if not items:
                continue
            busy = blocks + [(p["s0"], p["s1"], "item", p) for p in placed + out]
            got, end = self._pack(items, segs, s_cum, busy, at.get(j1, 0.0), +1, cls, False, leg,
                                  leg["start"])
            if j2 in at and end > at[j2] + 1e-6:
                self.issues.add("WARN", leg["net"]["tag"], "no room between two branches for "
                                f"{', '.join(self._iname(i) for i in items)}: placed further along",
                                "P&ID order")
            out += got
        return out

    def _cls(self, tag):
        t = parse_tag(tag)
        if t:
            return t["cls"]
        if "default_class" in self.cfg:
            return self.cfg["default_class"]
        if not hasattr(self, "_common_cls"):
            from collections import Counter
            cnt = Counter()
            for a in self.g.adj:
                for b, e in self.g.adj[a].items():
                    pt = parse_tag(e.get("_tag"))
                    if pt:
                        cnt[pt["cls"]] += 1
            self._common_cls = cnt.most_common(1)[0][0] if cnt else "A1"
        return self._common_cls

    def _plan(self, ni, net):
        g = self.g
        terms = []
        for t in net["terminals"]:
            node = g.nodes[t]
            k = node.get("kind")
            nb = net["adj"][t][0] if net["adj"][t] else None
            size = g.edge_size(t, nb) if nb is not None else S.size_in(node.get("size"), 2.0)
            tag = g.edge_tag(t, nb) if nb is not None else None
            terms.append({"id": t, "node": node, "kind": k, "size": size, "tag": tag})
        nozzles = [t for t in terms if t["kind"] == "nozzle"]
        offp = [t for t in terms if t["kind"] == "offpage"]
        if not nozzles and not offp:
            return None
        if len(terms) == 1:
            return None                                   # instrument / manway nozzle only
        size = max(t["size"] for t in terms)
        tags = [t["tag"] for t in terms if t["tag"]]
        base_tag = max(tags, key=lambda s: S.size_in(s.split("-")[0], 0)) if tags else None
        cls = self._cls(base_tag)
        # anchors
        pts = []
        for t in nozzles:
            ln = self.map_nozzle(t["node"])
            if ln is None:
                where = f'{t["node"].get("owner")}.{t["node"].get("label") or t["node"].get("nkind")}'
                if t["node"].get("nkind") in ("vent", "drain") and not t["tag"]:
                    self.notes.append(f"{where}: casing vent / drain, part of the vendor package "
                                      "(not modelled)")
                else:
                    self.issues.add("WARN", where, "P&ID nozzle not found in the layout: "
                                    "add it to the layout input (same id) or to nozzle_map")
                continue
            t["F"] = np.round(vec([ln["E"], ln["N"], ln["EL"]]), 3)      # the grid is in whole mm
            t["d"] = unit(vec(ln["dir"]))
            t["owner"] = t["node"]["owner"]
            if not on_axis(t["d"]) and abs(t["d"][2]) > 1e-3:
                self.issues.add("ERROR", f'{t["owner"]}.{ln["id"]}', "the nozzle is neither level nor vertical: "
                                "its line cannot be routed")
                continue
            t["lnoz"] = ln
            t["pump_suction"] = (t["node"].get("nkind") == "suction"
                                 or (self.eq.get(t["owner"], {}).get("type") == "pump"
                                     and ln["id"].upper().startswith("S")))
            pts.append(t["F"])
        located = [t for t in nozzles if "F" in t]
        if not located:
            return None
        opens = [t for t in terms if t["kind"] in ("point", "end")]
        if len(located) == 1 and not offp and opens:
            t = located[0]
            path = g.path(net, t["id"], opens[0]["id"])
            items = g.items_on(net, path)
            return {"kind": "stub", "net": net, "terms": [t], "items": items, "size": t["size"],
                    "cls": cls, "tag": base_tag, "end": opens[0]}
        for t in offp:
            ti = self.tie_in(t["node"], pts, t["size"])
            if ti.get("underground"):
                t["underground"] = True
            else:
                t.update(ti)
        under = [t for t in offp if t.get("underground")]
        if under and len(located) == 1 and len(terms) == 2:
            t = located[0]
            path = g.path(net, t["id"], under[0]["id"])
            items = g.items_on(net, path)
            return {"kind": "underground", "net": net, "terms": [t], "items": items,
                    "size": t["size"], "cls": cls, "tag": base_tag, "end": under[0]}
        anchored = [t for t in terms if "F" in t]
        if len(anchored) < 2:
            return None
        if not base_tag:
            base_tag = f'{located[0]["owner"]}-{located[0]["lnoz"]["id"]}'
            self.issues.add("WARN", base_tag, f"the line from {self._tname(anchored[0])} to {self._tname(anchored[-1])} has no "
                            "number on the P&ID: named after its nozzle", "P&ID is the master")
        for t in anchored:
            self._zone(net, t, anchored, cls)
        return {"kind": "routed", "net": net, "terms": anchored, "size": size, "cls": cls,
                "tag": base_tag, "idx": ni}

    def _zone(self, net, t, anchored, cls):
        """Items that sit at terminal t (P&ID path from t to the first junction or, on a
        two-terminal line, to the middle), the straight length they need, the stub end."""
        g = self.g
        others = [o for o in anchored if o is not t]
        best = None
        for o in others:
            p = g.path(net, t["id"], o["id"])
            if p and (best is None or len(p) < len(best)):
                best = p
        path = best or [t["id"]]
        cut = len(path) - 1
        for i in range(1, len(path)):
            if len(net["adj"][path[i]]) >= 3:
                cut = i
                break
        two = len(anchored) == 2 and not net["junctions"]
        seg = path[:cut + 1]
        items = g.items_on(net, seg) if len(seg) > 2 else []
        if two:
            # a single line: items go to the equipment end (the end nearer in the P&ID)
            all_items = g.items_on(net, path)
            other = others[0]
            pump = lambda x: self.eq.get(x.get("owner"), {}).get("type") in ("pump", "compressor")
            if t["kind"] == "nozzle" and other["kind"] == "offpage":
                items = all_items
            elif t["kind"] == "offpage" and other["kind"] == "nozzle":
                items = []
            elif pump(t) != pump(other):
                # pump typicals (suction / discharge items) sit at the pump
                items = all_items if pump(t) else []
            else:
                first, second = sorted((t, other), key=lambda x: x["id"])
                fpath = g.path(net, first["id"], second["id"])
                f_items = g.items_on(net, fpath)
                half = (len(fpath) - 1) / 2
                pos = {n: i for i, n in enumerate(fpath)}
                k = sum(1 for it in f_items if pos[it["id"]] <= half)
                # never split a control-valve station between the two ends
                depth = 0
                for it in f_items[:k]:
                    depth += {"bp_open": 1, "bp_close": -1}.get(it["kind"], 0)
                while depth > 0 and k < len(f_items):
                    depth += {"bp_open": 1, "bp_close": -1}.get(f_items[k]["kind"], 0)
                    k += 1
                mine = {it["id"] for it in (f_items[:k] if t is first else f_items[k:])}
                items = [it for it in g.items_on(net, path) if it["id"] in mine]
        t["items"] = items
        t["junction_side"] = path[cut] if cut < len(path) else None
        t["end_size"] = items[-1]["size_after"] if items else t["size"]
        t["end_tag"] = (items[-1]["tag_after"] if items and items[-1]["tag_after"] else t["tag"])
        cls = t["cls"] = self._cls(t["tag"]) if parse_tag(t["tag"]) else cls
        # the straight leg from the nozzle carries the nozzle-local items only; a control-valve
        # station or a control valve further on is placed on the first straight run that fits
        local = []
        for it in items:
            if it["kind"] in ("bp_open", "cv", "control"):
                break
            local.append(it)
        need = self.zone_length(local, cls)
        fl = S.flange(t["size"], cls, self._nozzle_rating(t, cls))["y"] if t["kind"] == "nozzle" else 0.0
        need += fl + self.spools.get(t["id"], 0.0)
        if t.get("pump_suction"):
            need += S.RULES["pump_suction_straight"] * S.od_m(t["size"])
            t["min_straight"] = need
        need += 0.15
        d = t["d"]
        if d[2] < -0.5:     # going down: keep above grade with room for the elbow
            room = t["F"][2] - (S.RULES["bop_min"] + S.od_m(t["end_size"]) / 2
                                + S.elbow_a(t["end_size"]))
            need = max(0.3, min(need, room))
        if d[2] > 0.5:      # equipment on a structure above the nozzle: turn before it, the items follow after the bend
            over = [e["base_el"] for e in self.ri["equipment"] if e["type"] not in ("rack", "road") and e["base_el"] > t["F"][2]
                    and (lambda b: b[0] - 0.3 <= t["F"][0] <= b[2] + 0.3 and b[1] - 0.3 <= t["F"][1] <= b[3] + 0.3)(
                        Router.bbox(e["footprint"]))]
            if over:
                need = min(need, max(0.3, min(over) - t["F"][2] - 0.4 - S.od_m(t["size"]) / 2))
        need = max(need, fl + S.elbow_a(t["size"]))
        need = max(need, 0.3 + S.od_m(t["size"]) / 2) if t["kind"] == "nozzle" else max(need, 0.3)
        need = math.ceil(need * 1000 - 1e-6) / 1000
        t["stub"] = need
        t["P"] = np.round(t["F"] + d * need, 3)

    # ================================================================ routing
    def _route_network(self, p):
        R = self.router
        terms = sorted(p["terms"], key=lambda t: (-self._line_size(t), t["kind"] != "offpage"))
        a = terms[0]
        rest = terms[1:]
        if any((t.get("lnoz") or {}).get("relief") for t in terms):       # a relief line falls to its header
            for t in terms:
                t["rise"] = 1 if (t.get("lnoz") or {}).get("relief") else -1
        if any(t.get("pump_suction") for t in terms):        # a suction line falls to its pump
            for t in terms:
                t["rise"] = -1 if t.get("pump_suction") else 1
        b = max(rest, key=lambda t: (self._line_size(t), float(np.linalg.norm(t["F"] - a["F"]))))
        idx = p["idx"]
        owners = {R.eq_index.get(t.get("owner"), -9) for t in p["terms"]}
        skew = not on_axis(b["d"])                  # arrive at its straight end from above or below
        A = S.elbow_a(p["size"])
        net = p["net"]
        nodes = self.g.path(net, a["id"], b["id"]) or [a["id"], b["id"]]
        R.pipe[R.pipe == idx] = -1                  # its own battery limits, kept free so far
        goals = {R.node(b["P"]): {4, 5} if skew else {dir_index(-b["d"])}}
        end = 2 * A if skew else 0.0
        near = [a["P"], b["P"]]
        pts, low = self._via_station(a, goals, owners, idx, near, A, end, nodes, p)
        if pts is None:
            pts = self._search(a, goals, owners, idx, near, 2 * A, end)
        if pts is None:
            self.issues.add("ERROR", f'{a.get("tag") or p["tag"]}', "no route found between "
                            f'{self._tname(a)} and {self._tname(b)}')
            return
        trunk = self._straighten(_polyline(a, pts, b), low, A, owners, near, b["kind"] == "offpage")
        R.occupy(trunk, S.od_m(p["size"]), idx)
        leg = {"pts": trunk, "start": a, "end": b, "net": p, "tees": [], "parent": None, "nodes": nodes, "low": low}
        self.legs.append(leg)
        tree = [leg]
        for t in sorted([x for x in rest if x is not b], key=lambda x: -self._line_size(x)):
            # the leg that carries the P&ID's junction for this branch
            nodes = self.g.path(net, t["id"], a["id"]) or [t["id"]]
            cut, home = next(((i, lg) for i, n in enumerate(nodes) for lg in tree if n in lg["nodes"]),
                             (len(nodes) - 1, None))
            nodes = nodes[:cut + 1]
            goals = self._attach_goals([home] if home else tree, nodes[-1])
            if home and not goals:
                goals = self._attach_goals(tree)
                if goals:
                    self.issues.add("WARN", self._tname(t), "no room for its tee on the line it joins on the P&ID: "
                                    "joined to another part of the same system", "P&ID is the master")
            if not goals:
                self.issues.add("ERROR", self._tname(t), "no free point to branch from")
                continue
            A = S.elbow_a(self._line_size(t))
            end = A + S.tee_c(p["size"])
            path, low = self._via_station(t, goals, owners, idx, [t["P"]], A, end, nodes, p)
            if path is None:
                path = self._search(t, goals, owners, idx, [t["P"]], 2 * A, end)
            if path is None:
                self.issues.add("ERROR", self._tname(t), "no route to the line it joins")
                continue
            J = path[-1]
            pl = _polyline(t, path)
            parent = self._leg_at(tree, J)
            R.occupy(pl, S.od_m(self._line_size(t)), idx)
            child = {"pts": pl, "start": t, "end": None, "net": p, "tees": [], "parent": parent,
                     "J": J, "nodes": nodes, "low": low}
            parent["tees"].append({"J": J, "child": child})
            self.legs.append(child)
            tree.append(child)

    def _straighten(self, pts, low, A, owners, near, to_limit):
        """Take out a step aside and back where the straight way is free (the router can leave one at a battery limit)."""
        R = self.router
        i = 1                                       # the pipe on the nozzles at both ends stays
        while i + (3 if to_limit else 4) < len(pts):
            p0, p1, p2, p3 = (vec(p) for p in pts[i:i + 4])
            a, c = p1 - p0, p3 - p2
            i += 1
            if not (on_axis(a) and on_axis(c) and on_axis(p2 - p1)) or a @ c > -1e-9 or np.linalg.norm(np.cross(a, c)) > 1e-6:
                continue
            k = min(np.linalg.norm(a), np.linalg.norm(c))
            if k > 1.0 or _dist(p1, p2) > 3.0 or low and _dist_point_seg(low["a"], p1, p2) < 0.05:
                continue
            x, y = p1 - unit(a) * k, p2 - unit(a) * k
            new = simplify(pts[:i] + [tuple(np.round(x, 3)), tuple(np.round(y, 3))] + pts[i + 2:])
            legs = [_dist(p, q) for p, q in zip(new, new[1:])]
            n0, n1 = R.node(x), R.node(y)
            ax = int(np.argmax(np.abs(y - x)))
            cells = [tuple(q if j == ax else n0[j] for j in range(3)) for q in range(min(n0[ax], n1[ax]), max(n0[ax], n1[ax]) + 1)]
            if len(new) < len(pts) and min(legs[1:-1], default=9) >= 2 * A and min(legs[0], legs[-1]) >= A \
                    and math.dist(R.xyz(n0), x) < 0.01 and all(R.passable(q, owners, near, A) for q in cells):
                pts, i = new, 1
        return pts

    def _via_station(self, t, goals, owners, idx, near, A, min_end, nodes, p):
        """Route by way of a free straight run at grade for the control valve of this leg (operated and
        maintained from grade). Returns (points, where the run is), or (None, None)."""
        R = self.router
        items = self.g.items_on(p["net"], nodes)
        kinds = [i["kind"] for i in items]
        if "bp_open" in kinds and "bp_close" in kinds:
            i0, i1 = kinds.index("bp_open"), kinds.index("bp_close")
        else:
            i0 = i1 = next((i for i, k in enumerate(kinds) if k in ("cv", "control")), None)
            if i0 is None:
                return None, None
            i0 -= 1 if i0 and kinds[i0 - 1] == "reducer" else 0
            i1 += 1 if i1 + 1 < len(kinds) and kinds[i1 + 1] == "reducer" else 0
        group = items[i0:i1 + 1]
        cls = self._high([self._icls(i, p["cls"]) for i in group])
        size = max(max(i["size_before"], i["size_after"]) for i in group)
        L, side = self.zone_length(group, cls) + 0.05, 0.3
        if kinds[i0] == "bp_open":
            C = S.tee_c(size)
            L = max(self.zone_length(group[1:-1], cls) + 4 * C, self.bypass_min(size, cls) + 2 * C) + 0.05
            side = max(C + S.elbow_a(size), S.flange(size, cls)["od"] + 0.08) + S.flange(size, cls)["od"] / 2 + 0.1
        L += 2 * A
        lo = S.RULES["bop_min"] + S.od_m(size) / 2
        if any(k == "stub" for k in kinds[i0:i1 + 1]):
            lo += 0.2                               # the drain hangs below
        # head room of the valve: its actuator (vendor data, or a usual size) and a hand's width
        v = [self.valves[i["node"]["tag"]] for i in group if i["node"].get("tag") in self.valves]
        high = max([1.2] + [x["match"] + x["H"] + 0.1 for x in v])
        side = max([side] + [x["D"] / 2 + 0.05 for x in v])
        free = (~R.solid) & (R.pipe < 0) & ~R.near_eq[:, :, None]     # nor over a low pump
        gp = np.array([R.xyz(g) for g in goals])
        P = vec(t["P"])
        levels = [k for k, z in enumerate(R.zs) if lo <= z <= 1.3]
        cands = []
        for ax, axis, across in ((0, R.xs, R.ys), (1, R.ys, R.xs)):
            for k in levels:
                kt = max(int(np.searchsorted(R.zs, R.zs[k] + high)), k + 1)
                for j, w in enumerate(across):
                    js = slice(int(np.searchsorted(across, w - side)), int(np.searchsorted(across, w + side)) + 1)
                    box = free[:, js, k:kt] if ax == 0 else free[js, :, k:kt].transpose(1, 0, 2)
                    ok = box.all(axis=(1, 2)) & ((R.soft[:, j, k] if ax == 0 else R.soft[j, :, k]) < 0)
                    if w - side < across[0] or w + side > across[-1]:
                        continue
                    for i, s in enumerate(axis):
                        e = int(np.searchsorted(axis, s + L - 1e-6))
                        if e >= len(axis) or not ok[i:e + 1].all():
                            continue
                        n0, n1 = ((i, j, k), (e, j, k)) if ax == 0 else ((j, i, k), (j, e, k))
                        for u, v in ((n0, n1), (n1, n0)):
                            a, b = vec(R.xyz(u)), vec(R.xyz(v))
                            c = np.abs(a - P).sum() + np.abs(gp - b).sum(1).min()
                            c += 0.0 if np.dot(b - a, a - P) >= 0 else 1.0
                            cands.append((round(float(c), 3), abs(float(R.zs[k]) - 0.8), u, v))
        # near the equipment it serves rather than at the battery limit
        Q = np.array([P]) if t["kind"] == "nozzle" else gp
        cands = [(c + 0.3 * float(np.abs(Q - vec(R.xyz(u))).sum(1).min()), z, u, v) for c, z, u, v in cands]
        done, best = [], None

        def route(u, v):
            nonlocal best
            a, b = vec(R.xyz(u)), vec(R.xyz(v))
            d = unit(b - a)
            first = self._search(t, {u: {dir_index(d)}}, owners, idx, near, 2 * A, 0.0, strict=True)
            if first is None:
                return
            saved = R.pipe.copy()
            R.occupy(simplify([tuple(t["P"])] + first + [tuple(b)]), S.od_m(size), idx, keep_free=[tuple(b)])
            second = self._search({"P": b, "d": d, "size": size, "rise": t.get("rise", 0), "tag": t.get("end_tag") or t.get("tag")},
                                  goals, owners, idx, near, 2 * A, min_end, strict=True)
            R.pipe = saved
            if second is None:
                return
            pts = simplify([tuple(t["P"])] + first + second)
            c = sum(_dist(x, y) for x, y in zip(pts, pts[1:])) + BEND * (len(pts) - 2)
            c += 0.3 * float(np.abs(Q - a).sum(1).min())
            if best is None or c < best[0] - 1e-6:
                best = (c, first + second, {"a": a, "b": b, "A": A, "ids": {i["id"] for i in group}}, (u, v))

        for c, _, u, v in sorted(cands):            # the cheapest route by way of the nearest places
            if len(done) == 6 or (best and c >= best[0]):
                break
            if any(_dist(R.xyz(u), R.xyz(x)) + _dist(R.xyz(v), R.xyz(y)) < 1.0 for x, y in done):
                continue
            done.append((u, v))
            route(u, v)
        if best:                                    # another level there may save the bends of a step to the nozzle
            u0, v0 = best[3]
            for _, _, u, v in sorted(cands):
                if (u[:2], v[:2]) == (u0[:2], v0[:2]) and u != u0:
                    route(u, v)
        if best is None:
            return None, None
        a, b = best[2]["a"], best[2]["b"]           # kept free for the station, its bypass and the actuator
        lo, hi = np.minimum(a, b) - side, np.maximum(a, b) + side
        lo[2], hi[2] = a[2] - S.od_m(size) / 2 - 0.1, a[2] + high
        ax = int(np.argmax(np.abs(b - a)))
        lo[ax], hi[ax] = min(a[ax], b[ax]) + A, max(a[ax], b[ax]) - A
        box = R._box(lo[0], lo[1], hi[0], hi[1], lo[2], hi[2])
        R.pipe[box] = np.where(R.pipe[box] < 0, idx, R.pipe[box])
        return best[1], best[2]

    def _tname(self, t):
        n = t["node"]
        return n.get("text") or f'{n.get("owner")}.{n.get("label") or n.get("nkind")}'

    def _search(self, t, goals, owners, idx, near, min_leg, min_end, strict=False):
        R = self.router
        start = R.node(t["P"])
        saved = R.pipe.copy()
        # the line being joined stays an obstacle, except its centreline cells (the tee
        # points) and the cells right beside them on the approach
        for gnode, allowed in goals.items():
            R.pipe[gnode] = -1
            for k in (allowed or range(6)):
                dx, dy, dz = DIRS[k]
                for st in (1, 2):
                    c = (gnode[0] - dx * st, gnode[1] - dy * st, gnode[2] - dz * st)
                    if all(0 <= c[a] < (R.nx, R.ny, R.nz)[a] for a in range(3)) and R.pipe[c] == idx:
                        R.pipe[c] = -1
        od = S.od_m(t.get("end_size") or t["size"])
        low = S.RULES["bop_min"] + od / 2 - 1e-6
        kw = {"low": low, "walk": S.RULES["headroom_walkway"] + od / 2 - 1e-6, "rise": t.get("rise", 0)}
        tag = t.get("end_tag") or t.get("tag") or ""
        clear = od / 2 + (S.insulation_m(tag.split("-")[-1]) if tag.count("-") >= 4 else 0.0) + S.RULES["clear_vessel"]
        try:
            path = R.search(start, t["d"], goals, owners, near, min_leg=min_leg, min_end=min_end, clear=clear, **kw)
            if path is None:                        # no room: nearer to the vessel it serves, which the checks then say
                path = R.search(start, t["d"], goals, owners, near, min_leg=min_leg, min_end=min_end, **kw)
            if path is None and not strict:         # the short leg is then reported with the elbows
                path = R.search(start, t["d"], goals, owners, near, **kw)
            if path is None and not strict:
                path = R.search(start, t["d"], goals, owners, near, max_pops=2500000, **kw)
        finally:
            R.pipe = saved
        if path is None:
            return None
        return [R.xyz(n) for n in path]

    def _attach_goals(self, tree, join=None):
        R = self.router
        goals = {}
        for leg in tree:
            pts = leg["pts"]
            low, order = leg.get("low"), leg["nodes"]
            before = None                           # the tee is on its P&ID side of the control valve
            if low and join in order:
                s0 = self._s_of([vec(p) for p in pts], np.cumsum([0.0] + [math.dist(p, q) for p, q in zip(pts, pts[1:])]), low["a"])
                before = order.index(join) < min(order.index(i) for i in low["ids"])
            s_cum = [0.0]
            for p, q in zip(pts, pts[1:]):
                s_cum.append(s_cum[-1] + math.dist(p, q))
            Ltot = s_cum[-1]
            keep_from_start = leg["start"]["stub"] + 0.4
            keep_from_end = (leg["end"]["stub"] + 0.4) if leg["end"] else 0.0
            bends = [s_cum[i] for i in range(1, len(pts) - 1)]
            size = self._line_size(leg["start"])
            for i, (p, q) in enumerate(zip(pts, pts[1:])):
                p, q = vec(p), vec(q)
                L = np.linalg.norm(q - p)
                if L < 1e-6:
                    continue
                u = (q - p) / L
                ax = int(np.argmax(np.abs(u)))
                allowed = {k for k in range(6) if k // 2 != ax}
                n1, n2 = R.node(p), R.node(q)
                lo, hi = sorted((n1[ax], n2[ax]))
                for kk in range(lo, hi + 1):
                    c = list(n1)
                    c[ax] = kk
                    c = tuple(c)
                    xyz = vec(R.xyz(c))
                    if np.linalg.norm(np.delete(xyz - p, ax)) > 0.05:
                        continue                    # segment off the grid line
                    s = float(abs(xyz[ax] - p[ax]))
                    sg = s_cum[i] + s
                    ok = keep_from_start <= sg <= Ltot - keep_from_end
                    ok = ok and all(abs(sg - b) > S.elbow_a(size) + S.tee_c(size) + 0.2
                                    for b in bends)
                    ok = ok and all(math.dist(tuple(xyz), te["J"]) > 2 * S.tee_c(size) + 0.6
                                    for te in leg["tees"])
                    if before is not None:
                        ok = ok and (sg <= s0 if before else sg >= s0 + math.dist(low["a"], low["b"]))
                    if ok:
                        goals[c] = allowed
        return goals

    def _leg_at(self, tree, J):
        best, bd = tree[0], 1e9
        for leg in tree:
            for p, q in zip(leg["pts"], leg["pts"][1:]):
                d = _dist_point_seg(vec(J), vec(p), vec(q))
                if d < bd:
                    best, bd = leg, d
        return best

    def _stub_network(self, p):
        t = p["terms"][0]
        L = max(0.3, self.zone_length(p["items"], p["cls"]) + 0.05)
        pts = self._low_drain(p, t, L) or [tuple(t["F"]), tuple(t["F"] + t["d"] * L)]
        t["stub"] = L
        role = "vent" if (t["node"].get("nkind") == "vent" or t["d"][2] > 0.5) else "drain"
        for it in p["items"]:
            it["node"].setdefault("role", role)
        if not p.get("tag"):
            p["tag"] = f'{t["owner"]}-{t["lnoz"]["id"]}'
        self.legs.append({"pts": pts, "start": t, "end": None, "net": p, "tees": [], "parent": None,
                          "open_end": p["end"]})

    def _low_drain(self, p, t, L):
        """Points of a drain below a vessel that brings its valve down to where it is worked from grade, or None.

        Below a vessel on a skirt the line leaves the skirt first: no valve stands inside it."""
        first = next((i for i in p["items"] if i["kind"] == "valve"), None)
        F, low = t["F"], S.RULES["valve_el"]
        if first is None or self.cfg.get("valves_low") is False:
            return None
        e = self.eq.get(t["owner"], {})
        level = abs(t["d"][2]) < 0.1 and on_axis(t["d"]) and t["node"].get("nkind") == "drain"
        if level and 0 < F[2] - S.RULES["handwheel_max_el"] < 2.0 and not e.get("on_structure"):       # out, and down beside it
            out = np.round(F + t["d"] * (S.flange(t["size"], p["cls"])["y"] + S.elbow_a(t["size"]) + 0.05), 3)
            s = float(np.linalg.norm(out - F) + F[2] - low - L / 2)
            self._drop[first["id"]] = s
            self._moved(p["tag"] or f'{t["owner"]}-{t["lnoz"]["id"]}', first, F[2], low, s, "drain")
            return [tuple(F), tuple(out), (out[0], out[1], round(float(low - L / 2), 3))]
        if t["d"][2] > -0.9:
            return None
        skirt = e.get("type") in VERTICAL and not e.get("frame") and not e.get("vendor") and e["type"] != "tank"
        drop = F[2] - low - L / 2
        if not skirt:
            if not 0.3 < F[2] - S.RULES["handwheel_max_el"] or drop > 2.5 or e.get("on_structure"):
                return None
            self._drop[first["id"]] = drop
            self._moved(p["tag"] or f'{t["owner"]}-{t["lnoz"]["id"]}', first, F[2] - L / 2, low, drop, "drain")
            return [tuple(F), tuple(F - vec([0, 0, drop + L]))]
        x0, y0, x1, y1 = Router.bbox(e["footprint"])
        c, r, R = vec([(x0 + x1) / 2, (y0 + y1) / 2, 0]), (x1 - x0) / 2, self.router
        A = S.elbow_a(t["size"])
        z = F[2] - max(0.3, S.flange(t["size"], p["cls"])["y"] + A + 0.05)
        if z - A < low + L / 2:
            return None
        best = None
        for d in (vec([1, 0, 0]), vec([-1, 0, 0]), vec([0, 1, 0]), vec([0, -1, 0])):
            ax = 0 if d[0] else 1
            off = F[1 - ax] - c[1 - ax]
            out = c[ax] + d[ax] * (math.sqrt(max(r * r - off * off, 0)) + 0.35 + S.flange(t["size"], p["cls"])["od"] / 2)
            a, b = vec([F[0], F[1], z]), vec([F[0], F[1], z])
            b[ax] = out
            g = vec([b[0], b[1], low - L / 2])
            way = [(a + (b - a) * q) for q in np.linspace(0, 1, 30)] + [b + (g - b) * q for q in np.linspace(0, 1, 15)]
            hit = 0
            for q in way:
                n = tuple(int(np.argmin(np.abs(arr - v))) for arr, v in zip((R.xs, R.ys, R.zs), q))
                hit += R.pipe[n] >= 0 or (R.solid[n] and R.owner[n] not in (R.eq_index.get(t["owner"]),))
            # room for whoever works it, outside
            score = (hit, abs(out - F[ax]))
            if best is None or score < best[0]:
                best = (score, a, b, g)
        if best[0][0]:
            return None
        _, a, b, g = best
        s = float(F[2] - a[2] + np.abs(b - a).sum() + b[2] - low - L / 2)
        self._drop[first["id"]] = s
        self._moved(p["tag"] or f'{t["owner"]}-{t["lnoz"]["id"]}', first, F[2] - L / 2, low, s, "drain")
        pts = [tuple(np.round(q, 3)) for q in (F, a, b, g)]
        R.occupy(pts, S.od_m(t["size"]), p["idx"] if "idx" in p else 9000 + len(self.legs))
        return pts

    def _moved(self, tag, it, z0, z1, s, why=""):
        self.lowered.append({"line": tag, "size": max(it["size_before"], it["size_after"]), "type": it["node"].get("vtype") or "gate",
                             "from_el": round(float(z0), 2), "to_el": round(float(z1), 2), "pipe": round(float(s), 1), "why": why})

    def _bring_down(self, leg, segs, s_cum, blocks, items, sign, cls, at_nozzle, term, placed, end, other):
        """Valves out of reach come down along their own line to where they are worked from grade, in P&ID order and before
        the first branch. What belongs at the equipment stays there: see keep_up."""
        if leg["net"]["kind"] != "routed" or self.cfg.get("valves_low") is False:
            return placed, end
        net, Ltot = leg["net"].get("net"), s_cum[-1]
        tees = [b for b in blocks if b[2] == "tee"]
        limit = min([(b0 if sign > 0 else Ltot - b1) for b0, b1, *_ in tees] + [Ltot - 0.05])
        depth = 0
        for it in items:
            depth += {"bp_open": 1, "bp_close": -1}.get(it["kind"], 0)
            if it["kind"] != "valve" or depth or self._keep_up(it, leg) or (leg.get("low") and it["id"] in leg["low"]["ids"]):
                continue
            pl = next(p for p in placed if p["id"] == it["id"])
            at = lambda q: vec(self._pt(segs, s_cum, (q["s0"] + q["s1"]) / 2))
            z0 = at(pl)[2]
            if z0 <= S.RULES["handwheel_max_el"]:
                continue
            n, notes = len(self.issues), len(self.notes)
            for c in np.arange(pl["e0"], limit, 0.1):
                mid = vec(self._pt(segs, s_cum, c + 0.2 if sign > 0 else Ltot - c - 0.2))[2]
                if mid > S.RULES["valve_el"] + 0.5:
                    continue
                self._drop[it["id"]] = float(c)
                got, e1 = self._pack(items, segs, s_cum, blocks, 0.0, sign, cls, at_nozzle, leg, term)
                new = next(p for p in got if p["id"] == it["id"])
                z1 = at(new)[2]
                clash = any(p["s0"] < q["s1"] - 1e-6 and q["s0"] < p["s1"] - 1e-6 for p in got for q in other)
                if len(self.issues) == n and e1 <= limit + 1e-6 and not clash and 0.5 <= z1 <= S.RULES["valve_el"] + 0.25:
                    self._moved(pl.get("tag_after") or leg["net"]["tag"], it, z0, z1, new["e0"])
                    placed, end = got, e1
                    break
                del self._drop[it["id"]], self.issues[n:], self.notes[notes:]
        return placed, end

    def _keep_up(self, it, leg):
        """Why a valve stays where it is, near the equipment, or None."""
        node = it["node"]
        if it.get("tag_after") in (self.cfg.get("valves_at_nozzle") or ()) or node.get("tag") in (self.cfg.get("valves_at_nozzle") or ()):
            return "config"
        t, e = leg["start"], leg["end"] or {}
        if any((x.get("lnoz") or {}).get("relief") or (x.get("node") or {}).get("nkind") == "psv" for x in (t, e)):
            return "relief"
        if node.get("role") == "vent":
            return "vent"
        return "locked" if (node.get("vpos") or "") in ("LO", "LC", "CSO", "CSC") else None

    def _underground(self, p):
        t = p["terms"][0]
        L = max(0.3, self.zone_length(p["items"], p["cls"]) + 0.2)
        d = t["d"]
        P = t["F"] + d * L
        if d[2] < -0.5:
            pts = [tuple(t["F"]), (P[0], P[1], -0.3)]
        else:
            pts = [tuple(t["F"]), tuple(P), (P[0], P[1], -0.3)]
        t["stub"] = L
        t["items"] = p["items"]
        self.legs.append({"pts": simplify(pts), "start": t, "end": None, "net": p, "tees": [],
                          "parent": None, "underground": p["end"]})

    # ================================================================ geometry
    def _geometry(self, leg):
        t = leg["start"]
        cls = leg["net"]["cls"]
        pts = [vec(p) for p in leg["pts"]]
        if len(pts) < 2:
            return
        segs, s_cum = [], [0.0]
        for p, q in zip(pts, pts[1:]):
            L = float(np.linalg.norm(q - p))
            segs.append((p, q, (q - p) / L if L > 1e-9 else np.zeros(3), L))
            s_cum.append(s_cum[-1] + L)
        Ltot = s_cum[-1]
        # items of this leg, from its start; the end terminal's items from the end
        items_a = t.get("items") if leg["net"]["kind"] in ("routed", "underground") \
            else leg["net"]["items"]
        items_a = items_a or []
        items_b = (leg["end"] or {}).get("items") or []
        # sizes / tags
        size_a0 = t["size"]
        tag_a = t["tag"] or leg["net"]["tag"]
        size_mid = t.get("end_size", size_a0)
        tag_mid = t.get("end_tag") or tag_a
        if leg["end"]:
            size_b_end = leg["end"].get("end_size", leg["end"]["size"])
            tag_b_end = leg["end"].get("end_tag") or leg["end"]["tag"] or tag_mid
        # forbidden intervals: elbows and tees
        blocks = []
        for i in range(1, len(pts) - 1):
            sz = self._size_hint(leg, s_cum[i], Ltot, size_mid)
            A = S.elbow_a(sz)
            blocks.append((s_cum[i] - A, s_cum[i] + A, "bend", i))
        for te in leg["tees"]:
            sJ = self._s_of(pts, s_cum, vec(te["J"]))
            C = S.tee_c(self._size_hint(leg, sJ, Ltot, size_mid))
            te["s"] = sJ
            blocks.append((sJ - C, sJ + C, "tee", te))
        start_off = 0.0
        comps = []
        line_of = {}
        # --- place items from the start
        placed_a, end_a = self._pack(items_a, segs, s_cum, blocks, start_off, +1, cls,
                                     t["kind"] == "nozzle", leg, t)
        placed_b, end_b = [], Ltot
        if leg["end"] is not None and items_b:
            placed_b, end_b = self._pack(items_b, segs, s_cum, blocks, 0.0, -1, cls,
                                         leg["end"]["kind"] == "nozzle", leg, leg["end"])
        placed_a, end_a = self._bring_down(leg, segs, s_cum, blocks, items_a, +1, cls, t["kind"] == "nozzle", t, placed_a, end_a, placed_b)
        if placed_b:
            placed_b, end_b = self._bring_down(leg, segs, s_cum, blocks, items_b, -1, cls, leg["end"]["kind"] == "nozzle", leg["end"],
                                               placed_b, end_b, placed_a)
        placed_m = self._middle(leg, segs, s_cum, blocks, placed_a + placed_b, cls)
        leg["placed"] = placed_a + placed_m + placed_b
        leg["s_cum"] = s_cum
        leg["L"] = Ltot
        # size and tag along the leg
        last_tee = max([te["s"] for te in leg["tees"]], default=None)

        def size_tag(s):
            # inside start zone: walk items in order
            sz, tg = size_a0, tag_a
            for pl in placed_a + placed_m:
                if s >= pl["s1"] - 1e-6:
                    sz, tg = pl["size_after"], pl["tag_after"] or tg
            if leg["end"] is not None:
                if placed_b and s >= min(pl["s0"] for pl in placed_b) - 1e-6:
                    sz2, tg2 = leg["end"]["size"], leg["end"]["tag"] or tag_b_end
                    for pl in placed_b:            # placed_b in order from the end
                        if s <= pl["s0"] + 1e-6:
                            sz2, tg2 = pl["size_after"], pl["tag_after"] or tg2
                    return sz2, tg2
                if s > (last_tee if last_tee is not None else Ltot) + 1e-6 or (
                        last_tee is None and not placed_a and leg["end"]["kind"] == "nozzle"
                        and leg["start"]["kind"] == "offpage"):
                    return size_b_end, tag_b_end
            return sz, tg

        leg["size_tag"] = size_tag
        # --- emit components in order along the leg
        events = []
        # mating flange on an equipment nozzle, unless a flanged item bolts to it directly
        for term, plist, at_start in ((t, placed_a, True), (leg["end"], placed_b, False)):
            if term is None or term["kind"] != "nozzle":
                continue
            direct = bool(plist) and plist[0]["flanged"] and plist[0]["e0"] < 1e-6 \
                and plist[0]["fl_in"] == 0.0
            if not direct:
                sz0 = term["size"]
                rt = self._nozzle_rating(term, cls)
                Y = S.flange(sz0, term.get("cls", cls), rt)["y"]
                events.append((0.0, Y, "nozflange", rt) if at_start
                              else (Ltot - Y, Ltot, "nozflange_end", rt))

        for b0, b1, kind, ref in blocks:
            events.append((b0, b1, kind, ref))
        for pl in leg["placed"]:
            events.append((pl["s0"], pl["s1"], "item", pl))
        events.sort(key=lambda e: e[0])
        cur = 0.0
        if t["kind"] == "nozzle":
            comps.append(self._comp("NOZZLE-END", self._pt(segs, s_cum, 0), None, size_a0, tag_a,
                                    equipment=t.get("owner"), nozzle=t["lnoz"]["id"]))
        elif t["kind"] == "offpage":
            comps.append(self._comp("BATTERY-LIMIT", self._pt(segs, s_cum, 0), None, size_a0, tag_a,
                                    text=t["node"].get("text"), dwg=t["node"].get("dwg")))
        for b0, b1, kind, ref in events:
            if b0 > cur + 1e-4:
                self._pipe(comps, segs, s_cum, cur, b0, size_tag)
            if kind == "bend":
                i = ref
                sz, tg = size_tag(s_cum[i])
                comps.append(self._comp("ELBOW", self._pt(segs, s_cum, max(b0, 0)),
                                        self._pt(segs, s_cum, min(b1, Ltot)), sz, tg,
                                        cp=r3(pts[i]), angle=90))
                if b0 < cur - 1e-4:
                    self.issues.add("ERROR", tg, f"elbow at {_fmt(pts[i])} overlaps the fitting "
                                    "before it: leg too short for long-radius elbows "
                                    "(use a short-radius elbow or re-route)", "ASME B16.9")
            elif kind in ("nozflange", "nozflange_end"):
                sz, tg = size_tag((b0 + b1) / 2)
                kw = {"rating": ref} if ref else {}
                if kind == "nozflange":
                    comps.append(self._comp("GASKET", self._pt(segs, s_cum, b0),
                                            self._pt(segs, s_cum, b0), sz, tg, **kw))
                    comps.append(self._comp("FLANGE", self._pt(segs, s_cum, b0),
                                            self._pt(segs, s_cum, b1), sz, tg, skey="FLWN",
                                            face="ep1", **kw))
                else:
                    comps.append(self._comp("FLANGE", self._pt(segs, s_cum, b0),
                                            self._pt(segs, s_cum, b1), sz, tg, skey="FLWN",
                                            face="ep2", **kw))
                    comps.append(self._comp("GASKET", self._pt(segs, s_cum, b1),
                                            self._pt(segs, s_cum, b1), sz, tg, **kw))
            elif kind == "tee":
                te = ref
                sz, tg = size_tag(te["s"])
                bsz = te["child"]["start"].get("end_size", te["child"]["start"]["size"])
                typ = "OLET" if bsz <= sz / 2 - 1e-6 else "TEE"
                c = self._comp(typ, self._pt(segs, s_cum, b0), self._pt(segs, s_cum, b1), sz, tg,
                               cp=r3(te["J"]), branch_size=bsz)
                bdir = unit(vec(te["child"]["pts"][-2]) - vec(te["J"]))
                c["bp"] = r3(vec(te["J"]) + bdir * self._branch_c(typ, sz, bsz))
                comps.append(c)
                te["comp"] = c
            else:
                self._item(comps, segs, s_cum, ref, cls, leg)
            cur = max(cur, b1)
        if cur < Ltot - 1e-4:
            self._pipe(comps, segs, s_cum, cur, Ltot, size_tag)
        if leg["end"] is not None and leg["end"]["kind"] == "nozzle":
            sz, tg = size_tag(Ltot)
            comps.append(self._comp("NOZZLE-END", self._pt(segs, s_cum, Ltot), None, sz, tg,
                                    equipment=leg["end"].get("owner"),
                                    nozzle=leg["end"]["lnoz"]["id"]))
        if leg["end"] is not None and leg["end"]["kind"] == "offpage":
            sz, tg = size_tag(Ltot)
            comps.append(self._comp("BATTERY-LIMIT", self._pt(segs, s_cum, Ltot), None, sz, tg,
                                    text=leg["end"]["node"].get("text"),
                                    dwg=leg["end"]["node"].get("dwg")))
        if leg.get("open_end") is not None:
            self._angle_psv(comps, self.reliefs, leg["net"])
        if leg.get("open_end") is not None and not leg["placed"] and t["node"].get("nkind") == "vent":
            self.notes.append(f"{t['owner']}.{t['lnoz']['id']}: vent without a valve, taken as open to the atmosphere: "
                              "no blind flange (its gooseneck and screen are not on the P&ID)")
        elif leg.get("open_end") is not None and not any(p["kind"] == "psv" for p in leg["placed"]):
            # (a relief valve's outlet to the atmosphere stays open)
            sz, tg = size_tag(Ltot)
            u_end = segs[-1][2]
            e = vec(self._pt(segs, s_cum, Ltot))
            if [c["type"] for c in comps[-3:]] == ["GASKET", "FLANGE", "PIPE"]:
                del comps[-2:]                      # the blind is bolted to the valve
                e = vec(comps[-1]["ep1"])
                sz, tg = comps[-1]["size"], comps[-1]["tag"]
            elif comps and comps[-1]["type"] == "PIPE":
                last, y = comps[-1], S.flange(sz, cls)["y"]
                f = e - u_end * y
                if (f - vec(last["ep1"])) @ u_end > 0.02:
                    last["ep2"] = r3(f)
                    comps.append(self._comp("FLANGE", r3(f), r3(e), sz, tg, skey="FLWN", face="ep2"))
                    comps.append(self._comp("GASKET", r3(e), r3(e), sz, tg))
            comps.append(self._comp("BLIND", r3(e), r3(e + u_end * S.flange(sz, cls)["thk"]), sz, tg))
        if leg.get("underground") is not None:
            sz, tg = size_tag(Ltot)
            comps.append(self._comp("UNDERGROUND", self._pt(segs, s_cum, Ltot), None, sz, tg,
                                    text=leg["underground"]["node"].get("text")))
        if leg["parent"] is not None:
            # branch end at the tee: drop the pipe inside the tee (centre-to-end)
            sz, tg = size_tag(Ltot)
            te = [x for x in leg["parent"]["tees"] if x["child"] is leg][0]
            psz = leg["parent"]["size_tag"](te["s"])[0] if "size_tag" in leg["parent"] else sz
            tc = te.get("comp")
            C = self._branch_c(tc["type"], tc["size"], tc["branch_size"]) if tc else S.tee_c(psz)
            for b0, b1, kind, _ in events:
                if kind == "bend" and b1 > Ltot - C + 1e-4:
                    self.issues.add("ERROR", tg, f"elbow overlaps the tee at {_fmt(te['J'])}: the branch and "
                                    "the header are too close in height or position (line them up, or "
                                    "move the header)", "ASME B16.9")
            last = comps[-1] if comps and comps[-1]["type"] == "PIPE" else None
            if last is not None:
                e1, e2 = vec(last["ep1"]), vec(last["ep2"])
                L = np.linalg.norm(e2 - e1)
                if L > C:
                    last["ep2"] = r3(e2 + (e1 - e2) / L * C)
                else:
                    comps.pop()
            # implied size change at the branch connection
            if sz < psz - 1e-6 and te.get("comp", {}).get("type") == "TEE":
                pass
        for st in leg.get("stations", {}).values():
            if "bp_open" in st and "bp_close" in st:
                if st.get("open_first") is None and np.dot(st["bp_close"] - st["bp_open"],
                                                          st["bp_close"] - st["bp_open"]) > 0:
                    self._bypass(comps, st)
        comps = _drop_slivers(comps)
        for c in comps:
            c["leg"] = len(self.components)
        leg["comps"] = comps
        self.components.extend(comps)
        # implied reducers where the size changes with no fitting (P&ID size change at a tee)
        self._implied_reducers(leg, comps)

    def _implied_reducers(self, leg, comps):
        out = []
        for i, c in enumerate(comps):
            out.append(c)
        prev = None
        fix = []
        for i, c in enumerate(comps):
            if c["type"] == "PIPE" and prev is not None and prev["type"] in ("PIPE", "TEE", "ELBOW") \
                    and abs(prev["size"] - c["size"]) > 1e-6:
                fix.append(i)
            if c["type"] not in ("NOZZLE-END",):
                prev = c
        for i in reversed(fix):
            a, b = comps[i - 1], comps[i]
            big, small = max(a["size"], b["size"]), min(a["size"], b["size"])
            H = S.reducer_h(big)
            e1, e2 = vec(b["ep1"]), vec(b["ep2"])
            L = np.linalg.norm(e2 - e1)
            if L <= H + 0.05:
                continue
            u = (e2 - e1) / L
            red = self._comp("REDUCER", r3(e1), r3(e1 + u * H), a["size"], a["tag"],
                             size2=b["size"], ecc=None, implied=True)
            b["ep1"] = r3(e1 + u * H)
            red["leg"] = b["leg"]
            comps.insert(i, red)
            self.components.insert(self.components.index(b), red)
            self.notes.append(f'{a["tag"]}: concentric reducer {_sz(big)}x{_sz(small)} added where '
                              "the P&ID changes size at a branch")

    def _size_hint(self, leg, s, L, default):
        return max(self._line_size(leg["start"]), self._line_size(leg["end"]) if leg["end"] else 0, default)

    @staticmethod
    def _s_of(pts, s_cum, P):
        best, bs = 1e9, 0.0
        for i, (p, q) in enumerate(zip(pts, pts[1:])):
            L = np.linalg.norm(q - p)
            if L < 1e-9:
                continue
            u = (q - p) / L
            tt = float(np.clip(np.dot(P - p, u), 0, L))
            d = np.linalg.norm(p + u * tt - P)
            if d < best:
                best, bs = d, s_cum[i] + tt
        return bs

    @staticmethod
    def _pt(segs, s_cum, s):
        for i, (p, q, u, L) in enumerate(segs):
            if s <= s_cum[i + 1] + 1e-9:
                return r3(p + u * (s - s_cum[i]))
        p, q, u, L = segs[-1]
        return r3(q)

    @staticmethod
    def _seg_index(s_cum, s):
        for i in range(len(s_cum) - 1):
            if s <= s_cum[i + 1] + 1e-9:
                return i
        return len(s_cum) - 2

    def _pack(self, items, segs, s_cum, blocks, s_start, sign, cls, at_nozzle, leg, term):
        """Place items one after the other from one end of the leg, on straight lengths only.
        Returns the placed items with their arc-length intervals [s0, s1]."""
        Ltot = s_cum[-1]
        placed = []
        free = []
        b_sorted = sorted([(b0, b1) for b0, b1, k, r in blocks])
        cur = 0.0
        for b0, b1 in b_sorted:
            if b0 > cur:
                free.append((cur, b0))
            cur = max(cur, b1)
        if cur < Ltot:
            free.append((cur, Ltot))
        if sign < 0:
            free = [(Ltot - b, Ltot - a) for a, b in reversed(free)]
        cursor = s_start
        prev_fl = at_nozzle            # equipment nozzle flange: a flanged item may bolt to it
        nozzle_joint = at_nozzle
        station_end = None
        low = leg.get("low")                        # the straight run at grade kept for the control valve
        for idx_it, it in enumerate(items):
            if low and it["id"] in low["ids"]:
                s = [self._s_of([sg[0] for sg in segs] + [segs[-1][1]], s_cum, low[k]) for k in ("a", "b")]
                cursor = max(cursor, (s[0] if sign > 0 else Ltot - s[1]) + low["A"])
                low = None
            if it["id"] in self._drop:
                cursor = max(cursor, self._drop[it["id"]])
            k = it["kind"]
            s_big = max(it["size_before"], it["size_after"])
            if k == "bp_open":
                j = next((q for q in range(idx_it + 1, len(items))
                          if items[q]["kind"] == "bp_close"
                          and items[q].get("station") is it.get("station")), None)
                inner = items[idx_it + 1:j] if j else []
                Ls = self.zone_length(inner, cls) + 4 * S.tee_c(s_big)
                Ls = max(Ls, self.bypass_min(s_big, self._high([self._icls(i, cls) for i in [it] + inner])) + 2 * S.tee_c(s_big))
                pos = None
                for a, b in free:
                    st = max(a, cursor)
                    if st + Ls <= b + 1e-6:
                        pos = st
                        break
                if pos is None:
                    self.issues.add("WARN", it.get("tag_after") or leg["net"]["tag"],
                                    "no straight run long enough for the control-valve station "
                                    f"({Ls:.2f} m) near {self._tname(term)}", "layout")
                    pos = cursor
                cursor = pos
                station_end = pos + Ls
            if k == "bp_close" and station_end is not None:
                cursor = max(cursor, station_end - 2 * S.tee_c(s_big))
                station_end = None
            body = self.item_block(it, cls)
            flg = k in FLANGED
            icls, irt = self._icls(it, cls), self._irating(it, cls)
            y = S.flange(s_big, icls, irt)["y"] if flg else 0.0
            mate = (s_big, irt or S.rating_of(icls)) if flg else None
            if nozzle_joint and not placed and cursor < 1e-6 and self.spools.get(term.get("id")):
                cursor = S.flange(it["size_before"], term.get("cls", cls), self._nozzle_rating(term, cls))["y"] + self.spools[term["id"]]
                nozzle_joint = False
            if flg and nozzle_joint and not placed and cursor < 1e-6 and self._nozzle_rating(term, cls):
                # the item's flange does not mate with the nozzle: nozzle flange, pup piece, item
                cursor = S.flange(it["size_before"], term.get("cls", cls), self._nozzle_rating(term, cls))["y"] + 0.05
                nozzle_joint = False
            bolted = False
            if flg:
                last = placed[-1] if placed else None
                at_end = last is not None and prev_fl and abs(cursor - last["e1"]) < 1e-6
                at_face = nozzle_joint and last is None and cursor < 1e-6
                if at_end and last["mate"] == mate and any(
                        a <= last["e0"] + 1e-6 and last["e1"] + body <= b + 1e-6 for a, b in free):
                    # two flanged items bolted face to face: no flange between them
                    bolted = True
                    cursor = last["e1"] = last["e1"] - last["fl_out"]
                    last["fl_out"] = 0.0
                    last["s1" if sign > 0 else "s0"] = cursor if sign > 0 else Ltot - cursor
                elif at_end:
                    cursor += 0.05                  # they do not mate: two flanges and a short pipe
                fl_in = 0.0 if bolted or at_face else y
                need = fl_in + body + y
            else:
                fl_in = 0.0
                if nozzle_joint and not placed and cursor < 1e-6:
                    cursor = S.flange(it["size_before"], term.get("cls", cls), self._nozzle_rating(term, cls))["y"] + 0.05
                gap = 0.08 if k in ("tap", "stub") else 0.0
                need = body + 2 * gap
            pos = None
            for a, b in free:
                st = max(a, cursor)
                if st + need <= b + 1e-6:
                    pos = st
                    break
            if pos is None:
                self.issues.add("WARN", it.get("tag_after") or leg["net"]["tag"],
                                f'no straight length left for {self._iname(it)} near '
                                f'{self._tname(term)}: placed at the end of the line', "layout")
                pos = max(cursor, 0.0)
                pos = min(pos, max(0.0, Ltot - need))
            if flg and fl_in == 0.0 and not bolted and pos > cursor + 1e-6:
                fl_in = y           # could not bolt directly: needs its own inlet flange
                need = fl_in + body + y
            e0, e1 = pos, pos + need
            rec = dict(it)
            rec.update({"e0": e0, "e1": e1, "fl_in": fl_in, "fl_out": y if flg else 0.0,
                        "body": body, "flanged": flg, "bolted": bolted, "mate": mate, "rating": irt})
            if sign > 0:
                rec["s0"], rec["s1"] = e0, e1
                rec["walk"] = +1
            else:
                rec["s0"], rec["s1"] = Ltot - e1, Ltot - e0
                rec["walk"] = -1
            placed.append(rec)
            cursor = e1 + (0.0 if flg else 0.0)
            prev_fl = flg
            nozzle_joint = False
        return placed, cursor

    def _iname(self, it):
        n = it["node"]
        k = it["kind"]
        return (n.get("tag") or n.get("inst") or
                {"valve": f'{n.get("vtype", "gate")} valve', "check": "check valve",
                 "reducer": "reducer", "strainer": "strainer", "tap": "instrument connection",
                 "stub": "drain"}.get(k, k))

    @staticmethod
    def _branch_c(typ, run, branch):
        """Run centreline to the branch weld: a reducing tee is longer or shorter than its run."""
        return S.tee_m(run, branch) if typ == "TEE" else S.tee_c(run)

    @staticmethod
    def _line_size(t):
        """Size of the line at a terminal: a vendor's nozzle is often smaller, behind a reducer."""
        return t.get("end_size", t["size"]) if (t.get("lnoz") or {}).get("vendor") else t["size"]

    @staticmethod
    def _nozzle_rating(term, cls):
        """Rating of a vendor's nozzle when it differs from the line's class, else None."""
        ln = term.get("lnoz") or {}
        r = S.parse_rating(ln["rating"]) if ln.get("vendor") else None
        return r if r != S.rating_of(term.get("cls", cls)) else None

    def _comp(self, typ, ep1, ep2, size, tag, **kw):
        c = {"type": typ, "ep1": ep1, "ep2": ep2, "size": float(size), "tag": tag,
             "cls": self._cls(tag)}
        c.update(kw)
        return c

    def _pipe(self, comps, segs, s_cum, s0, s1, size_tag):
        """Straight pipe pieces between s0 and s1 (split at segment ends and size changes)."""
        i0 = self._seg_index(s_cum, s0 + 1e-6)
        i1 = self._seg_index(s_cum, s1 - 1e-6)
        for i in range(i0, i1 + 1):
            a = max(s0, s_cum[i])
            b = min(s1, s_cum[i + 1])
            if b - a < 1e-4:
                continue
            sz, tg = size_tag((a + b) / 2)
            comps.append(self._comp("PIPE", self._pt(segs, s_cum, a), self._pt(segs, s_cum, b),
                                    sz, tg))

    def _item(self, comps, segs, s_cum, pl, cls, leg):
        """Flanges, gaskets and the item body for one placed item."""
        k = pl["kind"]
        node = pl["node"]
        w = pl["walk"]
        s_lo, s_hi = pl["s0"], pl["s1"]
        size = max(pl["size_before"], pl["size_after"])
        tag = pl["tag_after"] or pl["tag_before"] or leg["net"]["tag"]
        i = self._seg_index(s_cum, (s_lo + s_hi) / 2)
        p, q, u, L = segs[i]
        # flanges in walking order
        if w > 0:
            a_in, b_out = s_lo, s_hi
        else:
            a_in, b_out = s_hi, s_lo
        sgn = 1 if w > 0 else -1

        def P(s):
            return self._pt(segs, s_cum, s)
        if k in BREAKS:                             # the class changes here, nothing is built in
            pl["at"] = P(s_lo)
            return
        if pl["flanged"]:
            rt = {"rating": pl["rating"]} if pl["rating"] else {}
            fi, fo = pl["fl_in"], pl["fl_out"]
            body0 = a_in + sgn * fi
            body1 = body0 + sgn * pl["body"]
            if fi > 0:
                comps.append(self._comp("FLANGE", P(a_in), P(body0), size, tag, skey="FLWN",
                                        face="ep2", **rt))
            if not pl["bolted"]:                    # else the item before it has the gasket
                comps.append(self._comp("GASKET", P(body0), P(body0), size, tag, **rt))
            typ, extra = self._item_type(pl)
            given = self.reliefs.get(node.get("tag")) if k == "psv" else None
            if given and given["inlet"]["size"] != size:
                self.issues.add("ERROR", node["tag"], f"the relief valve has a {given['inlet']['size']:g}\" inlet, the "
                                f"pipe is {size:g}\": a reducer is missing on the P&ID", "API 526")
            api = re.match(r'\s*([\d ./]+?)"?\s*([A-Z])\s*([\d ./]+)"?\s*$', str(node.get("size") or "")) if k == "psv" else None
            if api:
                want = [S.size_in(api[1] + '"'), S.size_in(api[3] + '"')]
                have = [size, given["outlet"]["size"] if given else size]
                if want[0] != size or (given and want[1] != have[1]):
                    self.issues.add("WARN", node.get("tag") or tag, f"the P&ID gives the valve size {node['size']}, but its "
                                    f"lines are {_sz(size)}" + (f" and {_sz(have[1])}" if given else "") + ": the reducers at "
                                    "its flanges are missing on the P&ID, the model has a valve of the line sizes", "API 526")
            if given and given.get("assumed"):
                self.issues.add("WARN", node["tag"], "the relief valve has assumed dimensions (angle valve of ASME B16.10): "
                                "give the vendor's in relief_valves", "API 526")
            if k == "psv" and not given:
                self.issues.add("WARN", node.get("tag") or tag, "the relief valve has assumed dimensions and an outlet of "
                                "the size of its inlet: a real one turns the flow by 90 degrees and has a larger "
                                "outlet; route its outlet with the vendor's dimensions", "API 526")
            comps.append(self._comp(typ, P(body0), P(body1), size, tag, **extra, **rt))
            comps.append(self._comp("GASKET", P(body1), P(body1), size, tag, **rt))
            if fo > 0:
                comps.append(self._comp("FLANGE", P(body1), P(b_out), size, tag, skey="FLWN",
                                        face="ep1", **rt))
            pl["centre"] = P((body0 + body1) / 2)
            pl["axis"] = r3(u)
            return
        if k == "reducer":
            big, small = S.reducer_sizes(node["sizes"])
            s_in, s_out = pl["size_before"], pl["size_after"]
            comps.append(self._comp("REDUCER", P(a_in), P(b_out), s_in, tag, size2=s_out,
                                    ecc=node.get("ecc")))
            return
        if k in ("bp_open", "bp_close"):
            c = P((s_lo + s_hi) / 2)
            uu = vec(u) * (1 if w > 0 else -1)          # walking direction
            n = self._bypass_side(uu)
            bs = pl["station"].get("size") or size
            C = self._branch_c("TEE", size, bs)
            comps.append(self._comp("TEE", P(a_in), P(b_out), size, tag, cp=c, branch_size=bs,
                                    bp=r3(vec(c) + n * C)))
            st = leg.setdefault("stations", {}).setdefault(id(pl["station"]), {"st": pl["station"]})
            st[k + "_tag"] = tag
            st[k], st[k + "_c"] = vec(c), C              # the two tees differ behind a reducer
            st.update({"n": n, "size": bs, "run": max(size, st.get("run", 0)), "tag": tag})
            return
        if k in ("tap", "stub"):
            # the olet sits on a short piece of the run pipe
            if s_hi - s_lo > 1e-4:
                comps.append(self._comp("PIPE", P(a_in), P(b_out), size, tag))
            c = P((s_lo + s_hi) / 2)
            br = self._branch_dir(u, k)
            bs = 0.75
            if k == "tap":
                inst = node.get("inst") or "PI"
                comps.append(self._comp("OLET", c, None, size, tag, cp=c, branch_size=bs,
                                        bp=r3(vec(c) + br * (S.od_m(size) / 2 + 0.05)),
                                        instrument=inst, bdir=r3(br)))
            else:
                for items, end, given in pl["stubs"] or [([], None, None)]:
                    bs = given or 0.75
                    inst = (end or {}).get("inst")          # valved instrument connection: up
                    if inst:
                        br = self._branch_dir(u, "tap")
                    vt = next((i.get("vtype") or "gate" for i in items if i["kind"] == "valve"), "gate")
                    vtag = next((i.get("tag") for i in items if i.get("tag")), None)
                    comps.append(self._comp("OLET", c, None, size, tag, cp=c, branch_size=bs,
                                            bp=r3(vec(c) + br * (S.od_m(size) / 2 + 0.05)),
                                            bdir=r3(br),
                                            **({"instrument": inst} if inst else {"drain": True})))
                    bp = vec(c) + br * (S.od_m(size) / 2 + 0.05)
                    v0 = vec(c) + br * (S.od_m(size) / 2 + 0.08)
                    comps.append(self._comp("PIPE", r3(bp), r3(v0), bs, tag, small=True))
                    v1 = v0 + br * (self.valve_sizes.get((vt, SMALL, bs), {}).get("L")
                                    or S.valve_ff(vt, bs, pl.get("cls", "A")))
                    comps.append(self._comp("VALVE", r3(v0), r3(v1), bs, tag, vtype=vt,
                                            skey={"gate": "VT", "globe": "VG", "ball": "VB", "plug": "VP",
                                                  "check": "CK"}.get(vt, "VV") + "SW", small=True,
                                            role="instrument" if inst else "drain",
                                            **({"instrument": inst} if inst else {}),
                                            **({"item_tag": vtag} if vtag else {})))
                    if not inst:
                        comps.append(self._comp("CAP", r3(v1), r3(v1 + br * 0.03), bs, tag))
            return
        if k == "flange":                           # a flanged joint in the run
            c = P((s_lo + s_hi) / 2)
            comps.append(self._comp("FLANGE", P(a_in), c, size, tag, skey="FLWN", face="ep2"))
            comps.append(self._comp("GASKET", c, c, size, tag))
            comps.append(self._comp("FLANGE", c, P(b_out), size, tag, skey="FLWN", face="ep1"))
            return
        comps.append(self._comp("PIPE", P(a_in), P(b_out), size, tag))
        self.issues.add("ERROR", node.get("tag") or tag, f"an item of the kind '{k}' is on the P&ID but the model "
                        "cannot build it: pipe is drawn in its place")

    @staticmethod
    def _bypass_side(u):
        """Bypass beside a horizontal run (same elevation, operable from grade), and to the
        side of a vertical one."""
        if abs(u[2]) < 0.5:
            n = np.cross([0, 0, 1], u)
        else:
            n = np.array([1.0, 0, 0])
        return unit(vec(n))

    def _bypass(self, comps, st):
        """Bypass loop of a control-valve station: riser, elbow, globe valve, elbow, riser."""
        a, b, n = st["bp_open"], st["bp_close"], st["n"]
        size, t1, t2 = st["size"], st["bp_open_tag"], st["bp_close_tag"]
        cls = self._high([self._cls(t1), self._cls(t2)])     # a class break is at the valve, which has the higher class
        tag = t1 if self._cls(t1) == cls else t2
        A, Ca, Cb = S.elbow_a(size), st["bp_open_c"], st["bp_close_c"]
        f = S.flange(size, cls)
        h = max(Ca + A, Cb + A, (f["od"] + S.flange(st["run"], cls)["od"]) / 2 + 0.08)
        u = unit(b - a)
        B1, B2 = a + n * h, b + n * h
        comps.append(self._comp("PIPE", r3(a + n * Ca), r3(B1 - n * A), size, t1, bypass=True))
        comps.append(self._comp("ELBOW", r3(B1 - n * A), r3(B1 + u * A), size, t1, cp=r3(B1),
                                angle=90, bypass=True))
        ff = S.valve_ff("globe", size, cls)
        mid = (B1 + B2) / 2
        v0, v1 = mid - u * ff / 2, mid + u * ff / 2
        f0, f1 = v0 - u * f["y"], v1 + u * f["y"]
        comps.append(self._comp("PIPE", r3(B1 + u * A), r3(f0), size, t1, bypass=True))
        comps.append(self._comp("FLANGE", r3(f0), r3(v0), size, tag, skey="FLWN", face="ep2"))
        comps.append(self._comp("GASKET", r3(v0), r3(v0), size, tag))
        comps.append(self._comp("VALVE", r3(v0), r3(v1), size, tag, vtype="globe", skey="VGFL",
                                role="bypass", pos=st["st"]["valve"].get("vpos"),
                                **({"item_tag": st["st"]["valve"]["tag"]} if st["st"]["valve"].get("tag") else {})))
        comps.append(self._comp("GASKET", r3(v1), r3(v1), size, tag))
        comps.append(self._comp("FLANGE", r3(v1), r3(f1), size, tag, skey="FLWN", face="ep1"))
        comps.append(self._comp("PIPE", r3(f1), r3(B2 - u * A), size, t2, bypass=True))
        comps.append(self._comp("ELBOW", r3(B2 - u * A), r3(B2 - n * A), size, t2, cp=r3(B2),
                                angle=90, bypass=True))
        comps.append(self._comp("PIPE", r3(B2 - n * A), r3(b + n * Cb), size, t2, bypass=True))

    def _branch_dir(self, u, kind):
        if abs(u[2]) < 0.5:                  # horizontal pipe: drains down, instruments up
            return vec([0, 0, -1]) if kind == "stub" else vec([0, 0, 1])
        return vec([1, 0, 0]) if abs(u[0]) < 0.5 else vec([0, 1, 0])

    def _angle_psv(self, comps, reliefs, net=()):
        """A relief valve that stands upright on its nozzle and blows to the open: its outlet turns to the side."""
        i = next((i for i, c in enumerate(comps) if c.get("kind") == "psv"), None)
        if i is None:
            return
        v, tail = comps[i], comps[i + 1:]
        a, b = vec(v["ep1"]), vec(v["ep2"])
        if b[2] - a[2] < 0.05 or math.hypot(*(b - a)[:2]) > 1e-3 or \
                any(c["type"] not in ("GASKET", "FLANGE", "PIPE") for c in tail):
            return
        side = net["relief_side"] if "relief_side" in net else vec([1.0, 0.0, 0.0])
        given = reliefs.get(v.get("item_tag"))
        if given:                                   # real body: larger outlet, its own flange and a short tail pipe
            o, size, tag = given["outlet"], given["outlet"]["size"], given.get("line") or v["tag"]
            c0 = a + vec([0, 0, given["inlet"]["face"]])
            f0 = c0 + side * o["face"]
            f1 = f0 + side * S.flange(size, None, o["rating"])["y"]
            rt = {"rating": o["rating"]} if o["rating"] != S.rating_of(v["cls"]) else {}
            v.update(cp=r3(c0), ep2=r3(f0), size2=size, rating2=o["rating"])
            if given.get("H"):
                v["vdim"] = {"H": given["H"]}
            if net.get("relief_line"):              # the outlet line brings its own flange
                del comps[i + 1:]
                return
            comps[i + 1:] = [self._comp("GASKET", r3(f0), r3(f0), size, tag, **rt),
                             self._comp("FLANGE", r3(f0), r3(f1), size, tag, skey="FLWN", face="ep1", **rt),
                             self._comp("PIPE", r3(f1), r3(f1 + side * 0.15), size, tag)]
            return
        c0 = (a + b) / 2
        for c in tail:
            for k in ("ep1", "ep2"):
                c[k] = r3(c0 + side * (c[k][2] - c0[2]))
        v.update(cp=r3(c0), ep2=r3(c0 + side * (b[2] - c0[2])))

    def _item_type(self, pl):
        node, k = pl["node"], pl["kind"]
        if k == "valve":
            vt = node.get("vtype", "gate")
            return "VALVE", {"vtype": vt, "skey": {"gate": "VTFL", "globe": "VGFL", "ball": "VBFL",
                                                   "plug": "VPFL", "butterfly": "VYFL"}.get(vt, "VVFL"),
                             "pos": node.get("vpos"), "role": node.get("role"),
                             "fp": node.get("fp"),
                             **({"item_tag": node["tag"]} if node.get("tag") else {})}
        if k == "check":
            return "VALVE", {"vtype": "check", "skey": "CKFL", "item_tag": node.get("tag"),
                             "with_flow": pl.get("with_flow"), "walk": pl["walk"]}
        if k == "onoff":
            return "VALVE", {"vtype": "ball", "skey": "VBFL", "item_tag": node.get("tag"),
                             "actuated": True, "fail": node.get("fail")}
        if k in ("control", "cv", "regulator"):
            return "VALVE", {"vtype": "control", "skey": "CVFL", "item_tag": node.get("tag"),
                             "actuated": True, "fail": node.get("fail"),
                             **({"vendor": self.valves[node["tag"]]} if node.get("tag") in self.valves else {})}
        if k == "strainer":
            return "STRAINER", {"skey": "FILT", "item_tag": node.get("tag"),
                                "temporary": node.get("temporary")}
        return "MISC", {"skey": "MISC", "item_tag": node.get("tag"), "kind": k}

    # ================================================================ supports
    def _supports(self):
        racks = [e for e in self.ri["equipment"] if e["type"] == "rack"]
        self.supports, none = [], []
        for leg in self.legs:
            if leg.get("underground") is not None:
                continue
            for c in leg.get("comps", []):
                if c["type"] != "PIPE":
                    continue
                a, b = vec(c["ep1"]), vec(c["ep2"])
                L = np.linalg.norm(b - a)
                if L > 2.0 and abs(b[2] - a[2]) > L - 1e-6:
                    self._guides(c, max(a, b, key=lambda q: q[2]), L)
                if L < 0.5 or abs(b[2] - a[2]) > 1e-6:
                    continue
                u = (b - a) / L
                on_rack = None
                for rk in racks:
                    x0, y0, x1, y1 = Router.bbox(rk["footprint"])
                    mid = (a + b) / 2
                    if x0 - 0.1 <= mid[0] <= x1 + 0.1 and y0 - 0.1 <= mid[1] <= y1 + 0.1 and \
                            any(abs(mid[2] - (t + 0.5)) < 0.3 for t in rk["tiers"]):
                        on_rack = rk
                sp = S.span(c["size"])
                if on_rack is not None:
                    bay = on_rack.get("bay", 6.0)
                    x0, y0, x1, y1 = Router.bbox(on_rack["footprint"])
                    along_x = (x1 - x0) >= (y1 - y0)
                    beams = [x0 + i * bay for i in range(int((x1 - x0) / bay) + 1)] if along_x \
                        else [y0 + i * bay for i in range(int((y1 - y0) / bay) + 1)]
                    ax = 0 if along_x else 1
                    lo, hi = sorted((a[ax], b[ax]))
                    for bm in beams:
                        if lo - 1e-6 <= bm <= hi + 1e-6:
                            p = a + u * abs(bm - a[ax])
                            self.supports.append({"at": r3(p), "type": "rack beam (shoe)",
                                                  "tag": c["tag"], "size": c["size"]})
                    if bay > sp + 1e-6:
                        self.issues.add("WARN", c["tag"], f'{_sz(c["size"])} line on the rack: bay '
                                        f"{bay:.1f} m exceeds the suggested span {sp:.1f} m: add "
                                        "an intermediate support or route on a smaller-span tier",
                                        "ASME B31.1 Table 121.5")
                    continue
                n = max(1, math.ceil(L / sp))
                for k in range(n + 1):
                    if k == 0 and L < sp:
                        continue
                    p = a + u * min(L, max(0.0, k * L / n))
                    if 0.2 < np.linalg.norm(p - a) < L - 0.2 or n == 1:
                        arm = self._arm(c, a, u, L, float(np.linalg.norm(p - a)), sp)
                        if arm:
                            self.supports.append(arm)
                            continue
                        q = self._post_place(a, u, L, float(np.linalg.norm(p - a)), c)
                        if q is None:
                            none.append((c, p, sp))
                            continue
                        p = q
                        typ = "grade support" if p[2] < 1.2 else "pipe support (T-post / steel)"
                        self.supports.append({"at": r3(p), "type": typ, "tag": c["tag"],
                                              "size": c["size"]})

        for c, p, sp in none:                       # a short piece is carried by its neighbours
            if not any(s["tag"] == c["tag"] and math.dist(s["at"], p) < sp / 2 for s in self.supports):
                self.issues.add("WARN", c["tag"], f"no room for a support post under the pipe near {_fmt(p)}: hang it or support it from steel")

    def _number_supports(self):
        """PS-001 ... in line order, and the height of the posts that stand on grade."""
        order = {t: i for i, t in enumerate(self.line_tags())}
        self.supports.sort(key=lambda s: (order.get(s["tag"], 1e9), s["at"]))
        for i, s in enumerate(self.supports, 1):
            s["mark"] = f"PS-{i:03d}"
            if "rack" not in s["type"] and not s.get("on"):
                s["post"] = round(max(0.0, s["at"][2] - S.od_m(s["size"]) / 2), 2)

    def _carrier(self, p, kind="shoe", reach=S.RULES["shell_support"]):
        """The vertical vessel whose shell can carry a pipe at p: (equipment, centre, radius, gap) or None."""
        for e in self.ri["equipment"]:
            if e["type"] not in VERTICAL or e["type"] == "tank" or p[2] < S.RULES["shell_support_from"] \
                    or not e.get("bottom_el", e["base_el"]) + 0.3 < p[2] < e["top_el"] + 1.2:
                continue
            x0, y0, x1, y1 = Router.bbox(e["footprint"])
            c, r = vec([(x0 + x1) / 2, (y0 + y1) / 2, 0]), (x1 - x0) / 2
            if kind == "guide" and p[2] > e["top_el"] - r / 2 - 0.1:
                continue
            g = math.hypot(*(p - c)[:2]) - r
            if 0.02 < g <= reach:
                return e, c, r, g
        return None

    def _bracket(self, c, p, near, kind):
        """Support at p on a bracket bolted to clips of the vessel; kind: shoe or guide."""
        from .platforms import _bar, _box
        e, m, r, g = near
        n = vec([p[0] - m[0], p[1] - m[1], 0])
        n /= np.linalg.norm(n)
        R = S.od_m(c["size"]) / 2
        zs = p[2] if kind == "guide" else min(p[2] - R - 0.1, e["top_el"] - r / 2 - 0.1)
        root = vec([m[0], m[1], zs]) + n * (r + 0.01)
        tip = vec([p[0], p[1], zs])
        L = float(np.linalg.norm(tip - root))
        sh = [_box([root[0] - .06, root[1] - .06, zs - 0.1], [root[0] + .06, root[1] + .06, zs + 0.1], "steel")]
        if kind == "guide":
            if L - R > 0.03:
                sh.append(_bar(root, root + n * (L - R), 0.03, "steel"))
            sh.append({"k": "ring", "c": r3(tip), "u": [0.0, 0.0, 1.0], "R": round(R + 0.012, 4), "r": 0.012, "m": "steel"})
        else:
            sh.append(_bar(root, tip + n * 0.1, 0.04, "steel"))
            foot = max(zs - max(0.35, L * 0.8), e.get("bottom_el", e["base_el"]) + 0.1)
            if L > 0.3 and foot < zs - 0.2:
                sh.append(_bar([*(root + n * 0.01)[:2], foot], [*(root + n * L * 0.85)[:2], zs - 0.04], 0.03, "steel"))
            if p[2] - R - zs > 0.02:
                sh.append(_bar(tip, [p[0], p[1], p[2] - R], 0.04, "steel"))
        word = "pipe guide" if kind == "guide" else "pipe support"
        return {"at": r3(p), "type": f"{word} (bracket on {e['tag']})", "tag": c["tag"], "size": c["size"], "on": e["tag"],
                "shapes": sh, "arm": [r3(root), r3(tip)]}

    def _arm(self, c, a, u, L, s, span):
        """A support on the shell of a tall vessel near s on a level pipe, instead of a post of that height."""
        for d in np.arange(0, span / 2, 0.1):
            for q in (s - d, s + d):
                if 0.05 <= q <= L - 0.05:
                    near = self._carrier(a + u * q)
                    if near:
                        return self._bracket(c, a + u * q, near, "shoe")
        return None

    def _guides(self, c, top, L):
        """A riser beside a tall vessel: a resting support near its top and guides below it."""
        n = max(1, math.ceil(L / S.RULES["riser_guides"]))
        for k in range(n):
            p = top - vec([0, 0, min(0.4, L / 4) + (L - min(0.4, L / 4)) * k / n])
            near = self._carrier(p, "guide")
            if near:
                self.supports.append(self._bracket(c, p, near, "guide"))

    def _post_place(self, a, u, L, s, pipe):
        """Point of the pipe nearest to s whose post to grade misses equipment and lower lines."""
        eqs = [Router.bbox(e["footprint"]) for e in self.ri["equipment"]
               if e["type"] not in ("rack", "road") and e.get("base_el", 0) < a[2]]
        eqs += [(*lo[:2], *hi[:2]) for _, lo, hi in structure.steel(self.ri) if lo[2] < a[2]]
        z = a[2] - S.od_m(pipe["size"]) / 2
        low, wheels = [], []                            # what hangs below the top of the post, flanges of its own line too
        for c in self.components:
            if c is pipe or c.get("ep2") is None or c["type"] not in ("PIPE", "VALVE", "FLANGE", "ELBOW", "REDUCER", "TEE", "STRAINER", "MISC"):
                continue
            r = S.flange(c["size"], c.get("cls"))["od"] / 2 if c["type"] in ("VALVE", "FLANGE", "STRAINER", "MISC") and not c.get("small") \
                else S.od_m(c["size"]) / 2
            e1, e2 = vec(c["ep1"]), vec(c["ep2"])
            if min(e1[2], e2[2]) - (r if abs(e1[2] - e2[2]) < 0.05 else 0) < z - 0.01:
                low.append((e1, e2, r + 0.12 if r > S.od_m(c["size"]) / 2 else r + 0.1))
                if c["type"] == "VALVE" and abs(e1[2] - e2[2]) > 0.05 and not c.get("small") and c.get("vtype") != "check":
                    w = valve_size(c.get("vtype"), c["size"], S.od_m(c["size"]), c.get("vdim"))
                    wheels.append((e1, e2, w["wheel"] + w["W"] / 2 + 0.1))         # its handwheel may point to any side

        def free(p, low):
            if any(x0 - 0.1 < p[0] < x1 + 0.1 and y0 - 0.1 < p[1] < y1 + 0.1 for x0, y0, x1, y1 in eqs):
                return False
            f = vec([p[0], p[1], 0])
            return all(_dist_point_seg(f, vec([*e1[:2], 0]), vec([*e2[:2], 0])) > r for e1, e2, r in low)
        for what in (low + wheels, low) if wheels else (low,):
            for d in np.arange(0, L, 0.1):
                for t in (s - d, s + d):
                    if (d == 0 or 0.1 <= t <= L - 0.1) and free(a + u * t, what):
                        return a + u * t
        return None

    # ================================================================ checks
    def _checks(self):
        from . import platforms
        from .checks import run_checks
        sized(self.components, self.valve_sizes)
        for e in self.ri["equipment"]:
            e["_solids"] = solids(e)
        free = self._stems()
        spools = self._spools() if self._again else {}
        if spools:
            fresh = Model3D(*self._again, spools=spools).build()
            self.__dict__ = fresh.__dict__
            return False
        for node, L in self.spools.items():
            self.notes.append(f"{node}: {L:.2f} m of pipe between the nozzle and its valve, so that the valve and its operator stand "
                              "clear of the equipment")
        self._say_why()
        platforms.add(self, free)
        run_checks(self)
        for e in self.ri["equipment"]:
            del e["_solids"]

    STAYS = {
        "relief": "block valve of a relief valve: it stays at the relief valve, and that at the top of the vessel, so that the inlet line is "
                  "short (at most 3 % of the set pressure lost) and drains back into the vessel (API 520 Part II)",
        "vent": "vent at the high point of the equipment",
        "locked": "locked or car-sealed valve: it stays where the P&ID shows it, beside what it isolates",
        "config": "kept at the nozzle by `valves_at_nozzle`"}

    def _say_why(self):
        """Mark the valves that stay near the equipment with the reason."""
        for leg in self.legs:
            for pl in leg.get("placed") or []:
                if pl["kind"] != "valve":
                    continue
                why = self._keep_up(pl, leg) if leg["net"]["kind"] == "routed" else "vent" if pl["node"].get("role") == "vent" else None
                if leg["net"]["kind"] != "routed" and any(p["kind"] == "psv" for p in leg["placed"]):
                    why = "relief"
                if not why:
                    continue
                mid = (pl["s0"] + pl["s1"]) / 2
                pts = [vec(p) for p in leg["pts"]]
                segs = [(p, q, unit(q - p), float(np.linalg.norm(q - p))) for p, q in zip(pts, pts[1:])]
                at = vec(self._pt(segs, leg["s_cum"], mid))
                for c in leg["comps"]:
                    if c["type"] == "VALVE" and c.get("ep2") is not None and math.dist((vec(c["ep1"]) + vec(c["ep2"])) / 2, at) < 0.15:
                        c["stays"] = self.STAYS[why]

    def _stems(self):
        """Turn the stem of every valve (or the outlet of a relief valve) to where there is room for it.

        On a vertical pipe: the level direction with the most room. On a level pipe: up, and to a side only when something
        stands above. A direction that brings the valve into equipment, or its handwheel nearer than the clearance of
        standards.ACCESS, is never taken while another one is free. Returns the free directions of each valve.
        """
        from .checks import seg_dist
        solid = [(c, vec(c["ep1"]), vec(c["ep2"])) for c in self.components if c.get("ep2") is not None]
        solid += [(None, p - vec([0, 0, 3]), p + vec([0, 0, 3])) for e in self.ri["equipment"]
                  if e["type"] not in ("rack", "road") for p in [vec(list(np.mean(e["footprint"], axis=0)) + [e["top_el"] - 3])]]
        solid += [({"type": "POST", "size": 6}, vec([*s["at"][:2], 0]), vec([*s["at"][:2], s["post"]])) for s in self.supports if s.get("post")]
        free = {}
        for v, a, b in solid[:]:
            if v is None or v["type"] != "VALVE" or v.get("vtype") == "check":
                continue
            upright = abs(b[2] - a[2]) >= 0.9 * math.dist(a, b)
            z = valve_size(v.get("vtype"), v["size"], S.od_m(v["size"]), v.get("vdim"), v.get("small"))
            h = v["vendor"]["match"] + v["vendor"]["H"] if v.get("vendor") else z["top"]
            m = (a + b) / 2
            side = [0, 0, 0]
            side[1 if abs(b[0] - a[0]) > abs(b[1] - a[1]) else 0] = 1
            dirs = [(1, 0, 0), (0, 1, 0), (0, -1, 0), (-1, 0, 0)] if upright else \
                [(0, 0, 1), tuple(side), tuple(-k for k in side)]
            near = [(o, c, d) for o, c, d in solid if o is not v and seg_dist(a, b, c, d) < h + z["W"] + 1.5]
            room, hit = {}, {}
            for n in dirs:
                p, q = m + vec(n) * h * 0.5, m + vec(n) * h
                room[n] = min([seg_dist(p, q, c, d) - S.od_m(o["size"] if o else 1) / 2 for o, c, d in near] or [9.0])
                hit[n] = self._in_equipment(v, n)
            need = z["W"] / 2 + S.access("wheel_clear")
            ok = [n for n in dirs if hit[n] <= 0] or sorted(dirs, key=lambda n: hit[n])[:1]
            free[id(v)] = [list(n) for n in ok if room[n] >= need - 1e-6]
            if upright:
                best = max(room[n] for n in ok)
                v["stem"] = list(next(n for n in ok if room[n] > min(best, z["W"] / 2 + 0.15) - 1e-6))
            elif not v.get("stem") and ok[0] != (0, 0, 1) and not v.get("vendor"):
                v["stem"] = list(max(ok, key=lambda n: room[n]))
        return free

    def _spools(self):
        """A valve on a nozzle that runs into the equipment whichever way its stem points: the pipe it needs under it."""
        out = {}
        ends = [t for leg in self.legs for t in (leg["start"], leg["end"]) if t and t.get("kind") == "nozzle" and "F" in t]
        for v in self.components:
            if v["type"] != "VALVE" or v.get("ep2") is None or v.get("small"):
                continue
            stem = v.get("stem")
            if self._in_equipment(v, stem) <= 0.01:
                continue
            near = [t for t in ends if min(math.dist(v["ep1"], t["F"]), math.dist(v["ep2"], t["F"])) < 0.3]
            if not near:
                continue
            t = near[0]
            for L in np.arange(0.1, 1.51, 0.05):
                w = {**v, "ep1": list(vec(v["ep1"]) + t["d"] * L), "ep2": list(vec(v["ep2"]) + t["d"] * L)}
                if self._in_equipment(w, stem) <= 0:
                    out[t["id"]] = round(float(L), 2)
                    break
        return out

    def _in_equipment(self, v, n):
        """How far the valve with its stem along n is inside equipment or inside the clearance of its handwheel, m."""
        eqs = [e for e in self.ri["equipment"] if e["type"] not in ("rack", "road")]
        d = deepest(points(v, n), eqs)[0]
        if v.get("vendor") or v.get("actuated") or v.get("small"):
            return max(d, 0.0)
        return max(d, deepest(wheel_points(v, n), eqs)[0] + S.access("wheel_clear"), 0.0)

    # ================================================================ export helpers
    def line_tags(self):
        out = {}
        for c in self.components:
            if c.get("tag"):
                out.setdefault(c["tag"], []).append(c)
        return out


def _polyline(a, pts, b=None):
    """Corner points from the nozzle face of terminal a, along the routed points, to that of b."""
    mid = [tuple(a["P"])] + pts + ([tuple(b["P"])] if b else [])
    head = [] if on_axis(a["d"]) else [tuple(a["F"])]
    tail = [] if b is None or on_axis(b["d"]) else [tuple(b["F"])]
    mid = ([] if head else [tuple(a["F"])]) + mid + ([tuple(b["F"])] if b is not None and not tail else [])
    return head + simplify(mid) + tail


def _dist(a, b):
    return math.dist(tuple(a), tuple(b))


def _dist_point_seg(P, a, b):
    ab = b - a
    L2 = float(np.dot(ab, ab))
    t = 0.0 if L2 < 1e-12 else float(np.clip(np.dot(P - a, ab) / L2, 0, 1))
    return float(np.linalg.norm(a + ab * t - P))


def _drop_slivers(comps, tol=0.0015):
    """A pipe piece of about a millimetre is rounding, not pipe: the next component takes its end."""
    out = [c for c in comps if c["type"] != "PIPE" or math.dist(c["ep1"], c["ep2"]) > tol]
    for p in comps:
        if p["type"] != "PIPE" or math.dist(p["ep1"], p["ep2"]) > tol:
            continue
        near = [(c, e, p[k], p[o]) for k, o in (("ep1", "ep2"), ("ep2", "ep1")) for c in out
                for e in ("ep1", "ep2") if c.get(e) is not None and math.dist(c[e], p[k]) < 1e-6]
        if near:                                 # an elbow keeps its two equal arms
            c, e, _, to = min(near, key=lambda t: t[0]["type"] in ("ELBOW", "TEE"))
            c[e] = to
    return out


def _fmt(p):
    return f"E {p[0]:.2f} N {p[1]:.2f} EL {p[2]:.2f}"


def _sz(s):
    if abs(s - round(s)) < 1e-6:
        return f'{int(round(s))}"'
    return {0.5: '1/2"', 0.75: '3/4"', 1.5: '1 1/2"'}.get(s, f'{s}"')
