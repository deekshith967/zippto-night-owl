"""The resampling must pick whole nights, keep cities paired, and be repeatable."""

import numpy as np
import pandas as pd
import pytest

from nightowl.uncertainty import (
    DRAWS,
    margin_per_order,
    middle_95,
    pick_nights,
    pick_weeks,
    uncertainty_tables,
)

NIGHT_COST = 2300.0
NIGHTS = pd.date_range("2026-09-28", periods=56)


def make_store_nights(
    direct: dict[str, np.ndarray], orders: int = 40, stores: int = 4
) -> pd.DataFrame:
    """Store-nights where each city has one direct contribution per store for each night.

    An entry may have the shape (nights,) or (nights, stores).
    """
    rows = []
    for city, values in direct.items():
        values = np.asarray(values, dtype="float64")
        by_store = values if values.ndim == 2 else np.repeat(values[:, None], stores, axis=1)
        for store in range(by_store.shape[1]):
            rows.append(
                pd.DataFrame(
                    {
                        "city": city,
                        "store_id": f"S{city[:3].upper()}{store:02d}",
                        "night": NIGHTS[: len(by_store)],
                        "orders": orders,
                        "direct_contribution": by_store[:, store],
                        "store_cost": NIGHT_COST,
                    }
                )
            )
    return pd.concat(rows, ignore_index=True)


def ranges(store_nights: pd.DataFrame, **options) -> pd.DataFrame:
    table = uncertainty_tables(store_nights, **options)["ranges"]
    return table.set_index(["measure", "resampled_by"])


# --- Which nights are picked ----------------------------------------------------


def test_whole_nights_are_picked_with_repeats():
    picks = pick_nights(56, 500, np.random.default_rng(1))
    assert picks.shape == (500, 56)
    assert picks.min() == 0
    assert picks.max() == 55
    assert all(len(set(row)) < 56 for row in picks)
    # Each night is picked equally often: 500 times on average.
    counts = np.bincount(picks.ravel(), minlength=56)
    assert abs(counts - 500).max() < 5 * np.sqrt(500)


def test_weekly_version_picks_seven_nights_in_a_row():
    picks = pick_weeks(56, 200, np.random.default_rng(1))
    assert picks.shape == (200, 56)
    weeks = picks.reshape(200, 8, 7)
    assert (weeks[:, :, 0] % 7 == 0).all()  # each block starts on a Monday
    assert (np.diff(weeks, axis=2) == 1).all()  # and runs to Sunday
    assert set(weeks[:, :, 0].ravel() // 7) == set(range(8))


def test_weekly_version_needs_whole_weeks():
    with pytest.raises(ValueError, match="whole weeks"):
        pick_weeks(55, 10, np.random.default_rng(1))


# --- The margin of each resample --------------------------------------------------


def test_margin_is_total_over_total_for_the_nights_picked():
    # Two cities and three nights. The third resample picks night 0 twice.
    margin = np.array([[10.0, 1.0], [20.0, 2.0], [60.0, 3.0]])
    orders = np.array([[1.0, 1.0], [4.0, 1.0], [5.0, 1.0]])
    picks = np.array([[0, 1, 2], [1, 1, 1], [0, 0, 2]])
    result = margin_per_order(margin, orders, picks)
    assert result[:, 0].tolist() == pytest.approx([90 / 10, 60 / 12, 80 / 7])
    assert result[:, 1].tolist() == pytest.approx([2, 2, 5 / 3])


def test_middle_95_leaves_out_2_and_a_half_percent_on_each_side():
    assert middle_95(np.arange(1001.0)) == (25, 975)


def test_store_cost_is_the_same_in_every_resample():
    # The orders earn nothing, so the margin is the store cost alone: it cannot vary.
    table = ranges(make_store_nights({"Pune": np.zeros(56)}), draws=200)
    row = table.loc["Pune", "night"]
    assert row["margin_per_order"] == pytest.approx(-NIGHT_COST / 40)
    assert (row["low"], row["high"]) == pytest.approx((-NIGHT_COST / 40, -NIGHT_COST / 40))


def test_identical_nights_give_a_range_of_zero_width():
    table = ranges(make_store_nights({"Pune": np.full(56, 1900.0)}), draws=200)
    assert (table["high"] - table["low"]).abs().max() == pytest.approx(0)


def test_same_seed_gives_the_same_ranges():
    rng = np.random.default_rng(3)
    store_nights = make_store_nights({"Pune": rng.normal(2000, 300, 56)})
    first = uncertainty_tables(store_nights, draws=300, seed=5)["ranges"]
    pd.testing.assert_frame_equal(
        first, uncertainty_tables(store_nights, draws=300, seed=5)["ranges"]
    )
    other = uncertainty_tables(store_nights, draws=300, seed=6)["ranges"]
    assert not first["low"].equals(other["low"])


def test_order_of_the_rows_does_not_matter():
    rng = np.random.default_rng(3)
    store_nights = make_store_nights(
        {"Pune": rng.normal(2000, 300, 56), "Agra": rng.normal(1500, 300, 56)}
    )
    shuffled = store_nights.sample(frac=1, random_state=1)
    pd.testing.assert_frame_equal(
        uncertainty_tables(store_nights, draws=200)["ranges"],
        uncertainty_tables(shuffled, draws=200)["ranges"],
    )


# --- Nights, not store-nights, and cities kept together -----------------------------


def test_cities_are_compared_on_the_same_nights():
    # Hyderabad always earns 80 rupees per store less than Gurugram, however good the
    # night is. Each city varies a lot, but the difference never does.
    good_or_bad = np.random.default_rng(2).normal(1500, 400, 56)
    table = ranges(
        make_store_nights({"Gurugram": good_or_bad, "Hyderabad": good_or_bad - 80}), draws=500
    )
    city = table.loc["Hyderabad", "night"]
    assert city["high"] - city["low"] > 4
    for unit in ("night", "week"):
        difference = table.loc["Hyderabad minus Gurugram", unit]
        assert difference["margin_per_order"] == pytest.approx(-2)
        assert (difference["low"], difference["high"]) == pytest.approx((-2, -2))


def test_an_effect_shared_by_all_stores_of_a_night_is_not_averaged_away():
    # All four stores move together, so 56 nights hold 56 facts and not 224.
    # Picking store-nights would give a range half as wide.
    effect = np.random.default_rng(4).normal(0, 400, 56)
    row = ranges(make_store_nights({"Pune": 2000 + effect}), draws=4000).loc["Pune", "night"]
    by_formula = 2 * 1.96 * effect.std() / np.sqrt(56) / 40
    assert row["high"] - row["low"] == pytest.approx(by_formula, rel=0.08)


def test_weekly_ranges_come_from_weeks_and_not_nights():
    # Every night of a week is alike, so 56 nights hold only 8 facts. Picking nights
    # would give a range well under half as wide.
    effect = np.random.default_rng(6).normal(0, 400, 8)
    store_nights = make_store_nights({"Pune": 2000 + np.repeat(effect, 7)})
    table = ranges(store_nights, draws=6000)
    width = table["high"] - table["low"]
    by_formula = 2 * 1.96 * effect.std() / np.sqrt(8) / 40
    assert width["Pune", "week"] == pytest.approx(by_formula, rel=0.1)
    assert width["Pune", "week"] > 2 * width["Pune", "night"]


def test_the_plan_asks_for_10_000_draws():
    assert DRAWS == 10_000


def test_about_95_percent_of_ranges_contain_the_true_margin():
    rng = np.random.default_rng(11)
    true_margin = (2000 - NIGHT_COST) / 40
    hits = 0
    for trial in range(600):
        night_effect = rng.normal(0, 300, (56, 1))
        direct = 2000 + night_effect + rng.normal(0, 300, (56, 4))
        orders = np.full((56, 1), 160.0)
        margin = (direct - NIGHT_COST).sum(axis=1, keepdims=True)
        picks = pick_nights(56, 600, np.random.default_rng(trial))
        low, high = middle_95(margin_per_order(margin, orders, picks)[:, 0])
        hits += low <= true_margin <= high
    assert 0.92 <= hits / 600 <= 0.97


# --- First and last four weeks ------------------------------------------------------


def test_each_half_uses_only_its_own_nights():
    # The first 28 nights are all alike, and so are the last 28.
    direct = np.r_[np.full(28, 2500.0), np.full(28, 1900.0)]
    halves = uncertainty_tables(make_store_nights({"Pune": direct}), draws=200)["halves"]
    row = halves.set_index("city").loc["Pune"]
    assert (row["first_margin_per_order"], row["last_margin_per_order"]) == pytest.approx((5, -10))
    assert (row["first_low"], row["first_high"]) == pytest.approx((5, 5))
    assert (row["last_low"], row["last_high"]) == pytest.approx((-10, -10))
    assert (row["change"], row["change_low"], row["change_high"]) == pytest.approx((-15,) * 3)


def test_range_of_the_change_is_wider_than_either_half():
    # The halves are independent, so their uncertainty adds up.
    direct = np.random.default_rng(8).normal(2000, 400, 56)
    halves = uncertainty_tables(make_store_nights({"Pune": direct}), draws=4000)["halves"]
    row = halves.iloc[0]
    first = row["first_high"] - row["first_low"]
    last = row["last_high"] - row["last_low"]
    change = row["change_high"] - row["change_low"]
    assert change == pytest.approx(np.hypot(first, last), rel=0.08)


def test_the_two_halves_are_picked_separately():
    # Both halves hold the same 28 values. Using one set of picks for both would make
    # the change exactly zero in every resample.
    values = np.random.default_rng(9).normal(2000, 400, 28)
    store_nights = make_store_nights({"Pune": np.r_[values, values]})
    row = uncertainty_tables(store_nights, draws=4000)["halves"].iloc[0]
    first = row["first_high"] - row["first_low"]
    assert row["change"] == pytest.approx(0)
    assert row["change_high"] - row["change_low"] == pytest.approx(np.sqrt(2) * first, rel=0.08)


def test_uneven_or_missing_nights_stop():
    store_nights = make_store_nights({"Pune": np.full(56, 1900.0)})
    with pytest.raises(ValueError, match="every night"):
        uncertainty_tables(store_nights[store_nights["night"] != NIGHTS[10]], draws=10)


def test_a_city_that_can_have_no_orders_in_a_resample_stops():
    store_nights = make_store_nights({"Pune": np.zeros(56)}, orders=0)
    with pytest.raises(ValueError, match="no orders"):
        uncertainty_tables(store_nights, draws=10)
