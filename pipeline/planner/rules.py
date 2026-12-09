"""The box, its grid and the catalog's sizes, and the small rules that count with them. docs/planner-inputs.md says where each value comes from."""
from math import ceil, floor, inf, sqrt
from typing import NamedTuple

IN = 25.4
P = 4 * IN            # pitch: one cell
T = 0.75 * IN         # every board
H = 12 * IN           # inside height of every stock box
D6 = 6 * IN           # slides along the box are this low, so that a bar can cross them; lower still beside lower parts
DECK = IN             # between two layers: a ¾ in sheet with a ¼ in grooved top, built as the floor is
PLAY = 3.0            # a part may move this much; a wider gap needs a filler
CLEAR = 1.0           # the least room a part needs to go into its bay: half a mm each side, as a board has in its slot
BAR = 1.5 * IN        # b1.5, the hold-down bar
STEP = 0.125 * IN     # packing comes in eighths of an inch
WEDGE = (6 * IN, 0.25 * IN, 0.75 * IN)  # long, thin end, thick end
REACH = 0.5 * IN - 0.5                  # how far a board end sits into its wall slot
LANE = 4                                # v6f cradle: one V every 4 cells
V_WIDE, V_DEEP = 5 * IN, 2.5 * IN       # that V, cut down from the cradle's top edge
BOXES = {"B16": (4, 4), "B24": (6, 6), "B40": (10, 10), "B64": (16, 8)}  # cells along x and along y
# shortcut: untested placeholders, kg of parts per box; replace with rated loads once a box has been load tested.
LIMIT = {"B16": 30, "B24": 50, "B40": 200, "B64": 250}


class Zone(NamedTuple):
    """Where one part type goes in a box: how many, which way turned, and on which layer. A box's zones are its contents."""
    part: dict
    n: int                   # how many
    turn: int                # 0 or 90
    side: str | None = None  # None: the whole box is its grid; "W" or "E": a strip against that end wall (rule 10)
    layer: int = 0           # rule 11: 0 on the floor, 1 on the deck over it, and so on


def cells(size, board=T):
    """Rule 1: the cells a part takes along one axis, with half a board each side, or half a board and a wall (board=T/2),
    and room to put it in."""
    return ceil((size + board + CLEAR) / P)


def eighths(gap):
    """Rule 7: the packing behind a wedge pair, in eighths of an inch. It leaves the pair half a step to drive."""
    return max(0, floor((gap - T) / STEP - 0.5 + 1e-9))


def cradled(body):
    """Rule 9: how high a round part's axis lies in its V cradles. It sits r x sqrt(2) above the V's point."""
    return D6 - V_DEEP + body / 2 * sqrt(2)


def held(top):
    """Check 10 for the top of a box's highest parts: under the lid, with the lid within PLAY of them or room for a bar."""
    return top <= H and (H - top <= PLAY or top + BAR <= H)


def outside(bt):
    nx, ny = BOXES[bt]
    return [nx * P + 2 * IN, ny * P + 2 * IN, 89 + T + H + T]  # skids, floor, inside, lid


def volume(bt):
    x, y, z = outside(bt)
    return x * y * z / 1e9  # shipped volume, cubic metres


def shipped(specs):
    """[(box type, ..., how many such boxes)] -> (the volume they ship, how many boxes): rule 3 keeps both least, in that order."""
    return sum(volume(bt) * times for bt, *_, times in specs), sum(times for *_, times in specs)


def limit(bt, cap):
    """The kg of parts a box of type bt may carry: its own limit, or the order's own limit per box (cap) where that is lower."""
    return min(LIMIT[bt], cap or inf)


def load(lines):
    """The kg of parts in [(part, how many, ...)]."""
    return sum(part["mass"] * n for part, n, *_ in lines)


def by_weight(kg, part):
    """How many of a part kg of room takes."""
    return floor(kg / part["mass"] + 1e-9)


def footprint(part, turn):
    size = part["size"]
    return (size["length"], size["width"]) if turn == 0 else (size["width"], size["length"])


def is_round(part):
    return bool(part.get("bodyDiameter"))


def items(order):
    """[(part, quantity)], one per order line."""
    parts = {part["partNumber"]: part for part in order["parts"]}
    return [(parts[line["partNumber"]], line["quantity"]) for line in order["lines"]]
