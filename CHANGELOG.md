# Changelog

## 0.14.0 - 2027-01-02

* **Pipes keep clear of the vessel they serve.** A condensate riser could run 70 mm beside its own exchanger, so that it seemed to
  come out of the shell. Pipe and insulation now stay 100 mm from every vessel and its supports, its own one included.
* **Saddles know the nozzles.** The two supports of a lying vessel were drawn at a fixed place, and a flange under the vessel could
  end up in one. Now they stand clear of the flanges below the vessel, and the router goes round them.
* **No needless loops.** A control-valve station a little below its nozzle made the line climb and come down again. The station now
  takes a height that fits, and a step aside and back is taken out where the straight way is free.
* **Support posts** no longer stand in the flanges or valves of a line below them, or under a handwheel.
* The report has a check for each of these: too near a vessel or saddle, needless loop, post in a pipe, flange, valve or
  equipment.

## 0.13.1 - 2027-01-02

* The check of the isometrics' bills of materials against the take-off now compares line by line, with the type, sizes, pressure
  class and tag of each part, the pipe wall and the bolts. Before, it added up all lines by kind and size, so it missed a valve
  on the wrong line, or a check valve of one class replaced by a gate valve of another. Reported by a user of the tool.
* Small drain and vent valves: globe, plug and check types get their own SKEY in the PCF instead of that of a gate valve, and
  the take-off names their tag.

## 0.13.0 - 2027-01-01

* **Valves come down.** A valve out of reach moves along its own line to where it is worked from grade, in P&ID order, when the line
  comes down there anyway. Drains are led down, and out of the skirt of a column. The report lists each valve that moved, and
  why the others stay up. Keys: `valves_at_nozzle`, `valves_low`.
* **Platforms on a column hang on its shell**: ring segments on brackets bolted to clips, no posts from grade. Ladders in
  flights of at most 6 m with landings (one at the manway where it fits) and cages (EN ISO 14122-4).
* **Pipes beside a column are carried by it**: guides and brackets on the shell instead of posts of 20 m, and lines from the top
  come down beside the shell.
* Models without a vertical vessel do not change, except for the wording of the report.

## 0.12.0 - 2027-01-01

* **Fixed: a valve could stand in the vessel it is bolted to.** The handwheel of the 26" valve in the flare example went into its
  drum. The clash check skipped the equipment of the line itself and looked at centrelines only. Now the drawn body of every
  part, with stem and handwheel, is checked against every piece of equipment.
* Stems turn to where the valve and the hand have room; a valve that fits in no direction gets a spool under it.
* **Removable platforms** for handwheels out of reach: bolted grating, guard rails, toe plates, ladder and gate, one for
  several valves where their stems can be turned to it. In the page (button Platforms), the STEP file, the take-off and the
  report. Values from OSHA 29 CFR 1910 subpart D and the ABS Guide for Ergonomic Notations, each with its source; assumptions
  are marked. Switch: `platforms: false`.
* Fixed: a line could be routed through its own vertical vessel.
* Large gate valves have a flat housing; the round one was too big between the flanges.

* Installs straight from this repository, in Claude, Claude Code or with pip; see the README.
* Fixed: the plugin installed from the marketplace but did not load (conflicting component lists in its two manifests).

## 0.11.0 - 2026-12-29

* **Equipment library** (`library`): valves and equipment measured once, each with its source, for every project. It is a file
  that grows by one entry per piece; entries on hold are refused. `python3 -m pid23d.library` lists it.
* **X-ray of pumps**: hollow casing, impeller with its vanes, shaft, seal and bearings from the sectional drawing
  (`vendor_pumps` ... `internals`), solids in the STEP file; else a usual rotor, labelled illustrative, in the page only.
* **The maker's CAD model** (`cad`): a STEP file of a pump, exchanger or vessel stands in the page and in the STEP output as
  it is, placed by its nozzles. `python3 -m pid23d.cad` prepares it: a light mesh for the page, the exact solids for the STEP
  file, and the parts that the X-ray view shows.
* **Pumps look like pumps**: volute with its flanges, bearing housing with foot, coupling guard, motor with fins, terminal box
  and feet, a baseplate of steel sections; in the page and in the STEP file. Before, a sphere and a cylinder.
* Ball, plug and butterfly valves: a cranked lever with the height and length given (`H`, `R`), a three-piece ball valve body
  (`pieces: 3`), and new assumed sizes when nothing is given. The assumed height was about three times too much for a ball
  valve, which gave false warnings about valves out of reach.
* Pumps with a belt drive (`pulley`); vertical vessels on `legs`; nozzle `flange` that is not to the standard.
* The page is in English only.
* The STEP check judges flat-sided solids exactly, also when they are not convex.

## 0.10.0 - 2026-12-29

* **X-ray of columns**: `internals.trays` takes the trays of a drawing (decks with holes, weirs and downcomers, support rings,
  bubble caps, valves or sieve holes); they are solids in the STEP file.
* A column without a drawing gets usual trays, labelled illustrative, in the page only. Their number and type come from the
  P&ID when it gives them. Nothing is drawn inside a packed column.

## 0.9.2 - 2026-12-29

* Fixed: equipment on a structure (a condenser above its drum) had supports down to grade, through what stands below it. It
  stands on four columns and beams now, clear of the equipment below; pipes and pipe supports keep away from the steel. The
  steel is assumed, not designed, and not in the material list.

## 0.9.1 - 2026-12-29

* README with pictures and explanations; the example output is made with this version.
* Fixed: the 3D view did not get smaller with the browser window.

## 0.9.0 - 2026-12-28

* **X-ray** button in the 3D page: see-through or cut along the axis, on the side of the viewer; one piece of equipment can
  be shown alone. Exchangers first.
* `vendor_equipment` takes walls, drilled flanges, an expansion joint and `internals` from the drawing: tube sheets with
  holes, every tube, rods, baffles with cut edges, partition plates. They are solids in the STEP file.
* An exchanger without a drawing gets a typical bundle, labelled illustrative, in the page only.

## 0.8.0 - 2026-12-28

Found by running every example sheet of the P&ID generator.

* `python3 -m pid23d.draft unit_model.json -o unit.yaml` makes a first layout for a P&ID without a plot plan. Everything it
  assumes (positions, heights, sizes the P&ID does not give) is listed at the top of the file.
* A relief valve on a nozzle that blows into a line is an angle body too, and its outlet line starts at the outlet flange
  with its own size, number, PCF file and isometric. It was a straight body before, and the outlet line got the size and
  number of the inlet line. A warning when the size of the valve on the P&ID is not that of its lines.
* With `--iso` the bills of materials of the isometrics are added up and compared with the take-off (`<name>_bom_check.md`).
* Fixed: a relief valve right on a nozzle stopped the program.
* Fixed: behind a drain or a reducer the line lost its number and a header could get the number of its branch.
* Fixed: the bypass of an on-off valve was left out; a bypass is also recognised without its role.
* Fixed: an open vent got a blind flange.
* Fixed: a line could pass right in front of a battery limit or nozzle that was still to be routed.
* Fixed: a nozzle below equipment on a structure had no route. A line without a number is named after its nozzle.
* Relief lines are checked for pockets from the relief valve to the header.
* The routing is about twice as fast.

## 0.7.0 - 2026-12-28

* `relief_valves`: size, class and centre-to-face dimensions of inlet and outlet of a relief valve (API 526 or vendor).
  It becomes the real angle body with its larger outlet, in the 3D model, PCF, MTO and isometric.
* `valve_sizes` takes the class CL800 for socket-weld and threaded valves of vents and drains, with their length.

## 0.6.0 - 2026-12-28

* 3D page and STEP file show the real parts: flanges with their bolt circle and holes, stud bolts and nuts
  (ASME B16.5 / B16.47, EN 1092-1), and a body and operator of its own for every type of valve: gate, globe, check, ball,
  plug, butterfly, control, on-off and relief, also strainers, orifice plates, spectacle blinds and traps.
* `valve_sizes`: height and handwheel of the valves from a catalogue, for the view and for the handwheel checks.
* The length of the stud bolts is in the MTO. A plate or wafer valve between two flanges has one set of longer bolts,
  no longer two.
* Insulation has its own colour, a list of the insulated lines and a button (off, see-through, cladding); it looked like
  a shadow before. The page lists the valves by type; a click goes to the valve.
* The stem of a valve in a vertical pipe points to the side with the most room (`SPINDLE-DIRECTION` in the PCF), and a
  handwheel that touches another pipe is a warning.
* A relief valve that blows to the open is an angle valve with its outlet to the side.
* Fixed: a blind flange at an open end was put on the bare pipe; it is bolted to the valve or to a flange now.

## 0.5.1 - 2026-12-28

* Fixed: relief valves, steam traps and flanged joints of the P&ID left a gap in the pipe without a word. They are built
  now (a relief valve as a straight body, with a warning), and an item that cannot be built is an error.
* Fixed: the open outlet of a relief valve got a blind flange.

## 0.5.0 - 2026-12-28

* Long lines cross walkways above head height (2.1 m) instead of at knee height; control-valve stations stay at grade,
  pump suctions do not climb towards the pump. New check for level pipe that blocks the way.
* Spec breaks: a `spec_break` item with the number or class of the line after it splits the line there, with its own
  PCF file, isometric, material and dimensions. On a bypass the break is at its valve.
* Fixed: valves and flanges took the class of the largest line of the network instead of their own line's class.
* Check valves carry their number into the MTO and the isometric.
* Fixed: two flanged items next to each other had a weld-neck flange between them; now they are bolted face to face.
* Fixed: flanges, gaskets and the valve in the MTO have the class of the vendor's valve where it differs from the line.

## 0.4.0 - 2026-12-28

* One command for the whole way: `--iso` runs the separate tool pcf-to-iso on the PCF files of this run
  (`--iso-config`, `--iso-tool`).
* Exchangers, drums and columns from the vendor's drawing (`vendor_equipment`): shell, heads, saddles or skirt, and
  every nozzle with its size, class, angle and reach. Control valves from the vendor's data (`vendor_valves`):
  face to face, body and actuator size, used for the station, the clash check, the 3D page and the STEP file.
* Nozzles that are level but lie between the axes (45 degrees) are routed: straight out, then up or down.
* Routing closer to practice: a control-valve station gets a free straight run near grade with room for its bypass and
  actuator, a branch joins the leg its P&ID junction is on, shortest legs fit their elbows and tees, columns are
  round for the router and the clash check.
* A line in the reading that leaves and returns to the same line is a bypass, in its own size.
* Supports are numbered (`PS-001` ...) in the PCF files, with the height of their posts in the model and the MTO.
* New checks: actuator against pipes and equipment, vendor's valve class against the class of the line.
* Fixed: the last pipe of the bypass was missing when the station was on a branch line; the bypass missed its second
  tee when that tee was smaller; a pipe of the length of a rounding error is no longer listed; a size that is no pipe
  size ("6" without a unit) is an error instead of 1/2"; reducers were put on the wrong nozzle when two nozzles had
  similar service names.

## 0.3.0 - 2026-12-28

* A P&ID read from a PDF (`page_NN.json` of the P&ID generator's reader) can be the input (`reading.py`).
* Dimension tables (`dims.py`) for ASME class 150 to 2500 and PN 6 to PN 100: flanges, valve lengths, butt-weld
  fittings with reducing tees, pipe schedules. `classes` gives the rating and schedule of a project's piping class.
  A size the table does not have is reported instead of silently taken from the next size.
* Pumps from the vendor's drawing (`vendor_pumps`): real nozzles, baseplate and flange class; reducers where the line is larger.
* Fixed: class 300 swing-check length; branch length of reducing tees; an elbow running into a tee was not reported;
  grid lines closer than 40 mm were merged; support posts could stand in equipment.

## 0.2.0 - 2026-12-13

* STEP AP214 output (`<name>_3d.step`): exact B-rep solids, one coloured part per line and equipment item; checked on output (`python -m pid23d.stepcheck`).
* 3D page can show isometric sheets (used by pcf-to-iso).

## 0.1.0 - 2026-12-13

First release.

* Detailed P&ID (pid-generator `*_model.json`) + layout (pid-to-layout `*_routing_input.json`) -> 3D piping.
* Line topology, branches, sizes and inline items in P&ID order; control-valve stations with bypass loop.
* A* orthogonal routing (rack preferred, elbows penalised, equipment, access and earlier lines as obstacles),
  straight leg at each nozzle sized for its items and 5 D before pump suctions, tees at free points.
* ASME B36.10 / B16.9 / B16.5 / B16.47 A / B16.10 and ISA-75.08.01 dimensions.
* Checks: clashes, valve operating height, pump suction straight run, swing-check orientation,
  relief-line pockets, headroom, rack support span, overlapping elbows.
* Outputs: 3D page, PCF per line, MTO per line and total, check report, model JSON.
