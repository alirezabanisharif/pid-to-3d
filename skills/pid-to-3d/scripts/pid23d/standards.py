"""Piping dimensions by size and pressure class, and the piping layout rules.

The tables are in ``dims.py``: ASME B36.10M / B36.19M, B16.5, B16.9, B16.10 and EN 1092-1, EN 10220,
EN 10253-2, EN 558. A piping class is rated by an ASME class (150 ... 2500) or by a PN ("PN10").
"""
import math
import re
from fractions import Fraction

from .dims import (BOLT_HOLE, BUTTERFLY, BUTTERFLY_OFFSET, CV_FF, DN, DRILLING, ELBOW45, ELBOW90_LR,  # noqa: F401
                   EN558, EN558_SERIES, FF, FLANGE, OD_ASME, OD_EN, RAISED_FACE, REDUCER_H, SCHEDULE, TEE_C, TEE_M,
                   WALL_EN)

NPS = list(DN)
OD, WT_STD = OD_ASME, SCHEDULE["STD"]

# ASME B31.1 Table 121.5 suggested maximum span, m (water service / steam, gas, air)
SPAN = {1: (2.1, 2.7), 2: (3.0, 4.0), 3: (3.7, 4.6), 4: (4.3, 5.2), 6: (5.2, 6.4),
        8: (5.8, 7.3), 12: (7.0, 9.1), 16: (8.2, 10.7), 20: (9.1, 11.9), 24: (9.8, 12.8)}

# piping layout rules used by the checks (source in brackets)
RULES = {
    "handwheel_max_el": 2.0,      # m above grade/platform: higher needs a platform. Piping layout practice, not a
                                  #   standard; the limits of a published guide are in ACCESS below
    "pump_suction_straight": 5,   # x D straight run before an end-suction pump (ANSI/HI 9.6.6)
    "headroom_walkway": 2.1,      # m clear over walkways and access areas (OSHA 1910 / PIP PNE00003)
    "headroom_road": 5.0,         # m clear over plant roads (layout input)
    "clear_pipe": 0.025,          # m clear between pipe / flange / insulation of adjacent lines
                                  #   (Bausbacher & Hunt, pipe rack spacing)
    "bop_min": 0.3,               # m minimum bottom of pipe above grade (sleeper / grade piping)
    "clear_vessel": 0.1,          # m clear between a pipe (with its insulation) and a vessel, its saddles or piers that it
                                  #   runs beside: room for insulation, paint and a hand (piping layout practice)
    "valve_el": 1.25,             # m above grade, middle of a valve brought down along its line: a level stem is then
                                  #   inside the 1067 to 1753 mm of ABS figure 30
    "shell_support": 1.5,         # m from the shell of a vertical vessel within which it carries a pipe (assumed)
    "shell_support_from": 3.0,    # m above grade: lower ones stand on a post (assumed)
    "riser_guides": 6.0,          # m between the guides of a riser on a vessel (assumed)
}

# Access to valves: value and the source it is taken from. ABS = American Bureau of Shipping, Guide for Ergonomic
# Notations, 2021 (published free of charge; Category 1: essential valves, 2: maintenance only, 3: the rest).
# OSHA = 29 CFR 1910 subpart D. "assumed" = a choice of this tool, not from a standard.
ACCESS = {
    "wheel_clear": (0.075, "ABS 4/10.3.5 iii: 75 mm all round a handwheel"),
    "level_stem": ((1.08, 1.753), "ABS figure 30: handwheel with a level stem, Category 1 (1067 to 1753 mm)"),
    "level_stem_2": ((0.45, 1.08), "ABS figure 30: the same, Category 2 (from 150 mm; 450 mm here so that nobody kneels: assumed)"),
    "upright_stem": ((0.838, 1.143), "ABS figure 29: handwheel with an upright stem, Category 1"),
    "upright_stem_2": ((0.457, 1.295), "ABS figure 29: the same, Category 2"),
    "large_wheel": (0.6, "ABS 4/10.4.1: a wheel over 600 mm may also stand at the heights of Category 2"),
    "reach": (0.65, "ABS table 9: reach of one arm, standing, 650 mm; for wheels up to 150 mm and for valves used seldom (assumed)"),
    "reach_both": (0.575, "ABS table 8: reach of both arms, 575 mm; for wheels over 150 mm, which take two hands (ABS 4/10.4.1)"),
    "headroom": (2.13, "ABS figure 2: 2130 mm"),
    "passage": (0.71, "ABS figure 2: walkway for one person, 710 mm"),
    "platform_width": (0.75, "ABS figure 19: work platform at least 750 mm wide"),
    "platform_length": (0.925, "ABS figure 19: and 925 mm long"),
    "rail": (1.07, "OSHA 1910.29(b)(1): top rail 1070 mm +/- 80 mm"),
    "midrail": (0.535, "OSHA 1910.29(b)(2)(i): midway"),
    "toeboard": (0.1, "OSHA 1910.29(k)(1)(ii): at least 90 mm"),
    "rail_tube": (0.048, "ABS figure 2: 40 to 50 mm"),
    "rail_posts": (1.8, "ABS figure 2: at most 2.4 m apart; 1.8 m assumed"),
    "rung": (0.30, "OSHA 1910.23(b)(2): 250 to 360 mm apart"),
    "ladder_width": (0.45, "OSHA 1910.23(b)(4): at least 410 mm between the side rails"),
    "ladder_back": (0.20, "OSHA 1910.23(d)(2), (d)(12): rungs at least 180 mm off, step across at most 300 mm"),
    "ladder_side": (0.38, "OSHA 1910.23(d)(13)(i): 380 mm clear on each side of the centreline"),
    "ladder_front": (0.76, "OSHA 1910.23(d)(13)(ii): 760 mm clear on the climbing side"),
    "ladder_top": (1.07, "OSHA 1910.23(d)(4): side rails at least 1070 mm above the floor"),
    "ladder_flare": (0.65, "OSHA 1910.23(d)(5): 610 to 760 mm between the side rails above the floor, no rungs there"),
    "gate": (0, "OSHA 1910.29(b)(13)(i): self-closing gate with top rail and midrail at the ladder"),
    "ladder_fall_arrest": (7.3, "OSHA 1910.28(b)(9): fall arrest or ladder safety system above 7.3 m"),
    "ladder_landing": (6.0, "ABS 4/3.5: intermediate platform when a ladder is over 6 m"),
    "cage_from": (3.0, "EN ISO 14122-4:2016, 4.2.1: fall protection from a fall height of 3000 mm"),
    "cage_start": (2.3, "EN ISO 14122-4:2016, 5.5.1.2: lowest hoop 2200 to 3000 mm above the floor below"),
    "cage_hoops": (1.5, "EN ISO 14122-4:2016, 5.5.1: hoops at most 1500 mm apart"),
    "cage_size": (0.7, "EN ISO 14122-4:2016, 5.5.1: 650 to 800 mm across and from rung to cage"),
    "bracket_span": (1.4, "assumed: distance of the brackets on a shell, at the outer edge"),
    "load": (2.0, "ABS 4/6.2.2: 2.0 kN/m2 on the floor and 1.5 kN on a spot, for the structural engineer"),
    "gap": (0.05, "assumed: floor to equipment and pipes"),
    "floor_depth": (0.13, "assumed: 30 mm grating on a 100 mm channel frame"),
    "post_span": (2.5, "assumed: distance of the platform posts"),
    "overhang": (0.8, "assumed: floor beyond the last post"),
}


def access(key):
    return ACCESS[key][0]


CLASS_LETTER = {"A": 150, "B": 300, "C": 600, "D": 900, "E": 1500, "F": 2500}
INSULATION = {"H": 50, "PT": 25, "E": 40, "C": 40, "S": 50, "UG": 0}   # mm, by insulation code


GAPS = {}                  # (table, class, size) looked up but not in the standard's table -> size used


def nearest(table, size):
    k = min(table, key=lambda s: abs(s - size))
    return table[k]


def lookup(table, size, what, cls=None):
    """Value for the size; a size the table does not have is recorded in GAPS and the nearest used."""
    if size in table:
        return table[size]
    k = min(table, key=lambda s: abs(s - size))
    if abs(k - size) > 0.01:
        GAPS[(what, cls or "", size)] = k
    return table[k]


def size_in(text, default=None):
    """'26"' -> 26.0, '1 1/2"' -> 1.5, '3/4"' -> 0.75, 'DN150' -> 6."""
    if text is None:
        return default
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip()
    m = re.match(r'^(\d+(?:\s+\d+/\d+)?|\d+/\d+)\s*"', s)
    if m:
        tot = 0.0
        for part in m.group(1).split():
            n, _, d = part.partition("/")
            tot += float(n) / float(d) if d else float(n)
        return tot
    m = re.match(r"^DN\s*(\d+)", s, re.I)
    if m:
        dn = int(m.group(1))
        inv = {v: k for k, v in DN.items()}
        return inv.get(dn, round(dn / 25.0, 2))
    return default


def reducer_sizes(text):
    """'4"x3"' -> (4.0, 3.0)."""
    a, _, b = str(text).partition("x")
    return size_in(a.strip() + ('"' if '"' not in a else "")), size_in(b.strip())


def nps_text(s):
    """2.5 -> '2 1/2"'."""
    whole, part = int(s), round(s - int(s), 2)
    fr = {0.25: "1/4", 0.5: "1/2", 0.75: "3/4"}.get(part)
    if part == 0:
        return f'{whole}"'
    if not fr:
        return f'{s:g}"'
    return f'{whole} {fr}"' if whole else f'{fr}"'


def size_text(s, cls=None):
    """Size as the project's standard writes it: DN80 for a PN class, 3" for an ASME class."""
    return f"DN{dn(s)}" if is_pn(cls) else nps_text(s)


# ------------------------------------------------------------------ pressure class of a piping class
CLASS_RATING = {}          # piping class -> 150 ... 2500 or "PN10", given by the project
CLASS_SCHEDULE = {}        # piping class -> pipe schedule ("STD", "XS", "40S") or wall in mm


def parse_rating(v):
    """150, '150', 'CL150', 'Class 150', 'PN10', 'PN 10' -> key of the flange table."""
    t = re.sub(r"[\s#]", "", str(v)).upper()
    m = re.fullmatch(r"(PN|CL|CLASS)?(\d+)", t)
    if m:
        k = f"PN{m.group(2)}" if m.group(1) == "PN" else int(m.group(2))
        if k in FLANGE:
            return k
    raise ValueError(f"pressure class '{v}' not known: use one of "
                     + ", ".join(k if isinstance(k, str) else str(k) for k in FLANGE))


def set_classes(classes):
    """{"HF01": {"rating": "PN10", "schedule": "XS", "wall": 3.2}}: rating, and optionally the pipe."""
    for k, v in (classes or {}).items():
        if v.get("rating") is not None:
            CLASS_RATING[k] = parse_rating(v["rating"])
        sch = v.get("wall", v.get("schedule"))
        if sch is not None:
            if not isinstance(sch, (int, float)) or "wall" not in v:
                sch = re.sub(r"^SCH\.?\s*", "", str(sch).upper())
                if sch not in SCHEDULE:
                    raise ValueError(f"pipe schedule '{sch}' not known: use one of " + ", ".join(SCHEDULE))
            CLASS_SCHEDULE[k] = sch


def clear_classes():
    CLASS_RATING.clear()
    CLASS_SCHEDULE.clear()
    GAPS.clear()


def rating_of(cls):
    if cls in CLASS_RATING:
        return CLASS_RATING[cls]
    return CLASS_LETTER.get((cls or "A")[0].upper(), 150)



def is_pn(cls, rating=None):
    return isinstance(rating or rating_of(cls), str)


def rating_text(cls, short=False, rating=None):
    """'Class 150' / 'PN 10', or short 'CL150' / 'PN10'."""
    r = rating or rating_of(cls)
    if isinstance(r, str):
        return r if short else f"PN {r[2:]}"
    return f"CL{r}" if short else f"Class {r}"


def std_names(cls, rating=None):
    """Name of the standard for each kind of part, for the material lists."""
    if is_pn(cls, rating):
        return {"pipe": "EN 10220", "fitting": "EN 10253-2", "flange": "EN 1092-1 type 11",
                "blind": "EN 1092-1 type 05", "gasket": "EN 1514-2", "valve": "EN 558", "butterfly": "EN 558",
                "control": "EN 558"}
    return {"pipe": "ASME B36.10M", "fitting": "ASME B16.9", "flange": "ASME B16.5", "blind": "ASME B16.5",
            "gasket": "ASME B16.20", "valve": "ASME B16.10", "butterfly": "API 609",
            "control": "ISA-75.08"}


# ------------------------------------------------------------------ dimensions, m
def od_m(s, cls=None):
    return lookup(OD_EN if cls and is_pn(cls) else OD_ASME, s, "pipe") / 1000.0


def wall_mm(s, cls=None):
    """Wall from the class's schedule; else standard wall (ASME) or the EN 1092-1 neck wall (PN)."""
    sch = CLASS_SCHEDULE.get(cls)
    if isinstance(sch, (int, float)):
        return float(sch)
    if sch:
        return lookup(SCHEDULE[sch], s, f"wall schedule {sch}", cls)
    if cls and is_pn(cls):
        pn = int(rating_of(cls)[2:])
        return lookup(WALL_EN[10 if pn <= 10 else 16 if pn <= 16 else 40], s, "wall", cls)
    return lookup(SCHEDULE["STD"], s, "standard wall", cls)


def wall_text(s, cls=None):
    sch = CLASS_SCHEDULE.get(cls)
    if (cls and is_pn(cls)) or isinstance(sch, (int, float)):
        return f"{od_m(s, cls) * 1000:.1f} x {wall_mm(s, cls):g} mm"
    if not sch or sch in ("STD", "XS", "XXS"):
        return f"{sch or 'STD'} wall"
    return f"Sch {sch}"


def dn(s):
    return nearest(DN, s)


def elbow_a(s):
    return lookup(ELBOW90_LR, s, "elbow") / 1000.0


def tee_c(s):
    return lookup(TEE_C, s, "tee") / 1000.0


def tee_m(run, branch):
    """Centre to end of the branch; an outlet size the standard does not list uses the run's C."""
    return TEE_M.get((run, branch), lookup(TEE_C, run, "tee")) / 1000.0


def reducer_h(big):
    return lookup(REDUCER_H, big, "reducer") / 1000.0


GASKET_T = 0.003              # spiral wound gasket, compressed


def flange(s, cls, rating=None):
    """rating: of this one flange, where it mates with a nozzle of another class than the line."""
    r = rating or rating_of(cls)
    od, t, y, nb, bolt = lookup(FLANGE[r], s, "flange", cls)
    return {"od": od / 1000.0, "thk": t / 1000.0, "y": y / 1000.0, "bolts": nb, "bolt": bolt}


def drilling(s, cls, rating=None):
    """Bolting of a flange, metres: bolt circle, holes, bolts, raised face, stud length for two such flanges."""
    r = rating or rating_of(cls)
    od, t, _, nb, bolt = lookup(FLANGE[r], s, "flange", cls)
    k, stud = lookup(DRILLING[r], s, "flange", cls)
    if bolt.startswith("M"):
        d, hole = float(bolt[1:]), BOLT_HOLE[bolt]
        rf = k - hole - 4
    else:
        d = sum(float(Fraction(x)) for x in bolt.strip('"').split()) * 25.4
        hole = d + 3.2
        rf = nearest(RAISED_FACE, s)
    if stud is None:                                # through both flanges and nuts, two threads each side
        stud = math.ceil((2 * t + GASKET_T * 1000 + 2 * d + 0.3 * d) / 5) * 5
    return {"od": od / 1000, "thk": t / 1000, "bc": k / 1000, "hole": hole / 1000, "n": nb, "bolt": bolt,
            "d": d / 1000, "rf": rf / 1000, "stud": stud / 1000}


def _en_series(vtype, r):
    return EN558_SERIES.get(vtype, EN558_SERIES["gate"])[0 if int(r[2:]) <= 40 else 1]


def valve_ff(vtype, s, cls):
    r = rating_of(cls)
    vtype = {"needle": "globe"}.get(vtype, vtype)
    if vtype == "butterfly":
        return lookup(BUTTERFLY_OFFSET.get(r, BUTTERFLY), s, "butterfly valve", cls) / 1000.0
    if isinstance(r, str):
        return lookup(EN558[_en_series(vtype, r)], s, f"{vtype} valve", cls) / 1000.0
    return lookup(FF[r].get(vtype) or FF[r]["gate"], s, f"{vtype} valve", cls) / 1000.0


def cv_ff(s, cls):
    r = rating_of(cls)
    tab = EN558[_en_series("control", r)] if isinstance(r, str) else CV_FF[r]
    return lookup(tab, s, "control valve", cls) / 1000.0


def span(s, gas=False):
    v = nearest(SPAN, s)
    return v[1] if gas else v[0]


def insulation_m(code):
    """Thickness from the insulation code; a code with a number carries its own ('H40' = 40 mm)."""
    m = re.match(r"^[A-Z]+(\d+)$", (code or "").upper())
    if m:
        return int(m.group(1)) / 1000.0
    return INSULATION.get((code or "").upper(), 0) / 1000.0
