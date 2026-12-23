"""Acceptance tests on the full raw dataset. Skipped if it is not present."""

import dataclasses

import pandas as pd
import pytest

from nightowl.clean import clean_orders, read_orders, verify_raw_files
from nightowl.config import (
    DATA_DIR,
    LAUNCH_NIGHTS,
    NIGHT_END_HOUR,
    RAW_DIR,
    RAW_HASHES,
    REAL_DATA_EXPECTED,
)
from nightowl.economics_checks import check_targets, run_economics_checks
from nightowl.eda import explore
from nightowl.quality import observe, run_checks
from nightowl.targets import RANGE_TARGETS, TABLE_TARGETS
from nightowl.uncertainty import uncertainty_tables
from nightowl.unit_economics import calculate
from tests.test_clean import BUSINESS_COLUMNS

pytestmark = [
    pytest.mark.real_data,
    pytest.mark.skipif(
        not (RAW_DIR / "orders.csv").exists(), reason="data/raw/orders.csv is not present"
    ),
]


@pytest.fixture(scope="module")
def stores():
    return pd.read_csv(RAW_DIR / "stores.csv", dtype=str, keep_default_na=False)


@pytest.fixture(scope="module")
def raw():
    verify_raw_files(RAW_DIR, RAW_HASHES)
    return read_orders(RAW_DIR)


@pytest.fixture(scope="module")
def result(raw, stores):
    return clean_orders(raw, stores)


def test_every_check_and_every_number_in_the_plan(result):
    checks = run_checks(result, RAW_DIR, REAL_DATA_EXPECTED)
    assert [c for c in checks if not c.passed] == []
    planned = {c.check for c in checks if c.check.startswith("plan: ")}
    assert planned == {f"plan: {f.name}" for f in dataclasses.fields(REAL_DATA_EXPECTED)}


def test_values_the_plan_leaves_unchanged(raw):
    assert (raw["promo_code"] == "").sum() == 280_899
    no_minutes = raw[raw["delivered_minutes"] == ""]
    assert len(no_minutes) == 18_921
    assert set(no_minutes["status"]) == {"CANCELLED", "REFUNDED"}
    assert pd.to_numeric(raw["gmv"]).max() == 4088.40
    assert (raw["source_system"] == "app").sum() == 238_025


def test_choice_of_copy_does_not_change_the_result(result, raw, stores):
    legacy = clean_orders(raw, stores, prefer="legacy_pos").orders[BUSINESS_COLUMNS]
    pd.testing.assert_frame_equal(result.orders[BUSINESS_COLUMNS], legacy)


def test_all_123_removed_refund_rows_are_explained(result, raw):
    ledger = result.ledger.set_index("raw_row")
    refunds = ledger[ledger["status"] == "REFUNDED"]
    removed = refunds[refunds["outcome"] == "duplicate"]
    attached = refunds[refunds["outcome"] == "refund_attached"]
    assert (len(refunds), len(attached), len(removed)) == (10_128, 10_005, 123)

    twins = ledger.loc[removed["kept_raw_row"]]
    assert (twins["outcome"] == "refund_attached").all()
    assert twins["order_id"].tolist() == removed["order_id"].tolist()
    assert twins.index.is_unique

    values = raw.set_index("raw_row")["gmv"]
    assert values[removed.index].tolist() == values[twins.index].tolist()


def test_refund_gap_and_attribution(result):
    refunded = result.orders[result.orders["refund_order_id"].notna()]
    gap = refunded["refund_time_ist"] - refunded["order_time_ist"]
    assert (gap == pd.Timedelta(hours=6)).all()
    assert (refunded["refund_order_id"] == refunded["order_id"] + "-R").all()


def test_close_pairs_are_kept(result):
    seen = observe(result, RAW_DIR)
    assert seen["close_pairs"] == 202
    assert seen["close_pairs_both_kept"] == 191
    assert seen["close_pairs_with_a_cancelled_order"] == 11


@pytest.fixture(scope="module")
def economics():
    if not (DATA_DIR / "audit" / "dq_summary.json").exists():
        pytest.skip("the clean command has not run")
    return calculate(RAW_DIR, DATA_DIR, LAUNCH_NIGHTS)


def test_every_m2_check_and_every_number_in_the_m2_plan(economics):
    checks = run_economics_checks(economics, RAW_DIR, DATA_DIR, LAUNCH_NIGHTS)
    tables = {**economics.tables, **uncertainty_tables(economics.store_nights)}
    targets = check_targets(tables, [*TABLE_TARGETS, *RANGE_TARGETS])
    assert [c for c in [*checks, *targets] if not c.passed] == []
    assert (len(checks), len(targets)) == (39, 203)


def test_exploratory_numbers_in_the_m2_plan(economics):
    tables = explore(economics.orders, economics.store_nights)
    medians = tables["baskets"].set_index(["city", "period"])["median_gmv"]
    assert round(medians["All", "night"]) == 429
    assert round(medians["All", "day"]) == 520
    weeks = tables["orders_by_week"].set_index(["period", "week"])["orders"]
    assert (weeks["night", 9], weeks["night", 16]) == (3946, 3538)
    stores = tables["night_stores"].set_index("store_id")["margin"]
    assert stores[stores > 0].round().to_dict() == {"SBEN01": 637}
    night = economics.orders[economics.orders["since_launch"]].query("period == 'night'")
    assert round(100 * (night["delivery_fee"] == 0).mean()) == 54  # stated on the review page
    # The trap in E4: the same orders, but refunds counted at their own hour.
    recent = economics.orders[economics.orders["since_launch"]]
    at_night = recent[recent["refund_time_ist"].dt.hour < NIGHT_END_HOUR]
    night_gmv = economics.tables["night_total"]["gmv"].iloc[0]
    assert round(100 * at_night["refund_amount"].sum() / night_gmv, 2) == 3.63
