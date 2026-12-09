"""uv run python -m unittest"""
import json
import unittest

import planner
import schema
from planner.catalog import STOCK
from tests import SAMPLES

BY_NUMBER = {stock["partNumber"]: stock for stock in STOCK}


class TheCatalog(unittest.TestCase):
    def test_every_piece_a_plan_picks_is_its_own_box_s_stock_or_said_not_to_be(self):
        for name, order in SAMPLES.items():
            for strategy in planner.plan(order)["strategies"]:
                for box in strategy["boxes"]:
                    for pick in box["pickList"]:
                        with self.subTest(name, box=box["boxType"], piece=pick["piece"], size=pick["sizeMm"]):
                            stock = BY_NUMBER.get(pick["partNumber"])
                            if stock:
                                self.assertEqual(stock["code"], pick["piece"])
                                self.assertIn(stock["boxType"], (None, box["boxType"]))
                                self.assertEqual(stock["thicknessIn"], pick["thicknessIn"])
                            else:
                                self.assertIsNone(pick["partNumber"])
                                self.assertTrue(any(w.startswith(pick["piece"]) and "not in the catalog" in w for w in box["warnings"]), box["warnings"])

    def test_docs_catalog_json_is_the_stock_as_it_is(self):
        self.assertEqual(len(BY_NUMBER), len(STOCK), "part numbers repeat")
        self.assertEqual(json.loads(schema.CATALOG.read_text()), STOCK, "rewrite it: uv run python schema.py")


if __name__ == "__main__":
    unittest.main()
