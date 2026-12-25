"""The dashboard on the full dataset: all 22,440 choices of filters, and what stays hidden.

Every choice is worked out again from single orders, without the grouped tables and without
the project's cost, metric or grouping code. Skipped if the raw data is not present.
"""

import itertools
import json

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import linprog

from nightowl import dashboard, dashboard_data, disclosure
from nightowl.answers import load_inputs
from nightowl.config import DATA_DIR, LAUNCH_NIGHTS, OUTPUT_DIR, RAW_DIR
from nightowl.dashboard import (
    ALL_CITIES,
    BLOCKS,
    CITIES,
    EVERYONE,
    GROUPS,
    HOURS,
    NIGHT_HOURS,
    Choice,
    explore,
    read_tables,
)
from tests.test_dashboard_data import published_rows

FILE = OUTPUT_DIR / "dashboard.json"
pytestmark = [
    pytest.mark.real_data,
    pytest.mark.skipif(
        not (RAW_DIR / "orders.csv").exists() or not FILE.exists(),
        reason="data/raw/orders.csv or outputs/dashboard.json is not present",
    ),
]
RANGES = list(itertools.combinations_with_replacement(range(1, 17), 2))
HOUR_NUMBERS = {
    "all hours": range(24),
    "night": range(4),
    "day": range(4, 24),
    **{f"0{hour}": [hour] for hour in range(4)},
    "06-11": range(6, 12),
    "12-16": range(12, 17),
    "17-21": range(17, 22),
    "22-23": range(22, 24),
}


@pytest.fixture(scope="module")
def tables():
    return read_tables(json.loads(FILE.read_bytes()))


@pytest.fixture(scope="module")
def single_orders():
    """The clean orders with their own calculation of cost, week, and share of the store cost."""
    orders = pd.read_parquet(DATA_DIR / "processed" / "orders_clean.parquet")
    groups = pd.read_csv(RAW_DIR / "experiment_assignment.csv", dtype=str)
    sheet = json.loads((RAW_DIR / "cost_sheet.json").read_text(encoding="utf-8"))
    rider = pd.read_csv(RAW_DIR / "cost_rider_by_hour.csv").set_index("hour")
    time = orders["order_time_ist"]
    hour = time.dt.hour
    earned = (
        sheet["gross_margin_on_goods"] * (orders["gmv"] - orders["discount"])
        + orders["delivery_fee"]
        - hour.map(rider["rider_cost_per_order"])
        - sheet["packaging_cost_per_order"]
    )
    night = orders["order_id"].where(hour < 4)
    in_store_night = night.groupby([orders["store_id"], time.dt.date]).transform("count")
    cost = sheet["night_store_cost_per_store_per_night_inr"] / in_store_night.where(hour < 4)
    return pd.DataFrame(
        {
            "customer": pd.factorize(orders["customer_id"])[0],
            "city": orders["city"],
            "group": orders["customer_id"].map(groups.set_index("customer_id")["experiment_group"]),
            "hour": hour,
            "week": (time - pd.Timestamp("2026-08-03")).dt.days // 7 + 1,
            "gmv": orders["gmv"],
            "earned": earned,
            "on_time": orders["delivered_minutes"].astype(float) <= orders["promised_minutes"],
            "store_cost": cost.fillna(0),
        }
    )


def test_there_are_22440_choices():
    assert len(HOURS) * (1 + len(CITIES)) * len(RANGES) * len(GROUPS) == 22_440
    assert set(HOUR_NUMBERS) == set(HOURS)


@pytest.mark.parametrize("hours", HOURS)
def test_every_choice_matches_the_single_orders(tables, single_orders, hours):
    at_hours = single_orders[single_orders["hour"].isin(HOUR_NUMBERS[hours])]
    compared = 0
    for city, group in itertools.product((ALL_CITIES, *CITIES), GROUPS):
        part = at_hours if city == ALL_CITIES else at_hours[at_hours["city"] == city]
        part = part if group == EVERYONE else part[part["group"] == group]
        columns = {name: part[name].to_numpy() for name in part}
        for first, last in RANGES:
            chosen = (columns["week"] >= first) & (columns["week"] <= last)
            found = explore(tables, Choice(city, hours, first, last, group))
            compare({name: values[chosen] for name, values in columns.items()}, found)
            check_status(found, hours, group, first, last)
            compared += 1
    assert compared == 2_040


def compare(orders: dict[str, np.ndarray], found: dashboard.Result) -> None:
    if found.status != dashboard.SHOWN:
        assert found == dashboard.Result(found.status)  # no number slips out
        return
    size = len(orders["gmv"])
    assert found.orders == size
    assert found.gmv == pytest.approx(orders["gmv"].sum(), abs=0.001)
    assert found.gmv_per_order == pytest.approx(orders["gmv"].mean(), abs=1e-6)
    earned = orders["earned"].sum() / size
    assert found.direct_contribution_per_order == pytest.approx(earned, abs=1e-6)
    assert found.on_time_pct == pytest.approx(100 * orders["on_time"].mean(), abs=1e-9)
    assert found.direct_contribution == pytest.approx(orders["earned"].sum(), abs=0.001)
    assert found.on_time_orders == orders["on_time"].sum()
    if found.margin_per_order is not None:
        assert found.margin == pytest.approx(found.margin_per_order * size, abs=0.001)
        margin = earned - orders["store_cost"].sum() / size
        assert found.margin_per_order == pytest.approx(margin, abs=1e-6)
    if found.repeat_rate_pct is not None:
        by_customer = np.bincount(orders["customer"])
        customers, repeat = (by_customer >= 1).sum(), (by_customer >= 2).sum()
        assert customers >= 100 and 10 <= repeat <= customers - 10
        half = 0.05 if customers >= 1_000 else 0.5
        assert abs(found.repeat_rate_pct - 100 * repeat / customers) <= half + 1e-9


def check_status(found: dashboard.Result, hours: str, group: str, first: int, last: int) -> None:
    """The rules written out a second time."""
    night = hours == "night" or hours in NIGHT_HOURS
    if night and last < 9:
        assert found.status == dashboard.NOT_LAUNCHED
    elif hours in NIGHT_HOURS and group != EVERYONE:
        whole = (max(first, 9), last) in ((9, 12), (13, 16), (9, 16))
        assert found.status == (dashboard.SHOWN if whole else dashboard.TOO_FEW)
    else:
        assert found.status == dashboard.SHOWN
    if found.status == dashboard.SHOWN:
        assert (found.margin_per_order is not None) == (night and group == EVERYONE)


def test_number_of_hidden_repeat_rates(tables):
    """No check in the command can tell if a few rates too many are hidden. This one can."""
    rates = tables["repeat_rates"]["repeat_rate_pct"]
    assert (len(rates), rates.isna().sum()) == (13_620, 263)


def test_store_tables_match_the_single_orders(tables, single_orders):
    stores = tables["stores"]
    assert stores["orders"].sum() == len(single_orders)
    assert stores["gmv"].sum() == pytest.approx(single_orders["gmv"].sum(), abs=0.01)
    costs = tables["store_costs"]
    assert (costs["store_cost"] == 7 * 2_300).all() and len(costs) == 16 * 8


def test_default_choice_gives_the_official_night_answers(tables):
    """The official page reads answers.json. The Explore page must open on the same figures."""
    saved = json.loads((OUTPUT_DIR / "answers.json").read_text(encoding="utf-8"))["answers"]
    official = {row["question_number"]: row["results"] for row in saved}
    found = explore(tables, Choice())
    night = {n: next(r for r in official[n] if r["period"] == "night") for n in (4, 5, 6)}
    assert found.gmv_per_order == pytest.approx(night[4]["average_order_value"], abs=1e-6)
    assert found.on_time_pct == pytest.approx(night[5]["on_time_pct"], abs=1e-6)
    assert found.margin_per_order == pytest.approx(night[6]["margin_per_order"], abs=1e-6)
    assert found.repeat_rate_pct == round(official[8][0]["repeat_rate_pct"], 1)
    day = next(row for row in official[6] if row["period"] == "day")
    by_day = explore(tables, Choice(hours="day"))
    assert by_day.direct_contribution_per_order == pytest.approx(day["margin_per_order"], abs=1e-6)


# --- What stays hidden ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def night_cells():
    """The approved orders of the night, with the customers behind each figure."""
    inputs = load_inputs(RAW_DIR, DATA_DIR, LAUNCH_NIGHTS)
    orders = dashboard_data.dashboard_orders(inputs.economics.orders, inputs.groups)
    return dashboard_data.rows_of(orders, "night_hours")


def test_unpublished_cells_are_the_risky_ones(night_cells):
    """The reason for the rule: single weeks have figures from fewer than five customers."""
    keys = ["city", "hour_band", "week", "experiment_group"]
    behind = disclosure.customers_behind(night_cells, keys)
    assert behind["customers"].min() >= 20  # so a limit of 20 customers would let them through
    assert (behind[list(disclosure.FIGURES)] < 5).any(axis=None)


@pytest.mark.parametrize("measure", ["orders", "discount", "late"])
def test_hidden_cells_cannot_be_pinned_down(night_cells, measure):
    """The lowest and highest value of each hidden cell that fits all published night tables.

    A hidden cell with fewer than five customers behind a figure must stay uncertain by at
    least half of its own value. Five late orders or more must stay possible.
    """
    keys = ["city", "hour_band", "week", "experiment_group"]
    cells = night_cells.assign(orders=1, late=~night_cells["on_time"]).groupby(keys)[measure].sum()
    behind = disclosure.customers_behind(night_cells, keys)
    risky = (behind[list(disclosure.FIGURES)] < 5).any(axis=1)
    rows = published_rows()
    checked = 0
    for city, (first, last) in itertools.product(CITIES, BLOCKS):
        names = list(
            itertools.product(
                [city], NIGHT_HOURS, range(first, last + 1), ("free_delivery", "control")
            )
        )
        true = cells.reindex(names).to_numpy(float)
        for place in np.flatnonzero(risky.reindex(names)):
            aim = np.eye(len(names))[place]
            ends = [
                linprog(sign * aim, A_eq=rows, b_eq=rows @ true, method="highs").fun * sign
                for sign in (1, -1)
            ]
            assert ends[1] - ends[0] >= 0.5 * true[place]
            assert measure != "late" or ends[1] >= 5
            checked += 1
    assert checked == risky.sum() > 0
