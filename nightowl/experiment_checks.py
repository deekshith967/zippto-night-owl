"""Checks E3, E4 and E5 from Part 9 of the M4 plan.

sql/checks/experiment.sql works out the user table and the group figures again. The
messages here count differences and name columns. They never show a user's row or ID.
"""

from pathlib import Path

import pandas as pd

from nightowl.answer_checks import open_database
from nightowl.config import SQL_DIR
from nightowl.economics_checks import check_targets
from nightowl.experiment import CLUSTERED, WEEK_COLUMNS, WEEKS
from nightowl.quality import CheckResult
from nightowl.targets import EXACT, Target

ONE_PAISA = 0.01
GROUP_TOLERANCE = 1e-6

# What SQL does not calculate: DuckDB has no t distribution, regression or bootstrap, and
# labels and sentences are not figures. Every other column of every table is compared.
PYTHON_ONLY = {
    "groups": [],
    "balance": ["test", "low", "high", "statistic", "df_terms", "df_residual", "p_value"],
    "effects": [
        *("role", "causal", "low", "high", "interval_method"),
        *("lift_low", "lift_high", "lift_method", "test", "p_value", "holm_p"),
        *("adjusted_difference", "adjusted_standard_error", "adjusted_low", "adjusted_high"),
        *("adjusted_p", "adjusted_method", "bootstrap_low", "bootstrap_high"),
        *("methods_disagree", "conclusion"),
    ],
    "weekly": ["low", "high", "lift_low", "lift_high"],
    "novelty": [
        *("low", "high", "p_value", "conclusion", "sentence"),
        *("lift_change_low", "lift_change_high"),
    ],
    "economics": ["money_result"],
    "projection": ["low", "high", "assumptions"],
}


def sql_results(raw_dir: Path, data_dir: Path, nights: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """The user table and every output table, calculated in SQL."""
    with open_database(raw_dir, data_dir, nights) as con:
        con.execute((SQL_DIR / "checks" / "experiment.sql").read_text(encoding="utf-8"))
        return {
            name: con.execute(f"SELECT * FROM sql_{name}").df() for name in ("users", *PYTHON_ONLY)
        }


def _none(check: str, count: int) -> CheckResult:
    """A check that passes when it finds nothing."""
    return CheckResult(check, count == 0, "0", str(count))


# --- E3: the user table against what M2 and M3 saved ----------------------------------


def check_totals(
    users: pd.DataFrame,
    tables: dict[str, pd.DataFrame],
    saved: dict[str, pd.DataFrame],
    question_12: pd.DataFrame,
) -> list[CheckResult]:
    """`saved` holds the M2 tables. `question_12` is the single row that M3 wrote."""
    added_up = users.select_dtypes("number").sum().to_frame().T
    groups = tables["groups"].set_index("experiment_group")
    effects = tables["effects"].set_index("metric")
    other_figures = _differences(_both_groups(groups, effects), question_12, GROUP_TOLERANCE)
    assigned = int(question_12["free_users"].iloc[0] + question_12["control_users"].iloc[0])
    return [
        CheckResult(
            "E3 number of users",
            users["customer_id"].nunique() == assigned,
            str(assigned),
            str(users["customer_id"].nunique()),
        ),
        _none("E3 users listed more than once", int(users["customer_id"].duplicated().sum())),
        _none("E3 blank values in the user table", int(users.isna().sum().sum())),
        *check_targets({"users": added_up}, _saved_totals(saved), label="E3"),
        CheckResult(
            "E3 figures that differ from question 12",
            not other_figures,
            "0",
            _listed(other_figures) or "0",
        ),
    ]


def _saved_totals(saved: dict[str, pd.DataFrame]) -> list[Target]:
    night = saved["night_total"].iloc[0]
    # M2 has no row for a period, or a week, without orders.
    day = saved["period"].set_index("period").reindex(["day"], fill_value=0).loc["day"]
    cancelled = saved["cancellations"].set_index("period")["cancelled_orders"]
    weeks = saved["night_by_week"].set_index("week")["orders"]
    figures = {
        "night_orders": (night["orders"], EXACT),
        "night_gmv": (night["gmv"], ONE_PAISA),
        "night_contribution": (night["direct_contribution"], ONE_PAISA),
        "night_refunds": (night["refund_amount"], ONE_PAISA),
        "day_orders": (day["orders"], EXACT),
        "day_contribution": (day["direct_contribution"], ONE_PAISA),
        "cancelled_night_orders": (cancelled.get("night", 0), EXACT),
        **{
            column: (weeks.get(week, 0), EXACT)
            for column, week in zip(WEEK_COLUMNS, WEEKS, strict=True)
        },
    }
    return [Target("users", {}, name, *figure) for name, figure in figures.items()]


def _both_groups(groups: pd.DataFrame, effects: pd.DataFrame) -> pd.DataFrame:
    """The experiment's figures, laid out like the answer to question 12."""
    primary = effects.loc["night_orders_per_user"]
    return pd.DataFrame(
        {
            "free_users": [groups.loc["free_delivery", "users"]],
            "free_night_orders": groups.loc["free_delivery", "night_orders"],
            "free_orders_per_user": primary["free_value"],
            "control_users": groups.loc["control", "users"],
            "control_night_orders": groups.loc["control", "night_orders"],
            "control_orders_per_user": primary["control_value"],
            "lift_pct": primary["lift_pct"],
        }
    )


# --- E4 and E5: Python against SQL ------------------------------------------------------


def compare_users(python: pd.DataFrame, sql: pd.DataFrame) -> list[CheckResult]:
    """E4: every column of every user. Money may differ by one paisa, nothing else at all."""
    same_users = "E4 users that differ between Python and SQL"
    same_values = "E4 values that differ between Python and SQL"
    if list(python) != list(sql):
        columns = ", ".join(sorted(set(python) ^ set(sql))) or "another order"
        return [CheckResult(same_values, False, "0", f"columns: {columns}")]
    unmatched = set(python["customer_id"]) ^ set(sql["customer_id"])
    repeated = python["customer_id"].duplicated().sum() + sql["customer_id"].duplicated().sum()
    if unmatched or repeated:
        return [_none(same_users, len(unmatched) + int(repeated))]
    mine, theirs = (table.sort_values("customer_id") for table in (python, sql))
    found = _differences(mine, theirs, ONE_PAISA)
    return [_none(same_users, 0), CheckResult(same_values, not found, "0", _listed(found) or "0")]


def compare_tables(
    python: dict[str, pd.DataFrame], sql: dict[str, pd.DataFrame]
) -> list[CheckResult]:
    """E5: one check for each output table, also one that SQL does not know. Rows are
    compared in order."""
    checks = []
    for name in {**PYTHON_ONLY, **python}:
        problem = _table_problem(name, python.get(name), sql.get(name))
        checks.append(
            CheckResult(f"E5 {name}: Python and SQL agree", not problem, "same", problem or "same")
        )
    return checks


def _table_problem(name: str, python: pd.DataFrame | None, sql: pd.DataFrame | None) -> str:
    if python is None or sql is None:
        return "the table is missing"
    mine = _covered_by_sql(name, python)
    if set(mine) != set(sql):
        return f"columns: {', '.join(sorted(set(mine) ^ set(sql)))}"
    if len(mine) != len(sql):
        return f"{len(mine)} and {len(sql)} rows"
    return _listed(_differences(mine, sql, GROUP_TOLERANCE))


def _covered_by_sql(name: str, table: pd.DataFrame) -> pd.DataFrame:
    """Without the columns, rows and cells that only Python can calculate."""
    covered = table.drop(columns=PYTHON_ONLY[name], errors="ignore")
    if name == "balance":
        return covered[~covered["variable"].str.startswith("joint test")]
    if name == "effects":
        # AOV's error comes from the clustered regression.
        by_regression = table["interval_method"] == CLUSTERED
        errors = ["standard_error", "degrees_of_freedom"]
        return covered.assign(**{column: covered[column].mask(by_regression) for column in errors})
    return covered


def _differences(mine: pd.DataFrame, theirs: pd.DataFrame, tolerance: float) -> dict[str, int]:
    """How many values differ in each column. An empty value matches only an empty value.

    The tolerance is far below 1, so counts must be equal.
    """
    found = {}
    for column in mine:
        value = mine[column].reset_index(drop=True)
        other = theirs[column].reset_index(drop=True)
        if pd.api.types.is_numeric_dtype(value) and pd.api.types.is_numeric_dtype(other):
            same = (value.astype("float64") - other.astype("float64")).abs() <= tolerance
        else:
            same = value.astype("object") == other.astype("object")
        different = int((~(same | (value.isna() & other.isna()))).sum())
        if different:
            found[column] = different
    return found


def _listed(found: dict[str, int]) -> str:
    return ", ".join(f"{count} in {column}" for column, count in found.items())
