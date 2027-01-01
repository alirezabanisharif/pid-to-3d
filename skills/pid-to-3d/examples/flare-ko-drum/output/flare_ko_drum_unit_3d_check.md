# 3D piping check - HC flare KO drum unit 30

P&ID: 30-DD-01-PR-PID-0001 rev B (Flare network: HC flare knock-out drum and flare pumps)  
Layout: 30-DD-01-PL-LAY-0001 rev A

**0 error(s), 3 warning(s), 4 note(s) to review.**

## Findings

| Level | Line / item | Finding | Rule |
|---|---|---|---|
| WARN | 4"-FLL-00917-A12NR-E | 4" line on the rack: bay 6.0 m exceeds the suggested span 4.3 m: add an intermediate support or route on a smaller-span tier | ASME B31.1 Table 121.5 |
| WARN | 2"-LPS-00616-A62NR-E | 2" line on the rack: bay 6.0 m exceeds the suggested span 3.0 m: add an intermediate support or route on a smaller-span tier | ASME B31.1 Table 121.5 |
| WARN | 2"-LPS-00616-A62NR-E | gate valve 2" handwheel at EL 4.5 m, above 2.0 m: chain operator, extension or platform needed | piping layout spec: operating valves reachable from grade/platform |
| INFO | 26"-FLG-00907-A12NR-PT | gate valve 26" handwheel at EL 5.3 m, above 2.0 m: chain operator, extension or platform needed (locked / car-sealed or vent / drain: not operated in normal running, platform or portable access acceptable) | piping layout spec: operating valves reachable from grade/platform |
| INFO | 30-D-0004-V | gate valve 3" handwheel at EL 5.1 m, above 2.0 m: chain operator, extension or platform needed (locked / car-sealed or vent / drain: not operated in normal running, platform or portable access acceptable) | piping layout spec: operating valves reachable from grade/platform |
| INFO | 6"-FLL-00911-A12NR-E | 4.7 m of level pipe at EL 0.45 away from the equipment blocks the way: 2.1 m clear is needed over a walkway (a pump suction stays low so that no gas pocket forms: give a step-over) | OSHA 1910 / PIP PNE00003 |
| INFO | 4"-FLL-00912-A12NR-E | 5.7 m of level pipe at EL 0.45 away from the equipment blocks the way: 2.1 m clear is needed over a walkway (a pump suction stays low so that no gas pocket forms: give a step-over) | OSHA 1910 / PIP PNE00003 |

## Checks passed and notes

- 30-P-0004A.drain: casing vent / drain, part of the vendor package (not modelled)
- 30-P-0004A.vent: casing vent / drain, part of the vendor package (not modelled)
- 30-P-0004B.drain: casing vent / drain, part of the vendor package (not modelled)
- 30-P-0004B.vent: casing vent / drain, part of the vendor package (not modelled)
- 6"-FLL-00911-A12NR-E: concentric reducer 6"x4" added where the P&ID changes size at a branch
- 4"-FLL-00917-A12NR-E: concentric reducer 4"x3" added where the P&ID changes size at a branch
- 30-P-0004B.suction: 4.85 m straight run before the suction (5 D = 0.44 m) - ok
- 30-P-0004A.suction: 1.85 m straight run before the suction (5 D = 0.44 m) - ok
- 30"-FLG-00916-A12NR-PT: falls continuously towards the drum (no pockets, API 521) - ok; slope the rack run 1:500 towards the drum
- 26"-FLG-00907-A12NR-PT: falls continuously towards the drum (no pockets, API 521) - ok; slope the rack run 1:500 towards the drum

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
- Rules: operating valves within 2.0 m of grade/platform; 5 D straight before end-suction pumps (ANSI/HI 9.6.6); swing checks not in downward flow; 25 mm clear between lines incl. flanges and insulation; relief lines free-draining (API 521); support spans ASME B31.1 Table 121.5; 5 m headroom over roads.
- Preliminary piping model for layout review and quantities. Not stress-checked, not issued for construction: piping stress analysis, a piping designer's review and the project's piping specification govern.
