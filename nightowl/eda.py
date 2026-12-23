"""Exploratory tables (Part 4 of the M2 plan). They describe; they prove no cause.

Every table covers orders since launch and holds group totals only: no order,
customer or rider ID. E7 (cancellations) and refunds by city and hour (E4) need
nothing extra here, because unit_economics.py already has them.
"""

import math

import pandas as pd

from nightowl.config import NIGHT_END_HOUR
from nightowl.metrics import per, summarise
from nightowl.unit_economics import margin_build_up, night_orders

ALL = "All"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# Both promo codes give 15% off, up to this many rupees.
DISCOUNT_CAP = 75.0


def explore(orders: pd.DataFrame, store_nights: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Every exploratory table, by name."""
    recent = orders[orders["since_launch"]]
    night = night_orders(orders)
    # Each order counts twice: once for its city and once for all cities together.
    with_all = pd.concat([recent.assign(city=ALL), recent], ignore_index=True)
    by_city = summarise(with_all, ["city", "period"])
    return {
        "orders_by_hour": _orders_by_hour(recent),
        "orders_by_weekday": _orders_by_weekday(recent),
        "orders_by_week": _orders_by_week(recent),
        "baskets": _baskets(with_all),
        "service": _service(with_all, by_city),
        "refund_rates": by_city[["city", "period", "orders", "refund_amount", "refund_rate_pct"]],
        "promos": _promos(recent),
        "night_customers": _night_customers(night),
        "night_stores": _volume_and_margin(night, store_nights, ["city", "store_id"]),
        "night_city_weeks": _volume_and_margin(night, store_nights, ["city", "week"]),
    }


def _orders_by_hour(orders: pd.DataFrame) -> pd.DataFrame:
    """E1: all 24 hours, including those with no orders."""
    counts = orders["hour"].value_counts().reindex(range(24), fill_value=0)
    period = ["night" if hour < NIGHT_END_HOUR else "day" for hour in counts.index]
    return pd.DataFrame({"hour": counts.index, "period": period, "orders": counts.to_numpy()})


def _orders_by_weekday(orders: pd.DataFrame) -> pd.DataFrame:
    """E1: by the date of the order, so 02:00 on Tuesday counts as Tuesday."""
    names = pd.Categorical.from_codes(
        orders["order_date"].dt.day_of_week.to_numpy(), categories=WEEKDAYS
    )
    counts = orders.assign(weekday=names).groupby(["period", "weekday"], observed=False).size()
    return counts.rename("orders").reset_index().astype({"weekday": "str"})


def _orders_by_week(orders: pd.DataFrame) -> pd.DataFrame:
    """E1: also as an index, so that night and day fit on one scale."""
    table = orders.groupby(["period", "week"]).size().rename("orders").reset_index()
    first = table.groupby("period")["orders"].transform("first")
    return table.assign(index_first_week_100=100 * table["orders"] / first)


def _baskets(orders: pd.DataFrame) -> pd.DataFrame:
    """E2: the median sits beside the mean, because a few large orders lift the mean."""
    grouped = orders.groupby(["city", "period"])["gmv"]
    return grouped.agg(orders="size", mean_gmv="mean", median_gmv="median").reset_index()


def _service(orders: pd.DataFrame, by_city: pd.DataFrame) -> pd.DataFrame:
    """E3: on-time compares different promises, so actual minutes sit beside it."""
    promised = orders.groupby(["city", "period"])["promised_minutes"].agg(
        lambda minutes: " or ".join(str(value) for value in sorted(minutes.unique()))
    )
    columns = ["on_time_pct", "average_minutes", "within_10_pct", "within_15_pct"]
    table = by_city[["city", "period", "orders", *columns]]
    return table.merge(promised.reset_index(), on=["city", "period"], validate="one_to_one")


def _promos(orders: pd.DataFrame) -> pd.DataFrame:
    """E5: how often a promo is used and how often its cap limits the discount."""
    named = orders.assign(
        promo_code=orders["promo_code"].replace("", "none"),
        at_cap=orders["discount"] == DISCOUNT_CAP,
    )
    table = (
        named.groupby(["period", "promo_code"])
        .agg(
            orders=("discount", "size"),
            average_discount=("discount", "mean"),
            at_cap_pct=("at_cap", "mean"),
        )
        .reset_index()
    )
    in_period = table.groupby("period")["orders"].transform("sum")
    return table.assign(
        at_cap_pct=100 * table["at_cap_pct"],
        share_of_orders_pct=100 * table["orders"] / in_period,
    )


def _night_customers(night: pd.DataFrame) -> pd.DataFrame:
    """E6: totals only."""
    orders = night.groupby("customer_id").size()
    return pd.DataFrame(
        {
            "customers": [len(orders)],
            "orders": [orders.sum()],
            "average_orders": [orders.mean()],
            "median_orders": [orders.median()],
            "most_orders": [orders.max()],
            "top_10_pct_share_of_orders_pct": [top_customers_share(orders)],
        }
    )


def top_customers_share(orders_per_customer: pd.Series) -> float:
    """Percentage of orders placed by the busiest 10% of customers, rounded up to a person."""
    busiest = math.ceil(len(orders_per_customer) / 10)
    return 100 * orders_per_customer.nlargest(busiest).sum() / orders_per_customer.sum()


def _volume_and_margin(
    night: pd.DataFrame, store_nights: pd.DataFrame, by: list[str]
) -> pd.DataFrame:
    """E8 and E9: margin beside the two things that move it, volume and earnings per order."""
    table = margin_build_up(night, store_nights, by)
    nights = store_nights.groupby(by).size().rename("store_nights").reset_index()
    table = table.merge(nights, on=by, validate="one_to_one")
    return table.assign(orders_per_store_night=per(table["orders"], table["store_nights"]))[
        [
            *by,
            "orders",
            "orders_per_store_night",
            "direct_contribution_per_order",
            "margin_per_order",
            "margin",
        ]
    ]
