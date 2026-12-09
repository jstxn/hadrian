"""What a customer hands over, read into rows for the order form: a zip or loose files in, parts out.

Two kinds of files are understood:
- a package as read_package reads it: one drawing (PDF), one model (STEP) and one parts list (CSV);
- models as glTF binaries (GLB), with or without a parts file (JSON) that states each part's size and mass.
What the files don't say (how many, and often the mass) is left empty for the customer to type.
Nothing here decides how to pack.
"""
import io
import json
import math
import re
import struct
import sys
import zipfile
import zlib
from itertools import product
from pathlib import PurePosixPath

import read_package
from read_package import need

MAX_FILES = 200
TO_MM = {"mm": 1, "m": 1000, "in": 25.4}
# a customer's file comes from outside: anything it gets wrong ends here, as "we couldn't read it"
UNREADABLE = (ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError, struct.error, RecursionError)


def _reject_constant(token):
    raise ValueError(f"unsupported JSON value: {token}")


def load_json(data):
    """Parse strict JSON: reject NaN, Infinity and -Infinity."""
    return json.loads(data, parse_constant=_reject_constant)


def positive_number(value):
    """True for a finite positive int/float, excluding booleans."""
    # compared, not passed to math.isfinite: a whole number too big for a float would raise there
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= sys.float_info.max


def unpack(files):
    """Loose files, and the contents of any zip among them, as (name, bytes). A zip's folders are dropped from the names."""
    out, budget = [], read_package.MAX_PACKAGE
    for name, data in files:
        if PurePosixPath(name).suffix.lower() != ".zip":
            budget -= len(data)
            need(budget >= 0, f"Package: it unpacks to more than {read_package.MAX_PACKAGE // 10**6} MB.")
            out.append((PurePosixPath(name).name, data))
            continue
        try:
            inner = read_package.load_zip(io.BytesIO(data), max_package=budget)
        except (zipfile.BadZipFile, zlib.error, RuntimeError):
            raise ValueError(f"{name} is not a zip file we can open.") from None
        budget -= sum(len(content) for content in inner.values())
        out += [(PurePosixPath(path).name, content) for path, content in inner.items()]
    need(out, "There were no files to read.")
    need(len(out) <= MAX_FILES, f"That is more than {MAX_FILES} files in one go.")
    return out


def local(node):
    """A glTF node's own move, turn and scale as a 4 x 4 matrix."""
    if "matrix" in node:
        return [[node["matrix"][4 * c + r] for c in range(4)] for r in range(4)]  # the file stores it column by column
    (x, y, z, w), scale, move = node.get("rotation", (0, 0, 0, 1)), node.get("scale", (1, 1, 1)), node.get("translation", (0, 0, 0))
    turn = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]
    return [[turn[r][c] * scale[c] for c in range(3)] + [move[r]] for r in range(3)] + [[0, 0, 0, 1]]


def read_glb(data):
    """A GLB model's outer size along its own x, y and z, and the diameter of its main round body when its meshes name one.
    Both in the file's unit, which glTF says is metres.

    shortcut: the size is the box around each mesh's stated bounds, moved with its node. That is exact unless a node is
    turned at an angle, where it comes out a little large; read the vertices themselves when that matters.
    """
    magic, _version, _length, size, kind = struct.unpack_from("<4sIII4s", data)
    need(magic == b"glTF" and kind == b"JSON", "not a GLB file")
    doc = load_json(data[20:20 + size])
    points, rounds, seen = [], [], set()

    def walk(index, above):
        # a file from outside: a node listed under two parents (or under itself) would be walked again and again
        need(index not in seen, "a node of the model is used twice")
        seen.add(index)
        node = doc["nodes"][index]
        here = [[sum(above[r][k] * m[k] for k in range(4)) for m in zip(*local(node))] for r in range(4)]
        if "mesh" in node:
            mesh = doc["meshes"][node["mesh"]]
            if (mesh.get("extras") or {}).get("shape") == "cylinder":
                rounds.append((float(mesh["extras"]["height"]), 2 * float(mesh["extras"]["radius"])))
            for primitive in mesh["primitives"]:
                bounds = doc["accessors"][primitive["attributes"]["POSITION"]]
                for corner in product(*zip(bounds["min"], bounds["max"])):
                    points.append([sum(here[r][c] * v for c, v in enumerate((*corner, 1))) for r in range(3)])
        for child in node.get("children", ()):
            walk(child, here)

    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        walk(root, [[float(r == c) for c in range(4)] for r in range(4)])
    need(points, "the model has no meshes")
    extents = [max(axis) - min(axis) for axis in zip(*points)]
    need(all(math.isfinite(v) for v in extents), "the model has non-finite sizes")
    # a cylinder nearly as long as the part is its body: what cradles would carry
    body = [diameter for height, diameter in rounds if height >= 0.9 * max(extents) and math.isfinite(diameter)]
    return {"extents": extents, "body": max(body) if body else None}


def parts_file(data):
    """A parts file as the sample set has it: {"parts": [{"id", "name", "model", "mass_kg", "dimensions_mm"}], ...}, or None."""
    try:
        doc = load_json(data)
    except UNREADABLE:
        return None
    listed = doc.get("parts") if isinstance(doc, dict) else None

    def known(p):  # a part with an id, whose name and model, when given, are text
        return isinstance(p, dict) and p.get("id") and all(isinstance(p.get(key) or "", str) for key in ("name", "model"))
    return doc if isinstance(listed, list) and listed and all(known(p) for p in listed) else None


def row(number, description="", size=None, mass=None, body=None, source=(), material=""):
    """One part for the form. source says where each value was read: {"partNumber": ..., "size": ..., "mass": ..., "bodyDiameter": ...}."""
    return {"partNumber": str(number), "description": description or "", "material": material if isinstance(material, str) else "",
            "size": size and dict(zip(("length", "width", "height"), (round(v, 1) for v in size))),
            "mass": mass, "bodyDiameter": body and round(body, 1),
            "from": {field: where for field, where in dict(source).items() if where}, "notes": []}


def read_files(files):
    """files: (name, bytes) as the customer gave them. Returns {"parts": rows for the form, "skipped": [{"name", "reason"}]}."""
    files = unpack(files)
    parts, skipped = [], []

    def kind(*suffixes):
        return [(name, data) for name, data in files if PurePosixPath(name).suffix.lower() in suffixes]

    def skip(name, reason):
        skipped.append({"name": name, "reason": reason})

    # ---- models as GLB, and the parts file that may describe them ----
    models = {}
    for name, data in kind(".glb"):
        try:
            models[name] = read_glb(data)
        except UNREADABLE:
            skip(name, "We couldn't read this model.")
    described = [(name, doc) for name, data in kind(".json") if (doc := parts_file(data)) or skip(name, "Not a parts file we recognise.")]
    up = 2 if any("z up" in str(doc.get("coordinate_system", "")).lower() for _, doc in described) else None  # glTF itself says y
    scale = 1 if any(str(doc.get("model_units", "")).lower() in ("mm", "millimeters", "millimetres") for _, doc in described) else 1000

    def measured(model):  # length, width, height in mm: the up axis is the height, the longer of the other two the length
        e = [v * scale for v in model["extents"]]
        height = e.pop(1 if up is None else up)
        return [max(e), min(e), height]

    listed = set()
    for _, doc in described:
        for p in doc["parts"]:
            model, dims = models.get(p.get("model")), p.get("dimensions_mm")
            dims = dims if isinstance(dims, list) and len(dims) == 3 and all(positive_number(v) for v in dims) else None
            mass = p.get("mass_kg") if positive_number(p.get("mass_kg")) else None
            listed.add(p.get("model"))
            entry = row(p["id"], p.get("name"), dims or (model and measured(model)), mass, model and model["body"] and model["body"] * scale,
                        {"partNumber": "parts file", "size": "parts file" if dims else model and "model", "mass": mass and "parts file",
                         "bodyDiameter": model and model["body"] and "model"}, p.get("material"))
            if dims and model and any(abs(a - b) > 1 for a, b in zip(sorted(dims), sorted(measured(model)))):
                entry["notes"].append("The parts file says {} mm and the model measures {} mm: check the size.".format(
                    " × ".join(f"{v:g}" for v in dims), " × ".join(f"{v:.1f}" for v in measured(model))))
            if not entry["size"]:
                entry["notes"].append("The parts file gives no size and its model isn't here: type the size in.")
            parts.append(entry)
    for name, model in models.items():
        if name in listed:
            continue
        named = re.match(r"([A-Za-z]+[-_]?\d+)[-_ ]*(.*)", PurePosixPath(name).stem)
        entry = row(named[1] if named else PurePosixPath(name).stem, named[2].replace("-", " ").replace("_", " ").capitalize() if named else "",
                    measured(model), body=model["body"] and model["body"] * scale,
                    source={"partNumber": "file name", "size": "model", "bodyDiameter": model["body"] and "model"})
        if up is None:
            entry["notes"].append("Check which side is down: the model doesn't say, so its y axis was taken as up.")
        parts.append(entry)

    # ---- a package: drawing, model and parts list, cross-checked when there is exactly one of each ----
    drawings, steps, lists, problem = kind(".pdf"), kind(".step", ".stp"), kind(".csv"), None
    if len(drawings) == len(steps) == len(lists) == 1:
        try:
            doc = read_package.read_package(dict(drawings + steps + lists))
            unit = doc["units"]["length"]
            for part in doc["parts"]:
                if "geometry" not in part:
                    skip(f"{part['partNumber']} ({part['description']})", "It is on the parts list, but it has no model here, so it isn't packed.")
                    continue
                dims = part["geometry"]["dimensions"]
                entry = row(part["partNumber"], part["description"], [dims[side]["value"] * TO_MM.get(unit, 1) for side in ("length", "width", "thickness")],
                            source={"partNumber": "parts list", "size": "drawing"}, material=part.get("material", {}).get("value"))
                entry["notes"] += doc["issues"] + ([] if unit in TO_MM else [f"The drawing's sizes are in {unit}: check them."])
                parts.append(entry)
            drawings = steps = lists = []
        except UNREADABLE as error:
            problem = str(error) if isinstance(error, ValueError) else "Package: we couldn't read one of its files."
    for name, data in steps:
        try:
            model = read_package.read_step(data.decode("latin-1"))
            entry = row(model["number"] or PurePosixPath(name).stem, model["description"], [v * TO_MM[model["unit"]] for v in model["extents"]],
                        source={"partNumber": "model", "size": "model"})
            if problem:
                entry["notes"].append(f"The drawing and parts list weren't checked against the model. {problem}")
            parts.append(entry)
        except UNREADABLE as error:
            skip(name, str(error) if isinstance(error, ValueError) else "We couldn't read this model.")
    for name, _ in drawings + lists:
        skip(name, problem or "It is only used for cross-checking, which needs exactly one drawing, one model and one parts list.")

    known = {".glb", ".json", ".pdf", ".step", ".stp", ".csv"}
    for name, _ in files:
        if PurePosixPath(name).suffix.lower() not in known:
            skip(name, "Not a file type we read.")
    return {"parts": parts, "skipped": skipped}
