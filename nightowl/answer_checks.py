"""Checks A2, A3 and A6 from Part 3 of the M3 plan, and the reconciliation report.

The SQL queries share no code with Python. A result is only written if both
agree on every number, and if the figures M1 and M2 saved come out again.
"""

import io
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from nightowl.answers import QUESTIONS
from nightowl.config import PROJECT_ROOT, SQL_DIR
from nightowl.economics_checks import cell_differences, check_targets
from nightowl.model import ORDERS_FILE
from nightowl.quality import CheckResult
from nightowl.targets import EXACT, Target

TOLERANCE = 1e-6
Value = str | float | int  # a missing value is a float


@dataclass(frozen=True)
class Comparison:
    """One number or name from Python beside the same one from SQL."""

    question: str
    row: str
    column: str
    python: Value
    sql: Value
    agrees: bool


@contextmanager
def open_database(raw_dir: Path, nights: pd.DatetimeIndex) -> Iterator[duckdb.DuckDBPyConnection]:
    """DuckDB with the tables of tables.sql, made from the raw files alone.

    Closed at the end, even after an error.
    """
    # An empty temp_directory stops DuckDB writing order rows to disk.
    with duckdb.connect(config={"temp_directory": ""}) as con:
        con.execute("SET TimeZone = 'UTC'")
        for name, value in {
            "raw_dir": raw_dir.as_posix(),
            "first_night": str(nights[0].date()),
            "last_night": str(nights[-1].date()),
        }.items():
            con.execute(f"SET VARIABLE {name} = ?", [value])
        con.execute((SQL_DIR / "tables.sql").read_text(encoding="utf-8"))
        yield con


def run_queries(raw_dir: Path, nights: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """The result of each query, q01.sql to q12.sql."""
    with open_database(raw_dir, nights) as con:
        return {
            name: con.execute((SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")).df()
            for name in QUESTIONS
        }


# --- A2: Python against SQL -----------------------------------------------------------


def check_cleaning(raw_dir: Path, data_dir: Path, nights: pd.DatetimeIndex) -> CheckResult:
    """The orders SQL cleaned are the ones Python cleaned, in every column the queries read."""
    with open_database(raw_dir, nights) as con:
        names = ", ".join(row[0] for row in con.execute("DESCRIBE clean_orders").fetchall())
        # Python's values are not rounded here, because that could hide a difference.
        python = f"SELECT {names} FROM read_parquet($file)"
        different = con.execute(
            f"""SELECT count(*) FROM (
                (FROM clean_orders EXCEPT ALL {python})
                UNION ALL ({python} EXCEPT ALL FROM clean_orders)
            )""",
            {"file": (data_dir / ORDERS_FILE).as_posix()},
        ).fetchone()[0]
    return CheckResult(
        "A2 orders cleaned in SQL and in Python",
        different == 0,
        "0 rows differ",
        f"{different:,} rows differ",
    )


def compare(
    python: dict[str, pd.DataFrame], sql: dict[str, pd.DataFrame]
) -> tuple[list[CheckResult], list[Comparison]]:
    """One check for each question, and every pair of values behind it."""
    checks, comparisons = [], []
    for name in QUESTIONS:
        problem = _shape_problem(python.get(name), sql.get(name))
        cells = [] if problem else _compare_cells(name, python[name], sql[name])
        different = [cell for cell in cells if not cell.agrees]
        if different:
            first = different[0]
            place = f"{first.row} {first.column}".strip()
            problem = f"{len(different)} differ, first: {place} {first.python} and {first.sql}"
        checks.append(
            CheckResult(f"A2 {name} Python and SQL agree", not problem, "same", problem or "same")
        )
        comparisons += cells
    return checks, comparisons


def _shape_problem(mine: pd.DataFrame | None, theirs: pd.DataFrame | None) -> str:
    if mine is None or theirs is None:
        return "a result is missing"
    if list(mine) != list(theirs):
        return f"columns {list(mine)} and {list(theirs)}"
    if len(mine) != len(theirs):
        return f"{len(mine)} and {len(theirs)} rows"
    return ""


def _compare_cells(name: str, mine: pd.DataFrame, theirs: pd.DataFrame) -> list[Comparison]:
    """By position, because the order of the rows is part of the answer."""
    label = next((column for column in ("city", "period") if column in mine), None)
    labels = mine[label].astype("str").tolist() if label else [""] * len(mine)
    comparisons = []
    for column in mine:
        # Counts must be equal. Only a calculated amount or ratio has a tolerance.
        is_count = any(pd.api.types.is_integer_dtype(table[column]) for table in (mine, theirs))
        tolerance = EXACT if is_count else TOLERANCE
        for row, value, other in zip(labels, mine[column], theirs[column], strict=True):
            agrees = _same(value, other, tolerance)
            comparisons.append(Comparison(name, row, column, value, other, agrees))
    return comparisons


def _same(value: Value, other: Value, tolerance: float) -> bool:
    if pd.isna(value) or pd.isna(other):
        return bool(pd.isna(value) and pd.isna(other))
    if isinstance(value, str) or isinstance(other, str):
        return value == other
    return bool(abs(value - other) <= tolerance)


# --- A3: what M1 and M2 saved -----------------------------------------------------------


def saved_targets(
    summary: dict[str, Any], tables: dict[str, pd.DataFrame], goods_margin: float
) -> list[Target]:
    """Every answer that M1 or M2 has already saved, from their output files.

    In these targets, `table` is the question.
    """
    counts, observed = summary["rule_counts"], summary["observations"]
    second_test_copies = observed["raw_test_rows"] - counts["test_rows"]
    period = tables["period"].set_index("period")
    night_total = tables["night_total"].iloc[0]
    return [
        Target("q01", {}, "delivered_orders", counts["clean_orders"], EXACT),
        *_city_targets("q02", tables["all_orders_by_city"], "net_gmv"),
        Target("q03", {}, "night_orders", period.loc["night", "orders"], EXACT),
        Target("q03", {}, "all_orders", period["orders"].sum(), EXACT),
        *_period_targets("q04", "average_order_value", period["gmv_per_order"]),
        *_period_targets("q05", "on_time_pct", period["on_time_pct"]),
        *_margin_targets(night_total, period.loc["day"], goods_margin),
        *_city_targets("q07", tables["night_by_city"], "margin_per_order"),
        Target("q08", {}, "night_customers", tables["night_customers"]["customers"].iloc[0], EXACT),
        *_period_targets("q09", "refund_rate_pct", period["refund_rate_pct"]),
        Target("q10", {}, "duplicate_rows", counts["duplicates"], EXACT),
        Target(
            "q10", {}, "if_tests_removed_first", counts["duplicates"] - second_test_copies, EXACT
        ),
        Target("q11", {}, "utc_rows", counts["utc_rows"], EXACT),
        Target("q12", {}, "both_groups_night_orders", night_total["orders"], EXACT),
    ]


def _city_targets(question: str, table: pd.DataFrame, column: str) -> list[Target]:
    return [
        Target(question, {"city": city}, column, value, TOLERANCE)
        for city, value in zip(table["city"], table[column], strict=True)
    ]


def _period_targets(question: str, column: str, saved: pd.Series) -> list[Target]:
    return [
        Target(question, {"period": period}, column, value, TOLERANCE)
        for period, value in saved.items()
    ]


def _margin_targets(night: pd.Series, day: pd.Series, goods_margin: float) -> list[Target]:
    """M2 saved the night figures as they are. The day refund views follow from its totals."""
    direct, refunds, orders = day["direct_contribution"], day["refund_amount"], day["orders"]
    figures = {
        "margin_per_order": (night["margin_per_order"], direct / orders),
        "after_22pct_refunds_per_order": (
            night["margin_after_22pct_refunds_per_order"],
            (direct - goods_margin * refunds) / orders,
        ),
        "after_100pct_refunds_per_order": (
            night["margin_after_100pct_refunds_per_order"],
            (direct - refunds) / orders,
        ),
    }
    return [
        Target("q06", {"period": period}, column, value, TOLERANCE)
        for column, values in figures.items()
        for period, value in zip(("night", "day"), values, strict=True)
    ]


def check_reproduced(
    python: dict[str, pd.DataFrame],
    summary: dict[str, Any],
    tables: dict[str, pd.DataFrame],
    goods_margin: float,
) -> list[CheckResult]:
    """A3: the figures M1 and M2 saved come out again.

    M2 saved only the total of night orders, so the two groups of question 12 are added up.
    """
    groups = python["q12"]
    both_groups = groups["free_night_orders"] + groups["control_night_orders"]
    results = {**python, "q12": groups.assign(both_groups_night_orders=both_groups)}
    return check_targets(results, saved_targets(summary, tables, goods_margin), label="A3")


def check_ranges(calculated: pd.DataFrame, saved: pd.DataFrame) -> CheckResult:
    """A3: the ranges quoted for question 7 are the ones in the M2 report."""
    found = cell_differences(calculated, saved, ["measure", "resampled_by"])
    return CheckResult("A3 ranges saved by M2", not found, "same", ", ".join(found) or "same")


# --- A6: the finished answer table --------------------------------------------------------


def check_answer_file(
    python_table: pd.DataFrame, sql_table: pd.DataFrame, csv_text: str
) -> list[CheckResult]:
    """The table says the same whichever engine calculated it, and survives being saved."""
    read_back = pd.read_csv(io.StringIO(csv_text), dtype=str, keep_default_na=False)
    formulas = sum(
        read_back[column].str.startswith(("=", "+", "-", "@")).sum() for column in read_back
    )
    missing = [name for name in python_table["query_file"] if not (PROJECT_ROOT / name).is_file()]
    return [
        CheckResult(
            "A6 answers in the table",
            len(python_table) == len(QUESTIONS),
            str(len(QUESTIONS)),
            str(len(python_table)),
        ),
        _same_text("A6 answer table built from SQL", python_table, sql_table),
        _same_text("A6 answer file read back", python_table, read_back),
        CheckResult(
            "A6 cells a spreadsheet would read as a formula", not formulas, "0", str(formulas)
        ),
        CheckResult(
            "A6 query files that do not exist", not missing, "none", ", ".join(missing) or "none"
        ),
    ]


def _same_text(check: str, expected: pd.DataFrame, found: pd.DataFrame) -> CheckResult:
    def rows(table: pd.DataFrame) -> list[list[str]]:
        return [list(table), *table.astype("str").to_numpy().tolist()]

    mine, theirs = rows(expected), rows(found)
    different = [
        str(line) for line, pair in enumerate(zip(mine, theirs, strict=False)) if pair[0] != pair[1]
    ]
    if len(mine) != len(theirs):
        different.append("number of rows")
    return CheckResult(
        check,
        not different,
        "same",
        f"differs in row {', '.join(different)}" if different else "same",
    )


# --- The reconciliation report ---------------------------------------------------------------


def reconciliation(
    comparisons: list[Comparison], checks: list[CheckResult], cleaning: CheckResult
) -> str:
    """Every Python value beside its SQL value, as Markdown."""
    passed = sum(check.passed for check in checks)
    lines = [
        "# Python and SQL reconciliation of the 12 answers",
        "",
        "Written by `python -m nightowl.pipeline answers`. Do not edit it by hand.",
        "",
        f"**{passed} of {len(checks)} questions agree**, over {len(comparisons)} values. Counts "
        f"and names must be equal. Amounts and ratios may differ by {TOLERANCE:.6f} at most. "
        "An empty value matches only an empty value.",
        "",
        "Python and SQL both start from the supplied files, and each cleans the orders with its "
        "own code: `nightowl/clean.py` and `sql/tables.sql`. The two sets of cleaned orders are "
        "compared row by row, in every column that the queries read: "
        f"{cleaning.actual}. Both follow the same approved rules, so this "
        "report cannot show that a rule itself is right.",
    ]
    for number, (name, check) in enumerate(zip(QUESTIONS, checks, strict=True), start=1):
        lines += ["", f"## Question {number}", "", f"Query: `sql/{name}.sql`.", ""]
        cells = [cell for cell in comparisons if cell.question == name]
        if not cells:
            lines.append(f"Not comparable: {check.actual}")
            continue
        lines += ["| Row | Value | Python | SQL | Agree |", "|---|---|---:|---:|---|"]
        lines += [
            f"| {cell.row or 'All'} | {cell.column} | {_shown(cell.python)} | {_shown(cell.sql)} "
            f"| {'yes' if cell.agrees else '**no**'} |"
            for cell in cells
        ]
    return "\n".join(lines) + "\n"


def answers_with_queries(table: pd.DataFrame) -> str:
    """Each question with its answer and the full text of its query, as Markdown."""
    lines = [
        "# The 12 answers, each with its query",
        "",
        "Written by `python -m nightowl.pipeline answers`. Do not edit it by hand.",
        "",
        "Every query runs on the supplied files alone, after `sql/tables.sql`, which reads and "
        "cleans them. `sql/README.md` gives the steps.",
    ]
    for row in table.to_dict("records"):
        query = (PROJECT_ROOT / row["query_file"]).read_text(encoding="utf-8").strip()
        lines += [
            *("", f"## Question {row['question_number']}", "", row["question"], ""),
            *(f"**Answer:** {row['answer']}", "", f"**Definition:** {row['definition']}"),
        ]
        if row["alternative_interpretation"]:
            lines += ["", f"**Other reading:** {row['alternative_interpretation']}"]
        if row["note"]:
            lines += ["", f"**Note:** {row['note']}"]
        lines += ["", f"`{row['query_file']}`:", "", "```sql", query, "```"]
    return "\n".join(lines) + "\n"


def _shown(value: Value) -> str:
    if pd.isna(value):
        return "empty"
    if isinstance(value, str):
        return value
    return f"{value:,.10f}" if isinstance(value, float) else f"{value:,}"
