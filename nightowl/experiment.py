"""The experiment: what free night delivery did, against the ₹25 fee (the M4 plan).

One row for each assigned user, including those who never ordered. The user table
exists only in memory. Everything returned by `calculate_experiment` is grouped.

The experiment tests the price of night delivery. Both groups could order at night,
so it says nothing about launching night delivery itself.
"""

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from nightowl.answers import Inputs
from nightowl.config import CITY_MAP, NIGHT_LAUNCH
from nightowl.inference import (
    EMPTY,
    Estimate,
    chi_square_p,
    holm,
    joint_test,
    lift_change_interval,
    mean_interval,
    ratio_intervals,
    regress,
    resample_totals,
    standardised_difference,
    two_proportion_p,
    welch,
)
from nightowl.metrics import EXPERIMENT_RATIOS, lift_pct, per
from nightowl.model import EXPERIMENT_GROUPS, ModelError, read_groups
from nightowl.unit_economics import night_orders

DRAWS = 5_000
SEED = 20260928
SIGNIFICANCE = 0.05
# The search for IDs in the output looks for this format, so no other may be used.
CUSTOMER_ID = r"C[0-9]{6}"

# The only variables that may enter an adjusted estimate. All were fixed before launch:
# anything later could itself be changed by the fee.
COVARIATES = ("city", "tenure_days", "pre_orders", "any_pre_order")
WEEKS = range(9, 17)
WEEK_COLUMNS = [f"night_orders_week_{week}" for week in WEEKS]
EARLY, LATE = WEEK_COLUMNS[:4], WEEK_COLUMNS[4:]

WELCH = "Welch"
CLUSTERED = "regression clustered by user"
BOOTSTRAP = "bootstrap of users"
TWO_PROPORTIONS = "two-proportion z"
HC2 = "regression with HC2 errors"

NO_FADE = "No fade was shown by this test."
# Stands beside every projected figure, wherever it is shown.
ASSUMPTIONS = (
    "Projection, not a measured effect. It assumes no interference between the groups, "
    "enough store and rider capacity for the orders, and unchanged fixed costs."
)


@dataclass(frozen=True)
class Metric:
    """How one metric is estimated and worded. EXPERIMENT_RATIOS says what it divides."""

    name: str
    role: str  # primary, secondary (tested, with Holm), supporting or descriptive
    causal: bool  # False if it compares only people who chose to order
    method: str  # of the 95% interval of the difference
    test: str | None = None
    adjusted: bool = True


METRICS = (
    Metric("night_orders_per_user", "primary", True, WELCH, WELCH),
    Metric("night_order_incidence", "secondary", True, WELCH, TWO_PROPORTIONS),
    Metric("night_contribution_per_user", "secondary", True, WELCH, WELCH),
    Metric("night_gmv_per_order", "secondary", False, CLUSTERED, CLUSTERED),
    Metric("night_orders_per_night_customer", "descriptive", False, BOOTSTRAP, adjusted=False),
    Metric("all_contribution_per_user", "supporting", True, WELCH),
    Metric("night_contribution_after_22pct_refunds_per_user", "supporting", True, WELCH),
    Metric("night_contribution_after_100pct_refunds_per_user", "supporting", True, WELCH),
    Metric("night_orders_placed_per_user", "supporting", True, WELCH),
)


# --- One row for each user ------------------------------------------------------------


def read_customers(raw_dir: Path) -> pd.DataFrame:
    """Both customer files joined. Stops if any user cannot be used as assigned.

    Errors count the customers with a problem. They never name one.
    """
    groups = read_groups(raw_dir)  # checks for repeated customers and unknown groups
    assigned = _read_text(raw_dir / "experiment_assignment.csv").set_index("customer_id")
    people = _read_text(raw_dir / "customers.csv")
    if people["customer_id"].duplicated().any():
        raise ModelError("customers.csv lists a customer more than once")
    only_one = set(people["customer_id"]) ^ set(groups["customer_id"])
    if only_one:
        raise ModelError(f"{len(only_one)} customer(s) are in only one of the two customer files")

    customers = people.merge(groups, on="customer_id", validate="one_to_one").assign(
        assigned_at=lambda table: _dates(table["customer_id"].map(assigned["assigned_at"])),
        signup_date=lambda table: _dates(table["signup_date"]),
    )
    # A date that is blank or malformed is missing, so "not" makes it a problem too.
    for problem, count in {
        "have an unexpected ID": (~customers["customer_id"].str.fullmatch(CUSTOMER_ID)).sum(),
        "were not assigned on launch day": (~(customers["assigned_at"] == NIGHT_LAUNCH)).sum(),
        "had not signed up before launch": (~(customers["signup_date"] < NIGHT_LAUNCH)).sum(),
        "have an unknown city": (~customers["city"].isin(set(CITY_MAP.values()))).sum(),
    }.items():
        if count:
            raise ModelError(f"{count} customer(s) {problem}")
    return customers


def _read_text(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _dates(text: pd.Series) -> pd.Series:
    return pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")


def build_users(inputs: Inputs, customers: pd.DataFrame) -> pd.DataFrame:
    """One row for each assigned user. Someone without orders counts as 0, not as missing."""
    # Sorting first means that the order of rows in a file cannot change a result.
    orders = inputs.economics.orders.sort_values("order_id")
    users = customers.sort_values("customer_id", ignore_index=True)
    before = orders[~orders["since_launch"]]
    night = night_orders(orders)
    day = orders[orders["since_launch"] & (orders["period"] == "day")]

    def count(rows: pd.DataFrame) -> pd.Series:
        found = users["customer_id"].map(rows.groupby("customer_id").size())
        return found.fillna(0).astype("int64")

    def total(rows: pd.DataFrame, column: str) -> pd.Series:
        found = users["customer_id"].map(rows.groupby("customer_id")[column].sum())
        return found.fillna(0.0)

    pre_orders, orders_at_night = count(before), count(night)
    contribution = total(night, "direct_contribution")
    refunds = total(night, "refund_amount")
    day_contribution = total(day, "direct_contribution")
    cancelled = count(_cancelled_at_night(inputs))
    return pd.DataFrame(
        {
            "customer_id": users["customer_id"],
            "experiment_group": users["experiment_group"],
            "city": users["city"],
            "tenure_days": (NIGHT_LAUNCH - users["signup_date"]).dt.days,
            "pre_orders": pre_orders,
            "any_pre_order": (pre_orders > 0).astype("int64"),
            "pre_gmv": total(before, "gmv"),
            "night_orders": orders_at_night,
            "any_night_order": (orders_at_night > 0).astype("int64"),
            "night_gmv": total(night, "gmv"),
            "night_contribution": contribution,
            "night_refunds": refunds,
            "night_contribution_after_22pct_refunds": (
                contribution - inputs.economics.costs.goods_margin * refunds
            ),
            "night_contribution_after_100pct_refunds": contribution - refunds,
            "day_orders": count(day),
            "day_contribution": day_contribution,
            "all_contribution": contribution + day_contribution,
            "cancelled_night_orders": cancelled,
            "night_orders_placed": orders_at_night + cancelled,
            **{
                column: count(night[night["week"] == week])
                for column, week in zip(WEEK_COLUMNS, WEEKS, strict=True)
            },
        }
    )


def _cancelled_at_night(inputs: Inputs) -> pd.DataFrame:
    """Cancelled night orders since launch, with their customer looked up in the raw rows."""
    cancelled = inputs.economics.cancelled
    wanted = cancelled[cancelled["since_launch"] & (cancelled["period"] == "night")]
    # Copies of an order name the same customer, which the cleaning command checks.
    customer = inputs.raw.drop_duplicates("order_id").set_index("order_id")["customer_id"]
    return wanted.assign(customer_id=wanted["order_id"].map(customer))


# --- Every result ---------------------------------------------------------------------


@dataclass(frozen=True)
class Groups:
    """The two groups, prepared once for every table."""

    users: pd.DataFrame  # sorted by customer, with `free` (1 or 0) and `users` (always 1)
    night: pd.DataFrame  # one row for each night order, with its user's columns
    totals: pd.DataFrame  # one row for each group: every measure added up
    draws: dict[str, pd.DataFrame]  # for each group, the same totals in every resample

    def values(self, column: str) -> tuple[np.ndarray, np.ndarray]:
        """One value for each user: free delivery first, then control."""
        free = self.users["free"] == 1
        return self.users.loc[free, column].to_numpy(), self.users.loc[~free, column].to_numpy()

    def drawn(self, numerator: str, denominator: str) -> list[np.ndarray]:
        """One total for each resample, in the order that `ratio_intervals` takes them."""
        return [
            self.draws[group][name].to_numpy()
            for group in EXPERIMENT_GROUPS
            for name in (numerator, denominator)
        ]


def calculate_experiment(
    users: pd.DataFrame,
    night: pd.DataFrame,
    total_store_cost: float,
    draws: int = DRAWS,
    seed: int = SEED,
) -> dict[str, pd.DataFrame]:
    """Every output table. Grouped figures only, unrounded.

    `night` holds the night orders since launch, one row each.
    """
    groups = _prepare(users, night, draws, seed)
    effects = _effects(groups)
    return {
        "groups": _groups(groups),
        "balance": _balance(groups),
        "effects": effects,
        "weekly": _weekly(groups),
        "novelty": _novelty(groups),
        "economics": _economics(groups, effects),
        "projection": _projection(groups, total_store_cost),
    }


def _prepare(users: pd.DataFrame, night: pd.DataFrame, draws: int, seed: int) -> Groups:
    users = users.sort_values("customer_id", ignore_index=True)
    users = users.assign(
        users=1,
        free=(users["experiment_group"] == "free_delivery").astype("int64"),
        early_orders=users[EARLY].sum(axis=1),
        late_orders=users[LATE].sum(axis=1),
    )
    ratios = {name for ratio in EXPERIMENT_RATIOS.values() for name in ratio}
    measures = sorted(ratios) + WEEK_COLUMNS + ["early_orders", "late_orders"]
    # Free delivery is drawn first. Every measure uses the same draws.
    rng = np.random.default_rng(seed)
    resampled = {}
    for group in EXPERIMENT_GROUPS:
        values = users.loc[users["experiment_group"] == group, measures].to_numpy(float)
        resampled[group] = pd.DataFrame(resample_totals(values, draws, rng), columns=measures)
    orders = night.sort_values("order_id")[["customer_id", "gmv", "delivery_fee"]]
    of_the_user = users[["customer_id", "experiment_group", "free", *COVARIATES]]
    totals = users.groupby("experiment_group")[measures].sum()
    return Groups(
        users=users,
        night=orders.merge(of_the_user, on="customer_id", validate="many_to_one"),
        totals=totals.reindex(EXPERIMENT_GROUPS),
        draws=resampled,
    )


def _groups(groups: Groups) -> pd.DataFrame:
    totals = groups.totals
    fees = groups.night.groupby("experiment_group")["delivery_fee"]
    return pd.DataFrame(
        {
            "experiment_group": totals.index,
            "users": totals["users"].to_numpy(),
            "night_orders": totals["night_orders"].to_numpy(),
            "night_customers": totals["any_night_order"].to_numpy(),
            "night_contribution": totals["night_contribution"].to_numpy(),
            "all_contribution": totals["all_contribution"].to_numpy(),
            "lowest_night_fee": fees.min().reindex(totals.index).to_numpy(),
            "highest_night_fee": fees.max().reindex(totals.index).to_numpy(),
        }
    )


# --- Were the groups alike before launch? ---------------------------------------------


def _balance(groups: Groups) -> pd.DataFrame:
    users = groups.users
    sizes = [len(part) for part in groups.values("users")]
    by_city = pd.crosstab(users["free"], users["city"])
    rows: list[dict[str, Any]] = [
        {
            "variable": "users",
            "test": "chi-square, equal split",
            "free": sizes[0],
            "control": sizes[1],
            "p_value": chi_square_p(np.array(sizes)),
        },
        {"variable": "city", "test": "chi-square", "p_value": chi_square_p(by_city.to_numpy())},
    ]
    for city in by_city:
        shares = [part == city for part in groups.values("city")]
        rows.append({"variable": f"city: {city}", "test": None, **_two_means(*shares)})
    for name in ("tenure_days", "any_pre_order", "pre_orders", "pre_gmv"):
        free, control = groups.values(name)
        found = welch(free, control)
        rows.append(
            {
                "variable": name,
                "test": WELCH,
                **_two_means(free, control),
                "standard_error": found.standard_error,
                "low": found.low,
                "high": found.high,
                "p_value": found.p_value,
            }
        )
    for name, robust in (("HC2 robust", True), ("classic F", False)):
        test = joint_test(users, "free", list(COVARIATES), robust=robust)
        rows.append({"variable": f"joint test, {name}", "test": f"F, {name}", **test._asdict()})
    columns = [
        *("variable", "test", "free", "control", "difference", "standardised_difference"),
        *("standard_error", "low", "high", "statistic", "df_terms", "df_residual", "p_value"),
    ]
    return pd.DataFrame(rows, columns=columns)


def _two_means(free: np.ndarray, control: np.ndarray) -> dict[str, float]:
    return {
        "free": float(free.mean()),
        "control": float(control.mean()),
        "difference": float(free.mean() - control.mean()),
        "standardised_difference": standardised_difference(free, control),
    }


# --- Effects --------------------------------------------------------------------------


def _effects(groups: Groups) -> pd.DataFrame:
    """One row for each metric. Conclusions come last, because they need every test."""
    rows = [_effect(metric, groups) for metric in METRICS]
    secondary = [row for row in rows if row["role"] == "secondary"]
    corrected = holm([row["p_value"] for row in secondary])
    holm_p = {row["metric"]: p for row, p in zip(secondary, corrected, strict=True)}
    # The secondary metrics count only if the primary one is significant. That means its own
    # unadjusted test, even if the adjusted estimate makes the conclusion "unsettled".
    primary_found = any(row["role"] == "primary" and _excludes_zero(_ends(row)) for row in rows)
    return pd.DataFrame(
        [
            {
                **row,
                "holm_p": holm_p.get(row["metric"], math.nan),
                "conclusion": conclude(
                    role=row["role"],
                    causal=row["causal"],
                    interval=_ends(row),
                    confirmed=primary_found and holm_p.get(row["metric"], 1) < SIGNIFICANCE,
                    unsettled=adjusted_disagrees(
                        row["difference"],
                        _ends(row),
                        row["adjusted_difference"],
                        (row["adjusted_low"], row["adjusted_high"]),
                    ),
                ),
            }
            for row in rows
        ]
    )


def _ends(row: dict[str, Any]) -> tuple[float, float]:
    return row["low"], row["high"]


def _effect(metric: Metric, groups: Groups) -> dict[str, Any]:
    numerator, denominator = EXPERIMENT_RATIOS[metric.name]
    totals = groups.totals
    value = per(totals[numerator], totals[denominator])
    free, control = value["free_delivery"], value["control"]
    resampled = ratio_intervals(*groups.drawn(numerator, denominator))
    bootstrap = (resampled.difference_low, resampled.difference_high)

    estimate = _estimate(metric, numerator, groups)
    interval = bootstrap if metric.method == BOOTSTRAP else (estimate.low, estimate.high)
    adjusted = _adjusted(metric, numerator, groups)
    is_clustered = metric.method == CLUSTERED
    return {
        "metric": metric.name,
        "role": metric.role,
        "causal": metric.causal,
        "free_numerator": totals.loc["free_delivery", numerator],
        "free_denominator": totals.loc["free_delivery", denominator],
        "free_value": free,
        "control_numerator": totals.loc["control", numerator],
        "control_denominator": totals.loc["control", denominator],
        "control_value": control,
        "difference": free - control,
        "standard_error": estimate.standard_error,
        "degrees_of_freedom": estimate.degrees_of_freedom,
        "low": interval[0],
        "high": interval[1],
        "interval_method": metric.method,
        "lift_pct": _lift(free, control),
        "lift_low": resampled.lift_low,
        "lift_high": resampled.lift_high,
        "lift_method": BOOTSTRAP,
        "test": metric.test,
        "p_value": _p_value(metric, numerator, estimate, groups),
        "adjusted_difference": adjusted.difference,
        "adjusted_standard_error": adjusted.standard_error,
        "adjusted_low": adjusted.low,
        "adjusted_high": adjusted.high,
        "adjusted_p": adjusted.p_value if metric.test else math.nan,
        "adjusted_method": (CLUSTERED if is_clustered else HC2) if metric.adjusted else None,
        "bootstrap_low": bootstrap[0] if is_clustered else math.nan,
        "bootstrap_high": bootstrap[1] if is_clustered else math.nan,
        "methods_disagree": methods_disagree(interval, bootstrap) if is_clustered else None,
    }


def _estimate(metric: Metric, numerator: str, groups: Groups) -> Estimate:
    """The unadjusted estimate. A bootstrap metric has no standard error of its own.

    AOV is the only clustered metric, so its regression names its column directly.
    """
    if metric.method == WELCH:
        return welch(*groups.values(numerator))
    if metric.method == CLUSTERED:
        return regress(groups.night, "gmv", "free", [], cluster="customer_id")
    return EMPTY


def _adjusted(metric: Metric, numerator: str, groups: Groups) -> Estimate:
    if not metric.adjusted:
        return EMPTY
    if metric.method == CLUSTERED:
        return regress(groups.night, "gmv", "free", list(COVARIATES), cluster="customer_id")
    return regress(groups.users, numerator, "free", list(COVARIATES))


def _p_value(metric: Metric, numerator: str, estimate: Estimate, groups: Groups) -> float:
    if metric.test is None:
        return math.nan
    if metric.test == TWO_PROPORTIONS:
        free, control = groups.values(numerator)
        return two_proportion_p(free.sum(), len(free), control.sum(), len(control))
    return estimate.p_value


def _lift(free: float, control: float) -> float:
    return float(lift_pct(pd.Series([free]), pd.Series([control])).iloc[0])


# --- Wording, fixed before the results (Part 7 of the plan) ---------------------------


def _excludes_zero(interval: tuple[float, float]) -> bool:
    low, high = interval
    return bool(low > 0 or high < 0)


def conclude(
    *, role: str, causal: bool, interval: tuple[float, float], confirmed: bool, unsettled: bool
) -> str | None:
    """The word that the readout, dashboard and memo may use. Never "no effect".

    `confirmed` is only for secondary metrics: the primary metric and Holm both agree.
    """
    if np.isnan(interval).any():
        return None
    if unsettled:
        return "unsettled"
    if role == "supporting":
        return "estimate only"
    if not _excludes_zero(interval):
        return "not shown"
    if role == "secondary" and not confirmed:
        return "suggestive"
    up, down = ("raised", "lowered") if causal else ("higher", "lower")
    return up if interval[0] > 0 else down


def adjusted_disagrees(
    difference: float,
    interval: tuple[float, float],
    adjusted: float,
    adjusted_interval: tuple[float, float],
) -> bool:
    """The adjusted estimate has the other sign, or only one interval includes zero."""
    if np.isnan([*interval, *adjusted_interval]).any():
        return False  # there is nothing to compare
    other_sign = difference * adjusted < 0
    return bool(other_sign or _excludes_zero(interval) != _excludes_zero(adjusted_interval))


def methods_disagree(clustered: tuple[float, float], bootstrap: tuple[float, float]) -> bool | None:
    """For AOV: exactly one of the two intervals excludes zero."""
    if np.isnan([*clustered, *bootstrap]).any():
        return None
    return _excludes_zero(clustered) != _excludes_zero(bootstrap)


def money_result(night_difference: float, all_orders: tuple[float, float]) -> str | None:
    """Night contribution decides. All orders, day and night, can only overturn it."""
    if np.isnan([night_difference, *all_orders]).any():
        return None
    if not _excludes_zero(all_orders):
        return "too imprecise"
    same_side = night_difference * all_orders[0] > 0
    return "agrees" if same_side else "not settled"


def fade_sentence(
    difference: float, interval: tuple[float, float]
) -> tuple[str | None, str | None]:
    """The conclusion of the planned fade test, and its sentence.

    `difference` is the early effect minus the late one. The words assume that the effect
    itself is above zero, as the lift known before the plan was.
    """
    if np.isnan(interval).any():
        return None, None
    if not _excludes_zero(interval):
        return "not shown", NO_FADE
    word = "shrank" if difference > 0 else "grew"
    low, high = sorted(abs(end) for end in interval)
    return word, (
        f"The effect {word} by {abs(difference):.4f} orders per user between the two halves "
        f"({low:.4f} to {high:.4f})."
    )


# --- Weeks and novelty ----------------------------------------------------------------


def _weekly(groups: Groups) -> pd.DataFrame:
    """Night orders per assigned user in each week. No week is tested on its own."""
    rows = []
    for week, column in zip(WEEKS, WEEK_COLUMNS, strict=True):
        free, control = groups.values(column)
        found = welch(free, control)
        lift = ratio_intervals(*groups.drawn(column, "users"))
        rows.append(
            {
                "week": week,
                "free_orders": free.sum(),
                "control_orders": control.sum(),
                "free_per_user": free.mean(),
                "control_per_user": control.mean(),
                "difference": found.difference,
                "standard_error": found.standard_error,
                "degrees_of_freedom": found.degrees_of_freedom,
                "low": found.low,
                "high": found.high,
                "lift_pct": _lift(free.mean(), control.mean()),
                "lift_low": lift.lift_low,
                "lift_high": lift.lift_high,
            }
        )
    return pd.DataFrame(rows)


def _novelty(groups: Groups) -> pd.DataFrame:
    """The planned test: weeks 9 to 12 minus weeks 13 to 16, compared between the groups.

    Above zero means that the effect shrank. The change in % lift stands beside it.
    """
    early, late = groups.values("early_orders"), groups.values("late_orders")
    found = welch(early[0] - late[0], early[1] - late[1])
    conclusion, sentence = fade_sentence(found.difference, (found.low, found.high))
    early_lift = _lift(early[0].mean(), early[1].mean())
    late_lift = _lift(late[0].mean(), late[1].mean())
    free_early, free_users, control_early, control_users = groups.drawn("early_orders", "users")
    free_late, _, control_late, _ = groups.drawn("late_orders", "users")
    change = lift_change_interval(
        free_early=free_early / free_users,
        control_early=control_early / control_users,
        free_late=free_late / free_users,
        control_late=control_late / control_users,
    )
    return pd.DataFrame(
        [
            {
                "free_early_per_user": early[0].mean(),
                "control_early_per_user": early[1].mean(),
                "free_late_per_user": late[0].mean(),
                "control_late_per_user": late[1].mean(),
                **found._asdict(),
                "conclusion": conclusion,
                "sentence": sentence,
                "early_lift_pct": early_lift,
                "late_lift_pct": late_lift,
                "lift_change": early_lift - late_lift,
                "lift_change_low": change[0],
                "lift_change_high": change[1],
            }
        ]
    )


# --- What it means for the business ---------------------------------------------------


def _economics(groups: Groups, effects: pd.DataFrame) -> pd.DataFrame:
    """Where the change in night contribution comes from, and the lift that would pay for it."""
    totals = groups.totals
    orders = per(totals["night_orders"], totals["users"])
    earned = per(totals["night_contribution"], totals["night_orders"])
    free, control = EXPERIMENT_GROUPS
    extra_orders = (orders[free] - orders[control]) * earned[control]
    each_order = orders[free] * (earned[free] - earned[control])
    both_earn = earned[free] > 0 and earned[control] > 0
    by_metric = effects.set_index("metric")
    all_orders = by_metric.loc["all_contribution_per_user"]
    return pd.DataFrame(
        [
            {
                "free_contribution_per_order": earned[free],
                "control_contribution_per_order": earned[control],
                "from_extra_orders": extra_orders,
                "from_each_order": each_order,
                "total_effect": extra_orders + each_order,
                "break_even_lift_pct": (
                    100 * (earned[control] / earned[free] - 1) if both_earn else math.nan
                ),
                "observed_lift_pct": by_metric.loc["night_orders_per_user", "lift_pct"],
                "money_result": money_result(
                    by_metric.loc["night_contribution_per_user", "difference"],
                    (all_orders["low"], all_orders["high"]),
                ),
            }
        ]
    )


def _projection(groups: Groups, total_store_cost: float) -> pd.DataFrame:
    """If all users had one fee: one group's average for everyone, minus the store cost."""
    everyone = len(groups.users)
    rows = []
    for group, values in zip(EXPERIMENT_GROUPS, groups.values("night_contribution"), strict=True):
        low, high = mean_interval(values)
        rows.append(
            {
                "experiment_group": group,
                "network_users": everyone,
                "night_contribution_per_user": values.mean(),
                "network_contribution": values.mean() * everyone,
                "night_store_cost": total_store_cost,
                "network_result": values.mean() * everyone - total_store_cost,
                "low": low * everyone - total_store_cost,
                "high": high * everyone - total_store_cost,
                "assumptions": ASSUMPTIONS,
            }
        )
    return pd.DataFrame(rows)
