"""Clean the orders or calculate the unit economics: prove the result, then write it.

    python -m nightowl.pipeline clean
    python -m nightowl.pipeline economics

Outputs are replaced only if every check passes. If the replacement itself
fails, the previous files are put back. Run one copy at a time.
"""

import dataclasses
import hashlib
import json
import logging
import os
import shutil
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from nightowl.clean import (
    CleaningError,
    CleanResult,
    clean_orders,
    read_orders,
    read_stores,
    to_paise,
    verify_raw_files,
)
from nightowl.config import (
    DATA_DIR,
    LAUNCH_NIGHTS,
    OUTPUT_DIR,
    RAW_DIR,
    RAW_HASHES,
    REAL_DATA_EXPECTED,
    ExpectedCounts,
)
from nightowl.economics_checks import check_no_ids, check_targets, run_economics_checks
from nightowl.eda import explore
from nightowl.model import ModelError, verify_m1_outputs
from nightowl.quality import CheckResult, observe, run_checks
from nightowl.review import review_page, text_without_library
from nightowl.targets import RANGE_TARGETS, TABLE_TARGETS, Target
from nightowl.uncertainty import uncertainty_tables
from nightowl.unit_economics import calculate

log = logging.getLogger("nightowl")

ORDERS_FILE = "processed/orders_clean.parquet"
LEDGER_FILE = "audit/row_ledger.parquet"
AUDIT_FILE = "audit/duplicate_audit.parquet"
SUMMARY_FILE = "audit/dq_summary.json"
CONFLICTS_FILE = "audit/duplicate_conflicts.parquet"
# The summary goes last. It holds the hashes of the other three files, so
# comparing them shows whether all four come from the same run.
OUTPUT_FILES = (ORDERS_FILE, LEDGER_FILE, AUDIT_FILE, SUMMARY_FILE)

# Written by the economics command. The first two hold single orders and
# store-nights, so they stay under data/ and are never committed.
MODEL_FILE = "processed/orders_model.parquet"
STORE_NIGHTS_FILE = "processed/store_nights.parquet"
ECONOMICS_FILE = "unit_economics.json"
EDA_FILE = "eda.json"
REVIEW_FILE = "m2_review.html"

# One line per data problem: rule, problem, fix, the count of raw rows that
# have it, and the count of rows the rule removed (None if it removes none).
ISSUES = (
    ("R3", "Time recorded in UTC", "Converted to IST", "utc_rows", None),
    ("R4", "City spelled another way", "Mapped to four names", "city_rows_changed", None),
    ("R6", "Order recorded twice", "Kept one copy", "duplicates", "duplicates"),
    ("R7", "Test order", "Removed", "raw_test_rows", "test_rows"),
    ("R8", "Refund on its own row", "Attached to its order", "raw_refund_rows", "refunds_attached"),
    ("R9", "Cancelled order", "Excluded", "raw_cancelled_rows", "cancelled_rows"),
    ("R10", "Outside the 16 weeks", "Excluded", "outside_window_rows", "outside_window_rows"),
)


class ChecksFailedError(Exception):
    """At least one check failed, so nothing was written."""


def run_cleaning(
    raw_dir: Path,
    data_dir: Path,
    raw_hashes: dict[str, str],
    expected: ExpectedCounts | None,
) -> dict[str, Any]:
    """Clean, check and write. Returns the summary."""
    verify_raw_files(raw_dir, raw_hashes)
    conflicts = data_dir / CONFLICTS_FILE
    try:
        result = clean_orders(read_orders(raw_dir), read_stores(raw_dir))
    except CleaningError as error:
        if error.rule == "R6" and error.rows is not None:
            conflicts.parent.mkdir(parents=True, exist_ok=True)
            error.rows.to_parquet(conflicts, index=False)
        raise

    observations = observe(result, raw_dir)
    checks = run_checks(result, raw_dir, expected)
    _stop_if_any_failed(checks)

    summary = _summary(result, checks, observations, raw_hashes)
    staging = data_dir / ".staging"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        summary = _stage(staging, result, summary)
        verify_raw_files(raw_dir, raw_hashes)
        _publish(staging, {name: data_dir / name for name in OUTPUT_FILES})
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    _delete(conflicts)
    return summary


def _stop_if_any_failed(checks: list[CheckResult]) -> None:
    failures = [c for c in checks if not c.passed]
    if failures:
        lines = [f"{c.check}: expected {c.expected}, got {c.actual}" for c in failures]
        raise ChecksFailedError("; ".join(lines))


def _summary(
    result: CleanResult,
    checks: list[CheckResult],
    observations: dict[str, Any],
    raw_hashes: dict[str, str],
) -> dict[str, Any]:
    """Counts and totals only: no order or customer IDs."""
    return {
        "status": "passed",
        "rule_counts": result.rule_counts,
        "issues": _issues({**result.rule_counts, **observations}),
        "totals_paise": {
            column: int(to_paise(result.orders[column]).sum())
            for column in ("gmv", "discount", "delivery_fee", "refund_amount")
        },
        "observations": observations,
        "checks": [
            {"check": c.check, "expected": c.expected, "actual": c.actual, "passed": c.passed}
            for c in checks
        ],
        "raw_sha256": raw_hashes,
    }


def _issues(counts: dict[str, Any]) -> list[dict[str, Any]]:
    """The data quality table: what was wrong, the fix, and the rows left after it.

    Rows affected can exceed rows removed. An earlier rule may already have
    removed some, such as the second copies of test orders.
    """
    left = counts["raw_rows"]
    table = []
    for rule, issue, fix, affected, removed in ISSUES:
        rows_removed = counts[removed] if removed else 0
        left -= rows_removed
        table.append(
            {
                "rule": rule,
                "issue": issue,
                "fix": fix,
                "raw_rows_affected": counts[affected],
                "rows_removed": rows_removed,
                "rows_left": left,
            }
        )
    return table


def _stage(staging: Path, result: CleanResult, summary: dict[str, Any]) -> dict[str, Any]:
    """Write everything to a staging folder on the same drive as the outputs."""
    tables = {
        ORDERS_FILE: result.orders,
        LEDGER_FILE: result.ledger,
        AUDIT_FILE: result.duplicate_audit,
    }
    complete = {**summary, "output_sha256": _stage_tables(staging, tables)}
    (staging / SUMMARY_FILE).write_text(json.dumps(complete, indent=2) + "\n", encoding="utf-8")
    return complete


def _stage_tables(staging: Path, tables: dict[str, pd.DataFrame]) -> dict[str, str]:
    """Write each table and return the hash of each file."""
    digests = {}
    for name, table in tables.items():
        path = staging / name
        path.parent.mkdir(parents=True, exist_ok=True)
        table.to_parquet(path, index=False)
        digests[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return digests


# --- Unit economics -------------------------------------------------------------


def run_economics(
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
    targets: Iterable[Target],
) -> list[CheckResult]:
    """Calculate, check and write the unit economics. Returns the checks."""
    result = calculate(raw_dir, data_dir, nights)
    checks = run_economics_checks(result, raw_dir, data_dir, nights)
    _stop_if_any_failed(checks)

    tables = {**result.tables, **uncertainty_tables(result.store_nights)}
    checks = [*checks, *check_targets(tables, targets)]
    _stop_if_any_failed(checks)

    exploratory = explore(result.orders, result.store_nights)
    row_level = {MODEL_FILE: result.orders, STORE_NIGHTS_FILE: result.store_nights}
    staging = data_dir / ".staging"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        report = {
            "status": "passed",
            "input_sha256": verify_m1_outputs(raw_dir, data_dir)["output_sha256"][ORDERS_FILE],
            "output_sha256": _stage_tables(staging, row_level),
            "nights": {"first": str(nights[0].date()), "last": str(nights[-1].date())},
            "costs": dataclasses.asdict(result.costs),
            "tables": _records(tables),
        }
        texts = {
            ECONOMICS_FILE: _json(report),
            EDA_FILE: _json({"status": "passed", "tables": _records(exploratory)}),
            REVIEW_FILE: review_page({**tables, **exploratory}),
        }
        id_checks = check_no_ids({name: text_without_library(t) for name, t in texts.items()})
        _stop_if_any_failed(id_checks)
        checks = [*checks, *id_checks]
        texts[ECONOMICS_FILE] = _json(
            {**report, "checks": [dataclasses.asdict(check) for check in checks]}
        )
        for name, text in texts.items():
            (staging / name).write_text(text, encoding="utf-8", newline="\n")
        verify_m1_outputs(raw_dir, data_dir)
        _publish(
            staging,
            {name: data_dir / name for name in row_level}
            | {name: output_dir / name for name in texts},
        )
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return checks


def _records(tables: dict[str, pd.DataFrame]) -> dict[str, list[dict[str, Any]]]:
    """Each table as a list of rows. A missing value becomes null."""
    return {
        name: table.astype("object").where(table.notna(), None).to_dict("records")
        for name, table in tables.items()
    }


def _json(content: dict[str, Any]) -> str:
    # allow_nan=False stops an infinite or missing number from being written as invalid JSON.
    return json.dumps(content, indent=2, allow_nan=False) + "\n"


# --- Replacing files ----------------------------------------------------------------


def _publish(staging: Path, targets: dict[str, Path]) -> None:
    """Replace all outputs, or put the old ones back if any step fails.

    This covers errors and Ctrl+C. After a power cut, run the pipeline again.
    """
    backups: list[tuple[Path, Path]] = []
    written: list[Path] = []
    try:
        for name, target in targets.items():
            target.parent.mkdir(parents=True, exist_ok=True)
            backup = _backup_of(target)
            # Note each move before making it, so an interrupt cannot fall between.
            if target.exists():
                backup.unlink(missing_ok=True)
                backups.append((backup, target))
                os.replace(target, backup)
            written.append(target)
            os.replace(staging / name, target)
    except BaseException:  # includes Ctrl+C
        _restore(written, backups)
        raise
    for target in targets.values():
        _delete(_backup_of(target))


def _restore(written: list[Path], backups: list[tuple[Path, Path]]) -> None:
    """Undo a partly finished replacement. A move that never happened needs no undoing."""
    for target in written:
        _delete(target)
    for backup, target in backups:
        if not backup.exists():
            continue
        try:
            os.replace(backup, target)
        except OSError:
            log.error("could not restore %s: the old version is in %s", target.name, backup.name)


def _backup_of(target: Path) -> Path:
    return target.with_name(target.name + ".bak")


def _delete(path: Path) -> None:
    """Delete a file if it exists. A locked file is a warning, not a failure."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        log.warning("could not delete %s", path.name)


def main(arguments: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    commands = {"clean": _clean_command, "economics": _economics_command}
    if len(arguments) != 1 or arguments[0] not in commands:
        log.error("usage: python -m nightowl.pipeline clean|economics")
        return 2
    return commands[arguments[0]]()


def _clean_command() -> int:
    try:
        summary = run_cleaning(RAW_DIR, DATA_DIR, RAW_HASHES, REAL_DATA_EXPECTED)
    except (CleaningError, ChecksFailedError, OSError, duckdb.Error) as error:
        log.error("cleaning stopped: %s", error)
        return 1
    log.info("all %d checks passed", len(summary["checks"]))
    for name, count in summary["rule_counts"].items():
        log.info("%s: %s", name, f"{count:,}")
    return 0


def _economics_command() -> int:
    targets = [*TABLE_TARGETS, *RANGE_TARGETS]
    try:
        checks = run_economics(RAW_DIR, DATA_DIR, OUTPUT_DIR, LAUNCH_NIGHTS, targets)
    except (
        CleaningError,
        ModelError,
        ChecksFailedError,
        ValueError,
        OSError,
        duckdb.Error,
    ) as error:
        log.error("economics stopped: %s", error)
        return 1
    log.info("all %d checks passed", len(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
