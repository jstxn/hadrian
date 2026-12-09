"""The documents the service takes in and hands back, declared in one place: the order, the plan, and the rows read from files.

    uv run python schema.py    # writes docs/schema/order.schema.json and plan.schema.json from these models,
                               # and docs/catalog.json, the stock whose part numbers a plan's pick list names

Every model refuses a field it doesn't know. A field the planner would ignore (a surface that mustn't touch wood, say)
is sent back as an error, not quietly dropped. The service checks what it hands back against these models too, so a
plan can't leave in a shape this file doesn't declare. A document says what it is in "schema" and which version of
it in "schemaVersion", as the customer package's normalized document (read_package.py) gives its version.
"""
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from pydantic.json_schema import GenerateJsonSchema

from planner.catalog import STOCK

OUT = Path(__file__).resolve().parent.parent / "docs" / "schema"
CATALOG = OUT.parent / "catalog.json"


class Strict(BaseModel):
    # a plan always carries every field, null where it has no value, so its schema says so
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


# ---- the order: what the page (or anyone) sends ----

# strict: a number sent as text, or 2.0 for a count, is refused rather than read as one
Mm = Annotated[float, Field(gt=0, le=100_000, strict=True)]
Kg = Annotated[float, Field(gt=0, le=100_000, strict=True)]
Count = Annotated[int, Field(ge=1, le=100_000, strict=True)]
PartNumber = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class Size(Strict):
    length: Mm
    width: Mm
    height: Mm


class Part(Strict):
    partNumber: PartNumber
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    material: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] = ""  # shown with the part, as its description is; nothing is packed by it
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


class Line(Strict):
    line: Annotated[int, Field(ge=1, strict=True)]
    partNumber: PartNumber
    quantity: Count


class Units(Strict):
    length: Literal["mm"]
    mass: Literal["kg"]


class Shipping(Strict):
    maxBoxMass: Kg | None = None  # the most one box of parts may weigh, for instance to lift it by hand


class Order(Strict):
    """One order: its parts, one line for each part saying how many, and any limit on what a box of parts may weigh."""
    schema_: Literal["order"] = Field(alias="schema")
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
    def each_line_ships_one_part_of_the_list(cls, lines, info):
        numbers = [line.line for line in lines]
        if len(set(numbers)) < len(numbers):
            raise ValueError("two lines have the same line number")
        if "parts" in info.data:
            known = {part.partNumber for part in info.data["parts"]}
            unknown = [f"line {line.line} ({line.partNumber})" for line in lines if line.partNumber not in known]
            if unknown or len({line.partNumber for line in lines}) < len(lines):
                raise ValueError(f"{', '.join(unknown) or 'two lines'} must each name a different part from the parts list")
            unshipped = sorted(known - {line.partNumber for line in lines})
            if unshipped:
                raise ValueError(f"{', '.join(unshipped)} is on the parts list, but no line ships it")
        return lines


class Sample(Strict):
    name: str
    order: Order


# ---- the plan: what the planner hands back (planner/ builds it) ----

# exactly so many numbers: plain JSON Schema that any tool reads, and a tuple in the page's generated types
Vec = Annotated[list[float], Field(min_length=3, max_length=3)]
Pair = Annotated[list[float], Field(min_length=2, max_length=2)]
BoxType = Literal["B16", "B24", "B40", "B64"]
Outcome = Literal["crates", "carton", "ask_customer", "custom_crate", "over_limit"]


class Check(Strict):
    n: int
    name: str
    result: Literal["pass", "flag", "fail", "skipped"]  # flag: go on, but someone should look; fail: the order stops here
    reason: str


class Cuts(Strict):
    edge: Literal["top", "bottom"]
    wide: float
    deep: float
    at: list[float]  # the y of each V's middle


class Piece(Strict):
    """A part, or a piece from the catalog, where it stands in its box. In mm, from the box's inside north-west corner at
    floor level: x runs east, y south, z up. at is its low corner and size its extent along x, y and z."""
    kind: Literal["part", "slide", "deck", "cradle", "holddown", "bar", "wedges", "packing"]
    piece: str        # a catalog id (d12, d6-4, v6f, hv6-88, b1.5, w4, ...) or "packing"; a part's own part number
    label: str
    at: Vec
    size: Vec
    groove: str | None = None                 # slides, cradles, hold-downs and bars: x5 runs across the box, y5 along it
    thicknessIn: float | None = None          # packing: cut to its gap, in eighths of an inch
    turn: Literal[0, 90] | None = None        # parts
    bay: Pair | None = None                   # parts: the bay it stands in, along x and y
    gaps: Pair | None = None                  # parts: what is left beside it along x and y, before wedges and packing
    body: float | None = None                 # round parts: the body diameter
    cuts: Cuts | None = None                  # cradles and hold-downs: their V cuts


class Pick(Strict):
    piece: str
    kind: Literal["slide", "deck", "cradle", "holddown", "bar", "wedges", "packing"]
    partNumber: str | None     # the stock item it is pulled as and cut from (docs/catalog.json); None: not in the catalog, as a warning says
    thicknessIn: float | None  # packing only
    sizeMm: Vec                # one piece as cut, longest side first; a wedge's thick end
    count: int                 # single pieces: a pair of wedges counts two


class Content(Strict):
    partNumber: str
    count: int
    turn: Literal[0, 90]
    side: Literal["W", "E"] | None  # None: the whole box is its grid; W or E: a strip against that end wall
    layer: int                      # 1 on the floor, 2 on the deck over it, and so on


class Box(Strict):
    box: int
    count: int  # how many boxes are packed exactly like this one
    boxType: BoxType
    cells: Annotated[list[int], Field(min_length=2, max_length=2)]
    inside: Vec
    outside: Vec
    limitKg: float
    netKg: float  # parts only, for one of these boxes
    contents: list[Content]
    pieces: list[Piece]
    pickList: list[Pick]
    loose: list[str]   # what check 9 found
    unheld: list[str]  # what check 10 found
    warnings: list[str]


class Points(Strict):
    """What a plan scores on one rule of the priority list (planner.PRIORITIES)."""
    rule: str
    about: str     # what it measures
    scale: str     # the measure that rates 5, 4, 3 and 2, as words
    measure: float
    shown: str     # the measure as words: "1.81× the least"
    rating: Annotated[int, Field(ge=1, le=5)]
    weight: int
    points: int    # rating x weight


class Strategy(Strict):
    rank: int
    name: str
    how: str
    boxes: list[Box]  # none for a carton
    boxCount: int
    netKg: float
    volumeM3: float
    pickList: list[Pick]
    checks: list[Check]
    warnings: list[str]
    score: int | None   # the sum of its points: the highest ranks first; none for a carton
    scoring: list[Points]


class Dropped(Strict):
    name: str
    how: str
    reason: str


class Plan(Strict):
    """The answer to an order: its checks, then the plans found, best first."""
    schema_: Literal["plan"] = Field(alias="schema")
    schemaVersion: Literal["1.1.0"]  # 1.1: layers, so decks among the pieces and a layer on each line of a box's contents
    outcome: Outcome
    summary: str
    checks: list[Check]
    strategies: list[Strategy]
    dropped: list[Dropped]  # crate plans not offered, because a carton may do and these would leave parts loose
    tried: int
    found: int


# ---- what the service hands the page ----

class Measured(Strict):
    length: float
    width: float
    height: float


class Row(Strict):
    """One part read from the customer's files, for the form. What the files don't say is None."""
    partNumber: str
    description: str
    material: str
    size: Measured | None
    mass: float | None
    bodyDiameter: float | None
    from_: dict[str, str] = Field(alias="from")  # where each value was read: {"size": "model", ...}
    notes: list[str]


class Skipped(Strict):
    name: str
    reason: str


class Imported(Strict):
    parts: list[Row]
    skipped: list[Skipped]


Status = Literal["running", "done", "failed"]


class JobBrief(Strict):
    id: str
    name: str | None  # a sample order's title, what it shows; none for a customer's order
    submittedAt: str
    status: Status
    tried: int
    total: int
    error: str | None
    title: str
    summary: str | None
    outcome: Outcome | None  # None until the plan is in
    how: str | None       # the best plan's way of packing, its weight of parts and the checks it flags: none until it is in
    netKg: float | None
    # shortcut: the best plan's crates ride along so the Orders page can draw their pictures; serve small pictures instead if the list grows heavy
    crates: list[Box]
    flagged: list[Check]


class Job(Strict):
    id: str
    name: str | None
    submittedAt: str
    status: Status
    tried: int
    total: int
    error: str | None
    order: Order
    result: Plan | None


class Untitled(GenerateJsonSchema):
    """Titles on models only: a title on every field ("Partnumber") says nothing, and each one would become a type of its own in TypeScript."""

    def field_title_should_be_set(self, schema):
        return False


def documents():
    """The JSON Schema of each document, as docs/schema keeps it. The page's types are generated from these (npm run types)."""
    return {"order.schema.json": Order.model_json_schema(schema_generator=Untitled),
            "plan.schema.json": Plan.model_json_schema(mode="serialization", schema_generator=Untitled)}


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, doc in documents().items():
        (OUT / name).write_text(json.dumps(doc, indent=2) + "\n")
        print(OUT / name)
    CATALOG.write_text(json.dumps(STOCK, indent=2, ensure_ascii=False) + "\n")
    print(CATALOG)
