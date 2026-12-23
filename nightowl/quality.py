"""Checks V1 to V12: is the cleaning result right, and is anything missing?

sql/checks/row_outcomes.sql works out the result again from the raw CSV files.
The checks below compare the two. V10 to V12 were added during implementation.
"""

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from nightowl.clean import (
    RAW_FIELDS,
    SHORT_NAMES,
    CleanResult,
    clean_orders,
    read_orders,
    read_stores,
    to_paise,
)
from nightowl.config import (
    NIGHT_END_HOUR,
    NIGHT_LAUNCH,
    ORDER_COLUMNS,
    SQL_DIR,
    UTC_TO_IST,
    ExpectedCounts,
)

MONEY = ("gmv", "discount", "delivery_fee", "refund_amount")
EXACT = (
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "order_time_ist",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "refund_order_id",
    "refund_time_ist",
    "source_system",
    "was_utc",
    "raw_row",
)
# These describe which raw copy was kept, so they depend on the file's order.
COPY_COLUMNS = ["raw_row", "source_system", "was_utc"]
SHUFFLE_SEED = 7


@dataclass(frozen=True)
class CheckResult:
    check: str
    passed: bool
    expected: str
    actual: str


def _compare(check: str, expected: object, actual: object) -> CheckResult:
    return CheckResult(check, expected == actual, str(expected), str(actual))


def _connect(result: CleanResult, raw: pd.DataFrame, raw_dir: Path) -> duckdb.DuckDBPyConnection:
    # An empty temp_directory stops DuckDB writing order rows to disk.
    con = duckdb.connect(config={"temp_directory": ""})
    con.execute("SET TimeZone = 'UTC'")
    con.execute("SET VARIABLE orders_csv = ?", [(raw_dir / "orders.csv").as_posix()])
    con.execute("SET VARIABLE stores_csv = ?", [(raw_dir / "stores.csv").as_posix()])
    con.execute((SQL_DIR / "checks" / "row_outcomes.sql").read_text(encoding="utf-8"))
    con.register("loaded", raw)
    con.register("clean", result.orders)
    con.register("ledger", result.ledger)
    con.register("audit", result.duplicate_audit)
    return con


def _number(con: duckdb.DuckDBPyConnection, query: str) -> int:
    """The single number a query returns. The sum of no rows counts as 0."""
    row = con.execute(query).fetchone()
    return int(row[0] or 0) if row else 0


def run_checks(
    result: CleanResult, raw_dir: Path, expected: ExpectedCounts | None = None
) -> list[CheckResult]:
    """Run every check. With `expected`, also compare the plan's numbers."""
    raw = read_orders(raw_dir)
    with _connect(result, raw, raw_dir) as con:
        checks = [
            *_ledger_checks(con),
            _rule_count_check(con, result),
            *_order_checks(con, result),
            _shuffle_check(result, raw, raw_dir),
            *_sense_checks(con, result),
            *_refund_checks(con),
            *_duplicate_checks(con),
        ]
        if expected is not None:
            measured = _measure(result, _observe(con, result))
            checks += [
                _compare(f"plan: {name}", value, measured[name])
                for name, value in asdict(expected).items()
            ]
    return checks


def _ledger_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    not_once = _number(
        con,
        """SELECT count(*) FROM (
             SELECT raw_row FROM raw_orders r
             FULL JOIN ledger l USING (raw_row)
             GROUP BY raw_row
             HAVING count(l.outcome) <> 1 OR count(r.order_id) <> 1)""",
    )
    differs = " OR ".join(f"a.{c} IS DISTINCT FROM b.{c}" for c in ORDER_COLUMNS)
    misread = _number(
        con, f"SELECT count(*) FROM raw_orders a FULL JOIN loaded b USING (raw_row) WHERE {differs}"
    )
    wrong = _number(
        con,
        """SELECT count(*) FROM row_outcomes s FULL JOIN ledger l USING (raw_row)
           WHERE s.outcome IS DISTINCT FROM l.outcome
              OR s.kept_raw_row IS DISTINCT FROM l.kept_raw_row""",
    )
    mislabelled = _number(
        con,
        """SELECT count(*)
           FROM ledger l JOIN facts f USING (raw_row) JOIN row_outcomes s USING (raw_row)
           WHERE l.order_id IS DISTINCT FROM f.order_id
              OR l.status IS DISTINCT FROM f.status
              OR l.attached_to_order_id IS DISTINCT FROM
                 CASE WHEN s.outcome = 'refund_attached' THEN f.base_order_id END""",
    )
    return [
        _compare("V1 raw rows without exactly one outcome", 0, not_once),
        _compare("V2 raw rows read differently by Python and SQL", 0, misread),
        _compare("V2 raw rows with a different outcome in SQL", 0, wrong),
        _compare("V2 ledger rows with a wrong ID, status or refund link", 0, mislabelled),
    ]


def _rule_count_check(con: duckdb.DuckDBPyConnection, result: CleanResult) -> CheckResult:
    outcomes = dict(con.execute("SELECT outcome, count(*) FROM row_outcomes GROUP BY 1").fetchall())
    sql_counts = {
        "raw_rows": sum(outcomes.values()),
        "utc_rows": _number(con, "SELECT count(*) FROM facts WHERE was_utc"),
        "city_rows_changed": _number(con, "SELECT count(*) FROM facts WHERE city_raw <> city"),
        "duplicates": outcomes.get("duplicate", 0),
        "test_rows": outcomes.get("test", 0),
        "refunds_attached": outcomes.get("refund_attached", 0),
        "cancelled_rows": outcomes.get("cancelled", 0),
        "outside_window_rows": outcomes.get("outside_window", 0),
        "clean_orders": outcomes.get("kept", 0),
    }
    return _compare("V2 rows affected by each rule", sql_counts, result.rule_counts)


def _order_checks(con: duckdb.DuckDBPyConnection, result: CleanResult) -> list[CheckResult]:
    missing = _number(
        con, "SELECT count(*) FROM expected_orders e ANTI JOIN clean c USING (order_id)"
    )
    extra = _number(
        con, "SELECT count(*) FROM clean c ANTI JOIN expected_orders e USING (order_id)"
    )
    repeated = _number(con, "SELECT count(*) - count(DISTINCT order_id) FROM clean")

    conditions = [f"c.{x} IS DISTINCT FROM e.{x}" for x in EXACT]
    conditions += [f"coalesce(abs(c.{x} - e.{x}::DOUBLE) > 0.000001, true)" for x in MONEY]
    joined = "FROM clean c JOIN expected_orders e USING (order_id)"
    changed = {
        column: _number(con, f"SELECT count(*) {joined} WHERE {condition}")
        for column, condition in zip((*EXACT, *MONEY), conditions, strict=True)
    }
    totals = {x: int(to_paise(result.orders[x]).sum()) for x in MONEY}
    sql_totals = {
        x: _number(con, f"SELECT (sum({x}) * 100)::BIGINT FROM expected_orders") for x in MONEY
    }
    days = _number(
        con,
        """SELECT count(*) FROM
             (SELECT order_time_ist::DATE AS d, count(*) AS n FROM clean GROUP BY d) c
             FULL JOIN
             (SELECT order_time_ist::DATE AS d, count(*) AS n FROM expected_orders GROUP BY d) e
             USING (d)
           WHERE c.n IS DISTINCT FROM e.n""",
    )
    return [
        _compare("V3 valid orders missing from the clean table", 0, missing),
        _compare("V3 clean orders that should not be there", 0, extra),
        _compare("V3 repeated clean orders", 0, repeated),
        _compare("V4 changed values by column", {}, {k: v for k, v in changed.items() if v}),
        _compare("V5 money totals in paise", sql_totals, totals),
        _compare("V6 days with a different number of orders", 0, days),
    ]


def _shuffle_check(result: CleanResult, raw: pd.DataFrame, raw_dir: Path) -> CheckResult:
    shuffled = raw.sample(frac=1, random_state=SHUFFLE_SEED)
    shuffled = shuffled.assign(raw_row=range(1, len(raw) + 1)).reset_index(drop=True)
    again = clean_orders(shuffled, read_stores(raw_dir)).orders.drop(columns=COPY_COLUMNS)
    original = result.orders.drop(columns=COPY_COLUMNS)
    return _compare("V7 same content when raw rows are shuffled", True, original.equals(again))


def _sense_checks(con: duckdb.DuckDBPyConnection, result: CleanResult) -> list[CheckResult]:
    time = result.orders["order_time_ist"]
    early = int(((time < NIGHT_LAUNCH) & (time.dt.hour < NIGHT_END_HOUR)).sum())
    twins = _number(
        con,
        """SELECT count(*) FROM (
             SELECT 1 FROM clean GROUP BY customer_id, store_id, order_time_ist, gmv
             HAVING count(DISTINCT order_id) > 1)""",
    )
    return [
        _compare("V8 night orders before night delivery existed", 0, early),
        _compare("V9 same order under two IDs", 0, twins),
    ]


def _refund_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    """Trace every raw refund row, then test in SQL that each has one matching order.

    A refund is attached to its order, leaves with it (test or outside the
    window), or is a second copy of a refund that did one of these.
    """
    unexplained = _number(
        con,
        """SELECT count(*)
           FROM raw_orders r
           LEFT JOIN ledger l USING (raw_row)
           LEFT JOIN ledger k ON k.raw_row = l.kept_raw_row
           LEFT JOIN clean c ON c.refund_order_id = r.order_id
           WHERE r.order_id LIKE '%-R'
             AND NOT coalesce(
               k.order_id = r.order_id
               AND ((k.outcome = 'refund_attached' AND c.order_id = k.attached_to_order_id)
                    OR k.outcome IN ('outside_window', 'test')),
               false)""",
    )
    unmatched = _number(con, "SELECT count(*) FROM bad_refunds")
    return [
        _compare("V10 raw refund rows not accounted for", 0, unexplained),
        _compare("V10 refunds without one matching delivered order", 0, unmatched),
    ]


def _duplicate_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    differs = " OR ".join(
        f"a.{f}_kept IS DISTINCT FROM k.{f} OR a.{f}_removed IS DISTINCT FROM r.{f}"
        for f in RAW_FIELDS
    )
    # Work out the "difference" label again: the names of the fields that differ.
    names = ", ".join(
        f"CASE WHEN k.{f} <> r.{f} THEN '{SHORT_NAMES.get(f, f)}' END" for f in RAW_FIELDS
    )
    label = f"coalesce(nullif(concat_ws('+', {names}), ''), 'identical')"
    wrong = _number(
        con,
        f"""SELECT count(*)
            FROM audit a
            FULL JOIN (SELECT * FROM row_outcomes WHERE outcome = 'duplicate') s
              ON s.raw_row = a.removed_raw_row
            LEFT JOIN raw_orders k ON k.raw_row = a.kept_raw_row
            LEFT JOIN raw_orders r ON r.raw_row = a.removed_raw_row
            WHERE s.kept_raw_row IS DISTINCT FROM a.kept_raw_row
               OR s.order_id IS DISTINCT FROM a.order_id
               OR a.difference IS DISTINCT FROM {label}
               OR {differs}""",
    )
    repeated = _number(con, "SELECT count(*) - count(DISTINCT removed_raw_row) FROM audit")
    conflicts = _number(con, "SELECT count(*) FROM conflicting_copies")
    return [
        _compare("V11 orders whose copies disagree", 0, conflicts),
        _compare("V12 duplicate audit rows that do not match the raw file", 0, wrong + repeated),
    ]


def observe(result: CleanResult, raw_dir: Path) -> dict[str, Any]:
    """Facts worth reporting that do not decide whether the run passes."""
    with _connect(result, read_orders(raw_dir), raw_dir) as con:
        return _observe(con, result)


def _observe(con: duckdb.DuckDBPyConnection, result: CleanResult) -> dict[str, Any]:
    orders = result.orders
    refund_rows = "FROM facts f JOIN ledger l USING (raw_row) WHERE f.is_refund"
    paise = "(-sum(f.gmv) * 100)::BIGINT"

    refunded = orders[orders["refund_order_id"].notna()]
    gap = (refunded["refund_time_ist"] - refunded["order_time_ist"]) / pd.Timedelta(hours=1)
    time = orders["order_time_ist"]
    as_typed = time.where(~orders["was_utc"], time - UTC_TO_IST)
    false_night = (time < NIGHT_LAUNCH) & (as_typed.dt.hour < NIGHT_END_HOUR)
    raw_delivered = "(sum(f.gmv) * 100)::BIGINT FROM facts f JOIN row_outcomes o USING (raw_row)"
    is_delivered = "WHERE f.status = 'DELIVERED'"
    return {
        "most_copies_of_one_order": _number(
            con, "SELECT max(n) FROM (SELECT count(*) AS n FROM facts GROUP BY order_id)"
        ),
        "raw_delivered_paise": _number(con, f"SELECT {raw_delivered} {is_delivered}"),
        "test_delivered_paise": _number(
            con, f"SELECT {raw_delivered} {is_delivered} AND f.is_test_order"
        ),
        "duplicate_delivered_paise": _number(
            con,
            f"""SELECT {raw_delivered} {is_delivered}
                AND NOT f.is_test_order AND o.outcome = 'duplicate'""",
        ),
        "close_pairs": _number(con, "SELECT count(*) FROM close_pairs"),
        "close_pairs_both_kept": _number(
            con,
            """SELECT count(*) FROM close_pairs
               WHERE first_order_id IN (SELECT order_id FROM clean)
                 AND second_order_id IN (SELECT order_id FROM clean)""",
        ),
        "close_pairs_with_a_cancelled_order": _number(
            con, "SELECT count(*) FROM close_pairs WHERE has_cancelled_order"
        ),
        "raw_test_rows": _number(con, "SELECT count(*) FROM facts WHERE is_test_order"),
        "raw_cancelled_rows": _number(con, "SELECT count(*) FROM facts WHERE status = 'CANCELLED'"),
        "raw_refund_rows": _number(con, f"SELECT count(*) {refund_rows}"),
        "raw_refund_paise": _number(con, f"SELECT {paise} {refund_rows}"),
        "duplicate_refund_rows": _number(
            con, f"SELECT count(*) {refund_rows} AND l.outcome = 'duplicate'"
        ),
        "duplicate_refund_paise": _number(
            con, f"SELECT {paise} {refund_rows} AND l.outcome = 'duplicate'"
        ),
        "refund_gap_hours": sorted(float(hours) for hours in gap.unique()),
        "night_orders_before_launch_if_unconverted": int(false_night.sum()),
    }


def _measure(result: CleanResult, seen: dict[str, Any]) -> dict[str, int]:
    """The measured value of every number in ExpectedCounts."""
    orders, audit = result.orders, result.duplicate_audit
    differences = audit["difference"].value_counts()
    removed = audit["status_removed"].where(audit["is_test_removed"] == "False", "test")
    removed_by_type = removed.value_counts()
    per_day = orders["order_time_ist"].dt.date.value_counts()
    refunded = orders[orders["refund_order_id"].notna()]
    since_launch = int((refunded["order_time_ist"] >= NIGHT_LAUNCH).sum())
    return {
        # Both use the same names as ExpectedCounts.
        **result.rule_counts,
        **seen,
        "duplicates_identical": int(differences.get("identical", 0)),
        "duplicates_city": int(differences.get("city", 0)),
        "duplicates_time_source": int(differences.get("time+source", 0)),
        "duplicates_city_time_source": int(differences.get("city+time+source", 0)),
        "duplicate_delivered_rows": int(removed_by_type.get("DELIVERED", 0)),
        "duplicate_cancelled_rows": int(removed_by_type.get("CANCELLED", 0)),
        "duplicate_test_rows": int(removed_by_type.get("test", 0)),
        "gmv_paise": int(to_paise(orders["gmv"]).sum()),
        "discount_paise": int(to_paise(orders["discount"]).sum()),
        "delivery_fee_paise": int(to_paise(orders["delivery_fee"]).sum()),
        "refund_paise": int(to_paise(orders["refund_amount"]).sum()),
        "refunds_since_launch": since_launch,
        "refunds_before_launch": len(refunded) - since_launch,
        "days_covered": len(per_day),
        "min_orders_per_day": int(per_day.min()),
        "max_orders_per_day": int(per_day.max()),
    }
