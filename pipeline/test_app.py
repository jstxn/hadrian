"""uv run python -m unittest"""
import io
import json
import time
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException, UploadFile
from pydantic import ValidationError

import app

SAMPLES = {sample["name"]: sample["order"] for sample in json.loads((Path(__file__).parent / "fixtures" / "sample-orders.json").read_text())}


def changed(order, path, value):
    """A copy of an order with one value replaced: changed(order, ("lines", 0, "quantity"), 0)."""
    copy = json.loads(json.dumps(order))
    at = copy
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    return copy


class TheDoor(unittest.TestCase):
    def test_an_incomplete_submission_is_sent_back_naming_the_field(self):
        bracket = SAMPLES["1 bracket"]
        cases = [  # where the bad value is, the bad value, and where the error must point
            (("lines", 0, "quantity"), 0, ("lines", 0, "quantity")),
            (("lines", 0, "quantity"), 2.5, ("lines", 0, "quantity")),
            (("parts", 0, "size", "height"), None, ("parts", 0, "size", "height")),
            (("parts", 0, "mass"), -1, ("parts", 0, "mass")),
            (("parts", 0, "bodyDiameter"), 300, ("parts", 0, "bodyDiameter")),   # wider than the part itself
            (("units", "length"), "in", ("units", "length")),
            (("lines", 0, "partNumber"), "PART-999", ("lines",)),               # a line naming no part
        ]
        for path, value, where in cases:
            with self.subTest(path=path, value=value):
                with self.assertRaises(ValidationError) as refused:
                    app.Order.model_validate(changed(bracket, path, value))
                self.assertEqual([error["loc"] for error in refused.exception.errors()], [where])

    def test_a_part_without_a_mass_is_let_in_so_that_check_5_can_ask_for_it(self):
        self.assertIsNone(app.Order.model_validate(changed(SAMPLES["1 bracket"], ("parts", 0, "mass"), None)).parts[0].mass)


class TheCustomersFiles(unittest.TestCase):
    def upload(self, *files):
        return app.bring([UploadFile(io.BytesIO(data), filename=name) for name, data in files])

    def test_files_become_rows_and_too_much_or_unreadable_is_refused_in_plain_words(self):
        package = (Path(__file__).parent / "fixtures" / "cable-guide-fixture.zip").read_bytes()
        self.assertEqual([part["partNumber"] for part in self.upload(("package.zip", package))["parts"]], ["CG-101"])
        for files, status in [([("broken.zip", b"not a zip")], 400), ([], 400)]:
            with self.subTest(files=files), self.assertRaises(HTTPException) as refused:
                self.upload(*files)
            self.assertEqual(refused.exception.status_code, status)
        with mock.patch.object(app, "MAX_FILE", 1000), self.assertRaises(HTTPException) as refused:
            self.upload(("a.glb", b"0" * 600), ("b.glb", b"0" * 600))  # each is under the limit; together they are over it
        self.assertEqual(refused.exception.status_code, 413)


class Jobs(unittest.TestCase):
    def run_job(self, order):
        job = app.start(app.Order.model_validate(order))
        deadline = time.monotonic() + 30
        while job["status"] == "running" and time.monotonic() < deadline:
            time.sleep(0.02)
        return job

    def test_the_workers_try_every_candidate_and_the_job_ends_with_ranked_strategies(self):
        job = self.run_job(SAMPLES["Mixed: 2 shafts, 2 housings, 3 brackets"])
        self.assertEqual((job["status"], job["error"], job["tried"], job["total"]), ("done", None, 30, 30))
        self.assertEqual(job["result"]["strategies"][0]["name"], "1 × B64 + 1 × B40")
        self.assertEqual(app.job(job["id"])["result"], job["result"])
        self.assertEqual(app.jobs()[0], {"id": job["id"], "submittedAt": job["submittedAt"], "status": "done", "tried": 30, "total": 30, "error": None,
                                         "title": "2 × PART-002, 2 × PART-003, 3 × PART-001",
                                         "summary": "1 × B64 + 1 × B40: two part types zoned in one box."})

    def test_an_order_stopped_by_a_check_ends_without_reaching_the_workers(self):
        job = self.run_job(changed(SAMPLES["1 bracket"], ("parts", 0, "mass"), None))
        self.assertEqual((job["status"], job["total"], job["result"]["outcome"]), ("done", 0, "ask"))


if __name__ == "__main__":
    unittest.main()
