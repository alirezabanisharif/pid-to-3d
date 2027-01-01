"""Your own equipment library: dimensions measured once (from a drawing, a catalogue or a CAD file), used in every project.

A YAML or JSON file that grows by one entry for each new piece of equipment::

    valves:
      - {type: ball, rating: CL150, size: 4, units: mm, H: 180, R: 400, pieces: 3, source: "..."}
      - {type: gate, rating: CL150, size: 4, units: mm, H: 610, W: 280, source: "..."}
    equipment:
      pump-80x50:                       # any name
        kind: pump                      # pump, or exchanger, drum, column, filter, ...
        source: maker's drawing 123     # required
        permission: open                # open (default) or hold: held entries are refused
        note: ...                       # what was not on the drawing, what differs from the standard
        data: {...}                     # the keys of vendor_pumps, vendor_equipment, vendor_valves or relief_valves

In the project's config::

    library: ../equipment/library.yaml  # from the config file; or a list of files
    vendor_pumps:
      P-101: {from: pump-80x50, shaft_el: 500}          # what stands here wins over the library

The valves of the library are used without being named (type, class and size); valve_sizes of the project wins. A list of
what the library holds: python3 -m pid23d.library library.yaml
"""
import copy
import json
import os
import sys

from . import cad

SECTIONS = ("vendor_pumps", "vendor_equipment", "vendor_valves", "relief_valves")
VALVE_KEYS = ("H", "W", "L", "R")


def read(path):
    with open(path, encoding="utf-8") as f:
        if str(path).endswith((".yaml", ".yml")):
            import yaml
            d = yaml.safe_load(f) or {}
        else:
            d = json.load(f)
    name = os.path.basename(path)
    if not isinstance(d, dict):
        raise ValueError(f"library {name}: 'valves' and 'equipment' expected")
    for i, v in enumerate(d.get("valves") or []):
        where = f"library {name}, valve {i + 1}"
        for k in ("type", "rating", "size", "source"):
            if not v.get(k):
                raise ValueError(f"{where}: '{k}' missing")
        if v.get("units", "mm") not in ("mm", "in"):
            raise ValueError(f"{where}: units '{v['units']}' not understood (mm or in)")
        _permission(v, where)
    for tag, e in (d.get("equipment") or {}).items():
        for k in ("kind", "source", "data"):
            if not e.get(k):
                raise ValueError(f"library {name}, {tag}: '{k}' missing")
        _permission(e, f"library {name}, {tag}")
    return d


def _permission(e, where):
    if e.get("permission", "open") not in ("open", "hold"):
        raise ValueError(f"{where}: permission is 'open' or 'hold'")


def _merge(a, b):
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def resolve(cfg, folder="."):
    """The config with the library's dimensions filled in; the config itself is not changed."""
    given = cfg.get("library")
    if not given:
        for s in SECTIONS:
            for tag, d in (cfg.get(s) or {}).items():
                if isinstance(d, dict) and "from" in d:
                    raise ValueError(f"{s} {tag}: 'from' needs a library in the config")
        return cad.files(copy.deepcopy(cfg), folder)
    out = cad.files(copy.deepcopy(cfg), folder)
    items, valves = {}, []
    for p in [given] if isinstance(given, str) else given:
        d = read(os.path.join(folder, p))
        for tag, e in (d.get("equipment") or {}).items():
            if tag in items:
                raise ValueError(f"library: '{tag}' is there twice")
            if e["data"].get("cad"):
                e = {**e, "data": {**e["data"], "cad": os.path.join(folder, os.path.dirname(p), e["data"]["cad"])}}
            items[tag] = e
        valves += [v for v in d.get("valves") or [] if v.get("permission", "open") == "open"]
    for s in SECTIONS:
        for tag, d in (out.get(s) or {}).items():
            if not isinstance(d, dict) or "from" not in d:
                continue
            name = d.pop("from")
            if name not in items:
                raise ValueError(f"{s} {tag}: '{name}' is not in the library")
            e = items[name]
            if e.get("permission", "open") != "open":
                raise ValueError(f"{s} {tag}: '{name}' is on hold in the library ({e.get('note') or 'no reason given'})")
            out[s][tag] = _merge({"drawing": e["source"], "model": name, **e["data"]}, d)
    if valves:
        out["valve_sizes"] = valve_table(valves, out.get("valve_sizes") or {})
    return out


def valve_table(valves, own):
    """valve_sizes in mm from the library's valves and the project's own table, which wins."""
    from . import standards as S
    table, seen = {"units": "mm"}, {}
    k = {"mm": 1.0, "in": 25.4}
    rows = [(v["type"], v["rating"], v["size"], v, k[v.get("units", "mm")], False) for v in valves]
    if own.get("units", "mm") not in k:
        raise ValueError(f"valve_sizes: units '{own['units']}' not understood (mm or in)")
    rows += [(vt, r, z, d, k[own.get("units", "mm")], True) for vt, rs in own.items() if vt != "units"
             for r, zs in rs.items() for z, d in zs.items()]
    for vt, rating, size, d, f, mine in rows:
        s = S.size_in(size)
        if s is None:
            raise ValueError(f"library: valve size '{size}' not understood")
        key = (vt, str(rating).upper().replace(" ", ""), s)
        if key in seen and not mine and not seen[key]:
            raise ValueError(f"library: {vt} valve {rating} {size} is there twice")
        seen[key] = mine
        table.setdefault(vt, {}).setdefault(key[1], {})[s] = {
            **{q: round(d[q] * f, 3) for q in VALVE_KEYS if q in d}, **({"pieces": d["pieces"]} if d.get("pieces") else {})}
    return table


def listing(path):
    """What the library holds, as Markdown."""
    d = read(path)
    out = [f"# {os.path.basename(path)}", ""]
    if d.get("valves"):
        out += ["| Valve | Class | Size | H | W | R (lever) | L | Units | Source | Permission |", "|" + "---|" * 10]
        for v in sorted(d["valves"], key=lambda v: (v["type"], str(v["rating"]), str(v["size"]))):
            out.append("| " + " | ".join(str(x) for x in (
                v["type"], v["rating"], v["size"], *(v.get(q, "") for q in ("H", "W", "R", "L")), v.get("units", "mm"),
                v["source"], v.get("permission", "open"))) + " |")
        out.append("")
    if d.get("equipment"):
        out += ["| Equipment | Kind | CAD model | Inside known | Source | Permission | Note |", "|" + "---|" * 7]
        for tag, e in sorted(d["equipment"].items(), key=lambda t: (t[1]["kind"], t[0])):
            out.append(f"| {tag} | {e['kind']} | {'yes' if e['data'].get('cad') else 'no'} | {'yes' if e['data'].get('internals') else 'no'} | {e['source']} | "
                       f"{e.get('permission', 'open')} | {' '.join(str(e.get('note') or '').split())} |")
        out.append("")
    return "\n".join(out)


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if len(a) != 1 or a[0].startswith("-"):
        print("usage: python3 -m pid23d.library library.yaml", file=sys.stderr)
        return 2
    try:
        print(listing(a[0]))
    except (OSError, ValueError, AttributeError, TypeError) as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
