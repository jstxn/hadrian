"""uv run python -m unittest"""
import json
import time
import unittest
from collections import Counter
from unittest import mock

import planner
from planner import checks, crate, fit, layout, ranking, rules, strategies
from tests import FIXTURES, SAMPLES

MIXED = "Two part types zoned in one box"
SHAFT, HOUSING, BRACKET = SAMPLES[MIXED]["parts"]
# what crate-model/grid_crate.py's build() reports for these layouts
ENGINE = {**json.loads((FIXTURES / "engine-orders.json").read_text()), **json.loads((FIXTURES / "engine-mixed.json").read_text())}


def order(*lines, cap=None, **changes):
    """An order of (part, quantity) lines, with `changes` applied to every part."""
    parts = [{**part, **changes} for part, _ in lines]
    return {"lines": [{"line": i, "partNumber": part["partNumber"], "quantity": n} for i, (part, n) in enumerate(lines, 1)],
            "parts": parts, "shipping": {"maxBoxMass": cap}}


def picks(entries):
    """A pick list as the engine writes one, sizes added together: {"d12": 1, "packing 2.125 in": 1}."""
    counts = Counter()
    for pick in entries:
        counts[pick["piece"] + (f" {pick['thicknessIn']:g} in" if pick["thicknessIn"] else "")] += pick["count"]
    return dict(counts)


def results(strategy, first=8):
    return {check["n"]: check["result"] for check in strategy["checks"] if check["n"] >= first}


class SampleOrders(unittest.TestCase):
    def test_each_sample_order_gets_its_boxes_and_pick_lists(self):
        shafts = ("B64", [0], {"v6f": 3, "hv6-88": 3, "w8": 8, "packing 1 in": 4})  # in the middle of the box: wedges at both ends
        cases = [  # the order, its best strategy, and that strategy's boxes as (type, turn of each part type, pick list)
            ("One part, turned a quarter turn to fit a B16", "1 × B16", [("B16", [90], {"d12": 1, "b1.5": 1, "w4": 4, "packing 2.125 in": 1, "packing 1 in": 1})]),
            ("Irregular parts packed by their bounding box", "1 × B40", [("B40", [0], {"d12": 1, "d6": 1, "b1.5": 2, "w4": 16, "packing 1.625 in": 4, "packing 1.25 in": 4})]),
            ("Round parts on V cradles", "1 × B64", [shafts]),
            ("Many alike parts in one big box", "1 × B64", [("B64", [0], {"d12": 3, "d6": 3, "b1.5": 4, "w4": 32, "packing 0.25 in": 4,  # a row clear of each long wall
                                                     "packing 0.625 in": 4, "packing 1.75 in": 8})]),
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

    def test_a_pick_list_line_is_one_code_in_one_size(self):
        b40 = planner.plan(SAMPLES[MIXED])["strategies"][0]["boxes"][1]["pickList"]
        lines = {(pick["piece"], pick["thicknessIn"]): (pick["kind"], pick["sizeMm"], pick["count"]) for pick in b40}
        self.assertEqual(lines["d12", None], ("slide", [1040.4, 304.8, 19.0], 2))         # as long as the box it crosses
        self.assertEqual(lines["w4", None], ("wedges", [152.4, 101.6, 19.0], 20))         # single wedges, thick end given
        self.assertEqual(lines["packing", 1.625], ("packing", [152.4, 101.6, 41.3], 2))  # cut to its gap
        self.assertEqual([pick["kind"] for pick in b40], sorted((pick["kind"] for pick in b40), key=crate.PICKS.index))

    def test_the_mixed_order_takes_two_boxes_zoned_and_three_or_more_with_one_part_type_per_box(self):
        strategies = planner.plan(SAMPLES[MIXED])["strategies"]
        zoned, shared = strategies[0], strategies[0]["boxes"][1]
        self.assertEqual((zoned["how"], zoned["boxCount"], zoned["netKg"]), ("Two part types zoned in one box", 2, 142.1))
        self.assertEqual(shared["netKg"], 88.1)
        self.assertEqual([(c["partNumber"], c["count"], c["side"]) for c in shared["contents"]], [("PART-003", 2, "W"), ("PART-001", 3, "E")])
        self.assertEqual({p["groove"]: p["piece"] for p in shared["pieces"] if p["kind"] in ("slide", "bar")},
                         {"x5": "d12", "x6": "d12", "y5": "d6-5", "y3": "d6-4", "y6": "d6-4", "y9": "d6-4", "x2": "b1.5", "x8": "b1.5"})
        self.assertIn("d6-5 (a 5-cell short slide) is a proposed piece, not in the catalog.", zoned["warnings"])
        self.assertEqual(min(s["boxCount"] for s in strategies if s["how"] == "One part type per box"), 3)

    def test_every_sample_plans_clean_unless_its_title_says_flagged(self):
        for name, sample in SAMPLES.items():
            with self.subTest(name):
                best = planner.plan(sample)["strategies"][:1]  # none for a custom crate
                self.assertEqual(any(c["n"] >= 8 and c["result"] == "flag" for s in best for c in s["checks"]), name.startswith("Flagged"))  # its own checks

    def test_cylinders_a_motor_and_a_gear_go_in_three_crates_each_its_own_size_and_layout(self):
        best = planner.plan(SAMPLES["Three crates, each its own size and layout"])["strategies"][0]
        self.assertEqual([(b["boxType"], b["count"], [c["partNumber"] for c in b["contents"]]) for b in best["boxes"]],
                         [("B40", 1, ["HC-900"]), ("B24", 1, ["EM-75"]), ("B16", 1, ["SG-320"])])
        kinds = [{p["kind"] for p in b["pieces"]} for b in best["boxes"]]
        self.assertTrue({"cradle", "holddown"} <= kinds[0])  # the cylinders lie in V cradles
        self.assertIn("bar", kinds[1])                       # the motor is under a bar
        self.assertEqual(results(best), {8: "pass", 9: "pass", 10: "pass"})

    def test_a_small_light_order_is_offered_a_carton(self):
        plates, bracket = planner.plan(SAMPLES["No crate: a carton will do"]), planner.plan(SAMPLES["One part, turned a quarter turn to fit a B16"])
        for result in (plates, bracket):
            self.assertEqual({c["n"]: c["result"] for c in result["checks"]}[6], "flag")
        # the grid can't hold a part this small, so no crate is offered beside the carton
        self.assertEqual((plates["outcome"], [s["name"] for s in plates["strategies"]]), ("carton", ["Carton, no crate"]))
        self.assertIn("no groove passes over it", plates["dropped"][0]["reason"])
        self.assertIn("9.2 kg", plates["checks"][5]["reason"])
        # a bracket packs cleanly, so its crates stay ahead of the carton
        self.assertEqual((bracket["outcome"], bracket["strategies"][-1]["name"]), ("crates", "Carton, no crate"))


class AgainstTheEngine(unittest.TestCase):
    """The engine draws every box from its north-west corner, so these layouts are asked for that way (center=False)."""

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
        cases = [  # the engine's case, then the same box here: its type and its one zone
            ("E 1 bracket B16", "B16", rules.Zone(BRACKET, 1, 90)),
            ("D 1 bracket B24", "B24", rules.Zone(BRACKET, 1, 0)),
            ("A 4 housings B40", "B40", rules.Zone(HOUSING, 4, 0)),
            ("B 2 shafts B64", "B64", rules.Zone(SHAFT, 2, 0)),
            ("C 8 brackets B64", "B64", rules.Zone(BRACKET, 8, 0)),
            ("C2 8 brackets B64 turned", "B64", rules.Zone(BRACKET, 8, 90)),
        ]
        for name, bt, zone in cases:
            with self.subTest(name):
                engine = ENGINE[name]
                self.assert_same_layout(layout.lay_out(bt, [zone], center=False), engine["parts"], [engine["pick_list"]], engine["slide_length_mm"], engine["warnings"])
        with self.subTest("M mixed B40"):  # the engine drew the two part types of this box one at a time
            housings, brackets = ENGINE["M mixed B40, housings"], ENGINE["M mixed B40, brackets"]
            self.assert_same_layout(layout.lay_out("B40", [rules.Zone(HOUSING, 2, 0, "W"), rules.Zone(BRACKET, 3, 0, "E")], center=False), housings["parts"] + brackets["parts"],
                                    [housings["pick_list"], brackets["pick_list"]], housings["slide_length_mm"], housings["warnings"])


class Checks(unittest.TestCase):
    def test_an_order_that_cannot_be_planned_stops_at_its_check(self):
        cases = [  # what is wrong, the order, the outcome, the check that fails, and the cause its reason names
            ("no mass", order((BRACKET, 1), mass=None), "ask_customer", 5, "No mass for PART-001"),
            ("too tall for the set", order((BRACKET, 1), size={"length": 360, "width": 220, "height": 310}), "custom_crate", 7, "310 mm tall"),
            ("too long for the set", order((BRACKET, 1), size={"length": 1700, "width": 220, "height": 258}), "custom_crate", 7, "1605 × 792 mm (B64)"),
            ("too wide for the long box, too long for the square one", order((BRACKET, 1), size={"length": 1200, "width": 800, "height": 5}), "custom_crate", 7, "995 × 995 mm (B40)"),
            ("one part over the handling limit", order((BRACKET, 1), cap=20), "over_limit", 8, "the 20 kg this order allows"),
            ("one part over every box's own limit", order((BRACKET, 1), mass=300), "over_limit", 8, "at most 250 kg"),
        ]
        for name, bad, outcome, n, cause in cases:
            with self.subTest(name):
                result = planner.plan(bad)
                self.assertEqual((result["outcome"], result["strategies"]), (outcome, []))
                self.assertEqual((result["checks"][-1]["n"], result["checks"][-1]["result"]), (n, "fail"))
                self.assertIn(cause, result["summary"])

    def test_a_part_takes_half_a_board_less_against_an_end_wall_than_in_a_grid(self):
        wide = {**BRACKET, "size": {"length": 395, "width": 220, "height": 258}}  # 395 + 19.05 runs into a fifth cell, 395 + 9.525 doesn't
        self.assertEqual(fit.capacity("B40", wide, None, turn=0), (6, 0, 6))    # two 5-cell columns of three
        zoned = layout.lay_out("B40", [rules.Zone(wide, 3, 0, "W"), rules.Zone(BRACKET, 3, 0, "E")])
        self.assertEqual(sorted(p["groove"] for p in zoned["pieces"] if p["piece"] == "d12"), ["x4", "x6"])

    def test_a_handling_limit_means_fewer_parts_per_box(self):
        by_hand = order((BRACKET, 8), cap=50)  # 21.5 kg each: two to a box, where a B64 would take all eight
        strategies = planner.plan(by_hand)["strategies"]
        self.assertEqual((strategies[0]["name"], strategies[0]["boxes"][0]["netKg"]), ("4 × B24", 43.0))
        self.assertTrue(all(box["netKg"] <= 50 for strategy in strategies for box in strategy["boxes"]))
        in_b40 = checks.evaluate(by_hand, {"grouping": "separate", "box": "B40", "turn": None})
        self.assertIn("PART-001: 2 per B40 by weight where 6 fit.", in_b40["checks"][0]["reason"])
        self.assertEqual({box["limitKg"] for box in in_b40["boxes"]}, {50})  # the order's limit, not the B40's 200 kg

    def test_a_gap_too_narrow_for_wedges_is_flagged_and_the_layout_that_closes_it_is_offered(self):
        # 386 long in a 4-cell bay between a wall and a slide leaves 10.9 mm: more than 3, less than the 19.05 a wedge pair needs
        long_bracket = {**BRACKET, "mass": 30, "size": {"length": 386, "width": 220, "height": 258}}
        flagged = checks.evaluate(order((long_bracket, 1)), {"grouping": "separate", "box": "B24", "turn": 0, "center": False})
        self.assertEqual(results(flagged), {8: "pass", 9: "flag", 10: "pass"})
        self.assertIn("10.9 mm gap along x", flagged["checks"][1]["reason"])
        # centred, a slide stands at each end of it and leaves 1.35 mm: the B24 offered is that one
        b24 = next(s for s in planner.plan(order((long_bracket, 1)))["strategies"] if s["name"] == "1 × B24")
        self.assertEqual(results(b24), {8: "pass", 9: "pass", 10: "pass"})

    def test_a_part_needs_room_to_go_in_so_one_exactly_as_wide_as_a_bay_takes_another_cell(self):
        bay = 4 * rules.P - rules.T  # between two slides 4 cells apart
        self.assertEqual((rules.cells(bay - rules.CLEAR), rules.cells(bay)), (4, 5))

    def test_where_a_wedge_pair_is_too_long_for_its_bay_packing_alone_closes_the_gap(self):
        small = {**BRACKET, "size": {"length": 150, "width": 150, "height": 100}}  # a 2-cell bay is 184 mm a side; the pair would drive to 200
        box = layout.lay_out("B16", [rules.Zone(small, 1, 0)])
        self.assertEqual(box["loose"], [])
        self.assertEqual({piece: n for piece, n in picks(box["pickList"]).items() if piece[0] in "wp"}, {"packing 1.25 in": 2})  # 34.2 mm gaps: 2.4 mm of play left

    def test_what_full_boxes_leave_over_goes_in_the_smallest_box_it_fits(self):
        names = [s["name"] for s in planner.plan(SAMPLES["Many alike parts in one big box"])["strategies"]]
        self.assertIn("1 × B40 + 1 × B24", names)  # the two brackets a B40 doesn't take ride in a B24, not a second B40
        self.assertNotIn("2 × B40", names)
        plate, cover = SAMPLES["Heavy plates: the weight limit stops the layers at 7"]["parts"][0], SAMPLES["Thin cover plates, seven layers high in one B24"]["parts"][0]
        stacked = strategies.stacked([(plate, 8), (cover, 1)], None, "B40", None)  # 200 kg stops a B40 at 7 plates
        self.assertEqual([bt for bt, *_ in stacked], ["B40", "B24"])

    def test_a_part_is_held_by_a_bar_or_by_the_lid_or_flagged(self):
        def tall(height):
            return layout.lay_out("B16", [rules.Zone({**BRACKET, "size": {"length": 360, "width": 220, "height": height}}, 1, 90)])
        self.assertEqual((picks(tall(258)["pickList"])["b1.5"], tall(258)["unheld"]), (1, []))     # a bar on top, clear of the lid
        self.assertEqual(("b1.5" in picks(tall(303)["pickList"]), tall(303)["unheld"]), (False, []))  # within 3 mm of the lid
        self.assertIn("too close for a bar", tall(290)["unheld"][0])                        # 14.8 mm under it: neither

    def test_zoned_short_slides_do_not_overlap_and_all_pieces_stay_disjoint(self):
        def overlaps(box, kinds=None):
            bad = []
            pieces = [p for p in box["pieces"] if kinds is None or p["kind"] in kinds]
            for i, a in enumerate(pieces):
                for b in pieces[i + 1:]:
                    # perpendicular slides intentionally half-lap; round parts sit inside their V cradles/hold-downs
                    if a["kind"] == b["kind"] == "slide" and a["groove"][0] != b["groove"][0]:
                        continue
                    if ("body" in a and b["kind"] in ("cradle", "holddown")) or ("body" in b and a["kind"] in ("cradle", "holddown")):
                        continue
                    shared = [min(a["at"][k] + a["size"][k], b["at"][k] + b["size"][k]) - max(a["at"][k], b["at"][k]) for k in range(3)]
                    if all(s > 0.05 for s in shared):
                        bad.append((a["label"], b["label"], [round(s, 2) for s in shared]))
            return bad

        # full-width B24 zoned (3 + 3 == 6 cells): aligned same-height y3 slides merge into one d6
        a = {**BRACKET, "partNumber": "ZN-A", "size": {"length": 250, "width": 250, "height": 180}, "mass": 8}
        b = {**BRACKET, "partNumber": "ZN-B", "size": {"length": 250, "width": 250, "height": 180}, "mass": 8}
        same = layout.lay_out("B24", [rules.Zone(a, 2, 0, "W"), rules.Zone(b, 2, 0, "E")])
        self.assertEqual(overlaps(same), [])
        self.assertEqual([(p["piece"], p["groove"]) for p in same["pieces"] if p["kind"] == "slide" and p["groove"] == "y3"], [("d6", "y3")])

        # aligned different-height y3 slides butt cleanly at the shared crossing slide's centre line (3 * P)
        low = {**b, "size": {"length": 250, "width": 250, "height": 100}}
        diff = layout.lay_out("B24", [rules.Zone(a, 2, 0, "W"), rules.Zone(low, 2, 0, "E")])
        self.assertEqual(overlaps(diff), [])
        y3 = [p for p in diff["pieces"] if p["kind"] == "slide" and p["groove"] == "y3"]
        self.assertEqual(len(y3), 2)
        self.assertAlmostEqual(y3[0]["at"][0] + y3[0]["size"][0], y3[1]["at"][0], delta=0.01)

        # structural boards and parts stay disjoint across all sample-order plans
        structural = {"part", "slide", "deck", "bar", "cradle", "holddown"}
        for name, sample in SAMPLES.items():
            for s in planner.plan(sample)["strategies"][:1]:
                for box in s["boxes"]:
                    self.assertEqual(overlaps(box, structural), [], f"{name} ({box['boxType']})")



class Layers(unittest.TestCase):
    FLANGES, PLATES = "Under a deck a layer is a column short: 6 below, 9 on top", "Heavy plates: the weight limit stops the layers at 7"

    def best(self, name):
        return planner.plan(SAMPLES[name])["strategies"][0]

    def test_a_layer_under_a_deck_stands_a_cell_clear_of_each_end_wall(self):
        best = self.best(self.FLANGES)
        box = best["boxes"][0]
        self.assertEqual((best["name"], [(c["count"], c["layer"]) for c in box["contents"]]), ("1 × B40", [(6, 1), (9, 2)]))  # 2 × 3 under the deck, 3 × 3 on it
        on = lambda z: {p["groove"]: p["size"][2] for p in box["pieces"] if p["kind"] == "slide" and p["groove"][0] == "x" and p["at"][2] == z}
        self.assertEqual(on(0), {"x2": 43, "x5": 43, "x8": 43})                # cut to the flanges and 3 mm: the deck rests on them
        self.assertEqual([p["at"][2] for p in box["pieces"] if p["kind"] == "deck"], [43])
        self.assertEqual({p["at"][2] for p in box["pieces"] if p["kind"] == "part"}, {0, 68.4})  # the deck is 25.4

    def test_a_parts_height_sets_how_many_layers_stack_and_what_holds_the_top_one(self):
        for name, height, n, bar in (("Thin cover plates, seven layers high in one B24", 10, 7, True),
                                     ("119 mm parts: two layers, a bar over the top one", 119, 2, True),
                                     ("125 mm parts: too tall for a second layer", 125, 1, True),  # a second would end 26 mm under the lid: no bar fits
                                     ("Two layers that end at the lid: the lid holds them, no bar", 138, 2, False)):  # 0.4 mm under it
            with self.subTest(name):
                box = self.best(name)["boxes"][0]
                self.assertEqual((fit.layers(height), max(c["layer"] for c in box["contents"]), "b1.5" in picks(box["pickList"])), (n, n, bar))

    def test_the_weight_limit_stops_the_layers_before_the_height_does(self):
        plate = SAMPLES[self.PLATES]["parts"][0]
        self.assertEqual(fit.capacity("B40", plate, None), (7, 0, 16))  # four layers of four fit; 200 kg stops it at 7
        box = self.best(self.PLATES)["boxes"][0]
        self.assertEqual(([(c["count"], c["layer"]) for c in box["contents"]], box["netKg"]), ([(4, 1), (3, 2)], 198.1))

    def test_part_types_stack_the_heaviest_lowest(self):
        for name, layers in (("Three part types in three layers, the heaviest lowest", [("SG-320", 4, 1), ("FL-250", 6, 2), ("LC-410", 2, 3)]),
                             ("A wide light panel on a deck over small heavy hubs", [("HB-200", 6, 1), ("PN-900", 1, 2)])):  # the panel takes the top alone
            with self.subTest(name):
                best = self.best(name)
                self.assertEqual((best["name"], best["how"]), ("1 × B40", "Part types stacked in layers"))
                self.assertEqual([(c["partNumber"], c["count"], c["layer"]) for c in best["boxes"][0]["contents"]], layers)

    def test_every_plan_ships_the_whole_order_where_stacking_cant_take_every_part(self):
        # turned a quarter, the long part goes in no box: stacking that way packs none of it, and must drop out, not ship the rest
        long, short = ({"partNumber": pn, "description": "", "material": "", "size": dict(zip(("length", "width", "height"), size)), "mass": kg, "bodyDiameter": None}
                       for pn, size, kg in (("LONG", (1373.1, 181, 46), 16.3), ("SHORT", (600.7, 180.9, 48.7), 3.92)))
        for lines in (((long, 2), (short, 1)), ((long, 2), (short, 1), (SHAFT, 2))):
            with self.subTest([part["partNumber"] for part, _ in lines]):
                for strategy in planner.plan(order(*lines))["strategies"]:
                    shipped = Counter()
                    for box in strategy["boxes"]:
                        for content in box["contents"]:  # a part type in two layers is two lines
                            shipped[content["partNumber"]] += content["count"] * box["count"]
                    self.assertEqual(shipped, Counter({part["partNumber"]: n for part, n in lines}), strategy["name"])


    def test_stacked_handles_maximum_quantities_and_lid_dead_zone(self):
        # 100,000 tiny light parts: used to scan linearly per box and stall for hours
        light = {**BRACKET, "partNumber": "TINY-1", "size": {"length": 250, "width": 250, "height": 40}, "mass": 0.001}
        t0 = time.monotonic()
        specs = strategies.stacked([(light, 100_000)], None, None, None)
        self.assertLess(time.monotonic() - t0, 0.5)
        self.assertEqual(sum(n * times for _, zones, times in specs for _, n, *_ in zones), 100_000)

        # non-monotonicity: 1 layer of `thin` lands in the dead zone (267.4 mm), while 2 layers reach the lid (304.8 mm)
        heavy = {**BRACKET, "partNumber": "HVY", "size": {"length": 180, "width": 180, "height": 230}, "mass": 10}
        thin = {**BRACKET, "partNumber": "THN", "size": {"length": 180, "width": 180, "height": 9}, "mass": 1}
        self.assertIsNone(fit.layered("B24", [(heavy, 1, 0), (thin, 1, 0)]))
        self.assertEqual(fit.max_layered("B24", [(heavy, 1, 0)], thin, 0, 20), 15)  # 6 decked + 9 top


class Priorities(unittest.TestCase):


    VALVES = "Small boxes or one big one: the score decides"

    def test_six_valve_bodies_get_one_centred_box_with_the_splits_offered_behind_it(self):
        strategies = planner.plan(SAMPLES[self.VALVES])["strategies"]
        self.assertEqual([(s["name"], s["score"]) for s in strategies], [("1 × B40", 84), ("1 × B64", 82), ("3 × B16", 79), ("2 × B24", 78)])
        b40 = strategies[0]["boxes"][0]
        (L, W, _), parts = b40["inside"], [p for p in b40["pieces"] if p["kind"] == "part"]
        clear = min(min(p["at"][0], p["at"][1], L - p["at"][0] - p["size"][0], W - p["at"][1] - p["size"][1]) for p in parts)
        self.assertGreater(clear, rules.P)  # a block of 6 x 6 cells in the middle of 10 x 10: more than a cell to every wall

    def test_a_flag_outweighs_any_saving(self):
        names = [(s["name"], results(s)[9]) for s in planner.plan(SAMPLES["A flag outweighs a cheaper box"])["strategies"]]
        self.assertEqual(names[0], ("4 × B16", "pass"))  # four boxes, ahead of one B40 that leaves a gap no wedge pair closes
        self.assertEqual({flag for _, flag in names[1:]}, {"flag"})

    def test_each_rule_rates_1_to_5_and_the_weighted_total_places_the_plan(self):
        strategies = planner.plan(SAMPLES[self.VALVES])["strategies"]
        for s in strategies:
            self.assertEqual([p["rule"] for p in s["scoring"]], list(ranking.PRIORITIES))
            self.assertTrue(all(1 <= p["rating"] <= 5 and p["points"] == p["rating"] * p["weight"] for p in s["scoring"]))
            self.assertEqual(s["score"], sum(p["points"] for p in s["scoring"]))
        self.assertEqual([s["score"] for s in strategies], sorted((s["score"] for s in strategies), reverse=True))
        three = next(s for s in strategies if s["name"] == "3 × B16")["scoring"]
        self.assertEqual({p["rule"]: (p["shown"], p["rating"]) for p in three}["volume"], ("1.00× the least", 5))  # it ships the least
        # volume counted five times over: freight comes first, and the split wins
        with mock.patch.dict(ranking.PRIORITIES, volume=(5, *ranking.PRIORITIES["volume"][1:])):
            self.assertEqual(planner.plan(SAMPLES[self.VALVES])["strategies"][0]["name"], "3 × B16")

    def test_a_rules_steps_read_as_the_scorecard_says_them(self):
        self.assertEqual(ranking.scale("volume", *ranking.PRIORITIES["volume"][2:]),
                         "5 at 1.00× the least or less, 4 at 1.25× the least, 3 at 1.50× the least, 2 at 2.00× the least, else 1")
        self.assertEqual([ranking.rate(m, (0, 0.25, 0.5, 0.75), "low") for m in (0, 0.2, 0.25, 0.6, 1)], [5, 4, 4, 2, 1])

if __name__ == "__main__":
    unittest.main()
