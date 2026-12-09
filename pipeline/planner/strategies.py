"""Which boxes an order ships in: one part type per box (rule 3), two zoned in one (rule 10) or every part type in layers
(rule 11), and every way an order is tried."""
from itertools import product

from .fit import capacity, layered, max_layered
from .rules import BOXES, T, Zone, by_weight, cells, footprint, is_round, items, limit, load, shipped, volume


def smallest(part, n, cap, turn):
    """The smallest box that takes n of a part on its own -> (box type, turn): where what doesn't fill a box goes."""
    for t in dict.fromkeys((turn, None)):
        options = [(volume(bt), bt, turned) for bt in BOXES for k, turned, _ in [capacity(bt, part, cap, t)] if k >= n]
        if options:
            return min(options)[1:]


def split(part, quantity, cap, box=None, turn=None):
    """Rule 3: the boxes one part type ships in -> ([(box type, parts per box, turn, how many such boxes)], the box left part-filled as
    [(box type, how many, turn, 1)] or []). The full boxes are of the type that ships the least volume, then the fewest boxes, with what
    is left over in the smallest box it fits, counted in that choice. A preferred box type or turn is kept for the full boxes where
    the part fits it; each box type is also tried as the preferred one."""
    for b, t in dict.fromkeys(((box, turn), (box, None), (None, turn), (None, None))):
        options = []
        for bt in [b] if b else BOXES:
            n, turned, _ = capacity(bt, part, cap, t)
            if not n:
                continue
            full, rest = divmod(quantity, n)
            boxes, left = ([(bt, n, turned, full)], []) if full else ([], [(bt, quantity, turned, 1)])
            if full and rest:
                lt, lturn = smallest(part, rest, cap, t)
                left = [(lt, rest, lturn, 1)]
            options.append((shipped(boxes + left), boxes, left))
        if options:
            return min(options, key=lambda option: option[0])[1:]  # a tie goes to the smaller box type
    raise ValueError(f"{part['partNumber']} fits no stock box")  # order_checks stops such an order first


def boxed(bt, group, times=1):
    """[(part, how many, turn)] in a box of type bt, as a strategy lists it -> (box type, zones, how many such boxes)."""
    return bt, layered(bt, group), times


def separate(lines, cap, box, turn):
    """One part type per box -> [(box type, zones, how many such boxes)]."""
    specs = []
    for part, quantity in lines:
        full, left = split(part, quantity, cap, box, turn)
        specs += [boxed(bt, [Zone(part, n, t)], times) for bt, n, t, times in full + left]
    return specs


def share(a, na, b, nb, cap, box, turn):
    """Rule 10: the smallest box that takes two part types as a strip at each end wall, or None."""
    for bt in sorted(BOXES, key=lambda bt: (bt != box, volume(bt))):
        nx, ny = BOXES[bt]
        if load([(a, na), (b, nb)]) > limit(bt, cap):
            continue
        for ta, tb in sorted(product((0, 90), repeat=2), key=lambda turns: sum(t != turn for t in turns)):
            (ax, ay), (bx, by) = footprint(a, ta), footprint(b, tb)
            wide_a, wide_b = cells(ax, T / 2), cells(bx, T / 2)  # the wall is one side, so half a board
            if wide_a + wide_b <= nx and na * cells(ay) <= ny and nb * cells(by) <= ny:
                return bt, [Zone(a, na, ta, "W"), Zone(b, nb, tb, "E")], 1
    return None


def zoned(lines, cap, box, turn):
    """Full boxes as in `separate`; the part-filled ones are paired up, two part types zoned in one box."""
    specs, rests = [], []
    for part, quantity in lines:
        full, left = split(part, quantity, cap, box, turn)
        specs += [boxed(bt, [Zone(part, n, t)], times) for bt, n, t, times in full]
        rests += [(part, n, bt, t) for bt, n, t, _ in left]
    while rests:
        part, n, bt, t = rests.pop(0)
        shared = None
        for i, (other, m, *_) in enumerate(rests):
            shared = None if is_round(part) or is_round(other) else share(part, n, other, m, cap, box, turn)  # round parts keep their cradle box
            if shared:
                del rests[i]
                break
        specs.append(shared or boxed(bt, [Zone(part, n, t)]))
    return specs


def stacked(lines, cap, box, turn):
    """Rule 11 across part types: every part type in layers, the heaviest lowest, each box filled before the next is started,
    in the box type that ships the least volume, then the fewest boxes; a part-filled box after full ones goes in the smallest type its
    parts stack in, as in `split`. Round parts keep a box of their own, as in `separate`."""
    flat = sorted(((part, quantity) for part, quantity in lines if not is_round(part)), key=lambda line: -line[0]["mass"])

    def last(group, bt):  # as the parts are turned for bt, which always takes them
        return boxed(next(each for each in sorted(BOXES, key=volume) if load(group) <= limit(each, cap) and layered(each, group)), group)

    def fill(bt):
        specs, group = [], []
        for part, left in flat:
            t, room = capacity(bt, part, cap, turn)[1], limit(bt, cap)
            while left:
                k = max_layered(bt, group, part, t, min(left, by_weight(room - load(group), part)))
                if not k and not group:
                    return None  # it doesn't go in this box type at all
                if k and not group and k < left:
                    full = (left - 1) // k  # fill identical full boxes at once, leaving the last box in `group` for the next part type
                    specs.append(boxed(bt, [Zone(part, k, t)], full))
                    left -= full * k
                    continue
                if k:
                    group, left = group + [Zone(part, k, t)], left - k
                if left:  # the box is full: a new one
                    specs.append(boxed(bt, group))
                    group = []
        specs += [last(group, bt) if specs else boxed(bt, group)] if group else []
        merged = []  # boxes packed alike are one line, counted
        for spec in specs:
            alike = merged and merged[-1][:2] == spec[:2]
            merged[-1:] = [(spec[0], spec[1], merged[-1][2] + spec[2])] if alike else merged[-1:] + [spec]
        return merged

    def option(bt):
        specs = fill(bt)
        return specs and (shipped(specs), bt, specs)

    options = [o for o in map(option, [box] if box else BOXES) if o] or [o for o in map(option, BOXES) if o]
    if not options:  # no one box type stacks them all: this way doesn't pack the order, rather than packing some of it
        return []
    return separate([line for line in lines if is_round(line[0])], cap, box, turn) + min(options, key=lambda o: o[0])[2]


GROUPINGS = {"separate": separate, "zoned": zoned, "stacked": stacked}  # how a candidate puts part types in boxes, by name


def candidates(order):
    """Every way an order is tried: each box type preferred, each turn preferred, one part type per box, two zoned in one or
    every part type stacked in layers, and the parts centred or against the walls."""
    groupings = tuple(GROUPINGS) if sum(not is_round(part) for part, _ in items(order)) > 1 else ("separate",)
    return [{"grouping": g, "box": b, "turn": t, "center": c} for g in groupings for b in (None, *BOXES) for t in (None, 0, 90) for c in (True, False)]
