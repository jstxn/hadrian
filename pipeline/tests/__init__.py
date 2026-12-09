"""The service's tests, run from pipeline/: uv run python -m unittest"""
import json
from pathlib import Path

FIXTURES = Path(__file__).parent.parent / "fixtures"
# the orders the tests plan, by the title that says what each one shows: the five the service lists, then orders.json's
SAMPLES = {sample["name"]: sample["order"] for path in (FIXTURES / "sample-orders.json", Path(__file__).parent / "orders.json")
           for sample in json.loads(path.read_text())}
