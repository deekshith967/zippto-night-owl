"""Could anyone be singled out from the published dashboard tables?

A group of 20 customers is not enough on its own. These checks also look at how many customers
are behind each figure, at what can be worked out by adding and subtracting published groups,
at hidden repeat rates that a sum would give back, and at the step from one choice to a wider
one. Messages count problems and never show a small number itself.

They assume an outsider who has every published file, but not the raw data. They do not cover
an outsider who already knows most of the customers in a group.
"""

import itertools
from collections.abc import Iterator

import numpy as np
import pandas as pd

from nightowl.dashboard import (
    ALL_CITIES,
    ALL_HOURS,
    BLOCKS,
    CITIES,
    DAY,
    DAY_HOURS,
    EVERYONE,
    FIRST_WEEK,
    GROUPS,
    HOURS,
    LAST_WEEK,
    NIGHT,
    NIGHT_HOURS,
)
from nightowl.dashboard_data import (
    CHOICE_KEYS,
    ENOUGH_FOR_DECIMAL,
    FEWEST_EACH_SIDE,
    FEWEST_FOR_RATE,
    KEYS,
    rows_of,
)
from nightowl.model import EXPERIMENT_GROUPS
from nightowl.quality import CheckResult

FEWEST_CUSTOMERS = 20
# Contribution and GMV together give a group's discounts. On-time orders give its late ones.
FEWEST_BEHIND_A_FIGURE = 5
FIGURES = ("a discount", "a late order", "an order on time")
# Half of the last digit of a rate, as a share: 0.1% or 1%.
HALF_DECIMAL, HALF_PERCENT = 0.0005, 0.005
PLACES = (ALL_CITIES, *CITIES)
RANGES = list(itertools.combinations_with_replacement(range(FIRST_WEEK, LAST_WEEK + 1), 2))


def _none(check: str, found: int) -> CheckResult:
    return CheckResult(check, bool(found == 0), "0", f"{found:,}")


def check_disclosure(orders: pd.DataFrame, counts: pd.DataFrame, rates: pd.DataFrame) -> list:
    """Every privacy check. `counts` holds the customers behind each rate and stays here."""
    return [
        *check_groups(orders),
        *check_derived_groups(orders),
        *check_rates(counts, rates),
        *check_steps(orders, counts, rates),
    ]


# --- Customers behind each published group ---------------------------------------------------


def customers_behind(orders: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """Different customers in each group, and behind each figure of it."""
    marked = _mark(orders)
    table = pd.DataFrame({"customers": marked.groupby(keys)["customer_id"].nunique()})
    for figure in FIGURES:
        behind = marked[marked[figure]].groupby(keys)["customer_id"].nunique()
        table[figure] = behind.reindex(table.index, fill_value=0)
    return table


def _mark(orders: pd.DataFrame) -> pd.DataFrame:
    return orders.assign(
        **{
            "a discount": orders["discount"] > 0,
            "a late order": ~orders["on_time"],
            "an order on time": orders["on_time"],
        }
    )


def check_groups(orders: pd.DataFrame) -> list[CheckResult]:
    """P1: enough customers in every published group, and behind every figure of it."""
    checks = []
    for name, keys in KEYS.items():
        behind = customers_behind(rows_of(orders, name), keys)
        small = int((behind["customers"] < FEWEST_CUSTOMERS).sum())
        thin = int((behind[list(FIGURES)] < FEWEST_BEHIND_A_FIGURE).any(axis=1).sum())
        checks += [
            _none(f"P1 {name}: groups of fewer than {FEWEST_CUSTOMERS} customers", small),
            _none(
                f"P1 {name}: groups with a figure from fewer than {FEWEST_BEHIND_A_FIGURE}", thin
            ),
        ]
    return checks


# --- Groups that can be worked out -----------------------------------------------------------


def derivable_groups() -> np.ndarray:
    """Every group of night cells that adding and subtracting published night groups can give.

    One city and one block of weeks has 4 hours x 4 weeks x 2 experiment groups = 32 cells.
    Three tables are published: hour by week, week by group, and hour by group for the block.
    A sum over some of the cells can be worked out from them only if, for each hour and week,
    "free cell in the sum" minus "control cell in the sum" is one number for the hour plus one
    for the week. Each such pattern of -1, 0 and 1 is listed once. A 0 stands for neither or
    both cells, and neither is the smaller group.

    Returns one row for each pattern and one column for each cell (hour, week, free or control).
    """
    weeks = BLOCKS[0][1] - BLOCKS[0][0] + 1
    found = []
    # The number for the first hour can be 0, because only the sums matter.
    for by_week in itertools.product((-1, 0, 1), repeat=weeks):
        for by_hour in itertools.product((-2, -1, 0, 1, 2), repeat=len(NIGHT_HOURS) - 1):
            pattern = np.add.outer((0, *by_hour), by_week)
            if np.abs(pattern).max() == 1:
                found.append(np.stack([pattern == 1, pattern == -1], axis=-1).ravel())
    return np.array(found)


def check_derived_groups(orders: pd.DataFrame) -> list[CheckResult]:
    """P2: enough customers in every group that can be worked out but is not published.

    Store totals add nothing: they are never split by hour, so a sum that uses part of a
    week's stores contains at least one whole published store group.
    """
    patterns = derivable_groups()
    night = _mark(rows_of(orders, "night_hours"))
    small = thin = 0
    for city, (first, last) in itertools.product(CITIES, BLOCKS):
        part = night[(night["city"] == city) & (night["first_week"] == first)]
        cells = pd.MultiIndex.from_product([NIGHT_HOURS, range(first, last + 1), EXPERIMENT_GROUPS])
        small += _below(part, cells, patterns, FEWEST_CUSTOMERS)
        for figure in FIGURES:
            thin += _below(part[part[figure]], cells, patterns, FEWEST_BEHIND_A_FIGURE)
    return [
        _none(f"P2 night groups that can be worked out, below {FEWEST_CUSTOMERS}", small),
        _none(f"P2 the same, with a figure from fewer than {FEWEST_BEHIND_A_FIGURE}", thin),
    ]


def _below(part: pd.DataFrame, cells: pd.MultiIndex, patterns: np.ndarray, fewest: int) -> int:
    """How many patterns hold fewer than `fewest` different customers."""
    ordered = part.groupby(["customer_id", "hour_band", "week", "experiment_group"]).size()
    in_cell = ordered.unstack([1, 2, 3], fill_value=0).reindex(columns=cells, fill_value=0) > 0
    # A customer is in a sum if any of their cells is.
    customers = (patterns.astype("float32") @ in_cell.to_numpy("float32").T > 0).sum(axis=1)
    return int((customers < fewest).sum())


# --- Repeat rates ----------------------------------------------------------------------------


def check_rates(counts: pd.DataFrame, rates: pd.DataFrame) -> list[CheckResult]:
    """P3: no rate rests on few customers, and no sum of shown rates gives a hidden one back.

    It does not work out how closely a hidden rate can be estimated from other choices.
    """
    table = counts.merge(rates, on=CHOICE_KEYS, how="outer", validate="one_to_one")
    shown = table["repeat_rate_pct"].notna()
    each_side = np.minimum(
        table["repeat_customers"], table["customers"] - table["repeat_customers"]
    )
    enough = (table["customers"] >= FEWEST_FOR_RATE) & (each_side >= FEWEST_EACH_SIDE)
    checks = [_none("P3 rates that rest on too few customers", int((shown & ~enough).sum()))]

    # A hidden rate either has too few customers itself, or protects one that has.
    weeks = [table[key] for key in ("hours", "first_week", "last_week")]
    no_reason = ~shown & enough & ~(~enough).groupby(weeks).transform("any")
    checks.append(_none("P3 rates hidden without a reason", int(no_reason.sum())))

    # A total and its parts: with only one of them hidden, the others give it back.
    for name, key, total in (
        ("experiment groups", "experiment_group", EVERYONE),
        ("cities", "city", ALL_CITIES),
    ):
        rest = [k for k in CHOICE_KEYS if k != key]
        hidden = table.assign(hidden=~shown, part=table[key] != total)
        parts = hidden[hidden["part"]].groupby(rest)["hidden"].sum()
        totals = hidden[~hidden["part"]].set_index(rest)["hidden"].reindex(parts.index)
        alone = (parts == 1) | ((parts == 0) & totals)
        checks.append(_none(f"P3 {name}: one hidden rate beside its sum", int(alone.sum())))
    return checks


def check_steps(
    orders: pd.DataFrame, counts: pd.DataFrame, rates: pd.DataFrame
) -> list[CheckResult]:
    """P4: the step from any choice to any wider one must not give a few customers away.

    Wider means more weeks, more hours, all cities or both groups, in any mix. An outsider knows
    the orders and the rounded rate of both choices. We also give them the most orders of any
    customer, and the exact number of night customers for all cities, which other files show.
    From all of that, it must stay possible that the step added 20 customers or more, and 5
    repeat customers or more. Limits that follow from sums of other choices are not used here.
    """
    table = counts.merge(rates.dropna(), on=CHOICE_KEYS, validate="one_to_one")
    table = table.merge(_order_counts(orders), on=CHOICE_KEYS, validate="one_to_one")
    limits = pd.DataFrame([possible_counts(row) for row in table.to_dict("records")])
    grids = _grids(pd.concat([table, limits], axis=1))
    known = {"customers": FEWEST_CUSTOMERS, "repeat_customers": FEWEST_BEHIND_A_FIGURE}
    found = dict.fromkeys(known, 0)
    for wide, narrow in _wider_choices():
        orders_added = grids["orders"][wide] - grids["orders"][narrow]
        for what, fewest in known.items():
            added = grids[what][wide] - grids[what][narrow]
            possible = grids[f"most_{what}"][wide] - grids[f"fewest_{what}"][narrow]
            possible = np.minimum(possible, orders_added)
            found[what] += int(((added > 0) & (possible < fewest)).sum())
    return [
        _none(
            f"P4 steps that add provably fewer than {fewest} {what.replace('_', ' ')}", found[what]
        )
        for what, fewest in known.items()
    ]


def possible_counts(row: dict) -> dict[str, float]:
    """The fewest and most customers and repeat customers that fit what is known of a choice."""
    half = HALF_DECIMAL if row["customers"] >= ENOUGH_FOR_DECIMAL else HALF_PERCENT
    rate = row["repeat_rate_pct"] / 100
    if row["hours"] == NIGHT and row["city"] == ALL_CITIES:
        customers = np.array([row["customers"]])
    else:
        customers = np.arange(FEWEST_FOR_RATE, row["orders"] + 1)
    fewest = np.maximum(np.ceil(customers * (rate - half) - 1e-9), FEWEST_EACH_SIDE)
    # Every repeat customer has a second order.
    most = np.minimum(np.floor(customers * (rate + half) + 1e-9), row["orders"] - customers)
    enough_orders = customers + (row["most_orders"] - 1) * most >= row["orders"]
    fits = (fewest <= most) & enough_orders
    return {
        "fewest_customers": customers[fits].min(),
        "most_customers": customers[fits].max(),
        "fewest_repeat_customers": fewest[fits].min(),
        "most_repeat_customers": most[fits].max(),
    }


def _grids(table: pd.DataFrame) -> dict[str, np.ndarray]:
    """Each column as an array: hours x city x group x range of weeks. Empty where hidden."""
    place = (
        table["hours"].map(HOURS.index),
        table["city"].map(PLACES.index),
        table["experiment_group"].map(GROUPS.index),
        [
            RANGES.index(weeks)
            for weeks in zip(table["first_week"], table["last_week"], strict=True)
        ],
    )
    place = tuple(np.asarray(index) for index in place)
    grids = {}
    for name in table.columns.drop(CHOICE_KEYS):
        grids[name] = np.full((len(HOURS), len(PLACES), len(GROUPS), len(RANGES)), np.nan)
        grids[name][place] = table[name]
    return grids


def _wider_choices() -> Iterator[tuple[tuple, tuple]]:
    """Places in the arrays of every choice, beside every choice that contains it."""
    contains = {ALL_HOURS: HOURS, NIGHT: (NIGHT, *NIGHT_HOURS), DAY: (DAY, *DAY_HOURS)}
    hours = [
        (wide, narrow)
        for wide, choice in enumerate(HOURS)
        for narrow, other in enumerate(HOURS)
        if other in contains.get(choice, (choice,))
    ]
    # The first city and the first group stand for all of them.
    cities, groups = (
        [(wide, narrow) for wide in range(size) for narrow in range(size) if wide in (0, narrow)]
        for size in (len(PLACES), len(GROUPS))
    )
    weeks = [
        (wide, narrow)
        for wide, (first, last) in enumerate(RANGES)
        for narrow, (other_first, other_last) in enumerate(RANGES)
        if first <= other_first and other_last <= last
    ]
    wide_weeks, narrow_weeks = np.array(weeks).T
    for hour, city, group in itertools.product(hours, cities, groups):
        yield (
            (hour[0], city[0], group[0], wide_weeks),
            (hour[1], city[1], group[1], narrow_weeks),
        )


def _order_counts(orders: pd.DataFrame) -> pd.DataFrame:
    """Orders of every choice, and the most orders of one customer over all its weeks."""
    parents = {**dict.fromkeys(NIGHT_HOURS, NIGHT), **dict.fromkeys(DAY_HOURS, DAY)}
    band = orders["hour_band"]
    copies = [orders.assign(hours=hours) for hours in (ALL_HOURS, band.map(parents), band)]
    copies = pd.concat(copies)[["hours", "city", "experiment_group", "week", "customer_id"]]
    copies = pd.concat([copies, copies.assign(city=ALL_CITIES)])
    copies = pd.concat([copies, copies.assign(experiment_group=EVERYONE)])
    place = ["hours", "city", "experiment_group"]
    most = copies.groupby([*place, "customer_id"]).size().groupby(place).max()
    weekly = copies.groupby([*place, "week"]).size().unstack(fill_value=0)
    up_to = weekly.reindex(columns=range(17), fill_value=0).cumsum(axis=1)
    ranges = [
        (up_to[last] - up_to[first - 1])
        .rename("orders")
        .reset_index()
        .assign(first_week=first, last_week=last)
        for first, last in RANGES
    ]
    return pd.concat(ranges).merge(most.rename("most_orders").reset_index(), on=place)
