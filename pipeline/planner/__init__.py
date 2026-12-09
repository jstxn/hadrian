"""Step 2 of the pipeline: an order in, ranked packing strategies out.

    uv run python -m unittest tests.test_planner

The counting rules of the slotted-grid crate (docs/HANDOFF.md section 10). Their pick lists, bays and gaps are checked
against what crate-model/grid_crate.py reports for the same layouts: fixtures/engine-orders.json and engine-mixed.json.

Lengths are mm and masses kg. A box is measured from its inside north-west corner at floor level: x runs east,
y runs south, z runs up. Grooves are named as the engine names them: x5 is the fifth grid line from the west
wall and its slide runs across the box, y5 is the fifth from the north wall and its slide runs along it.
A piece's "at" is its low corner and "size" its extent along x, y and z.

Rule 11 stacks parts in layers: a layer is as tall as its parts and PLAY, has its own grid of slides cut to that height,
and carries a deck for the next layer; the heaviest parts go lowest, and the lid or a bar holds the top layer.
"""
from .checks import evaluate, order_checks
from .ranking import rank, stopped
from .strategies import candidates


def plan(order):
    """The whole of it in one process: what the web service's workers do between them."""
    checks, stop = order_checks(order)
    return stopped(checks, stop) if stop else rank(order, checks, [evaluate(order, c) for c in candidates(order)])
