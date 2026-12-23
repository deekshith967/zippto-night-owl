"""Night margin by city, hour, week and store (Parts 2, 3 and 6 of the M2 plan).

The official margin includes the ₹2,300 cost of every store-night. A store-night
without orders keeps its cost on an "idle" line, so no cost can disappear.
"""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from nightowl.clean import read_stores
from nightowl.config import HOUR_BANDS, NIGHT_END_HOUR
from nightowl.metrics import break_even_orders, cancellations, per, summarise
from nightowl.model import (
    Costs,
    add_economics,
    allocate_store_cost,
    build_store_nights,
    load_cancelled_orders,
    load_clean_orders,
    read_costs,
)

NIGHT_BANDS = [band for band, (_, last) in HOUR_BANDS.items() if last < NIGHT_END_HOUR]
IDLE = "idle"
STORE_COUNTS = [4, 3, 2]
BUSY_QUANTILE = 0.95


@dataclass(frozen=True)
class Economics:
    """Every order with its costs, every store-night, and the tables built from them."""

    costs: Costs
    orders: pd.DataFrame
    store_nights: pd.DataFrame
    cancelled: pd.DataFrame
    tables: dict[str, pd.DataFrame]


def calculate(raw_dir: Path, data_dir: Path, nights: pd.DatetimeIndex) -> Economics:
    """From the files M1 checked to the unit economics tables."""
    costs = read_costs(raw_dir)
    orders = add_economics(load_clean_orders(raw_dir, data_dir), costs)
    cancelled = load_cancelled_orders(raw_dir, data_dir)
    store_nights = build_store_nights(orders, read_stores(raw_dir), costs, nights)
    orders = allocate_store_cost(orders, store_nights)
    tables = build_tables(orders, store_nights, cancelled, costs)
    return Economics(costs, orders, store_nights, cancelled, tables)


def night_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """Night orders since launch, with the four night hours as the only bands."""
    night = orders[orders["since_launch"] & (orders["period"] == "night")]
    return night.assign(hour_band=night["hour_band"].cat.set_categories(NIGHT_BANDS))


def build_tables(
    orders: pd.DataFrame, store_nights: pd.DataFrame, cancelled: pd.DataFrame, costs: Costs
) -> dict[str, pd.DataFrame]:
    """Every unit economics table. `orders` must already carry its share of store cost."""
    since_launch = orders[orders["since_launch"]]
    night = night_orders(orders)
    night_groups = {
        "night_total": [],
        "night_by_city": ["city"],
        "night_by_hour": ["hour_band"],
        "night_by_city_hour": ["city", "hour_band"],
        "night_by_week": ["week"],
        "night_by_city_week": ["city", "week"],
        "night_by_store": ["city", "store_id"],
    }
    margins = {
        name: refund_views(margin_build_up(night, store_nights, by), costs)
        for name, by in night_groups.items()
    }
    return {
        "period": summarise(since_launch, ["period"]),
        "all_orders_by_city": summarise(since_launch, ["city"]),
        "all_orders_by_city_band": margin_build_up(
            since_launch, store_nights, ["city", "hour_band"]
        ),
        **margins,
        "hour_views": hour_views(night, store_nights, costs),
        "break_even": break_even(night, store_nights, costs),
        "store_scenario": store_scenario(store_nights, costs, STORE_COUNTS),
        "cancellations": cancellations(since_launch, cancelled[cancelled["since_launch"]]),
    }


def margin_build_up(
    orders: pd.DataFrame, store_nights: pd.DataFrame, by: list[str]
) -> pd.DataFrame:
    """From GMV to margin. Tables split by hour get an extra idle line."""
    table = summarise(orders, by)
    if not by:
        return _add_margin(table.assign(store_cost=store_nights["store_cost"].sum()))

    shared = orders.groupby(by, observed=False)["store_cost"].sum().reset_index()
    table = table.merge(shared, on=by, validate="one_to_one")
    if "hour_band" in by:
        table = pd.concat(
            [table.astype({"hour_band": "str"}), _idle_lines(store_nights, by)], ignore_index=True
        )
        amounts = _amounts(table)
        table = table.fillna(dict.fromkeys(amounts, 0)).astype({"orders": "int64"})
        return _add_margin(table.sort_values(by, ignore_index=True))

    # An outer join keeps a group that has a store cost but no orders.
    idle = store_nights.groupby(by, as_index=False)["idle_cost"].sum()
    table = table.merge(idle, on=by, how="outer", validate="one_to_one")
    table = table.fillna(dict.fromkeys([*_amounts(table), "idle_cost"], 0))
    table = table.assign(store_cost=table["store_cost"] + table["idle_cost"])
    return _add_margin(table.drop(columns="idle_cost").astype({"orders": "int64"}))


def _amounts(table: pd.DataFrame) -> list[str]:
    """Columns where nothing means zero. Ratios are left out: nothing means unknown."""
    ratios = ("_per_order", "_pct", "average_minutes")
    return [n for n in table.select_dtypes("number") if not n.endswith(ratios) and n != "week"]


def _idle_lines(store_nights: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    keys = [name for name in by if name != "hour_band"]
    if keys:
        idle = store_nights.groupby(keys, as_index=False)["idle_cost"].sum()
    else:
        idle = pd.DataFrame({"idle_cost": [store_nights["idle_cost"].sum()]})
    return idle.rename(columns={"idle_cost": "store_cost"}).assign(hour_band=IDLE)


def _add_margin(table: pd.DataFrame) -> pd.DataFrame:
    margin = table["direct_contribution"] - table["store_cost"]
    return table.assign(
        margin=margin,
        store_cost_per_order=per(table["store_cost"], table["orders"]),
        margin_per_order=per(margin, table["orders"]),
    )


def refund_views(table: pd.DataFrame, costs: Costs) -> pd.DataFrame:
    """Two extra views beside the official margin, which never deducts refunds.

    22% (the goods margin) is the main sensitivity. 100% is a cautious downside,
    not a proven loss.
    """
    after_22 = table["margin"] - costs.goods_margin * table["refund_amount"]
    after_100 = table["margin"] - table["refund_amount"]
    return table.assign(
        margin_after_22pct_refunds=after_22,
        margin_after_100pct_refunds=after_100,
        margin_after_22pct_refunds_per_order=per(after_22, table["orders"]),
        margin_after_100pct_refunds_per_order=per(after_100, table["orders"]),
    )


def hour_views(orders: pd.DataFrame, store_nights: pd.DataFrame, costs: Costs) -> pd.DataFrame:
    """The store cost shared by order (official) beside an equal split over the four hours.

    The equal split charges every hour of every store-night, even without orders,
    so it needs no idle line.
    """
    hours = margin_build_up(orders, store_nights, ["hour_band"])
    per_hour = len(store_nights) * costs.night_store / len(NIGHT_BANDS)
    equal_cost = (hours["hour_band"] != IDLE) * per_hour
    equal_margin = hours["direct_contribution"] - equal_cost
    return pd.DataFrame(
        {
            "hour_band": hours["hour_band"],
            "orders": hours["orders"],
            "direct_contribution": hours["direct_contribution"],
            "direct_contribution_per_order": hours["direct_contribution_per_order"],
            "official_store_cost": hours["store_cost"],
            "official_margin": hours["margin"],
            "official_margin_per_order": hours["margin_per_order"],
            "equal_hours_store_cost": equal_cost,
            "equal_hours_margin": equal_margin,
            "equal_hours_margin_per_order": per(equal_margin, hours["orders"]),
        }
    )


def break_even(orders: pd.DataFrame, store_nights: pd.DataFrame, costs: Costs) -> pd.DataFrame:
    """Orders each store gets in a night beside the orders it needs, for all cities and each."""
    # Rounding is only for this comparison: a sum worth exactly ₹2,300 can come out
    # as 2299.9999999999995 in floating point.
    covers = store_nights["direct_contribution"].round(4) >= store_nights["store_cost"]
    nights = store_nights.assign(covers=covers)
    grouped = pd.concat([nights.assign(city="All"), nights]).groupby("city")
    counts = grouped.agg(
        orders=("orders", "sum"),
        store_nights=("orders", "size"),
        fewest_orders=("orders", "min"),
        median_orders=("orders", "median"),
        most_orders=("orders", "max"),
        store_nights_covering_cost=("covers", "sum"),
    ).reset_index()
    direct = summarise(pd.concat([orders.assign(city="All"), orders]), ["city"])
    table = counts.merge(direct[["city", "direct_contribution_per_order"]], on="city", how="left")
    return table.assign(
        orders_per_store_night=table["orders"] / table["store_nights"],
        break_even_orders=break_even_orders(
            table["direct_contribution_per_order"], costs.night_store
        ),
    )


def store_scenario(
    store_nights: pd.DataFrame, costs: Costs, store_counts: list[int]
) -> pd.DataFrame:
    """Hypothetical: the same orders served from a different number of stores.

    It assumes no order is lost, delivery stays as fast, rider cost does not rise,
    and a closed store saves its whole night cost. The data tests none of these.
    """
    usually_at_most = store_nights["orders"].quantile(BUSY_QUANTILE)
    busiest = store_nights["orders"].max()
    rows = []
    for city, group in store_nights.groupby("city"):
        nightly = group.groupby("night")["orders"].sum()
        direct = group["direct_contribution"].sum()
        for stores in store_counts:
            each = nightly / stores
            margin = direct - stores * len(nightly) * costs.night_store
            rows.append(
                {
                    "city": city,
                    "stores": stores,
                    "is_today": stores == group["store_id"].nunique(),
                    "orders": int(nightly.sum()),
                    "margin": margin,
                    "orders_per_store_night": each.mean(),
                    "rarely_seen": bool(each.mean() > usually_at_most),
                    "nights_above_busiest": int((each > busiest).sum()),
                }
            )
    table = pd.DataFrame(rows)
    return table.assign(margin_per_order=per(table["margin"], table["orders"]))
