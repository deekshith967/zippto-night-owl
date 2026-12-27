"""The saved results of bonuses 1 and 2, in bonus/. They are not part of the approved results.

Calculate and write:  python -m nightowl.bonus
It needs the supplied files in data/raw and the results of `python -m nightowl.pipeline clean`.
"""

import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from nightowl.config import DATA_DIR, LAUNCH_NIGHTS, OUTPUT_DIR, PROJECT_ROOT, RAW_DIR
from nightowl.manifest import content_hash

BONUS_DIR = PROJECT_ROOT / "bonus"
# Of the files as they were calculated and reviewed. A changed file is not shown.
# After a new calculation a person compares the results, and then writes the new values here.
SAVED = {
    "habit.json": "0619100b495e6af5c1efd58728e27c75597a35cec3868c58f3e219497da8c5c8",
    "forecast.json": "2901d808bc8f0058d8b990d4a7fc3aa9887ba3af1637cbcfc91c16416a144cec",
}
DECIMALS = 6

Tables = dict[str, pd.DataFrame]


def load(folder: Path) -> dict[str, Tables]:
    """Both results, if the files are the reviewed ones. Else an error, and no page."""
    found = {}
    for name, expected in SAVED.items():
        content = (folder / name).read_bytes()
        if content_hash(content) != expected:
            raise ValueError(f"{name} is not the reviewed one")
        tables = json.loads(content)["tables"]
        found[name.removesuffix(".json")] = {n: pd.DataFrame(rows) for n, rows in tables.items()}
    return found


def calculate() -> dict[str, Tables]:
    # Here and in write, not above: the pages load this file, and the host has no scipy or duckdb.
    from nightowl import forecast, habit
    from nightowl.answers import load_inputs
    from nightowl.experiment import build_users, read_customers

    inputs = load_inputs(RAW_DIR, DATA_DIR, LAUNCH_NIGHTS)
    customers = read_customers(RAW_DIR)
    orders = inputs.economics.orders
    return {
        "habit": habit.calculate(build_users(inputs, customers), orders),
        "forecast": forecast.calculate(
            forecast.nightly(orders, customers, LAUNCH_NIGHTS),
            customers["experiment_group"].value_counts(),
        ),
    }


def write(found: dict[str, Tables], folder: Path, input_sha256: str) -> dict[str, str]:
    """Write both files and return their fingerprints. Stops before writing if an ID is in one."""
    from nightowl.economics_checks import check_no_ids

    texts = {f"{name}.json": _text(tables, input_sha256) for name, tables in found.items()}
    if not all(check.passed for check in check_no_ids(texts)):
        raise ValueError("a result holds an ID, so nothing was written")
    folder.mkdir(exist_ok=True)
    for name, text in texts.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    return {name: content_hash(text.encode()) for name, text in texts.items()}


def _text(tables: Tables, input_sha256: str) -> str:
    report: dict[str, Any] = {
        "input_sha256": input_sha256,
        "tables": {
            name: json.loads(table.round(DECIMALS).to_json(orient="records"))
            for name, table in tables.items()
        },
    }
    return json.dumps(report, ensure_ascii=False, indent=1, allow_nan=False) + "\n"


def main() -> int:
    source = json.loads((OUTPUT_DIR / "dashboard.json").read_bytes())["input_sha256"]
    for name, found in write(calculate(), BONUS_DIR, source).items():
        print(f"  {'as reviewed' if SAVED[name] == found else 'NEW'}  {found}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
