"""uv run python -m unittest"""
import asyncio
from concurrent.futures import Future
import io
import json
import os
import time
import unittest
from unittest import mock

from fastapi import HTTPException, UploadFile
from pydantic import ValidationError

import app
from tests import FIXTURES, SAMPLES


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
        bracket, mixed = SAMPLES["One part, turned a quarter turn to fit a B16"], SAMPLES["Two part types zoned in one box"]
        cases = [  # the order, where the bad value is, the bad value, and where the error must point
            (bracket, ("lines", 0, "quantity"), 0, ("lines", 0, "quantity")),
            (bracket, ("lines", 0, "quantity"), 2.5, ("lines", 0, "quantity")),
            (bracket, ("lines", 0, "quantity"), 2.0, ("lines", 0, "quantity")),                # a count is a whole number
            (bracket, ("parts", 0, "size", "height"), None, ("parts", 0, "size", "height")),
            (bracket, ("parts", 0, "size", "length"), "360", ("parts", 0, "size", "length")),  # a number, not text
            (bracket, ("parts", 0, "mass"), -1, ("parts", 0, "mass")),
            (bracket, ("parts", 0, "bodyDiameter"), 300, ("parts", 0, "bodyDiameter")),        # wider than the part itself
            (bracket, ("parts", 0, "partNumber"), "   ", ("parts", 0, "partNumber")),
            (bracket, ("units", "length"), "in", ("units", "length")),
            (bracket, ("schema",), "plan", ("schema",)),                                       # a plan sent back as an order
            (bracket, ("schemaVersion",), "2.0.0", ("schemaVersion",)),
            (bracket, ("lines", 0, "partNumber"), "PART-999", ("lines",)),                     # a line naming no part
            (bracket, ("parts",), [bracket["parts"][0], {**bracket["parts"][0], "partNumber": "PART-999"}], ("lines",)),  # a part no line ships
            (mixed, ("lines", 1, "line"), 1, ("lines",)),                                     # two lines numbered 1
            # a field the planner doesn't read is refused, not dropped: this one would put wood against the part
            (bracket, ("parts", 0, "surfaceCare"), "no_wood_contact", ("parts", 0, "surfaceCare")),
            (bracket, ("customer",), {"company": "Example Fabrication Co."}, ("customer",)),
        ]
        for order, path, value, where in cases:
            with self.subTest(path=path, value=value):
                with self.assertRaises(ValidationError) as refused:
                    app.Order.model_validate(changed(order, path, value))
                self.assertEqual([error["loc"] for error in refused.exception.errors()], [where])

    def test_a_part_without_a_mass_is_let_in_so_that_check_5_can_ask_for_it(self):
        self.assertIsNone(app.Order.model_validate(changed(SAMPLES["One part, turned a quarter turn to fit a B16"], ("parts", 0, "mass"), None)).parts[0].mass)


class TheCustomersFiles(unittest.TestCase):
    def upload(self, *files):
        return app.bring([UploadFile(io.BytesIO(data), filename=name) for name, data in files])

    def test_files_become_rows_and_too_much_or_unreadable_is_refused_in_plain_words(self):
        package = (FIXTURES / "cable-guide-fixture.zip").read_bytes()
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
        job = self.run_job(SAMPLES["Two part types zoned in one box"])
        self.assertEqual((job["status"], job["error"], job["tried"], job["total"]), ("done", None, 90, 90))  # 3 groupings x 5 box choices x 3 turns x centred or not
        self.assertEqual(job["result"]["strategies"][0]["name"], "1 × B64 + 1 × B40")
        self.assertEqual(app.job(job["id"])["result"], job["result"])
        self.assertEqual(app.jobs()[0], {"id": job["id"], "name": None, "submittedAt": job["submittedAt"], "status": "done", "tried": 90, "total": 90, "error": None,
                                         "title": "2 × PART-002, 2 × PART-003, 3 × PART-001",
                                         "summary": "1 × B64 + 1 × B40: two part types zoned in one box.",
                                         "outcome": "crates", "how": "Two part types zoned in one box", "netKg": 142.1,
                                         "crates": job["result"]["strategies"][0]["boxes"], "flagged": []})

    def test_only_the_newest_finished_jobs_are_kept(self):
        stopped = changed(SAMPLES["One part, turned a quarter turn to fit a B16"], ("parts", 0, "mass"), None)  # ends at check 5, so each job is done at once
        with mock.patch.object(app, "JOBS", {}), mock.patch.object(app, "KEEP_JOBS", 5):
            ids = [self.run_job(stopped)["id"] for _ in range(4)]
            self.assertEqual(list(app.JOBS), ids)  # under the limit, nothing goes
            ids += [self.run_job(stopped)["id"] for _ in range(3)]
            self.assertEqual(list(app.JOBS), ids[2:])

    def test_a_worker_that_dies_doesnt_stop_the_next_order(self):
        self.assertIsNotNone(app.work(os._exit, 1).exception(timeout=30))  # its worker is gone, and the pool with it
        job = self.run_job(SAMPLES["One part, turned a quarter turn to fit a B16"])
        self.assertEqual((job["status"], job["error"], job["tried"]), ("done", None, job["total"]))

    def test_an_order_stopped_by_a_check_ends_without_reaching_the_workers(self):
        job = self.run_job(changed(SAMPLES["One part, turned a quarter turn to fit a B16"], ("parts", 0, "mass"), None))
        self.assertEqual((job["status"], job["total"], job["result"]["outcome"]), ("done", 0, "ask_customer"))

    def test_mid_loop_submission_failure_marks_the_job_failed_instead_of_running_forever(self):
        first = Future()
        calls = 0

        def flaky(*_task):
            nonlocal calls
            calls += 1
            if calls == 1:
                return first
            raise RuntimeError("pool crashed mid-submit")

        with mock.patch.object(app, "JOBS", {}), mock.patch.object(app, "work", side_effect=flaky):
            job = app.start(app.Order.model_validate(SAMPLES["One part, turned a quarter turn to fit a B16"]))
        self.assertEqual(job["status"], "failed")
        self.assertIn("pool crashed mid-submit", job["error"])
        self.assertTrue(first.cancelled())

    def test_eviction_runs_when_concurrent_jobs_finish(self):
        # submit 4 concurrent running jobs with KEEP_JOBS = 2: none evicted while running, then oldest 2 evicted on completion
        pending = []

        def hold(*_task):
            f = Future()
            pending.append(f)
            return f

        one = SAMPLES["One part, turned a quarter turn to fit a B16"]
        with mock.patch.object(app, "JOBS", {}), mock.patch.object(app, "KEEP_JOBS", 2), \
             mock.patch.object(app, "candidates", return_value=[{"grouping": "separate", "box": "B16", "turn": None, "center": True}]), \
             mock.patch.object(app, "work", side_effect=hold):
            jobs = [app.start(app.Order.model_validate(one)) for _ in range(4)]
            self.assertEqual(len(app.JOBS), 4)
            # finish them in order without submitting any new job
            sample_result = app.evaluate(jobs[0]["order"], {"grouping": "separate", "box": "B16", "turn": None, "center": True})
            for f in pending:
                f.set_result(sample_result)
            self.assertEqual(list(app.JOBS), [jobs[2]["id"], jobs[3]["id"]])

    def test_lifespan_creates_and_shuts_down_pool_cleanly_across_restarts(self):
        async def cycle():
            async with app.lifespan(app.app):
                self.assertIsNotNone(app.app.state.pool)
                job = self.run_job(SAMPLES["One part, turned a quarter turn to fit a B16"])
                self.assertEqual(job["status"], "done")
            self.assertIsNone(app.app.state.pool)

        with mock.patch.object(app, "JOBS", {}), mock.patch.object(app, "SAMPLES", []):
            asyncio.run(cycle())
            asyncio.run(cycle())


if __name__ == "__main__":
    unittest.main()
