"""Do the bills of materials of the isometrics agree with the material take-off of the unit, line by line?

The isometrics are made by a separate tool from the PCF files, so this compares two counts. A part has to agree in its
line, its type (a check valve is not a gate valve), its size or sizes, its pressure class and its tag. Both counts start
from the same 3D model: this finds what was lost or changed on the way to the isometrics, not an error in the P&ID.
"""
import csv
import re
from collections import defaultdict

KINDS = [("PIPE SUPPORT", "Support"), ("GRADE SUPPORT", "Support"), ("SUPPORT", "Support"), ("RACK BEAM", "Support"),
         ("SHOE", "Support"), ("GUIDE", "Support"), ("ANCHOR", "Support"), ("STUD BOLT", "Bolting"), ("GASKET", "Gasket"),
         ("RELIEF VALVE", "Relief valve"), ("SPECTACLE", "Other item"), ("BLIND", "Blind"), ("STRAINER", "Strainer"),
         ("STEAM TRAP", "Other item"), ("FLOW ELEMENT", "Other item"), ("ORIFICE", "Other item"), ("FLANGED JOINT", "Other item"),
         ("VALVE", "Valve"), ("ELBOW", "Elbow"), ("OLET", "Olet"), ("REDUCING TEE", "Tee"), ("EQUAL TEE", "Tee"), ("REDUCER", "Reducer"),
         ("TEE", "Tee"), ("CAP", "Cap"), ("NIPPLE", "Nipple"), ("FLANGE", "Flange"), ("PIPE", "Pipe")]
SIZE = re.compile(r'(?:\d+ )?\d+(?:/\d+)?"|DN ?\d+')
RATING = re.compile(r"\b(?:CLASS |CL)(\d+)\b|\bPN ?(\d+)\b")
BOLTS = re.compile(r'(\d+) (?:STUD BOLTS|X) ((?:\d+ )?\d+(?:/\d+)?"|M\d+) X (\d+) MM')
WALL = re.compile(r'([\d.]+ X [\d.]+ MM)|\b(SCH \w+|STD|XS|XXS)\b')
OTHER = ("SPECTACLE BLIND", "STEAM TRAP", "FLOW ELEMENT", "RESTRICTION ORIFICE", "SPEC BREAK")
FIELDS = ("line", "item", "size", "rating", "tag")


def kind(text):
    t = text.upper()
    return next((k for w, k in KINDS if w in t), "Other item")


def _rating(t):
    m = RATING.search(t)
    return "" if not m else f"Class {m.group(1)}" if m.group(1) else f"PN {m.group(2)}"


def _item(k, t):
    """(name of the part with its type, pressure class, tag) from the text of either list, in capitals."""
    if k == "Valve":
        m = re.search(r"(?:\b([A-Z]+) )?VALVE\b(?: ACTUATED \(ON-OFF\))?([^,]*)", t)
        name = f"{m.group(1).capitalize()} valve" if m.group(1) else "Valve, type not given"
        return name, _rating(t), m.group(2).strip()
    if k in ("Flange", "Gasket", "Blind"):
        return k, _rating(t), ""
    if k == "Bolting":                              # the isometric gives the bolts, not the class
        m = BOLTS.search(t)
        return (f"Bolts {m.group(1)} x {m.group(2)} x {m.group(3)} mm" if m else k), "", ""
    if k == "Reducer":
        return f"{'Eccentric' if 'ECC' in t else 'Concentric'} reducer", "", ""
    if k == "Pipe":
        m = WALL.search(t)
        return ("Pipe" if not m else f"Pipe {m.group(0).replace(' X ', ' x ').replace('MM', 'mm')}"), "", ""
    if k in ("Strainer", "Relief valve"):
        m = re.search(r"(?:STRAINER(?: IN SPOOL)?|RELIEF VALVE) ?(.*)", t)
        return ("Temporary strainer" if "TEMPORARY" in t else k), "", m.group(1).strip()
    if k == "Other item":
        name = next((o for o in OTHER if o in t), None)
        return (name.capitalize(), "", t.split(name, 1)[1].strip()) if name else (k, "", "")
    return k, "", ""


def _key(line, k, text, sizes):
    name, rating, tag = _item(k, text.upper())
    return line, name, "" if k == "Support" else " x ".join(dict.fromkeys(sizes)), rating, tag


def compare(bom, mto):
    """Everything counted, line by line, from the bom.csv of the isometrics and the take-off per line (`*_mto.csv`):
    [{line, item, size, rating, tag, iso, takeoff, unit}]."""
    n = defaultdict(lambda: [0.0, 0.0, ""])
    with open(bom, newline="") as f:
        for r in csv.DictReader(f):
            c = n[_key(r["line"], kind(r["description"]), r["description"], SIZE.findall(r["size"]))]
            c[0] += float(r["qty"])
            c[2] = c[2] or {"EA": "pc"}.get(r["unit"], r["unit"].lower())
    with open(mto, newline="") as f:
        for r in csv.DictReader(f):
            if r["category"] == "Platform":
                continue                        # steel for access: not on an isometric
            d = r["description"]
            k = kind(r["category"] + " " + d) if r["category"] != "Pipe" else "Pipe"
            if k == "Support" and r["unit"] == "m":
                continue                        # steel of the posts: not on an isometric
            head = re.match(rf'(?:{SIZE.pattern})(?: x (?:{SIZE.pattern}))?', d)     # not the size of the bolts
            z = SIZE.findall(head.group(0)) if head else []
            c = n[_key(r["line"], k, d[head.end():] if head else d, z)]
            c[1] += float(r["qty"])
            c[2] = r["unit"]
    return [dict(zip(FIELDS, k), iso=round(a, 2), takeoff=round(b, 2), unit=u) for k, (a, b, u) in sorted(n.items())]


def differences(rows):
    """The rows that do not agree. Pipe is rounded in both lists: 0.03 m a line is allowed."""
    return [r for r in rows if abs(r["iso"] - r["takeoff"]) > (0.03 if r["unit"] == "m" else 0.01)]


def _table(f, rows, bad):
    f.write("| Line | Item | Size | Class | Tag | Isometric | Take-off | Unit | |\n|---|---|---|---|---|---|---|---|---|\n")
    for r in rows:
        f.write("| " + " | ".join(r[k] for k in FIELDS)
                + f" | {r['iso']:g} | {r['takeoff']:g} | {r['unit']} | {'DIFFERENT' if r in bad else 'ok'} |\n")


def write(path, rows, bad):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Bills of materials of the isometrics against the take-off of the unit\n\n"
                + ("All items agree" if not bad else f"{len(bad)} item(s) do not agree")
                + ", compared line by line: type, size, pressure class and tag.\n\n")
        if bad:
            f.write("## Differences\n\nA part of the wrong type, class or line shows as two rows: one too many and one missing.\n\n")
            _table(f, bad, bad)
            f.write("\n## All items\n\n")
        _table(f, rows, bad)
        f.write("\nThe steel of the support posts and of the platforms is only in the take-off.\n"
                "Both lists come from the same 3D model, so this does not check the model against the P&ID.\n")
