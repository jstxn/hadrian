"""One box drawn out: where every part goes and every piece that holds it, on the grid (rules 4 and 5), against an end wall
(rule 10), in cradles (rule 9) or in layers (rule 11), with a bar or the lid over the top (rule 8, check 10)."""
from dataclasses import dataclass
from math import ceil, floor, sqrt

from .catalog import SHORT
from .crate import Crate, pick_list, rounded
from .rules import BAR, D6, DECK, LANE, LIMIT, PLAY, REACH, V_DEEP, V_WIDE, H, P, T, cells, cradled, footprint, held, is_round, load, outside


def lay_round(crate, part, n, center=True):
    """Rule 9: round parts lie along the box in lanes of V cradles, each cradle with a hold-down stacked on it up to the lid.
    Centred: in the middle of the box's length with a filler at each end, in the middle lanes. Else against the east wall,
    its filler at the west end, in the lanes from the north wall, as the engine draws it."""
    name, size, body = part["partNumber"], part["size"], part["bodyDiameter"]
    ny, L = crate.ny, crate.L
    x0 = (L - size["length"]) / (2 if center else 1)
    axis = cradled(body)
    off = (ny % LANE) / 2 if center else 0  # the cells left over beside the lanes, shared out to both sides
    lanes = [(off + (j + 0.5) * LANE) * P for j in range(ny // LANE)]
    used = (len(lanes) - n) // 2 if center else 0  # the first lane a part lies in
    hold, deep = f"hv6-{body:g}", body * sqrt(2) - V_DEEP  # the hold-down's own V, cut up to the body
    wanted = max(2, 1 + ceil(size["length"] / 800))
    first, last = ceil((x0 + T / 2) / P), floor((x0 + size["length"] - T / 2) / P)  # the grooves under the part
    every = max(1, (last + 1 - floor(x0 / P)) // wanted)  # from its east end, then evenly along the part
    grooves = [last - every * i for i in range(wanted)]
    if center:  # spread about the part's middle instead
        shift = round((x0 + size["length"] / 2) / P - (grooves[0] + grooves[-1]) / 2)
        grooves = [k + shift for k in grooves]
    grooves = [k for k in grooves if first <= k <= last]
    for k in sorted(grooves if 0 < deep < D6 else []):
        for kind, piece, z, cuts in (("cradle", "v6f", 0, {"edge": "top", "wide": V_WIDE, "deep": V_DEEP}),
                                     ("holddown", hold, D6, {"edge": "bottom", "wide": 2 * deep, "deep": deep})):
            crate.across(kind, piece, f"{piece}: {'V cradle' if z == 0 else 'hold-down on the cradle'} in groove x{k}", k, z, D6, cuts=dict(cuts, at=lanes))
    if not 0 < deep < D6:
        crate.unheld.append(f"{name}: a 6 in hold-down can't be cut for a {body:g} mm body.")
    elif len(grooves) < wanted:
        crate.unheld.append(f"{name}: at {size['length']:g} mm it is too short to rest in {wanted} cradles on a 4 in pitch.")
    if body != 88:
        crate.warnings.append(f"{hold} is not in the catalog: the hold-down is cut for 88 mm only.")
    crate.warnings.append("Cradle positions along a round part are a rule of thumb: check them against its collars.")
    for y in lanes[used:used + n]:
        crate.place(part, (x0, y - size["width"] / 2, axis - size["height"] / 2), (size["length"], size["width"], size["height"]), body=body, turn=0,
                    bay=[L, LANE * P], gaps=rounded((L - size["length"], LANE * P - size["width"])))
        crate.close(name, "x", x0, -1, y, x0, LANE * P, "w8")
        crate.close(name, "x", x0 + size["length"], 1, y, L - x0 - size["length"], LANE * P, "w8")


@dataclass
class Grid:
    """A zone counted in cells, as it is laid out on the grid. Its parts stand in columns west to east and rows north to south."""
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
    r0: int            # and its first row


def grid(crate, part, n, turn, side, center=True):
    """Rules 4 and 5, or rule 10 for a strip at an end wall: the cells, columns and rows of one part type.
    Centred, the cells left over are shared out to both sides, so the parts stand clear of the walls where there is room."""
    sx, sy = footprint(part, turn)
    cy = cells(sy)
    if side:  # one column against an end wall, closed by its own slide across; the wall is one side, so half a board
        cx, gx, gy = cells(sx, T / 2), 1, n
        c0 = 0 if side == "W" else crate.nx - cx
    else:
        cx = cells(sx)
        gx = ceil(n / (crate.ny // cy))
        gy = ceil(n / gx)
        c0 = (crate.nx - gx * cx) // 2 if center else 0
    r0 = (crate.ny - gy * cy) // 2 if center else 0
    return Grid(part, n, turn, side, sx, sy, cx, cy, gx, gy, c0, r0)


def between(c0, step, count, n):
    """The grooves of count columns (or rows) step cells wide from groove c0: between them, and at each side short of a wall n cells away."""
    return [k for k in (c0 + step * i for i in range(count + 1)) if 0 < k < n]


def bay(c, step, slides):
    """The two faces of a bay step cells wide from groove c: on the grooves, half a board in where a slide stands in one."""
    return c * P + T / 2 * (c in slides), (c + step) * P - T / 2 * (c + step in slides)


def lay_grid(crate, zones, center=True, z0=0, decked=False, layer=""):
    """One layer of parts on the grid, its floor z0: slides across the box up to the lid, or to the deck if one goes on this layer
    (decked); low slides along it, no taller than the parts; a bar over each column unless a deck holds them; wedges in every gap."""
    nx, ny, L = crate.nx, crate.ny, crate.L
    grids = [grid(crate, zone.part, zone.n, zone.turn, zone.side, center) for zone in zones]
    across = max(g.part["size"]["height"] for g in grids) + PLAY if decked else H - z0
    xs = set()  # the x grooves that hold a slide across the box
    for g in grids:
        if g.side:
            xs.add(g.cx if g.side == "W" else g.c0)
        else:
            xs.update(between(g.c0, g.cx, g.gx, nx))
    for k in sorted(xs):
        tall = "full-height slide" if across == H else f"slide cut to {across:.0f} mm, up to the {'deck' if decked else 'lid'},"
        crate.across("slide", "d12", f"d12: {tall} across the box in groove x{k}{layer}", k, z0, across)
    y_plans = [(g, min(D6, g.part["size"]["height"] + PLAY if decked else g.part["size"]["height"]), between(g.r0, g.cy, g.gy, ny)) for g in grids]
    # when West and East strips meet at one shared crossing slide (z_w.cx == z_e.c0), aligned y-slides must not overlap across it
    by_side = {g.side: (g, along, set(ys)) for g, along, ys in y_plans if g.side}
    meet = "W" in by_side and "E" in by_side and by_side["W"][0].cx == by_side["E"][0].c0
    shared_ys = by_side["W"][2] & by_side["E"][2] if meet else set()
    merged_ys = shared_ys if meet and abs(by_side["W"][1] - by_side["E"][1]) < 1e-6 else set()
    for k in sorted(merged_ys):
        along = by_side["W"][1]
        low = "low slide" if along == D6 else f"slide cut to {along:.0f} mm"
        crate.add("slide", "d6", f"d6: {low} along the box in groove y{k}{layer}", (-REACH, k * P - T / 2, z0), (L + 2 * REACH, T, along), groove=f"y{k}")
        short = (across if decked else H - z0) - along
        if along == D6 and short > PLAY:
            crate.warnings.append(f"Groove y{k}: the stack stops {short:.0f} mm short of the {'deck' if decked else 'lid'}, so nothing holds it down.")
    for g, along, ys in y_plans:
        name, h = g.part["partNumber"], g.part["size"]["height"]
        piece = "d6" if not g.side else f"d6-{g.cx}"
        own_ys = [k for k in ys if k not in merged_ys]
        for k in own_ys:
            if not g.side:
                lo, hi = -REACH, L + REACH
            elif g.side == "W":
                # stop at the shared crossing slide's centre line when an East slide of another height meets it on the same groove
                lo, hi = -REACH, g.cx * P + (0 if k in shared_ys else T / 2)
            else:
                lo, hi = g.c0 * P - (0 if k in shared_ys else T / 2), L + REACH
            low = "low slide" if along == D6 else f"slide cut to {along:.0f} mm"
            crate.add("slide", piece, f"{piece}: {low} along the box in groove y{k}{layer}", (lo, k * P - T / 2, z0), (hi - lo, T, along), groove=f"y{k}")
            short = (h + PLAY if decked else H - z0) - along  # to what stands over it: its deck or the lid
            if along == D6 and short > PLAY:  # a slide cut to its parts is held with them
                crate.warnings.append(f"Groove y{k}: the stack stops {short:.0f} mm short of the {'deck' if decked else 'lid'}, so nothing holds it down.")
        if own_ys and g.side and g.cx != SHORT:
            crate.warnings.append(f"{piece} (a {g.cx}-cell short slide) is a proposed piece, not in the catalog.")
        for i in range(g.gx):
            c = g.c0 + i * g.cx
            west, east = bay(c, g.cx, xs)
            to_east = g.side == "E" or 0 < i == g.gx - 1 and c + g.cx == nx  # pushed against the east wall, fillers on its west
            x = east - g.sx if to_east else west
            if not decked:
                hold_down(crate, name, x, g.sx, z0 + h, xs)
            for j in range(min(g.gy, g.n - i * g.gy)):
                r = g.r0 + j * g.cy
                north, south = bay(r, g.cy, ys)
                to_south = 0 < j == g.gy - 1 and r + g.cy == ny
                y = south - g.sy if to_south else north
                gaps = [east - west - g.sx, south - north - g.sy]
                crate.place(g.part, (x, y, z0), (g.sx, g.sy, h), turn=g.turn, bay=rounded((east - west, south - north)), gaps=rounded(gaps))
                crate.close(name, "x", x if to_east else x + g.sx, -1 if to_east else 1, (north + south) / 2, gaps[0], south - north, "w4", z0, h)
                crate.close(name, "y", y if to_south else y + g.sy, -1 if to_south else 1, (west + east) / 2, gaps[1], east - west, "w4", z0, h)


def hold_down(crate, name, x, sx, top, xs):
    """Check 10 for one column of parts at x, sx long, their tops at `top`: the lid holds it, or rule 8's bar does, or it is flagged."""
    if H - top <= PLAY:
        return  # the lid holds it
    if not held(top):
        crate.unheld.append(f"{name}: its top is {H - top:.1f} mm under the lid, too far for the lid to hold it and too close for a bar.")
        return
    over = [k for k in range(1, crate.nx) if k not in xs and x + T / 2 <= k * P <= x + sx - T / 2]
    if not over:
        crate.unheld.append(f"{name}: no groove passes over it, so a bar can't reach it.")
        return
    k = min(over, key=lambda k: abs(k * P - x - sx / 2))  # one bar per column, in the groove nearest the middle of the parts
    crate.across("bar", "b1.5", f"b1.5: hold-down bar across the top of {name} in groove x{k}", k, top, BAR)


def lay_out(bt, zones, center=True):
    """One box drawn out: every piece with its place, the pick list, and what checks 9 and 10 find in it.
    zones: its contents, a rules.Zone each: (part, how many, turn, side, layer). side None = the whole box as a grid; "W" or "E" = a strip against that wall.
    center: the parts in the middle of the box where there is room; else from its north-west corner, as the engine draws them.
    layer (rule 11): 0 on the floor, 1 on the deck over it, and so on; left out, 0. A layer with a deck on it is always centred,
    so the deck has a slide to rest on at each side of every column."""
    crate, top = Crate(bt), max(zone.layer for zone in zones)
    if is_round(zones[0].part):
        lay_round(crate, zones[0].part, zones[0].n, center)
    z = 0
    for n in () if is_round(zones[0].part) else range(top + 1):
        these = [zone for zone in zones if zone.layer == n]
        lay_grid(crate, these, center or n < top, z, n < top, f", layer {n + 1}" if top else "")
        if n < top:
            z += max(part["size"]["height"] for part, *_ in these) + PLAY
            crate.add("deck", "deck", f"deck: a ¾ in sheet with a ¼ in grooved top on the slides of layer {n + 1}, under layer {n + 2}",
                      (0, 0, z), (crate.L, crate.W, DECK))
            z += DECK
    return {"boxType": bt, "cells": [crate.nx, crate.ny], "inside": [crate.L, crate.W, H], "outside": outside(bt), "limitKg": LIMIT[bt],
            "netKg": round(load(zones), 3),
            "contents": [{"partNumber": part["partNumber"], "count": n, "turn": turn, "side": side, "layer": layer + 1} for part, n, turn, side, layer in zones],
            "pieces": crate.pieces, "pickList": pick_list(crate.picks), "loose": list(dict.fromkeys(crate.loose)),
            "unheld": list(dict.fromkeys(crate.unheld)), "warnings": list(dict.fromkeys(crate.warnings))}
