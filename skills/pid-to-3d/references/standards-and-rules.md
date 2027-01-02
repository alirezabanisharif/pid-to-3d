# Dimensions and piping layout rules used by pid23d

All tables are in `scripts/pid23d/standards.py`. They are the published standard dimensions as
commonly tabulated; check them against the project piping class and vendor data before
fabrication.

## Dimensions

| Item | Standard | Used for |
|---|---|---|
| Pipe outside diameter, STD wall | ASME B36.10M | pipe radius, clearances, MTO |
| 90 deg long-radius elbow (A = 1.5 D), 45 deg elbow, tee (C), concentric / eccentric reducer (H) | ASME B16.9 | elbow and tee length on the run, reducer length |
| Weld-neck flange: OD, thickness, length through hub, number and size of bolts | ASME B16.5 (NPS 1/2-24, Class 150 to 2500), ASME B16.47 Series A (NPS 26-30) | flange length on the run, flange OD for clearances, bolting in the MTO |
| Bolt circle, bolt holes, raised face, stud bolt length | ASME B16.5 / B16.47 Series A, EN 1092-1 | holes straddle the centrelines; one longer set through a wafer valve, orifice plate or spectacle blind; where the table has no length: both flanges, gasket, two nuts and two threads |
| Valve face-to-face, flanged RF: gate, globe, check, ball | ASME B16.10 | valve length on the run |
| Control valve face-to-face, flanged globe | ANSI/ISA-75.08.01 | control valve length |
| Olets | MSS SP-97 | drain and instrument branches (MTO) |
| Gaskets | ASME B16.20 (spiral wound) | MTO |
| The same for a PN class: pipe OD, neck wall, elbow 3D / tee / reducer, flange type 11, valve face-to-face, gasket | EN 10220, EN 1092-1, EN 10253-2, EN 558, EN 1514-2 | same uses; PN 6 to PN 100 |
| Reducing tee: centre to end of the branch (M) | ASME B16.9 | branch length |
| Pipe schedules 5 to 160, 5S to 80S, XS, XXS | ASME B36.10M, B36.19M | wall in the MTO, pipe weight on the isometrics |
| Support spans (water service / gas, steam, air) | ASME B31.1 Table 121.5 | support spacing and rack-span check |

Pressure class from the line tag's piping class, first letter: A = 150, B = 300, C = 600,
D = 900, E = 1500, F = 2500 (tables are given for 150 and 300; higher classes use 300 until a
project table is added). Insulation thickness from the line tag's insulation code: H 50 mm,
PT 25 mm, E 40 mm, C 40 mm, S 50 mm.

## Rules checked

| Check | Value | Source |
|---|---|---|
| Operating valves reachable | handwheel at most 2.0 m above grade, else a removable platform (see below); without room for one: a finding | 2.0 m: piping layout practice; platform: ABS Guide for Ergonomic Notations 2021, OSHA 29 CFR 1910 subpart D |
| Straight run before an end-suction pump | 5 D between the last elbow and the suction nozzle (reducer eccentric, flat on top) | ANSI/HI 9.6.6 |
| Swing check valve | not in a vertical line with downward flow | API 594; valve vendor data |
| Line-to-line clearance | 25 mm between outside of pipe / flange / insulation | Bausbacher & Hunt (pipe-rack spacing) |
| Clash with equipment | the drawn body of every pipe, fitting, flange and valve, with its stem and handwheel, against the body of every piece of equipment, the one it is connected to as well | - |
| Pipe beside a vessel | 100 mm between the outside of pipe and insulation and a vessel or its saddles, the vessel it serves included; the pipe on the nozzle itself is exempt | piping layout practice |
| Needless loop | a pipe goes aside and back, and the straight way is free: reported; the step down to a control-valve station is exempt | piping layout practice |
| Support posts | no post in a pipe, flange, valve or equipment | - |
| Room round a handwheel | 75 mm | ABS Guide for Ergonomic Notations 4/10.3.5 |
| Headroom over roads | 5.0 m bottom of pipe | layout input / plant standard |
| Headroom over walkways | 2.1 m bottom of pipe: reported when more than 2 m of level pipe runs lower, away from equipment and outside a control-valve station (a pump suction: as a note) | OSHA 1910; PIP PNE00003 |
| Grade piping | bottom of pipe at least 0.3 m above grade | sleeper practice |
| Relief and flare lines | no pockets: fall continuously to the knock-out drum; slope 1:500 noted | API 521 |
| Support span on a rack | rack bay longer than the B31.1 span: intermediate support needed | ASME B31.1 Table 121.5 |
| Elbows in a short leg | two long-radius elbows overlapping: short-radius elbow or re-route | ASME B16.9 |

## Access to valves

Values of `ACCESS` in `standards.py`, in metres (the load in kN/m2). "assumed" marks a choice of this tool that comes from no
standard: replace it with the project's own value. OSHA and ABS are free to read:

* OSHA: [29 CFR 1910.23](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.23) (ladders),
  [1910.28](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.28) and
  [1910.29](https://www.osha.gov/laws-regs/regulations/standardnumber/1910/1910.29) (guard rails, toe boards, gates).
* ABS: American Bureau of Shipping, *Guide for Ergonomic Notations*, 2021, section 4. It is written for ships and offshore
  units; it is used here because it gives heights for handwheels with figures. A plant may have its own rule.
* EN ISO 14122-4:2016 for ladder cages, which OSHA no longer sets dimensions for. Its values are taken from published
  summaries of the standard, not from the standard itself: check them in your copy.

| Rule | Value | Source |
|---|---|---|
| wheel clear | 0.075 | ABS 4/10.3.5 iii: 75 mm all round a handwheel |
| level stem | 1.08 to 1.753 | ABS figure 30: handwheel with a level stem, Category 1 (1067 to 1753 mm) |
| level stem 2 | 0.45 to 1.08 | ABS figure 30: the same, Category 2 (from 150 mm; 450 mm here so that nobody kneels: assumed) |
| upright stem | 0.838 to 1.143 | ABS figure 29: handwheel with an upright stem, Category 1 |
| upright stem 2 | 0.457 to 1.295 | ABS figure 29: the same, Category 2 |
| large wheel | 0.6 | ABS 4/10.4.1: a wheel over 600 mm may also stand at the heights of Category 2 |
| reach | 0.65 | ABS table 9: reach of one arm, standing, 650 mm; for wheels up to 150 mm and for valves used seldom (assumed) |
| reach both | 0.575 | ABS table 8: reach of both arms, 575 mm; for wheels over 150 mm, which take two hands (ABS 4/10.4.1) |
| headroom | 2.13 | ABS figure 2: 2130 mm |
| passage | 0.71 | ABS figure 2: walkway for one person, 710 mm |
| platform width | 0.75 | ABS figure 19: work platform at least 750 mm wide |
| platform length | 0.925 | ABS figure 19: and 925 mm long |
| rail | 1.07 | OSHA 1910.29(b)(1): top rail 1070 mm +/- 80 mm |
| midrail | 0.535 | OSHA 1910.29(b)(2)(i): midway |
| toeboard | 0.1 | OSHA 1910.29(k)(1)(ii): at least 90 mm |
| rail tube | 0.048 | ABS figure 2: 40 to 50 mm |
| rail posts | 1.8 | ABS figure 2: at most 2.4 m apart; 1.8 m assumed |
| rung | 0.3 | OSHA 1910.23(b)(2): 250 to 360 mm apart |
| ladder width | 0.45 | OSHA 1910.23(b)(4): at least 410 mm between the side rails |
| ladder back | 0.2 | OSHA 1910.23(d)(2), (d)(12): rungs at least 180 mm off, step across at most 300 mm |
| ladder side | 0.38 | OSHA 1910.23(d)(13)(i): 380 mm clear on each side of the centreline |
| ladder front | 0.76 | OSHA 1910.23(d)(13)(ii): 760 mm clear on the climbing side |
| ladder top | 1.07 | OSHA 1910.23(d)(4): side rails at least 1070 mm above the floor |
| ladder flare | 0.65 | OSHA 1910.23(d)(5): 610 to 760 mm between the side rails above the floor, no rungs there |
| gate | - | OSHA 1910.29(b)(13)(i): self-closing gate with top rail and midrail at the ladder |
| ladder fall arrest | 7.3 | OSHA 1910.28(b)(9): fall arrest or ladder safety system above 7.3 m |
| ladder landing | 6 | ABS 4/3.5: intermediate platform when a ladder is over 6 m |
| cage from | 3 | EN ISO 14122-4:2016, 4.2.1: fall protection from a fall height of 3000 mm |
| cage start | 2.3 | EN ISO 14122-4:2016, 5.5.1.2: lowest hoop 2200 to 3000 mm above the floor below |
| cage hoops | 1.5 | EN ISO 14122-4:2016, 5.5.1: hoops at most 1500 mm apart |
| cage size | 0.7 | EN ISO 14122-4:2016, 5.5.1: 650 to 800 mm across and from rung to cage |
| bracket span | 1.4 | assumed: distance of the brackets on a shell, at the outer edge |
| load | 2 | ABS 4/6.2.2: 2.0 kN/m2 on the floor and 1.5 kN on a spot, for the structural engineer |
| gap | 0.05 | assumed: floor to equipment and pipes |
| floor depth | 0.13 | assumed: 30 mm grating on a 100 mm channel frame |
| post span | 2.5 | assumed: distance of the platform posts |
| overhang | 0.8 | assumed: floor beyond the last post |

How the tool uses them:

1. The stem of a valve on a vertical pipe points level, to the side with the most room. A direction that brings the valve into a
   vessel, or its handwheel nearer than 75 mm, is not taken.
2. A valve on a nozzle that fits in no direction gets a piece of pipe between the nozzle and the valve, as long as needed.
3. A handwheel above 2.0 m from grade (common layout practice, not a standard) is first turned to a side if that brings it
   below 2.0 m.
4. A valve out of reach comes down along its own line to EL 1.25 (`valve_el`), in P&ID order and before the first branch, when
   the line comes down there anyway. Drains below or beside a vessel are led down; below a column on a skirt the valve stands
   outside the skirt (common practice). What stays up, with the reason in the report:
   * the block valves of a relief valve: API 520 Part II wants a short inlet line (at most 3 % of the set pressure lost) that
     drains back into the vessel, so a relief valve on its own top nozzle stays at the top;
   * vents at the high point, and locked or car-sealed valves;
   * valves on a line that reaches its nozzle from above: bringing them down would take a loop with a low point;
   * what you list under `valves_at_nozzle`.
5. Else it gets a platform. Neighbouring valves share one when their stems can be turned to it. Valves that are seldom used
   (locked, car-sealed, vents, drains) may have their handwheel lower above the floor (ABS Category 2).
6. On a column or another vertical vessel the floor is a segment of a ring round the shell, on brackets bolted to clips. A climb
   over 6 m is cut into flights that are set off against each other, each with a landing; a landing serves a manway when one is at
   the right height. Flights of 3 m and more have a cage. Beside other equipment the floor stands on posts on grade. It keeps
   clear of pipes, equipment and steel, with headroom above it.
7. When there is no room, the finding stays in the report and asks for an extension stem or a chain operator.

Pipes beside a tall vessel: a riser within 1.5 m of the shell is held by guides on it, at most 6 m apart, and a level pipe rests on
a bracket; above the racks a line comes down beside the shell instead of on posts of that height (1.5 m, 6 m: assumed).

The platforms are removable: bolted joints only. Beside other equipment nothing is welded to the equipment; on a vertical vessel
the vessel maker welds the clips on, and gets the loads. They are a layout for space, access and
quantities; a structural engineer designs the steel, the anchors and the clips.

## Placement rules (how the model is built)

* P&ID order: items are placed in the order the P&ID shows them, from the equipment nozzle
  outwards; nothing is placed on an elbow or a tee.
* Flanged items bolt directly to each other and to the equipment nozzle where they meet;
  otherwise (other size or class) each has its own weld-neck flanges with a short pipe between.
* Branches meet their header with a tee (olet if the branch is at most half the run size),
  at least one tee length plus one elbow away from a bend and clear of other items.
* Lines go to the pipe rack when that is cheaper: running along a tier costs a third of running
  elsewhere; every elbow costs as much as 2.5 m of pipe; walkways and bundle-pull areas at grade
  cost five times more; a level run below 2.1 m, more than 0.5 m away from equipment, costs three
  times more, so a long line climbs and crosses the walkway above head height. The control-valve
  station stays at grade. Pump suctions avoid rising towards the pump.
* Each valve, flange and gasket has the class of its own line number, also where two classes meet in
  one run (spec break). Flanges that mate a vendor's valve of another class have the valve's class.
* A lying vessel on grade gets two saddles, near 0.2 L from its ends, moved along the vessel until they are 100 mm clear of the
  flanges of the nozzles below it. They are assumed: with the vessel drawing, use its own.
* Battery limits: process lines on the lower rack tier, utilities and flare lines on the upper
  tier, at the rack ends; underground drains drop below grade.

These rules give a preliminary piping model. Stress analysis, the piping designer's review and
the project's piping specification govern the final design.
