"""Tests for the cleaning rules R1 to R10.

Row n of the fixture in conftest.py has index n - 1.
"""

import hashlib

import pandas as pd
import pytest

from nightowl.clean import (
    CleaningError,
    attach_refunds,
    clean_orders,
    read_orders,
    read_stores,
    resolve_duplicates,
    standardise,
    to_paise,
    verify_raw_files,
)
from nightowl.config import ORDER_COLUMNS
from tests.conftest import write_raw

BUSINESS_COLUMNS = [
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "order_time_ist",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "refund_amount",
    "refund_order_id",
    "refund_time_ist",
]


def change(raw: pd.DataFrame, row: int, **values: str) -> pd.DataFrame:
    """Return a copy of the raw rows with one row changed."""
    changed = raw.copy()
    for column, value in values.items():
        changed.loc[row - 1, column] = value
    return changed


def add_row(raw: pd.DataFrame, like: int, **values: str) -> pd.DataFrame:
    """Return a copy with one more row, copied from an existing one."""
    extra = raw.loc[[like - 1]].assign(raw_row=len(raw) + 1, **values)
    return pd.concat([raw, extra], ignore_index=True)


def assert_stops(rule: str, raw: pd.DataFrame, stores: pd.DataFrame) -> CleaningError:
    with pytest.raises(CleaningError) as error:
        clean_orders(raw, stores)
    assert error.value.rule == rule
    return error.value


# --- R1 and R2: loading -------------------------------------------------------


def test_changed_missing_and_correct_raw_files(tmp_path):
    (tmp_path / "a.csv").write_bytes(b"x\n1\n")
    good = {"a.csv": hashlib.sha256(b"x\n1\n").hexdigest()}
    verify_raw_files(tmp_path, good)

    (tmp_path / "a.csv").write_bytes(b"x\n2\n")
    with pytest.raises(CleaningError) as changed:
        verify_raw_files(tmp_path, good)
    assert changed.value.rule == "R1"

    with pytest.raises(CleaningError) as missing:
        verify_raw_files(tmp_path, {"b.csv": "0"})
    assert missing.value.rule == "R1"


def test_read_orders_keeps_text_and_numbers_rows(raw_dir):
    orders = read_orders(raw_dir)
    assert orders["raw_row"].tolist() == list(range(1, 27))
    assert orders.loc[11, "city"] == "bengaluru "
    assert orders.loc[0, "gmv"] == "100.00"
    assert orders.loc[0, "promo_code"] == ""


def test_read_orders_rejects_unexpected_columns(raw_dir):
    path = raw_dir / "orders.csv"
    path.write_text(path.read_text().replace("rider_id", "driver_id", 1))
    with pytest.raises(CleaningError, match="unexpected columns in orders.csv: missing rider_id$"):
        read_orders(raw_dir)


def test_columns_in_another_order_or_one_too_many_are_rejected(raw, stores, tmp_path):
    for number, changed in enumerate((raw[raw.columns[::-1]], raw.assign(extra="1"))):
        with pytest.raises(CleaningError, match="other columns or another order$"):
            read_orders(write_raw(tmp_path / str(number), changed, stores))


def test_a_file_without_a_header_is_rejected_without_quoting_its_first_order(raw_dir):
    path = raw_dir / "orders.csv"
    first_order = path.read_text().splitlines()[1]
    path.write_text(path.read_text().split("\n", 1)[1])
    with pytest.raises(CleaningError, match="R2") as error:
        read_orders(raw_dir)
    assert not [
        value for value in first_order.split(",") if len(value) > 3 and value in str(error.value)
    ]


def test_order_file_without_rows_stops(raw, stores, tmp_path):
    with pytest.raises(CleaningError) as error:
        read_orders(write_raw(tmp_path, raw.iloc[:0], stores))
    assert error.value.rule == "R2"


def test_stores_need_one_row_per_store_with_a_city(raw, stores, tmp_path):
    for bad in (pd.concat([stores, stores.iloc[[0]]]), stores.drop(columns="city")):
        with pytest.raises(CleaningError) as error:
            read_stores(write_raw(tmp_path, raw, bad))
        assert error.value.rule == "R2"


# --- R3: time zones -----------------------------------------------------------


def test_utc_is_converted_and_ist_is_left_alone(raw, stores):
    times = standardise(raw, stores).set_index("raw_row")["order_time_ist"]
    assert times[8] == pd.Timestamp("2026-10-07 00:00:00")  # 18:30 UTC, day before
    assert times[7] == pd.Timestamp("2026-10-07 00:00:00")  # already IST
    assert times[9] == pd.Timestamp("2026-10-08 03:59:59")
    assert times[10] == pd.Timestamp("2026-10-08 04:00:00")  # 22:30 UTC, day before


def test_exact_launch_moment_from_utc(raw, stores):
    changed = change(raw, 13, created_at="2026-09-27T18:30:00Z")
    result = clean_orders(changed, stores).orders.set_index("order_id")
    assert result.loc["O0000009", "order_time_ist"] == pd.Timestamp("2026-09-28 00:00:00")


@pytest.mark.parametrize(
    "value",
    [
        "2026-10-05T12:00:00+05:30",
        "2026-10-05T12:00:00",
        "05-10-2026 12:00:00",
        "2026-13-05 12:00:00",
        "2026-10-05T12:00:00Z",  # UTC text on an app row
        "",
    ],
)
def test_unexpected_time_stops(raw, stores, value):
    assert_stops("R3", change(raw, 25, created_at=value), stores)


def test_legacy_row_without_z_stops(raw, stores):
    assert_stops("R3", change(raw, 10, created_at="2026-10-07 22:30:00"), stores)


# --- R4: cities ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("spelling", "store", "city"),
    [
        ("bengaluru ", "SBEN00", "Bengaluru"),
        ("Bangalore", "SBEN00", "Bengaluru"),
        ("BLR", "SBEN00", "Bengaluru"),
        ("mumbai", "SMUM00", "Mumbai"),
        ("Bombay", "SMUM00", "Mumbai"),
        ("Gurgaon", "SGUR00", "Gurugram"),
        ("gurugram", "SGUR00", "Gurugram"),
        ("hyderabad ", "SHYD00", "Hyderabad"),
        ("Hyd", "SHYD00", "Hyderabad"),
    ],
)
def test_every_known_spelling(raw, stores, spelling, store, city):
    changed = change(raw, 25, city=spelling, store_id=store)
    assert standardise(changed, stores).loc[24, "city"] == city


@pytest.mark.parametrize(
    "values", [{"city": "Pune"}, {"city": "Bengaluru"}, {"store_id": "SPUN00"}]
)
def test_unknown_city_wrong_store_and_unknown_store_stop(raw, stores, values):
    assert_stops("R4", change(raw, 25, **values), stores)


# --- R5: values ---------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        {"status": "RETURNED"},
        {"gmv": ""},
        {"gmv": "abc"},
        {"gmv": "210.005"},
        {"gmv": "0.0"},
        {"gmv": "-5.0"},
        {"discount": "-1.0"},
        {"delivery_fee": "-1.0"},
        {"delivered_minutes": ""},
        {"delivered_minutes": "9.5"},
        {"promised_minutes": ""},
        {"is_test": "yes"},
        {"order_id": ""},
        {"order_id": "O0000016 "},
        {"order_id": "O0000016-R"},  # refund ID on a delivered row
        {"customer_id": ""},
        {"rider_id": ""},
        {"source_system": "web"},
        {"gmv": "\uff12\uff11\uff10"},  # 210 in full-width digits
        {"promised_minutes": "\uff11\uff10"},
        {"promised_minutes": "9" * 25},
    ],
)
def test_bad_values_stop(raw, stores, values):
    assert_stops("R5", change(raw, 25, **values), stores)


def test_positive_refund_and_refund_without_suffix_stop(raw, stores):
    assert_stops("R5", change(change(raw, 19, gmv="60.40"), 20, gmv="60.40"), stores)
    assert_stops("R5", change(raw, 20, order_id="O0000099"), stores)


def test_refund_value_that_changes_while_it_is_attached_stops(raw, stores, monkeypatch):
    merge = pd.DataFrame.merge

    def one_paisa_more(self, *args, **options):
        merged = merge(self, *args, **options)
        if "refund_amount" not in merged:
            return merged  # an earlier step
        return merged.assign(refund_amount=merged["refund_amount"] + 0.01)

    monkeypatch.setattr(pd.DataFrame, "merge", one_paisa_more)
    error = assert_stops("R8", raw, stores)
    assert "refund value changed while attaching" in str(error)


def test_input_is_not_modified(raw, stores):
    before = raw.copy()
    clean_orders(raw, stores)
    pd.testing.assert_frame_equal(raw, before)


# --- R6: duplicates -----------------------------------------------------------


def test_app_copy_is_kept_then_lowest_row(raw, stores):
    kept, _ = resolve_duplicates(standardise(raw, stores))
    rows = kept.set_index("order_id")["raw_row"]
    assert rows["O0000001"] == 1  # two app copies: the lower row
    assert rows["O0000002"] == 4  # the app copy comes second in the file
    assert rows["O0000004"] == 7  # the app copy comes first in the file


def test_audit_says_what_differed(raw, stores):
    _, audit = resolve_duplicates(standardise(raw, stores))
    assert audit.set_index("removed_raw_row")["difference"].to_dict() == {
        2: "identical",
        3: "city+time+source",
        6: "city",
        8: "time+source",
        19: "city+time+source",
        22: "identical",
        24: "identical",
    }


def test_audit_preserves_both_raw_versions(raw, stores):
    _, audit = resolve_duplicates(standardise(raw, stores))
    row = audit.set_index("removed_raw_row").loc[3]
    assert row["kept_raw_row"] == 4
    assert (row["city_removed"], row["city_kept"]) == ("BLR", "Bengaluru")
    assert row["created_at_removed"] == "2026-10-05T19:30:00Z"
    assert row["created_at_kept"] == "2026-10-06 01:00:00"


def test_audit_keeps_the_raw_text_of_every_field(raw, stores):
    # Same value, typed differently: not a conflict, but not identical either.
    changed = change(raw, 2, gmv="100.0", delivered_minutes="9")
    _, audit = resolve_duplicates(standardise(changed, stores))
    row = audit.set_index("removed_raw_row").loc[2]
    assert row["difference"] == "gmv+delivered_minutes"
    assert (row["gmv_kept"], row["gmv_removed"]) == ("100.00", "100.0")
    for column in ORDER_COLUMNS[1:]:
        assert row[f"{column}_kept"] == changed.loc[0, column]
        assert row[f"{column}_removed"] == changed.loc[1, column]


def test_three_copies_keep_one_and_audit_two(raw, stores):
    kept, audit = resolve_duplicates(standardise(add_row(raw, like=1), stores))
    assert (kept["order_id"] == "O0000001").sum() == 1
    assert sorted(audit.loc[audit["order_id"] == "O0000001", "removed_raw_row"]) == [2, 27]


@pytest.mark.parametrize(
    ("row", "values"),
    [
        (2, {"gmv": "100.01"}),
        (2, {"promo_code": "SAVE15"}),  # blank against a code
        (3, {"promo_code": ""}),  # a code against blank
        (2, {"promo_code": "NA"}),  # text NA is not blank
        (4, {"rider_id": "RBEN002"}),
        (4, {"customer_id": "C000099"}),
        (6, {"delivered_minutes": "10.0"}),
        (6, {"promised_minutes": "15"}),
        (8, {"created_at": "2026-10-06T18:30:01Z"}),
        (24, {"status": "DELIVERED", "delivered_minutes": "9.0"}),
        (19, {"gmv": "-60.41"}),
        (2, {"store_id": "SBEN01"}),  # another store in the same city
        (2, {"discount": "0.01"}),
        (2, {"delivery_fee": "0.0"}),
        (2, {"status": "CANCELLED"}),
        (23, {"delivered_minutes": "9.0"}),  # a value against blank
        (24, {"delivered_minutes": "9.0"}),  # blank against a value
    ],
)
def test_conflicting_copies_stop_and_are_reported(raw, stores, row, values):
    changed = change(raw, row, **values)
    error = assert_stops("R6", changed, stores)
    order_id = changed.loc[row - 1, "order_id"]
    assert error.rows["order_id"].tolist() == [order_id, order_id]


@pytest.mark.parametrize(("column", "value"), [("city", "Mumbai"), ("is_test", True)])
def test_copies_must_agree_on_city_and_test_flag(raw, stores, column, value):
    # In a full run R4 or R7 would stop first, so R6 is tested on its own.
    orders = standardise(raw, stores)
    orders.loc[1, column] = value
    with pytest.raises(CleaningError) as error:
        resolve_duplicates(orders)
    assert error.value.rule == "R6"


def test_blank_on_both_copies_is_not_a_conflict(raw, stores):
    _, audit = resolve_duplicates(standardise(raw, stores))
    assert 24 in audit["removed_raw_row"].tolist()  # blank promo code and minutes


def test_reversed_preference_gives_the_same_business_content(raw, stores):
    app = clean_orders(raw, stores, prefer="app").orders[BUSINESS_COLUMNS]
    legacy = clean_orders(raw, stores, prefer="legacy_pos").orders[BUSINESS_COLUMNS]
    pd.testing.assert_frame_equal(app, legacy)


# --- R7: test orders ----------------------------------------------------------


@pytest.mark.parametrize(
    ("row", "values"),
    [
        (25, {"is_test": "True"}),
        (25, {"customer_id": "C_TEST_QA"}),
        (25, {"order_id": "T0000009"}),
    ],
)
def test_disagreeing_test_markers_stop(raw, stores, row, values):
    assert_stops("R7", change(raw, row, **values), stores)


# --- R8: refunds --------------------------------------------------------------


def refund_rows(raw: pd.DataFrame, **values: str) -> pd.DataFrame:
    """Change both copies of the only refund, rows 19 and 20."""
    return change(change(raw, 19, **values), 20, **values)


def test_refund_is_attached_without_changing_gmv(raw, stores):
    order = clean_orders(raw, stores).orders.set_index("order_id").loc["O0000014"]
    assert order["gmv"] == 500.00
    assert order["refund_amount"] == 60.40
    assert order["refund_order_id"] == "O0000014-R"
    assert order["order_time_ist"] == pd.Timestamp("2026-11-22 22:00:00")
    assert order["refund_time_ist"] == pd.Timestamp("2026-11-23 04:00:00")


def test_orders_without_a_refund_have_zero(raw, stores):
    orders = clean_orders(raw, stores).orders
    others = orders[orders["order_id"] != "O0000014"]
    assert (others["refund_amount"] == 0).all()
    assert others["refund_order_id"].isna().all()


def test_full_refund_is_allowed(raw, stores):
    orders = clean_orders(refund_rows(raw, gmv="-500.00"), stores).orders
    assert orders["refund_amount"].sum() == 500.00


@pytest.mark.parametrize(
    "values",
    [
        {"order_id": "O0000099-R"},  # no parent
        {
            "order_id": "O0000015-R",  # cancelled parent, everything else matching
            "customer_id": "C000015",
            "store_id": "SHYD00",
            "rider_id": "RHYD001",
            "city": "Hyderabad",
        },
        {"gmv": "-500.01"},
        {"customer_id": "C000099"},
        {"rider_id": "RBEN002"},
        {"store_id": "SBEN01"},
    ],
)
def test_refunds_that_cannot_be_trusted_stop(raw, stores, values):
    assert_stops("R8", refund_rows(raw, **values), stores)


def test_refund_of_a_test_order_stops(raw, stores):
    kept, _ = resolve_duplicates(standardise(raw, stores))
    is_refund = kept["status"] == "REFUNDED"
    # Everything matches the test order, so only its being a test can stop this.
    to_test_order = kept.assign(
        order_id=kept["order_id"].mask(is_refund, "T0000001-R"),
        customer_id=kept["customer_id"].mask(is_refund, "C_TEST_QA"),
        store_id=kept["store_id"].mask(is_refund, "SGUR00"),
        rider_id=kept["rider_id"].mask(is_refund, "RGUR001"),
        gmv=kept["gmv"].mask(is_refund, -1.00),
    )
    with pytest.raises(CleaningError, match="no delivered original order") as error:
        attach_refunds(to_test_order)
    assert error.value.rule == "R8"


def test_two_refunds_for_one_order_stop(raw, stores):
    kept, _ = resolve_duplicates(standardise(raw, stores))
    refund = kept[kept["status"] == "REFUNDED"]
    with pytest.raises(CleaningError) as error:
        attach_refunds(pd.concat([kept, refund], ignore_index=True))
    assert error.value.rule == "R8"


# --- R9, R10 and the whole result ---------------------------------------------


def test_every_row_has_the_hand_assigned_outcome(raw, stores, expected_outcomes):
    ledger = clean_orders(raw, stores).ledger
    assert ledger["raw_row"].tolist() == raw["raw_row"].tolist()
    assert ledger["outcome"].tolist() == expected_outcomes


def test_hand_calculated_totals(raw, stores):
    orders = clean_orders(raw, stores).orders
    assert len(orders) == 13
    assert to_paise(orders["gmv"]).sum() == 234_605
    assert to_paise(orders["discount"]).sum() == 9_236
    assert to_paise(orders["delivery_fee"]).sum() == 15_000
    assert to_paise(orders["refund_amount"]).sum() == 6_040


def test_hand_calculated_rule_counts(raw, stores):
    assert clean_orders(raw, stores).rule_counts == {
        "raw_rows": 26,
        "utc_rows": 6,
        "city_rows_changed": 8,
        "duplicates": 7,
        "test_rows": 1,
        "refunds_attached": 1,
        "cancelled_rows": 1,
        "outside_window_rows": 3,
        "clean_orders": 13,
    }


def test_five_minute_pair_stays_as_two_orders(raw, stores):
    orders = clean_orders(raw, stores).orders
    assert {"O0000016", "O0000017"} <= set(orders["order_id"])


def test_window_start_is_included(raw, stores):
    changed = change(raw, 14, created_at="2026-08-03 00:00:00")
    assert clean_orders(changed, stores).ledger.loc[13, "outcome"] == "kept"


def test_refund_leaves_with_an_order_outside_the_window(raw, stores):
    changed = change(raw, 18, created_at="2026-11-23 00:00:00")
    result = clean_orders(changed, stores)
    assert result.ledger.loc[17, "outcome"] == "outside_window"
    assert result.ledger.loc[19, "outcome"] == "outside_window"
    assert result.orders["refund_amount"].sum() == 0


def test_ledger_links_removed_rows_to_what_replaced_them(raw, stores):
    ledger = clean_orders(raw, stores).ledger.set_index("raw_row")
    assert ledger.loc[3, "kept_raw_row"] == 4
    assert ledger.loc[19, "kept_raw_row"] == 20
    assert ledger.loc[20, "attached_to_order_id"] == "O0000014"


def test_paise_are_rounded_not_cut_off():
    # 4.35 * 100 is 434.99999999999994 in floating point.
    assert to_paise(pd.Series([4.35, 1.10])).tolist() == [435, 110]
