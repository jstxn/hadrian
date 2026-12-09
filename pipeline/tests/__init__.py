"""The service's tests, run from pipeline/: uv run python -m unittest"""
import json
from pathlib import Path

FIXTURES = Path(__file__).parent.parent / "fixtures"
# the sample orders, by the title that says what each one shows
SAMPLES = {sample["name"]: sample["order"] for sample in json.loads((FIXTURES / "sample-orders.json").read_text())}
