"""Margin tables, refund and hour views, break-even and the store scenario."""

import pandas as pd
import pytest

from nightowl.unit_economics import (
    break_even,
    hour_views,
    margin_build_up,
    refund_views,
    store_scenario,
)

STEPS = ["goods_margin", "delivery_fee", "rider_cost", "packaging_cost", "store_cost"]


@pytest.fixture
def cities(example, example_night):
    return margin_build_up(example_night, example.store_nights, ["city"]).set_index("city")


def test_night_margin_by_hand(example, example_night):
    total = margin_build_up(example_night, example.store_nights, []).iloc[0]
    assert total["store_cost"] == pytest.approx(9200)
    assert total["margin"] == pytest.approx(-9092)
    assert total["margin_per_order"] == pytest.approx(-3030.6667, abs=1e-4)


def test_city_margin_by_hand(cities):
    assert cities["margin"].to_dict() == pytest.approx({"Bengaluru": -4518, "Hyderabad": -4574})
    assert cities["margin_per_order"].to_dict() == pytest.approx(
        {"Bengaluru": -2259, "Hyderabad": -4574}
    )


def test_hour_table_has_an_idle_line_and_adds_up(example, example_night):
    hours = margin_build_up(example_night, example.store_nights, ["hour_band"])
    margin = hours.set_index("hour_band")["margin"]
    assert margin.to_dict() == pytest.approx(
        {"00": -1080, "01": -2274, "02": 0, "03": -1138, "idle": -4600}
    )
    assert margin.sum() == pytest.approx(-9092)


def test_city_by_hour_table_adds_up_to_each_city(example, cities, example_night):
    table = margin_build_up(example_night, example.store_nights, ["city", "hour_band"])
    margin = table.set_index(["city", "hour_band"])["margin"]
    assert margin["Bengaluru"].to_dict() == pytest.approx(
        {"00": -1080, "01": 0, "02": 0, "03": -1138, "idle": -2300}
    )
    assert margin["Hyderabad"].to_dict() == pytest.approx(
        {"00": 0, "01": -2274, "02": 0, "03": 0, "idle": -2300}
    )
    assert margin.groupby("city").sum().to_dict() == pytest.approx(cities["margin"].to_dict())


def test_cost_of_a_city_without_orders_still_appears(example, example_night):
    only_bengaluru = example_night[example_night["city"] == "Bengaluru"]
    quiet = example.store_nights.assign(
        orders=example.store_nights["orders"].where(example.store_nights["store_id"] != "SHYD00", 0)
    )
    quiet = quiet.assign(
        shared_cost=quiet["store_cost"].where(quiet["orders"] > 0, 0),
        idle_cost=quiet["store_cost"].where(quiet["orders"] == 0, 0),
    )
    table = margin_build_up(only_bengaluru, quiet, ["city"]).set_index("city")
    assert table.loc["Hyderabad", "orders"] == 0
    assert table.loc["Hyderabad", "margin"] == -4600
    assert pd.isna(table.loc["Hyderabad", "margin_per_order"])
    assert table["store_cost"].sum() == 9200


def test_refund_views_by_hand(example, example_night):
    total = margin_build_up(example_night, example.store_nights, [])
    views = refund_views(total, example.costs).iloc[0]
    assert views["margin"] == pytest.approx(-9092)  # the official margin does not move
    assert views["margin_after_22pct_refunds"] == pytest.approx(-9114)
    assert views["margin_after_100pct_refunds"] == pytest.approx(-9192)
    assert views["margin_after_22pct_refunds_per_order"] == pytest.approx(-3038)
    assert views["margin_after_100pct_refunds_per_order"] == pytest.approx(-3064)


def test_hour_views_by_hand(example, example_night):
    hours = hour_views(example_night, example.store_nights, example.costs).set_index("hour_band")
    assert hours["official_margin"].to_dict() == pytest.approx(
        {"00": -1080, "01": -2274, "02": 0, "03": -1138, "idle": -4600}
    )
    assert hours["equal_hours_margin"].to_dict() == pytest.approx(
        {"00": -2230, "01": -2274, "02": -2300, "03": -2288, "idle": 0}
    )
    assert hours["official_margin"].sum() == pytest.approx(-9092)
    assert hours["equal_hours_margin"].sum() == pytest.approx(-9092)
    assert hours.loc["00", "equal_hours_margin_per_order"] == pytest.approx(-2230)
    assert pd.isna(hours.loc["02", "equal_hours_margin_per_order"])


def test_break_even_by_hand(example, example_night):
    table = break_even(example_night, example.store_nights, example.costs).set_index("city")
    assert table["break_even_orders"].to_dict() == pytest.approx(
        {"All": 63.8889, "Bengaluru": 56.0976, "Hyderabad": 88.4615}, abs=1e-4
    )
    assert table["orders_per_store_night"].to_dict() == {
        "All": 0.75,
        "Bengaluru": 1,
        "Hyderabad": 0.5,
    }
    assert table["store_nights"].to_dict() == {"All": 4, "Bengaluru": 2, "Hyderabad": 2}
    assert (table["store_nights_covering_cost"] == 0).all()


def test_store_night_that_exactly_covers_its_cost_counts(example, example_night):
    exact = example.store_nights.assign(
        # The first is worth 2,300 but comes from a sum in floating point.
        direct_contribution=[2299.9999999999995, 2299.99, 0, 5000]
    )
    table = break_even(example_night, exact, example.costs).set_index("city")
    assert table.loc["All", "store_nights_covering_cost"] == 2


def test_store_scenario_by_hand(example):
    table = store_scenario(example.store_nights, example.costs, [1, 2])
    margin = table.set_index(["city", "stores"])["margin_per_order"]
    assert margin["Bengaluru", 1] == pytest.approx(-2259)
    assert margin["Bengaluru", 2] == pytest.approx(-4559)
    assert margin["Hyderabad", 1] == pytest.approx(-4574)
    each = table.set_index(["city", "stores"])["orders_per_store_night"]
    assert each["Bengaluru", 1] == 1
    assert each["Bengaluru", 2] == 0.5


def test_store_scenario_marks_cells_busier_than_almost_all_store_nights(example):
    # Two stores with 10 to 29 orders a night: 95% of store-nights have 28 or fewer.
    nights = pd.date_range("2026-09-28", periods=20)
    one = example.store_nights.iloc[[0]].drop(columns=["night", "orders"])
    store_nights = pd.concat(
        [
            one.merge(pd.DataFrame({"night": nights, "orders": range(10, 30)}), how="cross").assign(
                store_id=store
            )
            for store in ("SBEN00", "SBEN09")
        ]
    )
    table = store_scenario(store_nights, example.costs, [2, 1]).set_index("stores")
    assert table["is_today"].to_dict() == {2: True, 1: False}
    assert table["orders_per_store_night"].to_dict() == {2: 19.5, 1: 39}
    assert table["rarely_seen"].to_dict() == {2: False, 1: True}
    # One store would take 20 to 58 orders. More than 29 happens on 15 of 20 nights.
    assert table["nights_above_busiest"].to_dict() == {2: 0, 1: 15}


def test_every_table_adds_up_step_by_step(example):
    checked = 0
    for table in example.tables.values():
        if set(STEPS) <= set(table):
            direct = (
                table["goods_margin"]
                + table["delivery_fee"]
                - table["rider_cost"]
                - table["packaging_cost"]
            )
            assert table["direct_contribution"].tolist() == pytest.approx(direct.tolist())
            margin = table["direct_contribution"] - table["store_cost"]
            assert table["margin"].tolist() == pytest.approx(margin.tolist())
            checked += 1
    assert checked == 8


def test_tables_cover_since_launch_only(example):
    tables = example.tables
    assert tables["period"].set_index("period")["orders"].to_dict() == {"day": 2, "night": 3}
    assert tables["all_orders_by_city"]["orders"].sum() == 5
    bands = tables["all_orders_by_city_band"]
    assert bands["orders"].sum() == 5
    assert len(bands) == 2 * 10  # nine bands and the idle line in each city
    assert bands["margin"].sum() == pytest.approx(108 + 267.5 - 9200)


def test_cancellations_by_hand(example):
    # Order 7 is recorded twice but counts once.
    table = example.tables["cancellations"].set_index("period")
    assert table["cancelled_orders"].to_dict() == {"day": 0, "night": 1}
    assert table["delivered_orders"].to_dict() == {"day": 2, "night": 3}
    assert table["cancelled_pct"].to_dict() == {"day": 0, "night": 25}


def test_rarely_seen_means_above_95_percent_of_store_nights_not_above_the_busiest(example):
    # One store, 39 nights with 40 orders and one with 100. 95% of nights have 40 or fewer.
    nights = pd.DataFrame(
        {
            "city": "Pune",
            "store_id": "SPUN00",
            "night": pd.date_range("2026-09-28", periods=40),
            "orders": [40] * 39 + [100],
            "direct_contribution": 2000.0,
        }
    )
    row = store_scenario(nights, example.costs, [1]).iloc[0]
    assert row["orders_per_store_night"] == 41.5
    assert row["rarely_seen"]  # 41.5 is above 40, although it is far below 100
