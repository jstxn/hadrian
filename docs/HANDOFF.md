# Hadrian Shipping Crate Designer — handoff

Status 2026-11-24: research and context, written before any code. Sections 1 to 9 are that
research, kept as written: the prototype that was built differs from the v1 shape suggested in §6.
Everything in them was checked against the brief in `docs/brief/` unless marked **unverified**.

Update 2026-12-04: the slotted-grid crate from `docs/notes/notes.md` is prototyped in Blender, in
`crate-model/`. §10 has the status and how to pick it up.

Update 2026-12-08: the prototype is built. `pipeline/` reads the customer's files and plans the
crates, and `crate-designer/` is the page. The README at the root says how to run it, and
`docs/process-pipeline/` explains how it works.

## 1. What this is

A take-home for Hadrian's **FDE (Forward Deployed Engineer) Builder interview**. The brief is a
Confluence page from Hadrian's Recruiting space, exported to PDF on 2026-11-01.

| File (under `docs/brief/`) | What it is |
|---|---|
| `Shipping Crate Designer.pdf` | The brief, 2 pages |
| `Sample Parts/PART-00{1,2,3}-*.glb` | Three sample part meshes |
| `Sample Parts/parts.json` | IDs, material, density, supplied mass, dimensions, suggested quantities |
| `Sample Parts/README.md` | Units and axes note, plus a hint to compute bounds yourself |

**About Hadrian** (from public sources): based in Torrance, CA. Builds automated factories that
make high-precision CNC-machined parts for aerospace and defense. AS9100 certified. Customers
include Anduril and Lockheed programs. In practice the "user" works in shipping or packaging at a
high-mix precision machine shop: many different parts, small batches, and parts that are
expensive and have finished surfaces.

## 2. What the brief asks

- **Build:** a working prototype that "helps a user design a shipping crate for one or more copies
  of a part."
- **Hard constraints:**
  - The crate is wood plus basic fasteners only. **No metal brackets.**
  - Don't model disposable packing (foam, bubble wrap).
- **Goals:** protect the contents in transit, and keep the crate practical and economical to
  **manufacture, handle and ship**.
- **Deliberately open:** "Part of your assignment is to determine what the application should do,
  who it is for, and what a useful first version looks like. User experience and technical
  implementation both matter."
- **Not expected:** production-ready or "fully certified engineering". **Expected:** a thoughtful,
  working prototype, plus a clear grasp of the decisions and trade-offs behind it.
- **Brief photos:** all three crates sit on skids.
  1. A closed crate with a lid, next to an open crate holding many small parts in a grid.
  2. A long open crate where a shaft rests on cross-blocks or cradles at intervals.
  3. A housing held in place by wood blocks inside an open crate.

  So internal blocking, cradles, skids and a lid are the expected vocabulary.
- **Cardboard option:** the brief notes that small aluminum parts "might be shipped in ordinary
  cardboard boxes". An app that can say "this doesn't need a crate" shows product judgment.

### Process

1. **Remote kickoff and build (60 min).** Ask questions and clarify requirements. "Your
   interviewer can act as any stakeholder you'd like." The questions are in §7.
2. **Async build.** "Required to use AI-assisted coding tools extensively. We are interested in
   how effectively you leverage these tools."
3. **On-site (60 min, no AI tools).** Demo the app and explain product and technical decisions,
   **architecture, data model and implementation choices**. Expect "requirements or inputs you
   haven't previously encountered". You may look at your code, but you can't use an LLM.

**Deliverables:**
- a runnable prototype
- its source code
- **the LLM logs used to produce it**
- a brief README on how to launch it

**Model access:** Hadrian's **Bifrost** gateway with a "VKH key". Neither the key nor the URL is
in the folder.

## 3. What the sample parts actually contain

Checked by parsing the GLBs directly: the scene graph, world-space vertex bounds, signed mesh
volume and connected bodies.

| | PART-001 bracket | PART-002 shaft | PART-003 housing |
|---|---|---|---|
| Material | 4140 steel | 4140 steel | 6061-T6 aluminum |
| Supplied mass | 21.5 kg | 27.0 kg | 11.8 kg |
| Bounds X×Y×Z (mm) | 360 × 220 × 258 | 1530 × 172 × 172 | 435 × 445 × 254 |
| Mesh | 6 overlapping boxes and cylinders | 6 coaxial cylinders and a key, long axis = X | 12 boxes and cylinders, open top |
| Origin | sits on z=0, centered in XY | axis on the origin (z −86…+86), x −740…+790 | sits on z=0, off-center (x −215…+220, y −230…+215) |
| Suggested qty | 1 / 4 / 8 | 1 / 2 / 4 | 1 / 4 / 8 |
| Net weight at those qtys | 21.5 / 86 / 172 kg | 27 / 54 / 108 kg | 11.8 / 47.2 / 94.4 kg |

These are traps to design around:

- **Z-up, not Y-up.** glTF and three.js assume +Y up, and GLTFLoader does not reorient. Loaded
  as-is, every part sits tipped 90°. Rotating −90° about X maps model Z to three.js Y. The
  sample README hints at this.
- **Don't trust the origin.** One part is centered on its axis and another is off-center.
  Normalize from computed world bounds (`Box3.setFromObject`), never from the origin.
- **Don't derive mass from the mesh.** Volume × density gives 44.5, 109.8 and 35.4 kg, which is
  2–4× the supplied values, because the bodies overlap. `parts.json` says to use the supplied
  masses. Let the user override mass, and require it when there's no metadata.
- **Bounds match `parts.json` exactly** (to 0.1 mm) once computed from vertices. There are no node
  transforms in these files: vertices are baked in world space.
- **Mesh `extras` describe each primitive**, for example
  `{shape: cylinder, radius: 0.044, height: 1.48}`. That's handy for placing cradles under the
  shaft's collars. A new on-site part won't have them, so treat them as optional.
- **Shape details:**
  - The shaft is an 88 mm main body with collars up to 172 mm in diameter. It will roll, so it
    needs cradles or V-blocks.
  - The housing is asymmetric, so its center of gravity is off-center.
  - No materials; vertex colors only. Generated by `trimesh`.
- **Weights are light.** Every suggested scenario is under 200 kg net. ASTM D6039 covers crates
  up to 1,800 kg (4,000 lb) net. At these sizes the hard problems are layout, blocking, handling
  and buildability, not structural strength.

**Likely on-site curveballs** (guess): a new GLB that is Y-up or in millimetres, has node
transforms, is much heavier or larger, or has no metadata; a different quantity; or a new
constraint such as export, a hand-carry weight limit, stacking or a stock-lumber change. Build
for arbitrary inputs, not the three samples.

## 4. Domain primer: what designing a crate involves

- **Inner size** = the packed envelope of the parts + clearance. **Outer size** = inner + wall,
  base and lid build-up. Outer size and gross weight drive freight cost and handling.
- **Internal blocking and bracing** stops parts moving:
  - cradles or V-blocks for round parts
  - dividers between multiple parts
  - corner and hold-down blocks

  All of it is wood, fastened to the crate. With no foam allowed, this is where most of the
  part-protection logic lives.
- **Base:** longitudinal **skids** (runners) for forklift or pallet-jack entry, with floorboards or
  plywood on top. ASTM D6039 defines skids as members that carry the load to the sides. Wider or
  heavier crates need more skids.
- **Walls and lid:** plywood or board sheathing framed with **cleats**. Fasten the lid with screws
  if the receiver has to inspect or reuse the crate.
- **Lumber:** nominal ≠ actual sizes (a 2×4 is 1.5 × 3.5 in, 38 × 89 mm). A cut list must use the
  actual sizes.
- **Export (ISPM 15):** solid-wood packaging has to be heat-treated (56 °C core for 30 min) and
  stamped with the IPPC logo, country code, facility number and HT. Plywood and OSB are exempt.
  This is a cheap, credible toggle.
- **Standards, for reference only** (the brief says certification isn't expected):
  - ASTM D6039 (open and covered wood crates; heavy-duty Style A and light-duty Style B)
  - ASTM D6199 (quality of wood members)
- **Markings** (nice to have): gross weight, center of gravity, "this side up", fork-entry sides.

## 5. Who it's for (candidates to test at kickoff)

1. **Shipping or crating tech on the floor.** Needs a build packet: cut list, fastener count,
   dimensioned views and a 3D view. Needs to be fast.
2. **Packaging or manufacturing engineer.** Owns the rules (clearances, stock, when to crate) and
   reviews the designs.
3. **Logistics or planning.** Needs outer dimensions, gross weight and cost for freight quotes.
4. **Outside crate vendor.** Needs a spec to quote against.

**Recommendation** (still to be confirmed): make the primary user the person who builds or orders
the crate. The product is the **build packet plus a shipping summary**. That maps directly to the
brief's "manufacture, handle, ship."

## 6. Suggested v1 shape (a recommendation, not a decision)

**Flow:**
1. Pick a sample part or upload a GLB.
2. Confirm the up-axis, units and mass.
3. Enter the quantity and requirements.
4. The app proposes an arrangement and a crate.
5. The user adjusts clearance, part orientation, stock, lid and skids.
6. Output: the build packet (cut list, BOM, fasteners, views) and the shipping summary (outer
   dimensions, tare, net and gross weight, cost, warnings).

**Architecture:**
- A browser app with no backend for v1. Designs save and load as JSON; the packet prints to PDF
  from the browser.
- **The crate engine is a pure, deterministic function**, `design(part, qty, options) →
  CrateDesign`, with unit tests. The 3D view only renders its output.
- That separation is the easiest thing to defend on-site without AI.

**Stack:** Vite + TypeScript + three.js (GLTFLoader loads GLB directly). Use react-three-fiber
only if React is the preference. Keep the dependency count small: you have to explain every
piece.

**Data model sketch:**
- `Part {id, name, mesh, units, upAxis, bboxMm, massKg, material}` — mass is supplied, never
  derived from the mesh
- `Requirements {qty, clearanceMm, handling: forklift|hand, export, stackable}`
- `Layout {placements: [{position, rotation}], envelopeMm}`
- `CrateDesign {innerMm, outerMm, members: [{kind: skid|floor|cleat|panel|block|cradle|lid, stock, lengthMm, transform}], fasteners, weights: {net, tare, gross}, cost, warnings}`
- `StockCatalog [{name, actualMm: [t, w], maxLengthMm, costPerUnit}]`

**Tests:** 9 golden scenarios (3 parts × 3 suggested quantities). Check dimensions, member counts
and weights, plus one Y-up/millimetre GLB to prove the normalization works.

**Cut from v1, with when to add each:**
- **Mesh-conforming blocking.** Use bounding boxes plus cradles; add it if a part's bbox wastes
  space.
- **Structural or FEA calculations.** Use rule-based sizing; add them only if a stakeholder needs
  certification.
- **Mixed-SKU crates.** Add only if kickoff says they're common.
- **Optimal 3D packing.** Grid arrangements with chosen orientations cover the samples.

## 7. Questions for the kickoff (the interviewer plays any stakeholder)

1. Who builds crates today, an in-house shop or a vendor? What do they work from now: a sketch,
   a spreadsheet or tribal knowledge?
2. Who would open this app first, and what do they do with the output?
3. Handling at both ends: forklift, pallet jack or hand carry? Is there a weight limit? Are crates
   stacked in transit?
4. Shipping modes: parcel, LTL truck, air or ocean? Any exports (ISPM 15)? Do customers have
   packaging specs (common in defense)?
5. Which lumber and plywood do they stock (sizes, lengths, costs)? What's the labor rate?
6. Are crates one SKU each, or are mixed parts in scope?
7. Are any crates reusable or returnable?
8. Part constraints: surfaces that must not bear load or touch each other, a required orientation
   (open-top housing up?), or a shaft that must not sag?
9. Clearances between parts and to the walls?
10. Where does a box stop and a crate start: weight, size or value?
11. Output format: printable build sheet, PDF, drawings or CAD export?
12. What do the "new inputs" at the on-site look like: new GLBs, new units or axes, new
    constraints?

## 8. Open decisions and risks for jstxn (settle these before building)

1. **The LLM-log deliverable would leak other work.** Raw Claude Code session logs
   (`~/.claude/projects/-home-jstxn-Development-temp-hadrian/*.jsonl`) contain the global
   instructions and memory index. That includes details about unrelated client work and
   local account information.
   This was checked by grepping this session's log.
   - The same folder also holds three unrelated sessions (herdr keybindings).
   - Options, in order of preference:
     - (a) run the build under a clean, separate Claude Code config with no global memory, rules
       or hooks (e.g. a separate `CLAUDE_CONFIG_DIR`; **unverified**: confirm it isolates
       everything)
     - (b) use the logs from Hadrian's Bifrost gateway
     - (c) sanitize the logs before submission (error-prone)
2. **Global rule conflict.** The global agent rules say never to mention AI use in code, docs or
   records. This brief requires extensive AI use and requires handing over the logs, and it's
   graded on how well the tools were used. Decide whether this project gets an exception. A clean
   config (1a) avoids the clash, because those rules simply wouldn't load.
3. **Bifrost setup.** You need the gateway URL and the VKH key from Hadrian. Claude Code usually
   points at Bifrost with `ANTHROPIC_BASE_URL=<gateway>/anthropic`, with the key in
   `ANTHROPIC_AUTH_TOKEN` or `ANTHROPIC_API_KEY`. Third-party guides disagree on which, so
   **confirm with Hadrian**.
4. **Timeline unknown.** The brief is dated 2026-11-01. Has the kickoff happened, and when is the
   on-site?
5. **Ownership at the on-site.** There is no AI on the day. Keep the stack small and the engine
   readable, and write or rework the core engine closely enough to explain any line of it.
6. **Not a git repo yet.** Run `git init` before the first line of code. The commit history also
   shows the process.

## 9. Sources

- [Hadrian raises $260M (TechCrunch, Jul 2025)](https://techcrunch.com/2025/07/17/hadrian-raises-260m-to-build-out-automated-factories-for-space-and-defense-parts)
- [Hadrian — What we build](https://www.hadrian.co/about)
- [Contrary Research: Hadrian](https://research.contrary.com/company/hadrian)
- [ASTM D6039/D6039M-18 Open and Covered Wood Crates](https://store.astm.org/d6039_d6039m-18.html) and [iTeh summary](https://standards.iteh.ai/catalog/standards/astm/0f36f440-19c4-472c-9763-e69853ba45bc/astm-d6039-d6039m-18)
- [USDA APHIS: exporting ISPM 15 wood packaging](https://direct.aphis.usda.gov/plant-exports/wood-packaging-material/export)
- [ISPM 15 (Wikipedia)](https://en.wikipedia.org/wiki/ISPM_15)
- [Bifrost: Claude Code](https://www.getmaxim.ai/bifrost/resources/claude-code) and [Claude Code LLM gateway docs](https://code.claude.com/docs/en/llm-gateway.md)

## 10. Blender prototype of the slotted-grid crate (status 2026-12-04)

The crate idea from `docs/notes/notes.md` is drawn in Blender 5.3: a stock box with slotted walls
on a 4 in pitch, and catalog slides, cradles and blocks that drop into the slots. It is there to
test the joints and the layout rules. The page doesn't run it: its counting rules were carried
over into `pipeline/planner.py`, and the planner's tests check them against what this model
reports for the same layouts (`pipeline/fixtures/engine-*.json`).

| File | What it is |
|---|---|
| `crate-model/grid_crate.py` | The engine. `BOX` is how the box is built, `PIECES` is the catalog, `PLAN` is an example pack plan. `build()` draws a plan and returns sizes, a pick list and warnings. |
| `crate-model/prototypes.py` | Four more crates, each one fix for a gap found in the main crate. |
| `crate-model/check_prototypes.py` | Builds the four and measures what each one claims. |
| `crate-model/grid_crate.blend` | The saved scene: the main crate and the four prototypes, as last built. |

**Open it and rebuild:**

```
~/.local/bin/blender crate-model/grid_crate.blend
~/.local/bin/blender crate-model/grid_crate.blend --python crate-model/grid_crate.py   # rebuild the main crate
~/.local/bin/blender crate-model/grid_crate.blend --python crate-model/prototypes.py   # rebuild the four
```

Each script deletes and rebuilds only its own collections. Save the file again after a rebuild.

**Checks.** Both passed on 2026-12-04:

```
~/.local/bin/blender -b --factory-startup --python-exit-code 1 --python crate-model/check_prototypes.py
~/.local/bin/blender -b --factory-startup --python-exit-code 1 --python ~/.cache/agent-proof/hadrian/tools/short_slide_check.py
```

**What's in the scene:**

- The main crate ("Grid crate") at the origin, 64 × 32 × 12 in inside. Loose copies of each
  piece are set out south of it, one the right way up and one turned over.
- Four prototypes in a row 2 m north of it, each with its name on the ground in front and its
  loose copies behind (north).

| Crate | Gap it answers | The fix |
|---|---|---|
| P1 Lid and fillers | Nothing was held down; stack heights didn't add up | Every stack reaches the lid, with 2 in fillers where needed. Stacks that cross lap at every layer. |
| P2 Wedges and bar | Leftover slack in a bay; parts lifting or tipping | A pair of folding wedges plus packing on the open sides, and a bar across the part's top in a groove's wall slots. |
| P3 Two-layer floor | Grooves both ways weaken the floor | The floor sheet stays uncut. The grooves are gaps in a ¼ in sheet on top. |
| P4 Shaft on V cradles | Shafts slide endwise; a round cut fits one diameter | V cradles under the 88 mm body, hold-downs stacked up to the lid, wedges at the free end. |

**Rules settled so far:**

- Pitch 4 in. Boards are ¾ in, in 20 mm slots, and a board end sits ½ in into its wall slot.
- Slides across the box (`grid.x`, counted from the west wall) are notched from the bottom.
  Slides along it (`grid.y`, counted from the north wall) are notched from the top. They half-lap
  where they cross.
- Every slide has a ¼ × ¼ in tongue underneath. It sits in a floor groove (one on every grid
  line, both ways) or in the top groove of an "f" slide. That is how slides stack.
- A short slide starts at a wall and stops at a crossing slide, with a flush corner lap.
- Stacks that cross need their layers at the same heights.
- With a lid, every stack has to reach it. A part needs a bar, a lid it reaches, or cradles.
- A pair of folding wedges only adjusts by its thin end: ¾ to 1 in for these. Wider gaps get
  packing in ⅛ in steps. Gaps under ¾ in can't take wedges.
- A round part sits in a 90° V with its axis r√2 above the point, so one V cradle takes any
  diameter. The hold-down above it is cut for one diameter.

**Still open:**

- No strength calculations, and no general test that solids don't overlap.
- Two bad layouts are accepted with no warning: a lengthwise slide under a deep cradle cut (it
  cuts the cradle in two), and a hold-down that doesn't match its cradle.
- Screws aren't drawn. Tongues and grooves are drawn with no clearance.
- The hold-down V is cut for 88 mm only.
- No prototype yet for a two-tier deck or the one-master-locator-per-slide rule.
- Slack under ¾ in has no fix beyond thin shims.
- A "40 in" box gives 41 in boards against 39 in clear. Not looked at yet.
- A short slide has to start at a wall, so there is no free-standing pocket.
- The packing strips have no loose copies, and the loose copies have no text labels.

**Working files outside the project** (`~/.cache/agent-proof/hadrian/`):

- `tools/shot.py` saves a picture of the scene from a given view without moving the viewport.
- `tools/short_slide_check.py` checks the short slides and the free-end warning.
- `tools/regress.py` writes a fingerprint of the main crate. Compare it with
  `tools/crate-before.json` to prove a script change didn't move anything.
- `tools/exploit_check.py` feeds bad layouts to the engine and prints what it says.
- `tools/part_profile.py` prints the shaft's radius along its length.
- `20261204-*/` hold the before/after pictures of each step.
