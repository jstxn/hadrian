"""The web service around the planner: an order in, a job out, and workers that try each candidate strategy.

    uv run uvicorn app:app --port 8000

The form can be filled from the customer's own files (import_parts.py). It posts an order as JSON in the shape of fixtures/cable-guide-submission.json, with what the planner needs
added to each part: its size, its mass and, for a round part, its body diameter. fixtures/sample-orders.json has
six of them. Nothing is stored: the jobs live in this process.
"""
import itertools
import json
import threading
from concurrent.futures import ProcessPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from multiprocessing import get_context
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator

import import_parts
import planner
from read_package import MAX_FILE

Mm = Annotated[float, Field(gt=0, le=100_000)]
Kg = Annotated[float, Field(gt=0, le=100_000)]


class Size(BaseModel):
    length: Mm
    width: Mm
    height: Mm


class Part(BaseModel):
    partNumber: str = Field(min_length=1, max_length=64)
    description: str = Field("", max_length=200)
    size: Size
    mass: Kg | None = None          # None: not known yet, and check 5 asks for it
    bodyDiameter: Mm | None = None  # a round part: the diameter its cradles carry

    @field_validator("bodyDiameter")
    @classmethod
    def the_body_is_inside_the_part(cls, body, info):
        size = info.data.get("size")
        if body and size and body > min(size.width, size.height):
            raise ValueError("the body can't be wider than the part's width or height")
        return body


class Line(BaseModel):
    line: int = Field(ge=1)
    partNumber: str
    quantity: int = Field(ge=1, le=100_000)


class Units(BaseModel):
    length: Literal["mm"]
    mass: Literal["kg"]


class Shipping(BaseModel):
    maxBoxMass: Kg | None = None  # the most one box of parts may weigh, for instance to lift it by hand


class Order(BaseModel):
    schemaVersion: Literal["1.0.0"]
    units: Units
    parts: list[Part] = Field(min_length=1, max_length=20)
    lines: list[Line] = Field(min_length=1, max_length=20)
    shipping: Shipping = Shipping()

    @field_validator("parts")
    @classmethod
    def each_part_is_listed_once(cls, parts):
        numbers = [part.partNumber for part in parts]
        twice = sorted({number for number in numbers if numbers.count(number) > 1})
        if twice:
            raise ValueError(f"{', '.join(twice)} is listed more than once: put the whole quantity on one line")
        return parts

    @field_validator("lines")
    @classmethod
    def each_line_names_a_part(cls, lines, info):
        if "parts" in info.data:
            known = {part.partNumber for part in info.data["parts"]}
            unknown = [f"line {line.line} ({line.partNumber})" for line in lines if line.partNumber not in known]
            if unknown or len({line.partNumber for line in lines}) < len(lines):
                raise ValueError(f"{', '.join(unknown) or 'two lines'} must each name a different part from the parts list")
        return lines


SAMPLES = json.loads((Path(__file__).parent / "fixtures" / "sample-orders.json").read_text())
# shortcut: jobs live in this process's memory and are never dropped; give them a store when runs must outlive a restart.
JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
NUMBERS = itertools.count(1)
# Spawned, not forked: the server already runs threads by the time the first worker starts.
# shortcut: a worker that dies breaks the pool until the server restarts; rebuild the pool when that matters.
POOL = ProcessPoolExecutor(max_workers=2, mp_context=get_context("spawn"))


def start(order: Order) -> dict:
    """Take one order in as a job. Its candidate strategies go to the workers, and the job fills in as they come back."""
    data = order.model_dump()
    job = {"id": f"JOB-{next(NUMBERS):04d}", "submittedAt": datetime.now(UTC).isoformat(timespec="seconds"),
           "status": "running", "order": data, "tried": 0, "total": 0, "error": None, "result": None}
    checks, stop = planner.order_checks(data)
    todo = [] if stop else planner.candidates(data)
    results = [None] * len(todo)  # kept in candidate order, so that equal plans rank the same way every run
    job["total"] = len(todo)

    def finish():
        try:
            if not job["error"]:
                job["result"] = planner.stopped(checks, stop) if stop else planner.rank(data, checks, results)
        except Exception as error:  # noqa: BLE001 - a job must end, whatever went wrong in it
            job["error"] = f"{type(error).__name__}: {error}"
        job["status"] = "failed" if job["error"] else "done"

    def done(i, future):
        with LOCK:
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
        if not todo:
            finish()
    for i, candidate in enumerate(todo):
        POOL.submit(planner.evaluate, data, candidate).add_done_callback(lambda future, i=i: done(i, future))
    return job


def brief(job):
    """A job as one row of the list: without its order and its result."""
    title = ", ".join(f"{line['quantity']} × {line['partNumber']}" for line in job["order"]["lines"])
    return {**{key: job[key] for key in ("id", "submittedAt", "status", "tried", "total", "error")},
            "title": title, "summary": job["result"] and job["result"]["summary"]}


@asynccontextmanager
async def lifespan(_app):
    yield
    POOL.shutdown(cancel_futures=True)


app = FastAPI(title="Crate planner", lifespan=lifespan)


@app.get("/api/presets")
def presets():
    return SAMPLES


@app.post("/api/import")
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


@app.post("/api/jobs", status_code=202)
def submit(order: Order):
    job = start(order)
    with LOCK:
        return brief(job)


@app.get("/api/jobs")
def jobs():
    with LOCK:
        return [brief(job) for job in reversed(JOBS.values())]


@app.get("/api/jobs/{job_id}")
def job(job_id: str):
    with LOCK:
        if job_id not in JOBS:
            raise HTTPException(404, f"No job {job_id}.")
        return dict(JOBS[job_id])
