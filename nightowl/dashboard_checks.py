"""Checks of the dashboard tables: against SQL, and against the approved M2 to M4 results.

Messages count differences and name columns. They never show a customer's row or ID.
"""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from nightowl.answer_checks import open_database
from nightowl.config import SQL_DIR
from nightowl.dashboard import (
    ALL_CITIES,
    BLOCKS,
    DAY,
    EVERYONE,
    LAST_WEEK,
    LAUNCH_WEEK,
    NIGHT,
    NIGHT_HOURS,
)
from nightowl.dashboard_data import CHOICE_KEYS, ENOUGH_FOR_DECIMAL, KEYS
from nightowl.quality import CheckResult

# Far below one order, one paisa and any digit we show.
TOLERANCE = 1e-5
STORE_COST_KEYS = ["city", "store_id", "week"]
# Stands for a hidden rate, so that a hidden one and a missing one are not the same.
HIDDEN = -1.0
SQL_KEYS = {**KEYS, "store_costs": STORE_COST_KEYS, "repeat_counts": CHOICE_KEYS}


def sql_tables(raw_dir: Path, nights: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """Every table, calculated in SQL from the supplied files alone."""
    with open_database(raw_dir, nights) as con:
        con.execute((SQL_DIR / "checks" / "dashboard.sql").read_text(encoding="utf-8"))
        return {name: con.execute(f"SELECT * FROM sql_{name}").df() for name in SQL_KEYS}


# --- Python against SQL ----------------------------------------------------------------------


def compare_with_sql(
    tables: dict[str, pd.DataFrame], counts: pd.DataFrame, sql: dict[str, pd.DataFrame]
) -> list[CheckResult]:
    """D3: every row and column of every table, the customers behind each rate, and each rate."""
    in_sql = _published(sql["repeat_counts"])
    pairs = {
        **{name: (tables[name], sql[name]) for name in SQL_KEYS if name != "repeat_counts"},
        "repeat_counts": (counts, in_sql),
        "repeat_rates": (
            tables["repeat_rates"].fillna(HIDDEN),
            _sql_rates(in_sql, tables["repeat_rates"]),
        ),
    }
    checks = []
    for name, (mine, theirs) in pairs.items():
        problem = _problem(mine, theirs, SQL_KEYS.get(name, CHOICE_KEYS))
        actual = problem or f"{len(mine):,} rows the same"
        checks.append(CheckResult(f"D3 {name}: Python and SQL agree", not problem, "same", actual))
    return checks


def _published(choices: pd.DataFrame) -> pd.DataFrame:
    """SQL counts every choice. These are the ones that the dashboard must have.

    The rule is written out again here and not taken from the Python side, so that a choice
    that Python forgot is noticed.
    """
    one_hour = choices["hours"].isin(NIGHT_HOURS)
    before_launch = (one_hour | (choices["hours"] == NIGHT)) & (choices["first_week"] < LAUNCH_WEEK)
    whole_blocks = [*BLOCKS, (BLOCKS[0][0], BLOCKS[-1][-1])]
    weeks = pd.MultiIndex.from_frame(choices[["first_week", "last_week"]])
    too_few = one_hour & (choices["experiment_group"] != EVERYONE) & ~weeks.isin(whole_blocks)
    return choices[~before_launch & ~too_few]


def _sql_rates(in_sql: pd.DataFrame, rates: pd.DataFrame) -> pd.DataFrame:
    """Every rate worked out and rounded from the customers SQL counted, or hidden as Python did.

    Whether the right ones are hidden is for disclosure.py to check.
    """
    both = in_sql.merge(rates, on=CHOICE_KEYS, how="left")
    exact = 100 * both["repeat_customers"] / both["customers"]
    decimals = np.where(both["customers"] >= ENOUGH_FOR_DECIMAL, 10, 1)
    rounded = np.floor(exact * decimals + 0.5 + 1e-9) / decimals
    shown = both["repeat_rate_pct"].notna()
    return both[CHOICE_KEYS].assign(repeat_rate_pct=rounded.where(shown, HIDDEN))


def _problem(mine: pd.DataFrame, theirs: pd.DataFrame, keys: list[str]) -> str:
    if set(mine) != set(theirs):
        return f"columns: {', '.join(sorted(set(mine) ^ set(theirs)))}"
    if len(mine) != len(theirs):
        return f"{len(mine):,} and {len(theirs):,} rows"
    mine, theirs = (table.sort_values(keys, ignore_index=True) for table in (mine, theirs))
    different = [column for column in mine if not _same(mine[column], theirs[column])]
    return f"different: {', '.join(different)}" if different else ""


def _same(mine: pd.Series, theirs: pd.Series) -> bool:
    if not pd.api.types.is_numeric_dtype(mine):
        return bool((mine.astype(str) == theirs.astype(str)).all())
    return np.allclose(mine.astype(float), theirs.astype(float), rtol=0, atol=TOLERANCE)


# --- Against the approved results ------------------------------------------------------------


def check_saved(
    tables: dict[str, pd.DataFrame],
    economics: dict[str, Any],
    experiment: dict[str, pd.DataFrame],
    answers: dict[int, list[dict[str, Any]]],
) -> list[CheckResult]:
    """D2: added up again, the grouped tables give the saved M2, M3 and M4 results."""
    since = {name: _since_launch(table) for name, table in tables.items() if "week" in table}
    both = pd.concat([since["day_hours"], since["night_hours"]])
    night_stores = since["stores"][since["stores"]["period"] == NIGHT]
    m2 = {name: pd.DataFrame(rows) for name, rows in economics.items()}
    total = ["orders", "gmv", "direct_contribution", "on_time_orders"]
    comparisons = [
        ("night_hours", since["night_hours"], "night_by_city_hour", ["city", "hour_band"], True),
        ("night_hours", since["night_hours"], "night_by_city_week", ["city", "week"], True),
        ("night_groups", since["night_groups"], "night_by_city_week", ["city", "week"], False),
        ("night_blocks", tables["night_blocks"], "night_by_hour", ["hour_band"], False),
        ("stores", night_stores, "night_by_store", ["city", "store_id"], False),
        ("store_costs", tables["store_costs"], "night_by_store", ["city", "store_id"], True),
        ("day and night hours", both, "all_orders_by_city_band", ["city", "hour_band"], False),
    ]
    checks = []
    for name, table, saved, keys, with_cost in comparisons:
        columns = [c for c in total if c in table] + ["store_cost"] * with_cost
        added = table.groupby(keys, as_index=False)[columns].sum()
        approved = m2[saved].loc[m2[saved]["orders"] > 0, [*keys, *columns]]
        problem = _problem(added, approved, keys)
        checks.append(
            CheckResult(f"D2 {name} against M2 {saved}", not problem, "same", problem or "same")
        )
    return [*checks, *_against_m3_and_m4(tables, experiment, answers)]


def _since_launch(table: pd.DataFrame) -> pd.DataFrame:
    return table[table["week"] >= LAUNCH_WEEK]


def _against_m3_and_m4(
    tables: dict[str, pd.DataFrame],
    experiment: dict[str, pd.DataFrame],
    answers: dict[int, list[dict[str, Any]]],
) -> list[CheckResult]:
    every_order = sum(int(tables[name]["orders"].sum()) for name in ("day_hours", "night_hours"))
    by_store = int(tables["stores"]["orders"].sum())
    delivered = answers[1][0]["delivered_orders"]
    approved = answers[8][0]
    checks = [
        CheckResult(
            f"D2 {name} orders of all 16 weeks against question 1",
            found == delivered,
            f"{delivered:,}",
            f"{found:,}",
        )
        for name, found in (("hour", every_order), ("store", by_store))
    ]
    checks.append(_official_rate(tables["repeat_rates"], approved))

    groups = tables["night_groups"].groupby("experiment_group")
    saved = experiment["groups"].set_index("experiment_group")
    weekly = tables["night_groups"].pivot_table(
        index="week", columns="experiment_group", values="orders", aggfunc="sum"
    )
    m4 = experiment["weekly"].set_index("week")
    pairs = {
        "night orders of each group": (groups["orders"].sum(), saved["night_orders"]),
        "contribution of each group": (
            groups["direct_contribution"].sum(),
            saved["night_contribution"],
        ),
        "weekly orders, free": (weekly["free_delivery"], m4["free_orders"]),
        "weekly orders, ₹25": (weekly["control"], m4["control_orders"]),
    }
    for name, (mine, theirs) in pairs.items():
        same = _same(mine, theirs.reindex(mine.index)) and len(mine) == len(theirs)
        checks.append(
            CheckResult(f"D2 {name} against M4", same, "same", "same" if same else "different")
        )
    return checks


def _official_rate(rates: pd.DataFrame, approved: dict[str, Any]) -> CheckResult:
    """The Explore page opens on the setting of question 8, and shows its answer rounded."""
    where = {
        "hours": NIGHT,
        "city": ALL_CITIES,
        "experiment_group": EVERYONE,
        "first_week": LAUNCH_WEEK,
        "last_week": LAST_WEEK,
    }
    keep = pd.Series(True, index=rates.index)
    for column, value in where.items():
        keep &= rates[column] == value
    found = rates.loc[keep, "repeat_rate_pct"]
    rate = float(found.iloc[0]) if len(found) == 1 else float("nan")
    half = 0.05 if approved["night_customers"] >= ENOUGH_FOR_DECIMAL else 0.5
    return CheckResult(
        "D2 repeat rate of all night orders against question 8",
        bool(abs(rate - approved["repeat_rate_pct"]) <= half + 1e-9),
        f"{approved['repeat_rate_pct']:.2f}, rounded",
        f"{rate:g}",
    )


def check_shape(tables: dict[str, pd.DataFrame]) -> list[CheckResult]:
    """D4: the columns are the approved ones. A column nobody approved would stop here."""
    totals = ["orders", "gmv", "direct_contribution", "on_time_orders"]
    approved = {
        **{name: [*keys, *totals] for name, keys in KEYS.items()},
        "store_costs": [*STORE_COST_KEYS, "store_cost"],
        "repeat_rates": [*CHOICE_KEYS, "repeat_rate_pct"],
        "cleaning": ["rule", "issue", "fix", "raw_rows_affected", "rows_removed", "rows_left"],
    }
    approved["night_hours"] = [*approved["night_hours"], "store_cost"]
    wrong = sorted(
        name
        for name in {*approved, *tables}
        if name not in tables or list(tables[name]) != approved.get(name)
    )
    periods = set(tables["stores"]["period"]) if "stores" in tables else set()
    return [
        CheckResult("D4 columns of each table", not wrong, "approved", ", ".join(wrong) or "same"),
        CheckResult(
            "D4 periods in the store table",
            periods <= {DAY, NIGHT},
            "day, night",
            ", ".join(sorted(periods)),
        ),
    ]
