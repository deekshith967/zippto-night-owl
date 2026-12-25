"""Builds the grouped tables of outputs/dashboard.json from the approved order table.

Three rules keep a customer from being singled out (nightowl/disclosure.py checks them):

1. Refunds and numbers of customers are not in the tables. Discounts are not either, but they
   can be worked out from GMV and contribution at night, so the checks treat them as shown.
2. One night hour of one experiment group is only given for four weeks together.
3. A repeat rate is rounded, and hidden if few customers are behind it. Where one hidden rate
   could be worked out from its neighbours, a second one is hidden too.
"""

import itertools

import numpy as np
import pandas as pd

from nightowl.dashboard import (
    ALL_CITIES,
    ALL_HOURS,
    BLOCKS,
    CITIES,
    DAY,
    DAY_HOURS,
    EMPTY_BAND,
    EVERYONE,
    HOURS,
    LAST_WEEK,
    LAUNCH_WEEK,
    NIGHT,
    NIGHT_HOURS,
    TOTALS,
    Choice,
    is_published,
)
from nightowl.model import EXPERIMENT_GROUPS, ModelError

# A repeat rate needs this many customers, and this many on each side of the split.
FEWEST_FOR_RATE = 100
FEWEST_EACH_SIDE = 10
# With this many customers a rate has one decimal. Below it, a whole percent.
ENOUGH_FOR_DECIMAL = 1_000
# Removes the noise of adding up floating point numbers. Far below one paisa.
DECIMALS = 6

# What makes one row of each published table.
KEYS = {
    "day_hours": ["city", "hour_band", "week", "experiment_group"],
    "night_hours": ["city", "hour_band", "week"],
    "night_groups": ["city", "week", "experiment_group"],
    "night_blocks": ["city", "hour_band", "first_week", "last_week", "experiment_group"],
    "stores": ["city", "store_id", "period", "week", "experiment_group"],
}
CHOICE_KEYS = ["hours", "city", "experiment_group", "first_week", "last_week"]
STORE_COST_KEYS = ["city", "store_id", "week"]
# The approved columns of every table. Nothing else may be published.
COLUMNS = {
    **{name: [*keys, *TOTALS] for name, keys in KEYS.items()},
    "night_hours": [*KEYS["night_hours"], *TOTALS, "store_cost"],
    "store_costs": [*STORE_COST_KEYS, "store_cost"],
    "repeat_rates": [*CHOICE_KEYS, "repeat_rate_pct"],
    "cleaning": ["rule", "issue", "fix", "raw_rows_affected", "rows_removed", "rows_left"],
}

HOURS_IN = {ALL_HOURS: (*NIGHT_HOURS, *DAY_HOURS), NIGHT: NIGHT_HOURS, DAY: DAY_HOURS}


def dashboard_orders(orders: pd.DataFrame, groups: pd.DataFrame) -> pd.DataFrame:
    """The approved orders with the group of their customer. Stays in memory."""
    if (orders["hour_band"] == EMPTY_BAND).any():
        raise ModelError(f"orders in the hours {EMPTY_BAND}: the dashboard has no choice for them")
    if not orders["city"].isin(CITIES).all():
        raise ModelError("an order from a city that the dashboard does not know")
    minutes = orders["delivered_minutes"].astype("float64")
    joined = orders.merge(groups, on="customer_id", how="left", validate="many_to_one")
    block = joined["week"].map(
        {week: block for block in BLOCKS for week in range(block[0], block[1] + 1)}
    )
    return joined.assign(
        hour_band=joined["hour_band"].astype("str"),
        on_time=(minutes <= orders["promised_minutes"]).to_numpy(),
        first_week=block.str[0],
        last_week=block.str[1],
    )


def rows_of(orders: pd.DataFrame, table: str) -> pd.DataFrame:
    """The orders behind one published table."""
    if table == "stores":
        return orders
    return orders[orders["period"] == (DAY if table == "day_hours" else NIGHT)]


def build_tables(orders: pd.DataFrame, store_nights: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """The published tables of totals, without the repeat rates."""
    tables = {}
    for name, keys in KEYS.items():
        measures = {
            "orders": ("gmv", "size"),
            "gmv": ("gmv", "sum"),
            "direct_contribution": ("direct_contribution", "sum"),
            "on_time_orders": ("on_time", "sum"),
        }
        # The store cost is only given where both groups are together (decision D22).
        if name == "night_hours":
            measures["store_cost"] = ("store_cost", "sum")
        tables[name] = _tidy(rows_of(orders, name).groupby(keys).agg(**measures).reset_index())
    costs = store_nights.groupby(["city", "store_id", "week"], as_index=False)["store_cost"].sum()
    return {**tables, "store_costs": _tidy(costs)}


def _tidy(table: pd.DataFrame) -> pd.DataFrame:
    money = [c for c in ("gmv", "direct_contribution", "store_cost") if c in table]
    whole = [c for c in ("orders", "on_time_orders", "first_week", "last_week") if c in table]
    return table.assign(
        **{name: table[name].round(DECIMALS) for name in money},
        **{name: table[name].astype("int64") for name in whole},
    )


# --- Repeat rates ----------------------------------------------------------------------------


def repeat_counts(orders: pd.DataFrame) -> pd.DataFrame:
    """Customers and repeat customers of every choice that has orders. Never published."""
    codes, _ = pd.factorize(orders["customer_id"])
    customers = codes.max() + 1
    in_group = {EVERYONE: np.full(customers, True)}
    for group in EXPERIMENT_GROUPS:
        in_group[group] = np.zeros(customers, dtype=bool)
        in_group[group][codes[(orders["experiment_group"] == group).to_numpy()]] = True

    rows = []
    for hours, city in itertools.product(HOURS, (ALL_CITIES, *CITIES)):
        chosen = orders["hour_band"].isin(HOURS_IN.get(hours, (hours,))).to_numpy()
        if city != ALL_CITIES:
            chosen = chosen & (orders["city"] == city).to_numpy()
        # Orders of each customer up to each week, so any range is one subtraction.
        by_week = np.zeros((customers, LAST_WEEK + 1), dtype="int32")
        np.add.at(by_week, (codes[chosen], orders["week"].to_numpy()[chosen]), 1)
        up_to = by_week.cumsum(axis=1)
        for first, last in _ranges(hours):
            in_range = up_to[:, last] - up_to[:, first - 1]
            for group, members in in_group.items():
                if is_published(Choice(city, hours, first, last, group)):
                    found = in_range[members]
                    counts = (int((found >= 1).sum()), int((found >= 2).sum()))
                    rows.append((hours, city, group, first, last, *counts))
    table = pd.DataFrame(rows, columns=[*CHOICE_KEYS, "customers", "repeat_customers"])
    return table[table["customers"] > 0].reset_index(drop=True)


def _ranges(hours: str) -> list[tuple[int, int]]:
    """Every first and last week. Night hours have no orders before the launch."""
    start = LAUNCH_WEEK if hours == NIGHT or hours in NIGHT_HOURS else 1
    return list(itertools.combinations_with_replacement(range(start, LAST_WEEK + 1), 2))


def repeat_rates(counts: pd.DataFrame) -> pd.DataFrame:
    """The published rates: rounded, and empty where too few customers are behind them."""
    customers, repeat = counts["customers"], counts["repeat_customers"]
    # Whole numbers only, so that a half is always rounded up.
    tenths = (2_000 * repeat + customers) // (2 * customers) / 10
    percent = ((200 * repeat + customers) // (2 * customers)).astype("float64")
    rate = tenths.where(customers >= ENOUGH_FOR_DECIMAL, percent)
    return counts[CHOICE_KEYS].assign(repeat_rate_pct=rate.where(~hidden_rates(counts)))


def hidden_rates(counts: pd.DataFrame) -> pd.Series:
    """Rates with too few customers, and the partners that would give them away."""
    customers, repeat = counts["customers"], counts["repeat_customers"]
    hidden = (
        (customers < FEWEST_FOR_RATE)
        | (repeat < FEWEST_EACH_SIDE)
        | (customers - repeat < FEWEST_EACH_SIDE)
    )
    while True:
        more = hidden | _both_groups(counts, hidden) | _second_city(counts, hidden)
        if more.equals(hidden):
            return hidden
        hidden = more


def _both_groups(counts: pd.DataFrame, hidden: pd.Series) -> pd.Series:
    """Everyone minus one group is the other, and the two groups together are everyone.

    So both groups are hidden as soon as one of these three rates is.
    """
    one_group = counts["experiment_group"] != EVERYONE
    place = [counts[key] for key in ("hours", "city", "first_week", "last_week")]
    return one_group & hidden.groupby(place).transform("any")


def _second_city(counts: pd.DataFrame, hidden: pd.Series) -> pd.Series:
    """All cities minus three is the fourth. A city hidden alone takes the smallest with it."""
    one_city = counts["city"] != ALL_CITIES
    place = [counts[key] for key in ("hours", "experiment_group", "first_week", "last_week")]
    alone = (hidden & one_city).groupby(place).transform("sum") == 1
    others = counts["customers"].where(one_city & ~hidden & alone)
    smallest = others.groupby(place).transform("min")
    return others.notna() & (others == smallest)
