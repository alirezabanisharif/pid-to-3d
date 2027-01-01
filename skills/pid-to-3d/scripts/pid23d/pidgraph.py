"""Read a P&ID model (``*_model.json`` of the pid-generator skill) into a piping graph.

The P&ID is the master for *what* is in each line: which nozzles and battery
limits it joins, its branches, and every inline item in flow order (valves,
check valves, control and shut-down valves, reducers, strainers, instrument
connections, drains and vents). The layout gives *where*.
"""
import json
import re
from collections import defaultdict, deque

from . import standards as S

INLINE = {"valve", "check", "onoff", "control", "cv", "regulator", "reducer", "strainer",
          "tap", "fe", "flowelement", "ro", "blind", "specbreak", "spec", "trap", "steamtrap",
          "psv", "flange"}
BREAKS = ("specbreak", "spec")
TAG_RE = re.compile(r'^(?P<size>[\d\s/]+")-(?P<comm>[A-Z0-9]+)-(?P<seq>[A-Z0-9.]+)-(?P<cls>[A-Z0-9]+)'
                    r'(?:-(?P<ins>[A-Z0-9]+))?$')


def parse_tag(tag):
    m = TAG_RE.match(tag or "")
    if not m:
        return None
    d = m.groupdict()
    d["size_in"] = S.size_in(d["size"])
    d["tag"] = tag
    return d


class PIDGraph:
    def __init__(self, model):
        self.model = model
        self.nodes = {n["id"]: dict(n) for n in model["nodes"]}
        self.equipment = model.get("equipment", {})
        self.connectors = {c["node"]: c for c in model.get("connectors", [])}
        self.adj = defaultdict(dict)          # node -> {neighbour: edge}
        for e in model["edges"]:
            if isinstance(e.get("run"), list):        # pipe without a run of its own (relief valve on its nozzle)
                e["run"] = None
            if e.get("signal"):
                continue
            a, b = e["a"], e["b"]
            if a == b or a not in self.nodes or b not in self.nodes:
                continue
            # impulse lines to instruments are not piping (the tap stays inline)
            if "instrument" in (self.nodes[a].get("kind"), self.nodes[b].get("kind")):
                continue
            self.adj[a][b] = e
            self.adj[b][a] = e
        self._stations()
        self._tags()
        self._breaks()
        self._sizes()

    def _stations(self):
        """Control-valve stations: the bypass valve and its two pipes are taken out of the
        graph (which then stays a tree) and kept as a station on the two tees."""
        self.station_of = {}          # tee node -> station
        for n in list(self.nodes.values()):
            if n.get("kind") != "valve" or not (n.get("role") == "bypass" or self._is_bypass(n["id"])):
                continue
            v = n["id"]
            nbs = self._loop_ends(v)
            if nbs is None:
                continue
            st = {"valve": n, "tees": tuple(nbs), "size": S.size_in(self.adj[v][nbs[0]].get("size"))}
            for t in nbs:
                self.station_of[t] = st
                del self.adj[t][v]
            del self.adj[v]

    def _loop_ends(self, v):
        """The two tees at the ends of the pipe through valve v; plain bends on the way are taken out."""
        if len(self.adj[v]) != 2:
            return None
        ends, bends = [], []
        for nb in list(self.adj[v]):
            prev, n = v, nb
            while self.nodes[n].get("kind") == "point" and len(self.adj[n]) == 2:
                bends.append(n)
                prev, n = n, next(m for m in self.adj[n] if m != prev)
            ends.append((n, prev))
        if ends[0][0] == ends[1][0] or any(self.kind(t) in INLINE | {"nozzle", "offpage"} for t, _ in ends):
            return None
        for t, last in ends:
            if last != v:
                e = self.adj[t].pop(last)
                self.adj[t][v] = self.adj[v][t] = e
        for b in bends:
            for m in list(self.adj[b]):
                self.adj[m].pop(b, None)
            del self.adj[b]
        return [t for t, _ in ends]

    def _is_bypass(self, v):
        """A valve without the role `bypass` that closes a loop around a control or on-off valve."""
        if len(self.adj[v]) != 2 or not all(e.get("minor") for e in self.adj[v].values()):
            return False
        a, b = self.adj[v]
        prev, q = {a: None}, deque([a])
        while q:
            n = q.popleft()
            for m in self.adj[n]:
                if m != v and m not in prev:
                    prev[m] = n
                    q.append(m)
        n, kinds = b, []
        while n is not None and n in prev:
            kinds.append(self.kind(n))
            n = prev[n]
        return any(k in ("onoff", "cv", "control", "regulator") for k in kinds)

    @classmethod
    def load(cls, path):
        with open(path) as f:
            return cls(json.load(f))

    # ------------------------------------------------------------ line tags
    def _tags(self):
        run_tag = {}
        for e in self.model["edges"]:
            if e.get("tag") and e.get("run") is not None:
                run_tag.setdefault(e["run"], e["tag"])
        for a in self.adj:
            for b, e in self.adj[a].items():
                if not e.get("_tag"):
                    e["_tag"] = e.get("tag") or (run_tag.get(e["run"]) if e.get("run") is not None else None)
        # tees with a new tag carry it on their outgoing side
        for n in self.nodes.values():
            if n.get("kind") == "tee" and n.get("newtag"):
                for b, e in self.adj[n["id"]].items():
                    if not e.get("_tag"):
                        e["_tag"] = n["newtag"]
        # propagate along the pipe through inline items; across a reducer only what is still without a number then
        # (the line goes on, but the size in its number is not the size there). A relief valve ends its inlet line.
        for stop in ("reducer", None):
            changed = True
            while changed:
                changed = False
                for a in list(self.adj):
                    run = [e for e in self.adj[a].values() if not (self.kind(a) == "branch" and self._to_drain(a, e))]
                    if len(run) != 2 or self.kind(a) in (stop, "psv"):
                        continue
                    for e, o in (run, run[::-1]):
                        if e.get("_tag") and not o.get("_tag"):
                            o["_tag"] = e["_tag"]
                            o["_far"] = stop is None and (e.get("_far") or self.kind(a) == "reducer")
                            changed = True

    def _to_drain(self, a, e):
        """The small side of a branch: the pipe to its drain or vent valve."""
        o = self.nodes[e["b"] if e["a"] == a else e["a"]]
        return bool(e.get("minor")) or o.get("role") in ("drain", "vent")

    def _breaks(self):
        """Limits between two piping classes: downstream of the break the line has the number (`newtag`) or the
        class (`after`) that the P&ID gives there, on the run and on the branches that are part of the same line."""
        same = lambda t: t and (t["comm"], t["seq"], t["cls"])
        for n in self.nodes.values():
            if n.get("kind") not in BREAKS or len(self.adj[n["id"]]) != 2:
                continue
            b = n["id"]
            up = [m for m, e in self.adj[b].items() if e["b"] == b]
            dn = [m for m, e in self.adj[b].items() if e["a"] == b]
            if len(up) != 1 or len(dn) != 1:
                continue
            old, new = parse_tag(self.adj[b][dn[0]].get("_tag")), parse_tag(n.get("newtag"))
            if not old or same(old) != same(parse_tag(self.adj[b][up[0]].get("_tag"))) or not (new or n.get("after")):
                continue
            seen, q = {b}, deque([(b, dn[0])])
            while q:
                a, m = q.popleft()
                e = self.adj[a][m]
                t = parse_tag(e.get("_tag"))
                if same(t) != same(old):
                    continue
                to = {**t, **({k: new[k] for k in ("comm", "seq", "cls", "ins")} if new else {"cls": n["after"]})}
                e["_tag"] = f'{t["size"]}-{to["comm"]}-{to["seq"]}-{to["cls"]}' + (f'-{to["ins"]}' if to["ins"] else "")
                if m not in seen and self.nodes[m].get("kind") not in BREAKS:
                    seen.add(m)
                    q.extend((m, o) for o in self.adj[m] if o not in seen)

    def edge_tag(self, a, b):
        return self.adj[a][b].get("_tag")

    # ------------------------------------------------------------ sizes
    def _sizes(self):
        """Nominal size on every edge: from the line tag, the nozzle size, or reducers."""
        for a in self.adj:
            for b, e in self.adj[a].items():
                if e.get("_size") is None and e.get("size"):
                    e["_size"] = S.size_in(e["size"])
                if e.get("_size") is None and not e.get("_far"):
                    t = parse_tag(e.get("_tag"))
                    if t:
                        e["_size"] = t["size_in"]
        for n in self.nodes.values():
            if n.get("kind") == "nozzle" and n.get("size"):
                for b, e in self.adj[n["id"]].items():
                    if e.get("_size") is None or n.get("nkind") in ("suction", "discharge"):
                        e["_size"] = e.get("_size") or S.size_in(n["size"])
        # reducers: the edge on the side away from a known size takes the other size
        for n in self.nodes.values():
            if n.get("kind") != "reducer" or len(self.adj[n["id"]]) != 2:
                continue
            big, small = S.reducer_sizes(n["sizes"])
            if n.get("enlarger"):
                big, small = max(big, small), min(big, small)
            (b1, e1), (b2, e2) = self.adj[n["id"]].items()
            for e, o in ((e1, e2), (e2, e1)):
                if e.get("_size") and not o.get("_size"):
                    o["_size"] = small if abs(e["_size"] - big) < 1e-6 else big
        changed = True
        while changed:
            changed = False
            for a in list(self.adj):
                if len(self.adj[a]) != 2 or self.nodes[a].get("kind") in ("reducer", "psv"):
                    continue
                (b1, e1), (b2, e2) = self.adj[a].items()
                for e, o in ((e1, e2), (e2, e1)):
                    if e.get("_size") and not o.get("_size"):
                        o["_size"] = e["_size"]
                        changed = True
        # reducers: sizes are given in flow order ('4"x3"' reducer, '2"x3"' enlarger); the edge
        # orientation of the run gives upstream / downstream. The downstream side keeps the
        # second size up to the next reducer, junction or terminal.
        for n in self.nodes.values():
            if n.get("kind") != "reducer" or len(self.adj[n["id"]]) != 2:
                continue
            r = n["id"]
            s1, s2 = S.reducer_sizes(n["sizes"])
            up = [b for b, e in self.adj[r].items() if e["b"] == r]
            dn = [b for b, e in self.adj[r].items() if e["a"] == r]
            if len(up) != 1 or len(dn) != 1:
                continue
            self.adj[r][up[0]]["_size"] = s1
            prev, cur, size = r, dn[0], s2
            self.adj[r][cur]["_size"] = size
            while len(self.adj[cur]) == 2 and self.kind(cur) != "reducer":
                nxt = [m for m in self.adj[cur] if m != prev][0]
                self.adj[cur][nxt]["_size"] = size
                prev, cur = cur, nxt
        # reducers whose both sides are unknown or tagged: derive from the reducer itself
        for n in self.nodes.values():
            if n.get("kind") == "reducer":
                big, small = S.reducer_sizes(n["sizes"])
                for b, e in self.adj[n["id"]].items():
                    if e.get("_size") is None:
                        e["_size"] = max(big, small)

        for a in self.adj:                    # no size found: the one in the number of the line
            for e in self.adj[a].values():
                t = parse_tag(e.get("_tag"))
                if e.get("_size") is None and t:
                    e["_size"] = t["size_in"]

    def cut_relief(self, r):
        """Split the pipe at relief valve r: its inlet pipe ends there in the open, its outlet is a nozzle of its own.
        Returns (inlet nozzle, outlet node, size in, size out), or None when it does not stand on a nozzle."""
        if len(self.adj[r]) != 2:
            return None
        for up in self.adj[r]:
            dn = next(m for m in self.adj[r] if m != up)
            prev, n = r, up
            while self.kind(n) != "nozzle" and len(self.adj[n]) == 2:
                prev, n = n, next(m for m in self.adj[n] if m != prev)
            if self.kind(n) == "nozzle":
                break
        else:
            return None
        prev, m = r, dn
        while len(self.adj[m]) == 2:
            prev, m = m, next(x for x in self.adj[m] if x != prev)
        if self.kind(m) in ("point", "end") and len(self.adj[m]) == 1:
            return None                             # blows to the open
        s_in, s_out = self.edge_size(up, r), self.edge_size(r, dn)
        e = self.adj[r].pop(dn)
        del self.adj[dn][r]
        end = max(self.nodes) + 1
        out = end + 1
        self.nodes[end] = {"id": end, "kind": "end"}
        self.nodes[out] = {"id": out, "kind": "nozzle", "owner": self.nodes[r].get("tag") or f"PSV-{r}", "label": "OUT",
                           "nkind": "relief outlet", "size": S.size_text(s_out, None)}
        self.adj[r][end] = {"a": r, "b": end, "_tag": self.adj[r][up].get("_tag"), "_size": s_in}
        self.adj[end] = {r: self.adj[r][end]}
        self.adj[out] = {dn: {**e, "a": out, "b": dn}}
        self.adj[dn][out] = self.adj[out][dn]
        return n, out, s_in, s_out

    def edge_size(self, a, b):
        return self.adj[a][b].get("_size") or 2.0

    # ------------------------------------------------------------ structure
    def kind(self, n):
        return self.nodes[n].get("kind")

    def degree(self, n):
        return len(self.adj[n])

    def is_terminal(self, n):
        k = self.kind(n)
        return self.degree(n) == 1 or k in ("nozzle", "offpage")

    def _stub_side(self, j, nb):
        """True if the subtree beyond j->nb is a local drain/vent stub (no nozzle, no connector)."""
        seen, q, kinds = {j}, deque([nb]), []
        while q:
            n = q.popleft()
            if n in seen:
                continue
            seen.add(n)
            k = self.kind(n)
            kinds.append(k)
            if k in ("nozzle", "offpage", "psv"):
                return False
            if len(seen) > 8:
                return False
            for m in self.adj[n]:
                if m not in seen:
                    q.append(m)
        return True

    def stub_items(self, j, nb):
        """(ordered items, end node, size if the P&ID gives one) of a stub hanging off node j."""
        out, prev, n = [], j, nb
        size = S.size_in(self.adj[j][nb].get("size"))
        while True:
            node = self.nodes[n]
            if node.get("kind") in INLINE:
                out.append(node)
            nxt = [m for m in self.adj[n] if m != prev]
            if len(nxt) != 1:
                return out, node, size
            prev, n = n, nxt[0]

    def networks(self):
        """Connected pipe networks, with drain/vent stubs folded into their parent line.

        Returns a list of dicts: {terminals, junctions, nodes, stubs: {node: (items, end)}}."""
        stub_of = {}
        for n in self.adj:
            if self.degree(n) >= 3 and self.kind(n) in ("branch", "tee", "point"):
                for nb in self.adj[n]:
                    if self._stub_side(n, nb):
                        stub_of.setdefault(n, []).append(nb)
        blocked = set()
        for j, nbs in stub_of.items():
            if self.degree(j) - len(nbs) < 2:      # a junction of stubs only: keep one side
                nbs[:] = nbs[:max(0, self.degree(j) - 2)]
            for nb in nbs:
                q = deque([nb])
                while q:
                    n = q.popleft()
                    if n in blocked or n == j:
                        continue
                    blocked.add(n)
                    q.extend(m for m in self.adj[n] if m != j)
        seen, nets = set(), []
        for start in self.adj:
            if start in seen or start in blocked:
                continue
            comp, q = [], deque([start])
            while q:
                n = q.popleft()
                if n in seen or n in blocked:
                    continue
                seen.add(n)
                comp.append(n)
                q.extend(m for m in self.adj[n] if m not in seen and m not in blocked)
            sub = {n: [m for m in self.adj[n] if m not in blocked] for n in comp}
            terms = [n for n in comp if len(sub[n]) == 1 or self.kind(n) in ("nozzle", "offpage")]
            juncs = [n for n in comp if len(sub[n]) >= 3]
            stubs = {}
            for j in comp:
                for nb in stub_of.get(j, []):
                    stubs.setdefault(j, []).append(self.stub_items(j, nb))
            nets.append({"nodes": comp, "adj": sub, "terminals": terms, "junctions": juncs,
                         "stubs": stubs})
        return nets

    def path(self, net, a, b):
        """Node path a..b inside a network (BFS; the network is a tree)."""
        prev, q = {a: None}, deque([a])
        while q:
            n = q.popleft()
            if n == b:
                break
            for m in net["adj"][n]:
                if m not in prev:
                    prev[m] = n
                    q.append(m)
        if b not in prev:
            return None
        out = [b]
        while prev[out[-1]] is not None:
            out.append(prev[out[-1]])
        return out[::-1]

    def items_on(self, net, path):
        """Inline items along a node path (excluding the end nodes), with the line tag and
        nominal size on the far side of each item (walking along the path)."""
        out = []
        for i in range(1, len(path) - 1):
            n = path[i]
            node = self.nodes[n]
            k = node.get("kind")
            if n in self.station_of:
                st = self.station_of[n]
                other = [t for t in st["tees"] if t != n][0]
                opening = other in path[i + 1:]
                out.append({"with_flow": True, "node": node, "id": n,
                            "kind": "bp_open" if opening else "bp_close", "station": st,
                            "size_before": self.edge_size(path[i - 1], n),
                            "size_after": self.edge_size(n, path[i + 1]),
                            "tag_after": self.edge_tag(n, path[i + 1]),
                            "tag_before": self.edge_tag(path[i - 1], n), "stubs": []})
                continue
            if k in INLINE or n in net["stubs"]:
                e_in = self.adj[path[i - 1]][n]
                out.append({"with_flow": e_in.get("a") == path[i - 1],"node": node, "id": n, "kind": k if k in INLINE else "stub",
                            "size_before": self.edge_size(path[i - 1], n),
                            "size_after": self.edge_size(n, path[i + 1]),
                            "tag_after": self.edge_tag(n, path[i + 1]),
                            "tag_before": self.edge_tag(path[i - 1], n),
                            "stubs": net["stubs"].get(n, [])})
        return out
