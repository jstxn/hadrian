# Pipeline

Customer package in, pack plan out.

- `read_package.py`: step 1, reads a customer's package zip (drawing, model, parts list) and cross-checks it.
- `import_parts.py`: what a customer drops on the form (a zip or loose files: PDF, STEP, CSV, GLB, a parts JSON), read into rows for it.
- `planner/`: step 2, the packing rules. An order in, ranked strategies out: boxes, layouts, pick lists and checks.
  `plan()` in its `__init__.py` runs the whole of it in one process; the service runs the same steps as a job.
  - `rules.py`: the box, its grid and the catalog's sizes, and the small rules that count with them.
  - `fit.py`: how many parts a box takes, on its floor, in cradles or in layers.
  - `strategies.py`: which boxes an order ships in, and every way an order is tried.
  - `catalog.py`: the stock as constants, each with its part number; each line of a pick list names the one it is pulled as.
  - `crate.py`: one box as it is filled: its pieces, the wedges and packing for each gap, and its pick list.
  - `layout.py`: where every part and piece goes in a box.
  - `checks.py`: checks 1 to 10, on the order and on each way a worker packs it.
  - `ranking.py`: the priority list, and the plans scored and ranked on it.

  Plans are ranked by the priority list at the top of `ranking.py` (`PRIORITIES`): each rule (flags, volume shipped, boxes, parts against
  a wall, load off centre, packing pieces) rates a plan 1 to 5 by fixed steps and counts its weight times over, and the
  highest total ranks first (a tie goes to the plan that ships less). Volume and boxes are rated against the leanest
  plan. Change a weight or a step there to change what wins; each plan card on the page has its scorecard.
- `schema.py`: the order the service takes and the plan it gives back, declared once. Anything else in an order is refused,
  and every answer is checked against it on the way out. `uv run python schema.py` writes them to `../docs/schema/`, and the stock to `../docs/catalog.json`,
  and the page's types are generated from those (`npm run types`, which `npm run build` runs).
- `app.py`: the web service around the planner. Each order is a job, and a pool of workers tries its candidate strategies. Once the page is built (`npm run build`), it serves that too, beside `/api`: the Docker image runs it this way.
- `tests/`: a test file for each of the above.

## Run the web app

Two terminals. The page is served by Vite from `../crate-designer` and calls the service under `/api`.

```
cd pipeline && uv run uvicorn app:app --port 8000
cd crate-designer && npm install && npm run dev
```

Open http://localhost:5173/, drop a zip or part files on the page (try `fixtures/cable-guide-fixture.zip`, or everything in
`../docs/brief/Sample Parts`), type the parts in, or pick a sample order. Fill in what is marked in yellow and press "See my crates": the order opens with every crate listed and drawn side by side in 3D, three alike as three
(point at a piece to see what it is; click a crate, or its card, to pick it), beside the picked crate's sizes and the packing
pieces that go in it, by code, size and count.
"Customer plan" gives the plan as one sheet for the customer, "Factory packet" as a cover and a step-by-step sheet per crate for the packers, and Orders lists every order sent.
Jobs are kept in memory, so a restart of the service forgets them. It starts each time with five sample orders
(`fixtures/sample-orders.json`) already listed, each titled by the one thing it shows: three crates of three sizes, two
part types zoned in one box (the brief's parts, the shafts on V cradles), three part types stacked in layers, many alike
parts in one big box, and a carton. The tests plan these and sixteen more (`tests/orders.json`): one layer to seven and
what limits a stack, a split the score decides, a custom crate, a flagged one and more.

## Tests

```
cd pipeline && uv run python -m unittest
cd crate-designer && npm run build
```
