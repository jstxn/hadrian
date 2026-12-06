# Product: slotted-grid crate designer

Status 2026-11-24: draft. Built from `notes.md`. `process.md` walks through the end-to-end process,
a worked example and the pack-plan JSON. Each rule is tagged:

- **Decided**: from the notes and the drawings already agreed.
- **Proposed**: a default to keep or change.
- **Open**: needs a call before building. All of these are listed in §9.

## 1. Summary

Every crate is a **stock box** with grooves on the inside of its walls at a fixed pitch. Pre-made
**slides, cradles and blocks** from a catalog drop into those grooves. They come in varied sizes
and materials: wood to separate parts and carry load, foam to protect surfaces. A client enters a part's
model file, dimensions and quantity. The app picks the box (or boxes), places the parts on the
grid, and chooses the catalog pieces and their grooves. It returns a **pack plan**:

- JSON for a packing machine
- a printed pack sheet for a person
- a view for the client showing how the part is protected and what shipping it takes

Because everything sits on one grid, a layout is just a list of whole-number positions and piece
ids. That keeps the layout logic simple to compute, test and explain.

Constraints from the brief:

- The crate is wood plus basic fasteners only. No metal brackets.
- Don't model disposable packing such as foam or bubble wrap.
- The crate must protect the parts in transit and still be practical and economical to build,
  handle and ship.

## 2. Who it's for (Decided, from the notes)

| Who | What they do with it |
|---|---|
| **Client** (primary) | Enters the part's model file, dimensions and quantity. Is told about our limits straight away. Sees the recommended layout, the protection and the box count. |
| **Packer**, a person or a machine | Packs to the plan: a pick list, then which piece goes in which groove and where each part sits. |
| **Packaging lead** (Proposed) | Looks after the stock box sizes, the piece catalog and the layout guidelines. |
| **Logistics** (Proposed) | Uses the outer size and gross weight to book freight. |

## 3. The crate system

### 3.1 Stock boxes (Decided: varied sizes on one grid. Proposed: skids and a lid)

Boxes come in varied stock sizes. The exact sizes stay open while we research. What matters is
that every box uses the same groove pitch (example: 4 in, about 100 mm) and its inside measures a
whole number of cells, so any piece built for the grid fits any box. Each box is a standard crate
(skids, a floor, four walls and a screwed-down lid). Its walls have vertical grooves on the
inside.

```
  top view, lid off
              |<->| pitch, e.g. 4 in
  +---v---v---v---v---v---v---v---v---v---v---v---v---v---v---v---+
  |                                                               |
  >                                                               <
  |                                                               |
  >                                                               <
  |                                                               |
  >                                                               <
  |                                                               |
  +---^---^---^---^---^---^---^---^---^---^---^---^---^---^---^---+
   v ^ > <  = a groove in the inside face of that wall

  inside face of a long wall: grooves run floor to top, open at the top
  +---------------------------------------------------------------+
  |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |
  |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |
  |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |
  +---------------------------------------------------------------+
  ============================ floor ==============================

  end view
  +===========================================+  lid, screwed down
  |                                           |
  |   grooved walls; boards and blocks sit    |
  |   inside on the floor                     |
  |                                           |
  +===========================================+  floor
    [####]           [####]            [####]    skids; forks go between
```

### 3.2 How a groove is made (Proposed: cleat strips)

```
  A) routed into the panel              B) cleat strips on an uncut panel

  ############################          ############################  panel
  ######  ######  ######  ####          ####  ####  ####  ####  ####  strips
        ##                                  ##
        ##   board                          ##   board
```

| | A) routed | B) cleat strips |
|---|---|---|
| Tools | Needs a router or a table saw | Saw and screws only |
| Wall strength | Panel thinner at every groove | Panel stays whole |
| Inside space | None lost | Loses one strip thickness per wall |
| Fits "wood + basic fasteners" | Yes | Yes, and any shop can build it |

B is the default because it needs no machining and doesn't weaken the walls.

### 3.3 The piece catalog (Decided)

Every slide, cradle and block is pre-made and kept in stock, in **varied sizes and materials**.
Each one has an id, and the id looks up the piece's type, material and dimensions. A plan refers to
pieces by id only. Exact sizes aren't fixed: the catalog grows with the parts we ship.

**Grid compatibility.** Every piece has to fit the grid, whatever its size or material:

- Slides and cradles are as long as a box's inside size, a whole number of pitches, so they span
  wall to wall.
- Their thickness fits a groove.
- Height and cut shape vary with the job.
- Blocks come in a few sizes, and the app picks the largest one that fits the slack.

**Materials by job.**

| Material | Job | Examples |
|---|---|---|
| Wood | Separate parts and carry load: dividers, cradles, blocks | `d40`, `a12`, `k2` |
| Foam | Protect a finished surface: a liner slide next to a part | `f40` |

The brief says the crate is all wood plus basic fasteners, and treats foam as disposable packing
we don't have to model. So **the structure stays wood**, and foam slides are optional protective
liners inside it.

```
   d40: divider            a12: cradle               k2: block
   +------------------+    +-------\    /-------+    +---+
   |                  |    |        \__/        |    |   |
   |                  |    |                    |    +---+
   +------------------+    +--------------------+
   splits a bay            a 2 in round cut holds    fills the gap between
                           a round part              a part and a board

   f40: foam slide
   +------------------+
   |::::::::::::::::::|
   |::::::::::::::::::|
   +------------------+
   lines a bay to protect a finished surface
```

These are examples. The sizes show the shape of the catalog, not final sizes.

| Id | Type | Material | Size | Cut | Used for |
|---|---|---|---|---|---|
| `a12` | cradle | wood | 12 in long × 4 in high | 2 in round cut | small round parts (from the notes) |
| `d40` | divider | wood | 40 in long × 4 in high | none | splitting a 40 in box |
| `k2` | block | wood | 2 × 2 × 4 in | none | filling slack next to a part |
| `f40` | slide | foam | 40 in long × 4 in high | none | lining a bay next to a finished surface |

### 3.4 Board rules (Proposed)

1. **Every slide or cradle spans wall to wall** and sits in a groove at each end. There are no
   short boards with one loose end.
2. **Where two boards cross, they interlock** with notches half the board's height, like the
   dividers in a bottle box.
3. **A board that's a cradle in one bay and a divider in another is its own catalog piece**, as in
   layout C. Where crossing notches go on catalog boards is still open (§9).

```
  crosswise board: notch from the bottom      lengthwise board: notch from the top
  +--------------------------+                +-----------+  +-----------+
  |                          |                |           |  |           |
  |            +--+          |                |           +--+           |
  |            |  |          |                |                          |
  +------------+  +----------+                +--------------------------+
   one slides down onto the other where they cross (X in the layouts below)
```

## 4. Example layouts (Decided)

These are not to scale: they show which pieces go where, not real sizes. `process.md` §7 has a
worked example with its pack-plan JSON.

```
  A) 3 x shaft: three cradles and nothing else
  +---v---v---v---v---v---v---v---v---v---v---v---v---v---v---v---+
  |   C                           C                           C   |
  >  =C===========================C===========================C=  <
  |   C                           C                           C   |
  >  =C===========================C===========================C=  <
  |   C                           C                           C   |
  >  =C===========================C===========================C=  <
  |   C                           C                           C   |
  +---^---^---^---^---^---^---^---^---^---^---^---^---^---^---^---+

  B) 4 x housing: one board each way gives four bays; blocks take up the slack
  +---v---v---v---v---v---v---v---v---v---v---v---v---v---v---v---+
  |  [] +----------------+ []     #  [] +----------------+ []     |
  >     |    housing     |        #     |    housing     |        <
  |  [] +----------------+ []     #  [] +----------------+ []     |
  >###############################X###############################<
  |  [] +----------------+ []     #  [] +----------------+ []     |
  >     |    housing     |        #     |    housing     |        <
  |  [] +----------------+ []     #  [] +----------------+ []     |
  +---^---^---^---^---^---^---^---^---^---^---^---^---^---^---^---+

  C) mixed, for later: 1 shaft + 1 housing + 2 brackets. Every crosswise
     board spans the full depth: a cradle above the long board, a divider below it.
  +---v---v---v---v---v---v---v---v---v---v---v---v---v---v---v---+
  |   C                           C               C           C   |
  >  =C===========================C===============C===========C=  <
  |   C                           C               C           C   |
  >###X###########################X###############X###########X###<
  |   #  [] +----------------+ [] #  +-------+ [] # +-------+ #   |
  >   #     |    housing     |    #  |bracket|    # |bracket| #   <
  |   #  [] +----------------+ [] #  +-------+ [] # +-------+ #   |
  +---^---^---^---^---^---^---^---^---^---^---^---^---^---^---^---+

  #  divider    C  cradle    X  boards cross (interlocked)    =  shaft    []  block
```

## 5. Fitting parts to the grid (Proposed)

A part takes up a whole number of cells in plan view. To keep it simple, assume each bay has a
board on both sides:

```
cells = ceil((part size + board thickness) / pitch)
slack = cells x pitch - board thickness - part size      (catalog blocks fill this)
```

With placeholder values of a 4 in pitch and ¾ in boards, the sample parts from `parts.json`
come out as follows. Sizes are X × Y as modeled, Z up, converted from mm:

| Part | Size X × Y (in) | Cells | Slack X / Y (in) |
|---|---|---|---|
| PART-001 bracket | 14.2 × 8.7 | 4 × 3 | 1.1 / 2.6 |
| PART-002 shaft | 60.2 × 6.8 | 16 × 2 | 3.0 / 0.5 |
| PART-003 housing | 17.1 × 17.5 | 5 × 5 | 2.1 / 1.7 |

Other rules:

- The app can turn a part 90° in plan if that uses fewer cells.
- **v1 places parts in one layer.** Stacking layers on a deck board comes later.

## 6. What the app does

```
   client: model file, dimensions, quantity
          |
          v
   +-----------------------------------------------------+
   | 1. measure the part; compare with the dimensions    |
   | 2. check against stock box sizes and limits         |  --> warn the client early
   | 3. convert the part's size to cells (section 5)     |
   | 4. pick the smallest stock box(es) that fit         |
   | 5. place the parts; pick catalog slides, cradles    |
   |    and blocks, and assign their grooves             |
   | 6. add up the pick list, weights and warnings       |
   +-----------------------------------------------------+
          |
          v
   pack plan:  JSON (machine)  +  pack sheet (person)  +  client view
```

- **Inputs:**
  - the model file (GLB) and the dimensions
  - confirmation of the up-axis, units and mass (mass is supplied, never derived from the mesh)
  - the quantity
- **The app tells the client early when:**
  - the part is bigger than the largest box
  - the order needs more than one box
  - the entered dimensions don't match the model
  - a box would go over the weight limit
  - no catalog cradle fits a round part
- **Pack plan:**
  - the boxes, the groove → piece-id grid for each box, part placements, blocks, the pick list and
    warnings (full schema in `process.md` §7)
  - the same plan prints as a pack sheet and draws the client view

## 7. Data model (Proposed)

Every position in a layout is a whole number on the grid. Catalog entries carry the real sizes.

```
BoxType     { id, insideSize: [l, w, h], pitch }             stock box catalog
Piece       { id, type: divider | cradle | block | slide, material: wood | foam,
              size: [l, h, t], cut?: { shape: round, diameter, at } }   piece catalog
PackPlan    { partId, quantity, units, boxCount, boxes[], pickList, warnings[] }
BoxPlan     { box, boxType, insideSize, partCount, partsMass, layout }
Layout      { pitch, grid: { x: { groove: pieceId }, y: { groove: pieceId } }, parts[] }
Placement   { cell: [x, y], cells: [w, d], rotationDeg, blocks: { N|E|S|W: pieceId } }
```

## 8. v1 scope

| In v1 | Later (add when) |
|---|---|
| The three sample parts, plus any GLB with a confirmed up-axis and units | |
| One part type per plan, in any quantity, split across boxes when needed | Mixed parts, as in layout C (if clients ask for it) |
| A small stock box set and a starter catalog | More sizes (when a part keeps landing in a box that's too big) |
| Automatic grid layout, one layer | Stacked layers (if single-layer boxes get too big) |
| Client view, pack-plan JSON, printed pack sheet | Driving a real packing machine (once its input format is known) |
| | Structural checks (if someone needs certification) |

## 9. Open decisions

Sizes stay open on purpose while we research: box sizes, piece sizes, the pitch and the weight
limits. The examples in this doc show the shape of the system, not final numbers.

1. **Crossing notches on catalog boards.** Either cut them at every grid line, so any board can
   cross any other but every board is weaker, or make catalog variants with notches only where
   needed, which means more ids.
2. **How blocks are held:** screwed to the floor and boards for each shipment, or keyed into a
   floor grid?
3. **Units.** Wood in inches and parts in mm as supplied? The plan declares its units either way.
4. **Reuse.** Do boxes and pieces come back? If they do, stock boxes pay off faster.
5. **The packing machine.** What does it accept? The pack-plan JSON is our side of that contract.

## 10. Risks

- **Loads on the boards.** Eight brackets weigh 172 kg. In transit, the sideways force goes
  through the boards into the grooves. Board thickness and groove depth need a rule of thumb, and
  the boards may need screwing to the floor.
- **Slack is part of the design.** There's no foam, so every gap needs a block. Fixed block sizes
  leave some play, and a part that sits badly on the grid gets a lot of blocks. The slack column
  in §5 shows where.
- **The catalog grows fast.** Box sizes × piece types × materials × lengths × notch variants
  multiply. Keep the starter set small and grow it from real orders.
- **Irregular parts.** The housing is open-topped and asymmetric, so its center of gravity is off
  center. Blocks against its bounding box may land on thin walls or flanges. Its orientation and
  contact faces need a check.
