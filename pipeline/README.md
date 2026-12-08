# Pipeline

Customer package in, pack plan out.

- `read_package.py`: step 1, reads a customer's package zip (drawing, model, parts list) and cross-checks it.
- `import_parts.py`: what a customer drops on the form (a zip or loose files: PDF, STEP, CSV, GLB, a parts JSON), read into rows for it.
- `planner.py`: step 2, the packing rules. An order in, ranked strategies out: boxes, layouts, pick lists and checks.
- `schema.py`: the order the service takes and the plan it gives back, declared once. Anything else in an order is refused,
  and every answer is checked against it on the way out. `uv run python schema.py` writes them to `../docs/schema/`.
- `app.py`: the web service around the planner. Each order is a job, and a pool of workers tries its candidate strategies.

## Run the web app

Two terminals. The page is served by Vite from `../crate-designer` and calls the service under `/api`.

```
cd pipeline && uv run uvicorn app:app --port 8000
cd crate-designer && npm install && npm run dev
```

Open http://localhost:5173/, drop a zip or part files on the page (try `fixtures/cable-guide-fixture.zip`, or everything in
`../docs/brief/Sample Parts`), type the parts in, or pick a sample order. Fill in what is marked in yellow and press "See my crates": every crate shows as a picture,
a crate opens in 3D, and "Packing plan to print" gives the plan as a sheet.
Jobs are kept in memory, so a restart of the service forgets them.

## Tests

```
cd pipeline && uv run python -m unittest
cd crate-designer && npm run build
```
