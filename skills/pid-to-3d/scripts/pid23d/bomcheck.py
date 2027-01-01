"""Do the bills of materials of the isometrics add up to the material take-off of the unit?

The isometrics are made by a separate tool from the PCF files, so this compares two independent counts.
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


def kind(text):
    t = text.upper()
    return next((k for w, k in KINDS if w in t), "Other item")


def compare(bom, mto):
    """[(kind, size, isometrics, take-off, unit)] of everything counted, from the two CSV files."""
    n = defaultdict(lambda: [0.0, 0.0, ""])
    with open(bom, newline="") as f:
        for r in csv.DictReader(f):
            k = kind(r["description"])
            z = SIZE.findall(r["size"])
            n[k, z[0] if z and k != "Support" else ""][0] += float(r["qty"])
    with open(mto, newline="") as f:
        for r in csv.DictReader(f):
            if r["category"] == "Platform":
                continue                        # steel for access: not on an isometric
            k = kind(r["category"] + " " + r["description"]) if r["category"] != "Pipe" else "Pipe"
            if k == "Support" and r["unit"] == "m":
                continue                        # steel of the posts: not on an isometric
            z = SIZE.findall(r["description"])
            c = n[k, z[0] if z and k != "Support" else ""]
            c[1] += float(r["qty"])
            c[2] = r["unit"]
    return [(k, z, round(a, 2), round(b, 2), u) for (k, z), (a, b, u) in sorted(n.items())]


def differences(rows, pieces=1):
    """The rows that do not add up. Pipe is rounded per line and per piece in both lists: 0.05 m a line is allowed."""
    return [r for r in rows if abs(r[2] - r[3]) > (0.02 + 0.05 * pieces if r[0] == "Pipe" else 0.01)]


def write(path, rows, bad):
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Bills of materials of the isometrics against the take-off of the unit\n\n")
        f.write(f"{'All items add up.' if not bad else f'{len(bad)} item(s) do not add up.'}\n\n"
                "| Item | Size | Sum of the isometrics | Take-off | Unit | |\n|---|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r[0]} | {r[1]} | {r[2]:g} | {r[3]:g} | {r[4]} | {'DIFFERENT' if r in bad else 'ok'} |\n")
        f.write("\nThe steel of the support posts and of the platforms is only in the take-off.\n")
