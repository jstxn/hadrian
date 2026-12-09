"""Checks 1 to 10: on the order before anything is packed, then 8 to 10 on each way a worker packs it."""
import json
from collections import Counter

from .crate import pick_list
from .fit import capacity
from .layout import lay_out
from .ranking import measures
from .rules import BOXES, items, limit, load
from .strategies import GROUPINGS

CARTON = (25, 600)    # kg and mm: an order no heavier and with no side longer than this may only need a carton
CHECKS = {1: "Submission complete", 2: "Files present", 3: "Identity agrees", 4: "Size agrees", 5: "Mass known",
          6: "Crate warranted", 7: "Fits the set", 8: "Weight", 9: "Gaps close", 10: "Held down"}


def check(n, result, reason):
    """result: pass, flag (go on, but someone should look), fail (the order stops here) or skipped."""
    return {"n": n, "name": CHECKS[n], "result": result, "reason": reason}


def found(n, findings, clean):
    """Check 9 or 10 on what the boxes leave: flagged, saying what was found, or passed, saying `clean`.
    Two findings of a kind say it; the rest are counted."""
    findings = list(dict.fromkeys(findings))
    said = " ".join(findings[:2] + ([f"And {len(findings) - 2} more like these."] if len(findings) > 2 else []))
    return check(n, "flag" if findings else "pass", said or clean)


def evaluate(order, candidate):
    """One worker's task: pack the whole order one way and run checks 8 to 10 on what comes out."""
    cap = order["shipping"]["maxBoxMass"]
    specs = GROUPINGS[candidate["grouping"]](items(order), cap, candidate["box"], candidate["turn"])
    boxes = [dict(lay_out(bt, zones, candidate.get("center", True)), box=number, count=times) for number, (bt, zones, times) in enumerate(specs, 1)]
    types, picks = Counter(), Counter()
    for box in boxes:
        types[box["boxType"]] += box["count"]
        picks.update({(pick["kind"], pick["piece"], pick["thicknessIn"], tuple(pick["sizeMm"])): pick["count"] * box["count"] for pick in box["pickList"]})
    heaviest = max(boxes, key=lambda box: box["netKg"] / limit(box["boxType"], cap))
    fewer = dict.fromkeys(f"{part['partNumber']}: {n} per {bt} by weight where {fit} fit." for bt, zones, _ in specs if len({z[0]["partNumber"] for z in zones}) == 1
                          for part, _, turn, side, _ in zones if not side for n, _, fit in [capacity(bt, part, cap, turn)] if fit > n)
    loose, unheld = ([text for box in boxes for text in box[key]] for key in ("loose", "unheld"))
    weight = f"The heaviest box carries {heaviest['netKg']:g} kg of parts against a limit of {limit(heaviest['boxType'], cap):g} kg."
    checks = [
        check(8, "pass", " ".join([weight, *fewer])),
        found(9, loose, "Every gap is 3 mm or less, or closed by a wedge pair and packing, or by packing alone where a pair is too long."),
        found(10, unheld, "Every part is under a bar, in cradles, or within 3 mm of the lid or of a deck."),
    ]
    measured = measures(order, boxes, checks)
    return {
        # two candidates can come to the same boxes, turned or placed another way: the plan offered is the better scored
        "key": sorted(json.dumps([box["boxType"], box["count"], [[c["partNumber"], c["count"], c["side"], c["layer"]] for c in box["contents"]]]) for box in boxes),
        "measures": measured,
        "name": " + ".join(f"{types[bt]} × {bt}" for bt in reversed(BOXES) if types[bt]),
        "how": how(boxes),
        "boxes": boxes, "boxCount": measured["boxes"], "netKg": round(sum(box["netKg"] * box["count"] for box in boxes), 3),
        "volumeM3": round(measured["volume"], 3), "pickList": pick_list(picks), "checks": checks,
        "warnings": list(dict.fromkeys(["Box weight limits (30 / 50 / 200 / 250 kg) are untested placeholders."]
                                    + [text for box in boxes for text in box["warnings"]]))}


def how(boxes):
    """How a plan packs, in a few words: by its boxes that hold more than one part type, or more than one layer."""
    if any(c["side"] for box in boxes for c in box["contents"]):
        return "Two part types zoned in one box"
    if any(len({c["partNumber"] for c in box["contents"]}) > 1 for box in boxes):
        return "Part types stacked in layers"
    return "One part type per box" + (", in layers" if any(c["layer"] > 1 for box in boxes for c in box["contents"]) else "")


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
    net, longest = load(lines), max(max(part["size"].values()) for part, _ in lines)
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
