"""Measures: totals first, then ratios, against the hand-worked example."""

import pandas as pd
import pytest

from nightowl.metrics import break_even_orders, summarise


@pytest.fixture
def by_period(example_since_launch):
    return summarise(example_since_launch, ["period"]).set_index("period")


@pytest.mark.parametrize(
    ("measure", "night", "day"),
    [
        ("orders", 3, 2),
        ("gmv", 1200, 1600),
        ("discount", 50, 75),
        ("goods_margin", 253, 335.5),
        ("delivery_fee", 50, 30),
        ("rider_cost", 174, 84),
        ("packaging_cost", 21, 14),
        ("direct_contribution", 108, 267.5),
        ("refund_amount", 100, 0),
        ("net_gmv", 1100, 1600),
        ("gmv_per_order", 400, 800),
        ("discount_per_order", 50 / 3, 37.5),
        ("goods_margin_per_order", 253 / 3, 167.75),
        ("delivery_fee_per_order", 50 / 3, 15),
        ("rider_cost_per_order", 58, 42),
        ("packaging_cost_per_order", 7, 7),
        ("direct_contribution_per_order", 36, 133.75),
        ("refund_rate_pct", 100 / 12, 0),
        ("on_time_orders", 2, 1),
        ("on_time_pct", 200 / 3, 50),
        ("average_minutes", 14, 13),
        ("within_10_pct", 100 / 3, 50),
        ("within_15_pct", 200 / 3, 50),
    ],
)
def test_measures_by_hand(by_period, measure, night, day):
    assert by_period.loc["night", measure] == pytest.approx(night)
    assert by_period.loc["day", measure] == pytest.approx(day)


def test_no_grouping_gives_one_total_row(example_since_launch):
    total = summarise(example_since_launch, [])
    assert len(total) == 1
    assert total["orders"].item() == 5
    assert total["direct_contribution_per_order"].item() == pytest.approx(375.5 / 5)


def test_net_gmv_by_city_since_launch(example_since_launch):
    cities = summarise(example_since_launch, ["city"]).set_index("city")["net_gmv"]
    assert cities.to_dict() == {"Bengaluru": 2400, "Hyderabad": 300}


def test_ratio_is_total_over_total_not_an_average_of_averages(example_night):
    # Store A had 2 orders averaging 450 and store B had 1 at 300. The average
    # of those two averages is 375. The right answer is 1,200 / 3 = 400.
    by_store = summarise(example_night, ["store_id"])["gmv_per_order"]
    assert by_store.mean() == pytest.approx(375)
    assert summarise(example_night, [])["gmv_per_order"].item() == pytest.approx(400)


def test_delivered_exactly_at_the_promised_minute_is_on_time(example_night):
    second = example_night[example_night["order_id"] == "O0000002"]
    assert (second["delivered_minutes"] == second["promised_minutes"]).all()
    assert summarise(second, [])["on_time_pct"].item() == 100
    late = second.assign(delivered_minutes=second["delivered_minutes"] + 1)
    assert summarise(late, [])["on_time_pct"].item() == 0


def test_empty_group_has_no_ratio(example_night):
    bands = summarise(example_night, ["hour_band"]).set_index("hour_band")
    assert bands.index.tolist() == ["00", "01", "02", "03"]
    empty = bands.loc["02"]
    assert empty["orders"] == 0
    assert empty["direct_contribution"] == 0
    ratios = [name for name in bands if name.endswith(("_per_order", "_pct", "_minutes"))]
    assert len(ratios) == 12
    assert empty[ratios].isna().all()


def test_break_even_by_hand():
    direct = pd.Series([36, 41, 26, 48.71])
    assert break_even_orders(direct, 2300).tolist() == pytest.approx(
        [63.8889, 56.0976, 88.4615, 47.2182], abs=1e-4
    )


def test_break_even_cannot_be_calculated_without_a_positive_contribution():
    direct = pd.Series([0.0, -5.0, float("nan")])
    assert break_even_orders(direct, 2300).isna().all()


def test_time_limits_include_their_last_minute_and_nothing_later(example_night):
    three = example_night.iloc[:3]
    limits = summarise(three.assign(delivered_minutes=[10, 11, 16]), []).iloc[0]
    assert (limits["within_10_orders"], limits["within_15_orders"]) == (1, 2)
    later = summarise(three.assign(delivered_minutes=[15, 15, 16]), []).iloc[0]
    assert (later["within_10_orders"], later["within_15_orders"]) == (0, 2)
