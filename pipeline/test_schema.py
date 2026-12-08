"""uv run python -m unittest"""
import json
import unittest
from pathlib import Path

import planner
import schema

SAMPLES = json.loads((Path(__file__).parent / "fixtures" / "sample-orders.json").read_text())


class TheDocuments(unittest.TestCase):
    def test_every_sample_order_and_its_plan_have_the_declared_shape(self):
        stopped = json.loads(json.dumps(SAMPLES[0]["order"]))
        stopped["parts"][0]["mass"] = None  # stops at check 5: a plan with no strategies
        for name, order in [(sample["name"], sample["order"]) for sample in SAMPLES] + [("no mass", stopped)]:
            with self.subTest(name):
                schema.Order.model_validate(order)
                plan = planner.plan(order)
                self.assertEqual(schema.Plan.model_validate(plan).model_dump(mode="json", by_alias=True, exclude_unset=True), plan)

    def test_the_schema_files_in_docs_are_the_models_as_they_are(self):
        for name, doc in schema.documents().items():
            with self.subTest(name):
                self.assertEqual(json.loads((schema.OUT / name).read_text()), doc, "rewrite them: uv run python schema.py")


if __name__ == "__main__":
    unittest.main()
