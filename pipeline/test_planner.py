"""uv run python -m unittest"""
import json
import unittest
from pathlib import Path

import planner

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLES = {sample["name"]: sample["order"] for sample in json.loads((FIXTURES / "sample-orders.json").read_text())}
MIXED = "Mixed: 2 shafts, 2 housings, 3 brackets"
SHAFT, HOUSING, BRACKET = SAMPLES[MIXED]["parts"]
# what crate-model/grid_crate.py's build() reports for these layouts
ENGINE = {**json.loads((FIXTURES / "engine-orders.json").read_text()), **json.loads((FIXTURES / "engine-mixed.json").read_text())}


def order(*lines, cap=None, **changes):
    """An order of (part, quantity) lines, with `changes` applied to every part."""
    parts = [{**part, **changes} for part, _ in lines]
    return {"lines": [{"line": i, "partNumber": part["partNumber"], "quantity": n} for i, (part, n) in enumerate(lines, 1)],
            "parts": parts, "shipping": {"maxBoxMass": cap}}


def picks(entries):
    """A pick list as the engine writes one: {"d12": 1, "packing 2.125 in": 1}."""
    return {pick["piece"] + (f" {pick['thicknessIn']:g} in" if pick["thicknessIn"] else ""): pick["count"] for pick in entries}


def results(strategy, first=8):
    return {check["n"]: check["result"] for check in strategy["checks"] if check["n"] >= first}


class SampleOrders(unittest.TestCase):
    def test_each_sample_order_gets_its_boxes_and_pick_lists(self):
        shafts = ("B64", [0], {"v6f": 3, "hv6-88": 3, "w8": 4, "packing 2.875 in": 2})
        cases = [  # the order, its best strategy, and that strategy's boxes as (type, turn of each part type, pick list)
            ("1 bracket", "1 × B16", [("B16", [90], {"d12": 1, "b1.5": 1, "w4": 4, "packing 2.125 in": 1, "packing 1 in": 1})]),
            ("4 housings", "1 × B40", [("B40", [0], {"d12": 1, "d6": 1, "b1.5": 2, "w4": 16, "packing 1.625 in": 4, "packing 1.25 in": 4})]),
            ("2 shafts", "1 × B64", [shafts]),
            ("8 brackets", "1 × B64", [("B64", [90], {"d12": 4, "d6": 1, "b1.5": 4, "w4": 32, "packing 2.125 in": 2,
                                                      "packing 0.625 in": 8, "packing 1.75 in": 6})]),
            (MIXED, "1 × B64 + 1 × B40", [shafts, ("B40", [0, 0], {
                "d12": 2, "d6-5": 1, "d6-4": 3, "b1.5": 2, "w4": 20, "packing 1.625 in": 2, "packing 1.25 in": 2,
                "packing 0.625 in": 3, "packing 2.125 in": 1, "packing 1.75 in": 2})]),
        ]
        for name, best, boxes in cases:
            with self.subTest(name):
                top = planner.plan(SAMPLES[name])["strategies"][0]
                self.assertEqual(top["name"], best)
                self.assertEqual([(box["boxType"], [c["turn"] for c in box["contents"]], picks(box["pickList"])) for box in top["boxes"]], boxes)
                self.assertEqual(results(top), {8: "pass", 9: "pass", 10: "pass"})

    def test_the_mixed_order_takes_two_boxes_zoned_and_three_with_one_part_type_per_box(self):
        strategies = planner.plan(SAMPLES[MIXED])["strategies"]
        zoned, shared = strategies[0], strategies[0]["boxes"][1]
        self.assertEqual((zoned["how"], zoned["boxCount"], zoned["netKg"]), ("Two part types zoned in one box", 2, 142.1))
        self.assertEqual(shared["netKg"], 88.1)
        self.assertEqual([(c["partNumber"], c["count"], c["side"]) for c in shared["contents"]], [("PART-003", 2, "W"), ("PART-001", 3, "E")])
        self.assertEqual({p["groove"]: p["piece"] for p in shared["pieces"] if p["kind"] in ("slide", "bar")},
                         {"x5": "d12", "x6": "d12", "y5": "d6-5", "y3": "d6-4", "y6": "d6-4", "y9": "d6-4", "x2": "b1.5", "x8": "b1.5"})
        self.assertIn("d6-5 (a 5-cell short slide) is a proposed piece, not in the catalog.", zoned["warnings"])
        self.assertEqual(next(s["boxCount"] for s in strategies if s["how"] == "One part type per box"), 3)

    def test_a_small_light_order_is_offered_a_carton(self):
        plates, bracket = planner.plan(SAMPLES["200 plates"]), planner.plan(SAMPLES["1 bracket"])
        for result in (plates, bracket):
            self.assertEqual({c["n"]: c["result"] for c in result["checks"]}[6], "flag")
        # the grid can't hold a part this small, so no crate is offered beside the carton
        self.assertEqual((plates["outcome"], [s["name"] for s in plates["strategies"]]), ("carton", ["Carton, no crate"]))
        self.assertIn("no groove passes over it", plates["dropped"][0]["reason"])
        self.assertIn("9.2 kg", plates["checks"][5]["reason"])
        # a bracket packs cleanly, so its crates stay ahead of the carton
        self.assertEqual((bracket["outcome"], bracket["strategies"][-1]["name"]), ("crates", "Carton, no crate"))


class AgainstTheEngine(unittest.TestCase):
    def assert_same_layout(self, box, parts, pick_lists, lengths, warnings):
        mine = [p for p in box["pieces"] if p["kind"] == "part"]
        self.assertEqual(len(mine), len(parts))
        for part, theirs in zip(mine, parts):  # the engine reports to 0.1 mm
            for got, want in zip(part["bay"] + part["gaps"], theirs["bay_mm"] + theirs["slack_mm"]):
                self.assertAlmostEqual(got, want, delta=0.06)
        # the engine was handed a bar for every part; the rule is one bar per column, so bars are counted in SampleOrders
        fillers = {piece: sum(each.get(piece, 0) for each in pick_lists) for picks in pick_lists for piece in picks if piece[0] in "wp"}
        slides = {piece: n for piece, n in pick_lists[0].items() if piece[0] not in "wpb"}
        self.assertEqual({piece: n for piece, n in picks(box["pickList"]).items() if piece != "b1.5"}, {**slides, **fillers})
        for piece in (p for p in box["pieces"] if p["kind"] in ("slide", "cradle")):
            across = piece["groove"][0] == "x"
            self.assertAlmostEqual(piece["size"][1 if across else 0], lengths.get(piece["piece"], lengths["across" if across else "along"]), delta=0.06)
        self.assertEqual(sorted(w for w in box["warnings"] if w.startswith("Groove")), sorted(warnings))

    def test_bays_gaps_picks_slide_lengths_and_warnings_match_the_engine(self):
        cases = [  # the engine's case, then the same box here: its type and (part, how many, turn, side)
            ("E 1 bracket B16", "B16", (BRACKET, 1, 90, None)),
            ("D 1 bracket B24", "B24", (BRACKET, 1, 0, None)),
            ("A 4 housings B40", "B40", (HOUSING, 4, 0, None)),
            ("B 2 shafts B64", "B64", (SHAFT, 2, 0, None)),
            ("C 8 brackets B64", "B64", (BRACKET, 8, 0, None)),
            ("C2 8 brackets B64 turned", "B64", (BRACKET, 8, 90, None)),
        ]
        for name, bt, zone in cases:
            with self.subTest(name):
                engine = ENGINE[name]
                self.assert_same_layout(planner.lay_out(bt, [zone]), engine["parts"], [engine["pick_list"]], engine["slide_length_mm"], engine["warnings"])
        with self.subTest("M mixed B40"):  # the engine drew the two part types of this box one at a time
            housings, brackets = ENGINE["M mixed B40, housings"], ENGINE["M mixed B40, brackets"]
            self.assert_same_layout(planner.lay_out("B40", [(HOUSING, 2, 0, "W"), (BRACKET, 3, 0, "E")]), housings["parts"] + brackets["parts"],
                                    [housings["pick_list"], brackets["pick_list"]], housings["slide_length_mm"], housings["warnings"])


class Checks(unittest.TestCase):
    def test_an_order_that_cannot_be_planned_stops_at_its_check(self):
        cases = [  # what is wrong, the order, the outcome, the check that fails
            ("no mass", order((BRACKET, 1), mass=None), "ask_customer", 5),
            ("too tall for the set", order((BRACKET, 1), size={"length": 360, "width": 220, "height": 310}), "custom_crate", 7),
            ("too long for the set", order((BRACKET, 1), size={"length": 1700, "width": 220, "height": 258}), "custom_crate", 7),
            ("one part over the handling limit", order((BRACKET, 1), cap=20), "over_limit", 8),
        ]
        for name, bad, outcome, n in cases:
            with self.subTest(name):
                result = planner.plan(bad)
                self.assertEqual((result["outcome"], result["strategies"]), (outcome, []))
                self.assertEqual((result["checks"][-1]["n"], result["checks"][-1]["result"]), (n, "fail"))

    def test_a_part_takes_half_a_board_less_against_an_end_wall_than_in_a_grid(self):
        wide = {**BRACKET, "size": {"length": 395, "width": 220, "height": 258}}  # 395 + 19.05 runs into a fifth cell, 395 + 9.525 doesn't
        self.assertEqual(planner.capacity("B40", wide, None, turn=0), (6, 0, 6))    # two 5-cell columns of three
        zoned = planner.lay_out("B40", [(wide, 3, 0, "W"), (BRACKET, 3, 0, "E")])
        self.assertEqual(sorted(p["groove"] for p in zoned["pieces"] if p["piece"] == "d12"), ["x4", "x6"])

    def test_a_handling_limit_means_fewer_parts_per_box(self):
        by_hand = order((BRACKET, 8), cap=50)  # 21.5 kg each: two to a box, where a B64 would take all eight
        strategies = planner.plan(by_hand)["strategies"]
        self.assertEqual((strategies[0]["name"], strategies[0]["boxes"][0]["netKg"]), ("4 × B24", 43.0))
        self.assertTrue(all(box["netKg"] <= 50 for strategy in strategies for box in strategy["boxes"]))
        in_b40 = planner.evaluate(by_hand, {"grouping": "separate", "box": "B40", "turn": None})
        self.assertIn("PART-001: 2 per B40 by weight where 6 fit.", in_b40["checks"][0]["reason"])

    def test_a_gap_too_narrow_for_wedges_is_flagged_and_ranks_the_plan_last(self):
        # 386 long in a 4-cell bay beside one slide leaves 10.9 mm: more than 3, less than the 19.05 a wedge pair needs
        long_bracket = {**BRACKET, "mass": 30, "size": {"length": 386, "width": 220, "height": 258}}
        flagged = planner.evaluate(order((long_bracket, 1)), {"grouping": "separate", "box": "B24", "turn": 0})
        self.assertEqual(results(flagged), {8: "pass", 9: "flag", 10: "pass"})
        self.assertIn("10.9 mm gap along x", flagged["checks"][1]["reason"])
        ranked = [results(s)[9] for s in planner.plan(order((long_bracket, 1)))["strategies"]]
        self.assertEqual(ranked, sorted(ranked, key="flag".__eq__))
        self.assertIn("flag", ranked)

    def test_a_part_is_held_by_a_bar_or_by_the_lid_or_flagged(self):
        def tall(height):
            return planner.lay_out("B16", [({**BRACKET, "size": {"length": 360, "width": 220, "height": height}}, 1, 90, None)])
        self.assertEqual((picks(tall(258)["pickList"])["b1.5"], tall(258)["unheld"]), (1, []))     # a bar on top, clear of the lid
        self.assertEqual(("b1.5" in picks(tall(303)["pickList"]), tall(303)["unheld"]), (False, []))  # within 3 mm of the lid
        self.assertIn("too close for a bar", tall(290)["unheld"][0])                        # 14.8 mm under it: neither


if __name__ == "__main__":
    unittest.main()
