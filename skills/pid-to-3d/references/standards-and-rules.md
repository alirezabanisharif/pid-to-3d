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
| Operating valves reachable | handwheel at most 2.0 m above grade or platform, else chain operator, extension or platform (locked / car-sealed, vent and drain valves reported as notes) | company piping-layout specifications; Bausbacher & Hunt, *Process Plant Layout and Piping Design* |
| Straight run before an end-suction pump | 5 D between the last elbow and the suction nozzle (reducer eccentric, flat on top) | ANSI/HI 9.6.6 |
| Swing check valve | not in a vertical line with downward flow | API 594; valve vendor data |
| Line-to-line clearance | 25 mm between outside of pipe / flange / insulation | Bausbacher & Hunt (pipe-rack spacing) |
| Clash with equipment | no pipe through other equipment | - |
| Headroom over roads | 5.0 m bottom of pipe | layout input / plant standard |
| Headroom over walkways | 2.1 m bottom of pipe: reported when more than 2 m of level pipe runs lower, away from equipment and outside a control-valve station (a pump suction: as a note) | OSHA 1910; PIP PNE00003 |
| Grade piping | bottom of pipe at least 0.3 m above grade | sleeper practice |
| Relief and flare lines | no pockets: fall continuously to the knock-out drum; slope 1:500 noted | API 521 |
| Support span on a rack | rack bay longer than the B31.1 span: intermediate support needed | ASME B31.1 Table 121.5 |
| Elbows in a short leg | two long-radius elbows overlapping: short-radius elbow or re-route | ASME B16.9 |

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
* Battery limits: process lines on the lower rack tier, utilities and flare lines on the upper
  tier, at the rack ends; underground drains drop below grade.

These rules give a preliminary piping model. Stress analysis, the piping designer's review and
the project's piping specification govern the final design.
