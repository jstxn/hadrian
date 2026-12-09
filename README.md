# Hadrian shipping crate designer

A prototype for the Hadrian FDE take-home. A customer drops in their part files, checks what was read, and gets a
plan for the crates to ship them in. Every crate is a stock box with grooves every 4 in, and boards, cradles and
wedges slide into those grooves to hold the parts.

![The sample order: both crates side by side in 3D, the picked one ringed, beside its sizes and the packing pieces that go in it](docs/screenshots/3-your-crates.png)

A demo of the 3D crate view (1 min 41 s): turning and zooming, pointing at a piece to see what it is, hiding the box,
the pressure points, and the layers lifted apart, looked at one by one and dragged. It plays here; click it for the
full-size video, `docs/demo/crate-3d-demo.mp4`.

[![A demo of the 3D crate view: an order of three part types in three layers is turned, zoomed and pointed at, its box hidden, its pressure points shown, and its layers lifted apart, faded one by one and dragged](docs/demo/crate-3d-demo.webp)](docs/demo/crate-3d-demo.mp4)

## Run it

With Docker (Docker Desktop on a Mac is fine), from the repo root:

```
docker compose up --build
```

Open http://localhost:8000/ once it says `Uvicorn running`. The first build takes a minute or so; Ctrl-C stops it.

Or without Docker, in two terminals from the repo root, with Python 3.11+ and uv, and Node 20.19+ or 22.12+:

```
cd pipeline && uv run uvicorn app:app --port 8000
cd crate-designer && npm install && npm run dev
```

and open http://localhost:5173/.

Either way, drop in everything in `docs/brief/Sample Parts/` and say how many of each part you are shipping, or pick a
sample order.

## Check it

```
cd pipeline && uv run python -m unittest
cd crate-designer && npm run build && node --test src/crate/steps.test.ts
```

## What's where

| Folder | What it is |
|---|---|
| `pipeline/` | The service (Python, FastAPI). Reads the customer's files, plans the crates, and runs each order as a job. Its README lists the modules. |
| `crate-designer/` | The page (TypeScript, Vite, three.js): bring your parts, check the details, see your crates, and print a crate plan for the customer and a packing packet for the factory. |
| `crate-model/` | The crate as a 3D model, built in Blender by Python scripts. The planner's numbers are checked against it. `docs/HANDOFF.md` §9 says how to open and rebuild it. |
| `docs/` | Everything else, listed below. |

## Docs

| Path | What it is |
|---|---|
| `docs/process-pipeline/` | How it works, in four sheets: the whole flow, reading the input, planning the crates, laying out a crate. Start here. |
| `docs/planning-algorithm/` | The planner in three sheets: how a plan is found, the counting formulas, and how plans are scored and ranked. |
| `docs/schema/` | The order the service takes and the plan it gives back, as JSON Schema. `pipeline/schema.py` writes them, and a test fails when they fall behind it. The page's types are generated from them on every build. |
| `docs/screenshots/` | The app with the sample order, from bringing the parts in to the customer's crate plan and the factory's packing packet, plus the carton answer for a small order and the Orders page. |
| `docs/demo/` | A demo video of the 3D crate view (`crate-3d-demo.mp4`), and the animated copy the README plays. |
| `docs/catalog.json` | Every stock item a crate is built from (boxes, slides, cradles, hold-downs, bars, decks, wedges and packing strips), each with its part number. `pipeline/planner/catalog.py` declares them and `uv run python schema.py` writes this file; each line of a plan's pick list names the part number it is pulled as. |
| `docs/planner-inputs.md` | Every value the packing rules run on: what the order gives and what is fixed, with where each fixed value comes from. |
| `docs/HANDOFF.md` | Research from before the build (the brief, the sample parts, crate basics, open questions) and the crate model's status. |
| `docs/brief/` | The assignment as given: the brief and the sample parts. |
| `docs/notes/` | My first notes on the slotted-grid idea. |

## Known limits

- The box weight limits (30, 50, 200 and 250 kg) are placeholders. Nothing has been load-tested.
- The priority list's weights and its 1-to-5 steps (`PRIORITIES` in `pipeline/planner/ranking.py`) are a first guess. They
  should come from Hadrian's freight, labour and damage costs.
- The planner weighs the parts only. The page estimates what the box and its packing weigh from `crate-designer/src/crate/materials.ts`, and nothing is checked against that.
- Layers rest on a deck carried by the slides below it, so a layer with a deck on it keeps a cell clear of each end wall.
  A cleat on the wall would win that cell back (eight flanges would fit two B16s instead of two B24s); it isn't built.
- Parts ship the way up they are given: one taller than a box's 304.8 mm inside needs a custom crate, even where it would
  fit lying down.
- Every part takes at least one whole 4 in cell, so tiny parts in bulk get far more crates than their weight needs:
  20,000 washers 20 mm across and 40 small plates, 28 kg in all, fill nineteen B64s and a B40. Small parts would be
  bagged, which isn't modelled.
- The factory packet's pick list has a column for each crate layout. An order with ten or so different layouts makes it
  cramped, though it still fits the page.
- Nothing is stored. Jobs live in the service's memory, the latest 50 of them, and are gone when it restarts; it starts
  again with the sample orders listed.
