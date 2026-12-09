"""Step 1 of the pipeline: read a customer package into one normalized JSON document.

    uv run read_package.py fixtures/cable-guide-fixture.zip

A package is a zip with a parts list (CSV), one part drawing (PDF) and that part's model (STEP). Every value
in the output names where it was found: a CSV row, a box on the drawing, or a STEP entity. Where the three
files disagree, "issues" says so. Nothing here decides how to pack.

shortcut: the drawing is read by its labels ("PART NAME", "HOLE LOCATIONS", ...), so this reads drawings laid
out like the sample. Another layout needs its own read_drawing; the document that comes out stays the same.
"""
import csv
import hashlib
import io
import json
import math
import re
import sys
import zipfile
from itertools import takewhile
from pathlib import PurePosixPath

import pymupdf

SCHEMA_VERSION = "1.0.0"
CONVENTIONS = {
    "pdfPageBase": 1, "pdfBboxUnits": "pt", "pdfBboxOrigin": "top_left", "pdfBboxOrder": ["xMin", "yMin", "xMax", "yMax"],
    "csvRowBase": 1, "csvHeaderRow": 1,
}
BOM_COLUMNS = ("parent_part_number", "parent_revision", "parent_description", "item", "child_part_number",
               "child_revision", "child_description", "quantity", "uom", "procurement", "drawing_file", "model_file")
PART_TYPE = {"MAKE": "fabricated_part", "BUY": "purchased_part"}
PAD = 1.0  # a source box is the text's own box plus this margin all round, in points
MAX_FILE = 50_000_000  # bytes: a package file bigger than this is refused
MAX_PACKAGE = 200_000_000  # bytes unpacked: a zip that holds more is refused
CHUNK = 65_536


def need(found, message):
    """The files come from outside. When something we rely on isn't there, stop and say what, plainly."""
    if not found:
        raise ValueError(message)
    return found


def num(text):
    """'50.00' -> 50 and '4.50' -> 4.5, so whole numbers stay whole in the JSON."""
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"not a finite number: {text!r}")
    return int(value) if value.is_integer() else value


def part_id(number, revision):
    return f"{number}@{revision}" if revision else number


def read_bom(text):
    """The parts list as one dict per line, each with the row it is on. The header is row 1."""
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in BOM_COLUMNS if c not in (reader.fieldnames or [])]
    need(not missing, f"Parts list: missing column(s) {', '.join(missing)}.")
    return [dict(line, row=row) for row, line in enumerate(reader, start=2)]


def read_step(text):
    """What we need from the model, read from the STEP file's text: who the part is, its unit, its one solid,
    its outer size and the diameters of its round faces.

    shortcut: the size is measured between the solid's corner points. That is exact for a flat-sided part
    like the sample plate; a part with a curved outline needs a CAD kernel (Open CASCADE) to measure.
    """
    # every "#12 = KIND(arguments);" in the file, as 12 -> (KIND, arguments)
    entities = {int(i): (kind, args) for i, kind, args in re.findall(r"#(\d+)\s*=\s*(\w*)\s*\((.*?)\)\s*;", text, re.DOTALL)}

    def only(kind):
        ids = [i for i, (k, _) in entities.items() if k == kind]
        need(len(ids) == 1, f"Model: expected one {kind}, found {len(ids)}. Only single-part models are read.")
        return ids[0], re.findall(r"'([^']*)'", entities[ids[0]][1])  # its id and its quoted values

    product, (number, description, *_) = only("PRODUCT")
    formation, (revision, *_) = only("PRODUCT_DEFINITION_FORMATION")
    solid, _ = only("MANIFOLD_SOLID_BREP")
    unit = need(re.search(r"SI_UNIT\(\s*(\.MILLI\.|\$)\s*,\s*\.METRE\.\s*\)", text), "Model: its length unit isn't mm or m.")
    schema = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'\s*(AP\d+)", text)

    def point(args):  # "'',#23" -> the x, y, z of the CARTESIAN_POINT it refers to
        return [float(v) for v in entities[int(args.split("#")[1])][1].split("(")[1].rstrip(")").split(",")]

    corners = need([point(args) for kind, args in entities.values() if kind == "VERTEX_POINT"], "Model: the solid has no corners.")
    return {
        "number": number, "description": description, "revision": revision,
        "unit": {".MILLI.": "mm", "$": "m"}[unit[1]],
        "format": f"step_{schema[1].lower()}" if schema else "step",
        "product": f"#{product}", "formation": f"#{formation}", "solid": f"#{solid}",
        "extents": sorted((max(axis) - min(axis) for axis in zip(*corners)), reverse=True),  # longest side first
        "diameters": [2 * float(args.rsplit(",", 1)[1]) for kind, args in entities.values() if kind == "CYLINDRICAL_SURFACE"],
    }


def read_drawing(data):
    """What the drawing states, each value with the box on the page it was read from."""
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            need(len(document) == 1, f"Drawing: it has {len(document)} sheets. Only single-sheet drawings are read.")
            page = document[0]
            # a span is one run of text in one font: a line of a note, a table cell, a dimension. x, y = its top-left corner
            spans = [{"text": s["text"].strip(), "x": s["bbox"][0], "y": s["bbox"][1], "bold": "Bold" in s["font"],
                      "bbox": [round(v, 2) for v in (s["bbox"][0] - PAD, s["bbox"][1] - PAD, s["bbox"][2] + PAD, s["bbox"][3] + PAD)]}
                     for block in page.get_text("dict")["blocks"] for line in block.get("lines", []) for s in line["spans"] if s["text"].strip()]
            outlines = [item[1] for drawing in page.get_drawings() for item in drawing["items"] if item[0] == "re"]  # drawn rectangles
    except (pymupdf.FileDataError, RuntimeError):
        raise ValueError("Drawing: we couldn't read this PDF.") from None

    def source(*parts):  # the box around one text run, or around several (a table row)
        left, top, right, bottom = zip(*(p["bbox"] for p in parts))
        return {"fileId": "drawing", "page": 1, "bbox": [min(left), min(top), max(right), max(bottom)]}

    def find(pattern):  # the one text run that reads like this, and the match
        hits = [(s, m) for s in spans if (m := re.fullmatch(pattern, s["text"]))]
        need(len(hits) == 1, f"Drawing: expected one line reading {pattern!r}, found {len(hits)}.")
        return hits[0]

    def under(label):  # the text runs below a label and in line with its left edge, nearest first
        head, _ = find(re.escape(label))
        return sorted((s for s in spans if abs(s["x"] - head["x"]) < 1 and s["y"] > head["y"]), key=lambda s: s["y"])

    def stated(label):  # a title-block value: the text right under its label
        value = need(under(label), f"Drawing: nothing under {label!r}.")[0]
        return {"value": value["text"], "source": source(value)}

    facts = {"name": stated("PART NAME"), "number": stated("DRAWING NO."), "revision": stated("REVISION"),
             "units": stated("UNITS"), "notes": []}

    # the requirements are the lines down to the next heading: the tolerance, the material, the finish, and notes
    for line in takewhile(lambda s: not s["bold"], under("GENERAL REQUIREMENTS")):
        if m := re.fullmatch(r"Linear dimensions ±([\d.]+) mm\b.*", line["text"]):
            facts["tolerance"] = {"type": "symmetric", "plusMinus": num(m[1]), "source": source(line)}
        elif m := re.fullmatch(r"(Material|Finish): (.+)", line["text"]):
            facts[m[1].lower()] = {"value": m[2], "source": source(line)}
        else:
            facts["notes"].append({"text": line["text"], "source": source(line)})
    for key in ("tolerance", "material", "finish"):
        need(key in facts, f"Drawing: no {key} under GENERAL REQUIREMENTS.")

    # the hole table: a cell belongs to the column whose heading starts at the same x, and to the row at the same y
    head, _ = find("ID")
    columns = {s["text"]: s["x"] for s in spans if abs(s["y"] - head["y"]) < 1 and s["x"] >= head["x"]}
    need({"X", "Y", "Diameter", "Tol."} <= set(columns), "Drawing: the hole table needs X, Y, Diameter and Tol. columns.")
    through, _ = find(r"All \w+ holes are through\.")
    facts["features"], in_table, general = [], [], facts["tolerance"]
    for first in under("ID"):
        row = {name: s for name, x in columns.items() for s in spans if abs(s["x"] - x) < 1 and abs(s["y"] - first["y"]) < 1}
        need(len(row) == len(columns), f"Drawing: hole {first['text']} is missing a value.")
        if m := re.fullmatch(r"±([\d.]+)", row["Tol."]["text"]):
            tolerance = {"type": "symmetric", "plusMinus": num(m[1]), "basis": "feature_callout", "source": source(row["Tol."])}
        else:  # "General" points at the general tolerance note
            need(row["Tol."]["text"] == "General", f"Drawing: hole {first['text']} has a tolerance we can't read.")
            tolerance = {"type": "symmetric", "plusMinus": general["plusMinus"], "basis": "general_note", "source": general["source"]}
        facts["features"].append({
            "id": row["ID"]["text"], "type": "through_hole",
            "center": {"x": num(row["X"]["text"]), "y": num(row["Y"]["text"])},
            "diameter": num(row["Diameter"]["text"].lstrip("Ø")), "diameterTolerance": tolerance,
            "sources": [source(*row.values()), source(through)],
        })
        in_table += row.values()

    # the dimensions on the views: the numbers that stand alone and aren't table cells
    facts["dimensions"] = [{"value": num(s["text"]), "source": source(s)}
                           for s in spans if re.fullmatch(r"\d+\.\d+", s["text"]) and s not in in_table]

    # the origin label points at a corner of a view's outline: the nearest outline corner says which corner it is
    axes, said = find(r"XY from O in (\w+) view\. \+X (\w+), \+Y (\w+)\.")
    origin, _ = find(r"O \(0, 0\)")
    corners = [(math.dist((origin["x"], origin["y"]), (x, y)), f"{row}_{side}") for r in need(outlines, "Drawing: no view outline.")
               for x, side in ((r.x0, "left"), (r.x1, "right")) for y, row in ((r.y0, "upper"), (r.y1, "lower"))]
    facts["coordinates"] = {"view": said[1], "origin": min(corners)[1], "positiveX": said[2], "positiveY": said[3],
                            "sources": [source(origin), source(axes)]}
    return facts


def read_package(files):
    """files: path inside the package -> that file's bytes. Returns the normalized document."""
    def only(suffixes, what):
        paths = [p for p in files if PurePosixPath(p).suffix.lower() in suffixes]
        need(len(paths) == 1, f"Package: expected one {what}, found {len(paths)}.")
        return paths[0]

    pdf, stp, bom = only({".pdf"}, "drawing (PDF)"), only({".step", ".stp"}, "model (STEP)"), only({".csv"}, "parts list (CSV)")
    rows = read_bom(files[bom].decode("utf-8-sig"))
    model = read_step(files[stp].decode("latin-1"))
    drawing = read_drawing(files[pdf])
    issues = []

    def agree(what, said):  # said: who says it -> what they say
        if len(set(said.values())) > 1:
            issues.append(f"{what}: " + ", ".join(f"{who} says {value!r}" for who, value in said.items()) + ".")

    # ---- the parts list: every part it names, and every parent-child line ----
    parts, lines = {}, []  # parts: id -> part, in the order the list first names them

    def part(number, revision, description, kind, row):
        entry = parts.setdefault(part_id(number, revision), {
            "id": part_id(number, revision), "partNumber": number, "revision": revision or None,
            "description": description, "type": kind, "sources": []})
        entry["sources"].append({"fileId": "bom", "row": row})
        return entry

    for r in rows:
        kind = need(PART_TYPE.get(r["procurement"]), f"Parts list row {r['row']}: procurement is {r['procurement']!r}, not MAKE or BUY.")
        try:
            item, quantity = int(r["item"]), num(r["quantity"])
        except ValueError:
            raise ValueError(f"Parts list row {r['row']}: item and quantity must be numbers.") from None
        parent = part(r["parent_part_number"], r["parent_revision"], r["parent_description"], "assembly", r["row"])
        child = part(r["child_part_number"], r["child_revision"], r["child_description"], kind, r["row"])
        lines.append({"parentPartId": parent["id"], "item": item, "childPartId": child["id"], "quantity": quantity,
                      "uom": r["uom"], "procurement": r["procurement"].lower(), "source": {"fileId": "bom", "row": r["row"]}})
    for line in lines:
        parts[line["parentPartId"]]["type"] = "assembly"  # also when it was first listed as someone's child
    roots = [i for i in parts if i not in {line["childPartId"] for line in lines}]
    need(len(roots) == 1, f"Parts list: expected one top-level part, found {len(roots)}.")
    root = parts[roots[0]]

    # ---- the made part: the line that names the drawing, checked against the drawing and the model ----
    named = [r for r in rows if r["drawing_file"] == PurePosixPath(pdf).name]
    need(len(named) == 1, f"Parts list: expected one line naming the drawing {PurePosixPath(pdf).name}, found {len(named)}.")
    row = named[0]
    made = parts[part_id(row["child_part_number"], row["child_revision"])]
    agree("Part number", {"drawing": drawing["number"]["value"], "model": model["number"], "parts list": row["child_part_number"]})
    agree("Revision", {"drawing": drawing["revision"]["value"], "model": model["revision"], "parts list": row["child_revision"]})
    agree("Description", {"drawing": drawing["name"]["value"], "model": model["description"], "parts list": row["child_description"]})
    agree("Length unit", {"drawing": drawing["units"]["value"], "model": model["unit"]})
    agree("Model file", {"parts list": row["model_file"], "package": PurePosixPath(stp).name})

    # name each stated dimension after the model: its longest side is the length, its shortest the thickness
    unit, tolerance, stated, dimensions = drawing["units"]["value"], drawing["tolerance"], drawing["dimensions"], {}
    for name, extent in zip(("length", "width", "thickness"), model["extents"]):
        nearest = min(need(stated, f"Drawing: no dimension for the part's {name}."), key=lambda d: abs(d["value"] - extent))
        stated.remove(nearest)
        if abs(nearest["value"] - extent) > tolerance["plusMinus"]:
            issues.append(f"{name.capitalize()}: drawing says {nearest['value']} {unit}, model measures {extent:g} {unit}.")
        dimensions[name] = nearest
    # shortcut: holes are checked by size only, since the model's axes needn't match the drawing's view;
    # check positions too once a part's orientation in the model is known.
    for hole in drawing["features"]:
        if not any(abs(hole["diameter"] - d) <= hole["diameterTolerance"]["plusMinus"] for d in model["diameters"]):
            issues.append(f"Hole {hole['id']}: drawing says Ø{hole['diameter']} {unit}, and the model has no round face that size.")

    made["sources"][:0] = [drawing["name"]["source"], drawing["number"]["source"], drawing["revision"]["source"],
                           {"fileId": "model", "entityId": model["product"]}, {"fileId": "model", "entityId": model["formation"]}]
    made.update(material=drawing["material"], finish=drawing["finish"], geometry={
        "fileId": "model", "scope": "single_part", "solidEntityId": model["solid"], "dimensions": dimensions,
        "defaultLinearTolerance": tolerance, "featureCoordinateSystem": drawing["coordinates"], "features": drawing["features"],
    }, notes=drawing["notes"])

    def file(name, role, path, kind):
        return {"id": name, "role": role, "path": path, "format": kind, "sha256": hashlib.sha256(files[path]).hexdigest()}

    return {
        "schemaVersion": SCHEMA_VERSION,
        "packageId": "-".join(filter(None, (root["partNumber"], root["revision"]))),
        "rootPartId": root["id"],
        "units": {"length": unit},
        "sourceConventions": CONVENTIONS,
        "files": [file("drawing", "engineering_drawing", pdf, "pdf"), file("model", "part_geometry", stp, model["format"]),
                  file("bom", "bill_of_materials", bom, "csv")],
        "parts": list(parts.values()),
        "bom": lines,
        "issues": issues,
    }


def load_zip(path, max_file=None, max_package=None):
    """A package zip's input files as path -> bytes. Nothing is written to disk.
    Streams each member against a running byte cap so spoofed ZipInfo headers cannot blow past the limit."""
    file_limit = MAX_FILE if max_file is None else max_file
    package_limit = MAX_PACKAGE if max_package is None else max_package
    with zipfile.ZipFile(path) as package:
        # skip the sample's own answer file, and the junk a Mac adds to a zip
        members = [m for m in package.infolist()
                   if not m.is_dir() and not m.filename.startswith(("expected/", "__MACOSX/")) and not m.filename.endswith(".DS_Store")]
        need(all(m.file_size <= file_limit for m in members), f"Package: a file is larger than {MAX_FILE // 10**6} MB.")
        need(sum(m.file_size for m in members) <= package_limit, f"Package: it unpacks to more than {MAX_PACKAGE // 10**6} MB.")
        out, total = {}, 0
        for member in members:
            chunks, size = [], 0
            with package.open(member) as stream:
                while chunk := stream.read(min(CHUNK, file_limit - size + 1, package_limit - total + 1)):
                    size += len(chunk)
                    total += len(chunk)
                    need(size <= file_limit, f"Package: a file is larger than {MAX_FILE // 10**6} MB.")
                    need(total <= package_limit, f"Package: it unpacks to more than {MAX_PACKAGE // 10**6} MB.")
                    chunks.append(chunk)
            out[member.filename] = b"".join(chunks)
        return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: read_package.py <package.zip>")
    try:
        print(json.dumps(read_package(load_zip(sys.argv[1])), indent=2, ensure_ascii=False))
    except (ValueError, OSError, zipfile.BadZipFile) as error:
        sys.exit(f"Could not read the package: {error}")
