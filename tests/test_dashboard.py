"""The Explore page's numbers, on small tables with answers worked out by hand."""

import json

import pandas as pd
import pytest

from nightowl import dashboard
from nightowl.dashboard import (
    ALL_CITIES,
    ALL_HOURS,
    DAY,
    EVERYONE,
    HOURS,
    METRICS,
    NIGHT,
    Choice,
    explore,
    explore_store,
    is_published,
    read_tables,
)

TOTALS = ["orders", "gmv", "direct_contribution", "on_time_orders"]


def table(keys: str, rows: list[tuple], extra: str = "") -> pd.DataFrame:
    return pd.DataFrame(rows, columns=[*keys.split(), *TOTALS, *extra.split()])


@pytest.fixture
def tables() -> dict[str, pd.DataFrame]:
    """Two cities. Night orders of Mumbai exist in weeks 9 and 13 only."""
    rates = []
    for hours in (NIGHT, "00", DAY, ALL_HOURS, "12-16"):
        for city in (ALL_CITIES, "Mumbai"):
            for group in (EVERYONE, "free_delivery", "control"):
                for first, last in ((9, 16), (9, 12), (9, 9), (1, 16), (1, 1)):
                    # Every choice has its own rate, so that a wrong row is noticed.
                    rates.append((hours, city, group, first, last, 20.0 + len(rates)))
    columns = ["hours", "city", "experiment_group", "first_week", "last_week", "repeat_rate_pct"]
    return {
        "day_hours": table(
            "city hour_band week experiment_group",
            [
                ("Mumbai", "12-16", 1, "control", 10, 5_000, 900, 5),
                ("Mumbai", "12-16", 9, "control", 20, 12_000, 2_000, 10),
                ("Mumbai", "12-16", 9, "free_delivery", 30, 18_000, 3_000, 15),
                ("Hyderabad", "17-21", 9, "control", 40, 20_000, 4_000, 40),
            ],
        ),
        "night_hours": table(
            "city hour_band week",
            [
                ("Mumbai", "00", 9, 10, 4_000, 500, 8, 600),
                ("Mumbai", "01", 9, 30, 12_000, 1_500, 21, 1_800),
                ("Mumbai", "00", 13, 10, 6_000, 700, 10, 2_400),
            ],
            "store_cost",
        ),
        "night_groups": table(
            "city week experiment_group",
            [
                ("Mumbai", 9, "control", 16, 6_400, 1_100, 12),
                ("Mumbai", 9, "free_delivery", 24, 9_600, 900, 17),
                ("Mumbai", 13, "control", 10, 6_000, 700, 10),
            ],
        ),
        "night_blocks": table(
            "city hour_band first_week last_week experiment_group",
            [
                ("Mumbai", "00", 9, 12, "control", 4, 1_600, 300, 3),
                ("Mumbai", "00", 13, 16, "control", 10, 6_000, 700, 10),
            ],
        ),
        "repeat_rates": pd.DataFrame(rates, columns=columns),
    }


def test_default_is_the_setting_of_the_official_night_answers():
    assert Choice() == Choice(ALL_CITIES, NIGHT, 9, 16, EVERYONE)


def test_night_adds_totals_first_and_takes_off_the_store_cost(tables):
    found = explore(tables, Choice())
    assert found.status == dashboard.SHOWN
    assert (found.orders, found.gmv) == (50, 22_000)
    assert found.gmv_per_order == 440  # the average of 400, 400 and 600 would be 467
    assert found.direct_contribution_per_order == 54
    assert found.margin_per_order == (2_700 - 4_800) / 50
    assert found.margin_basis == dashboard.AFTER_STORE_COST
    assert found.on_time_pct == 78
    assert (found.repeat_rate_pct, found.repeat_note) == (20, "")
    assert (found.direct_contribution, found.margin, found.on_time_orders) == (2_700, -2_100, 39)


def test_one_night_hour_carries_a_share_of_the_store_cost(tables):
    found = explore(tables, Choice(hours="00", last_week=12))
    assert found.margin_per_order == (500 - 600) / 10
    assert found.margin_basis == dashboard.SHARED_STORE_COST
    assert "would not save" in found.margin_basis


@pytest.mark.parametrize(
    ("choice", "basis"),
    [
        (Choice(hours=DAY), dashboard.DAY_BEFORE_STORE_COST),
        (Choice(hours="12-16"), dashboard.DAY_BEFORE_STORE_COST),
        (Choice(hours=ALL_HOURS), dashboard.ALL_BEFORE_STORE_COST),
        (Choice(group="control"), dashboard.GROUP_BEFORE_STORE_COST),
        (Choice(hours="00", group="control"), dashboard.GROUP_BEFORE_STORE_COST),
        # The group does not matter by day: nobody knows the store cost.
        (Choice(hours=DAY, group="control"), dashboard.DAY_BEFORE_STORE_COST),
        (Choice(hours="12-16", group="control"), dashboard.DAY_BEFORE_STORE_COST),
        (Choice(hours=ALL_HOURS, group="control"), dashboard.ALL_BEFORE_STORE_COST),
    ],
)
def test_no_margin_after_store_costs_where_they_are_unknown_or_shared(tables, choice, basis):
    found = explore(tables, choice)
    assert (found.margin_per_order, found.margin) == (None, None)
    assert found.margin_basis == basis
    assert "before store costs" in basis and found.direct_contribution_per_order > 0


def test_unknown_day_store_cost_is_never_called_zero():
    assert "unknown, not zero" in dashboard.DAY_BEFORE_STORE_COST
    assert "unknown, not zero" in dashboard.ALL_BEFORE_STORE_COST


def test_all_hours_add_day_and_night(tables):
    found = explore(tables, Choice(hours=ALL_HOURS))
    assert found.orders == 20 + 30 + 40 + 50
    assert found.direct_contribution_per_order == (9_000 + 2_700) / 140


def test_filters_combine(tables):
    choice = Choice("Mumbai", "12-16", 9, 9, "free_delivery")
    assert explore(tables, choice).orders == 30
    assert explore(tables, Choice("Mumbai", DAY, 1, 16)).orders == 60
    assert explore(tables, Choice("Mumbai", NIGHT, 9, 12, "control")).orders == 16


def test_one_night_hour_of_one_group_uses_blocks_of_weeks(tables):
    assert explore(tables, Choice(hours="00", group="control")).orders == 14
    assert explore(tables, Choice(hours="00", last_week=12, group="control")).orders == 4


@pytest.mark.parametrize(
    ("first", "last", "published"),
    [
        (9, 12, True),
        (13, 16, True),
        (9, 16, True),
        (1, 12, True),  # nothing happened before week 9, so this is weeks 9 to 12
        (9, 9, False),
        (9, 15, False),
        (10, 16, False),
        (12, 13, False),
        (1, 13, False),
    ],
)
def test_weeks_allowed_for_one_night_hour_of_one_group(tables, first, last, published):
    choice = Choice(hours="00", first_week=first, last_week=last, group="control")
    assert is_published(choice) == published
    assert is_published(Choice(hours="00", first_week=first, last_week=last))
    assert is_published(Choice(first_week=first, last_week=last, group="control"))
    if not published:
        found = explore(tables, choice)
        assert (found.status, found.orders, found.gmv) == (dashboard.TOO_FEW, None, None)


@pytest.mark.parametrize("hours", [NIGHT, "00"])
@pytest.mark.parametrize("group", [EVERYONE, "control"])
def test_night_before_the_launch_says_so(tables, hours, group):
    found = explore(tables, Choice(hours=hours, first_week=1, last_week=8, group=group))
    assert found == dashboard.Result(dashboard.NOT_LAUNCHED)


def test_night_from_before_the_launch_is_night_since_the_launch(tables):
    assert explore(tables, Choice(first_week=1)) == explore(tables, Choice())


def test_nothing_found_is_not_shown_as_zero(tables):
    found = explore(tables, Choice("Gurugram"))
    assert found == dashboard.Result(dashboard.NO_ORDERS)
    assert found.orders is None


def test_hidden_repeat_rate_gives_a_reason_and_keeps_the_rest(tables):
    tables["repeat_rates"]["repeat_rate_pct"] = float("nan")
    found = explore(tables, Choice())
    assert found.repeat_rate_pct is None
    assert found.repeat_note == dashboard.REPEAT_HIDDEN
    assert found.orders == 50


def test_repeat_rate_is_that_of_exactly_this_choice(tables):
    rates = tables["repeat_rates"]
    for row in rates[rates["last_week"] >= 9].to_dict("records"):
        weeks = (row["first_week"], row["last_week"])
        if row["hours"] in (NIGHT, "00") and row["first_week"] == 1:
            continue  # the same choice as from week 9
        choice = Choice(row["city"], row["hours"], *weeks, row["experiment_group"])
        found = explore(tables, choice)
        if found.status == dashboard.SHOWN:
            assert found.repeat_rate_pct == row["repeat_rate_pct"]
        else:
            assert found.repeat_rate_pct is None


def test_missing_repeat_rate_is_an_error_and_not_a_guess(tables):
    rates = tables["repeat_rates"]
    tables["repeat_rates"] = rates[rates["hours"] != NIGHT]
    with pytest.raises(ValueError, match="do not cover"):
        explore(tables, Choice())


@pytest.mark.parametrize(
    "wrong",
    [
        {"city": "Pune"},
        {"hours": "04-05"},
        {"group": "both"},
        {"first_week": 0},
        {"last_week": 17},
        {"first_week": 9.5},
        {"first_week": 12, "last_week": 11},
    ],
)
def test_unknown_filter_values_are_refused(wrong):
    with pytest.raises(ValueError, match=r"unknown filter value|weeks must run"):
        Choice(**wrong)


def test_every_metric_says_what_is_divided_by_what():
    totals = {"direct_contribution", "margin", "on_time_orders"}
    shown = {"status", "margin_basis", "repeat_note", *totals}
    assert set(METRICS) == set(dashboard.Result.__dataclass_fields__) - shown
    for metric in METRICS.values():
        assert metric.name and metric.numerator and metric.denominator
    assert "all the filters" in METRICS["repeat_rate_pct"].denominator


def test_choices_of_hours_do_not_overlap_and_leave_out_the_empty_band():
    assert (
        *(ALL_HOURS, NIGHT, DAY, "00", "01", "02", "03"),
        *("06-11", "12-16", "17-21", "22-23"),
    ) == HOURS


def test_file_from_a_failed_run_is_refused(tmp_path):
    path = tmp_path / "dashboard.json"
    path.write_text(json.dumps({"status": "failed", "tables": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="not from a run that passed"):
        read_tables(path)


def test_tables_are_read_with_missing_values(tmp_path):
    rates = {"columns": ["hours", "repeat_rate_pct"], "data": [["night", None], ["day", 1.5]]}
    path = tmp_path / "dashboard.json"
    path.write_text(json.dumps({"status": "passed", "tables": {"r": rates}}), encoding="utf-8")
    assert read_tables(path)["r"]["repeat_rate_pct"].isna().tolist() == [True, False]


# --- One store -----------------------------------------------------------------------------


@pytest.fixture
def two_stores() -> dict[str, pd.DataFrame]:
    """Store SMUM00 opens at night, SMUM04 does not."""
    return {
        "stores": table(
            "city store_id week period experiment_group",
            [
                ("Mumbai", "SMUM00", 8, DAY, "control", 100, 60_000, 9_000, 70),
                ("Mumbai", "SMUM00", 9, DAY, "control", 100, 50_000, 8_000, 60),
                ("Mumbai", "SMUM00", 9, NIGHT, "control", 30, 12_000, 1_800, 27),
                ("Mumbai", "SMUM00", 9, NIGHT, "free_delivery", 50, 24_000, 1_400, 39),
                ("Mumbai", "SMUM00", 10, NIGHT, "control", 20, 10_000, 1_000, 14),
                ("Mumbai", "SMUM04", 9, DAY, "control", 40, 20_000, 4_000, 20),
            ],
        ),
        "store_costs": pd.DataFrame(
            [
                ("Mumbai", "SMUM00", 9, 16_100),
                ("Mumbai", "SMUM00", 10, 16_100),
                ("Mumbai", "SMUM01", 9, 500),  # the cost of another store must not be added
            ],
            columns=["city", "store_id", "week", "store_cost"],
        ),
    }


def test_one_store_at_night_carries_its_own_store_cost(two_stores):
    found = explore_store(two_stores, Choice(), "SMUM00")
    assert (found.orders, found.gmv, found.gmv_per_order) == (100, 46_000, 460)
    assert found.direct_contribution_per_order == 42
    assert found.margin == 4_200 - 32_200
    assert found.margin_per_order == -280
    assert found.margin_basis == dashboard.AFTER_STORE_COST
    assert found.on_time_pct == 80


def test_one_store_uses_only_the_chosen_weeks_and_group(two_stores):
    one_week = explore_store(two_stores, Choice(first_week=10, last_week=10), "SMUM00")
    assert (one_week.orders, one_week.margin) == (20, 1_000 - 16_100)
    one_group = explore_store(two_stores, Choice(group="control"), "SMUM00")
    assert one_group.orders == 50
    assert one_group.margin_per_order is None
    assert one_group.margin_basis == dashboard.GROUP_BEFORE_STORE_COST


@pytest.mark.parametrize(
    ("hours", "orders", "basis"),
    [
        (DAY, 200, dashboard.DAY_BEFORE_STORE_COST),
        (ALL_HOURS, 300, dashboard.ALL_BEFORE_STORE_COST),
    ],
)
def test_one_store_has_no_margin_where_the_day_cost_is_unknown(two_stores, hours, orders, basis):
    found = explore_store(two_stores, Choice(hours=hours, first_week=1), "SMUM00")
    assert (found.orders, found.margin_per_order, found.margin_basis) == (orders, None, basis)


def test_repeat_rates_are_never_given_for_one_store(two_stores):
    found = explore_store(two_stores, Choice(), "SMUM00")
    assert found.repeat_rate_pct is None
    assert found.repeat_note == dashboard.NO_STORE_REPEAT


def test_one_store_is_never_shown_for_a_single_band_of_hours(two_stores):
    for band in (*dashboard.NIGHT_HOURS, *dashboard.DAY_HOURS):
        found = explore_store(two_stores, Choice(hours=band), "SMUM00")
        assert found == dashboard.Result(dashboard.NO_STORE_HOURS)


def test_one_store_without_orders_says_why(two_stores):
    closed = explore_store(two_stores, Choice(), "SMUM04")
    assert closed == dashboard.Result(dashboard.NO_ORDERS)
    early = explore_store(two_stores, Choice(first_week=1, last_week=8), "SMUM00")
    assert early == dashboard.Result(dashboard.NOT_LAUNCHED)
