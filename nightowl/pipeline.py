"""Clean the orders, calculate the unit economics, answer the questions, analyse the experiment,
compare the two fees city by city, and group the results for the dashboard.

    python -m nightowl.pipeline clean
    python -m nightowl.pipeline economics
    python -m nightowl.pipeline answers
    python -m nightowl.pipeline experiment
    python -m nightowl.pipeline decision
    python -m nightowl.pipeline dashboard

Run them in this order: each command reads what the one before it wrote.
Outputs are replaced only if every check passes. If the replacement itself fails or is
stopped, the previous files are put back (nightowl/publish.py). Only one command can run at a
time. outputs/manifest.json notes what each result was made from (nightowl/manifest.py).
"""

import dataclasses
import hashlib
import json
import logging
import shutil
import sys
import traceback
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from nightowl.answer_checks import (
    answers_with_queries,
    check_answer_file,
    check_cleaning,
    check_ranges,
    check_reproduced,
    compare,
    reconciliation,
    run_queries,
)
from nightowl.answers import answer_table, calculate_answers, load_inputs, read_questions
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
from nightowl.dashboard_checks import check_saved as check_dashboard_saved
from nightowl.dashboard_checks import check_shape
from nightowl.dashboard_checks import compare_with_sql as compare_dashboard_with_sql
from nightowl.dashboard_checks import sql_tables as dashboard_sql_tables
from nightowl.dashboard_data import build_tables, dashboard_orders, repeat_counts, repeat_rates
from nightowl.disclosure import check_disclosure
from nightowl.economics_checks import check_no_ids, check_targets, run_economics_checks
from nightowl.eda import explore
from nightowl.experiment import DRAWS, SEED, build_users, calculate_experiment, read_customers
from nightowl.experiment_checks import check_totals, compare_tables, compare_users, sql_results
from nightowl.fee_decision import (
    CITY_NOTE,
    CITY_STATEMENTS,
    FEES_NOTE,
    POST_HOC,
    calculate_fee_decision,
    fee_users,
)
from nightowl.fee_decision_checks import (
    check_coverage,
    check_saved,
    compare_with_sql,
    sql_tables,
)
from nightowl.lock import AlreadyRunningError, one_at_a_time
from nightowl.manifest import MANIFEST_FILE, check_origin, origin, with_entries
from nightowl.model import ModelError, verify_m1_outputs
from nightowl.publish import PublishError, delete, publish, recover
from nightowl.quality import CheckResult, observe, run_checks
from nightowl.review import review_page, text_without_library
from nightowl.targets import (
    ANSWER_TARGETS,
    DASHBOARD_TARGETS,
    EXPERIMENT_TARGETS,
    FEE_TARGETS,
    RANGE_TARGETS,
    TABLE_TARGETS,
    Target,
)
from nightowl.uncertainty import uncertainty_tables
from nightowl.unit_economics import calculate, night_orders

log = logging.getLogger("nightowl")

LOCK_FILE = ".pipeline.lock"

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

# Written by the answers command.
ANSWERS_FILE = "answers.csv"
ANSWERS_JSON_FILE = "answers.json"
RECONCILIATION_FILE = "reconciliation.md"
ANSWERS_WITH_QUERIES_FILE = "answers_with_queries.md"
RUN_ECONOMICS = "run: python -m nightowl.pipeline economics"
RUN_ANSWERS = "run: python -m nightowl.pipeline answers"

# Written by the experiment command. Grouped results only: the user table is never saved.
EXPERIMENT_FILE = "experiment.json"
RUN_EXPERIMENT = "run: python -m nightowl.pipeline experiment"
FEE_DECISION_FILE = "fee_decision.json"

# Written by the dashboard command. Grouped totals only, and the only new file the app needs.
DASHBOARD_FILE = "dashboard.json"

# Every file that a command can replace, by the folder it is in.
DATA_FILES = (*OUTPUT_FILES, MODEL_FILE, STORE_NIGHTS_FILE)
RESULT_FILES = (
    ECONOMICS_FILE,
    EDA_FILE,
    REVIEW_FILE,
    ANSWERS_FILE,
    ANSWERS_JSON_FILE,
    RECONCILIATION_FILE,
    ANSWERS_WITH_QUERIES_FILE,
    EXPERIMENT_FILE,
    FEE_DECISION_FILE,
    DASHBOARD_FILE,
    MANIFEST_FILE,
)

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
            delete(conflicts)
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
        publish(staging, {name: data_dir / name for name in OUTPUT_FILES})
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    delete(conflicts)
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
            "nights": _first_and_last(nights),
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
        results = _stage_results(staging, texts, raw_dir, data_dir, output_dir, nights)
        publish(staging, {name: data_dir / name for name in row_level} | results)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return checks


# --- The 12 answers ---------------------------------------------------------------


def run_answers(
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
    targets: Iterable[Target],
) -> list[CheckResult]:
    """Answer the 12 questions in Python and in SQL, compare, and write. Returns the checks."""
    summary, saved, goods_margin = _read_economics(raw_dir, data_dir, output_dir, nights)
    inputs = load_inputs(raw_dir, data_dir, nights)
    ranges = uncertainty_tables(inputs.economics.store_nights)["ranges"]
    results = calculate_answers(inputs)
    from_sql = run_queries(raw_dir, nights)
    agreement, comparisons = compare(results, from_sql)
    cleaning = check_cleaning(raw_dir, data_dir, nights)
    checks = [
        # Reaching this line means that both functions above accepted the files.
        CheckResult("A1 input files are the ones M1 and M2 used", True, "same", "same"),
        cleaning,
        *agreement,
        *check_reproduced(results, summary, saved, goods_margin),
        check_ranges(ranges, saved["ranges"]),
        *check_targets(results, targets, label="A4"),
    ]
    _stop_if_any_failed(checks)

    questions = read_questions(raw_dir)
    table = answer_table(results, questions, ranges)
    csv_text = table.to_csv(index=False, lineterminator="\n")
    unrounded = _records(results).values()
    report = {
        "status": "passed",
        "input_sha256": summary["output_sha256"][ORDERS_FILE],
        "answers": [
            {**row, "results": rows}
            for row, rows in zip(table.to_dict("records"), unrounded, strict=True)
        ],
    }
    texts = {
        ANSWERS_FILE: csv_text,
        ANSWERS_JSON_FILE: _json(report),
        RECONCILIATION_FILE: reconciliation(comparisons, agreement, cleaning),
        ANSWERS_WITH_QUERIES_FILE: answers_with_queries(table),
    }
    final_checks = [
        *check_no_ids(texts, label="A5"),
        *check_answer_file(table, answer_table(from_sql, questions, ranges), csv_text),
    ]
    _stop_if_any_failed(final_checks)
    checks = [*checks, *final_checks]
    # The list of checks joins the JSON last, so the finished text is searched for IDs again.
    complete = _json({**report, "checks": [dataclasses.asdict(check) for check in checks]})
    _stop_if_any_failed(check_no_ids({ANSWERS_JSON_FILE: complete}, label="A5"))
    _write_texts({**texts, ANSWERS_JSON_FILE: complete}, raw_dir, data_dir, output_dir, nights)
    return checks


def _write_texts(
    texts: dict[str, str],
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
) -> None:
    """Replace the named output files, if the raw files and clean orders are still the same."""
    staging = data_dir / ".staging"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        staging.mkdir(parents=True)
        publish(staging, _stage_results(staging, texts, raw_dir, data_dir, output_dir, nights))
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _stage_results(
    staging: Path,
    texts: dict[str, str],
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
) -> dict[str, Path]:
    """Write the results and their entries in the manifest to the staging folder.

    Returns where each belongs. Also checks for the last time that the input has not changed.
    """
    # Excel only reads the rupee sign in a CSV that starts with a byte order mark.
    files = {
        name: text.encode("utf-8-sig" if name == ANSWERS_FILE else "utf-8")
        for name, text in texts.items()
    }
    summary = verify_m1_outputs(raw_dir, data_dir)
    entries = with_entries(output_dir, files, _origin(summary, nights))
    files[MANIFEST_FILE] = entries.encode("utf-8")
    for name, content in files.items():
        (staging / name).write_bytes(content)
    return {name: output_dir / name for name in files}


def _origin(summary: dict[str, Any], nights: pd.DatetimeIndex) -> dict[str, Any]:
    return origin(summary["raw_sha256"], _first_and_last(nights))


def _read_economics(
    raw_dir: Path, data_dir: Path, output_dir: Path, nights: pd.DatetimeIndex
) -> tuple[dict[str, Any], dict[str, pd.DataFrame], float]:
    """A1: the M1 summary, and the M2 tables if they were made from the same orders and nights."""
    summary = verify_m1_outputs(raw_dir, data_dir)
    economics = _read_report(output_dir / ECONOMICS_FILE)
    exploratory = _read_report(output_dir / EDA_FILE)
    same_orders = economics.get("input_sha256") == summary["output_sha256"][ORDERS_FILE]
    if not same_orders or economics.get("nights") != _first_and_last(nights):
        raise ModelError(f"{ECONOMICS_FILE} was made from other orders or nights; {RUN_ECONOMICS}")

    names = ["period", "all_orders_by_city", "night_total", "night_by_city", "ranges"]
    try:
        rows = {name: economics["tables"][name] for name in names}
        rows["night_customers"] = exploratory["tables"]["night_customers"]
        goods_margin = economics["costs"]["goods_margin"]
    except KeyError as error:
        raise ModelError(f"the M2 output has no {error}; {RUN_ECONOMICS}") from error
    if not all(rows.values()):
        raise ModelError(f"the M2 output has an empty table; {RUN_ECONOMICS}")
    made_from = _origin(summary, nights)
    check_origin(output_dir, (ECONOMICS_FILE, EDA_FILE), made_from, RUN_ECONOMICS)
    return summary, {name: pd.DataFrame(table) for name, table in rows.items()}, goods_margin


def _read_report(path: Path, advice: str = RUN_ECONOMICS) -> dict[str, Any]:
    if not path.is_file():
        raise ModelError(f"{path.name} is missing; {advice}")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("status") != "passed":
        raise ModelError(f"{path.name} is not from a run that passed; {advice}")
    return report


def _first_and_last(nights: pd.DatetimeIndex) -> dict[str, str]:
    return {"first": str(nights[0].date()), "last": str(nights[-1].date())}


# --- The experiment -----------------------------------------------------------------


def run_experiment(
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
    targets: Iterable[Target],
) -> list[CheckResult]:
    """Analyse the free delivery experiment, check it and write it. Returns the checks."""
    summary, saved, question_12 = _read_earlier_results(raw_dir, data_dir, output_dir, nights)
    customers = read_customers(raw_dir)
    inputs = load_inputs(raw_dir, data_dir, nights)
    users = build_users(inputs, customers)
    store_cost = float(saved["night_total"]["store_cost"].iloc[0])
    night = night_orders(inputs.economics.orders)
    tables = calculate_experiment(users, night, store_cost, draws=DRAWS, seed=SEED)
    from_sql = sql_results(raw_dir, nights)
    checks = [
        # Reaching this line means that the functions above accepted the files.
        CheckResult("E1 input files are the ones M1, M2 and M3 used", True, "same", "same"),
        CheckResult("E2 every customer was assigned as planned", True, "yes", "yes"),
        *check_totals(users, tables, saved, question_12),
        *compare_users(users, from_sql["users"]),
        *compare_tables(tables, from_sql),
        *check_targets(tables, targets, label="E7"),
    ]
    _stop_if_any_failed(checks)

    report = {
        "status": "passed",
        "input_sha256": summary["output_sha256"][ORDERS_FILE],
        "nights": _first_and_last(nights),
        "draws": DRAWS,
        "seed": SEED,
        "tables": _records(tables),
    }
    id_checks = check_no_ids({EXPERIMENT_FILE: _json(report)}, label="E6")
    _stop_if_any_failed(id_checks)
    checks = [*checks, *id_checks]
    # The list of checks joins last, so the finished text is searched for IDs again.
    complete = _json({**report, "checks": [dataclasses.asdict(check) for check in checks]})
    _stop_if_any_failed(check_no_ids({EXPERIMENT_FILE: complete}, label="E6"))
    _write_texts({EXPERIMENT_FILE: complete}, raw_dir, data_dir, output_dir, nights)
    return checks


def _read_earlier_results(
    raw_dir: Path, data_dir: Path, output_dir: Path, nights: pd.DatetimeIndex
) -> tuple[dict[str, Any], dict[str, pd.DataFrame], pd.DataFrame]:
    """E1: the M1 summary, the M2 tables that E3 needs, and the answer to question 12."""
    summary, saved, _ = _read_economics(raw_dir, data_dir, output_dir, nights)
    economics = _read_report(output_dir / ECONOMICS_FILE)["tables"]
    for name in ("cancellations", "night_by_week"):
        if not economics.get(name):
            raise ModelError(f"the M2 output has no {name}; {RUN_ECONOMICS}")
        saved = {**saved, name: pd.DataFrame(economics[name])}

    answers = _read_report(output_dir / ANSWERS_JSON_FILE, RUN_ANSWERS)
    if answers.get("input_sha256") != summary["output_sha256"][ORDERS_FILE]:
        raise ModelError(f"{ANSWERS_JSON_FILE} was made from other orders; {RUN_ANSWERS}")
    results = {row.get("question_number"): row.get("results") for row in answers.get("answers", [])}
    if not results.get(12):
        raise ModelError(f"{ANSWERS_JSON_FILE} has no answer to question 12; {RUN_ANSWERS}")
    check_origin(output_dir, (ANSWERS_JSON_FILE,), _origin(summary, nights), RUN_ANSWERS)
    return summary, saved, pd.DataFrame(results[12])


# --- The fee decision ----------------------------------------------------------------


def run_fee_decision(
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
    targets: Iterable[Target],
) -> list[CheckResult]:
    """Each city at one fee, and the experiment over time. Returns the checks."""
    # Also stops if M3 is missing or used other orders: all results must rest on the same data.
    summary, economics, _ = _read_earlier_results(raw_dir, data_dir, output_dir, nights)
    experiment = _read_experiment(output_dir, summary, nights)
    inputs = load_inputs(raw_dir, data_dir, nights)
    users = fee_users(inputs, read_customers(raw_dir))
    tables = calculate_fee_decision(users, inputs.economics)
    checks = [
        # Reaching this line means that the functions above accepted the files.
        CheckResult("F1 input files are the ones M1, M2, M3 and M4 used", True, "same", "same"),
        *check_saved(tables, economics, experiment),
        *check_coverage(tables),
        *compare_with_sql(tables, sql_tables(raw_dir, nights)),
        *check_targets(tables, targets, label="F7"),
    ]
    _stop_if_any_failed(checks)

    report = {
        "status": "passed",
        "input_sha256": summary["output_sha256"][ORDERS_FILE],
        "nights": _first_and_last(nights),
        "city_statements": CITY_STATEMENTS,
        "city_note": CITY_NOTE,
        "over_time_note": POST_HOC,
        "fees_note": FEES_NOTE,
        "tables": _records(tables),
        "checks": [dataclasses.asdict(check) for check in checks],
    }
    # The text searched for IDs is complete, except for the result of this search.
    id_checks = check_no_ids({FEE_DECISION_FILE: _json(report)}, label="F6")
    _stop_if_any_failed(id_checks)
    listed = [*report["checks"], *(dataclasses.asdict(check) for check in id_checks)]
    text = _json({**report, "checks": listed})
    _write_texts({FEE_DECISION_FILE: text}, raw_dir, data_dir, output_dir, nights)
    return [*checks, *id_checks]


def _read_experiment(
    output_dir: Path, summary: dict[str, Any], nights: pd.DatetimeIndex
) -> dict[str, pd.DataFrame]:
    """The M4 tables, if they were made from the same orders and nights."""
    saved = _read_report(output_dir / EXPERIMENT_FILE, RUN_EXPERIMENT)
    same_nights = saved.get("nights") == _first_and_last(nights)
    same_orders = saved.get("input_sha256") == summary["output_sha256"][ORDERS_FILE]
    if not same_orders or not same_nights:
        raise ModelError(f"{EXPERIMENT_FILE} was made from other orders; {RUN_EXPERIMENT}")
    tables = saved.get("tables", {})
    for name in ("groups", "effects", "weekly", "novelty", "projection"):
        if not tables.get(name):
            raise ModelError(f"the M4 output has no {name}; {RUN_EXPERIMENT}")
    check_origin(output_dir, (EXPERIMENT_FILE,), _origin(summary, nights), RUN_EXPERIMENT)
    return {name: pd.DataFrame(rows) for name, rows in tables.items()}


# --- The dashboard ------------------------------------------------------------------


def run_dashboard(
    raw_dir: Path,
    data_dir: Path,
    output_dir: Path,
    nights: pd.DatetimeIndex,
    targets: Iterable[Target],
) -> list[CheckResult]:
    """Group the approved orders for the filters, check them and write them."""
    summary, _, _ = _read_earlier_results(raw_dir, data_dir, output_dir, nights)
    experiment = _read_experiment(output_dir, summary, nights)
    economics = _read_report(output_dir / ECONOMICS_FILE)["tables"]
    answers = _read_report(output_dir / ANSWERS_JSON_FILE, RUN_ANSWERS)["answers"]
    inputs = load_inputs(raw_dir, data_dir, nights)
    orders = dashboard_orders(inputs.economics.orders, inputs.groups)
    counts = repeat_counts(orders)
    tables = {
        **build_tables(orders, inputs.economics.store_nights),
        "repeat_rates": repeat_rates(counts),
        # Only counts of rows. The app cannot read them from data/, which Git ignores.
        "cleaning": pd.DataFrame(summary["issues"]),
    }
    checks = [
        # Reaching this line means that the functions above accepted the files.
        CheckResult("D1 input files are the ones M1 to M4 used", True, "same", "same"),
        *check_dashboard_saved(
            tables,
            economics,
            experiment,
            {row["question_number"]: row["results"] for row in answers},
        ),
        *compare_dashboard_with_sql(tables, counts, dashboard_sql_tables(raw_dir, nights)),
        *check_shape(tables),
        *check_disclosure(orders, counts, tables["repeat_rates"]),
        *check_targets(tables, targets, label="D6"),
    ]
    _stop_if_any_failed(checks)

    report = {
        "status": "passed",
        "input_sha256": summary["output_sha256"][ORDERS_FILE],
        "nights": _first_and_last(nights),
        "tables": {name: _columns_and_rows(table) for name, table in tables.items()},
        "checks": [dataclasses.asdict(check) for check in checks],
    }
    # The text searched for IDs is complete, except for the result of this search.
    id_checks = check_no_ids({DASHBOARD_FILE: _short_json(report)}, label="D5")
    _stop_if_any_failed(id_checks)
    listed = [*report["checks"], *(dataclasses.asdict(check) for check in id_checks)]
    text = _short_json({**report, "checks": listed})
    _write_texts({DASHBOARD_FILE: text}, raw_dir, data_dir, output_dir, nights)
    return [*checks, *id_checks]


def _columns_and_rows(table: pd.DataFrame) -> dict[str, list[Any]]:
    """The column names once, then the values of each row. A missing value becomes null."""
    values = table.astype("object").where(table.notna(), None)
    return {"columns": list(table), "data": values.to_numpy().tolist()}


def _short_json(content: dict[str, Any]) -> str:
    """Without spaces and line breaks: the app reads this file when it starts."""
    return json.dumps(content, separators=(",", ":"), allow_nan=False) + "\n"


# --- Reports ------------------------------------------------------------------------


def _records(tables: dict[str, pd.DataFrame]) -> dict[str, list[dict[str, Any]]]:
    """Each table as a list of rows. A missing value becomes null."""
    return {
        name: table.astype("object").where(table.notna(), None).to_dict("records")
        for name, table in tables.items()
    }


def _json(content: dict[str, Any]) -> str:
    # allow_nan=False stops an infinite or missing number from being written as invalid JSON.
    return json.dumps(content, indent=2, allow_nan=False) + "\n"


# --- The command line ----------------------------------------------------------------


def main(arguments: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    commands = {
        "clean": _clean_command,
        "economics": _economics_command,
        "answers": _answers_command,
        "experiment": _experiment_command,
        "decision": _decision_command,
        "dashboard": _dashboard_command,
    }
    if len(arguments) != 1 or arguments[0] not in commands:
        log.error("usage: python -m nightowl.pipeline %s", "|".join(commands))
        return 2
    try:
        # Held from the first file read to the last one replaced.
        with one_at_a_time(DATA_DIR / LOCK_FILE):
            recover(DATA_DIR, _places(DATA_DIR, OUTPUT_DIR))
            return commands[arguments[0]]()
    except KeyboardInterrupt:
        log.error("%s stopped by Ctrl+C", arguments[0])
        return 130  # what a shell expects after Ctrl+C
    except Exception as error:  # noqa: BLE001
        # Every error, because Python would print an unknown one in full, with a row in it.
        log.error("%s stopped: %s", arguments[0], _without_rows(error))
        return 1


def _places(data_dir: Path, output_dir: Path) -> dict[str, Path]:
    return {
        **{name: data_dir / name for name in DATA_FILES},
        **{name: output_dir / name for name in RESULT_FILES},
    }


def _clean_command() -> int:
    summary = run_cleaning(RAW_DIR, DATA_DIR, RAW_HASHES, REAL_DATA_EXPECTED)
    log.info("all %d checks passed", len(summary["checks"]))
    for name, count in summary["rule_counts"].items():
        log.info("%s: %s", name, f"{count:,}")
    return 0


def _economics_command() -> int:
    return _calculate(run_economics, [*TABLE_TARGETS, *RANGE_TARGETS])


def _answers_command() -> int:
    return _calculate(run_answers, ANSWER_TARGETS)


def _experiment_command() -> int:
    return _calculate(run_experiment, EXPERIMENT_TARGETS)


def _decision_command() -> int:
    return _calculate(run_fee_decision, FEE_TARGETS)


def _dashboard_command() -> int:
    return _calculate(run_dashboard, DASHBOARD_TARGETS)


def _calculate(run: Callable[..., list[CheckResult]], targets: Iterable[Target]) -> int:
    """Run one calculation on the real data."""
    checks = run(RAW_DIR, DATA_DIR, OUTPUT_DIR, LAUNCH_NIGHTS, targets)
    log.info("all %d checks passed", len(checks))
    return 0


# Only their messages are written by us. They hold counts, columns and row numbers.
OUR_ERRORS = (CleaningError, ModelError, ChecksFailedError, PublishError, AlreadyRunningError)


def _without_rows(error: Exception) -> str:
    """The message, if it is one of ours. A library may quote the customer's row it failed on."""
    if isinstance(error, OUR_ERRORS) and check_no_ids({"message": str(error)})[0].passed:
        return str(error)
    if isinstance(error, OSError) and error.strerror and isinstance(error.filename, str):
        return f"{error.strerror}: {Path(error.filename).name}"
    place = traceback.extract_tb(error.__traceback__)[-1]
    return (
        f"{type(error).__name__} in {Path(place.filename).name}, line {place.lineno}. "
        "Its message is left out: it may quote customer data"
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
