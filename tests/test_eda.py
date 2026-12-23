"""The exploratory tables, against the hand-worked example."""

import json

import pandas as pd
import pytest

from nightowl.economics_checks import check_no_ids
from nightowl.eda import explore, top_customers_share


@pytest.fixture(scope="module")
def tables(example):
    return explore(example.orders, example.store_nights)


def test_orders_by_hour(tables):
    hours = tables["orders_by_hour"]
    assert hours["hour"].tolist() == list(range(24))
    counts = hours.set_index("hour")["orders"]
    assert counts[counts > 0].to_dict() == {0: 1, 1: 1, 3: 1, 4: 1, 22: 1}
    assert hours.set_index("hour")["period"].tolist() == ["night"] * 4 + ["day"] * 20


def test_orders_by_weekday(tables):
    table = tables["orders_by_weekday"].set_index(["period", "weekday"])["orders"]
    # 28 September 2026 is a Monday. Order 3 was placed at 01:30 on Tuesday.
    assert table["night"].to_dict() == {"Mon": 2, "Tue": 1} | dict.fromkeys(
        ("Wed", "Thu", "Fri", "Sat", "Sun"), 0
    )
    assert table["day"].sum() == 2
    assert list(table["night"].index) == ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def test_orders_by_week_with_the_first_week_as_100(example):
    later = example.orders.iloc[[0]].assign(week=10)
    orders = pd.concat([example.orders, later], ignore_index=True)
    table = explore(orders, example.store_nights)["orders_by_week"]
    night = table[table["period"] == "night"].set_index("week")
    assert night["orders"].to_dict() == {9: 3, 10: 1}
    assert night["index_first_week_100"].to_dict() == pytest.approx({9: 100, 10: 100 / 3})


def test_baskets_by_hand(tables):
    table = tables["baskets"].set_index(["city", "period"])
    assert table["mean_gmv"].to_dict() == {
        ("All", "day"): 800,
        ("All", "night"): 400,
        ("Bengaluru", "day"): 800,
        ("Bengaluru", "night"): 450,
        ("Hyderabad", "night"): 300,
    }
    assert table.loc[("All", "night"), "median_gmv"] == 400
    assert table.loc[("All", "day"), "median_gmv"] == 800
    assert table.loc[("All", "night"), "orders"] == 3


def test_median_is_not_the_mean(example):
    orders = example.orders.copy()
    orders.loc[orders["order_id"] == "O0000001", "gmv"] = 5000.0
    table = explore(orders, example.store_nights)["baskets"].set_index(["city", "period"])
    assert table.loc[("All", "night"), "mean_gmv"] == 1900
    assert table.loc[("All", "night"), "median_gmv"] == 400


def test_service_by_hand(tables):
    table = tables["service"].set_index(["city", "period"])
    night, day = table.loc[("All", "night")], table.loc[("All", "day")]
    assert (night["promised_minutes"], day["promised_minutes"]) == ("15", "10")
    assert night["on_time_pct"] == pytest.approx(200 / 3)
    assert day["on_time_pct"] == 50
    assert (night["average_minutes"], day["average_minutes"]) == (14, 13)
    assert night["within_10_pct"] == pytest.approx(100 / 3)
    assert night["within_15_pct"] == pytest.approx(200 / 3)
    assert table.loc[("Hyderabad", "night"), "on_time_pct"] == 0


def test_refund_counts_in_the_hour_of_its_order(example, tables):
    # The refund of order 2 was recorded at 09:59:59. Using that time would give
    # 0% for the night instead of 8.33%.
    refund_time = example.orders.set_index("order_id").loc["O0000002", "refund_time_ist"]
    assert refund_time == pd.Timestamp("2026-09-28 09:59:59")
    table = tables["refund_rates"].set_index(["city", "period"])["refund_rate_pct"]
    assert table["All", "night"] == pytest.approx(100 / 12)
    assert table["All", "day"] == 0
    assert table["Bengaluru", "night"] == pytest.approx(100 / 9)
    assert table["Hyderabad", "night"] == 0


def test_promos_by_hand(tables):
    table = tables["promos"].set_index(["period", "promo_code"])
    night = table.loc[("night", "NIGHT15")]
    assert (night["orders"], night["average_discount"], night["at_cap_pct"]) == (1, 50, 0)
    assert night["share_of_orders_pct"] == pytest.approx(100 / 3)
    day = table.loc[("day", "SAVE15")]
    assert (day["orders"], day["average_discount"], day["at_cap_pct"]) == (1, 75, 100)
    assert table.loc[("night", "none"), "orders"] == 2
    assert table.loc[("night", "none"), "average_discount"] == 0


def test_night_customers_by_hand(tables):
    row = tables["night_customers"].iloc[0]
    assert (row["customers"], row["orders"], row["most_orders"]) == (2, 3, 2)
    assert (row["average_orders"], row["median_orders"]) == (1.5, 1.5)
    assert row["top_10_pct_share_of_orders_pct"] == pytest.approx(200 / 3)


def test_share_of_the_top_10_percent():
    # 20 customers: two with 10 orders and 18 with 1. The top 10% is 2 customers.
    orders = pd.Series([10, 10] + [1] * 18)
    assert top_customers_share(orders) == pytest.approx(100 * 20 / 38)
    # 21 customers: the top 10% is rounded up to 3.
    assert top_customers_share(pd.Series([10, 10] + [1] * 19)) == pytest.approx(100 * 21 / 39)


def test_city_weeks_by_hand(tables):
    table = tables["night_city_weeks"].set_index(["city", "week"])
    assert table.loc[("Bengaluru", 9), "orders_per_store_night"] == 1
    assert table.loc[("Bengaluru", 9), "direct_contribution_per_order"] == pytest.approx(41)
    assert table.loc[("Bengaluru", 9), "margin_per_order"] == pytest.approx(-2259)
    assert table.loc[("Hyderabad", 9), "orders_per_store_night"] == 0.5


def test_stores_by_hand(tables):
    # Store A had 2 orders on two nights and store B had 1.
    table = tables["night_stores"].set_index("store_id")
    assert table["orders_per_store_night"].to_dict() == {"SBEN00": 1, "SHYD00": 0.5}
    assert table["margin"].to_dict() == pytest.approx({"SBEN00": -4518, "SHYD00": -4574})


def test_orders_before_launch_are_left_out(tables):
    assert tables["orders_by_hour"]["orders"].sum() == 5
    assert tables["orders_by_week"]["week"].min() == 9


def test_no_table_holds_an_id(tables):
    texts = {name: json.dumps(table.astype("str").to_dict()) for name, table in tables.items()}
    assert all(check.passed for check in check_no_ids(texts))
    for table in tables.values():
        assert not {"order_id", "customer_id", "rider_id"} & set(table.columns)
