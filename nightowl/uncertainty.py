"""How far the city margins could move by chance (Part 5 of the M2 plan).

Method: pick as many whole nights as there are, at random and with repeats, work
out the margin again, and repeat 10,000 times. The middle 95% is the range. The
seed is fixed, so a rerun gives the same answer.

Whole nights are picked, because all stores on one night share the same weather
and events. Every city uses the same picks, so two cities can be compared.

The ranges do not cover a trend, a wrong cost or a future change in demand.
"""

import numpy as np
import pandas as pd

from nightowl.metrics import per

DRAWS = 10_000
SEED = 20260928
DAYS_IN_WEEK = 7
# The two weakest cities: is the gap between them more than chance?
COMPARED = ("Hyderabad", "Gurugram")


def uncertainty_tables(
    store_nights: pd.DataFrame, draws: int = DRAWS, seed: int = SEED
) -> dict[str, pd.DataFrame]:
    """`ranges` for the whole period, and `halves` for its first and last half."""
    margin, orders = _nightly(store_nights)
    rng = np.random.default_rng(seed)
    count = len(margin)
    ranges = pd.concat(
        [
            _ranges(margin, orders, pick_nights(count, draws, rng), "night"),
            _ranges(margin, orders, pick_weeks(count, draws, rng), "week"),
        ],
        ignore_index=True,
    )
    return {"ranges": ranges, "halves": _halves(margin, orders, draws, rng)}


def _nightly(store_nights: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Margin and orders of each city (columns) on each night (rows), in date order."""
    table = store_nights.assign(
        margin=store_nights["direct_contribution"] - store_nights["store_cost"]
    ).pivot_table(index="night", columns="city", values=["margin", "orders"], aggfunc="sum")
    nights = pd.date_range(table.index.min(), table.index.max())
    if table.isna().any(axis=None) or not table.index.equals(nights):
        raise ValueError("every city needs a row for every night")
    return table["margin"], table["orders"]


# --- Picking nights -------------------------------------------------------------


def pick_nights(count: int, draws: int, rng: np.random.Generator) -> np.ndarray:
    """One resample per row: `count` night numbers, picked with repeats."""
    return rng.integers(0, count, size=(draws, count))


def pick_weeks(count: int, draws: int, rng: np.random.Generator) -> np.ndarray:
    """The same, but picking whole weeks of seven nights in a row."""
    if count % DAYS_IN_WEEK:
        raise ValueError(f"{count} nights do not make whole weeks")
    weeks = count // DAYS_IN_WEEK
    first_night = rng.integers(0, weeks, size=(draws, weeks)) * DAYS_IN_WEEK
    return (first_night[:, :, None] + np.arange(DAYS_IN_WEEK)).reshape(draws, count)


# --- Margins and ranges -----------------------------------------------------------


def margin_per_order(margin: np.ndarray, orders: np.ndarray, picks: np.ndarray) -> np.ndarray:
    """Total margin / total orders for each resample (rows) and city (columns)."""
    total_orders = orders[picks].sum(axis=1)
    if (total_orders == 0).any():
        raise ValueError("a city has no orders in one of the resamples")
    return margin[picks].sum(axis=1) / total_orders


def middle_95(values: np.ndarray) -> tuple[float, float]:
    low, high = np.quantile(values, [0.025, 0.975])
    return float(low), float(high)


def _ranges(
    margin: pd.DataFrame, orders: pd.DataFrame, picks: np.ndarray, unit: str
) -> pd.DataFrame:
    observed = per(margin.sum(), orders.sum())
    resampled = pd.DataFrame(
        margin_per_order(margin.to_numpy(), orders.to_numpy(), picks), columns=margin.columns
    )
    measures = {city: (observed[city], resampled[city]) for city in margin}
    if set(COMPARED) <= set(margin):
        first, second = COMPARED
        measures[f"{first} minus {second}"] = (
            observed[first] - observed[second],
            resampled[first] - resampled[second],
        )
    rows = []
    for name, (value, draws) in measures.items():
        low, high = middle_95(draws.to_numpy())
        rows.append(
            {
                "measure": name,
                "resampled_by": unit,
                "margin_per_order": value,
                "low": low,
                "high": high,
            }
        )
    return pd.DataFrame(rows)


def _halves(
    margin: pd.DataFrame, orders: pd.DataFrame, draws: int, rng: np.random.Generator
) -> pd.DataFrame:
    """The first and last half of the nights, each resampled on its own."""
    half = len(margin) // 2
    observed, resampled = {}, {}
    for name, part in (("first", slice(None, half)), ("last", slice(half, None))):
        part_margin, part_orders = margin.iloc[part], orders.iloc[part]
        picks = pick_nights(len(part_margin), draws, rng)
        observed[name] = per(part_margin.sum(), part_orders.sum())
        resampled[name] = margin_per_order(part_margin.to_numpy(), part_orders.to_numpy(), picks)

    rows = []
    for position, city in enumerate(margin):
        first, last = resampled["first"][:, position], resampled["last"][:, position]
        first_low, first_high = middle_95(first)
        last_low, last_high = middle_95(last)
        change_low, change_high = middle_95(last - first)
        rows.append(
            {
                "city": city,
                "first_margin_per_order": observed["first"][city],
                "first_low": first_low,
                "first_high": first_high,
                "last_margin_per_order": observed["last"][city],
                "last_low": last_low,
                "last_high": last_high,
                "change": observed["last"][city] - observed["first"][city],
                "change_low": change_low,
                "change_high": change_high,
            }
        )
    return pd.DataFrame(rows)
