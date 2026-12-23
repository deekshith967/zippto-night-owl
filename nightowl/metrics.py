"""The only place where measures are defined (Part 2 of the M2 plan).

Every ratio is a total divided by a total. It is never an average of averages,
which would let a quiet store-night count as much as a busy one. A group with
no orders has no ratio: the value is missing, not zero.
"""

import pandas as pd

FAST_MINUTES = 10
NIGHT_PROMISE_MINUTES = 15

MONEY = [
    "gmv",
    "discount",
    "goods_margin",
    "delivery_fee",
    "rider_cost",
    "packaging_cost",
    "direct_contribution",
    "refund_amount",
]


def per(total: pd.Series, count: pd.Series) -> pd.Series:
    """Divide, leaving the result missing where the count is zero."""
    return total / count.where(count != 0)


def summarise(orders: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """One row for each group in `by`, or a single row if `by` is empty."""
    return add_ratios(_totals(orders, by))


def _totals(orders: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    minutes = orders["delivered_minutes"].astype("float64")
    flagged = orders.assign(
        delivery_minutes_total=minutes,
        on_time_orders=(minutes <= orders["promised_minutes"]).astype("int64"),
        within_10_orders=(minutes <= FAST_MINUTES).astype("int64"),
        within_15_orders=(minutes <= NIGHT_PROMISE_MINUTES).astype("int64"),
    )
    counted = ["delivery_minutes_total", "on_time_orders", "within_10_orders", "within_15_orders"]
    measures = {
        "orders": ("gmv", "size"),
        **{name: (name, "sum") for name in [*MONEY, *counted]},
    }
    if not by:
        whole = flagged.assign(everything=0).groupby("everything").agg(**measures)
        return whole.reset_index(drop=True)
    # observed=False keeps an hour band that has no orders, so the gap is visible.
    return flagged.groupby(by, observed=False).agg(**measures).reset_index()


def add_ratios(totals: pd.DataFrame) -> pd.DataFrame:
    """Every measure that is one total divided by another."""
    orders = totals["orders"]
    per_order = {f"{name}_per_order": per(totals[name], orders) for name in MONEY[:-1]}
    return totals.assign(
        net_gmv=totals["gmv"] - totals["refund_amount"],
        **per_order,
        refund_rate_pct=100 * per(totals["refund_amount"], totals["gmv"]),
        on_time_pct=100 * per(totals["on_time_orders"], orders),
        within_10_pct=100 * per(totals["within_10_orders"], orders),
        within_15_pct=100 * per(totals["within_15_orders"], orders),
        average_minutes=per(totals["delivery_minutes_total"], orders),
    )


def cancellations(delivered: pd.DataFrame, cancelled: pd.DataFrame) -> pd.DataFrame:
    """Cancelled orders as a share of delivered and cancelled orders, night and day."""
    delivered_orders = delivered.groupby("period").size().rename("delivered_orders")
    counts = delivered_orders.to_frame().join(
        cancelled.groupby("period").size().rename("cancelled_orders"), how="left"
    )
    counts = counts.fillna({"cancelled_orders": 0}).astype("int64").reset_index()
    placed = counts["delivered_orders"] + counts["cancelled_orders"]
    return counts.assign(cancelled_pct=100 * per(counts["cancelled_orders"], placed))


def break_even_orders(direct_per_order: pd.Series, night_store_cost: float) -> pd.Series:
    """Orders one store needs in one night to pay its night cost.

    Missing if an order earns nothing or loses money: no volume would be enough.
    """
    return night_store_cost / direct_per_order.where(direct_per_order > 0)
