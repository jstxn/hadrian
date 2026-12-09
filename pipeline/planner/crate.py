"""One box as it is filled: every piece put in it, the wedges and packing that close each gap (rule 7), and its pick list."""
from collections import Counter
from math import floor, inf

from .catalog import PACKING, pull
from .rules import BOXES, IN, PLAY, REACH, STEP, WEDGE, P, T, eighths

PICKS = ("slide", "deck", "cradle", "holddown", "bar", "wedges", "packing")  # the order a pick list is read in


def rounded(lengths):
    """Lengths as a plan gives them: to a thousandth of a mm."""
    return [round(v, 3) for v in lengths]


class Crate:
    """One box as it is filled: every piece put in it, its pick list, and what checks 9 and 10 find in it."""

    def __init__(self, bt):
        self.nx, self.ny = BOXES[bt]
        self.L, self.W = self.nx * P, self.ny * P
        self.pieces, self.picks, self.loose, self.unheld, self.warnings = [], Counter(), [], [], []

    def add(self, kind, piece, label, at, size, **more):
        self.pieces.append(dict(kind=kind, piece=piece, label=label, at=rounded(at), size=rounded(size), **more))
        if kind != "part":
            self.picks[kind, piece, more.get("thicknessIn"), cut(kind, size)] += 2 if kind == "wedges" else 1

    def across(self, kind, piece, label, k, z, tall, **more):
        """A board across the box in groove xk, its ends in the wall slots: a slide, a cradle, a hold-down or a bar, standing on z."""
        self.add(kind, piece, label, (k * P - T / 2, -REACH, z), (T, self.W + 2 * REACH, tall), groove=f"x{k}", **more)

    def place(self, part, at, size, **more):
        """A part in its bay, labelled by its part number and description."""
        name = part["partNumber"]
        self.add("part", name, f"{name}: {part['description']}".rstrip(": "), at, size, **more)

    def close(self, name, axis, face, out, mid, gap, room, wedge, z=0, tall=inf):
        """Rule 7: close the gap beside a part. face = that side of the part, out = +1 or -1, the way the gap opens;
        mid and room = the middle and the length of the bay side the fillers stand along; z = the floor they stand on,
        tall = the part's height: wedges and packing are cut down to a lower part, so a bar or a deck lies flat on it."""
        if gap <= PLAY:
            return
        packing = eighths(gap)
        pair = gap - packing * STEP  # what the two wedges make up between them
        long, thin, thick = WEDGE
        run = long + (thin + thick - pair) * long / (thick - thin)  # the pair's length once driven tight
        alone = floor(gap / STEP + 1e-9)  # where the pair is too long for its bay: packing alone, if what it leaves is play
        if gap < T:
            self.loose.append(f"{name}: the {gap:.1f} mm gap along {axis} is too wide to leave and too narrow for a wedge pair: shims.")
        elif run > room and gap - alone * STEP > PLAY:
            self.loose.append(f"{name}: the wedge pair for the {gap:.1f} mm gap along {axis} is {run:.0f} mm long and its bay side is {room:.0f} mm.")
        else:
            fillers = (("packing", "packing", f"packing {alone / 8:g} in: a strip closing {gap:.1f} mm beside {name}", 0, alone * STEP, min(long, room),
                        {"thicknessIn": alone / 8}),) if run > room else (
                ("wedges", wedge, f"{wedge}: a pair of folding wedges closing {gap:.1f} mm beside {name}", 0, pair, run, {}),
                ("packing", "packing", f"packing {packing / 8:g} in: a strip behind the wedges beside {name}", pair, gap, long, {"thicknessIn": packing / 8}))
            for kind, piece, label, a, b, length, more in fillers:
                if b - a > 1e-9:
                    at, size = (face + out * a if out > 0 else face - b, mid - length / 2), (b - a, length)
                    if axis == "y":
                        at, size = at[::-1], size[::-1]
                    self.add(kind, piece, label, (*at, z), (*size, min(int(wedge[1:]) * IN, tall)), **more)
                    if more.get("thicknessIn", 0) > PACKING[-1]:
                        self.warnings.append(f"packing {more['thicknessIn']:g} in beside {name} is not in the catalog: stock strips are {PACKING[-1]:g} in at most.")


def cut(kind, size):
    """One piece as it is cut, in mm, longest side first. A d12 is as long as the box it runs across, and packing as tall as its
    wedges, so one code can come in more than one size. Wedges are laid as pairs; one wedge is the catalog's, its thick end given."""
    if kind == "wedges":
        size = (WEDGE[0], size[2], WEDGE[2])
    return tuple(round(v, 1) for v in sorted(size, reverse=True))


def pick_list(picks):
    """{(kind, piece, thicknessIn, size): count} as the plan lists it: a line for each code in each size, counting single pieces,
    with the part number of the stock item it is pulled as (catalog.pull; None: not in the catalog).
    Only packing has a thickness: it is cut to its gap in eighths of an inch."""
    lines = sorted(picks.items(), key=lambda line: (PICKS.index(line[0][0]), line[0][1], line[0][2] or 0, line[0][3]))
    return [{"piece": piece, "kind": kind, "partNumber": pull(piece, thick, size), "thicknessIn": thick, "sizeMm": list(size), "count": n}
            for (kind, piece, thick, size), n in lines]
