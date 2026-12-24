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


def repeat_rate(night_customers: pd.Series) -> pd.DataFrame:
    """Customers with two or more night orders, among those with at least one.

    `night_customers` holds the customer of each night order.
    """
    orders = night_customers.value_counts()
    totals = pd.DataFrame(
        {"night_customers": [len(orders)], "repeat_customers": [int((orders >= 2).sum())]}
    )
    return totals.assign(
        repeat_rate_pct=100 * per(totals["repeat_customers"], totals["night_customers"])
    )


def orders_per_user(night_customers: pd.Series, groups: pd.DataFrame) -> pd.DataFrame:
    """Night orders per assigned user in each group, and the lift of free delivery over control.

    Every assigned user counts, including those who never ordered.
    """
    users = groups["experiment_group"].value_counts()
    ordered = night_customers.map(groups.set_index("customer_id")["experiment_group"])
    orders = ordered.value_counts()
    totals = pd.DataFrame(
        {
            f"{name}_{measure}": [int(counts.get(group, 0))]
            for name, group in (("free", "free_delivery"), ("control", "control"))
            for measure, counts in (("users", users), ("night_orders", orders))
        }
    )
    free = per(totals["free_night_orders"], totals["free_users"])
    control = per(totals["control_night_orders"], totals["control_users"])
    return pd.DataFrame(
        {
            "free_users": totals["free_users"],
            "free_night_orders": totals["free_night_orders"],
            "free_orders_per_user": free,
            "control_users": totals["control_users"],
            "control_night_orders": totals["control_night_orders"],
            "control_orders_per_user": control,
            "lift_pct": 100 * per(free - control, control),
        }
    )


# What is divided by what in the experiment. The names on the right are columns of the user
# table, added up over a group; "users" is everyone assigned to it, with or without orders.
EXPERIMENT_RATIOS = {
    "night_orders_per_user": ("night_orders", "users"),
    "night_order_incidence": ("any_night_order", "users"),
    "night_contribution_per_user": ("night_contribution", "users"),
    "night_gmv_per_order": ("night_gmv", "night_orders"),
    "night_orders_per_night_customer": ("night_orders", "any_night_order"),
    "all_contribution_per_user": ("all_contribution", "users"),
    "night_contribution_after_22pct_refunds_per_user": (
        "night_contribution_after_22pct_refunds",
        "users",
    ),
    "night_contribution_after_100pct_refunds_per_user": (
        "night_contribution_after_100pct_refunds",
        "users",
    ),
    "night_orders_placed_per_user": ("night_orders_placed", "users"),
}


def lift_pct(free: pd.Series, control: pd.Series) -> pd.Series:
    """Free delivery against control, in %. Missing unless the control value is above zero.

    With -55 in control and 25 in free, the formula would give -146% for what is a gain.
    """
    return 100 * per(free - control, control.where(control > 0, 0))
