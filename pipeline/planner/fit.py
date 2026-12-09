"""How many parts a box takes: on its floor (rule 2), in cradles (rule 9) or in layers (rule 11)."""
from .rules import BOXES, CLEAR, DECK, LANE, PLAY, H, P, Zone, by_weight, cells, cradled, footprint, held, is_round, limit


def capacity(bt, part, cap, turn=None):
    """Rule 2, or rule 9 for a round part: how many of one part type a box takes.
    -> (parts per box, their turn, how many fit before the weight limit). cap = the order's own limit per box."""
    nx, ny = BOXES[bt]
    size = part["size"]
    most = by_weight(limit(bt, cap), part)
    if is_round(part):  # it lies along the box in a lane of V cuts, clear of the floor and of the lid
        axis = cradled(part["bodyDiameter"])
        fits = size["length"] + CLEAR <= nx * P and size["width"] + CLEAR <= LANE * P and size["height"] / 2 <= axis <= H - size["height"] / 2
        fit = ny // LANE if fits else 0
        return min(fit, most), 0, fit
    if size["height"] > H:
        return 0, 0, 0

    def option(t):
        cx, cy = (cells(side) for side in footprint(part, t))
        # one column, wall to wall, closed only by a slide along the box: on a tie the other turn is kept
        alone = nx // cx == 1 and cx == nx and cy < ny
        top, decked = per_layer(bt, part, t)
        return top + (layers(size["height"]) - 1) * decked, not alone, -t

    fit, _, t = max(option(t) for t in ((0, 90) if turn is None else (turn,)))
    return min(fit, most), -t, fit


def per_layer(bt, part, turn):
    """Rule 11: the parts of one type a layer takes -> (as the top layer, as a layer with a deck on it). A deck rests on its layer's
    slides across the box, so under one every column has a slide on both sides: the columns stand a cell clear of each end wall."""
    nx, ny = BOXES[bt]
    cx, cy = (cells(side) for side in footprint(part, turn))
    return (nx // cx) * (ny // cy), max(0, nx - 2) // cx * (ny // cy)


def layers(h):
    """Rule 11: how many layers of parts h tall stack in a box, a deck between each two and the top one held."""
    n = 1
    while held(n * (h + PLAY + DECK) + h):
        n += 1
    return n


def layered(bt, group):
    """Rule 11: [(part, how many, turn)] in one box, layer by layer from the floor, the heaviest parts lowest
    -> its zones, each on its layer, or None if they don't fit. A layer fills across before the next starts:
    one with a deck on it takes what fits a cell clear of the end walls, the top one what fits the floor."""
    if is_round(group[0][0]):
        return [Zone(*group[0])]  # rule 9: in cradles, one layer
    zones = []
    group = sorted(group, key=lambda line: -line[0]["mass"])
    for i, (part, n, turn, *_) in enumerate(group):
        top, decked = per_layer(bt, part, turn)
        while n:
            k = n if i == len(group) - 1 and n <= top else min(n, decked)
            if not k:
                return None
            zones.append(Zone(part, k, turn, layer=len(zones)))
            n -= k
    floor = sum(part["size"]["height"] + PLAY + DECK for part, *_ in zones[:-1])  # one layer is laid out as ever, and check 10 says if it is held
    return zones if len(zones) == 1 or held(floor + zones[-1].part["size"]["height"]) else None


def max_layered(bt, group, part, turn, most):
    """The most of `part` (at most `most`) that stack onto `group` in box type `bt` (rule 11), or 0 if none fit."""
    h = part["size"]["height"]
    if most <= 0 or h > H:
        return 0
    top, decked = per_layer(bt, part, turn)
    on_top = not group or part["mass"] <= min(p["mass"] for p, *_ in group)
    cap_1 = top if on_top else decked
    if not cap_1:
        return 0
    # held() has a dead zone between BAR and PLAY under the lid, so check every reachable layer ceiling directly (at most ~12)
    max_layers = 1 if not decked else 2 + max(0, int((H - h) // (h + PLAY + DECK)))
    counts = sorted({min(most, (m - 1) * decked + cap_1) for m in range(1, max_layers + 1)}, reverse=True)
    return next((k for k in counts if layered(bt, group + [Zone(part, k, turn)])), 0)
