"""pid23d: detailed P&ID + plot plan -> 3D piping model, PCF per line, MTO and checks.

    pid23d --pid unit_model.json --layout unit_routing_input.json -o out/ [--config piping.yaml]
    pid23d ... --iso            # and then the isometric drawings, with the separate tool pcf-to-iso

Exit code 0: no errors; 1: rule errors in the check report; 2: bad input (with --iso also: the
isometrics could not be made).
"""
import argparse
import glob
import importlib.util
import json
import os
import subprocess
import sys

from . import __version__, bomcheck, library
from .build import Model3D
from .export import model_json, write_json, write_mto, write_pcf, write_report
from .html import write_html
from .reading import convert
from .step import model_to_step
from .stepcheck import Check


def load_config(path):
    if not path:
        return {}
    with open(path) as f:
        if path.endswith((".yaml", ".yml")):
            import yaml
            return yaml.safe_load(f) or {}
        return json.load(f)


def find_pcf2iso(given=None):
    """Folder that holds the pcf2iso package ('' when it is installed), None when it is not there:
    the folder given, an installed package, or pcf-to-iso next to this repository, skill or plugin."""
    inside = ("", "scripts", os.path.join("skills", "pcf-to-iso", "scripts"))
    if given:
        places = [given]
    else:
        if importlib.util.find_spec("pcf2iso"):
            return ""
        places, up = [], os.path.dirname(os.path.abspath(__file__))
        for _ in range(6):
            up = os.path.dirname(up)
            places.append(os.path.join(up, "pcf-to-iso"))
    for p in places:
        for i in inside:
            if os.path.isfile(os.path.join(p, i, "pcf2iso", "__main__.py")):
                return os.path.abspath(os.path.join(p, i))
    return None


def run_pcf2iso(where, pcf, out, config=None, valves=None):
    env = dict(os.environ)
    if where:
        env["PYTHONPATH"] = os.pathsep.join([where] + [p for p in [env.get("PYTHONPATH")] if p])
    cmd = [sys.executable, "-m", "pcf2iso", pcf, "-o", out] + (["--config", config] if config else [])
    cmd += ["--valve-sizes", valves] if valves else []
    sys.stdout.flush()
    return subprocess.run(cmd, env=env).returncode


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pid23d", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", required=True, help="P&ID model (*_model.json of the P&ID generator), or the reading of a "
                    "PDF P&ID (sheets/page_NN.json of its reader)")
    ap.add_argument("--layout", required=True, help="layout output *_routing_input.json (pid-to-layout)")
    ap.add_argument("--config", help="optional YAML/JSON: tie_ins, nozzle_map, default_class")
    ap.add_argument("-o", "--out", default="out", help="output folder")
    ap.add_argument("--name", help="output file name stem (default: from the layout file)")
    ap.add_argument("--iso", action="store_true", help="then make the isometrics from the PCF files with pcf-to-iso "
                    "(a separate tool) in <out>/<name>_iso")
    ap.add_argument("--iso-config", help="config of pcf-to-iso (title block, line data)")
    ap.add_argument("--iso-tool", help="folder of pcf-to-iso, when it is not installed or next to this tool")
    ap.add_argument("--version", action="version", version=f"pid23d {__version__}")
    a = ap.parse_args(argv)
    a.iso = a.iso or bool(a.iso_config or a.iso_tool)
    iso_tool = find_pcf2iso(a.iso_tool) if a.iso else None
    if a.iso and iso_tool is None:
        print("input error: --iso needs the tool pcf-to-iso, which was not found: install it, or give its folder "
              "with --iso-tool", file=sys.stderr)
        return 2
    try:
        with open(a.pid) as f:
            pid = json.load(f)
        with open(a.layout) as f:
            ri = json.load(f)
        cfg = library.resolve(load_config(a.config), os.path.dirname(os.path.abspath(a.config or ".")))
    except (OSError, ValueError) as e:
        print(f"input error: {e}", file=sys.stderr)
        return 2
    if "items" in pid and "lines" in pid:          # the reading of an existing drawing
        try:
            pid = convert(pid)
        except (ValueError, KeyError) as e:
            print(f"input error: {type(e).__name__}: {e}", file=sys.stderr)
            return 2
    if "nodes" not in pid or "edges" not in pid:
        print("input error: --pid is not a P&ID model (no nodes / edges)", file=sys.stderr)
        return 2
    if "nozzles" not in ri or "equipment" not in ri:
        print("input error: --layout is not a routing input (no equipment / nozzles)", file=sys.stderr)
        return 2
    name = a.name or os.path.basename(a.layout).replace("_routing_input.json", "").replace(".json", "")
    os.makedirs(a.out, exist_ok=True)
    m = Model3D(pid, ri, cfg).build()
    pcfs = write_pcf(m, a.out, name)
    _, _, rows, tot = write_mto(m, a.out, name)
    rep = write_report(m, a.out, name, tot)
    js = write_json(m, a.out, name)
    mj = model_json(m)
    page = write_html(mj, os.path.join(a.out, f"{name}_3d_piping.html"))
    step = model_to_step(mj, os.path.join(a.out, f"{name}_3d.step"),
                         (ri.get("project", {}).get("title") or name).replace(" - equipment layout", ""))
    sc = Check(step)
    bad = sc.run()
    print(f"STEP: {step} ({sc.n_solids} solids, {'valid' if not bad else str(len(bad)) + ' problem(s)'})")
    err = sum(1 for i in m.issues if i["level"] == "ERROR")
    warn = sum(1 for i in m.issues if i["level"] == "WARN")
    print(f"{len(m.line_tags())} lines, {len(m.components)} components, {len(pcfs)} PCF files")
    print(f"check: {err} error(s), {warn} warning(s) -> {rep}")
    print(f"3D page: {page}")
    if a.iso:
        out = os.path.join(a.out, f"{name}_iso")
        old = set(glob.glob(os.path.join(a.out, f"{name}_pcf", "*.pcf"))) - set(pcfs)
        if old:
            print(f"warning: {len(old)} PCF file(s) of an earlier run also get an isometric, delete them if the line is "
                  "gone: " + ", ".join(sorted(map(os.path.basename, old))), file=sys.stderr)
        print(f"isometrics: pcf-to-iso -> {out}")
        valves = a.config if cfg.get("valve_sizes") else None
        if valves and cfg.get("library"):           # with the valves of the library
            valves = os.path.join(a.out, f"{name}_valve_sizes.json")
            with open(valves, "w") as f:
                json.dump({"valve_sizes": cfg["valve_sizes"]}, f, indent=1)
        if run_pcf2iso(iso_tool, os.path.join(a.out, f"{name}_pcf"), out, a.iso_config, valves):
            print("pcf-to-iso failed: the 3D model is complete, the isometrics are not", file=sys.stderr)
            return 2
        bom = os.path.join(out, "bom.csv")
        if os.path.exists(bom):
            rows = bomcheck.compare(bom, os.path.join(a.out, f"{name}_mto_total.csv"))
            off = bomcheck.differences(rows)
            path = os.path.join(a.out, f"{name}_bom_check.md")
            bomcheck.write(path, rows, off)
            print(f"isometric bills of materials against the take-off: {len(rows)} items, "
                  + (f"{len(off)} DO NOT ADD UP" if off else "all add up") + f" -> {path}")
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())
