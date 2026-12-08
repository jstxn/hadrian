"""Check the prototype crates: build them and measure what each one claims.

    blender -b --factory-startup --python-exit-code 1 --python crate-model/check_prototypes.py
"""
import copy
import math
import runpy
from pathlib import Path

import bpy
from mathutils import Vector

proto = runpy.run_path(str(Path(__file__).with_name("prototypes.py")))
crate, MM = proto["crate"], proto["MM"]
PIECES = crate["PIECES"]
results = proto["build_all"]()
bpy.context.view_layer.update()  # matrix_world is stale until then
get = bpy.data.objects.__getitem__


def bounds(name):  # [(low, high) mm] along x, y, z
    ob = get(name)
    pts = [ob.matrix_world @ v.co for v in ob.data.vertices]
    return [(min(p[i] for p in pts) / MM, max(p[i] for p in pts) / MM) for i in range(3)]


def reach(name, x, y, up=False):
    """Height (mm) at which a ray straight down (or up) at x, y (mm) first meets the object, or None."""
    ob = get(name)
    inv = ob.matrix_world.inverted()
    hit, at, *_ = ob.ray_cast(inv @ Vector((x * MM, y * MM, -1 if up else 5)), inv.to_3x3() @ Vector((0, 0, 1 if up else -1)))
    return (ob.matrix_world @ at).z / MM if hit else None


def plan_of(name):
    return copy.deepcopy(next(p for p in proto["PROTOTYPES"] if p["name"].startswith(name)))


near = lambda a, b, tol=0.05: abs(a - b) <= tol
assert all(r["warnings"] == [] for r in results.values()), results

# P1: every stack ends at the lid's height; take the fillers out and the stacks are reported as loose.
inside_top = bounds("P1 Wall N")[2][1]
for name in ("P1 d6-4 x4", "P1 d6-4 y4", "P1 s2 x6", "P1 s2 y6"):
    assert near(bounds(name)[2][1], inside_top), name
p = plan_of("P1")
for axis in "xy":
    p["plan"]["boxes"][0]["layout"]["grid"][axis]["6"].remove("s2")
loose = crate["build"](p["plan"], name="check", lid=True)["warnings"]
assert len(loose) == 2 and all("short of the lid" in w for w in loose), loose
# stacks that cross with their layers at different heights are refused
p["plan"]["boxes"][0]["layout"]["grid"]["x"]["6"] = ["d6f", "d4f"]
try:
    crate["build"](p["plan"], name="check", lid=True)
    raise SystemExit("mismatched crossing stacks should have been refused")
except AssertionError as err:
    assert "same heights" in str(err), err

# P2: wedges and packing fill each gap exactly, and the bar bears on the bracket.
part, bar = bounds("P2 PART-001 #1"), bounds("P2 b1.5 x3 on #1")
east = [bounds(f"P2 {n}") for n in ("w4 #1E a", "w4 #1E b", "w4 packing #1E")]
south = [bounds(f"P2 {n}") for n in ("w4 #1S a", "w4 #1S b", "w4 packing #1S")]
assert near(min(b[0][0] for b in east), part[0][1]) and near(max(b[0][1] for b in east), bounds("P2 d6 x4")[0][0])
assert near(max(b[1][1] for b in south), part[1][0]) and near(min(b[1][0] for b in south), bounds("P2 d6 y3")[1][1])
# and along the part's side they stay inside its bay
assert bounds("P2 d6 y3")[1][1] - 0.05 <= min(b[1][0] for b in east) and max(b[1][1] for b in east) <= bounds("P2 Cleats N")[1][0] + 0.05
assert bounds("P2 Cleats W")[0][1] - 0.05 <= min(b[0][0] for b in south) and max(b[0][1] for b in south) <= bounds("P2 d6 x4")[0][0] + 0.05
x = sum(bar[0]) / 2
tops = [reach("P2 PART-001 #1", x, part[1][0] + i) for i in range(0, round(part[1][1] - part[1][0]), 5)]
bearing = 5 * sum(1 for z in tops if z is not None and near(z, bar[2][0], 0.5))
assert bearing >= 100 and max(z for z in tops if z is not None) <= bar[2][0] + 0.05, (bearing, tops)
p = plan_of("P2")
del p["plan"]["boxes"][0]["layout"]["parts"][0]["bars"]
assert any("nothing holds it down" in w for w in crate["build"](p["plan"], name="check")["warnings"])

# P3: the floor sheet is uncut, and the slides' tongues reach down to it through the grid sheet.
assert len(get("P3 Floor").data.vertices) == 8
assert near(bounds("P3 d6 x3")[2][0], bounds("P3 Floor")[2][1]) and near(bounds("P3 Floor grid")[2][0], bounds("P3 Floor")[2][1])

# P4: at each cradle the shaft is its 88 mm body, resting on both faces of the V and touched by the hold-down's.
shaft, r = bounds("P4 PART-002 #1"), 44.0
y = sum(shaft[1]) / 2
for k in (5, 10, 15):
    cradle, hold = get(f"P4 v6f x{k}"), get(f"P4 hv6-88 x{k}")
    x = cradle.location.x / MM
    low, high = reach("P4 PART-002 #1", x, y, up=True), reach("P4 PART-002 #1", x, y)
    assert near(high - low, 2 * r, 0.5), (k, high - low)
    axis = (low + high) / 2
    apex = cradle.location.z / MM + PIECES["v6f"]["height"] - PIECES["v6f"]["cut"]["depth"]
    apex_up = hold.location.z / MM + PIECES["hv6-88"]["cut"]["depth"]
    assert near(axis - apex, r * 2 ** 0.5, 0.5) and near(apex_up - axis, r * 2 ** 0.5, 0.5), (k, axis, apex, apex_up)
    assert near(bounds(hold.name)[2][1], bounds("P4 Wall N")[2][1])  # and the hold-down reaches the lid
west = [bounds(f"P4 {n}") for n in ("w8 #1W a", "w8 #1W b", "w8 packing #1W")]
assert near(max(b[0][1] for b in west), shaft[0][0]) and near(min(b[0][0] for b in west), bounds("P4 Cleats W")[0][1])
assert near(shaft[0][1], bounds("P4 Cleats E")[0][0])  # its other end is against the east wall

# Loose copies: each new piece has a pair behind its crate, the piece's own mesh standing on the ground, one turned over.
for name in ("P1 s2 x6", "P2 w4 #1E a", "P2 b1.5 x3 on #1", "P4 v6f x5", "P4 hv6-88 x5", "P4 w8 #1W a"):
    up, over = get(f"{name} loose"), get(f"{name} loose, bottom up")
    assert up.data == over.data == get(name).data and near(over.rotation_euler.x, math.pi) and up.rotation_euler.x == 0, name
    assert all(near(bounds(ob.name)[2][0], 0) and bounds(ob.name)[1][0] > bounds(f"{name[:2]} Wall N")[1][1] for ob in (up, over)), name
# and no crate's ground, loose copies included, runs into the next one's
spans = [[f(f(bounds(ob.name)[0]) for ob in bpy.data.collections[p["name"]].all_objects if ob.type == "MESH") for f in (min, max)]
         for p in proto["PROTOTYPES"]]
assert all(b[0] - a[1] >= proto["GAP"] - 0.05 for a, b in zip(spans, spans[1:])), spans

print("PROTOTYPE CHECK PASSED: bar bears on", bearing, "mm of the bracket; crates span (mm)", [[round(v) for v in s] for s in spans])
print("LOOSE COPIES", {k: r["loose_copies"] for k, r in results.items()})
