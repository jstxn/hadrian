"""Prototype crates: one fix each for a gap found in the slotted-grid crate.

Each is its own collection, in a row north of the main crate (crate-model/grid_crate.py builds that one), with
its name on the ground in front of it and loose copies of its pieces behind it, one the right way up and one
turned over. Run it again and it rebuilds its own collections.

    blender --python crate-model/prototypes.py
"""
import json
import runpy
from pathlib import Path

import bpy
from mathutils import Vector

crate = runpy.run_path(str(Path(__file__).with_name("grid_crate.py")))
IN, MM, BOX = crate["IN"], crate["MM"], crate["BOX"]
ROW_Y = 2000.0  # mm north of the main crate's centre
GAP = 400.0     # mm between crates


def plan(inside, grid, parts=(), part_id=None):
    """A pack plan for one box: inside size in inches, slides by groove, parts."""
    return {"partId": part_id, "units": {"length": "in", "mass": "kg"},
            "boxes": [{"box": 1, "boxType": "prototype", "insideSize": inside,
                       "layout": {"pitch": 4, "grid": grid, "parts": list(parts)}}]}


def short(piece, wall):
    return {"piece": piece, "from": wall}


# Where an 88 mm shaft rides in the V cradle: the bottom of the V, plus how high a round part sits in a square
# V, less the model's own axis height (it stands on its widest collar, 172 mm across).
SHAFT_LIFT = (6 - 2.5) * IN + 44 * 2 ** 0.5 - 86

PROTOTYPES = [
    # Nothing was held down, and stack heights didn't add up. Here every stack reaches the lid: 6 + 6, or
    # 4 + 6 + a 2 in filler. Stacks that cross have their layers at the same heights, corner pocket included.
    dict(name="P1 Lid and fillers", lid=True, plan=plan([32, 32, 12], {
        "x": {"4": [short("d6-4f", "N"), short("d6-4", "N")], "6": ["d4f", "d6f", "s2"]},
        "y": {"4": [short("d6-4f", "W"), short("d6-4", "W")], "6": ["d4f", "d6f", "s2"]},
    })),
    # Bays come in 4 in steps and parts don't, and nothing stopped a part lifting or a tall one tipping over
    # low dividers. Folding wedges and packers close what is left over on the two sides away from the walls.
    # A bar in groove x3's wall slots is pushed down onto the bracket's upright (turned 180 to bring it under
    # that groove) and screwed through the walls.
    dict(name="P2 Wedges and bar", plan=plan([24, 24, 12], {"x": {"4": "d6"}, "y": {"3": "d6"}}, [
        {"cell": [0, 0], "cells": [4, 3], "rotationDeg": 180, "wedges": {"E": "w4", "S": "w4"}, "bars": {"x3": "b1.5"}},
    ], "PART-001")),
    # Grooves cut both ways weaken a single floor sheet. Here the floor is left uncut and the grooves are
    # the gaps in a thin second sheet on top of it. The box is a low one so the floor shows.
    dict(name="P3 Two-layer floor", floor_layers=2, plan=plan([24, 24, 6], {"x": {"3": "d6"}, "y": {"3": "d4"}})),
    # A shaft could slide endwise, and round cuts need a piece per diameter. V cradles under the 88 mm body
    # (the grooves between them land on collars), hold-downs stacked up to the lid, and wedges at the free end.
    dict(name="P4 Shaft on V cradles", lid=True, plan=plan([64, 16, 12], {
        "x": {k: ["v6f", "hv6-88"] for k in ("5", "10", "15")},
        "y": {},
    }, [{"cell": [0, 0], "cells": [16, 4], "rotationDeg": 0, "wedges": {"W": "w8"}, "lift": SHAFT_LIFT}], "PART-002")),
]


def label(text, coll, at):
    curve = bpy.data.curves.new(text, "FONT")
    curve.body, curve.size = text, 0.1
    ob = bpy.data.objects.new(text, curve)
    ob.location = at
    coll.objects.link(ob)


def build_all():
    out, spans = {}, []
    for i, p in enumerate(PROTOTYPES, 1):
        options = {k: v for k, v in p.items() if k not in ("name", "plan")}
        result = crate["build"](p["plan"], name=p["name"], origin=(0, ROW_Y), loose="N", tag=f"P{i} ", **options)
        out[p["name"]] = {k: result.get(k) for k in ("inside_mm", "pick_list", "loose_copies", "parts", "warnings")}
    # Set them out west to east by what each covers on the ground: its loose copies can reach wider than its box.
    bpy.context.view_layer.update()  # matrix_world is stale until then
    for p in PROTOTYPES:
        obs = bpy.data.collections[p["name"]].all_objects
        xs = [(ob.matrix_world @ Vector(corner)).x for ob in obs for corner in ob.bound_box]
        spans.append((obs, min(xs), max(xs)))
    x = -(sum(b - a for _, a, b in spans) + GAP * MM * (len(spans) - 1)) / 2
    for p, (obs, a, b) in zip(PROTOTYPES, spans):
        for ob in obs:
            ob.location.x += x - a
        long, wide = (v * IN + 2 * (BOX["cleat_t"] + BOX["wall_t"]) for v in p["plan"]["boxes"][0]["insideSize"][:2])
        label(p["name"], bpy.data.collections[p["name"]], (x - a - long / 2 * MM, (ROW_Y - wide / 2 - 250) * MM, 0))
        x += b - a + GAP * MM
    return out


if __name__ == "__main__":
    print(json.dumps(build_all(), indent=2))
