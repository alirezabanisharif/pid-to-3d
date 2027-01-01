# 3D piping check - HC flare KO drum unit 30

P&ID: 30-DD-01-PR-PID-0001 rev B (Flare network: HC flare knock-out drum and flare pumps)  
Layout: 30-DD-01-PL-LAY-0001 rev A

**0 error(s), 2 warning(s), 2 note(s) to review.**

## Findings

| Level | Line / item | Finding | Rule |
|---|---|---|---|
| WARN | 4"-FLL-00917-A12NR-E | 4" line on the rack: bay 6.0 m exceeds the suggested span 4.3 m: add an intermediate support or route on a smaller-span tier | ASME B31.1 Table 121.5 |
| WARN | 2"-LPS-00616-A62NR-E | 2" line on the rack: bay 6.0 m exceeds the suggested span 3.0 m: add an intermediate support or route on a smaller-span tier | ASME B31.1 Table 121.5 |
| INFO | 6"-FLL-00911-A12NR-E | 4.7 m of level pipe at EL 0.45 away from the equipment blocks the way: 2.1 m clear is needed over a walkway (a pump suction stays low so that no gas pocket forms: give a step-over) | OSHA 1910 / PIP PNE00003 |
| INFO | 4"-FLL-00912-A12NR-E | 5.7 m of level pipe at EL 0.45 away from the equipment blocks the way: 2.1 m clear is needed over a walkway (a pump suction stays low so that no gas pocket forms: give a step-over) | OSHA 1910 / PIP PNE00003 |

## Checks passed and notes

- 30-P-0004A.drain: casing vent / drain, part of the vendor package (not modelled)
- 30-P-0004A.vent: casing vent / drain, part of the vendor package (not modelled)
- 30-P-0004B.drain: casing vent / drain, part of the vendor package (not modelled)
- 30-P-0004B.vent: casing vent / drain, part of the vendor package (not modelled)
- 6"-FLL-00911-A12NR-E: concentric reducer 6"x4" added where the P&ID changes size at a branch
- 4"-FLL-00917-A12NR-E: concentric reducer 4"x3" added where the P&ID changes size at a branch
- 26"-FLG-00907-A12NR-PT: gate valve 26" handwheel at EL 5.3 m is worked from the removable platform PF-01, 1.73 m above its floor - ok
- 30-D-0004-V: gate valve 3" handwheel at EL 5.1 m is worked from the removable platform PF-02, 0.50 m above its floor - ok
- 2"-LPS-00616-A62NR-E: gate valve 2" handwheel at EL 4.5 m is worked from the removable platform PF-01, 0.94 m above its floor - ok
- 30-P-0004B.suction: 4.85 m straight run before the suction (5 D = 0.44 m) - ok
- 30-P-0004A.suction: 1.85 m straight run before the suction (5 D = 0.44 m) - ok
- 30"-FLG-00916-A12NR-PT: falls continuously towards the drum (no pockets, API 521) - ok; slope the rack run 1:500 towards the drum
- 26"-FLG-00907-A12NR-PT: falls continuously towards the drum (no pockets, API 521) - ok; slope the rack run 1:500 towards the drum

## Valves that stay up

- 26"-FLG-00907-A12NR-PT 26": locked or car-sealed valve: it stays where the P&ID shows it, beside what it isolates.
- 30-D-0004-V 3": vent at the high point of the equipment.
- 2"-LPS-00616-A62NR-E 2": its line runs from above to a nozzle above grade: bringing the valve down would take a loop with a low point.

## Removable platforms

A handwheel above the reach from grade that could not come down gets a platform. All its joints are bolted, so it can be taken away for maintenance. Beside other equipment it stands on its own posts and nothing is welded to the equipment; on a column or a vertical vessel the shell carries it: the brackets are bolted to clips that the vessel maker welds on. Switch: `platforms: false` in the config.

| Platform | Floor | Size | Stands on | Valve | Handwheel above the floor | Reach |
|---|---|---|---|---|---|---|
| PF-01 | EL 3.55 | 1.20 x 0.80 m | 4 posts on grade, anchored | 26"-FLG-00907-A12NR-PT gate 26" | 1.73 m | 0.16 m |
| | | | | 2"-LPS-00616-A62NR-E gate 2" | 0.94 m | 0.15 m |
| PF-02 | EL 4.60 | 1.20 x 1.10 m | 4 posts on grade, anchored | 30-D-0004-V gate 3" | 0.50 m | 0.64 m |

- PF-01: 0.2 m of its edge has no top rail because the handwheel, a pipe or the equipment stands there: close what is left of the opening on site (chain or removable bar).
- Steel sections and posts are assumed; a structural engineer designs them and the anchors.

| Rule | Value (m; load in kN/m2) | Source |
|---|---|---|
| level stem | 1.08 to 1.753 | ABS figure 30: handwheel with a level stem, Category 1 (1067 to 1753 mm) |
| level stem 2 | 0.45 to 1.08 | ABS figure 30: the same, Category 2 (from 150 mm; 450 mm here so that nobody kneels: assumed) |
| upright stem | 0.838 to 1.143 | ABS figure 29: handwheel with an upright stem, Category 1 |
| upright stem 2 | 0.457 to 1.295 | ABS figure 29: the same, Category 2 |
| large wheel | 0.6 | ABS 4/10.4.1: a wheel over 600 mm may also stand at the heights of Category 2 |
| wheel clear | 0.075 | ABS 4/10.3.5 iii: 75 mm all round a handwheel |
| reach | 0.65 | ABS table 9: reach of one arm, standing, 650 mm; for wheels up to 150 mm and for valves used seldom (assumed) |
| reach both | 0.575 | ABS table 8: reach of both arms, 575 mm; for wheels over 150 mm, which take two hands (ABS 4/10.4.1) |
| headroom | 2.13 | ABS figure 2: 2130 mm |
| passage | 0.71 | ABS figure 2: walkway for one person, 710 mm |
| platform width | 0.75 | ABS figure 19: work platform at least 750 mm wide |
| platform length | 0.925 | ABS figure 19: and 925 mm long |
| rail | 1.07 | OSHA 1910.29(b)(1): top rail 1070 mm +/- 80 mm |
| midrail | 0.535 | OSHA 1910.29(b)(2)(i): midway |
| toeboard | 0.1 | OSHA 1910.29(k)(1)(ii): at least 90 mm |
| rail posts | 1.8 | ABS figure 2: at most 2.4 m apart; 1.8 m assumed |
| rung | 0.3 | OSHA 1910.23(b)(2): 250 to 360 mm apart |
| ladder width | 0.45 | OSHA 1910.23(b)(4): at least 410 mm between the side rails |
| ladder back | 0.2 | OSHA 1910.23(d)(2), (d)(12): rungs at least 180 mm off, step across at most 300 mm |
| ladder side | 0.38 | OSHA 1910.23(d)(13)(i): 380 mm clear on each side of the centreline |
| ladder front | 0.76 | OSHA 1910.23(d)(13)(ii): 760 mm clear on the climbing side |
| ladder top | 1.07 | OSHA 1910.23(d)(4): side rails at least 1070 mm above the floor |
| ladder flare | 0.65 | OSHA 1910.23(d)(5): 610 to 760 mm between the side rails above the floor, no rungs there |
| gate | - | OSHA 1910.29(b)(13)(i): self-closing gate with top rail and midrail at the ladder |
| load | 2 | ABS 4/6.2.2: 2.0 kN/m2 on the floor and 1.5 kN on a spot, for the structural engineer |
| gap | 0.05 | assumed: floor to equipment and pipes |
| floor depth | 0.13 | assumed: 30 mm grating on a 100 mm channel frame |
| post span | 2.5 | assumed: distance of the platform posts |
| overhang | 0.8 | assumed: floor beyond the last post |

## Lines

| Line | Size | Class | Pipe (m) | Elbows | Valves | Equipment ends |
|---|---|---|---|---|---|---|
| `30"-FLG-00916-A12NR-PT` | 30" | A12NR | 18.1 | 2 | 0 | 30-D-0004.N5, FLARE STACK (BL) |
| `26"-FLG-00907-A12NR-PT` | 26" | A12NR | 17.5 | 2 | 1 | 30-D-0004.N1, FLARE HEADER (BL) |
| `6"-FLL-00911-A12NR-E` | 6" | A12NR | 5.8 | 3 | 1 | 30-D-0004.N6 |
| `4"-FLL-00912-A12NR-E` | 4" | A12NR | 4.9 | 1 | 1 | 30-P-0004A.S |
| `4"-FLL-00914-A12NR-E` | 4" | A12NR | 1.1 | 0 | 1 | 30-P-0004B.S |
| `4"-FLL-00917-A12NR-E` | 4" | A12NR | 37.0 | 3 | 0 | SLOP TANK (BL) |
| `3"-FLL-00913-A12NR-E` | 3" | A12NR | 0.8 | 0 | 2 | 30-P-0004A.D |
| `3"-FLL-00915-A12NR-E` | 3" | A12NR | 4.7 | 1 | 2 | 30-P-0004B.D |
| `3"-HCD-00518-A13SR-UG` | 3" | A13SR | 1.8 | 0 | 1 | 30-D-0004.D1, HCD (underground) |
| `30-D-0004-V` | 3" | A12NR | 0.0 | 0 | 1 | 30-D-0004.V |
| `2"-LPS-00616-A62NR-E` | 2" | A62NR | 22.9 | 4 | 2 | 30-D-0004.N2, LPS (BL) |

## Material take-off (total)

| Category | Description | Qty | Unit |
|---|---|---|---|
| Blind | 3" blind flange RF Class 150 (ASME B16.5) | 1 | pc |
| Bolting | 2" Class 150: 4 stud bolts 5/8" x 85 mm with 2 nuts each (set) | 6 | set |
| Bolting | 26" Class 150: 24 stud bolts 1 1/4" x 215 mm with 2 nuts each (set) | 2 | set |
| Bolting | 3" Class 150: 4 stud bolts 5/8" x 90 mm with 2 nuts each (set) | 14 | set |
| Bolting | 30" Class 150: 28 stud bolts 1 1/4" x 230 mm with 2 nuts each (set) | 1 | set |
| Bolting | 4" Class 150: 8 stud bolts 5/8" x 90 mm with 2 nuts each (set) | 6 | set |
| Bolting | 6" Class 150: 8 stud bolts 3/4" x 100 mm with 2 nuts each (set) | 2 | set |
| Cap | 3/4" cap / plug | 3 | pc |
| Elbow | 2" 90 deg LR, BW (ASME B16.9) | 4 | pc |
| Elbow | 26" 90 deg LR, BW (ASME B16.9) | 2 | pc |
| Elbow | 3" 90 deg LR, BW (ASME B16.9) | 1 | pc |
| Elbow | 30" 90 deg LR, BW (ASME B16.9) | 2 | pc |
| Elbow | 4" 90 deg LR, BW (ASME B16.9) | 4 | pc |
| Elbow | 6" 90 deg LR, BW (ASME B16.9) | 3 | pc |
| Flange | 2" WN RF Class 150 (ASME B16.5) | 5 | pc |
| Flange | 26" WN RF Class 150 (ASME B16.5) | 1 | pc |
| Flange | 3" WN RF Class 150 (ASME B16.5) | 11 | pc |
| Flange | 30" WN RF Class 150 (ASME B16.5) | 1 | pc |
| Flange | 4" WN RF Class 150 (ASME B16.5) | 4 | pc |
| Flange | 6" WN RF Class 150 (ASME B16.5) | 1 | pc |
| Gasket | 2" spiral wound, Class 150 (ASME B16.20) | 6 | pc |
| Gasket | 26" spiral wound, Class 150 (ASME B16.20) | 2 | pc |
| Gasket | 3" spiral wound, Class 150 (ASME B16.20) | 14 | pc |
| Gasket | 30" spiral wound, Class 150 (ASME B16.20) | 1 | pc |
| Gasket | 4" spiral wound, Class 150 (ASME B16.20) | 6 | pc |
| Gasket | 6" spiral wound, Class 150 (ASME B16.20) | 2 | pc |
| Olet | 2" x 3/4" weldolet (MSS SP-97) | 1 | pc |
| Olet | 3" x 3/4" weldolet (MSS SP-97) | 6 | pc |
| Olet | 30" x 3/4" weldolet (MSS SP-97) | 1 | pc |
| Pipe | 2" STD wall, BE (ASME B36.10M) | 23.0 | m |
| Pipe | 26" STD wall, BE (ASME B36.10M) | 17.5 | m |
| Pipe | 3" STD wall, BE (ASME B36.10M) | 7.7 | m |
| Pipe | 3/4" STD wall, BE (ASME B36.10M) | 0.1 | m |
| Pipe | 30" STD wall, BE (ASME B36.10M) | 18.1 | m |
| Pipe | 4" STD wall, BE (ASME B36.10M) | 42.6 | m |
| Pipe | 6" STD wall, BE (ASME B36.10M) | 5.8 | m |
| Platform | removable platform: anchor bolts of the posts | 32 | pc |
| Platform | removable platform: bracing of the posts (assumed) | 32.5 | m |
| Platform | removable platform: channel frame 100 mm (assumed) | 9.9 | m |
| Platform | removable platform: fixed ladder | 10.3 | m |
| Platform | removable platform: floor grating 30 mm | 2.3 | m2 |
| Platform | removable platform: guard rail with midrail and toe plate | 6.2 | m |
| Platform | removable platform: posts (section assumed) | 31.6 | m |
| Reducer | 3" x 2" concentric, BW (ASME B16.9) | 2 | pc |
| Reducer | 4" x 3" concentric, BW (ASME B16.9) | 1 | pc |
| Reducer | 4" x 3" eccentric, BW (ASME B16.9) | 2 | pc |
| Reducer | 6" x 4" concentric, BW (ASME B16.9) | 1 | pc |
| Strainer | 4" temporary cone strainer in spool STR-0007A | 1 | pc |
| Strainer | 4" temporary cone strainer in spool STR-0007B | 1 | pc |
| Support | grade support | 6 | pc |
| Support | pipe support (T-post / steel) | 10 | pc |
| Support | post of the supports, grade to underside of pipe | 69.8 | m |
| Support | rack beam (shoe) | 5 | pc |
| Tee | 4" x 3" reducing tee, BW (ASME B16.9) | 1 | pc |
| Tee | 6" x 4" reducing tee, BW (ASME B16.9) | 1 | pc |
| Valve | 2" check valve, flanged RF Class 150, F-F 203 mm (ASME B16.10) | 1 | pc |
| Valve | 2" gate valve, flanged RF Class 150, F-F 178 mm (ASME B16.10) | 1 | pc |
| Valve | 26" gate valve, flanged RF Class 150, F-F 559 mm (ASME B16.10) | 1 | pc |
| Valve | 3" check valve, flanged RF Class 150, F-F 241 mm (ASME B16.10) | 2 | pc |
| Valve | 3" gate valve, flanged RF Class 150, F-F 203 mm (ASME B16.10) | 4 | pc |
| Valve | 3/4" gate valve, socket weld / threaded, Class 800 (API 602) | 3 | pc |
| Valve | 4" gate valve, flanged RF Class 150, F-F 229 mm (ASME B16.10) | 2 | pc |
| Valve | 6" ball valve actuated (on-off) SDV-0110, flanged RF Class 150, F-F 394 mm (ASME B16.10) | 1 | pc |

## Basis

- Line topology, branches and every inline item in flow order: the P&ID model.
- Equipment, nozzles, rack and roads: the layout (`*_routing_input.json`).
- Dimensions, ASME classes: pipe ASME B36.10M; fittings ASME B16.9 (LR elbows); flanges ASME B16.5 (NPS 26 and 30: B16.47 Series A); valves ASME B16.10; butterfly valves API 609 / EN 558; control valves ISA-75.08. PN classes: EN 10220, EN 10253-2 (3D elbows), EN 1092-1 type 11, EN 558.
- Pressure class from the first letter of the piping class in the line tag (A = 150, B = 300, ...), standard wall: A12NR, A13SR, A62NR.
- Insulation thickness from the insulation code (H 50 mm, PT 25 mm, E 40 mm) - replace with the project piping class and insulation schedule.
- Rules: operating valves within 2.0 m of grade or with a platform (ABS Ergonomic Notations 2021, OSHA 1910 subpart D); 5 D straight before end-suction pumps (ANSI/HI 9.6.6); swing checks not in downward flow; 25 mm clear between lines incl. flanges and insulation; relief lines free-draining (API 521); support spans ASME B31.1 Table 121.5; 5 m headroom over roads.
- Preliminary piping model for layout review and quantities. Not stress-checked, not issued for construction: piping stress analysis, a piping designer's review and the project's piping specification govern.
