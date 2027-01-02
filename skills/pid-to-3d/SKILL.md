---
name: pid-to-3d
description: Build the 3D piping model of a process unit from its detailed P&ID and its plot plan - every line routed nozzle to nozzle with the valves, check valves, control and shut-down valves, reducers, strainers, drains, vents and instrument connections the P&ID shows, in P&ID order, at ASME B36.10 / B16.9 / B16.5 / B16.10 dimensions; piping layout checks (clashes, valve access height, 5 D before pump suction, swing-check orientation, relief lines free-draining, headroom, support spans); one PCF per line for isometrics; STEP AP214 solid model; material take-off; interactive 3D view. Use when the user asks for 3D piping, pipe routing, a piping model, PCF files, isometric input, piping MTO or a piping layout check from a P&ID and a layout. Needs the P&ID as a pid-generator *_model.json (or a P&ID PDF read with its reader, page_NN.json) and the layout as a pid-to-layout *_routing_input.json. Not for drawing P&IDs (pid-generator) or placing equipment (pid-to-layout); not a stress analysis.
---

# P&ID to 3D piping

The code is the `pid23d` package in `scripts/`. Run it with the skill folder's `scripts` on the
Python path (`<skill>` = this skill's base directory):

```bash
PYTHONPATH=<skill>/scripts python3 -m pid23d --pid unit_model.json \
    --layout unit_routing_input.json [--config piping.yaml] -o out
```

**3D model and isometrics with one command**: add `--iso` (and `--iso-config iso.yaml` for the title
block). It then runs the separate tool of the pcf-to-iso skill on the PCF files and writes the
drawings to `out/<name>_iso`. It finds that tool when it is installed or lies next to this skill,
plugin or repository; otherwise give its folder with `--iso-tool <pcf-to-iso folder>`.

Needs Python 3.10+, numpy, PyYAML (only for a YAML config).

## Where the inputs come from

1. **P&ID** (master for *what* is in each line): the `*_model.json` written by the pid-generator
   skill. Use a **detailed** P&ID: a conceptual one has no block valves, strainers, drains or
   vents, so the 3D model would not have them either. If the user has only a PDF P&ID, read it
   with pid-generator's reader first, or draw it with pid-generator.
2. **Layout** (master for *where*): `*_routing_input.json` from the pid-to-layout skill. Its
   nozzle ids should match the P&ID nozzle labels (N1, N2 ...); pump nozzles `S` / `D` are
   matched to the P&ID suction / discharge automatically. Every P&ID nozzle with a line must
   exist in the layout: if the check report says "P&ID nozzle not found in the layout", add the
   nozzle to the layout YAML and run pid-to-layout again, or map it in the config.
   **No plot plan yet**: `python3 -m pid23d.draft unit_model.json -o unit.yaml` writes a first layout input for
   pid-to-layout (pumps along a road, vessels behind them, a rack to the north; nozzles where the P&ID draws them).
   Show the user the assumptions listed at its top.
3. **Config** (optional, `references/inputs.md`): battery-limit points of off-page connectors
   (`tie_ins`), nozzle id mapping (`nozzle_map`), default piping class, and real dimensions typed
   in from vendor drawings: pumps (`vendor_pumps`), exchangers, drums and columns
   (`vendor_equipment`), control valves (`vendor_valves`). Ask for these drawings: without them the
   nozzle positions and actuator sizes are assumed. With the inside of an exchanger or a column typed in (`internals`)
   the page's X-ray button shows the real inside; without it the page shows a usual bundle, usual trays or a usual pump rotor
   labelled illustrative: say so. Dimensions used in more than one project go in an equipment library (`library`), one entry
   with its source per piece: when the user brings a new drawing or CAD file, measure it, add the entry, name what is missing.
   A STEP file of the equipment can also stand in the model as it is (`python3 -m pid23d.cad`, key `cad`): offer it.

## Workflow

1. Check both inputs exist; ask for the missing one (or offer to make it with the other skill).
2. Run. Exit code 0 = no rule errors, 1 = errors in the check report, 2 = bad input.
3. Read `<name>_3d_check.md`. Fix every ERROR by changing the input, never by deleting a rule:
   * clash / no route: move a tie-in, a nozzle orientation or an item in the layout;
   * swing check in downward flow: tell the user (P&ID change or valve type);
   * relief line pocket: move the KO drum inlet / tie-in so the line falls to the drum.
   Explain each WARN that stays (valve above 2.0 m where no platform fits: extension stem or chain operator; rack span: an
   intermediate support). Look at the 3D page (render or open it) before delivering.
4. Deliver:
   * `<name>_3d.step`: STEP AP214 solid model (exact cylinders, cones, tori; one coloured part
     per line and per equipment item, mm) for FreeCAD, SolidWorks, Inventor, Navisworks; the tool
     checks it (watertight solids, geometry on surfaces) and prints "valid";
   * `<name>_3d_piping.html`: interactive 3D (publish as an artifact page if the session can;
     it loads three.js from cdn.jsdelivr.net): lines coloured by service, drilled and bolted flanges, a
     body and operator per valve type, a button for the insulation, one that takes the removable platforms away, the valves listed by type, strainers, olets, supports; click for data; isolate a line; measure;
   * `<name>_pcf/*.pcf`: one ISOGEN PCF per line (mm, plant coordinates) for isometric software;
   * `<name>_mto.csv` (per line) and `<name>_mto_total.csv`;
   * `<name>_3d_check.md`: findings with their rule, passed checks, line list, MTO;
   * `<name>_bom_check.md` (with `--iso`): the isometrics' bills of materials against the take-off, by line, type, size, class and tag;
   * `<name>_3d_model.json`: every component with coordinates (for other tools).
   In the reply: lines and components count, errors / warnings and what they mean, assumptions
   (piping class -> rating, insulation thickness, tie-ins), and that this is a preliminary model.

## What the tool does with each P&ID item

* Items are packed from the equipment nozzle outwards in P&ID order, on straight runs only
  (never on an elbow or tee), flanged items bolted directly to each other where possible.
* Pump suction: the straight leg leaving the nozzle is long enough for the valve, strainer,
  eccentric reducer (flat on top) plus 5 D (ANSI/HI 9.6.6).
* A branch joins its header with a tee (olet when the branch is at most half the run size) at a
  free point: never in another item's zone, never at a bend; an implied reducer is added where
  the P&ID changes size at a branch.
* Control-valve station (P&ID `cv_station`): the whole station (tees, block valves, drains,
  reducers, control valve) goes on one straight run, with the bypass loop and its globe valve
  beside a horizontal run (same elevation, operable from grade) or to the side of a vertical one.
* Drains and instrument connections: 3/4" olet, nipple, valve and cap; drains point down,
  instruments up (sideways on vertical pipe).
* Off-page connectors: battery limit at the rack end (process lower tier, utilities and flare
  upper tier) unless the config places them; underground drains drop to below grade.
* Pump casing vents / drains without a layout nozzle are left to the pump vendor (noted).

## Limits

Preliminary piping for layout review, quantities and isometric input. Orthogonal routing on a
0.5 m grid (only a nozzle between the axes leaves at its own angle) (A*, rack preferred); long-radius 90 degree elbows only; no slopes in the geometry
(flare lines are checked for pockets and noted to slope 1:500); no stress analysis, no thermal
expansion loops, no PSV inlet / outlet hydraulics (a PSV has assumed dimensions unless the config has `relief_valves`); pressure class from the piping class letter (A 150, B 300, C 600 ...)
and insulation from the insulation code unless the project specification is given; heights of the valves are assumed unless the config has `valve_sizes`. Nothing it
makes is issued for construction: piping stress analysis, the piping designer and the project
piping specification govern. Standards and rule values: `references/standards-and-rules.md`.
