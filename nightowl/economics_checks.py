"""Checks U1 to U14 from Part 7 of the M2 plan.

sql/checks/unit_economics.sql works out every table again from the clean orders
and the raw cost files. The checks below compare the two, then test that the
tables add up and contain nothing impossible.
"""

import re
from collections.abc import Iterable
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from nightowl.clean import CleaningError
from nightowl.config import SQL_DIR
from nightowl.model import ORDERS_FILE, ModelError, verify_m1_outputs
from nightowl.quality import CheckResult
from nightowl.targets import EDGE, Target
from nightowl.unit_economics import Economics

RUPEE_TOLERANCE = 0.01
RATIO_TOLERANCE = 1e-6

# Every table, and the columns that identify a row in it.
TABLE_KEYS = {
    "period": ["period"],
    "all_orders_by_city": ["city"],
    "all_orders_by_city_band": ["city", "hour_band"],
    "night_total": [],
    "night_by_city": ["city"],
    "night_by_hour": ["hour_band"],
    "night_by_city_hour": ["city", "hour_band"],
    "night_by_week": ["week"],
    "night_by_city_week": ["city", "week"],
    "night_by_store": ["city", "store_id"],
    "hour_views": ["hour_band"],
    "break_even": ["city"],
    "store_scenario": ["city", "stores"],
    "cancellations": ["period"],
}
# These have a SQL table of their own. The rest are rows of sql_groups.
OWN_SQL_TABLE = {"hour_views", "break_even", "store_scenario", "cancellations"}
GROUP_LABELS = ["period", "city", "hour_band", "week", "store_id"]
COST_COLUMNS = ["store_cost", "store_cost_per_order", "margin", "margin_per_order"]
REFUND_VIEW_COLUMNS = [
    "margin_after_22pct_refunds",
    "margin_after_22pct_refunds_per_order",
    "margin_after_100pct_refunds",
    "margin_after_100pct_refunds_per_order",
]
RATIO_ENDINGS = ("_per_order", "_pct", "_minutes", "_per_store_night", "break_even_orders")
ADDS_UP = ["orders", "gmv", "discount", "refund_amount", "direct_contribution"]
ID_PATTERN = re.compile(
    # No letter or digit may touch the ID. Unlike \b, this also finds "row_O0000001". In JSON a
    # line break is written as \n, so an ID may also follow the letter of such an escape.
    r"(?:(?<![A-Za-z0-9])|(?<=\\[nrt]))(?:[OT]\d{7}(?:-R)?|C\d{6}|R[A-Z]{3}\d{3}|C_TEST_QA)(?![A-Za-z0-9])"
)


def run_economics_checks(
    result: Economics, raw_dir: Path, data_dir: Path, nights: pd.DatetimeIndex
) -> list[CheckResult]:
    """U1 to U11 and U14. U12 and U13 need the finished outputs, so they run on their own."""
    with connect(result, raw_dir, data_dir, nights) as con:
        recalculated = sql_tables(con)
        return [
            _input_check(raw_dir, data_dir),
            _clean_columns_check(result, data_dir),
            *_order_checks(con),
            *_store_night_checks(con, result),
            _steps_check(result.tables),
            *_totals_checks(result.tables),
            *_table_checks(result.tables, recalculated),
            _refund_check(con, result.tables),
            _impossible_values_check(result.tables),
            *_cancelled_checks(con, result, data_dir, raw_dir),
        ]


def connect(
    result: Economics, raw_dir: Path, data_dir: Path, nights: pd.DatetimeIndex
) -> duckdb.DuckDBPyConnection:
    """Run the SQL calculation, with the Python tables beside it."""
    # An empty temp_directory stops DuckDB writing order rows to disk.
    con = duckdb.connect(config={"temp_directory": ""})
    con.execute("SET TimeZone = 'UTC'")
    for name, path in {
        "orders_parquet": data_dir / ORDERS_FILE,
        "orders_csv": raw_dir / "orders.csv",
        "stores_csv": raw_dir / "stores.csv",
        "rider_csv": raw_dir / "cost_rider_by_hour.csv",
        "cost_json": raw_dir / "cost_sheet.json",
    }.items():
        con.execute(f"SET VARIABLE {name} = ?", [path.as_posix()])
    con.execute("SET VARIABLE first_night = ?", [str(nights[0].date())])
    con.execute("SET VARIABLE last_night = ?", [str(nights[-1].date())])
    con.execute((SQL_DIR / "checks" / "unit_economics.sql").read_text(encoding="utf-8"))
    con.register("py_orders", result.orders.astype({"hour_band": "str"}))
    con.register("py_store_nights", result.store_nights)
    con.register("py_cancelled", result.cancelled.astype({"hour_band": "str"}))
    return con


def sql_tables(con: duckdb.DuckDBPyConnection) -> dict[str, pd.DataFrame]:
    """The SQL version of every table."""
    groups = con.execute("SELECT * FROM sql_groups").df()
    tables = {}
    for name, keys in TABLE_KEYS.items():
        if name in OWN_SQL_TABLE:
            tables[name] = con.execute(f"SELECT * FROM sql_{name}").df()
            continue
        # sql_groups has every column. Drop those that this table does not use.
        unused = [column for column in GROUP_LABELS if column not in keys]
        if name in ("period", "all_orders_by_city"):
            unused += COST_COLUMNS + REFUND_VIEW_COLUMNS
        elif name == "all_orders_by_city_band":
            unused += REFUND_VIEW_COLUMNS
        rows = groups[groups["table_name"] == name]
        tables[name] = rows.drop(columns=["table_name", *unused])
    return tables


def _none(check: str, count: int) -> CheckResult:
    """A check that passes when it finds nothing."""
    return CheckResult(check, count == 0, "0", str(count))


def _count(con: duckdb.DuckDBPyConnection, query: str) -> int:
    row = con.execute(query).fetchone()
    return int(row[0]) if row else 0


def _close(check: str, expected: float, actual: float) -> CheckResult:
    passed = abs(expected - actual) <= RUPEE_TOLERANCE
    return CheckResult(check, bool(passed), f"{expected:.2f}", f"{actual:.2f}")


# --- U1 to U3: input and orders -----------------------------------------------


def _input_check(raw_dir: Path, data_dir: Path) -> CheckResult:
    check = "U1 input files are the ones M1 checked"
    try:
        verify_m1_outputs(raw_dir, data_dir)
    except (CleaningError, ModelError) as error:
        return CheckResult(check, False, "unchanged", str(error))
    return CheckResult(check, True, "unchanged", "unchanged")


def _clean_columns_check(result: Economics, data_dir: Path) -> CheckResult:
    """Adding costs only adds columns. The ones M1 checked must stay as they were."""
    clean = pd.read_parquet(data_dir / ORDERS_FILE)
    kept = result.orders.reindex(columns=clean.columns)
    changed = [name for name in clean if not kept[name].equals(clean[name])]
    return CheckResult(
        "U2 clean columns changed by adding costs",
        not changed,
        "none",
        ", ".join(changed) or "none",
    )


def _order_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    not_once = _count(
        con,
        """
        SELECT count(*)
        FROM order_facts AS s
        FULL JOIN (SELECT order_id, count(*) AS copies FROM py_orders GROUP BY ALL) AS p
            USING (order_id)
        WHERE s.order_id IS NULL OR p.copies IS DISTINCT FROM 1
        """,
    )
    incomplete = _count(
        con,
        """
        SELECT count(*) FROM py_orders
        WHERE rider_cost IS NULL OR isnan(rider_cost)
            OR hour_band IS NULL OR hour_band NOT IN (SELECT hour_band FROM bands)
        """,
    )
    different = _count(
        con,
        f"""
        SELECT count(*)
        FROM order_facts AS s
        JOIN py_orders AS p USING (order_id)
        LEFT JOIN sql_store_nights AS n
            ON s.period = 'night' AND n.store_id = s.store_id AND n.night = s.order_date
        WHERE p.period IS DISTINCT FROM s.period
            OR p.order_date::DATE IS DISTINCT FROM s.order_date
            OR p.hour IS DISTINCT FROM s.hour
            OR p.hour_band IS DISTINCT FROM s.hour_band
            OR p.week IS DISTINCT FROM s.week
            OR p.since_launch IS DISTINCT FROM s.since_launch
            OR NOT coalesce(
                abs(p.goods_margin - s.goods_margin) <= {RATIO_TOLERANCE}
                AND abs(p.net_revenue - s.goods_margin - s.delivery_fee) <= {RATIO_TOLERANCE}
                AND abs(p.rider_cost - s.rider_cost) <= {RATIO_TOLERANCE}
                AND abs(p.packaging_cost - s.packaging) <= {RATIO_TOLERANCE}
                AND abs(p.direct_contribution - s.direct) <= {RATIO_TOLERANCE}
                AND abs(p.store_cost - coalesce(n.night_store::DOUBLE / n.orders, 0))
                    <= {RATIO_TOLERANCE},
                false)
        """,
    )
    return [
        _none("U2 orders missing, extra or repeated after adding costs", not_once),
        _none("U3 orders without a rider cost or an hour band", incomplete),
        _none("U9 orders whose costs differ between Python and SQL", different),
    ]


# --- U4, U5 and U8: store-nights ----------------------------------------------


def _store_night_checks(con: duckdb.DuckDBPyConnection, result: Economics) -> list[CheckResult]:
    misplaced = _count(
        con,
        """
        SELECT count(*)
        FROM order_facts AS o
        LEFT JOIN sql_store_nights AS n ON n.store_id = o.store_id AND n.night = o.order_date
        WHERE o.period = 'night' AND n.store_id IS NULL
        """,
    )
    different = _count(
        con,
        f"""
        SELECT count(*)
        FROM sql_store_nights AS s
        FULL JOIN (
            SELECT store_id, night::DATE AS night, count(*) AS copies,
                any_value(city) AS city, any_value(week) AS week, sum(orders) AS orders,
                sum(direct_contribution) AS direct, sum(store_cost) AS store_cost,
                sum(shared_cost) AS shared_cost, sum(idle_cost) AS idle_cost
            FROM py_store_nights
            GROUP BY ALL
        ) AS p USING (store_id, night)
        WHERE p.copies IS DISTINCT FROM 1
            OR p.city IS DISTINCT FROM s.city
            OR p.week IS DISTINCT FROM s.week
            OR p.orders IS DISTINCT FROM s.orders
            OR NOT coalesce(
                abs(p.direct - s.direct) <= {RUPEE_TOLERANCE}
                AND abs(p.store_cost - s.night_store) <= {RUPEE_TOLERANCE}
                AND abs(p.shared_cost - if(s.orders > 0, s.night_store, 0)) <= {RUPEE_TOLERANCE}
                AND abs(p.idle_cost - if(s.orders > 0, 0, s.night_store)) <= {RUPEE_TOLERANCE},
                false)
        """,
    )
    full_cost = dict(
        con.execute(
            "SELECT city, sum(night_store)::DOUBLE FROM sql_store_nights GROUP BY ALL ORDER BY ALL"
        ).fetchall()
    )
    rows = result.store_nights
    split = (rows["shared_cost"] + rows["idle_cost"]).groupby(rows["city"]).sum().to_dict()
    return [
        _none("U4 night orders at a closed store or before launch", misplaced),
        _none("U5 store-nights missing, extra, repeated or different", different),
        _close("U8 shared plus idle store cost", sum(full_cost.values()), sum(split.values())),
        *(
            _close(f"U8 shared plus idle store cost, {city}", cost, split.get(city, 0.0))
            for city, cost in full_cost.items()
        ),
    ]


# --- U6, U7, U10 and U11: the tables themselves ---------------------------------


def _steps_check(tables: dict[str, pd.DataFrame]) -> CheckResult:
    broken = 0
    for table in tables.values():
        if "goods_margin" not in table:
            continue
        direct = (
            table["goods_margin"]
            + table["delivery_fee"]
            - table["rider_cost"]
            - table["packaging_cost"]
        )
        gaps = [
            table["direct_contribution"] - direct,
            table["net_gmv"] - (table["gmv"] - table["refund_amount"]),
        ]
        if "margin" in table:
            gaps.append(table["margin"] - (table["direct_contribution"] - table["store_cost"]))
        # "not <=" and not ">", so that a missing value counts as broken.
        broken += sum(int((~(gap.abs() <= RUPEE_TOLERANCE)).sum()) for gap in gaps)
    return _none("U6 rows where the steps to margin do not add up", broken)


def _totals_checks(tables: dict[str, pd.DataFrame]) -> list[CheckResult]:
    """Each split of the same orders must add up to the same totals."""
    checks = []
    for name, table in tables.items():
        if name.startswith("night_by_"):
            whole, columns = tables.get("night_total"), [*ADDS_UP, "store_cost", "margin"]
        elif name.startswith("all_orders_"):
            whole, columns = tables.get("period"), ADDS_UP
        else:
            continue
        if whole is None:
            continue  # U9 reports a table that is not there
        gaps = (table[columns].sum() - whole[columns].sum()).abs()
        allowed = pd.Series(RUPEE_TOLERANCE, index=columns).mask(gaps.index == "orders", 0)
        checks.append(_none(f"U7 totals that differ, {name}", int((~(gaps <= allowed)).sum())))
    return checks


def _refund_check(con: duckdb.DuckDBPyConnection, tables: dict[str, pd.DataFrame]) -> CheckResult:
    row = con.execute("SELECT coalesce(sum(refund_amount), 0)::DOUBLE FROM recent").fetchone()
    in_table = tables["period"]["refund_amount"].sum() if "period" in tables else 0.0
    return _close("U10 refund value since launch", row[0] if row else 0.0, in_table)


def _impossible_values_check(tables: dict[str, pd.DataFrame]) -> CheckResult:
    """A ratio is missing exactly when it cannot be calculated. Nothing else is missing."""
    impossible = 0
    for table in tables.values():
        for name in table.select_dtypes("number"):
            value = table[name].astype("float64")
            may_be_missing = pd.Series(False, index=table.index)
            if name == "break_even_orders":
                may_be_missing = ~(table["direct_contribution_per_order"] > 0)
            elif name == "orders_per_store_night":
                pass  # 0 orders on 224 store-nights is 0, not unknown
            elif name.endswith(RATIO_ENDINGS) and "orders" in table:
                may_be_missing = table["orders"] == 0
            wrong = (value.isna() != may_be_missing) | np.isinf(value)
            if name.endswith("_pct"):
                wrong |= (value < 0) | (value > 100)
            if name == "break_even_orders":
                wrong |= value < 0
            impossible += int(wrong.sum())
    return _none("U11 missing, infinite or impossible values", impossible)


# --- U9: every table against SQL ------------------------------------------------


def _table_checks(
    tables: dict[str, pd.DataFrame], recalculated: dict[str, pd.DataFrame]
) -> list[CheckResult]:
    checks = []
    for name, keys in TABLE_KEYS.items():
        found = (
            cell_differences(tables[name], recalculated[name], keys)
            if name in tables
            else ["the table is missing"]
        )
        actual = f"{len(found)}, first: {found[0]}" if found else "0"
        checks.append(CheckResult(f"U9 cells that differ, {name}", not found, "0", actual))
    return checks


def cell_differences(mine: pd.DataFrame, theirs: pd.DataFrame, keys: list[str]) -> list[str]:
    """Every cell of `mine` that differs from the SQL version, by row and column.

    Counts must be equal. Money may differ by 1 paisa and ratios by 0.000001. A
    missing value matches only another missing value.
    """
    if set(mine) != set(theirs):
        return [f"column {name}" for name in sorted(set(mine) ^ set(theirs))]
    if mine.duplicated(keys).any() if keys else len(mine) != 1:
        return ["repeated rows"]

    # A constant key lets a table with a single total row use the same join.
    on = keys or ["total"]
    left = mine if keys else mine.assign(total=0)
    right = theirs if keys else theirs.assign(total=0)
    right = right.astype({key: left[key].dtype for key in on})
    both = left.merge(right, on=on, how="outer", suffixes=("", "_sql"), indicator=True)
    labels = both[on].astype("str").agg("/".join, axis=1)

    one_sided = both["_merge"] != "both"
    found = [f"row {label}" for label in labels[one_sided]]
    for name in mine.columns.difference(on):
        value = both[name].astype("float64")
        other = both[f"{name}_sql"].astype("float64")
        same = ((value - other).abs() <= _tolerance(mine[name])) | (value.isna() & other.isna())
        found += [f"{label} {name}" for label in labels[~same & ~one_sided]]
    return found


def _tolerance(column: pd.Series) -> float:
    if pd.api.types.is_bool_dtype(column) or pd.api.types.is_integer_dtype(column):
        return 0.0
    return RATIO_TOLERANCE if str(column.name).endswith(RATIO_ENDINGS) else RUPEE_TOLERANCE


# --- U14: cancelled orders ------------------------------------------------------


def _cancelled_checks(
    con: duckdb.DuckDBPyConnection, result: Economics, data_dir: Path, raw_dir: Path
) -> list[CheckResult]:
    different = _count(
        con,
        """
        SELECT count(*)
        FROM sql_cancelled AS s
        FULL JOIN py_cancelled AS p USING (order_id)
        WHERE p.order_time_ist IS DISTINCT FROM s.order_time_ist
            OR p.store_id IS DISTINCT FROM s.store_id
            OR p.city IS DISTINCT FROM s.city
            OR p.order_date::DATE IS DISTINCT FROM s.order_time_ist::DATE
            OR p.hour IS DISTINCT FROM extract(hour FROM s.order_time_ist)
            OR p.hour_band IS DISTINCT FROM s.hour_band
            OR p.period IS DISTINCT FROM s.period
            OR p.week IS DISTINCT FROM s.week
            OR p.since_launch IS DISTINCT FROM s.since_launch
        """,
    )
    try:
        in_summary = verify_m1_outputs(raw_dir, data_dir)["rule_counts"]["cancelled_rows"]
    except (CleaningError, ModelError):
        in_summary = None  # U1 says why
    count = len(result.cancelled)
    return [
        CheckResult(
            "U14 cancelled orders in the M1 summary",
            in_summary == count,
            str(in_summary),
            str(count),
        ),
        _none("U14 cancelled orders that differ from the raw file", different),
    ]


# --- U12 and U13: finished outputs ------------------------------------------------


def check_no_ids(texts: dict[str, str], label: str = "U12") -> list[CheckResult]:
    """U12: no order, customer or rider ID in anything meant to be shared. A5 in M3."""
    return [
        _none(f"{label} IDs in {name}", len(ID_PATTERN.findall(text)))
        for name, text in texts.items()
    ]


def check_targets(
    tables: dict[str, pd.DataFrame], targets: Iterable[Target], label: str = "U13"
) -> list[CheckResult]:
    """U13: the numbers in Part 3 of the plan. M3 uses it for A3 and A4."""
    checks = []
    for target in targets:
        table = tables[target.table]
        matches = pd.Series(True, index=table.index)
        for column, value in target.where.items():
            matches &= table[column] == value
        found = table.loc[matches, target.column]
        actual = float(found.iloc[0]) if len(found) == 1 else float("nan")
        where = " ".join(str(value) for value in target.where.values())
        checks.append(
            CheckResult(
                " ".join(f"{label} {target.table} {where} {target.column}".split()),
                bool(abs(actual - target.value) <= target.tolerance + EDGE),
                str(target.value),
                f"{actual:.4f}",
            )
        )
    return checks
