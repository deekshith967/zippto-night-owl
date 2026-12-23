"""Costs, order economics and store-nights (Parts 2 and 7 of the M2 plan).

Reads what M1 wrote and refuses it if any file has changed since. Nothing here
writes files or rounds a number.
"""

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from nightowl.clean import read_orders, read_stores, standardise, verify_raw_files
from nightowl.config import HOUR_BANDS, NIGHT_END_HOUR, NIGHT_LAUNCH, WINDOW_START

SUMMARY_FILE = "audit/dq_summary.json"
ORDERS_FILE = "processed/orders_clean.parquet"
LEDGER_FILE = "audit/row_ledger.parquet"

EXPERIMENT_GROUPS = ("free_delivery", "control")

BAND_OF_HOUR = {
    hour: band for band, (first, last) in HOUR_BANDS.items() for hour in range(first, last + 1)
}


class ModelError(Exception):
    """The input cannot be used, so the calculation stopped."""


@dataclass(frozen=True)
class Costs:
    """Unit costs in rupees, as supplied."""

    goods_margin: float
    packaging: float
    night_store: float
    rider_by_hour: tuple[float, ...]  # position 0 is the hour from 00:00


# --- Loading ------------------------------------------------------------------


def read_costs(raw_dir: Path) -> Costs:
    """Read both cost files. Every cost must be a number that is zero or more."""
    sheet = json.loads((raw_dir / "cost_sheet.json").read_text(encoding="utf-8"))
    return Costs(
        goods_margin=_cost(sheet, "gross_margin_on_goods"),
        packaging=_cost(sheet, "packaging_cost_per_order"),
        night_store=_cost(sheet, "night_store_cost_per_store_per_night_inr"),
        rider_by_hour=_rider_costs(raw_dir / "cost_rider_by_hour.csv"),
    )


def _cost(sheet: dict[str, Any], name: str) -> float:
    value = sheet.get(name)
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    if not is_number or not math.isfinite(value) or value < 0:
        raise ModelError(f"cost_sheet.json: {name} must be a number of zero or more, got {value!r}")
    return float(value)


def _rider_costs(path: Path) -> tuple[float, ...]:
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    costs = pd.to_numeric(table["rider_cost_per_order"], errors="coerce")
    if sorted(table["hour"]) != sorted(str(hour) for hour in range(24)):
        raise ModelError("rider cost file must have each hour from 0 to 23 exactly once")
    if not costs.between(0, float("inf"), inclusive="left").all():
        raise ModelError("rider cost must be a number of zero or more for every hour")
    by_hour = pd.Series(costs.to_numpy(), index=table["hour"].astype("int64")).sort_index()
    return tuple(float(cost) for cost in by_hour)


def read_groups(raw_dir: Path) -> pd.DataFrame:
    """The experiment group of every assigned user, one row each."""
    table = pd.read_csv(raw_dir / "experiment_assignment.csv", dtype=str, keep_default_na=False)[
        ["customer_id", "experiment_group"]
    ]
    if table["customer_id"].duplicated().any():
        raise ModelError("experiment_assignment.csv lists a customer more than once")
    if not table["experiment_group"].isin(EXPERIMENT_GROUPS).all():
        raise ModelError("experiment_assignment.csv has an unknown group")
    if set(table["experiment_group"]) != set(EXPERIMENT_GROUPS):
        raise ModelError("experiment_assignment.csv has a group with no users")
    return table


def load_clean_orders(raw_dir: Path, data_dir: Path) -> pd.DataFrame:
    """The clean orders, exactly as M1 checked them."""
    verify_m1_outputs(raw_dir, data_dir)
    return pd.read_parquet(data_dir / ORDERS_FILE)


def load_cancelled_orders(raw_dir: Path, data_dir: Path) -> pd.DataFrame:
    """Cancelled orders, which the clean table leaves out.

    The M1 ledger says which raw rows they are. It has already set aside second
    copies and test orders. The M1 rules then give each row its IST time and city.
    """
    verify_m1_outputs(raw_dir, data_dir)
    ledger = pd.read_parquet(data_dir / LEDGER_FILE)
    wanted = ledger.loc[ledger["outcome"] == "cancelled", "raw_row"]
    raw = read_orders(raw_dir)
    rows = raw[raw["raw_row"].isin(wanted)].reset_index(drop=True)
    standard = standardise(rows, read_stores(raw_dir))
    columns = ["order_id", "store_id", "city", "order_time_ist"]
    return add_time_parts(standard[columns])


def verify_m1_outputs(raw_dir: Path, data_dir: Path) -> dict[str, Any]:
    """U1: the raw files and the M1 outputs are the ones M1 checked. Returns its summary."""
    path = data_dir / SUMMARY_FILE
    advice = "run: python -m nightowl.pipeline clean"
    if not path.is_file():
        raise ModelError(f"{path.name} is missing; {advice}")
    summary = json.loads(path.read_text(encoding="utf-8"))
    if summary.get("status") != "passed":
        raise ModelError(f"the last cleaning run did not pass; {advice}")
    for name in (ORDERS_FILE, LEDGER_FILE):
        file = data_dir / name
        digest = hashlib.sha256(file.read_bytes()).hexdigest() if file.is_file() else None
        if digest != summary["output_sha256"][name]:
            raise ModelError(f"{file.name} is missing or has changed since cleaning; {advice}")
    verify_raw_files(raw_dir, summary["raw_sha256"])
    return summary


# --- Orders -------------------------------------------------------------------


def add_time_parts(orders: pd.DataFrame) -> pd.DataFrame:
    """Hour, band, night or day, date and week, all from the order's own IST time."""
    time = orders["order_time_ist"]
    hour = time.dt.hour
    return orders.assign(
        order_date=time.dt.normalize(),
        hour=hour,
        hour_band=pd.Categorical(hour.map(BAND_OF_HOUR), categories=list(HOUR_BANDS)),
        period=(hour < NIGHT_END_HOUR).map({True: "night", False: "day"}),
        week=(time - WINDOW_START).dt.days // 7 + 1,
        since_launch=time >= NIGHT_LAUNCH,
    )


def add_economics(orders: pd.DataFrame, costs: Costs) -> pd.DataFrame:
    """What each order earns before the night store cost."""
    timed = add_time_parts(orders)
    goods_margin = costs.goods_margin * (timed["gmv"] - timed["discount"])
    net_revenue = goods_margin + timed["delivery_fee"]
    rider_cost = timed["hour"].map(dict(enumerate(costs.rider_by_hour)))
    return timed.assign(
        goods_margin=goods_margin,
        net_revenue=net_revenue,
        rider_cost=rider_cost,
        packaging_cost=costs.packaging,
        direct_contribution=net_revenue - rider_cost - costs.packaging,
    )


# --- Store-nights -------------------------------------------------------------


def night_stores(stores: pd.DataFrame) -> pd.DataFrame:
    """The stores that open at night."""
    if not stores["night_enabled"].isin(["True", "False"]).all():
        raise ModelError("stores.csv: night_enabled must be True or False for every store")
    return stores.loc[stores["night_enabled"] == "True", ["store_id", "city"]]


def build_store_nights(
    orders: pd.DataFrame, stores: pd.DataFrame, costs: Costs, nights: pd.DatetimeIndex
) -> pd.DataFrame:
    """One row for every night store on every night, with or without orders.

    The store cost is "shared" if the store had orders that night, and "idle" if not.
    """
    grid = night_stores(stores).merge(pd.DataFrame({"night": nights}), how="cross")
    night_orders = orders[orders["period"] == "night"]
    totals = night_orders.groupby(["store_id", "order_date"], as_index=False).agg(
        orders=("gmv", "size"), direct_contribution=("direct_contribution", "sum")
    )
    table = grid.merge(
        totals.rename(columns={"order_date": "night"}),
        on=["store_id", "night"],
        how="left",
        validate="one_to_one",
    ).fillna({"orders": 0, "direct_contribution": 0.0})
    if table["orders"].sum() != len(night_orders):
        extra = len(night_orders) - int(table["orders"].sum())
        raise ModelError(
            f"{extra} night order(s) at a store that is closed at night, or outside the nights"
        )
    has_orders = table["orders"] > 0
    return table.assign(
        week=(table["night"] - WINDOW_START).dt.days // 7 + 1,
        orders=table["orders"].astype("int64"),
        store_cost=costs.night_store,
        shared_cost=costs.night_store * has_orders,
        idle_cost=costs.night_store * ~has_orders,
    )


def allocate_store_cost(orders: pd.DataFrame, store_nights: pd.DataFrame) -> pd.DataFrame:
    """Give each night order an equal part of its store's cost that night. Day orders get 0."""
    busy = store_nights[store_nights["orders"] > 0]
    per_order = pd.DataFrame(
        {
            "store_id": busy["store_id"],
            "order_date": busy["night"],
            "period": "night",
            "store_cost": busy["shared_cost"] / busy["orders"],
        }
    )
    shared = orders.merge(
        per_order, on=["store_id", "order_date", "period"], how="left", validate="many_to_one"
    )
    return shared.assign(store_cost=shared["store_cost"].fillna(0.0))
