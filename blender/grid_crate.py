"""Slotted-grid crate prototype for Blender.

Builds a stock box with slotted walls and a grooved floor, and the slides a pack plan puts in its grooves: dividers and cradles
in different heights and materials, with round cuts for pipes. Change BOX, PIECES or PLAN and run it again:
it deletes its own "Grid crate" collection and rebuilds.

    blender --python blender/grid_crate.py

Numbers here are millimetres; Blender's scene is metres. The crate is centred on x = y = 0 and stands on
z = 0. West is -x and north is +y, so the plan's cell [0, 0] is the corner at -x, +y.
"""
import json
import math
from collections import Counter
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

IN = 25.4
MM = 0.001
ARC = 16  # straight segments in a half-round cut
EXPLODE = 0  # view only: lift each stacked slide this far (mm) so its joint shows; 0 seats the stacks
ROW_GAP = 12 * IN  # view only: spacing of the loose copies set out beside the box
LID_LIFT = 6 * IN  # view only: a lid is drawn this far above the box so the inside shows
PARTS_DIR = Path(__file__).resolve().parent.parent.joinpath(
    "Hadrian Shipping Crate Designer", "Hadrian Shipping Crate Designer", "Sample Parts")

# How the stock box is built. Board, slot and cleat sizes are from the joint blueprint; the rest are placeholders.
BOX = dict(
    board_t=0.75 * IN,       # every slide, whatever its material
    slot_w=0.75 * IN + 1.0,  # 0.5 mm clearance each side of a board
    cleat_t=0.5 * IN,        # strip thickness = how deep a board end sits in its slot
    end_gap=0.5,             # between a board end and the plywood
    tongue=(0.25 * IN, 0.25 * IN),  # placeholder: the tongue under every slide, across the board and high;
                                    # the grooves in the floor and on top of a stacking slide are the same size
    wall_t=0.5 * IN,         # placeholder: plywood walls
    floor_t=0.75 * IN,       # placeholder: plywood floor
    lid_t=0.75 * IN,         # placeholder: plywood lid
    skid=89.0,               # placeholder: 4x4, actual size
    skid_span=600.0,         # placeholder: most space allowed between skids
    max_play=3.0,            # placeholder: a part that can move more than this gets a warning
)

# Piece catalog (placeholder ids and sizes). A slide is cut to the box it goes in, so its length isn't listed,
# unless it has cells: a short slide that reaches that many cells out from a wall and ends in a free end.
# cut: cuts for pipes. d = width, depth = how far in from the edge, every = one cut per this many cells,
# side = the edge they are cut from (top unless given), shape = "round" (unless given) or "vee".
PIECES = {
    "d4": dict(material="wood", height=4 * IN),
    "d12": dict(material="wood", height=12 * IN),
    "d6-4": dict(material="wood", height=6 * IN, cells=4),  # short: 4 cells out from a wall
    # Every slide has a tongue under its bottom edge. It sits in a floor groove, or in the groove along the
    # top edge of a slide made to carry another: those are the "f" (female) ones.
    "c6-2f": dict(material="wood", height=6 * IN, top="groove", cut=dict(d=2 * IN, depth=1 * IN, every=1)),
    "h6-2": dict(material="wood", height=6 * IN, cut=dict(d=2 * IN, depth=1 * IN, every=1, side="bottom")),
    # cut a tongue deeper than the pipe, so the tongue of the slide above comes down onto the pipe
    "c6-3.5f": dict(material="wood", height=6 * IN, top="groove", cut=dict(d=3.5 * IN, depth=3.5 * IN + BOX["tongue"][1], every=2)),
    "d6": dict(material="wood", height=6 * IN),
    "fc6-3.5": dict(material="foam", height=6 * IN, cut=dict(d=3.5 * IN, depth=3.5 * IN, every=2)),
    "k2": dict(material="wood", size=(2 * IN, 2 * IN, 4 * IN)),  # block: across the gap, along the part, high

    # ---- stock used by the prototype crates in blender/prototypes.py ----
    "d4f": dict(material="wood", height=4 * IN, top="groove"),
    "d6f": dict(material="wood", height=6 * IN, top="groove"),
    "d6-4f": dict(material="wood", height=6 * IN, cells=4, top="groove"),
    "s2": dict(material="wood", height=2 * IN),  # filler: brings a stack up to the lid
    # V cradle: one cut seats a round part of any size, at a height that depends on the size. The hold-down that
    # stacks on it is cut for one size (here 88 mm), so that it is tight on the part when it is down on the cradle.
    "v6f": dict(material="wood", height=6 * IN, top="groove", cut=dict(shape="vee", d=5 * IN, depth=2.5 * IN, every=4)),
    "hv6-88": dict(material="wood", height=6 * IN,
                   cut=dict(shape="vee", d=2 * (88 * math.sqrt(2) - 2.5 * IN), depth=88 * math.sqrt(2) - 2.5 * IN, every=4, side="bottom")),
    # Folding wedges (long, thin end, thick end), standing `high` on the floor: a pair driven past each other
    # closes any gap from 3/4 to 1 in. The gap can't be narrower than one wedge's thick end, and at its widest
    # the two lie side by side. Packing behind them, in 1/8 in steps, makes up the rest of a wider gap.
    "w4": dict(wedge=(6 * IN, 0.25 * IN, 0.75 * IN), high=4 * IN, packer=0.125 * IN),
    "w8": dict(wedge=(6 * IN, 0.25 * IN, 0.75 * IN), high=8 * IN, packer=0.125 * IN),
    # Hold-down bar: a slide with no tongue. It drops into a groove's two wall slots, is pushed down onto the
    # part, and takes a screw through each wall into its ends. The slots are full height, so it fits any part.
    "b1.5": dict(material="wood", bar=1.5 * IN),
}

# Pack plan, in the shape process.md section 7 defines, with two additions: a groove can hold a stack of
# slides, listed bottom to top, and a short slide is written {"piece": id, "from": the wall it starts at}.
# The pick list and warnings are worked out here, so they aren't typed in.
PLAN = {
    "partId": None,
    "units": {"length": "in", "mass": "kg"},
    "boxes": [{
        "box": 1,
        "boxType": "B64",
        "insideSize": [64, 32, 12],
        "layout": {
            "pitch": 4,
            "grid": {
                "x": {  # slides across the box, by groove counted from the west wall
                    "4": {"piece": "d6-4", "from": "N"},  # corner pocket: one side, out from the north wall
                    "6": ["c6-2f", "h6-2"],   # cradle with a hold-down locked on top: together they ring a 2 in pipe
                    "8": "d12",               # full-height partition
                    "10": ["c6-3.5f", "d6"],  # open cradle closed by a plain half-height slide
                    "12": "fc6-3.5",          # a foam cradle, not a stacking one
                    "14": ["c6-3.5f", "d6"],
                },
                "y": {  # slides along the box, by groove counted from the north wall
                    "4": {"piece": "d6-4", "from": "W"},  # corner pocket: the other side, out from the west wall
                    "6": "d4",
                },
            },
            "parts": [],  # e.g. {"cell": [0, 0], "cells": [5, 5], "rotationDeg": 0, "blocks": {"E": "k2"}}
        },
    }],
}

COLORS = {
    "ply": ("Crate plywood", (0.80, 0.68, 0.48)),
    "cleat": ("Crate cleat", (0.60, 0.48, 0.32)),
    "skid": ("Crate skid", (0.42, 0.31, 0.21)),
    "wood": ("Slide wood", (0.85, 0.48, 0.20)),
    "foam": ("Slide foam", (0.30, 0.38, 0.48)),
    "block": ("Crate block", (0.92, 0.72, 0.45)),
    "wedge": ("Crate wedge", (0.72, 0.28, 0.22)),
    "part": ("Crate part", (0.45, 0.55, 0.62)),
}


def material(key):
    name, rgb = COLORS[key]
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1.0)
    return mat


def finish(name, bm, coll, color, at=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material(color))
    ob = bpy.data.objects.new(coll.get("tag", "") + name, mesh)  # the tag tells one crate's objects from another's
    ob.location = Vector(at) * MM
    coll.objects.link(ob)
    return ob


def prism(name, points, height, coll, color, at):
    """A flat shape seen from above, (x, y) points in mm measured from `at`, standing `height` tall."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new((x * MM, y * MM, 0)) for x, y in points])
    made = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
    bmesh.ops.translate(bm, vec=(0, 0, height * MM), verts=[g for g in made if isinstance(g, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(name, bm, coll, color, at)


def solid(name, boxes, coll, color, at=(0, 0, 0)):
    """One object made of axis-aligned boxes. Each box is (size, centre) in mm, measured from `at`."""
    bm = bmesh.new()
    for size, centre in boxes:
        verts = bmesh.ops.create_cube(bm, size=1.0)["verts"]
        bmesh.ops.scale(bm, vec=Vector(size) * MM, verts=verts)
        bmesh.ops.translate(bm, vec=Vector(centre) * MM, verts=verts)
    return finish(name, bm, coll, color, at)


def outline(name, length, height, cuts, bottom, top):
    """The side view of a slide, as a closed loop of (along, up) points.

    bottom / top = how far that edge is moved into the board (negative = outwards). The middle layer of a
    stacking slide uses this for the groove in its top edge or the tongue under its bottom edge.
    """
    edges = {"bottom": [], "top": []}  # each edge's cuts, drawn as if cut up from the bottom, left to right
    moved = {"bottom": bottom, "top": top}
    lapped = {}  # (edge, end) -> how much of that corner a slot running off the board's end takes: a corner lap
    for side, pts in edges.items():
        end = -length / 2
        for pos, _, shape, w, depth in sorted(c for c in cuts if c[1] == side):
            a, b, slot = pos - w / 2, pos + w / 2, shape == "slot"
            deep = depth - moved[side]  # the same cut, measured from the moved edge
            assert (a > end or slot and end == -length / 2 < b) and (b < length / 2 or slot and a < length / 2) \
                and (0 if slot else w / 2) <= depth < height, \
                f"{name}: a cut overlaps another cut or the board's end, or is deeper than the board."
            end = b
            if deep <= 0:  # a slot no deeper than the tongue: it is cut in the tongue's layer, not in this one
                continue
            if slot and a <= -length / 2:
                lapped[side, 0] = deep
                pts += [(b, deep), (b, 0)]
            elif slot and b >= length / 2:
                lapped[side, 1] = deep
                pts += [(a, 0), (a, deep)]
            elif shape == "round":
                r = w / 2
                centre = deep - r                      # below the edge; negative = the edge crosses the circle
                a0 = math.asin(max(0.0, -centre) / r)  # where the circle meets the edge
                pts.append((pos - r * math.cos(a0), 0))
                pts += [(pos - r * math.cos(a), centre + r * math.sin(a))
                        for a in (a0 + (math.pi - 2 * a0) * i / ARC for i in range(ARC + 1))]
                pts.append((pos + r * math.cos(a0), 0))
            elif shape == "vee":  # straight sides down to a point; narrower or wider where this layer's edge is moved
                half = w / 2 * deep / depth
                pts += [(pos - half, 0), (pos, deep), (pos + half, 0)]
            else:
                pts += [(a, 0), (a, deep), (b, deep), (b, 0)]
    lo, hi = bottom, height - top
    corner = lambda side, i: lapped.get((side, i), 0)
    loop = [(-length / 2, lo + corner("bottom", 0))] + [(u, lo + v) for u, v in edges["bottom"]]
    loop += [(length / 2, lo + corner("bottom", 1)), (length / 2, hi - corner("top", 1))]
    loop += [(u, hi - v) for u, v in reversed(edges["top"])] + [(-length / 2, hi - corner("top", 0))]
    return [p for i, p in enumerate(loop) if math.dist(p, loop[i - 1]) > 1e-6]  # a cut can repeat a point


def board(name, piece, length, along, at, cuts, coll):
    """A slide standing on edge, its bottom centre at `at`, running along 'x' or 'y'.

    cuts = [(distance from the board's centre, 'top' | 'bottom', 'slot' | 'round', width, depth)].
    A slot is where another board crosses. A round cut holds a pipe: straight sides and a half-round end.
    A vee cut seats a round part of any size on its two straight sides.
    A slot that runs off the board's end takes that corner off: the lap where two slides meet at a corner.
    It is built in three layers through its thickness, so the middle one can carry the tongue under the
    bottom edge, which every slide has, and the groove in the top edge (piece top="groove").
    """
    height, t = piece["height"], BOX["board_t"]
    tw, th = BOX["tongue"]
    top = th if piece.get("top") == "groove" else 0
    # shortcut: tongue and groove are drawn the same size; widen the grooves when the fit matters.
    bm = bmesh.new()
    for y0, y1, lo, hi in ((-t / 2, -tw / 2, 0, 0), (-tw / 2, tw / 2, -th, top), (tw / 2, t / 2, 0, 0)):
        face = bm.faces.new([bm.verts.new((u * MM, y0 * MM, v * MM)) for u, v in outline(name, length, height, cuts, lo, hi)])
        made = bmesh.ops.extrude_face_region(bm, geom=[face])["geom"]
        bmesh.ops.translate(bm, vec=(0, (y1 - y0) * MM, 0), verts=[g for g in made if isinstance(g, bmesh.types.BMVert)])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    ob = finish(name, bm, coll, piece["material"], at)
    if along == "y":
        ob.rotation_euler.z = math.radians(90)
    return ob


def load_part(path, name, z_up):
    """Import a GLB as one mesh: upright, standing on z = 0, centred in x and y. Returns (mesh, size in mm)."""
    before = {kind: {d.name for d in getattr(bpy.data, kind)} for kind in ("objects", "meshes", "materials")}
    windows = bpy.context.window_manager.windows
    override = {"window": windows[0]} if windows and not bpy.context.window else {}
    with bpy.context.temp_override(**override):
        bpy.ops.import_scene.gltf(filepath=str(path))
    bpy.context.view_layer.update()

    # glTF means +Y up, and Blender's importer turns that into its own +Z up. A file whose vertices are already
    # Z up comes out lying on its back, so turn it back. Measure from the vertices, never from the origin.
    upright = Matrix.Rotation(math.radians(-90), 4, "X") if z_up else Matrix.Identity(4)
    bm = bmesh.new()
    for ob in bpy.data.objects:
        if ob.name not in before["objects"] and ob.type == "MESH":
            copy = ob.data.copy()
            copy.transform(upright @ ob.matrix_world)
            bm.from_mesh(copy)
            bpy.data.meshes.remove(copy)
    assert bm.verts, f"{path.name} has no mesh in it"
    lo = Vector([min(v.co[i] for v in bm.verts) for i in range(3)])
    hi = Vector([max(v.co[i] for v in bm.verts) for i in range(3)])
    bmesh.ops.translate(bm, vec=(-(lo.x + hi.x) / 2, -(lo.y + hi.y) / 2, -lo.z), verts=bm.verts)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(material("part"))

    for kind in ("objects", "meshes", "materials"):  # drop what the importer made; the merged mesh replaces it
        for d in list(getattr(bpy.data, kind)):
            if d.name not in before[kind] and d != mesh:
                getattr(bpy.data, kind).remove(d)
    return mesh, [(hi[i] - lo[i]) / MM for i in range(3)]


def fresh_collection(name, tag=""):
    old = bpy.data.collections.get(name)
    if old:
        for ob in list(old.all_objects):
            data = ob.data
            bpy.data.objects.remove(ob)
            if data and data.users == 0:
                bpy.data.batch_remove([data])  # a mesh, or the text of a label
        for child in list(old.children_recursive):
            bpy.data.collections.remove(child)
        bpy.data.collections.remove(old)
    root = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(root)
    kids = {"root": root}
    for kid in ("Box", "Pieces", "Parts", "Loose copies"):
        kids[kid] = bpy.data.collections.new(kid)
        kids[kid]["tag"] = tag
        root.children.link(kids[kid])
    return kids


def build(plan=None, name="Grid crate", origin=(0, 0), loose=True, tag="", lid=False, floor_layers=1):
    """Draw a pack plan's box in its own collection, centred on `origin` (mm). Returns sizes, pick list, warnings.

    tag goes in front of every object's name, to tell one crate's objects from another's. lid adds a lid and
    the rule that slides and parts must reach it. floor_layers=2 puts the grooves in a second sheet, on top of
    an uncut floor. loose=False leaves out the loose copies, and loose="N" sets them out north of the box.
    """
    plan = plan or PLAN
    # shortcut: draws the first box only; loop over plan["boxes"] and offset each one when a plan has more.
    box = plan["boxes"][0]
    lay = box["layout"]
    unit = IN if plan["units"]["length"] == "in" else 1.0
    P = lay["pitch"] * unit
    L, W, H = (v * unit for v in box["insideSize"])  # clear space between the cleat faces
    nx, ny = round(L / P), round(W / P)
    assert abs(nx * P - L) < 1e-6 and abs(ny * P - W) < 1e-6, "The inside must be a whole number of cells."

    t, s, e = BOX["board_t"], BOX["slot_w"], BOX["cleat_t"]
    wall, floor, skid = BOX["wall_t"], BOX["floor_t"], BOX["skid"]
    gw, gd = BOX["tongue"]  # the floor grooves are the size of the tongue
    Lout, Wout = L + 2 * (e + wall), W + 2 * (e + wall)
    z0 = skid + floor + (gd if floor_layers == 2 else 0)  # top of the floor
    zc = z0 + H / 2
    line_x = lambda k: -L / 2 + k * P  # grid line k from the west wall
    line_y = lambda k: W / 2 - k * P   # grid line k from the north wall

    def runs(axis):
        """Groove number -> (piece ids bottom to top, low end, high end, middle of its cells, cell count,
        the crossing groove its free end stops at). Ends are measured along the slide from the box's middle."""
        half, n, line = (W / 2, ny, line_y) if axis == "x" else (L / 2, nx, line_x)
        out = {}
        for k, v in lay["grid"][axis].items():
            stack = [{"piece": i} if isinstance(i, str) else i for i in (v if isinstance(v, list) else [v])]
            ids = [entry["piece"] for entry in stack]
            cells, start = PIECES[ids[0]].get("cells"), stack[0].get("from")
            assert all((PIECES[i].get("cells"), entry.get("from")) == (cells, start) for i, entry in zip(ids, stack)), \
                f"Groove {axis}{k}: slides stacked in one groove must be the same length and start at the same wall."
            lo, hi, mid, stop = -half - e + BOX["end_gap"], half + e - BOX["end_gap"], 0.0, None  # an end in each wall slot
            if cells:
                # shortcut: a short slide starts at a wall, one to a groove; add slides with two free ends,
                # and two in one groove, when a layout needs a pocket away from the walls.
                assert 0 < cells < n and start in (("N", "S") if axis == "x" else ("W", "E")), \
                    f"Groove {axis}{k}: {ids[0]} is a short slide; give it 'from' a wall it can reach and fewer cells than the box."
                stop = cells if start in ("N", "W") else n - cells  # grooves count from the north and west walls
                free = line(stop) + t / 2 * (-1 if start in ("N", "E") else 1)  # flush with the far face of the slide it meets
                lo, hi = (free, hi) if start in ("N", "E") else (lo, free)
                mid = (line(stop) + half * (1 if start in ("N", "E") else -1)) / 2
            else:
                assert start is None, f"Groove {axis}{k}: {ids[0]} runs wall to wall, so it takes no 'from'."
            out[int(k)] = (ids, lo, hi, mid, cells or n, stop)
        return out

    gx, gy = runs("x"), runs("y")
    assert all(0 < k < nx for k in gx) and all(0 < k < ny for k in gy), "A groove number is outside the box."

    def crossings(axis, k):  # the grooves of the other axis whose slides reach this one, and that this one reaches
        mine, others, here, line = (gx, gy, line_x, line_y) if axis == "x" else (gy, gx, line_y, line_x)
        return [j for j, run in others.items() if mine[k][1] < line(j) < mine[k][2] and run[1] < here(k) < run[2]]

    warnings, picks = [], Counter()
    samples = {}  # one of each distinct piece as cut for this layout: key -> (object, its height)
    c = fresh_collection(name, tag)

    # ---- the box: skids, grooved floor, plywood walls, and cleat strips that leave a slot at every grid line ----
    n_skids = max(2, 1 + math.ceil((Wout - skid) / BOX["skid_span"]))
    for i in range(n_skids):
        y = -Wout / 2 + skid / 2 + i * (Wout - skid) / (n_skids - 1)
        solid(f"Skid {i + 1}", [((Lout, skid, skid), (0, y, skid / 2))], c["Box"], "skid")

    def strips(lines, lo, hi, gap=s):  # the wood between slots or grooves, as (start, end)
        edges = [lo] + [v for k in lines for v in sorted((k - gap / 2, k + gap / 2))] + [hi]
        return list(zip(edges[::2], edges[1::2]))

    lines_x, lines_y = [line_x(k) for k in range(1, nx)], sorted(line_y(k) for k in range(1, ny))
    # The floor has a groove along every grid line, both ways, for the tongue under a slide: it stops the slide
    # moving sideways anywhere along its length. They are saw cuts right across the sheet, so the floor is drawn
    # as the wood under the grooves plus the pads between them. With two layers the cuts go right through a
    # thin top sheet, and the floor under it stays whole.
    pads = [((b - a, d - c0, gd), ((a + b) / 2, (c0 + d) / 2, z0 - gd / 2))
            for a, b in strips(lines_x, -Lout / 2, Lout / 2, gw) for c0, d in strips(lines_y, -Wout / 2, Wout / 2, gw)]
    under = floor if floor_layers == 2 else floor - gd
    solid("Floor", [((Lout, Wout, under), (0, 0, skid + under / 2))] + ([] if floor_layers == 2 else pads), c["Box"], "ply")
    if floor_layers == 2:
        solid("Floor grid", pads, c["Box"], "cleat")
    if lid:
        at = (0, 0, z0 + H + LID_LIFT + BOX["lid_t"] / 2)
        solid("Lid", [((Lout, Wout, BOX["lid_t"]), at)], c["Box"], "ply").display_type = "WIRE"  # view only: see through it

    x_strips = strips(lines_x, -L / 2 - e, L / 2 + e)  # these fill the corners too
    y_strips = strips(lines_y, -W / 2, W / 2)
    for name, sign in (("N", 1), ("S", -1)):
        y = sign * (W / 2 + e)
        solid(f"Wall {name}", [((Lout, wall, H), (0, y + sign * wall / 2, zc))], c["Box"], "ply")
        solid(f"Cleats {name}", [((b - a, e, H), ((a + b) / 2, y - sign * e / 2, zc)) for a, b in x_strips], c["Box"], "cleat")
    for name, sign in (("E", 1), ("W", -1)):
        x = sign * (L / 2 + e)
        solid(f"Wall {name}", [((wall, W + 2 * e, H), (x + sign * wall / 2, 0, zc))], c["Box"], "ply")
        solid(f"Cleats {name}", [((e, b - a, H), (x - sign * e / 2, (a + b) / 2, zc)) for a, b in y_strips], c["Box"], "cleat")

    # ---- slides: an end in a wall slot, half-lapped where they cross or meet at a corner ----
    def pipe_cuts(piece, cells, shift):  # one cut in the middle of every `every` cells
        cut = piece.get("cut")
        if not cut:
            return []
        step = cut["every"] * P
        return [(shift - cells * P / 2 + (i + 0.5) * step, cut.get("side", "top"), cut.get("shape", "round"), cut["d"], cut["depth"])
                for i in range(cells // cut["every"])]

    def layers(run):  # a stack as ({how high each slide's bottom edge is: that slide's height}, the stack's height)
        out, z = {}, 0.0
        for pid in run[0]:
            out[round(z, 3)] = PIECES[pid]["height"]
            z += PIECES[pid]["height"]
        return out, z

    lengths = {"across": W + 2 * e - 2 * BOX["end_gap"], "along": L + 2 * e - 2 * BOX["end_gap"]}  # wall to wall
    # Cut positions are measured from the board's own centre, which a short slide has off the box's middle.
    # Slides across the box (grid.x) are notched from the bottom and drop onto the lengthwise ones (grid.y),
    # which are notched from the top. Stacks that cross need their layers at the same heights, so that every
    # layer laps the way the one on the floor does.
    for axis, mine, others, here, line in (("x", gx, gy, line_x, line_y), ("y", gy, gx, line_y, line_x)):
        for k, (ids, lo, hi, mid, cells, stop) in mine.items():
            centre, met, other_axis = (lo + hi) / 2, crossings(axis, k), "y" if axis == "x" else "x"
            if stop is not None:
                lengths[ids[0]] = hi - lo
                if stop not in met:
                    warnings.append(f"Groove {axis}{k}: the free end of {ids[0]} isn't held: no slide crosses it at {other_axis}{stop}.")
            z = 0.0
            for level, pid in enumerate(ids):
                piece = PIECES[pid]
                h = piece["height"]
                if level and PIECES[ids[level - 1]].get("top") != "groove":
                    warnings.append(f"Groove {axis}{k}: {pid} can't sit on {ids[level - 1]}: its tongue needs a groove in the top of the slide under it.")
                cuts = pipe_cuts(piece, cells, mid - centre)
                for j in met:
                    theirs, top = layers(others[j])
                    at, other = line(j) - centre, theirs.get(round(z, 3))
                    if (axis == "y" or other is None) and round(z, 3) in {round(a + b, 3) for a, b in theirs.items()}:
                        cuts.append((at, "bottom", "slot", s, 0.0))  # it lands on a slide of the other stack: its tongue stops short of that one
                    if other is None:
                        assert z >= top - 1e-6, \
                            f"Groove {axis}{k}: {pid} starts partway up a slide in {other_axis}{j}: stacks that cross need their layers at the same heights."
                        continue
                    lap = min(h, other) / 2  # how much of the lengthwise slide is left under the crossing
                    if axis == "x":
                        cuts.append((at, "bottom", "slot", s, lap))
                    else:
                        cuts.append((at, "top", "slot", s, h - lap))
                        if lap < h / 2 - 1e-6:
                            warnings.append(f"y{k} is taller than x{j}: the crossing leaves only {lap:.0f} mm of it.")
                place = (here(k), centre) if axis == "x" else (centre, here(k))
                ob = board(f"{pid} {axis}{k}", piece, hi - lo, other_axis, (*place, z0 + z + level * EXPLODE), cuts, c["Pieces"])
                samples.setdefault((pid, axis, tuple(cuts)), (ob, h))
                picks[pid] += 1
                z += h
            if z > H + 1e-6:
                warnings.append(f"Groove {axis}{k}: the stack is {z:.0f} mm tall and the box is {H:.0f} mm inside.")
            elif lid and z < H - 1e-6:
                warnings.append(f"Groove {axis}{k}: the stack stops {H - z:.0f} mm short of the lid, so nothing holds it down.")

    result = {
        "inside_mm": [round(v, 1) for v in (L, W, H)],
        "outside_mm": [round(Lout, 1), round(Wout, 1), round(z0 + H, 1)],
        "cells": [nx, ny],
        "slide_length_mm": {key: round(v, 1) for key, v in lengths.items()},
    }

    # ---- parts and the blocks that take up their slack ----
    if lay["parts"]:
        meta = json.loads((PARTS_DIR / "parts.json").read_text())
        info = next(p for p in meta["parts"] if p["id"] == plan["partId"])
        mesh, size = load_part(PARTS_DIR / info["model"], info["id"], "Z up" in meta["coordinate_system"])
        if max(abs(a - b) for a, b in zip(size, info["dimensions_mm"])) > 1:
            warnings.append(f"Model measures {[round(v) for v in size]} mm, not the {info['dimensions_mm']} entered: check units and up-axis.")
        if size[2] > H:
            warnings.append(f"The part is {size[2]:.0f} mm tall and the box is {H:.0f} mm inside.")
        result["part_size_mm"], result["parts"] = [round(v, 1) for v in size], []

    # A part entry can also have "wedges": {side: wedge id}, which close whatever the blocks leave on that side,
    # "bars": {groove: bar id}, which hold it down, and "lift": how far above the floor it sits when it rests
    # in cradle cuts, not on the floor.
    for n, part in enumerate(lay["parts"], 1):
        (cx, cy), (cw, cd), blocks = part["cell"], part["cells"], part.get("blocks", {})
        wedges, bars, lift = part.get("wedges", {}), part.get("bars", {}), part.get("lift", 0)
        pushed = {**blocks, **wedges}
        sx, sy = (size[1], size[0]) if part["rotationDeg"] % 180 else (size[0], size[1])
        # the bay: grid lines, stepped back half a board where a board sits in that groove
        # shortcut: takes a slide in a groove to run the whole way; check its reach before placing parts beside short slides.
        west = line_x(cx) + (t / 2 if cx in gx else 0)
        east = line_x(cx + cw) - (t / 2 if cx + cw in gx else 0)
        north = line_y(cy) - (t / 2 if cy in gy else 0)
        south = line_y(cy + cd) + (t / 2 if cy + cd in gy else 0)
        slack = (east - west - sx, north - south - sy)
        assert min(slack) >= 0, f"Part {n} is {sx:.0f} x {sy:.0f} mm and its bay is {east - west:.0f} x {north - south:.0f} mm."
        # a block or wedges on one side push the part against the other side; otherwise it sits in the middle
        px = west + sx / 2 if "E" in pushed and "W" not in pushed else east - sx / 2 if "W" in pushed and "E" not in pushed else (west + east) / 2
        py = north - sy / 2 if "S" in pushed and "N" not in pushed else south + sy / 2 if "N" in pushed and "S" not in pushed else (north + south) / 2
        ob = bpy.data.objects.new(f"{tag}{info['id']} #{n}", mesh)
        ob.location = Vector((px, py, z0 + lift)) * MM
        ob.rotation_euler.z = math.radians(part["rotationDeg"])
        c["Parts"].objects.link(ob)
        top = lift + size[2]
        if lift and top > H + 1e-6:
            warnings.append(f"Part {n} reaches {top:.0f} mm above the floor and the box is {H:.0f} mm inside.")
        # shortcut: a part up in cradles is taken to be held by the hold-downs stacked on them; check their cuts against it when that matters.
        if not (lift or bars or lid and H - top <= BOX["max_play"]):
            warnings.append(f"Part {n}: nothing holds it down: give it a bar across its top, or a lid it reaches.")
        for groove, bid in bars.items():
            axis, k, high = groove[0], int(groove[1:]), PIECES[bid]["bar"]
            mine, others, here, lo, hi = (gx, gy, line_x(k), px - sx / 2, px + sx / 2) if axis == "x" else (gy, gx, line_y(k), py - sy / 2, py + sy / 2)
            if not lo + t / 2 <= here <= hi - t / 2:
                warnings.append(f"Part {n}: the bar in {groove} isn't over the part.")
            hit = [f"{axis}{k}"] * (k in mine) + [f"{'y' if axis == 'x' else 'x'}{j}" for j, run in others.items() if layers(run)[1] > top + 1e-6]
            if hit:
                warnings.append(f"Part {n}: the bar in {groove} runs into the slides in {', '.join(hit)}.")
            if top + high > H + 1e-6:
                warnings.append(f"Part {n}: the bar in {groove} stands {top + high - H:.0f} mm above the box.")
            # shortcut: takes the part's top to be level under the bar; check where it bears when the part isn't a plain block.
            ob = solid(f"{bid} {groove} on #{n}", [((lengths["across" if axis == "x" else "along"], t, high), (0, 0, high / 2))],
                       c["Pieces"], "wood", (here, 0, z0 + top) if axis == "x" else (0, here, z0 + top))
            ob.rotation_euler.z = math.radians(90 if axis == "x" else 0)
            samples.setdefault((bid, axis), (ob, high))
            picks[bid] += 1

        play = list(slack)
        side_of = {"E": (1, 0), "W": (-1, 0), "N": (0, 1), "S": (0, -1)}
        for side, pid in blocks.items():
            gap, run, high = PIECES[pid]["size"]
            dx, dy = side_of[side]
            at = (px + dx * (sx + gap) / 2, py + dy * (sy + gap) / 2, z0)
            ob = solid(f"{pid} #{n}{side}", [((gap, run, high) if dx else (run, gap, high), (0, 0, high / 2))], c["Pieces"], "block", at)
            samples.setdefault((pid,), (ob, high))
            picks[pid] += 1
            play[0 if dx else 1] -= gap
        for side, wid in wedges.items():
            # Packers against the bay's edge bring the gap into the range of a pair of wedges; the two are then
            # driven past each other until they are tight, and nailed. Drawn as (along the part's side, out from it).
            (length, thin, thick), high, packer = PIECES[wid]["wedge"], PIECES[wid]["high"], PIECES[wid]["packer"]
            dx, dy = side_of[side]
            gap = play[0 if dx else 1]
            # The pair can't be thinner than one wedge's thick end, or than where the two lap half their length.
            # Pack the gap down to half a step above that, so the pair can be driven tighter or eased off.
            least = max(thick, (thick + 3 * thin) / 2)
            packers = max(0, math.floor((gap - least) / packer - 0.5 + 1e-9))
            pair = gap - packers * packer  # what the two wedges make up between them
            apart = (thin + thick - pair) * length / (thick - thin)  # how far they are driven past each other
            mid, room = ((north + south) / 2 - py, north - south) if dx else ((west + east) / 2 - px, east - west)
            if not least - 1e-6 <= pair <= thin + thick or length + apart > room:
                warnings.append(f"Part {n}: a pair of {wid} wedges doesn't fit the {gap:.1f} mm gap on side {side}.")
                continue
            # Each is drawn as (along the part's side, out from it), then turned to face out from that side and
            # set down measured from the middle of the bay's side. The two wedges are the same piece: b is a
            # turned end for end, with its flat face against the packing.
            turn = math.atan2(-dx, dy)
            base = Vector((px + dx * sx / 2 + (0 if dx else mid), py + dy * sy / 2 + (mid if dx else 0)))
            wedge = [(-length / 2, 0), (length / 2, 0), (length / 2, thick), (-length / 2, thin)]
            shapes = {f"{wid} #{n}{side} a": (wedge, (apart / 2, 0), 0), f"{wid} #{n}{side} b": (wedge, (-apart / 2, pair), math.pi)}
            if packers:
                shapes[f"{wid} packing #{n}{side}"] = ([(-length / 2, 0), (length / 2, 0), (length / 2, gap - pair), (-length / 2, gap - pair)], (0, pair), 0)
                picks[f"packing {packers * packer / IN:g} in"] += 1
            for shape, (pts, spot, flip) in shapes.items():
                packing = "packing" in shape
                ob = prism(shape, pts, high, c["Pieces"], "block" if packing else "wedge", (*(base + Matrix.Rotation(turn, 2) @ Vector(spot)), z0))
                ob.rotation_euler.z = turn + flip
                if not packing:  # shortcut: packing gets no loose copy, it is a plain strip; give it one when its sizes matter.
                    samples.setdefault((wid,), (ob, high))
            picks[wid] += 2
            play[0 if dx else 1] = 0.0
        if lift:
            play[1 if sx >= sy else 0] = 0.0  # cradles hold a part sideways
        for axis, v in zip("xy", play):
            if v < 0:
                warnings.append(f"Part {n}: the blocks are {-v:.1f} mm too thick for the gap along {axis}.")
            elif v > BOX["max_play"]:
                warnings.append(f"Part {n} can still move {v:.1f} mm along {axis}.")
        result["parts"].append({"part": n, "bay_mm": [round(east - west, 1), round(north - south, 1)],
                                "slack_mm": [round(v, 1) for v in slack], "play_mm": [round(v, 1) for v in play]})

    # ---- two loose copies of each distinct piece, south (or north) of the box, to look at without the walls ----
    # West of the centre line it stands the right way up, to show its top edge; east of it the same piece is
    # turned over, to show its bottom edge. Tallest nearest the box so none hides another. The copies share
    # their mesh with the piece in the box.
    row = sorted(samples.items(), key=lambda kv: (-kv[1][1], kv[0][0])) if loose else []
    for i, ((pid, *_), (ob, high)) in enumerate(row, 1):
        xs = [v.co.x for v in ob.data.vertices]
        x = (max(xs) - min(xs)) / MM / 2 + ROW_GAP / 2
        y = (1 if loose == "N" else -1) * (Wout / 2 + i * ROW_GAP)
        tongue = BOX["tongue"][1] if "height" in PIECES[pid] else 0  # a slide stands on its tongue; a block has none
        for name, at, turn in ((f"{ob.name} loose", (-x, y, tongue), 0), (f"{ob.name} loose, bottom up", (x, y, high), 180)):
            copy = bpy.data.objects.new(name, ob.data)  # named for the groove the piece was cut for
            copy.location = Vector(at) * MM
            copy.rotation_euler.x = math.radians(turn)
            c["Loose copies"].objects.link(copy)

    for ob in c["root"].all_objects:  # everything was drawn about x = y = 0
        ob.location += Vector((*origin, 0)) * MM

    result["floor_grooves"] = {"across": nx - 1, "along": ny - 1, "wide_deep_mm": [round(gw, 2), round(gd, 2)]}
    result.update(pick_list=dict(picks), loose_copies=[kv[1][0].name for kv in row], warnings=warnings)
    return result


if __name__ == "__main__":
    print(json.dumps(build(), indent=2))
