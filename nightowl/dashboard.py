"""The numbers behind the Explore page: one choice of filters in, seven metrics out.

Reads outputs/dashboard.json only, which holds grouped totals. Every ratio is a total divided
by a total. The repeat rate is looked up, because customers cannot be added up: someone who
ordered in two weeks is one customer, not two.

The 12 official answers do not come from here. They are fixed, and live in answers.json.
"""

import json
from dataclasses import dataclass, replace
from pathlib import Path

import pandas as pd

from nightowl.config import HOUR_BANDS, NIGHT_END_HOUR
from nightowl.model import EXPERIMENT_GROUPS

ALL_CITIES = "all cities"
CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
EVERYONE = "everyone"
GROUPS = (EVERYONE, *EXPERIMENT_GROUPS)

ALL_HOURS, NIGHT, DAY = "all hours", "night", "day"
NIGHT_HOURS = tuple(band for band, (_, last) in HOUR_BANDS.items() if last < NIGHT_END_HOUR)
# Nobody ordered from 04:00 to 05:59, so that band is not offered. The build stops if it changes.
EMPTY_BAND = "04-05"
DAY_HOURS = tuple(b for b in HOUR_BANDS if b not in NIGHT_HOURS and b != EMPTY_BAND)
HOURS = (ALL_HOURS, NIGHT, DAY, *NIGHT_HOURS, *DAY_HOURS)

FIRST_WEEK, LAUNCH_WEEK, LAST_WEEK = 1, 9, 16
# One night hour of one experiment group is only published for these weeks together. A single
# week can have two customers behind a figure.
BLOCKS = ((9, 12), (13, 16))

# The totals that every table holds for each of its groups.
TOTALS = ["orders", "gmv", "direct_contribution", "on_time_orders"]

# --- What each result means ------------------------------------------------------------------

SHOWN = "shown"
NO_ORDERS = "No orders match these filters."
NOT_LAUNCHED = "Night delivery started in week 9, so there are no night orders before it."
TOO_FEW = (
    "Too few customers for one night hour, one experiment group and these weeks. "
    "Choose weeks 9 to 12, 13 to 16 or 9 to 16."
)
NO_SINGLE_WEEKS = (
    "Single weeks are not shown for one night hour of one experiment group, to protect small "
    "groups of customers."
)
REPEAT_HIDDEN = "The repeat rate is hidden to protect small groups of customers."
NO_STORE_HOURS = (
    "Single stores are not shown by hour, to protect small groups of customers. "
    "Choose all hours, night or day."
)
NO_STORE_REPEAT = "Repeat rates are not calculated for single stores."

AFTER_STORE_COST = "After the fixed night store cost: ₹2,300 for every night store, every night."
SHARED_STORE_COST = (
    "After a share of the fixed night store cost, split by orders. The split is a way to "
    "report the cost. Closing one hour would not save its share."
)
DAY_BEFORE_STORE_COST = (
    "Only the direct contribution, before store costs, is known. The data has no day store cost: "
    "it is unknown, not zero."
)
ALL_BEFORE_STORE_COST = (
    "Only the direct contribution, before store costs, is known. Day store costs are unknown, not "
    "zero, so day and night cannot be added up after them."
)
GROUP_BEFORE_STORE_COST = (
    "Only the direct contribution, before store costs, is shown. Both experiment groups use the "
    "same stores, so the store cost is not split between them."
)


@dataclass(frozen=True)
class Metric:
    """What is divided by what. The page shows these words, and the code uses the columns."""

    name: str
    numerator: str
    denominator: str
    top: str | None = None
    bottom: str | None = None


METRICS = {
    "orders": Metric("Delivered orders", "Delivered orders that match the filters", "Not divided"),
    "gmv": Metric("GMV", "Order value before discounts and refunds, in rupees", "Not divided"),
    "gmv_per_order": Metric("Average order value", "GMV", "Delivered orders", "gmv", "orders"),
    "direct_contribution_per_order": Metric(
        "Direct contribution per order, before store costs",
        "22% of (GMV minus discount), plus delivery fee, minus rider and packaging cost",
        "Delivered orders",
        "direct_contribution",
        "orders",
    ),
    "margin_per_order": Metric(
        "Contribution per order after night store cost",
        "Direct contribution minus the night store cost. Only for night orders of everyone",
        "Delivered orders",
        "margin",
        "orders",
    ),
    "on_time_pct": Metric(
        "On-time %",
        "Orders delivered within the promised minutes",
        "Delivered orders",
        "on_time_orders",
        "orders",
    ),
    "repeat_rate_pct": Metric(
        "Repeat rate",
        "Customers with two or more orders that match all the filters",
        "Customers with at least one order that matches all the filters",
    ),
}


@dataclass(frozen=True)
class Choice:
    """The four filters. The default is the setting of the official night answers."""

    city: str = ALL_CITIES
    hours: str = NIGHT
    first_week: int = LAUNCH_WEEK
    last_week: int = LAST_WEEK
    group: str = EVERYONE

    def __post_init__(self) -> None:
        allowed = (
            (self.city, (ALL_CITIES, *CITIES)),
            (self.hours, HOURS),
            (self.group, GROUPS),
        )
        for value, values in allowed:
            if value not in values:
                raise ValueError(f"unknown filter value {value!r}")
        weeks = range(FIRST_WEEK, LAST_WEEK + 1)
        in_weeks = self.first_week in weeks and self.last_week in weeks
        if not in_weeks or self.first_week > self.last_week:
            raise ValueError(f"weeks must run from {FIRST_WEEK} to {LAST_WEEK}, first to last")


@dataclass(frozen=True)
class Result:
    """The metrics of one choice, with the totals behind them. None means "not shown".

    The numbers of customers behind the repeat rate are never given.
    """

    status: str
    orders: int | None = None
    gmv: float | None = None
    gmv_per_order: float | None = None
    direct_contribution_per_order: float | None = None
    margin_per_order: float | None = None
    margin_basis: str = ""
    on_time_pct: float | None = None
    repeat_rate_pct: float | None = None
    repeat_note: str = ""
    direct_contribution: float | None = None
    margin: float | None = None
    on_time_orders: int | None = None


Tables = dict[str, pd.DataFrame]


def read_tables(path: Path) -> Tables:
    """The tables of dashboard.json, if they come from a run in which every check passed."""
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("status") != "passed":
        raise ValueError(f"{path.name} is not from a run that passed")
    return {name: pd.DataFrame(**table) for name, table in report["tables"].items()}


# --- One choice of filters -------------------------------------------------------------------


def explore(tables: Tables, choice: Choice) -> Result:
    """The metrics of one choice, or the reason why they are not shown."""
    refused = _refusal(choice)
    if refused:
        return Result(refused)
    rows = _rows(tables, choice)
    # Only the night hours of everyone carry a store cost, and only there is it used.
    store_cost = float(rows["store_cost"].sum()) if "store_cost" in rows else 0.0
    result = _result(rows, store_cost, choice)
    if result.status != SHOWN:
        return result
    rate = _repeat_rate(tables["repeat_rates"], choice)
    note = REPEAT_HIDDEN if rate is None else ""
    return replace(result, repeat_rate_pct=rate, repeat_note=note)


def explore_store(tables: Tables, choice: Choice, store_id: str) -> Result:
    """The same metrics for one store, without a repeat rate. Never for a single hour band."""
    if choice.hours not in (ALL_HOURS, NIGHT, DAY):
        return Result(NO_STORE_HOURS)
    refused = _refusal(choice)
    if refused:
        return Result(refused)
    stores, costs = (
        table[
            (table["store_id"] == store_id)
            & table["week"].between(choice.first_week, choice.last_week)
        ]
        for table in (tables["stores"], tables["store_costs"])
    )
    if choice.hours != ALL_HOURS:
        stores = stores[stores["period"] == choice.hours]
    if choice.group != EVERYONE:
        stores = stores[stores["experiment_group"] == choice.group]
    result = _result(stores, float(costs["store_cost"].sum()), choice)
    return replace(result, repeat_note=NO_STORE_REPEAT) if result.status == SHOWN else result


def _refusal(choice: Choice) -> str:
    """Why nothing at all can be shown for a choice, or nothing."""
    if _only_night(choice) and choice.last_week < LAUNCH_WEEK:
        return NOT_LAUNCHED
    return "" if is_published(choice) else TOO_FEW


def _only_night(choice: Choice) -> bool:
    return choice.hours == NIGHT or choice.hours in NIGHT_HOURS


def _result(rows: pd.DataFrame, store_cost: float, choice: Choice) -> Result:
    """Every metric except the repeat rate: the totals first, then one division."""
    totals = {name: float(rows[name].sum()) for name in TOTALS}
    if not totals["orders"]:
        return Result(NO_ORDERS)
    basis = _basis(choice)
    if basis in (AFTER_STORE_COST, SHARED_STORE_COST):
        totals["margin"] = totals["direct_contribution"] - store_cost
    return Result(
        status=SHOWN,
        orders=int(totals["orders"]),
        gmv=totals["gmv"],
        gmv_per_order=_ratio(totals, "gmv_per_order"),
        direct_contribution_per_order=_ratio(totals, "direct_contribution_per_order"),
        margin_per_order=_ratio(totals, "margin_per_order") if "margin" in totals else None,
        margin_basis=basis,
        on_time_pct=100 * _ratio(totals, "on_time_pct"),
        direct_contribution=totals["direct_contribution"],
        margin=totals.get("margin"),
        on_time_orders=int(totals["on_time_orders"]),
    )


def is_published(choice: Choice) -> bool:
    """False for one night hour of one group, unless the weeks are made of whole blocks."""
    if choice.group == EVERYONE or choice.hours not in NIGHT_HOURS:
        return True
    return all(
        choice.last_week < first or choice.first_week > last or _holds(choice, first, last)
        for first, last in BLOCKS
    )


def _holds(choice: Choice, first: int, last: int) -> bool:
    return choice.first_week <= first and last <= choice.last_week


def _rows(tables: Tables, choice: Choice) -> pd.DataFrame:
    """The published groups that make up a choice. No order is in two of them."""
    parts = []
    for name in _tables_for(choice):
        table = tables[name]
        first, last = ("week", "week") if "week" in table else ("first_week", "last_week")
        weeks = (table[first] >= choice.first_week) & (table[last] <= choice.last_week)
        parts.append(_matching(table[weeks], choice))
    return pd.concat(parts)


def _tables_for(choice: Choice) -> list[str]:
    if choice.hours in NIGHT_HOURS and choice.group != EVERYONE:
        return ["night_blocks"]
    night = "night_hours" if choice.group == EVERYONE else "night_groups"
    if choice.hours == ALL_HOURS:
        return ["day_hours", night]
    if choice.hours == NIGHT or choice.hours in NIGHT_HOURS:
        return [night]
    return ["day_hours"]


def _matching(table: pd.DataFrame, choice: Choice) -> pd.DataFrame:
    keep = pd.Series(True, index=table.index)
    if choice.city != ALL_CITIES:
        keep &= table["city"] == choice.city
    if choice.hours in (*NIGHT_HOURS, *DAY_HOURS):
        keep &= table["hour_band"] == choice.hours
    if choice.group != EVERYONE:
        keep &= table["experiment_group"] == choice.group
    return table[keep]


def _basis(choice: Choice) -> str:
    """Which costs the contribution includes. Only night orders of everyone carry store cost."""
    if not _only_night(choice):
        return ALL_BEFORE_STORE_COST if choice.hours == ALL_HOURS else DAY_BEFORE_STORE_COST
    if choice.group != EVERYONE:
        return GROUP_BEFORE_STORE_COST
    return AFTER_STORE_COST if choice.hours == NIGHT else SHARED_STORE_COST


def _ratio(totals: dict[str, float], name: str) -> float:
    metric = METRICS[name]
    return totals[metric.top] / totals[metric.bottom]


def _repeat_rate(rates: pd.DataFrame, choice: Choice) -> float | None:
    """The saved rate of exactly this choice. Night weeks before the launch add nobody."""
    first_week = max(choice.first_week, LAUNCH_WEEK) if _only_night(choice) else choice.first_week
    found = rates.loc[
        (rates["hours"] == choice.hours)
        & (rates["city"] == choice.city)
        & (rates["experiment_group"] == choice.group)
        & (rates["first_week"] == first_week)
        & (rates["last_week"] == choice.last_week),
        "repeat_rate_pct",
    ]
    if len(found) != 1:
        raise ValueError("the saved repeat rates do not cover this choice")
    return None if pd.isna(found.iloc[0]) else float(found.iloc[0])
