# What the planner's rules run on

Every value the packing rules in `pipeline/planner/` use: what the customer's order gives, and what is fixed in the code. The fixed values are in
`rules.py`, but for `CARTON` (`checks.py`), `PRIORITIES` and `KEEP` (`ranking.py`), and the stock (`catalog.py`). Each fixed value says where it comes from.
**Settled** values are the joint rules proved in the crate model (`docs/HANDOFF.md` §10). **Proposed** values are from the blueprint sheets, not yet agreed with Hadrian. A **placeholder** is a guess to replace. Lengths are mm and masses kg.

## From the order

| Input | Used for |
|---|---|
| Part length and width | Its footprint on the grid, turned 0° or 90°: the cells it takes each way. |
| Part height | Always up: a part is never laid on another face. It sets the layer height, the slides cut to it, and whether the lid or a bar holds it. |
| Part mass | Required: with any mass missing, check 5 stops the order. It sets how many parts a box takes by weight, which layer goes lowest (the heaviest part type), and where the load's centre falls. |
| Body diameter | Makes the part round (rule 9). It goes in V cradles, at a height set by the diameter, with a hold-down cut to the diameter. |
| Quantity | How many to pack. |
| Most a box may weigh (`maxBoxMass`) | The customer's cap on the parts in one box. The lower of it and the box's own limit applies. |
| Description, material | Shown only. Nothing is packed by them. |

## The box and its grid

| Name | Value | Source | What it does |
|---|---|---|---|
| `P` | 4 in, 101.6 | Settled | The grid pitch: one cell. |
| `T` | ¾ in, 19.05 | Settled | Every board's thickness. |
| `REACH` | ½ in less 0.5 mm | Settled | How far a board end sits into its wall slot. |
| `BOXES` | B16 4 × 4, B24 6 × 6, B40 10 × 10, B64 16 × 8 cells | Proposed | The stock boxes, inside. |
| `H` | 12 in, 304.8 | Proposed | Inside height, the same for every box. |
| Outside | cells × `P` + 2 in; 89 + ¾ in + `H` + ¾ in high | Placeholder | Walls 1 in (½ in cleat, ½ in plywood), 89 mm skids, ¾ in floor and lid. It sets the volume shipped. |
| `D6` | 6 in | Placeholder | Height of a slide along the box: low enough for a bar to cross over it. |
| `DECK` | 1 in | Prototype P3 | A ¾ in sheet with a ¼ in grooved top, between two layers. |
| `BAR` | 1½ in | Placeholder | The hold-down bar, screwed through each wall into its ends. |

## Fitting a part and closing its gaps

| Name | Value | Source | What it does |
|---|---|---|---|
| `cells(size)` | ⌈(size + `T` + `CLEAR`) / `P`⌉ | Proposed (rule 1) | Cells a part takes along one side, with half a board each side. Against an end wall (rule 10) it is half a board. |
| `CLEAR` | 1 | Placeholder | The least room a part needs to go into its bay: half a mm each side, as a board has in its slot. |
| `PLAY` | 3 | Placeholder | A gap this small is left open. A wider one gets wedges and packing. |
| `WEDGE` | 6 in long, ¼ in thin end, ¾ in thick end | Placeholder size; the ¾ to 1 in span is settled | A folding wedge pair spans ¾ to 1 in. Gaps under ¾ in need shims and are flagged. |
| `STEP` | ⅛ in | Settled | Packing behind the pair comes in eighths. |
| `eighths(gap)` | ⌊(gap − ¾ in) / ⅛ in − ½⌋ | Settled | Packing that leaves the pair between ¾ in plus a half step and plus a step and a half, so it can still be driven. |
| Driven length | 6 in + (1 in − pair) × 12 | The pair's geometry | A pair driven to its thickness is 152 to 229 long. It has to fit the bay side. |
| Packing alone | ⌊gap / ⅛ in⌋ eighths | Proposed | Where the pair is longer than its bay side, packing alone closes the gap if what it leaves is `PLAY` or less; else check 9 flags it. A 2-cell bay is 184 to 194 a side. |
| Wedge height | 4 in on the grid, 8 in at a round part | Placeholder | Cut down to a lower part, so a bar or deck lies flat on it. |

## Choosing boxes (rule 3)

| Rule | What it does |
|---|---|
| Box type | The one that ships the least volume, then the fewest boxes. Each box type is also tried as the preferred one, so the other splits are offered too. |
| What's left over | What doesn't fill a box goes in the smallest box it fits, whatever type the full boxes are, and that box counts in the choice. A box packed alone keeps the type being tried. |

## Layers (rule 11)

| Rule | Value | What it does |
|---|---|---|
| Layer height | tallest part + `PLAY` + `DECK` | The slides across the box are cut to the tallest part + `PLAY`, and the deck rests on them. |
| How many layers | Added while the top one stays held | Held means the lid within `PLAY` of its top, or room for a bar under the lid. |
| Parts per layer | top: (columns) × (rows); with a deck on it: (cells − 2 along the box) ÷ part cells × rows | A layer under a deck keeps a cell clear of each end wall, so every column has a slide each side to carry the deck. |
| Order | Heaviest part type lowest | One part type to a layer: a part-filled layer isn't topped up with the next type. |

## Round parts (rule 9)

| Name | Value | Source | What it does |
|---|---|---|---|
| `LANE` | 4 cells | Placeholder | One V cradle lane every 4 cells across the box. |
| V cut | 5 in wide, 2½ in deep | Placeholder | The axis sits `D6` − 2½ in + r√2 above the floor. |
| Cradles per part | max(2, 1 + ⌈length / 800⌉) | Placeholder | A rule of thumb, warned on every plan. |
| Hold-down | Cut for 88 only | Catalog | Any other diameter is warned as not in the catalog. |

## Limits

| Name | Value | Source | What it does |
|---|---|---|---|
| `LIMIT` | 30, 50, 200, 250 kg of parts (B16 to B64) | Placeholder, untested | Parts per box by weight: ⌊limit ÷ part mass⌋. |
| `CARTON` | 25 kg and 600 longest side | Placeholder | An order no heavier and no longer may only need a carton. |

## The stock

`catalog.py` declares every stock item as a constant with its part number, and `docs/catalog.json` lists them
(`uv run python schema.py` rewrites it, and a test fails when it falls behind). Each line of a plan's pick list names
the part number it is pulled as: the smallest stock item of its code, and for packing of its thickness, that it can be
cut from. Slides, wedges and packing are cut lower beside a lower part; the rest are used as they are.

| Stock | Part numbers | Each |
|---|---|---|
| Boxes | `B16`, `B24`, `B40`, `B64` | A stock box with its lid. |
| Slides | `D12-B16` to `D12-B64`, `D6-B16` to `D6-B64`, `D6-4` | A d12 across a box, 12 in high; a d6 along it, 6 in high; the d6-4 from an end wall to 4 cells out (`SHORT`). |
| Cradles, hold-downs, bars | `V6F-B16`, `HV6-88-B16`, `B1.5-B16` and so on | One of each for every box, across it. The hold-down is cut for an 88 mm body. |
| Decks | `DECK-B16` to `DECK-B64` | One for every box. |
| Wedges | `W4`, `W8` | 4 in and 8 in high, laid in pairs. |
| Packing | `PK-0.125` to `PK-4.000` | A strip in each ⅛ in up to 4 in (`PACKING`, a placeholder), 6 in long and 8 in high. |

Not stocked, so its pick-list line has no part number and the plan warns of it: a hold-down for any body but 88 mm,
a short slide of any length but 4 cells, and packing over 4 in.

## Ranking

| Name | Value | Source | What it does |
|---|---|---|---|
| `PRIORITIES` | flags 10, volume 3, boxes 2, walls 2, balance 1, pieces 1 | Placeholder | Each rule rates a plan 1 to 5 by fixed steps, times its weight; out of 95. |
| Volume, boxes | Against the leanest plan no check flags | Proposed | So the score compares plans of one order. |
| Tie | Less volume first | Proposed | |
| `KEEP` | 5 | Placeholder | Plans offered per order. |

The page's packaging weights (`crate-designer/src/crate/materials.ts`) aren't planner inputs: the planner weighs the parts only.
