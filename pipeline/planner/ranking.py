"""The priority list, and the plan an order gets: the strategies the workers found, scored on it and ranked, or none where a check stopped it."""
from .rules import items, load, shipped

KEEP = 5              # crate strategies suggested per order: the best of the distinct plans found
# The priority list: what ranks one plan above another. Each rule rates a plan 1 (worst) to 5 (best) on one measure, by
# fixed steps, and counts its weight times over; the highest total ranks first, and an equal total goes to the plan that
# ships less volume (rank).
# shortcut: the steps and weights are a first guess; set them from Hadrian's freight, labour and damage costs once known.
PRIORITIES = {  # rule: (weight, what it measures, the measure that rates 5, 4, 3 and 2: past the last rates 1, best is "low" or "high")
    "checks": (10, "Checks 8 to 10 flagged: a gap nothing closes, or a part nothing holds down. A flag costs more than the other rules can make up.", (0,), "low"),
    "volume": (3, "Volume shipped, against the plan that ships the least: empty space is paid for in freight.", (1, 1.25, 1.5, 2), "low"),
    "boxes": (2, "Crates to build, handle and track, against the plan with the fewest.", (0, 1, 2, 4), "low"),
    "walls": (2, "Parts that touch a wall, where a knock from outside reaches them.", (0, 0.25, 0.5, 0.75), "low"),
    "balance": (1, "How far the load sits off each box's centre, as a share of half the box: a fork lifts a centred load level.", (0.05, 0.15, 0.3, 0.5), "low"),
    "pieces": (1, "Packing pieces to cut and fit for each part: slides, decks, cradles, bars, wedges and packing.", (4, 8, 12, 20), "low"),
}
SHOWN = {"checks": "{:g} flagged", "volume": "{:.2f}× the least", "boxes": "{:+g} on the fewest", "walls": "{:.0%} of parts",
         "balance": "{:.0%} off centre", "pieces": "{:.1f} a part"}  # how each rule's measure reads
SCHEMA = {"schema": "plan", "schemaVersion": "1.1.0"}  # what a plan says it is: schema.Plan declares its shape


def measures(order, boxes, checks):
    """What a plan measures on each rule of the priority list (PRIORITIES). Volume and boxes are its own here; rank compares them."""
    mass = {part["partNumber"]: part["mass"] for part in order["parts"]}

    def parts(box):
        return [piece for piece in box["pieces"] if piece["kind"] == "part"]

    def touches(box, part):  # within half a mm of a wall
        (x, y, _), (sx, sy, _), (L, W, _) = part["at"], part["size"], box["inside"]
        return min(x, y, L - x - sx, W - y - sy) < 0.5

    def off_centre(box):  # the load's centre against the box's, as a share of half the box, the worse way
        (L, W, _), placed = box["inside"], parts(box)
        kg = sum(mass[part["piece"]] for part in placed)
        return max(abs(sum(mass[p["piece"]] * (p["at"][axis] + p["size"][axis] / 2) for p in placed) / kg - side / 2) / (side / 2)
                   for axis, side in ((0, L), (1, W)))

    volume, count = shipped([(box["boxType"], box["count"]) for box in boxes])
    placed = sum(box["count"] * len(parts(box)) for box in boxes)
    return {"checks": sum(c["result"] == "flag" for c in checks),
            "volume": volume, "boxes": count,  # made relative in rank
            "walls": sum(box["count"] * touches(box, p) for box in boxes for p in parts(box)) / placed,
            "balance": sum(box["count"] * off_centre(box) for box in boxes) / count,
            "pieces": sum(box["count"] * pick["count"] for box in boxes for pick in box["pickList"]) / placed}


def rate(measure, steps, best):
    """A measure rated 1 to 5: 5 at or past the first step, 4 at the second, and so on; past them all, 1."""
    return 5 - next((i for i, step in enumerate(steps) if (measure >= step if best == "high" else measure <= step + 1e-9)), 4)


def scale(rule, steps, best):
    """The steps of a rule, as the scorecard says them: "5 at 40% full or more, 4 at 25%, ..."."""
    sign = "or more" if best == "high" else "or less"
    said = [SHOWN[rule].format(step) for step in steps]
    return ", ".join([f"5 at {said[0]} {sign}", *(f"{4 - i} at {each}" for i, each in enumerate(said[1:]))]) + ", else 1"


def scored(measured):
    """A plan's measures against the priority list -> (its score, the rating and points rule by rule)."""
    rows = []
    for rule, (weight, about, steps, best) in PRIORITIES.items():
        rating = rate(measured[rule], steps, best)
        rows.append({"rule": rule, "about": about, "scale": scale(rule, steps, best), "measure": round(measured[rule], 3),
                     "shown": SHOWN[rule].format(measured[rule]), "rating": rating, "weight": weight, "points": rating * weight})
    return sum(row["points"] for row in rows), rows


def rank(order, checks, results):
    """The distinct plans the workers found, best first: the highest score on the priority list (PRIORITIES), then the least volume."""
    def flags(strategy):
        return [c for c in strategy["checks"] if c["result"] == "flag"]

    tried, results = len(results), [r for r in results if r]  # None: a way the order doesn't pack

    # volume and boxes against the leanest plan found, among those no check flags if there are any
    base = [r["measures"] for r in results if not r["measures"]["checks"]] or [r["measures"] for r in results]
    least, fewest = min(m["volume"] for m in base), min(m["boxes"] for m in base)
    for result in results:
        measured = result.pop("measures")
        result["score"], result["scoring"] = scored({**measured, "volume": measured["volume"] / least, "boxes": measured["boxes"] - fewest})
    distinct = {}
    for result in sorted(results, key=lambda s: (-s["score"], s["volumeM3"])):  # stable: a full tie keeps the order the candidates came in
        distinct.setdefault(tuple(result.pop("key")), result)
    ranked, dropped = list(distinct.values()), []
    carton = any(c["n"] == 6 and c["result"] == "flag" for c in checks)
    if carton:  # a carton may do, so a crate that would leave parts loose isn't offered
        dropped = [{"name": s["name"], "how": s["how"], "reason": " ".join(c["reason"] for c in flags(s))} for s in ranked if flags(s)]
        ranked = [s for s in ranked if not flags(s)]
    ranked = ranked[:KEEP]
    if carton:
        ranked.append({"name": "Carton, no crate", "how": "Small and light enough for a heavy-duty carton", "boxes": [], "boxCount": 0,
                       "netKg": round(load(items(order)), 3), "volumeM3": 0, "pickList": [], "checks": [],
                       "score": None, "scoring": [],
                       "warnings": ["A carton isn't designed here: its size and padding are the packer's choice."]})
    for number, strategy in enumerate(ranked, 1):
        strategy.update(rank=number, checks=checks + strategy["checks"])
    best = ranked[0]
    return {**SCHEMA, "outcome": "crates" if best["boxes"] else "carton", "summary": f"{best['name']}: {best['how'].lower()}.",
            "checks": checks, "strategies": ranked, "dropped": dropped, "tried": tried, "found": len(distinct)}


def stopped(checks, stop):
    """The plan for an order a check stopped: its checks, and no strategies."""
    return {**SCHEMA, "outcome": stop, "summary": checks[-1]["reason"], "checks": checks, "strategies": [], "dropped": [], "tried": 0, "found": 0}
