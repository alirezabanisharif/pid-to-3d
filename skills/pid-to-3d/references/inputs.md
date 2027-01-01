# Inputs

## 1. P&ID model (`--pid`)

The `*_model.json` written by the pid-generator skill (`d.save(...)`). What is read:

* `nodes`: nozzles (`owner`, `label`, `nkind`, `size`), valves (`vtype`, `vpos`, `role`),
  check valves, control (`cv`) and on-off valves, reducers (`sizes` in flow order, `ecc`),
  strainers, instrument taps (`inst`), tees and drain branches, off-page connectors;
* `edges`: the pipe connections in run order (flow direction) with the line tag on the first
  edge of each run; signal edges and impulse lines to instruments are ignored;
* control-valve stations are recognised from the bypass valve (`role: bypass`).

Line tags are read as `size-commodity-sequence-class[-insulation]`, e.g. `6"-FLL-00911-A12NR-E`.

## 2. Layout (`--layout`)

`*_routing_input.json` from pid-to-layout (see its `references/data-contract.md`): equipment
footprints and heights, racks with tiers and bays, roads, and every nozzle with its face
coordinates and outward direction.

**Nozzle matching** (P&ID -> layout), first match wins:

1. `nozzle_map` in the config;
2. same equipment tag and the P&ID nozzle label equals the layout nozzle id;
3. pump suction / discharge -> layout id `S` / `D` (or `SUC` / `DIS`);
4. the P&ID nozzle kind appears in the layout nozzle's service text.

## 3. Config (`--config`, optional, YAML or JSON)

```yaml
tie_ins:                       # battery-limit points of P&ID off-page connectors (by connector text)
  FLARE HEADER: {at: [0.3, 22.0, 8.0], dir: [1, 0, 0]}   # E, N, EL of the pipe end; dir into the unit
  HCD: {underground: true}                               # drops below grade
nozzle_map:                    # "<equipment>.<P&ID label or kind>": <layout nozzle id>
  P-101A.suction: S
default_class: A1              # class for untagged lines (default: the most common class)
```

Without `tie_ins`, off-page connectors go to the rack ends (process: lower tier; utilities and
flare: upper tier; incoming at the west / south end, outgoing at the east / north end), or to
the nearest plot edge when there is no rack. Drain connectors marked as utility (HCD, CD, OD,
AD, OWS, SEWER, DRAIN) go underground.

## Outputs

| File | Content |
|---|---|
| `<name>_3d_piping.html` | interactive 3D review (three.js from cdn.jsdelivr.net) |
| `<name>_pcf/<line>.pcf` | ISOGEN Piping Component File per line, mm, plant coordinates; PIPE, ELBOW, TEE, OLET, FLANGE, GASKET, VALVE (SKEY VTFL gate, VGFL globe, VBFL ball, CKFL check, CVFL control), FILTER, REDUCER-CONCENTRIC / -ECCENTRIC (FLAT-DIRECTION), CAP, FLANGE-BLIND, SUPPORT, END-CONNECTION-EQUIPMENT / -PIPELINE |
| `<name>_mto.csv`, `<name>_mto_total.csv` | material take-off per line and in total |
| `<name>_3d_check.md` | findings (with rule), passed checks, line list, MTO |
| `<name>_3d_model.json` | every component with end points, centre / branch points, size, class, line |

## A P&ID that was not drawn by pid-generator (PDF, scan)

Read the drawing with the reader of the pid-generator skill (`reader/READING.md`): it gives one
`sheets/page_NN.json` per sheet, with every item and the lines from / to / via in drawing order.
`--pid` takes that file as it is. For the 3D model, add to the reading what the drawing shows:

| Where | Field | Meaning |
|---|---|---|
| `sheet` | `line_format` | regular expression of the project's line numbers with the named groups `seq`, `size` and, if present, `area`, `fluid`, `cls` |
| `sheet` | `classes` | `{"HF01": {"rating": "PN10", "schedule": "XS"}}`: pressure class of each piping class (150 ... 2500 or PN6 ... PN100; otherwise the first letter decides), optionally the pipe schedule or `wall` in mm. Can also stand in the config |
| line | `size`, `insulation` | size of an unnumbered branch ("DN25"), insulation code |
| line | `from_nozzle`, `to_nozzle` | nozzle labels at the equipment |
| reducer | `data.sizes` | "DN80xDN50", in flow direction |
| spec break (`kind: spec_break`) | `data.number` or `data.class` | number, or only the class, of the line after the break; `data.insulation` if it changes too |
| equipment | `data.D`, `data.H`, `data.L` | size in mm from the equipment table |

`python3 -m pid23d.reading page_01.json -o unit_model.json --layout-draft unit.yaml` also writes a
first equipment file for pid-to-layout. The P&ID has no positions, nozzle elevations or pump
dimensions: every value the draft assumes is listed, replace it with vendor and layout data.
Inline items of the P&ID that do not reach the 3D model are reported as errors.

## Pumps from the vendor's drawing (config `vendor_pumps`)

The general-arrangement drawing of a horizontal end-suction pump (API 610 OH1 / OH2) gives what the
piping needs: type its dimensions, in mm, into the config. All keys are listed at the top of
`scripts/pid23d/vendor.py`.

```yaml
vendor_pumps:
  P-101:
    maker: Acme
    model: X 50-40-200
    drawing: GA-1 rev A
    baseplate: {L: 1500, W: 600, H: 150, end_to_discharge: 300}
    shaft_el: 400
    suction: {size: '2"', rating: CL300, x: 120}
    discharge: {size: '1 1/2"', rating: CL300, h: 200}
    shaft_end: 500
    dbse: 140
    motor: {L: 450}
```

* The discharge nozzle stays where the layout put it; the other dimensions come from the drawing.
* The flange on each nozzle takes the nozzle's class, also when the line has another one.
* Where the line is larger than the nozzle, a reducer is added at the nozzle (eccentric, flat on
  top, at the suction) with a warning: the P&ID has to show it too. The centreline offset of the
  eccentric reducer is not modelled.
* Casing and motor diameters are usually not dimensioned: they are drawn only, not used for piping.
* A smaller clearance or an overlap with other equipment is reported; the layout is not redone.
* A belt-driven pump has `pulley: {D: 120, W: 90}` instead of `dbse` and `motor`.
* With the sectional drawing the X-ray view shows the real rotor. Give the wall of the casing and `internals`; `x` is from
  the discharge centreline, positive towards the suction:

```yaml
    casing: {D: 340, W: 120, thk: 9}
    internals:
      source: section S-1
      impeller: {D: 220, x: [-16, 14], eye: 90, vanes: 5, closed: true}      # closed: with a front shroud
      shaft: [[-480, -100, 30], [-100, 22, 24]]                              # [from, to, diameter]
      seal: {x: [-95, -55], D: 50}
      bearings: [{x: [-230, -212], D: 70}, {x: [-430, -412], D: 70}]
```

  The volute grows from the size of the casing, or of the impeller, to the discharge. Without `internals` an end-suction
  pump gets a usual rotor, labelled ILLUSTRATIVE, in the page only; a dosing, screw, vertical or other pump gets none.
* The outside of the pump (volute, bearing housing, coupling guard, finned motor, frame of the baseplate) is a usual one
  in the given dimensions. With a CAD model from the maker, the real one takes its place: see the next section.

## The maker's CAD model in place of the drawn shape (key `cad`)

A STEP file of the pump, exchanger or vessel can stand in the 3D page and in the STEP output as it is. Turn it into the
frame of the entry once (this needs OpenCascade, `pip install cadquery-ocp`; using the result does not):

```bash
python3 -m pid23d.cad list pump.step                        # names and boxes of its parts, in mm
python3 -m pid23d.cad take pump.step -o pump.body.json --datum 0,0,-70 --x 0,0,1 --up 0,1,0 --inner "impeller|shaft"
```

```yaml
vendor_pumps:                    # or vendor_equipment, or data: of a library entry
  P-101:
    cad: pump.body.json          # path from this file
    shaft_el: 160                # shaft above the feet, or above the underside of the baseplate when one is given
    suction: {size: '3"', rating: PN16, x: 100}
    discharge: {size: '2"', rating: PN16, h: 180}
```

* `--datum` is the point the dimensions are measured from, in mm of the STEP file: for a pump the shaft at the discharge
  centreline; for a horizontal vessel the axis at `x` = 0; for a vertical one the centre at the datum. `--x` points to the
  suction (or along the axis), `--up` upwards.
* The nozzles still come from the dimensions, so these must be the ones of the model. Open the page and see that the pipe
  flanges meet the flanges of the model.
* `baseplate`, `shaft_end`, `dbse`, `motor` and `casing` of a pump can be left out. A `baseplate` is drawn under the model.
* The page gets a mesh of about 40 000 triangles (`--triangles`; the largest deviation is printed). The STEP output gets the
  exact solids. `--skip` leaves out parts, `--rods` turns threaded studs into plain bars: both make the file smaller.
* The parts named by `--inner` are what the X-ray view shows. A model in one piece has no inside to show.
* `pid23d.stepcheck` can report small gaps that are in the supplied model itself.
* A maker's model is the maker's: keep the STEP file and the `.body.json` out of a public repository.

## Exchangers, drums and columns from the vendor's drawing (config `vendor_equipment`)

All keys, for horizontal and vertical equipment, are at the top of `scripts/pid23d/equipment.py`.

```yaml
vendor_equipment:
  E-101:
    shape: horizontal            # or vertical: column or drum on a skirt
    units: mm                    # or in
    axis_el: 900                 # centreline above the underside of the saddles
    body: [{x: [0, 4000], od: 600}, {x: [-60, 0], od: 760}]
    heads: [{x: 4000, od: 600, depth: 150}]
    saddles: [{x: 900, L: 200, W: 520}, {x: 3100, L: 200, W: 520}]
    nozzles:
      S1: {size: '6"', rating: CL300, x: 3700, angle: 0, reach: 500, service: steam in}
      T1: {size: '4"', rating: CL150, x: 250, angle: 180, reach: 480}
    nozzle_ids: {N1: S1}         # P&ID / layout id: id on the drawing, where they differ
```

* The layout gives the position and the direction, the drawing gives everything else. Every nozzle of the layout must be
  on the drawing, or mapped in `nozzle_ids`.
* A vertical vessel stands on a `skirt` or on `legs: {n: 4, w: 130, radius: 640, angle: 45, top: 130}` (square legs, `top`
  from the datum). A flange that is not to the standard, or above its sizes, has `flange: {od, thk}` on the nozzle.
* Reducers at smaller nozzles, nozzle classes and the clearance report work as for pumps.

### What is inside (X-ray and cutaway in the 3D page)

Give the walls (`thk` on `body` and `heads`, `id` and `bolts` on a flange) and `internals`: tube sheets, tubes, rods,
baffles, partition plates, and the trays of a column. All keys are at the top of `scripts/pid23d/internals.py`.

```yaml
    body: [{x: [2, 98], od: 20, thk: 0.5}, {x: [-1.5, 0], od: 25, id: 19, bolts: {n: 12, d: 0.8, bc: 23}}]
    internals:
      source: drawing 1, sheet 2                       # shown in the page
      tubesheets: [{x: [0, 2], od: 25}, {x: [98, 100], od: 25}]
      tubes: {od: 1, thk: 0.1, count: 9, x: [0, 100], rows: [[-4, [-3, 0, 3]], [0, [-3, 0, 3]], [5, [-3, 0, 3]]]}
      baffles: [{x: [30, 30.25], od: 18.8, right: [-9.4, 5.2]}]     # cut edges, to the right and up from the axis
```

* `count` is the number in the drawing's parts list: another number of tubes in `rows` stops the run.
* These parts are solids in the STEP file too. They are not in the piping take-off.
* An exchanger without a drawing gets an ILLUSTRATIVE bundle (label and own colour in the page). It is never in the STEP
  file, the take-off or the checks. A column gets ILLUSTRATIVE trays in the same way: as many and of the type that the P&ID
  gives (`TRAYS: 30 valve trays` in its equipment data), else an assumed number; nothing for a packed column. Equipment with a drawing but without `internals` gets no X-ray view, except pumps.

## Control valves from the vendor's data (config `vendor_valves`), mm

```yaml
vendor_valves:
  FV-101: {face_to_face: 300, below: 100, to_actuator: 200, actuator: {H: 550, D: 330}, rating: CL300}
```

`below` and `to_actuator` are from the pipe's centreline to the lowest point of the body and to the match line of the
actuator; `H` is from that line to the top of the actuator, `D` the diameter of its casing.

## Heights and handwheels of the valves (config `valve_sizes`)

```yaml
valve_sizes:
  units: mm                 # or in
  gate:
    CL150: {4: {H: 600, W: 250}, 6: {H: 800, W: 350}}
  check:
    CL150: {4: {H: 200}}
```

From the valve catalogue, per type (`gate`, `globe`, `check`, `ball`, `plug`, `butterfly`, `control`, `psv`), class
(`CL150`, `PN16`) and size (`4`, `"1 1/2\""`, `DN100`). `H` is from the pipe's centreline to the highest point, for a gate
valve the stem when open; `W` is the diameter of the handwheel, for a control valve that of the diaphragm casing. A ball,
plug or butterfly valve with a lever has `R`, from the stem to the end of the lever, instead of `W`; `pieces: 3` draws a
ball valve with a bolted three-piece body.
The class `CL800` is for the socket-weld and threaded valves of vents and drains (API 602); there `L`, the length of
the valve, can be given too. They
are used for the 3D page, the STEP file and the checks of handwheels. Without them the heights are assumed. The face to
face length is always that of the standard.

## Valve positions, platforms and spools (config `valves_low`, `valves_at_nozzle`, `platforms`, `spools`)

```yaml
valves_low: false               # leave every valve where the P&ID order puts it, next to the nozzle
valves_at_nozzle: ['4"-P-100-A1-N', HV-101]   # these stay at the nozzle: line numbers or valve tags
platforms: false                # no platforms; the handwheels out of reach are then findings in the report
platforms: {normal_only: true}  # none for valves that are seldom used: locked, car-sealed, vents, drains
spools: {"12": 0.3}             # 0.3 m of pipe between the nozzle of P&ID node 12 and its valve
```

Without these keys a valve out of reach comes down along its line where the line comes down; the report lists each one. Every other valve worked by hand whose handwheel is above 2.0 m gets a removable platform, see
[standards-and-rules.md](standards-and-rules.md#access-to-valves). Their parts are in `platforms` of the model JSON, in the STEP
file as one part per platform and material, and in the take-off under the category Platform. The tool adds a spool by itself when a
valve on a nozzle would run into the equipment.

## Your own equipment library (config `library`)

Dimensions measured once, from a drawing, a catalogue or a CAD file, for every project; with `cad` also the model itself. The file grows by one entry for each
new piece of equipment, and every entry says where it comes from.

```yaml
# library.yaml
valves:                          # used by type, class and size, without being named
  - {type: ball, rating: CL150, size: 4, units: mm, H: 180, R: 400, pieces: 3, source: catalogue 12}
equipment:
  pump-100x80:
    kind: pump
    source: drawing GA-1 rev A   # required
    permission: open             # hold: refused until it is cleared
    note: casing wall not on the drawing
    data: {...}                  # as under vendor_pumps, vendor_equipment, vendor_valves or relief_valves
```

```yaml
# config of the project
library: ../equipment/library.yaml
vendor_pumps:
  P-101: {from: pump-100x80, shaft_el: 500}      # what stands here wins over the library
```

`python3 -m pid23d.library library.yaml` lists what it holds. `valve_sizes` of the project wins over the library's valves.
Keep the library out of a public repository when the drawings are not yours to publish.

## Relief valves (config `relief_valves`)

```yaml
relief_valves:
  PSV-101: {units: in, inlet: {size: '3"', rating: CL300, face: 6}, outlet: {size: '4"', rating: CL150, face: 7}, H: 28}
```

`face` is from the centre of the valve to the face of the flange (API 526 for the size and orifice, or the vendor), `H`
(optional) from the centre to the top. A relief valve that stands upright on its nozzle becomes
the angle body with these dimensions; blowing to the open it gets a short pipe of the outlet size, otherwise its line
starts at the outlet flange. Without this entry the dimensions are assumed. Elsewhere it is a straight body.

## Bypass in a reading

A line that starts and ends on the same line and holds exactly one valve is the bypass of a control-valve station:
`{"id": "L8", "size": "DN80", "from": {"line": "L7", "after": "HV1"}, "to": {"line": "L7", "after": "HV2"}, "via": ["BV1"]}`.

## Spec break in a reading

The limit between two piping classes is an item in the line's `via`, at the place where the P&ID draws it:
`{"id": "SB1", "type": "fitting", "kind": "spec_break", "data": {"number": "1002-B1A-4\""}}`.
The item itself has no length. The pipe, fittings and unnumbered branches after it get the new line number, their own
PCF file and isometric, and the dimensions of the new class; a valve at the break has the class of its own side, so put
the break after a valve that belongs to the higher class. A bypass whose tees lie on the two sides has the higher class
up to and including its valve. Without `number` or `class` the whole line keeps one class, and the log says so.
