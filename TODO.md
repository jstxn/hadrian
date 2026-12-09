# TODO — High-Priority Engineering Audit Items

Prioritized backlog from a codebase audit covering correctness, security, memory/lifecycle management, and repo hygiene.

## P0 — Critical Correctness & Security

- [ ] **Fix quadratic algorithmic DoS in `strategies.stacked`** (`pipeline/planner/strategies.py:95-108`)
  - `fill()` searches linearly downward from `min(left, by_weight(...))` without capping by physical box capacity (`capacity()`).
  - A schema-valid order (`quantity = 20,000`, `mass = 0.001 kg`) takes ~9 s for a single candidate (minutes across 30 stacked candidates; hours at the schema max of `100,000`).
  - **Fix:** Upper-bound `k` by `capacity(bt, part, cap, t)[0]` and binary-search over `[1, hi]` instead of scanning linearly.

- [ ] **Harden `POST /api/import` against 500 crashes and zip bombs** (`pipeline/import_parts.py`, `pipeline/read_package.py`)
  - **Corrupt PDF → 500:** Uploading a corrupt `.pdf` with a valid `.step` + `.csv` raises `pymupdf.FileDataError` (`RuntimeError`), bypassing `except ValueError` (`pipeline/import_parts.py:180`, `pipeline/read_package.py:100`). Wrap `pymupdf.open` in a context manager and convert `FileDataError`/`RuntimeError` to `ValueError`.
  - **`bool` / `Infinity` / `NaN` in `parts.json`:** `isinstance(v, (int, float))` accepts `True` (`mass: True`) and `Infinity` (crashing FastAPI JSON serialization) (`pipeline/import_parts.py:140-142`). Explicitly reject booleans and non-finite floats, and reject non-standard JSON constants in `json.loads`.
  - **Spoofable zip size check:** `load_zip()` trusts `ZipInfo.file_size` headers (`pipeline/read_package.py:274-276`), and `unpack()` does not enforce a cumulative unpacked byte budget across multiple zips (`pipeline/import_parts.py:26-40`). Stream-read zip members against a running byte cap.

## P1 — High-Priority Functional, Memory, Lifecycle & Hygiene

- [ ] **Scrub private/local environment notes from `docs/HANDOFF.md`** (`docs/HANDOFF.md:218-246`, `docs/HANDOFF.md:332-340`)
  - Remove local machine paths, personal notes, and references to external local scripts/projects before sharing the repository externally.

- [ ] **Fix physical board overlap in zoned short slides** (`pipeline/planner/layout.py:113-114`)
  - When two zoned strips span the full box width (`wide_a + wide_b == nx`, e.g., two 3-cell parts in a `B24`), both `d6-{cx}` short slides extend across the entire `19.05 mm` thickness of the shared crossing slide and physically overlap.
  - **Fix:** Merge aligned full-span slides when they share a groove and height, or butt each short slide at the center line, and add a non-overlap geometry invariant test.

- [ ] **Fix WebGL GPU buffer leak on layered-crate thumbnails** (`crate-designer/src/view/stage.ts:44`, `crate-designer/src/view/pictures.ts:29-47`)
  - `stage()` allocates `seam()` geometries and materials for every deck without attaching them to `content`; `pictures.ts` only calls `free(content)`, leaking GPU resources on every multi-layer thumbnail render.
  - **Fix:** Only allocate `seams` when needed (e.g., via an option on `stage()` or inside `live.ts` alongside `guides`).

- [ ] **Fix frontend polling, state reset, and event lifecycle bugs**
  - **Uncancelled polling & 404 crash** (`crate-designer/src/screens/order.ts:60-80`): Cancel the 250 ms `watch()` poll when navigating away from `#/orders/<id>`, and handle HTTP 404 responses during polling instead of overwriting `open.job` with the error payload.
  - **Stale "View layers" / "Hide box" state** (`crate-designer/src/screens/order.ts:31-50,107`): Reset `explode`/`bare` toggles when switching from an exploded multi-layer crate to a single-layer crate so the box isn't left hidden with the toggle gone.
  - **Avoid hidden re-renders on unrelated routes** (`crate-designer/src/main.ts:27`): Only call `drawResult()` when navigating to an order screen (`crates`, `customer`, `factory`).
  - **Scope drag-and-drop & add double-submit guard** (`crate-designer/src/screens/form.ts:225-257`): Restrict global drop handling to Step 1/Step 2 (and fix `dragleave` flicker across child elements), and disable submit while `POST /api/jobs` is in flight.
  - **Guard zero-size `ResizeObserver` & `localStorage`** (`crate-designer/src/view/live.ts:63-68`, `crate-designer/src/screens/sides.ts:10-41`): Skip resize/projection updates when container width or height is `0`, and wrap `localStorage` access in `try/catch` so restricted browser contexts don't break boot.

- [ ] **Fix `ProcessPoolExecutor` lifecycle & stuck-job hazard** (`pipeline/app.py:39-56,89-98,111-118`)
  - Move `ProcessPoolExecutor` creation out of module import time into FastAPI's `lifespan` (`app.state`), so reloads and multi-client tests don't hit a permanently shut-down global pool.
  - Handle mid-loop submission failures in `start()` so jobs cannot remain stuck in `"running"` forever, and run `KEEP_JOBS` eviction when jobs finish as well as on submission.
