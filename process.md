# Crate planning: process and idea

Status 2026-11-24: draft for research. Builds on `notes.md` and `product.md`. `product.md` has the
detail on how the box is built and how parts are fitted to the grid. Sizes stay broad for now:
boxes and pieces come in varied sizes that all fit one grid. The box sizes, piece ids and 4 in
pitch here are **examples**.

## 1. The idea

Every box we pack in has slotted walls on a fixed grid. Pre-made slides, cradles and blocks come
from a catalog and drop into those slots. They come in varied sizes and materials (wood to
separate, foam to protect), and every one fits the grid. When a client sends us a part, the app turns it into a
**pack plan**: which box to use, which pieces go in which slots, and where each part sits. The
same plan does three jobs:

- tells a packer (a person or a machine) exactly what to do
- shows the client how their part is protected and what shipping it takes
- warns the client early if the part runs into our limits

## 2. Who's involved

| Who | Role |
|---|---|
| **Client** | Requests the part. Sends the model file, the dimensions and the quantity. Sees the plan. |
| **App (layout engine)** | The middle piece. Turns the part and quantity into a pack plan. |
| **Packer** | A person or a packing machine. Picks the pieces and packs to the plan. |
| **Packaging lead** (Proposed) | Looks after the box sizes, the piece catalog and the packing guidelines. |

## 3. The process

```
  CLIENT                       APP (layout engine)                PACKER (person or machine)

  1. request a part:  ------>  2. measure the part from the
     model file,                  model; compare it with the
     dimensions, qty              dimensions entered
                               3. check it against our box
                                  sizes and layout limits
     sees limits      <------     (too big? how many boxes?)
     right away
                               4. calculate the layout:
                                  - smallest stock box(es)
                                  - parts placed on the grid
                                  - slides, cradles, blocks
                                    from the catalog
                               5. draw the recommended layout
  6. sees the plan:   <------
     layout, protection,       7. write the pack plan (JSON) ---> 8. pull pieces on the pick list
     box count                                                    9. PACK!
```

1. **Request.** The client asks for a part and sends its model file (GLB), its dimensions and the
   quantity.
2. **Measure.** The app reads the part's size from the model and checks it against the dimensions
   entered. A mismatch usually means wrong units or the wrong up-axis.
3. **Check limits.** The app compares the part with our box sizes and layout limits, and tells the
   client straight away if the part is too big, needs more than one box or is too heavy.
4. **Calculate the layout.** It picks the smallest stock box that fits, places the parts on the
   grid, and picks slides, cradles and blocks from the catalog. It follows the guidelines in §6:
   protection, weight and fit.
5. **Draw it.** The app renders the recommended layout as a top view.
6. **Show the client.** The client sees the layout, how each part is protected and how many boxes
   the order takes.
7. **Hand off.** The app writes the pack plan as JSON (§7).
8. **Pick.** The packer pulls the pieces on the pick list.
9. **PACK!**

## 4. The box

Every stock box has the same build. Its walls are grooved on the inside at a fixed pitch (here
4 in, about 100 mm). Skids, the floor, the lid and how the grooves are made are covered in
`product.md` §3.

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

  inside face of a wall: grooves run floor to top, open at the top
  +---------------------------------------------------------------+
  |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |
  |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |
  |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |   |
  +---------------------------------------------------------------+
  ============================ floor ==============================
```

Board rules (from `product.md` §3.4):

- Every slide or cradle spans wall to wall and sits in a groove at each end.
- Where two boards cross, they interlock with notches half the board's height.

## 5. The piece catalog

Every piece is pre-made and kept in stock, in **varied sizes and materials**. Each one has an id,
and the id looks up the piece's type, material and dimensions. A plan only ever refers to pieces
by id.

**Every piece fits the grid**, whatever its size or material:

- Slides and cradles are as long as a box's inside size, a whole number of pitches, so they span
  wall to wall.
- Their thickness fits a groove.
- Height and cut shape vary with the job.

| Material | Job |
|---|---|
| Wood | Separate parts and carry load: dividers, cradles, blocks |
| Foam | Protect a finished surface: a liner slide next to a part |

The brief says the crate is all wood plus basic fasteners, and treats foam as disposable packing
we don't have to model. So the structure stays wood, and foam slides are optional liners inside
it.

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

These are example pieces. The sizes show the shape of the catalog, not final sizes.

| Id | Type | Material | Size | Cut | Used for |
|---|---|---|---|---|---|
| `a12` | cradle | wood | 12 in long × 4 in high | 2 in round cut | small round parts (from the notes) |
| `d40` | divider | wood | 40 in long × 4 in high | none | splitting a 40 in box |
| `k2` | block | wood | 2 × 2 × 4 in | none | filling slack next to a part |
| `f40` | slide | foam | 40 in long × 4 in high | none | lining a bay next to a finished surface |

## 6. Layout guidelines (Proposed)

The app follows these when it builds a layout:

- **Protection:**
  - Parts touch only wood pieces, never each other.
  - Round parts rest on at least two cradles.
  - Any gap wider than a set amount gets a block, so nothing can shift.
  - A finished surface that mustn't touch wood gets a foam slide.
- **Weight:**
  - Heavy parts go low and toward the middle.
  - A box stays under the gross-weight limit for how it will be handled. If it would go over, the
    order splits into more boxes.
- **Fit:**
  - Use the smallest stock box first, then the fewest boxes.
  - Turn a part 90° if that takes fewer cells.
- **Scope:** one part type per plan, which is the brief's scope. The grid can hold mixed parts
  later (§8, layout C).

## 7. Worked example: 4 housings

Four PART-003 housings (17.1 × 17.5 in, 11.8 kg each) go into one illustrative `B40` box with an
inside size of 40 × 40 × 12 in:

- Each housing takes 5 × 5 cells.
- One divider each way makes four 20 in bays.
- Each housing sits in a corner. A `k2` block on each of its two inner sides takes up the slack:
  the bay is about 19.6 in clear and the housing is 17.1 to 17.5 in.

```
  B40, top view (not to scale)
  +---v---v---v---v---v---v---v---v---v---+
  >+--------------+   #   +--------------+<
  ||   housing    |[] # []|   housing    ||
  >+--------------+   #   +--------------+<
  |      []           #           []      |
  >###################X###################<   d40 in groove y5
  |      []           #           []      |
  >+--------------+   #   +--------------+<
  ||   housing    |[] # []|   housing    ||
  >+--------------+   #   +--------------+<
  +---^---^---^---^---^---^---^---^---^---+
                      d40 in groove x5          []  k2 block
```

The pack plan for this order:

```json
{
  "partId": "PART-003",
  "quantity": 4,
  "units": { "length": "in", "mass": "kg" },
  "boxCount": 1,
  "boxes": [
    {
      "box": 1,
      "boxType": "B40",
      "insideSize": [40, 40, 12],
      "partCount": 4,
      "partsMass": 47.2,
      "layout": {
        "pitch": 4,
        "grid": {
          "x": { "5": "d40" },
          "y": { "5": "d40" }
        },
        "parts": [
          { "cell": [0, 0], "cells": [5, 5], "rotationDeg": 0, "blocks": { "E": "k2", "S": "k2" } },
          { "cell": [5, 0], "cells": [5, 5], "rotationDeg": 0, "blocks": { "W": "k2", "S": "k2" } },
          { "cell": [0, 5], "cells": [5, 5], "rotationDeg": 0, "blocks": { "E": "k2", "N": "k2" } },
          { "cell": [5, 5], "cells": [5, 5], "rotationDeg": 0, "blocks": { "W": "k2", "N": "k2" } }
        ]
      }
    }
  ],
  "pickList": { "d40": 2, "k2": 8 },
  "warnings": []
}
```

| Field | Meaning |
|---|---|
| `partId`, `quantity` | The part and how many copies. One part type per plan. |
| `units` | Declared once, so no number needs a unit suffix. |
| `boxCount` | How many boxes the order takes. Always equals the number of entries in `boxes`. |
| `boxes[].boxType` | A stock box from the box catalog. |
| `layout.pitch` | Distance between grooves. |
| `layout.grid.x` | Groove number, counted from the west wall → the id of the board that runs north–south in it. Empty grooves are left out. |
| `layout.grid.y` | The same, counted from the north wall, for boards that run east–west. |
| `parts[].cell` | The part's top-left cell. `[0, 0]` is the north-west corner. |
| `parts[].cells` | The part's footprint, in cells. |
| `parts[].blocks` | For each side of the part, the block that fills its slack. |
| `pickList` | Every piece to pull for the whole order, with counts. |
| `warnings` | Limits the client and packer should know about (§9). |

## 8. More layouts on the same grid

These are from `product.md` §4 and are not to scale.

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

  C) mixed, for later: 1 shaft + 1 housing + 2 brackets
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

## 9. What the client sees

```
  +----------------------------------------------------------------+
  |  Crate plan: PART-003 housing x 4                              |
  |                                                                |
  |  +--------------------------+   Boxes    1 x B40               |
  |  |                          |   Inside   40 x 40 x 12 in       |
  |  |   recommended layout     |   Parts    47.2 kg               |
  |  |   (top view, as in 7)    |   Pieces   2 x d40, 8 x k2       |
  |  |                          |                                  |
  |  +--------------------------+   i  a 5th part would need a     |
  |                                    second box                  |
  |  [ Download pack plan (JSON) ]   [ Print pack sheet ]          |
  +----------------------------------------------------------------+
```

The app tells the client about limits as soon as it knows:

- The part is bigger than our largest box.
- The quantity needs more than one box.
- The dimensions entered don't match the model (wrong units or axis?).
- A box would go over the weight limit.
- No cradle in the catalog fits a round part.
- A part sits badly on the grid and needs a lot of blocks.

## 10. What the packer gets

- **Machine:** the pack plan JSON from §7.
- **Person:** a printed pack sheet made from the same plan: the top view, the pick list and the
  steps. For the example in §7:
  1. Get a `B40` box.
  2. Pull 2 × `d40` and 8 × `k2`.
  3. Drop a `d40` into groove x5. Drop the other into groove y5 so the two interlock.
  4. Set a housing in each corner.
  5. Fit the `k2` blocks on the sides listed.
  6. Lid on. **PACK!**

## 11. Open questions

Sizes stay open on purpose while we research: box sizes, piece sizes, the pitch and the weight
limits. The examples here show the shape of the system, not final numbers.

1. **Crossing notches.** Cut them at every grid line (any board crosses any other, but every board
   is weaker), or make catalog variants with notches only where needed?
2. **How blocks are held:** screwed down, or keyed into a floor grid?
3. **Units.** Wood in inches and parts in mm as supplied? The plan declares its units either way.
4. **Reuse.** Do boxes and pieces come back?
5. **The packing machine.** What does it accept? The JSON in §7 is our side of that contract.
