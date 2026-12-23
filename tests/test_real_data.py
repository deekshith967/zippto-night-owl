"""Acceptance tests on the full raw dataset. Skipped if it is not present."""

import dataclasses

import pandas as pd
import pytest

from nightowl.clean import clean_orders, read_orders, verify_raw_files
from nightowl.config import RAW_DIR, RAW_HASHES, REAL_DATA_EXPECTED
from nightowl.quality import observe, run_checks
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
