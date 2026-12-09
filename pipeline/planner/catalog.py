"""The stock: every box and packing piece a crate is built from, each a constant with its part number. A plan pulls each
piece as the smallest stock item of its code it can be cut from (pull): slides, wedges and packing are cut lower beside a
lower part, and packing is stocked in eighths of an inch. A piece with none is not in the catalog, and its plan says so
in a warning. docs/catalog.json lists them; schema.py writes it.
"""
from .rules import BAR, BOXES, D6, DECK, IN, REACH, WEDGE, H, P, T, outside

PACKING = [n / 8 for n in range(1, 33)]  # strip thicknesses in inches, ⅛ to 4: each strip as long as a wedge and as high as a w8
SHORT = 4  # cells: the one short slide stocked, d6-4, from an end wall to the far face of the slide 4 cells out


def item(part, kind, code, size, about, box=None, thick=None):
    return {"partNumber": part, "kind": kind, "code": code, "boxType": box, "thicknessIn": thick,
            "sizeMm": [round(v, 1) for v in sorted(size, reverse=True)], "about": about}


def made_for(bt):
    """The pieces made to fit one box type: those across it span its width, those along it its length, ends in the wall slots."""
    nx, ny = BOXES[bt]
    across, along = ny * P + 2 * REACH, nx * P + 2 * REACH
    return [
        ("slide", "d12", (across, H, T), "Slide across the box, 12 in high: cut lower to the height of its layer."),
        ("slide", "d6", (along, D6, T), "Slide along the box, 6 in high so a bar can cross it: cut lower beside lower parts."),
        ("cradle", "v6f", (across, D6, T), "V cradle across the box, 6 in high: a V 5 in wide and 2½ in deep every 4 cells, grooved on top."),
        ("holddown", "hv6-88", (across, D6, T), "Hold-down across the box, 6 in high, its V cut for an 88 mm body: it stacks on a v6f."),
        ("bar", "b1.5", (across, BAR, T), "Hold-down bar across the box, 1½ in high: screwed through each wall into its ends."),
        ("deck", "deck", (nx * P, ny * P, DECK), "Deck between two layers: a ¾ in sheet with a ¼ in grooved top."),
    ]


STOCK = [
    *(item(bt, "box", bt, outside(bt), f"Stock box with lid, {nx} × {ny} cells of 4 in: {round(nx * P, 1):g} × {round(ny * P, 1):g} × "
           f"{round(H, 1):g} mm inside.", bt) for bt, (nx, ny) in BOXES.items()),
    *(item(f"{code.upper()}-{bt}", kind, code, size, about, bt) for bt in BOXES for kind, code, size, about in made_for(bt)),
    item(f"D6-{SHORT}", "slide", f"d6-{SHORT}", (SHORT * P + T / 2 + REACH, D6, T), f"Short slide along the box, {SHORT} cells out from an end wall, "
         "6 in high: cut lower beside lower parts."),
    *(item(code.upper(), "wedges", code, (WEDGE[0], high, WEDGE[2]), f"Folding wedge, 6 in long, ¼ to ¾ in thick, {high / IN:g} in high: "
           "laid in pairs, cut lower beside a lower part.") for code, high in (("w4", 4 * IN), ("w8", 8 * IN))),
    *(item(f"PK-{thick:.3f}", "packing", "packing", (WEDGE[0], 8 * IN, thick * IN), f"Packing strip, {thick:g} in thick: behind a wedge pair "
           "or alone, cut lower beside a lower part.", thick=thick) for thick in PACKING),
]


def pull(piece, thick, size):
    """The part number of the smallest stock item of this code, and for packing this thickness, that a piece of this size
    (mm, longest side first) can be cut from, or None: it is not in the catalog."""
    fits = [stock for stock in STOCK if stock["code"] == piece and stock["thicknessIn"] == thick
            and all(a - b <= 0.1 + 1e-9 for a, b in zip(size, stock["sizeMm"]))]  # both rounded to 0.1 mm, perhaps from either side of a half
    return min(fits, key=lambda stock: stock["sizeMm"], default={}).get("partNumber")
