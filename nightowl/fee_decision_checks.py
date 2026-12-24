"""Checks of the fee decision: against SQL, and against what M2 and M4 saved.

Messages count differences and name columns. They never show a user's row or ID.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from nightowl.answer_checks import open_database
from nightowl.config import SQL_DIR
from nightowl.economics_checks import check_targets
from nightowl.experiment import WEEKS
from nightowl.fee_decision import (
    CHANGE,
    CITY_STATEMENTS,
    CONTRIBUTION,
    EARLY_HALF,
    EVERY_WEEK,
    HAD_ORDERED,
    LATE_HALF,
    ORDERED,
    ORDERS,
    SCENARIOS,
    TODAY,
)
from nightowl.quality import CheckResult
from nightowl.targets import EXACT, Target

ONE_PAISA = 0.01
# Counts, money and rates alike. Far below one order, one paisa and any digit we show.
TOLERANCE = 1e-6
# SQL has no t distribution. Its series for the ends of a range needs this many users.
FEWEST_FOR_SQL = 201

KEYS = {
    "city_results": ["view", "scenario", "city"],
    "city_mix": ["scenario", "city"],
    "network": ["scenario"],
    "fees": ["experiment_group"],
    "order_margin": [],
    "over_time": ["measure", "period"],
}
# Fixed sentences and words that follow from the ends of a range.
PYTHON_ONLY = {
    "city_results": ["assumptions"],
    "network": ["assumptions"],
    "order_margin": ["status", "reading"],
    "over_time": ["status", "reading"],
}


def sql_tables(raw_dir: Path, nights: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """Every output table, calculated in SQL from the supplied files alone."""
    with open_database(raw_dir, nights) as con:
        con.execute((SQL_DIR / "checks" / "fee_decision.sql").read_text(encoding="utf-8"))
        return {name: con.execute(f"SELECT * FROM sql_{name}").df() for name in KEYS}


# --- Python against SQL -------------------------------------------------------------------


def compare_with_sql(
    python: dict[str, pd.DataFrame], sql: dict[str, pd.DataFrame]
) -> list[CheckResult]:
    """F5: one check for each table. Every cell that SQL can calculate must agree."""
    checks = []
    for name in {**KEYS, **python}:
        problem = _problem(name, python.get(name), sql.get(name))
        actual = problem or f"same{_left_out(python[name])}"
        checks.append(CheckResult(f"F5 {name}: Python and SQL agree", not problem, "same", actual))
    return checks


def check_coverage(tables: dict[str, pd.DataFrame]) -> list[CheckResult]:
    """F5: every group is large enough for SQL to check its range, and the ranges of the cities
    were widened for as many statements as there are."""
    cities, over_time = tables["city_results"], tables["over_time"]
    # The range of an order's margin rests on the users who ordered. If it is missing, so is
    # `smallest`, and the check fails.
    who_ordered = tables["order_margin"]["degrees_of_freedom"] + 1
    groups = [cities["group_users"], over_time["free_users"], over_time["control_users"]]
    smallest = float(np.min(np.concatenate([*groups, who_ordered])))
    official = cities[(cities["view"] == "official") & (cities["basis"] == "projection")]
    return [
        CheckResult(
            "F5 smallest group behind a range",
            smallest >= FEWEST_FOR_SQL,
            f"at least {FEWEST_FOR_SQL}",
            f"{smallest:.0f}",
        ),
        CheckResult(
            "F5 official statements about cities",
            len(official) == CITY_STATEMENTS,
            str(CITY_STATEMENTS),
            str(len(official)),
        ),
    ]


def _problem(name: str, python: pd.DataFrame | None, sql: pd.DataFrame | None) -> str:
    if python is None or sql is None or name not in KEYS:
        return "the table is missing"
    mine = python.drop(columns=PYTHON_ONLY.get(name, []))
    if set(mine) != set(sql):
        return f"columns: {', '.join(sorted(set(mine) ^ set(sql)))}"
    if len(mine) != len(sql):
        return f"{len(mine)} and {len(sql)} rows"
    keys = KEYS[name]
    if keys:
        mine, sql = (table.sort_values(keys, ignore_index=True) for table in (mine, sql))
    found = [column for column in mine if not _same(mine, sql, column)]
    return f"different: {', '.join(found)}" if found else ""


def _same(mine: pd.DataFrame, theirs: pd.DataFrame, column: str) -> bool:
    if not pd.api.types.is_numeric_dtype(mine[column]):
        covered = _enough_users(mine) if column == "conclusion" else np.full(len(mine), True)
        return bool((mine[column].eq(theirs[column]) | ~covered).all())
    covered = _enough_users(mine) if column.endswith(("low", "high")) else np.full(len(mine), True)
    value, other = (table[column].to_numpy(float) for table in (mine, theirs))
    return np.allclose(value[covered], other[covered], rtol=0, atol=TOLERANCE, equal_nan=True)


def _left_out(table: pd.DataFrame) -> str:
    """Says how many rows were compared without the ends of their ranges, if any."""
    if not any(column.endswith(("low", "high")) for column in table):
        return ""
    rows = int((~_enough_users(table)).sum())
    return f", but for {rows} of {len(table)} rows without the ends of ranges" if rows else ""


def _enough_users(table: pd.DataFrame) -> np.ndarray:
    """The rows in which SQL can work out the ends of every range."""
    for columns in (["group_users"], ["free_users", "control_users"]):
        if set(columns) <= set(table):
            return (table[columns].min(axis=1) >= FEWEST_FOR_SQL).to_numpy()
    return (table["degrees_of_freedom"] >= FEWEST_FOR_SQL - 1).to_numpy()


# --- Against the approved results of M2 and M4 ------------------------------------------------


def check_saved(
    tables: dict[str, pd.DataFrame],
    economics: dict[str, pd.DataFrame],
    experiment: dict[str, pd.DataFrame],
) -> list[CheckResult]:
    """F2 to F4. `economics` and `experiment` are the tables in the saved M2 and M4 files."""
    return [
        *check_targets(tables, _m2_cities(economics["night_by_city"]), label="F2"),
        _close(
            "F2 store cost of the cities against the M2 total",
            tables["city_results"]
            .query("view == 'official' and scenario == @TODAY")["night_store_cost"]
            .sum(),
            float(economics["night_total"]["store_cost"].iloc[0]),
        ),
        *check_targets(tables, _m4_network(experiment["projection"]), label="F3"),
        *[
            _close(f"F3 {row.scenario}: gap left after the city mix", row.unexplained, 0.0)
            for row in tables["network"].itertuples()
        ],
        *check_targets(tables, _m4_effects(experiment), label="F4"),
        *check_targets(tables, _m4_orders(experiment), label="F4"),
        *[
            _close(
                f"F4 {row.experiment_group}: highest fee",
                row.highest_night_fee,
                row.lowest_night_fee,
            )
            for row in experiment["groups"].itertuples()
        ],
    ]


def _close(check: str, actual: float, expected: float) -> CheckResult:
    return CheckResult(
        check, bool(abs(actual - expected) <= ONE_PAISA), f"{expected:.4f}", f"{actual:.4f}"
    )


def _m2_cities(saved: pd.DataFrame) -> list[Target]:
    """Today's mix is the approved M2 result of each city, in all three refund views."""
    columns = {
        "official": "margin",
        "after 22% of refunds": "margin_after_22pct_refunds",
        "after all refunds": "margin_after_100pct_refunds",
    }
    targets = []
    for view, column in columns.items():
        for row in saved.to_dict("records"):
            where = {"view": view, "scenario": TODAY, "city": row["city"]}
            targets += [
                Target("city_results", where, "result", row[column], ONE_PAISA),
                Target("city_results", where, "night_store_cost", row["store_cost"], ONE_PAISA),
                Target("city_results", where, "night_orders", row["orders"], EXACT),
            ]
    return targets


def _m4_network(saved: pd.DataFrame) -> list[Target]:
    results = saved.set_index("experiment_group")["network_result"]
    return [
        Target("network", {"scenario": name}, "network_projection", results[group], ONE_PAISA)
        for group, name in SCENARIOS.items()
    ]


def _m4_effects(saved: dict[str, pd.DataFrame]) -> list[Target]:
    """The figures that M4 also has: eight weeks together, orders by week, and the fade."""
    effects = saved["effects"].set_index("metric")
    weekly = saved["weekly"].set_index("week")
    fade = saved["novelty"].iloc[0]
    last = f"week {WEEKS[-1]}"

    def same(measure: str, period: str, row: pd.Series) -> list[Target]:
        where = {"measure": measure, "period": period}
        columns = ("difference", "standard_error", "low", "high")
        return [Target("over_time", where, name, row[name], TOLERANCE) for name in columns]

    half_values = {
        ("free_value", EARLY_HALF): fade["free_early_per_user"],
        ("control_value", EARLY_HALF): fade["control_early_per_user"],
        ("free_value", LATE_HALF): fade["free_late_per_user"],
        ("control_value", LATE_HALF): fade["control_late_per_user"],
        # M4 takes early minus late, so the change has the other sign here.
        ("difference", CHANGE): -fade["difference"],
        ("low", CHANGE): -fade["high"],
        ("high", CHANGE): -fade["low"],
    }
    return [
        *same(ORDERS, EVERY_WEEK, effects.loc["night_orders_per_user"]),
        *same(CONTRIBUTION, EVERY_WEEK, effects.loc["night_contribution_per_user"]),
        *same(ORDERED, EVERY_WEEK, effects.loc["night_order_incidence"]),
        *same(HAD_ORDERED, last, effects.loc["night_order_incidence"]),
        *[t for week in WEEKS for t in same(ORDERS, f"week {week}", weekly.loc[week])],
        *[
            Target("over_time", {"measure": ORDERS, "period": period}, column, value, TOLERANCE)
            for (column, period), value in half_values.items()
        ],
    ]


def _m4_orders(saved: dict[str, pd.DataFrame]) -> list[Target]:
    """The orders of each group, the fee they paid, and what one of them earned."""
    groups = saved["groups"].set_index("experiment_group")
    earned = saved["effects"].set_index("metric").loc["night_contribution_per_user"]
    targets = []
    for group, name in (("free_delivery", "free"), ("control", "control")):
        orders, where = groups.loc[group, "night_orders"], {"experiment_group": group}
        margin = earned[f"{name}_numerator"] / orders
        targets += [
            Target("fees", where, "night_orders", orders, EXACT),
            Target("fees", where, "assigned_fee", groups.loc[group, "lowest_night_fee"], EXACT),
            Target("order_margin", {}, f"{name}_value", margin, TOLERANCE),
        ]
    return targets
