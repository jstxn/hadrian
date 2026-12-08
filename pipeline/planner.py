"""Step 2 of the pipeline: an order in, ranked packing strategies out.

    uv run python -m unittest test_planner

The counting rules of the slotted-grid crate (docs/HANDOFF.md section 10). Their pick lists, bays and gaps are checked
against what crate-model/grid_crate.py reports for the same layouts: fixtures/engine-orders.json and engine-mixed.json.

Lengths are mm and masses kg. A box is measured from its inside north-west corner at floor level: x runs east,
y runs south, z runs up. Grooves are named as the engine names them: x5 is the fifth grid line from the west
wall and its slide runs across the box, y5 is the fifth from the north wall and its slide runs along it.
A piece's "at" is its low corner and "size" its extent along x, y and z.
"""
import json
from collections import Counter
from dataclasses import dataclass
from itertools import product
from math import ceil, floor, inf, sqrt

IN = 25.4
P = 4 * IN            # pitch: one cell
T = 0.75 * IN         # every board
H = 12 * IN           # inside height of every stock box
D6 = 6 * IN           # slides along the box are this low, so that a bar can cross them
PLAY = 3.0            # a part may move this much; a wider gap needs a filler
BAR = 1.5 * IN        # b1.5, the hold-down bar
STEP = 0.125 * IN     # packing comes in eighths of an inch
WEDGE = (6 * IN, 0.25 * IN, 0.75 * IN)  # long, thin end, thick end
REACH = 0.5 * IN - 0.5                  # how far a board end sits into its wall slot
LANE = 4                                # v6f cradle: one V every 4 cells
V_WIDE, V_DEEP = 5 * IN, 2.5 * IN       # that V, cut down from the cradle's top edge
BOXES = {"B16": (4, 4), "B24": (6, 6), "B40": (10, 10), "B64": (16, 8)}  # cells along x and along y
# shortcut: untested placeholders, kg of parts per box; replace with rated loads once a box has been load tested.
LIMIT = {"B16": 30, "B24": 50, "B40": 200, "B64": 250}
CARTON = (25, 600)    # kg and mm: an order no heavier and with no side longer than this may only need a carton
KEEP = 5              # crate strategies suggested per order: the best of the distinct plans found
SCHEMA = {"schema": "plan", "schemaVersion": "1.0.0"}  # what a plan says it is: schema.Plan declares its shape
CHECKS = {1: "Submission complete", 2: "Files present", 3: "Identity agrees", 4: "Size agrees", 5: "Mass known",
          6: "Crate warranted", 7: "Fits the set", 8: "Weight", 9: "Gaps close", 10: "Held down"}


def check(n, result, reason):
    """result: pass, flag (go on, but someone should look), fail (the order stops here) or skipped."""
    return {"n": n, "name": CHECKS[n], "result": result, "reason": reason}


def some(findings):
    """Two findings of a kind say it; the rest are counted."""
    findings = list(dict.fromkeys(findings))
    return " ".join(findings[:2] + ([f"And {len(findings) - 2} more like these."] if len(findings) > 2 else []))


def cells(size):
    """Rule 1: the cells a part takes along one axis, with half a board each side."""
    return ceil((size + T) / P)


def eighths(gap):
    """Rule 7: the packing behind a wedge pair, in eighths of an inch. It leaves the pair half a step to drive."""
    return max(0, floor((gap - T) / STEP - 0.5 + 1e-9))


def outside(bt):
    nx, ny = BOXES[bt]
    return [nx * P + 2 * IN, ny * P + 2 * IN, 89 + T + H + T]  # skids, floor, inside, lid


def volume(bt):
    x, y, z = outside(bt)
    return x * y * z / 1e9  # shipped volume, cubic metres


def footprint(part, turn):
    size = part["size"]
    return (size["length"], size["width"]) if turn == 0 else (size["width"], size["length"])


def is_round(part):
    return bool(part.get("bodyDiameter"))


def items(order):
    """[(part, quantity)], one per order line."""
    parts = {part["partNumber"]: part for part in order["parts"]}
    return [(parts[line["partNumber"]], line["quantity"]) for line in order["lines"]]


def capacity(bt, part, cap, turn=None):
    """Rule 2, or rule 9 for a round part: how many of one part type a box takes.
    -> (parts per box, their turn, how many fit before the weight limit). cap = the order's own limit per box."""
    nx, ny = BOXES[bt]
    size = part["size"]
    by_weight = floor(min(LIMIT[bt], cap or inf) / part["mass"] + 1e-9)
    if is_round(part):  # it lies along the box in a lane of V cuts, clear of the floor and of the lid
        axis = D6 - V_DEEP + part["bodyDiameter"] / 2 * sqrt(2)
        fits = size["length"] <= nx * P and size["width"] <= LANE * P and size["height"] / 2 <= axis <= H - size["height"] / 2
        fit = ny // LANE if fits else 0
        return min(fit, by_weight), 0, fit
    if size["height"] > H:
        return 0, 0, 0

    def option(t):
        cx, cy = (cells(side) for side in footprint(part, t))
        # one column, wall to wall, closed only by a slide along the box: on a tie the other turn is kept
        alone = nx // cx == 1 and cx == nx and cy < ny
        return (nx // cx) * (ny // cy), not alone, -t

    fit, _, t = max(option(t) for t in ((0, 90) if turn is None else (turn,)))
    return min(fit, by_weight), -t, fit


def choose(part, quantity, cap, box=None, turn=None):
    """Rule 3: the box type with the fewest boxes, then the least shipped volume -> (box type, parts per box, turn).
    A preferred box type or turn is kept where the part fits it."""
    for b, t in dict.fromkeys(((box, turn), (box, None), (None, turn), (None, None))):
        options = [(ceil(quantity / n), volume(bt), bt, n, turned)
                   for bt in ([b] if b else BOXES) for n, turned, _ in [capacity(bt, part, cap, t)] if n]
        if options:
            return min(options)[2:]
    raise ValueError(f"{part['partNumber']} fits no stock box")  # order_checks stops such an order first


def separate(lines, cap, box, turn):
    """One part type per box -> [(box type, zones, how many such boxes)]."""
    specs = []
    for part, quantity in lines:
        bt, n, t = choose(part, quantity, cap, box, turn)
        full, rest = divmod(quantity, n)
        specs += [(bt, [(part, k, t, None)], times) for k, times in ((n, full), (rest, 1)) if k and times]
    return specs


def share(a, na, b, nb, cap, box, turn):
    """Rule 10: the smallest box that takes two part types as a strip at each end wall, or None."""
    for bt in sorted(BOXES, key=lambda bt: (bt != box, volume(bt))):
        nx, ny = BOXES[bt]
        if na * a["mass"] + nb * b["mass"] > min(LIMIT[bt], cap or inf):
            continue
        for ta, tb in sorted(product((0, 90), repeat=2), key=lambda turns: sum(t != turn for t in turns)):
            (ax, ay), (bx, by) = footprint(a, ta), footprint(b, tb)
            wide_a, wide_b = ceil((ax + T / 2) / P), ceil((bx + T / 2) / P)  # the wall is one side, so half a board
            if wide_a + wide_b <= nx and na * cells(ay) <= ny and nb * cells(by) <= ny:
                return bt, [(a, na, ta, "W"), (b, nb, tb, "E")], 1
    return None


def zoned(lines, cap, box, turn):
    """Full boxes as in `separate`; the part-filled ones are paired up, two part types zoned in one box."""
    specs, rests = [], []
    for part, quantity in lines:
        bt, n, t = choose(part, quantity, cap, box, turn)
        full, rest = divmod(quantity, n)
        if full:
            specs.append((bt, [(part, n, t, None)], full))
        if rest:
            rests.append((part, rest, bt, t))
    while rests:
        part, n, bt, t = rests.pop(0)
        shared = None
        for i, (other, m, *_) in enumerate(rests):
            shared = None if is_round(part) or is_round(other) else share(part, n, other, m, cap, box, turn)  # round parts keep their cradle box
            if shared:
                del rests[i]
                break
        specs.append(shared or (bt, [(part, n, t, None)], 1))
    return specs


class Crate:
    """One box as it is filled: every piece put in it, its pick list, and what checks 9 and 10 find in it."""

    def __init__(self, bt):
        self.nx, self.ny = BOXES[bt]
        self.L, self.W = self.nx * P, self.ny * P
        self.pieces, self.picks, self.loose, self.unheld, self.warnings = [], Counter(), [], [], []

    def add(self, kind, piece, label, at, size, **more):
        self.pieces.append(dict(kind=kind, piece=piece, label=label, at=[round(v, 3) for v in at], size=[round(v, 3) for v in size], **more))
        if kind != "part":
            self.picks[piece, more.get("thicknessIn")] += 2 if kind == "wedges" else 1

    def close(self, name, axis, face, out, mid, gap, room, wedge):
        """Rule 7: close the gap beside a part. face = that side of the part, out = +1 or -1, the way the gap opens;
        mid and room = the middle and the length of the bay side the fillers stand along."""
        if gap <= PLAY:
            return
        packing = eighths(gap)
        pair = gap - packing * STEP  # what the two wedges make up between them
        long, thin, thick = WEDGE
        run = long + (thin + thick - pair) * long / (thick - thin)  # the pair's length once driven tight
        if gap < T:
            self.loose.append(f"{name}: the {gap:.1f} mm gap along {axis} is too wide to leave and too narrow for a wedge pair: shims.")
        elif run > room:
            self.loose.append(f"{name}: the wedge pair for the {gap:.1f} mm gap along {axis} is {run:.0f} mm long and its bay side is {room:.0f} mm.")
        else:
            for kind, piece, label, a, b, length, more in (
                    ("wedges", wedge, f"{wedge}: a pair of folding wedges closing {gap:.1f} mm beside {name}", 0, pair, run, {}),
                    ("packing", "packing", f"packing {packing / 8:g} in: a strip behind the wedges beside {name}", pair, gap, long,
                     {"thicknessIn": packing / 8})):
                if b - a > 1e-9:
                    at, size = (face + out * a if out > 0 else face - b, mid - length / 2), (b - a, length)
                    if axis == "y":
                        at, size = at[::-1], size[::-1]
                    self.add(kind, piece, label, (*at, 0), (*size, int(wedge[1:]) * IN), **more)


def lay_round(crate, part, n):
    """Rule 9: round parts lie along the box in lanes of V cradles, each cradle with a hold-down stacked on it up to the lid."""
    name, size, body = part["partNumber"], part["size"], part["bodyDiameter"]
    nx, ny, L, W = crate.nx, crate.ny, crate.L, crate.W
    x0 = L - size["length"]  # the part is against the east wall, its filler at the west end
    axis = D6 - V_DEEP + body / 2 * sqrt(2)  # a round part sits r x sqrt(2) above the V's point
    lanes = [(j + 0.5) * LANE * P for j in range(ny // LANE)]
    hold, deep = f"hv6-{body:g}", body * sqrt(2) - V_DEEP  # the hold-down's own V, cut up to the body
    wanted = max(2, 1 + ceil(size["length"] / 800))
    every = max(1, (nx - floor(x0 / P)) // wanted)  # one cell in from the east wall, then evenly along the part
    grooves = [k for k in (nx - 1 - every * i for i in range(wanted)) if k >= 1 and k * P - T / 2 >= x0]
    for k in sorted(grooves if 0 < deep < D6 else []):
        for kind, piece, z, cuts in (("cradle", "v6f", 0, {"edge": "top", "wide": V_WIDE, "deep": V_DEEP}),
                                     ("holddown", hold, D6, {"edge": "bottom", "wide": 2 * deep, "deep": deep})):
            crate.add(kind, piece, f"{piece}: {'V cradle' if z == 0 else 'hold-down on the cradle'} in groove x{k}",
                      (k * P - T / 2, -REACH, z), (T, W + 2 * REACH, D6), groove=f"x{k}", cuts=dict(cuts, at=lanes))
    if not 0 < deep < D6:
        crate.unheld.append(f"{name}: a 6 in hold-down can't be cut for a {body:g} mm body.")
    elif len(grooves) < wanted:
        crate.unheld.append(f"{name}: at {size['length']:g} mm it is too short to rest in {wanted} cradles on a 4 in pitch.")
    if body != 88:
        crate.warnings.append(f"{hold} is not in the catalog: the hold-down is cut for 88 mm only.")
    crate.warnings.append("Cradle positions along a round part are a rule of thumb: check them against its collars.")
    for y in lanes[:n]:
        crate.add("part", name, f"{name}: {part['description']}".rstrip(": "), (x0, y - size["width"] / 2, axis - size["height"] / 2),
                  (size["length"], size["width"], size["height"]), body=body, turn=0, bay=[L, LANE * P], gaps=[round(x0, 3), round(LANE * P - size["width"], 3)])
        crate.close(name, "x", x0, -1, y, x0, LANE * P, "w8")


@dataclass
class Zone:
    """Where one part type goes in a box, counted in cells. Its parts stand in columns west to east and rows north to south."""
    part: dict
    n: int             # how many
    turn: int          # 0 or 90
    side: str | None   # None: the whole box is its grid; "W" or "E": one column against that end wall (rule 10)
    sx: float          # one part's footprint along x and y, turned
    sy: float
    cx: int            # the cells one part takes along x and y
    cy: int
    gx: int            # columns and rows
    gy: int
    c0: int            # the cell its first column starts at


def zone(crate, part, n, turn, side):
    """Rules 4 and 5, or rule 10 for a strip at an end wall: the cells, columns and rows of one part type."""
    sx, sy = footprint(part, turn)
    cy = cells(sy)
    if side:  # one column against an end wall, closed by its own slide across; the wall is one side, so half a board
        cx, gx, gy = ceil((sx + T / 2) / P), 1, n
        c0 = 0 if side == "W" else crate.nx - cx
    else:
        cx = cells(sx)
        gx = ceil(n / (crate.ny // cy))
        gy, c0 = ceil(n / gx), 0
    return Zone(part, n, turn, side, sx, sy, cx, cy, gx, gy, c0)


def lay_grid(crate, zones):
    """Parts on the grid: full-height slides across the box, low slides along it, a bar over each column, and wedges in every gap."""
    nx, ny, L, W = crate.nx, crate.ny, crate.L, crate.W
    zones = [zone(crate, *each) for each in zones]
    xs = set()  # the x grooves that hold a slide across the box
    for z in zones:
        if z.side:
            xs.add(z.cx if z.side == "W" else z.c0)
        else:
            xs.update(z.cx * i for i in range(1, z.gx + (z.gx * z.cx < nx)))  # one more where the parts stop short of the far wall
    for k in sorted(xs):
        crate.add("slide", "d12", f"d12: full-height slide across the box in groove x{k}", (k * P - T / 2, -REACH, 0), (T, W + 2 * REACH, H), groove=f"x{k}")
    for z in zones:
        name, h = z.part["partNumber"], z.part["size"]["height"]
        ys = [z.cy * j for j in range(1, z.gy + (z.gy * z.cy < ny))]
        # a short slide runs from its zone's end wall to the far face of the slide that closes the zone
        piece, lo, hi = (("d6", -REACH, L + REACH) if not z.side else (f"d6-{z.cx}", -REACH, z.cx * P + T / 2) if z.side == "W"
                         else (f"d6-{z.cx}", z.c0 * P - T / 2, L + REACH))
        for k in ys:
            crate.add("slide", piece, f"{piece}: low slide along the box in groove y{k}", (lo, k * P - T / 2, 0), (hi - lo, T, D6), groove=f"y{k}")
            crate.warnings.append(f"Groove y{k}: the stack stops {H - D6:.0f} mm short of the lid, so nothing holds it down.")
        if ys and z.side and z.cx != 4:
            crate.warnings.append(f"{piece} (a {z.cx}-cell short slide) is a proposed piece, not in the catalog.")
        for i in range(z.gx):
            c = z.c0 + i * z.cx
            west, east = c * P + T / 2 * (c in xs), (c + z.cx) * P - T / 2 * (c + z.cx in xs)
            to_east = z.side == "E" or 0 < i == z.gx - 1 and c + z.cx == nx  # pushed against the east wall, fillers on its west
            x = east - z.sx if to_east else west
            hold_down(crate, name, x, z.sx, h, xs, ys)
            for j in range(min(z.gy, z.n - i * z.gy)):
                north, south = j * z.cy * P + T / 2 * (j * z.cy in ys), (j + 1) * z.cy * P - T / 2 * ((j + 1) * z.cy in ys)
                to_south = 0 < j == z.gy - 1 and (j + 1) * z.cy == ny
                y = south - z.sy if to_south else north
                gaps = [east - west - z.sx, south - north - z.sy]
                crate.add("part", name, f"{name}: {z.part['description']}".rstrip(": "), (x, y, 0), (z.sx, z.sy, h), turn=z.turn,
                          bay=[round(east - west, 3), round(south - north, 3)], gaps=[round(gap, 3) for gap in gaps])
                crate.close(name, "x", x if to_east else x + z.sx, -1 if to_east else 1, (north + south) / 2, gaps[0], south - north, "w4")
                crate.close(name, "y", y if to_south else y + z.sy, -1 if to_south else 1, (west + east) / 2, gaps[1], east - west, "w4")


def hold_down(crate, name, x, sx, h, xs, ys):
    """Check 10 for one column of parts at x, sx long and h tall: the lid holds it, or rule 8's bar does, or it is flagged."""
    if H - h <= PLAY:
        return  # the lid holds it
    if h + BAR > H:
        crate.unheld.append(f"{name}: its top is {H - h:.1f} mm under the lid, too far for the lid to hold it and too close for a bar.")
        return
    over = [k for k in range(1, crate.nx) if k not in xs and x + T / 2 <= k * P <= x + sx - T / 2]
    if not over:
        crate.unheld.append(f"{name}: no groove passes over it, so a bar can't reach it.")
        return
    k = min(over, key=lambda k: abs(k * P - x - sx / 2))  # one bar per column, in the groove nearest the middle of the parts
    crate.add("bar", "b1.5", f"b1.5: hold-down bar across the top of {name} in groove x{k}", (k * P - T / 2, -REACH, h), (T, crate.W + 2 * REACH, BAR), groove=f"x{k}")
    if ys and h < D6:
        crate.unheld.append(f"{name}: its bar would run into the slides along the box, which stand higher than the part.")


def lay_out(bt, zones):
    """One box drawn out: every piece with its place, the pick list, and what checks 9 and 10 find in it.
    zones: [(part, how many, turn, side)]. side None = the whole box as a grid; "W" or "E" = a strip against that wall."""
    crate = Crate(bt)
    if is_round(zones[0][0]):
        lay_round(crate, *zones[0][:2])
    else:
        lay_grid(crate, zones)
    return {"boxType": bt, "cells": [crate.nx, crate.ny], "inside": [crate.L, crate.W, H], "outside": outside(bt), "limitKg": LIMIT[bt],
            "netKg": round(sum(part["mass"] * n for part, n, *_ in zones), 3),
            "contents": [{"partNumber": part["partNumber"], "count": n, "turn": turn, "side": side} for part, n, turn, side in zones],
            "pieces": crate.pieces, "pickList": pick_list(crate.picks), "loose": list(dict.fromkeys(crate.loose)),
            "unheld": list(dict.fromkeys(crate.unheld)), "warnings": list(dict.fromkeys(crate.warnings))}


def pick_list(picks):
    """{(piece, thicknessIn): count} as the plan lists it. Only packing has a thickness: it is cut to its gap in eighths of an inch."""
    return [{"piece": piece, "thicknessIn": thick, "count": n} for (piece, thick), n in picks.items()]


def candidates(order):
    """Every way an order is tried: each box type preferred, each turn preferred, and one part type per box or two zoned in one."""
    groupings = ("separate", "zoned") if sum(not is_round(part) for part, _ in items(order)) > 1 else ("separate",)
    return [{"grouping": g, "box": b, "turn": t} for g in groupings for b in (None, *BOXES) for t in (None, 0, 90)]


def evaluate(order, candidate):
    """One worker's task: pack the whole order one way and run checks 8 to 10 on what comes out."""
    cap = order["shipping"]["maxBoxMass"]
    specs = (zoned if candidate["grouping"] == "zoned" else separate)(items(order), cap, candidate["box"], candidate["turn"])
    boxes = [dict(lay_out(bt, zones), box=number, count=times) for number, (bt, zones, times) in enumerate(specs, 1)]
    types, picks = Counter(), Counter()
    for box in boxes:
        types[box["boxType"]] += box["count"]
        picks.update({(pick["piece"], pick["thicknessIn"]): pick["count"] * box["count"] for pick in box["pickList"]})
    heaviest = max(boxes, key=lambda box: box["netKg"] / min(box["limitKg"], cap or inf))
    fewer = dict.fromkeys(f"{part['partNumber']}: {n} per {bt} by weight where {fit} fit." for bt, zones, _ in specs for part, _, turn, side in zones
                          if not side for n, _, fit in [capacity(bt, part, cap, turn)] if fit > n)
    loose, unheld = ([text for box in boxes for text in box[key]] for key in ("loose", "unheld"))
    weight = f"The heaviest box carries {heaviest['netKg']:g} kg of parts against a limit of {min(heaviest['limitKg'], cap or inf):g} kg."
    return {
        "key": sorted(json.dumps([box["boxType"], box["count"], box["contents"]]) for box in boxes),  # two candidates can come to the same plan
        "name": " + ".join(f"{types[bt]} × {bt}" for bt in reversed(BOXES) if types[bt]),
        "how": "Two part types zoned in one box" if any(len(box["contents"]) > 1 for box in boxes) else "One part type per box",
        "boxes": boxes, "boxCount": sum(types.values()), "netKg": round(sum(box["netKg"] * box["count"] for box in boxes), 3),
        "volumeM3": round(sum(volume(box["boxType"]) * box["count"] for box in boxes), 3), "pickList": pick_list(picks),
        "checks": [
            check(8, "pass", " ".join([weight, *fewer])),
            check(9, "flag" if loose else "pass", some(loose) or "Every gap is 3 mm or less, or closed by a wedge pair and packing."),
            check(10, "flag" if unheld else "pass", some(unheld) or "Every part is under a bar, in cradles, or within 3 mm of the lid."),
        ],
        "warnings": list(dict.fromkeys(["Box weight limits (30 / 50 / 200 / 250 kg) are untested placeholders."]
                                    + [text for box in boxes for text in box["warnings"]]))}


def order_checks(order):
    """Checks 1 to 8 on the order itself -> (the checks, the outcome that stops it here or None)."""
    lines, cap = items(order), order["shipping"]["maxBoxMass"]
    checks = [check(1, "pass", "Every line has a whole quantity, sizes in mm and masses in kg.")]
    # read_package.py makes these three on a customer's package of files
    checks += [check(n, "skipped", "Not run on the order: files are checked as they are read into the form, and what they disagree on shows under the part.") for n in (2, 3, 4)]
    unknown = [part["partNumber"] for part, _ in lines if not part["mass"]]
    if unknown:
        return checks + [check(5, "fail", f"No mass for {', '.join(unknown)}: ask the customer.")], "ask_customer"
    checks.append(check(5, "pass", "Every part has a mass."))
    net, longest = sum(part["mass"] * n for part, n in lines), max(max(part["size"].values()) for part, _ in lines)
    small = net <= CARTON[0] and longest <= CARTON[1]
    checks.append(check(6, "flag" if small else "pass", f"The order is {net:g} kg of parts and its longest side is {longest:g} mm: "
                        + ("a heavy-duty carton may be enough." if small else "it needs a crate.")))
    misfits = [part["partNumber"] for part, _ in lines if not any(capacity(bt, part, None)[2] for bt in BOXES)]
    if misfits:
        return checks + [check(7, "fail", f"{', '.join(misfits)} fits none of the stock boxes (304.8 mm inside, B64 the largest): custom crate.")], "custom_crate"
    checks.append(check(7, "pass", "Every part fits a stock box."))
    heavy = [part["partNumber"] for part, _ in lines if not any(capacity(bt, part, cap)[0] for bt in BOXES)]
    if heavy:
        return checks + [check(8, "fail", f"One {', '.join(heavy)} is over the weight limit of every box it fits: ask how it will be handled.")], "over_limit"
    return checks, None


def stopped(checks, stop):
    return {**SCHEMA, "outcome": stop, "summary": checks[-1]["reason"], "checks": checks, "strategies": [], "dropped": [], "tried": 0, "found": 0}


def rank(order, checks, results):
    """The distinct plans the workers found, best first: clean before flagged, then fewest boxes, then least shipped volume."""
    def flags(strategy):
        return [c for c in strategy["checks"] if c["result"] == "flag"]

    distinct = {}
    for result in results:
        distinct.setdefault(tuple(result.pop("key")), result)
    ranked, dropped = sorted(distinct.values(), key=lambda s: (bool(flags(s)), s["boxCount"], s["volumeM3"])), []
    carton = any(c["n"] == 6 and c["result"] == "flag" for c in checks)
    if carton:  # a carton may do, so a crate that would leave parts loose isn't offered
        dropped = [{"name": s["name"], "how": s["how"], "reason": " ".join(c["reason"] for c in flags(s))} for s in ranked if flags(s)]
        ranked = [s for s in ranked if not flags(s)]
    ranked = ranked[:KEEP]
    if carton:
        ranked.append({"name": "Carton, no crate", "how": "Small and light enough for a heavy-duty carton", "boxes": [], "boxCount": 0,
                       "netKg": round(sum(part["mass"] * n for part, n in items(order)), 3), "volumeM3": 0, "pickList": [], "checks": [],
                       "warnings": ["A carton isn't designed here: its size and padding are the packer's choice."]})
    for number, strategy in enumerate(ranked, 1):
        strategy.update(rank=number, checks=checks + strategy["checks"])
    best = ranked[0]
    return {**SCHEMA, "outcome": "crates" if best["boxes"] else "carton", "summary": f"{best['name']}: {best['how'].lower()}.",
            "checks": checks, "strategies": ranked, "dropped": dropped, "tried": len(results), "found": len(distinct)}


def plan(order):
    """The whole of it in one process: what the web service's workers do between them."""
    checks, stop = order_checks(order)
    return stopped(checks, stop) if stop else rank(order, checks, [evaluate(order, c) for c in candidates(order)])
