"""Which fee pays in which city, and how the effect of free delivery moved over time.

Three questions that the M4 readout left open:

1. What would each city earn at night if all of its users paid one fee?
2. How did conversion, orders and the loss per user move over the eight weeks?
3. What does a night order earn in each group, before the store cost?

The cities are projections. The figures over time were chosen after the results were
seen, so they describe and do not test. Everything returned is grouped, never one user.
"""

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from nightowl.answers import Inputs
from nightowl.experiment import ASSUMPTIONS, WEEKS, build_users
from nightowl.inference import mean_interval, regress, welch
from nightowl.metrics import per
from nightowl.model import EXPERIMENT_GROUPS, ModelError
from nightowl.unit_economics import Economics, night_orders

TODAY = "today's mix"
# The group that shows how users behave at each fee, and the fee it was given.
SCENARIOS = {"control": "everyone pays ₹25", "free_delivery": "everyone free"}
ASSIGNED_FEE = {"free_delivery": 0.0, "control": 25.0}
# The official result does not deduct refunds. The other two are the approved sensitivities.
VIEWS = {
    "official": "night_contribution",
    "after 22% of refunds": "night_contribution_after_22pct_refunds",
    "after all refunds": "night_contribution_after_100pct_refunds",
}

# Four cities at two fees make eight statements. Bonferroni: each range is widened so that
# all eight hold together at least 95 times in 100.
CITY_STATEMENTS = 8
ERROR_RATE = 0.05
CANNOT_TELL = "cannot tell"
CITY_ASSUMPTION = (
    "It also assumes that the users of a city who had this fee stand for all users of that "
    "city, and that users keep ordering in their own city, as all did in these eight weeks. The "
    "ranges cover only the chance in which users had each fee, not another season or a wrong "
    "assumption. This describes the eight weeks and is not a forecast."
)
CITY_NOTE = (
    "The statements about cities are the eight official results: four cities at two fees. Their "
    "widened ranges are meant to hold together. The views after refunds show how much depends on "
    "the cost of refunds. They are widened in the same way but are not among the eight."
)
FEES_NOTE = "Counts delivered orders, as everywhere in the results. A test covers cancelled orders."
ORDER_STATUS = "descriptive: only users who chose to order, so not an effect of the fee"

ORDERED = "ordered at night in the period"
HAD_ORDERED = "had ordered at night by the end of the period"
ORDERS = "night orders per user"
CONTRIBUTION = "night contribution per user, before store cost"
EARLY_HALF, LATE_HALF = "weeks 9 to 12", "weeks 13 to 16"
EVERY_WEEK = "weeks 9 to 16"
CHANGE = "change: weeks 13 to 16 minus weeks 9 to 12"
SPANS = {
    **{f"week {week}": [week] for week in WEEKS},
    EARLY_HALF: list(WEEKS)[:4],
    LATE_HALF: list(WEEKS)[4:],
    EVERY_WEEK: list(WEEKS),
}
POST_HOC = (
    "Descriptive and post hoc: these figures were chosen after the results had been seen. The "
    "ranges are ordinary 95% ranges, not widened for the number of figures. They are not tests."
)


def fee_users(inputs: Inputs, customers: pd.DataFrame) -> pd.DataFrame:
    """The user table of the experiment, with each user's night contribution in each week."""
    users = build_users(inputs, customers)
    night = night_orders(inputs.economics.orders)
    weekly = night.pivot_table(
        index="customer_id", columns="week", values="direct_contribution", aggfunc="sum"
    )
    found = weekly.reindex(index=users["customer_id"], columns=WEEKS).fillna(0.0)
    return users.assign(**{_earned(week): found[week].to_numpy() for week in WEEKS})


def calculate_fee_decision(users: pd.DataFrame, economics: Economics) -> dict[str, pd.DataFrame]:
    """Every output table, unrounded."""
    users = users.sort_values("customer_id", ignore_index=True)
    night = night_orders(economics.orders).merge(
        users[["customer_id", "experiment_group", "city"]],
        on="customer_id",
        how="left",
        suffixes=("", "_of_user"),
        validate="many_to_one",
    )
    fees = _fees(night)
    _stop_if_unusable(users, night, fees, economics.store_nights)
    store_cost = economics.store_nights.groupby("city")["store_cost"].sum()
    store_cost = store_cost.reindex(sorted(users["city"].unique()), fill_value=0.0)
    cities = _city_results(users, store_cost)
    mix = _city_mix(users)
    return {
        "city_results": cities,
        "city_mix": mix,
        "network": _network(users, cities, mix, float(store_cost.sum())),
        "fees": fees,
        "order_margin": _order_margin(night),
        "over_time": _over_time(users),
    }


def _earned(week: int) -> str:
    return f"night_contribution_week_{week}"


def _stop_if_unusable(
    users: pd.DataFrame, night: pd.DataFrame, fees: pd.DataFrame, store_nights: pd.DataFrame
) -> None:
    """A projection by city and fee only makes sense if these hold."""
    sizes = pd.crosstab(users["city"], users["experiment_group"])
    cities = sorted({*users["city"], *store_nights["city"]})
    sizes = sizes.reindex(index=cities, columns=EXPERIMENT_GROUPS, fill_value=0)
    small = sizes.index[(sizes < 2).any(axis=1)]
    if len(small):
        raise ModelError(f"{small[0]} has fewer than two users in a group")
    unknown = int(night["experiment_group"].isna().sum())
    if unknown:
        raise ModelError(f"{unknown} night order(s) of users outside the experiment")
    away = int((night["city"] != night["city_of_user"]).sum())
    if away:
        raise ModelError(f"{away} night order(s) outside the user's home city")
    other_fee = int((fees["night_orders"] - fees["at_assigned_fee"]).sum())
    if other_fee:
        raise ModelError(f"{other_fee} night order(s) at another fee than the assigned one")


# --- Cities ---------------------------------------------------------------------------


def _city_results(users: pd.DataFrame, store_cost: pd.Series) -> pd.DataFrame:
    """What each city earned, and what it would earn if all of its users had one fee."""
    rows = []
    for view, column in VIEWS.items():
        for city, cost in store_cost.items():
            here = users[users["city"] == city]
            rows.append(_observed(here, column, cost) | {"view": view, "city": city})
        for group, scenario in SCENARIOS.items():
            for city, cost in store_cost.items():
                here = users[users["city"] == city]
                sample = here[here["experiment_group"] == group]
                row = _projected(sample, column, len(here), cost)
                rows.append(row | {"view": view, "scenario": scenario, "city": city})
    first = ["view", "scenario", "city", "basis"]
    table = pd.DataFrame(rows)
    return table[[*first, *table.columns.difference(first, sort=False)]]


def _observed(users: pd.DataFrame, column: str, store_cost: float) -> dict[str, Any]:
    """The mix of the experiment, in which about half of the users paid nothing."""
    total = float(users[column].sum())
    missing = dict.fromkeys(("low", "high", "widened_low", "widened_high"), float("nan"))
    return {
        "scenario": TODAY,
        "basis": "observed",
        "city_users": len(users),
        "group_users": len(users),
        "night_orders": int(users["night_orders"].sum()),
        "contribution_per_user": total / len(users),
        "contribution": total,
        "night_store_cost": store_cost,
        "result": total - store_cost,
        **missing,
        "conclusion": "observed",
        "assumptions": None,
    }


def _projected(
    sample: pd.DataFrame, column: str, city_users: int, store_cost: float
) -> dict[str, Any]:
    """The average of the users who had this fee, for every user of the city."""
    values = sample[column].to_numpy(float)
    average = float(values.mean())
    low, high = mean_interval(values)
    freedom = len(values) - 1
    # Both ranges are the average plus or minus t errors. Only t differs, so the ratio of the
    # two t values turns the ordinary range into the widened one.
    each = 1 - ERROR_RATE / CITY_STATEMENTS / 2
    wider = stats.t.ppf(each, freedom) / stats.t.ppf(1 - ERROR_RATE / 2, freedom)

    def for_the_city(per_user: float) -> float:
        return float(per_user * city_users - store_cost)

    widened = [for_the_city(average + (end - average) * wider) for end in (low, high)]
    return {
        "basis": "projection",
        "city_users": city_users,
        "group_users": len(values),
        "night_orders": int(sample["night_orders"].sum()),
        "contribution_per_user": average,
        "contribution": average * city_users,
        "night_store_cost": store_cost,
        "result": for_the_city(average),
        "low": for_the_city(low),
        "high": for_the_city(high),
        "widened_low": widened[0],
        "widened_high": widened[1],
        "conclusion": money_word(*widened),
        "assumptions": f"{ASSUMPTIONS} {CITY_ASSUMPTION}",
    }


def money_word(low: float, high: float) -> str:
    """The only words for a projected result. A range that includes zero settles nothing."""
    if low > 0:
        return "earns money"
    return "loses money" if high < 0 else CANNOT_TELL


# --- Why the cities do not add up to the network projection ------------------------------


def _city_mix(users: pd.DataFrame) -> pd.DataFrame:
    """The part of the gap that comes from each city.

    The network projection of M4 multiplies a group's average by all users, so it counts the
    cities in the mix of that group. The city results count them in the mix of all users. A
    city with more users than the group's mix implies adds that many users' contribution.
    """
    sizes = users.groupby("city").size()
    rows = []
    for group, scenario in SCENARIOS.items():
        sample = users[users["experiment_group"] == group].groupby("city")["night_contribution"]
        at_group_mix = len(users) * sample.size() / sample.size().sum()
        rows.append(
            pd.DataFrame(
                {
                    "scenario": scenario,
                    "city": sizes.index,
                    "city_users": sizes.to_numpy(),
                    "users_at_group_mix": at_group_mix.to_numpy(),
                    "users_more": (sizes - at_group_mix).to_numpy(),
                    "contribution_per_user": sample.mean().to_numpy(),
                    "city_mix_term": ((sizes - at_group_mix) * sample.mean()).to_numpy(),
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def _network(
    users: pd.DataFrame, cities: pd.DataFrame, mix: pd.DataFrame, store_cost: float
) -> pd.DataFrame:
    """The four cities added up, beside the network projection worked out as in M4."""
    official = cities[cities["view"] == "official"]
    rows = []
    for group, scenario in SCENARIOS.items():
        average = users.loc[users["experiment_group"] == group, "night_contribution"].mean()
        added_up = official.loc[official["scenario"] == scenario, "result"].sum()
        network = average * len(users) - store_cost
        term = mix.loc[mix["scenario"] == scenario, "city_mix_term"].sum()
        rows.append(
            {
                "scenario": scenario,
                "sum_of_cities": added_up,
                "network_projection": network,
                "difference": added_up - network,
                "city_mix_term": term,
                "unexplained": added_up - network - term,
                "assumptions": ASSUMPTIONS,
            }
        )
    return pd.DataFrame(rows)


# --- The fee, and what one order earns -----------------------------------------------------


def _fees(night: pd.DataFrame) -> pd.DataFrame:
    """Did every delivered night order pay the fee of its user's group?"""
    as_assigned = night["delivery_fee"] == night["experiment_group"].map(ASSIGNED_FEE)
    by_group = as_assigned.groupby(night["experiment_group"]).agg(["size", "sum"])
    by_group = by_group.reindex(EXPERIMENT_GROUPS, fill_value=0)
    return pd.DataFrame(
        {
            "experiment_group": by_group.index,
            "assigned_fee": [ASSIGNED_FEE[group] for group in by_group.index],
            "night_orders": by_group["size"].to_numpy(),
            "at_assigned_fee": by_group["sum"].to_numpy(),
        }
    )


def _order_margin(night: pd.DataFrame) -> pd.DataFrame:
    """Contribution per night order, before the store cost.

    The store cost is shared by both groups and is never split between them. The two sets of
    orders come from people who chose to order, so the difference describes them. Orders of
    one user belong together, as for the average order value in M4.
    """
    orders = night.sort_values("order_id").assign(
        free=lambda table: (table["experiment_group"] == "free_delivery").astype("int64")
    )
    found = regress(orders, "direct_contribution", "free", [], cluster="customer_id")
    earned = orders.groupby("experiment_group")["direct_contribution"].agg(["size", "sum"])
    earned = earned.reindex(EXPERIMENT_GROUPS, fill_value=0)
    average = per(earned["sum"], earned["size"])
    free, control = EXPERIMENT_GROUPS
    return pd.DataFrame(
        [
            {
                "status": ORDER_STATUS,
                "free_orders": earned.loc[free, "size"],
                "control_orders": earned.loc[control, "size"],
                "free_value": average[free],
                "control_value": average[control],
                "difference": average[free] - average[control],
                "standard_error": found.standard_error,
                "degrees_of_freedom": found.degrees_of_freedom,
                "low": found.low,
                "high": found.high,
                "reading": _reading(found.low, found.high),
            }
        ]
    )


# --- Over time ------------------------------------------------------------------------------


def _amounts(users: pd.DataFrame, measure: str, weeks: list[int]) -> pd.Series:
    """One value for each assigned user. Someone who never ordered counts as 0.

    ORDERED and HAD_ORDERED are both "at least one order in these weeks". What makes the
    second one cumulative is that the caller passes every week so far.
    """
    if measure == CONTRIBUTION:
        return users[[_earned(week) for week in weeks]].sum(axis=1)
    orders = users[[f"night_orders_week_{week}" for week in weeks]].sum(axis=1)
    return orders.astype(float) if measure == ORDERS else (orders > 0).astype(float)


def _over_time(users: pd.DataFrame) -> pd.DataFrame:
    """Each measure in each week, in each half, overall, and how much it changed.

    ORDERED counts a user again in every week with an order. HAD_ORDERED counts a user from
    the week of the first night order on, so it can only rise.
    """
    free = (users["experiment_group"] == "free_delivery").to_numpy()
    rows = []
    for measure in (ORDERED, ORDERS, CONTRIBUTION):
        found = {period: _amounts(users, measure, weeks) for period, weeks in SPANS.items()}
        found[CHANGE] = found[LATE_HALF] - found[EARLY_HALF]
        rows += [_compare(measure, period, amount, free) for period, amount in found.items()]
    for week in WEEKS:
        so_far = _amounts(users, HAD_ORDERED, list(range(WEEKS.start, week + 1)))
        rows.append(_compare(HAD_ORDERED, f"week {week}", so_far, free))
    return pd.DataFrame(rows)


def _compare(measure: str, period: str, amount: pd.Series, free: np.ndarray) -> dict[str, Any]:
    """Both groups with their own 95% ranges, and the difference with its range (Welch)."""
    values = {"free": amount.to_numpy()[free], "control": amount.to_numpy()[~free]}
    row: dict[str, Any] = {"measure": measure, "period": period, "status": "descriptive, post hoc"}
    for name, group in values.items():
        low, high = mean_interval(group)
        row |= {
            f"{name}_users": len(group),
            f"{name}_total": float(group.sum()),
            f"{name}_value": float(group.mean()),
            f"{name}_low": low,
            f"{name}_high": high,
        }
    found = welch(values["free"], values["control"])
    return row | {
        "difference": found.difference,
        "standard_error": found.standard_error,
        "degrees_of_freedom": found.degrees_of_freedom,
        "low": found.low,
        "high": found.high,
        "reading": _reading(found.low, found.high),
    }


def _reading(low: float, high: float) -> str:
    """Where the range of the difference lies. Not a test result."""
    if low > 0:
        return "range above zero"
    return "range below zero" if high < 0 else CANNOT_TELL
