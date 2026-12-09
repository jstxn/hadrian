"""The web service around the planner: an order in, a job out, and workers that try each candidate strategy.

    uv run uvicorn app:app --port 8000

The form can be filled from the customer's own files (import_parts.py). It posts an order: what the planner needs from
a customer's submission (fixtures/cable-guide-submission.json is a whole one), that is each part's size, mass and, for
a round part, its body diameter, and how many of each. schema.py declares the order and everything sent back, and
fixtures/sample-orders.json has five orders, each titled by what it shows, and a new service lists each one as sent. Nothing is stored: the jobs
live in this process.
"""
import atexit
import itertools
import json
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from multiprocessing import get_context
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

import import_parts
from planner.checks import evaluate, order_checks
from planner.ranking import rank, stopped
from planner.strategies import candidates
from read_package import MAX_FILE
from schema import Imported, Job, JobBrief, Order, Sample

SAMPLES = json.loads((Path(__file__).parent / "fixtures" / "sample-orders.json").read_text())
# shortcut: jobs live in this process's memory, the newest KEEP_JOBS finished ones; give them a store when runs must outlive a restart.
JOBS: dict[str, dict] = {}
KEEP_JOBS = 50
LOCK = threading.Lock()
NUMBERS = itertools.count(1)


POOL_LOCK = threading.Lock()


def new_pool():
    # Spawned, not forked: the server already runs threads by the time the first worker starts.
    return ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn"))


def shutdown_pool():
    """Shut down the active worker pool, if any. Called on lifespan exit and process exit."""
    with POOL_LOCK:
        app.state.closing = True
        pool = getattr(app.state, "pool", None)
        app.state.pool = None
    try:
        if pool is not None:
            pool.shutdown(cancel_futures=True)
    finally:
        with POOL_LOCK:
            app.state.closing = False


atexit.register(shutdown_pool)


def work(*task):
    """Hand one task to the workers. Lazily starts a pool when called outside lifespan, and replaces a broken pool."""
    with POOL_LOCK:
        if getattr(app.state, "closing", False):
            raise RuntimeError("The service is shutting down.")
        pool = getattr(app.state, "pool", None)
        if pool is None:
            pool = app.state.pool = new_pool()
        try:
            return pool.submit(*task)
        except BrokenProcessPool:
            pool = app.state.pool = new_pool()
            return pool.submit(*task)


def evict():
    """Drop the oldest finished jobs once more than KEEP_JOBS have finished; running jobs stay until they end. Caller holds LOCK."""
    finished = [key for key, old in JOBS.items() if old["status"] != "running"]
    for key in finished[:max(0, len(finished) - KEEP_JOBS)]:
        del JOBS[key]


def start(order: Order, name: str | None = None) -> dict:
    """Take one order in as a job. Its candidate strategies go to the workers, and the job fills in as they come back.
    name: a sample order's title, what it shows; a customer's order has none."""
    data = order.model_dump(by_alias=True)
    job = {"id": f"JOB-{next(NUMBERS):04d}", "name": name, "submittedAt": datetime.now(UTC).isoformat(timespec="seconds"),
           "status": "running", "order": data, "tried": 0, "total": 0, "error": None, "result": None}
    checks, stop = order_checks(data)
    todo = [] if stop else candidates(data)
    results = [None] * len(todo)  # kept in candidate order, so that equal plans rank the same way every run
    job["total"] = len(todo)

    def finish():
        if job["status"] != "running":
            return
        try:
            if not job["error"]:
                job["result"] = stopped(checks, stop) if stop else rank(data, checks, results)
        except Exception as error:  # noqa: BLE001 - a job must end, whatever went wrong in it
            job["error"] = f"{type(error).__name__}: {error}"
        job["status"] = "failed" if job["error"] else "done"
        evict()

    def done(i, future):
        with LOCK:
            if job["status"] != "running":
                return
            if future.cancelled():
                job["error"] = "Cancelled: the service was shutting down."
            elif error := future.exception():
                job["error"] = f"{type(error).__name__}: {error}"
            else:
                results[i] = future.result()
            job["tried"] += 1
            if job["tried"] == job["total"]:
                finish()

    with LOCK:
        JOBS[job["id"]] = job
        evict()
        if not todo:
            finish()
    submitted = []
    try:
        for i, candidate in enumerate(todo):
            future = work(evaluate, data, candidate)
            submitted.append(future)
            future.add_done_callback(lambda future, i=i: done(i, future))
    except Exception as error:  # noqa: BLE001 - mid-loop submission failures must not leave a job running forever
        with LOCK:
            job["error"] = job["error"] or f"{type(error).__name__}: {error}"
            finish()
        for future in submitted:
            future.cancel()
    return job


def brief(job):
    """A job as one row of the list: without its order and its result."""
    title = ", ".join(f"{line['quantity']} × {line['partNumber']}" for line in job["order"]["lines"])
    best = job["result"]["strategies"][0] if job["result"] and job["result"]["strategies"] else None
    return {**{key: job[key] for key in ("id", "name", "submittedAt", "status", "tried", "total", "error")},
            "title": title, "summary": job["result"] and job["result"]["summary"], "outcome": job["result"] and job["result"]["outcome"],
            "how": best and best["how"], "netKg": best and best["netKg"], "crates": best["boxes"] if best else [],
            "flagged": [c for c in best["checks"] if c["result"] in ("flag", "fail")] if best else []}


@asynccontextmanager
async def lifespan(application: FastAPI):
    with POOL_LOCK:
        application.state.closing = False
        if getattr(application.state, "pool", None) is None:
            application.state.pool = new_pool()
    # shortcut: every start lists the sample orders as sent, so the Orders page has something to show; drop it once orders are stored
    for sample in reversed(SAMPLES):  # the newest is listed first: this way the list reads in the file's order
        start(Order.model_validate(sample["order"]), sample["name"])
    try:
        yield
    finally:
        shutdown_pool()


app = FastAPI(title="Crate planner", lifespan=lifespan)


@app.get("/api/presets", response_model=list[Sample])
def presets():
    return SAMPLES


@app.post("/api/import", response_model=Imported)
def bring(files: list[UploadFile]):
    """Files the customer dropped on the form, read into rows for it. Nothing is kept."""
    loaded, left = [], MAX_FILE  # shortcut: caps what is read, not what is sent; put a body limit in front when this faces the internet
    for file in files:
        data = file.file.read(left + 1)
        left -= len(data)
        if left < 0:
            raise HTTPException(413, f"That is more than {MAX_FILE // 10**6} MB of files in one go.")
        loaded.append((file.filename or "file", data))
    try:
        return import_parts.read_files(loaded)
    except ValueError as error:
        raise HTTPException(400, str(error)) from None


@app.post("/api/jobs", status_code=202, response_model=JobBrief)
def submit(order: Order):
    job = start(order)
    with LOCK:
        return brief(job)


@app.get("/api/jobs", response_model=list[JobBrief])
def jobs():
    with LOCK:
        return [brief(job) for job in reversed(JOBS.values())]


@app.get("/api/jobs/{job_id}", response_model=Job)
def job(job_id: str):
    with LOCK:
        if job_id not in JOBS:
            raise HTTPException(404, f"No job {job_id}.")
        return dict(JOBS[job_id])


PAGE = Path(__file__).parent.parent / "crate-designer" / "dist"
if PAGE.is_dir():  # the built page (npm run build), served beside /api so one server will do: the Docker image runs it this way
    app.mount("/", StaticFiles(directory=PAGE, html=True), name="page")
