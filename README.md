# Hadrian shipping crate designer

A prototype for the Hadrian FDE take-home. A customer drops in their part files, checks what was read, and gets a
plan for the crates to ship them in. Every crate is a stock box with grooves every 4 in, and boards, cradles and
wedges slide into those grooves to hold the parts.

![The crates screen for the sample order: two crates, 142.1 kg of parts](docs/screenshots/3-your-crates.png)

## Run it

Two terminals, from the repo root. Needs Python 3.11+ with uv, and Node.

```
cd pipeline && uv run uvicorn app:app --port 8000
cd crate-designer && npm install && npm run dev
```

Open http://localhost:5173/ and drop in everything in `docs/brief/Sample Parts/`, or pick a sample order.

## Check it

```
cd pipeline && uv run python -m unittest
cd crate-designer && npm run build
```

## What's where

| Folder | What it is |
|---|---|
| `pipeline/` | The service (Python, FastAPI). Reads the customer's files, plans the crates, and runs each order as a job. Its README lists the modules. |
| `crate-designer/` | The page (TypeScript, Vite, three.js): bring your parts, check the details, see your crates. |
| `crate-model/` | The crate as a 3D model, built in Blender by Python scripts. The planner's numbers are checked against it. `docs/HANDOFF.md` §10 says how to open and rebuild it. |
| `docs/` | Everything else, listed below. |

## Docs

| Path | What it is |
|---|---|
| `docs/process-pipeline/` | How it works, in four sheets: the whole flow, reading the input, planning the crates, laying out a crate. Start here. |
| `docs/schema/` | The order the service takes and the plan it gives back, as JSON Schema. `pipeline/schema.py` writes them, and a test fails when they fall behind it. |
| `docs/screenshots/` | The app with the sample order, from bringing the parts in to the printed packing plan, plus the carton answer for a small order. |
| `docs/HANDOFF.md` | Research from before the build (the brief, the sample parts, crate basics, open questions) and the crate model's status. |
| `docs/brief/` | The assignment as given: the brief and the sample parts. |
| `docs/notes/` | My first notes on the slotted-grid idea. |

## Known limits

- The box weight limits (30, 50, 200 and 250 kg) are placeholders. Nothing has been load-tested.
- Weights are the parts only. The crate, boards and packing aren't weighed.
- Nothing is stored. Jobs live in the service's memory and are gone when it restarts.
