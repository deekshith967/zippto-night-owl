"""Damage a correct result and confirm that the right check notices."""

from dataclasses import fields, replace

import pandas as pd
import pytest

from nightowl import clean, quality
from nightowl.clean import CleanResult, clean_orders, read_orders
from nightowl.config import ExpectedCounts
from nightowl.quality import observe, run_checks
from tests.conftest import write_raw


@pytest.fixture
def result(raw_dir, stores) -> CleanResult:
    return clean_orders(read_orders(raw_dir), stores)


def failed(result: CleanResult, raw_dir) -> set[str]:
    return {check.check[:3].strip() for check in run_checks(result, raw_dir) if not check.passed}


def set_order(result: CleanResult, order_id: str, **values) -> CleanResult:
    orders = result.orders.copy()
    for column, value in values.items():
        orders.loc[orders["order_id"] == order_id, column] = value
    return replace(result, orders=orders)


def test_correct_result_passes_every_check(result, raw_dir):
    checks = run_checks(result, raw_dir)
    assert [c.check for c in checks if not c.passed] == []
    assert {c.check.split()[0] for c in checks} == {f"V{n}" for n in range(1, 13)}


def test_v1_missing_and_repeated_ledger_rows(result, raw_dir):
    assert "V1" in failed(replace(result, ledger=result.ledger.iloc[1:]), raw_dir)
    twice = pd.concat([result.ledger, result.ledger.iloc[[0]]])
    assert "V1" in failed(replace(result, ledger=twice), raw_dir)


def test_v2_wrong_outcome(result, raw_dir):
    ledger = result.ledger.copy()
    ledger.loc[0, "outcome"] = "cancelled"
    assert "V2" in failed(replace(result, ledger=ledger), raw_dir)


def test_v2_wrong_copy_kept(result, raw_dir):
    ledger = result.ledger.copy()
    ledger.loc[2, "kept_raw_row"] = 3
    assert "V2" in failed(replace(result, ledger=ledger), raw_dir)


@pytest.mark.parametrize(
    ("row", "column", "value"),
    [
        (0, "order_id", "O0000099"),
        (0, "status", "CANCELLED"),
        (0, "attached_to_order_id", "O0000014"),  # not a refund
        (19, "attached_to_order_id", "O0000016"),  # the wrong order
        (19, "attached_to_order_id", None),
    ],
)
def test_v2_wrong_ledger_details(result, raw_dir, row, column, value):
    ledger = result.ledger.copy()
    ledger.loc[row, column] = value
    assert "V2" in failed(replace(result, ledger=ledger), raw_dir)


@pytest.mark.parametrize("name", ["utc_rows", "city_rows_changed", "clean_orders"])
def test_v2_wrong_rule_count(result, raw_dir, name):
    wrong = {**result.rule_counts, name: result.rule_counts[name] + 1}
    assert "V2" in failed(replace(result, rule_counts=wrong), raw_dir)


def test_v2_python_and_sql_read_a_different_value(result, raw_dir, monkeypatch):
    misread = read_orders(raw_dir)
    misread.loc[24, "promo_code"] = "NA"
    monkeypatch.setattr(quality, "read_orders", lambda folder: misread)
    assert "V2" in failed(result, raw_dir)


def test_v3_and_v5_lost_order(result, raw_dir):
    lost = replace(result, orders=result.orders.iloc[1:])
    assert {"V3", "V5", "V6"} <= failed(lost, raw_dir)


def test_v3_repeated_order(result, raw_dir):
    orders = pd.concat([result.orders, result.orders.iloc[[0]]])
    assert "V3" in failed(replace(result, orders=orders), raw_dir)


def test_v4_and_v5_one_paisa(result, raw_dir):
    assert {"V4", "V5"} <= failed(set_order(result, "O0000001", gmv=100.01), raw_dir)


@pytest.mark.parametrize(
    "values",
    [
        {"city": "Mumbai"},
        {"order_time_ist": pd.Timestamp("2026-10-05 12:00:01")},
        {"customer_id": "C000099"},
        {"store_id": "SBEN01"},
        {"rider_id": "RBEN002"},
        {"promo_code": "SAVE15"},
        {"promised_minutes": 15},
        {"delivered_minutes": 10},
        {"source_system": "legacy_pos"},
        {"raw_row": 2},
        {"was_utc": True},
    ],
)
def test_v4_notices_every_column(result, raw_dir, values):
    assert "V4" in failed(set_order(result, "O0000001", **values), raw_dir)


def test_v4_refund_on_the_wrong_order_with_unchanged_totals(result, raw_dir):
    moved = set_order(
        set_order(
            result,
            "O0000014",
            refund_amount=0.0,
            refund_order_id=None,
            refund_time_ist=pd.NaT,
        ),
        "O0000016",
        refund_amount=60.40,
        refund_order_id="O0000014-R",
        refund_time_ist=pd.Timestamp("2026-11-23 04:00:00"),
    )
    failures = failed(moved, raw_dir)
    assert "V4" in failures
    assert "V5" not in failures  # totals alone would have missed it


def test_v6_order_on_the_wrong_day(result, raw_dir):
    moved = set_order(result, "O0000001", order_time_ist=pd.Timestamp("2026-10-04 12:00:00"))
    assert "V6" in failed(moved, raw_dir)


def test_v7_result_that_a_reshuffled_file_does_not_reproduce(result, raw_dir):
    assert "V7" in failed(set_order(result, "O0000001", gmv=101.00), raw_dir)


def test_v8_skipped_time_conversion(result, raw_dir):
    # Row 13 is 00:30 UTC on 3 August: 06:00 IST, but a night order if unconverted.
    unconverted = set_order(result, "O0000009", order_time_ist=pd.Timestamp("2026-08-03 00:30:00"))
    assert "V8" in failed(unconverted, raw_dir)


@pytest.mark.parametrize(
    ("time", "is_night"),
    [("00:00:00", True), ("03:59:59", True), ("04:00:00", False), ("23:59:59", False)],
)
def test_v8_night_is_midnight_to_four(result, raw_dir, time, is_night):
    moved = set_order(result, "O0000009", order_time_ist=pd.Timestamp(f"2026-08-03 {time}"))
    assert ("V8" in failed(moved, raw_dir)) == is_night


def test_v9_same_order_under_two_ids(result, raw_dir):
    twin = result.orders[result.orders["order_id"] == "O0000001"].assign(order_id="O0000098")
    orders = pd.concat([result.orders, twin], ignore_index=True)
    assert "V9" in failed(replace(result, orders=orders), raw_dir)


def test_v10_refund_not_accounted_for(result, raw_dir):
    ledger = result.ledger.copy()
    ledger.loc[18, "kept_raw_row"] = 1  # duplicate refund tied to an unrelated row
    assert "V10" in failed(replace(result, ledger=ledger), raw_dir)


@pytest.mark.parametrize(
    "values",
    [{"customer_id": "C000099"}, {"rider_id": "RBEN002"}, {"gmv": "-500.01"}],
)
def test_v10_notices_if_the_refund_rule_stops_working(raw, stores, tmp_path, monkeypatch, values):
    real_stop = clean._stop_if

    def without_r8(bad, rule, message, rows):
        if rule != "R8":
            real_stop(bad, rule, message, rows)

    monkeypatch.setattr(clean, "_stop_if", without_r8)
    changed = raw.copy()
    for column, value in values.items():
        changed.loc[[18, 19], column] = value
    assert failed(clean_orders(changed, stores), write_raw(tmp_path, changed, stores)) == {"V10"}


def test_v11_notices_if_the_duplicate_rule_stops_working(raw, stores, tmp_path, monkeypatch):
    without_gmv = [f for f in clean.BUSINESS_FIELDS if f != "gmv"]
    monkeypatch.setattr(clean, "BUSINESS_FIELDS", without_gmv)
    changed = raw.copy()
    changed.loc[2, "gmv"] = "200.51"
    assert failed(clean_orders(changed, stores), write_raw(tmp_path, changed, stores)) == {"V11"}


def test_v12_damaged_duplicate_audit(result, raw_dir):
    audit = result.duplicate_audit
    swapped = audit.rename(
        columns={"kept_raw_row": "removed_raw_row", "removed_raw_row": "kept_raw_row"}
    )
    for damaged in (
        audit.iloc[:0],
        audit.iloc[1:],
        pd.concat([audit, audit.iloc[[0]]]),
        swapped,
        audit.assign(gmv_kept="0.0"),
        audit.assign(city_removed="Pune"),
    ):
        assert "V12" in failed(replace(result, duplicate_audit=damaged), raw_dir)


def test_expected_numbers_are_compared_only_when_given(result, raw_dir):
    names = [f.name for f in fields(ExpectedCounts)]
    wrong = ExpectedCounts(**dict.fromkeys(names, -1))
    checks = run_checks(result, raw_dir, expected=wrong)
    assert [c.check for c in checks if not c.passed] == [f"plan: {n}" for n in names]


def test_observations_worked_out_by_hand(result, raw_dir):
    seen = observe(result, raw_dir)
    assert seen["close_pairs"] == 1
    assert seen["close_pairs_both_kept"] == 1
    assert seen["duplicate_refund_rows"] == 1
    assert seen["raw_refund_rows"] == 2
    assert seen["raw_refund_paise"] == 12_080
    assert seen["duplicate_refund_paise"] == 6_040
    assert seen["refund_gap_hours"] == [6.0]
    assert seen["night_orders_before_launch_if_unconverted"] == 1


@pytest.mark.parametrize(("time", "pairs"), [("20:05:00", 1), ("20:05:01", 0)])
def test_close_pairs_are_at_most_five_minutes_apart(raw, stores, tmp_path, time, pairs):
    changed = raw.copy()
    changed.loc[25, "created_at"] = f"2026-10-10 {time}"  # the first order is at 20:00:00
    seen = observe(clean_orders(changed, stores), write_raw(tmp_path, changed, stores))
    assert seen["close_pairs"] == pairs
