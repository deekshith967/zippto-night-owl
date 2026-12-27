"""Bonus 1: do people who can order at night also order more during the day?

Two questions that must not be mixed up (section 9.1 of the design):

1. Randomised. Did *offering free night delivery* change day orders? Users were assigned at
   random, so this can be read as cause and effect, under the conditions of the M4 plan.
2. Descriptive. Did day orders of people who chose to order at night grow more than those of the
   others? They chose themselves, so this says who they are, not what ordering at night did.

Before launch there were no night orders, so orders before launch are all day orders. Both
periods last eight weeks.
"""

import pandas as pd

from nightowl.experiment import COVARIATES
from nightowl.inference import Estimate, regress, welch

EARLY, LATE = (9, 12), (13, 16)
# Night customers of weeks 9 to 12 are followed in weeks 13 to 16, so what they did first comes
# first. Counting both in the same weeks would mix up cause and result even more.
OUTCOMES = {
    "day_orders": "Day orders per user",
    "day_orders_early": "Day orders per user, weeks 9 to 12",
    "day_orders_late": "Day orders per user, weeks 13 to 16",
    "day_contribution": "Day contribution per user, before store costs (₹)",
}


def add_day_weeks(users: pd.DataFrame, orders: pd.DataFrame) -> pd.DataFrame:
    """The M4 table of users, with day orders and night orders split into two halves."""

    def count(period: str, weeks: tuple[int, int]) -> pd.Series:
        rows = orders[(orders["period"] == period) & orders["week"].between(*weeks)]
        found = users["customer_id"].map(rows.groupby("customer_id").size())
        return found.fillna(0).astype("int64")

    return users.assign(
        day_orders_early=count("day", EARLY),
        day_orders_late=count("day", LATE),
        night_early=(count("night", EARLY) > 0).astype("int64"),
        free=(users["experiment_group"] == "free_delivery").astype("int64"),
        change=users["day_orders"] - users["pre_orders"],
    )


def randomised(users: pd.DataFrame) -> pd.DataFrame:
    """Free delivery minus control for every assigned user, also those who never ordered."""
    rows = []
    for column, name in OUTCOMES.items():
        free, control = (users.loc[users["free"] == n, column].to_numpy(float) for n in (1, 0))
        adjusted = regress(users, column, "free", list(COVARIATES))
        rows.append(
            {
                "outcome": column,
                "name": name,
                "free": float(free.mean()),
                "control": float(control.mean()),
                **_shown(welch(free, control)),
                **_shown(adjusted, "adjusted_"),
            }
        )
    return pd.DataFrame(rows)


def descriptive(users: pd.DataFrame) -> pd.DataFrame:
    """Night customers against the others: before, after and the difference of the changes."""
    night, other = (users[users["any_night_order"] == n] for n in (1, 0))
    return pd.DataFrame(
        [
            {
                # Two decimals: exact averages would give away how many night customers there are.
                "night_before": round(float(night["pre_orders"].mean()), 2),
                "night_after": round(float(night["day_orders"].mean()), 2),
                "other_before": round(float(other["pre_orders"].mean()), 2),
                "other_after": round(float(other["day_orders"].mean()), 2),
                **_shown(welch(night["change"].to_numpy(float), other["change"].to_numpy(float))),
            }
        ]
    )


def followed(users: pd.DataFrame) -> pd.DataFrame:
    """Night customers of weeks 9 to 12, compared with alike users in weeks 13 to 16."""
    found = regress(users, "day_orders_late", "night_early", list(COVARIATES))
    others = users.loc[users["night_early"] == 0, "day_orders_late"]
    return pd.DataFrame([{"other_average": round(float(others.mean()), 2), **_shown(found)}])


def calculate(users: pd.DataFrame, orders: pd.DataFrame) -> dict[str, pd.DataFrame]:
    table = add_day_weeks(users, orders)
    return {
        "randomised": randomised(table),
        "descriptive": descriptive(table),
        "followed": followed(table),
    }


def _shown(found: Estimate, prefix: str = "") -> dict[str, float]:
    return {
        f"{prefix}difference": found.difference,
        f"{prefix}low": found.low,
        f"{prefix}high": found.high,
        f"{prefix}p_value": found.p_value,
    }
