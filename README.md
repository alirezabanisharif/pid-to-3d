# P&ID to 3D piping

**Open-source 3D piping model from the detailed P&ID and the plot plan.** Every line is routed
nozzle to nozzle with the valves, check valves, control and shut-down valves, reducers,
strainers, drains, vents and instrument connections the P&ID shows, in P&ID order, at ASME
dimensions. The model is checked against piping layout rules and written out as one PCF per line
(the input of isometric software), a material take-off and an interactive 3D page.

**Watch the video:** [From P&ID to 3D piping model on YouTube](https://youtu.be/i0kDU5b-IQk)

[![Video: from P&ID to 3D piping model](docs/video.jpg)](https://youtu.be/i0kDU5b-IQk)

It is the third step of an open chain of Claude plugins:

| step | plugin | input | output |
|---|---|---|---|
| 1 | [claude-pid-generator](https://github.com/alirezabanisharif/claude-pid-generator) | a prompt or a PFD | P&ID (SVG, PDF, Visio) + `*_model.json` |
| 2 | [pid-to-layout](https://github.com/alirezabanisharif/pid-to-layout) | the equipment and line list | plot plan, DXF, 3D equipment view + `*_routing_input.json` |
| **3** | **pid-to-3d** (this repo) | the P&ID model + the layout | **3D piping, STEP, PCF per line, MTO, checks** |
| 4 | [pcf-to-iso](https://github.com/alirezabanisharif/pcf-to-iso) | the PCF files | isometrics, BOM, cut list, welds, spools |

![One unit through the chain: P&ID, plot plan, 3D piping, isometric](docs/chain.png)

*The same unit in all four steps: the P&ID, the plot plan, the 3D piping and the isometric of one of its lines.*

All pictures on this page are output of these tools, made from their own example data.

## How it works

```mermaid
flowchart LR
  A["P&ID model<br/>what is in each line, in order"] --> R
  B["Layout<br/>where the nozzles are"] --> R
  C["Config, optional<br/>vendor dimensions, tie-ins"] --> R
  R["Route each line<br/>nozzle to nozzle"] --> F["Place the parts<br/>at standard dimensions"]
  F --> K["Check against<br/>piping rules"]
  K --> O1["3D page"]
  K --> O2["STEP model"]
  K --> O3["Material take-off"]
  K --> O4["One PCF per line"]
  O4 --> I["pcf-to-iso<br/>isometrics"]
```

The P&ID says *what* is in a line and in which order. The layout says *where* the equipment is. The tool finds the
pipe route between them, places every part at its standard length, and checks the result.

## What you get, in pictures

### The whole unit

![Flare KO drum unit: 3D piping from the detailed P&ID](docs/3d-overview.png)

*A flare knock-out drum with two flare pumps: 11 lines, 164 components, 0 errors in the check report, and two removable platforms. The 26" and
30" flare lines fall continuously to the drum (no pockets) and the long lines run on the pipe rack.*

### Valves within reach

![A removable platform at the end of the drum: one floor serves the 26" valve on top and the 2" steam valve](docs/3d-platform.png)

*A handwheel above 2.0 m gets a platform with guard rails, toe plates, a ladder and a self-closing gate. The tool turns the
stems so that one platform serves as many valves as possible: here the 26" gate valve on top of the drum and the 2" steam valve
beside it. No handwheel or valve body may enter a vessel, its own one included.*

![The same view without the platform](docs/3d-platform-removed.png)

*The platform is removable: every joint is bolted, and nothing is welded to this drum or its pipes. Here it is taken away with
the button **Platforms**. It is in the STEP file and in the material take-off too; `platforms: false` leaves it out.*

On a column the platforms hang on the shell, as segments of a ring:

![The top of a column: a ring segment on brackets, and the next landing in front of the manway](docs/3d-column-platform.png)

*A valve comes down along its line where that line comes down anyway, so that it is worked from grade. Here three valves
have to stay at the top: two block the relief valve, one is the vent. Their platform is carried by the column, on brackets
bolted to clips. The climb is cut into flights with a cage and a landing at most every 6 m; one landing serves the manway.
The pipes beside the column are held by its shell, not by tall posts.*

Heights, reach, rails and ladders follow OSHA 29 CFR 1910 subpart D, EN ISO 14122-4 (cages) and the ABS Guide for Ergonomic Notations. Each value is
listed with its source, and our own assumptions are marked, in
[standards-and-rules.md](skills/pid-to-3d/references/standards-and-rules.md#access-to-valves).

### Pump piping

![Pump suction and discharge piping](docs/3d-pumps.png)

*Each suction has its block valve, temporary strainer and reducer, with at least 5 D of straight pipe before the
pump. Each discharge has its enlarger, pressure gauge, check valve, drain and block valve, in the order of the P&ID.*

![One pump on its baseplate: motor, coupling guard, bearing housing and volute](docs/3d-pump.png)

*A pump without a vendor drawing gets a usual shape at the nozzles of the layout. With the drawing it gets the real
dimensions, and with the maker's STEP file its real body.*

### Flanges, bolts and valves

![Gate valves, a check valve, flanges and stud bolts at the pumps](docs/3d-valves.png)

*Flanges have their holes, stud bolts and nuts. Every type of valve has its own body and operator: here gate valves with
handwheels and a check valve.*

![Shut-down valve with actuator at the drum outlet](docs/3d-drum-outlet.png)

*The outlet of the drum with its shut-down valve and actuator.*

### Control-valve station

![Control valve with block valves, bypass and drain](docs/3d-control-station.png)

*A control valve as the P&ID shows it: block valves on both sides, a drain, and a bypass with its own valve. The steam goes
straight into the exchanger behind it. Pipes stay 100 mm clear of the vessel and its saddles, and the saddles clear of the
nozzles. The report lists what comes nearer, and every loop that is not needed.*

### A unit without a plot plan

![Column unit made from a draft layout](docs/3d-column.png)

*There was no plot plan for this column unit. The tool drafted a layout from the P&ID alone, see
[No plot plan yet](#no-plot-plan-yet). The positions are a proposal, so check them first.*

### X-ray of the equipment

![Two exchangers cut open: one from its drawing, one illustrative](docs/3d-xray.png)

*Left: tubes, baffles and tube sheets typed in from a drawing (here an invented one). Right: no drawing was given, so
the page shows a typical bundle in purple, labelled illustrative. It is there to look at and is never written to the STEP file.*

![A column cut open: thirty trays with downcomers and valves](docs/3d-column-xray.png)

*Columns work the same way. The P&ID of this one says "30 valve trays" and gives no drawing, so the page shows thirty usual
trays, labelled illustrative. The trays leave room at the feed nozzle and the manway.*

![A see-through pump: impeller, shaft, seal and bearings in a hollow casing](docs/3d-pump-xray.png)

*An end-suction pump shows its impeller, shaft, seal and bearings: the real ones when the sectional drawing is typed in, else
a usual rotor in purple. Drums and packed columns have no X-ray yet.*

### An equipment library that grows

Dimensions you measured once go into one file, with their source, and serve every project: valves by type, class and size,
equipment by name (`P-101: {from: pump-100x80}`). An entry can be on hold until its use is cleared.
`python3 -m pid23d.library library.yaml` lists what you have. See `library` in
[inputs.md](skills/pid-to-3d/references/inputs.md).

With a STEP file from the maker, the real body can stand in the page and in the STEP output in place of the drawn shape,
placed by its nozzles: `python3 -m pid23d.cad take pump.step ...` prepares it, `cad: pump.body.json` uses it.

## The 3D page

![The 3D page with its side panel](docs/3d-page.png)

One HTML file that opens in a browser.

| to do this | use |
|---|---|
| see the data of a part | click it |
| see one line alone | pick it in the list at the side |
| look from a fixed side | **Iso**, **Plan**, **North**, **South**, **East**, **West** |
| show the equipment solid, see-through or not at all | **Equipment** |
| take the removable platforms away | **Platforms** |
| see the insulation thickness | **Insulation** |
| look inside exchangers, columns and pumps | **X-ray**: see-through, then cutaway; **Show alone** in the side panel leaves one on the screen |
| get a distance | **Measure**, then click two points |

## What it does

* **P&ID is the master for what is in each line**: branches, sizes, reducers and every inline
  item in flow order are read from the P&ID model; the layout gives where the nozzles are.
* **Standard dimensions**: pipe ASME B36.10M, long-radius elbows, tees and reducers ASME B16.9,
  weld-neck flanges ASME B16.5 (B16.47 A above 24"), valves ASME B16.10, control valves
  ISA-75.08.01. Pressure class from the piping class in the line tag, insulation from its
  insulation code.
* **Piping practice**: items packed from the nozzle on straight runs only, flanged items bolted
  together, branches joined with tees (olets for small branches) away from bends and valves,
  control-valve stations with block valves, drains and a bypass loop with its globe valve,
  drains down and instruments up, long lines on the pipe rack, battery limits at the rack ends,
  underground drains below grade.
* **Checks** (each finding names its rule): clashes between lines (25 mm clear incl. flanges
  and insulation) and with equipment, every valve body and handwheel against every vessel (the one it is bolted to as well), 75 mm free round
  handwheels, handwheels above 2.0 m without a platform, 5 D straight before pump
  suctions (ANSI/HI 9.6.6), swing checks in downward flow, relief lines with pockets (API 521),
  headroom over roads, support spans on the rack (ASME B31.1 Table 121.5), overlapping elbows.
* **STEP file** (AP214): exact solids (cylinders, cones, tori) for every pipe, elbow, flange,
  valve, reducer and support, plus equipment and rack, one coloured part per line, in mm;
  opens in FreeCAD, SolidWorks, Inventor, Navisworks and other CAD tools. Each file is checked
  on output (watertight solids, every edge on its surfaces).
* **Real parts** in both: flanges with their holes, stud bolts and nuts, and a body and operator for every type of valve.
* **Outputs**: interactive 3D page (click any item for its data, isolate a line, measure),
  one ISOGEN PCF per line, MTO per line and in total (pipe, fittings, flanges, gaskets, bolting,
  valves, olets, supports, platforms), check report, model JSON.

## Install

Everything comes straight from this repository; no GitHub account is needed.

**In Claude** (claude.ai or the desktop app): *Customize -> Plugins -> Add -> Add marketplace*, enter
`alirezabanisharif/pid-to-3d`, then add the plugin **pid-to-3d** from it. Or download the
[zip of this repository](https://github.com/alirezabanisharif/pid-to-3d/archive/refs/heads/main.zip) and use
*Add -> Upload plugin*.

**In Claude Code**:

```
/plugin marketplace add alirezabanisharif/pid-to-3d
/plugin install pid-to-3d@pid-to-3d
```

Then ask, for example: *"Make the 3D piping of this unit from the P&ID and the layout."*

**As a Python package**:

```bash
pip install git+https://github.com/alirezabanisharif/pid-to-3d.git
```

To run the example, get its files too:

```bash
git clone https://github.com/alirezabanisharif/pid-to-3d.git
cd pid-to-3d
E=skills/pid-to-3d/examples/flare-ko-drum
pid23d --pid $E/flare-ko-drum-pid_model.json --layout $E/flare_ko_drum_unit_routing_input.json \
       --config $E/flare_piping.yaml -o out
```

Python 3.10+, numpy, PyYAML. Exit code 0 = no rule errors, 1 = errors in the check report,
2 = bad input.

### From the P&ID to the isometrics in one command

```bash
pid23d --pid unit_model.json --layout unit_routing_input.json --config piping.yaml -o out --iso
```

`--iso` runs [pcf-to-iso](https://github.com/alirezabanisharif/pcf-to-iso) on the PCF files of the run and puts the
drawings in `out/<name>_iso`. The two stay separate tools: each also works alone. pcf-to-iso must be installed or
lie next to this repository; otherwise give its folder with `--iso-tool`. `--iso-config` is its config (title block).
Install it the same way:

```bash
pip install git+https://github.com/alirezabanisharif/pcf-to-iso.git
```

### No plot plan yet

```bash
python3 -m pid23d.draft unit_model.json -o unit.yaml
```

This drafts a layout from the P&ID: equipment sizes, positions and nozzles as a first proposal. Run pid-to-layout on
`unit.yaml` as usual, then `pid23d`. A P&ID does not say where equipment stands, so a designer has to check the
positions and the nozzle elevations.

## Is the BOM the same as the material list?

They count the same parts in two ways. The **material take-off** counts the whole unit. The **bill of materials** on
an isometric counts one line. With `--iso`, the tool compares the two line by line: type, size,
pressure class and tag of each part. So it also finds a valve on the wrong line, or a PN 16 check valve that became a PN 10
gate valve. The result is in `<name>_bom_check.md`
([example](skills/pid-to-3d/examples/flare-ko-drum/output/flare_ko_drum_unit_bom_check.md)).

## Inputs

* `--pid`: the P&ID model of the P&ID generator. Use a detailed P&ID: a conceptual one has no
  block valves, strainers, drains or vents, so neither would the 3D model. A P&ID PDF that was
  read with the reader of the P&ID generator (`page_NN.json`) works too, see [inputs](skills/pid-to-3d/references/inputs.md).
* `--layout`: `*_routing_input.json` of pid-to-layout. Give its nozzles the P&ID labels
  (N1, N2 ...); pump nozzles `S` / `D` match the P&ID suction / discharge.
* `--config` (optional): battery-limit points of the off-page connectors, nozzle id mapping,
  default piping class, and the real dimensions of pumps, exchangers, drums, columns and control valves
  from vendor drawings. See [inputs](skills/pid-to-3d/references/inputs.md).

Dimension tables, rule values and their sources:
[standards and rules](skills/pid-to-3d/references/standards-and-rules.md).

## Example output

[`skills/pid-to-3d/examples/flare-ko-drum/output`](skills/pid-to-3d/examples/flare-ko-drum/output):
check report, PCF files, MTO, BOM check, STEP model and the 3D page of the flare KO drum unit (P&ID
`flare-ko-drum-pid.pdf` in the same folder).

## Limits

Preliminary piping for layout review, quantities and isometric input. Orthogonal routing on a
0.5 m grid (A*, rack preferred), long-radius 90 degree elbows only, no slopes in the geometry
(relief lines are checked for pockets), no stress analysis or expansion loops, PSVs with
assumed dimensions unless given (`relief_valves`), heights of the valves assumed unless given from a catalogue (`valve_sizes`). Dimension tables cover ASME Class 150 to 2500 and PN 6 to PN 100. Nothing it makes is issued for
construction: piping stress analysis, the piping designer's review and the project piping
specification govern.

## Licence

MIT. Built by Alireza Banisharif with Claude.
