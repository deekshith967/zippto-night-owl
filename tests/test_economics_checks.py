"""Every check must notice the damage it exists to notice, and name itself."""

import dataclasses
import json

import numpy as np
import pandas as pd
import pytest

from nightowl.economics_checks import (
    TABLE_KEYS,
    cell_differences,
    check_no_ids,
    check_targets,
    connect,
    run_economics_checks,
    sql_tables,
)
from nightowl.targets import Target
from nightowl.unit_economics import Economics, calculate
from tests.conftest import EXAMPLE_COST_SHEET, EXAMPLE_NIGHTS, clean_example


def failed(result: Economics, dirs) -> set[str]:
    """The numbers of the checks that fail, such as {"U5"}."""
    checks = run_economics_checks(result, *dirs, EXAMPLE_NIGHTS)
    return {c.check.split()[0] for c in checks if not c.passed}


def with_table(result: Economics, name: str, table: pd.DataFrame) -> Economics:
    return dataclasses.replace(result, tables={**result.tables, name: table})


def with_cell(table: pd.DataFrame, row: int, column: str, value: object) -> pd.DataFrame:
    changed = table.copy()
    changed[column] = changed[column].astype("object")
    changed.iloc[row, changed.columns.get_loc(column)] = value
    return changed.astype({column: "float64"}) if isinstance(value, float) else changed


def test_the_example_passes_every_check(example, example_dirs):
    checks = run_economics_checks(example, *example_dirs, EXAMPLE_NIGHTS)
    assert [c for c in checks if not c.passed] == []
    assert {c.check.split()[0] for c in checks} == {
        *(f"U{n}" for n in range(1, 12)),
        "U14",
    }


# --- U1: input ----------------------------------------------------------------


def test_u1_changed_input(example, tmp_path):
    raw_dir, data_dir = clean_example(tmp_path)
    orders = data_dir / "processed" / "orders_clean.parquet"
    pd.read_parquet(orders).iloc[::-1].to_parquet(orders, index=False)
    assert "U1" in failed(example, (raw_dir, data_dir))


# --- U2 and U3: orders --------------------------------------------------------


def test_u2_repeated_order(example, example_dirs):
    repeated = pd.concat([example.orders, example.orders.iloc[[0]]], ignore_index=True)
    assert "U2" in failed(dataclasses.replace(example, orders=repeated), example_dirs)


def test_u2_one_order_replaced_by_a_copy_of_another(example, example_dirs):
    # The number of rows is right, but one order is missing and one is there twice.
    swapped = pd.concat([example.orders.iloc[1:], example.orders.iloc[[1]]], ignore_index=True)
    assert "U2" in failed(dataclasses.replace(example, orders=swapped), example_dirs)


@pytest.mark.parametrize(
    "column",
    [
        "customer_id",
        "store_id",
        "city",
        "order_time_ist",
        "gmv",
        "discount",
        "delivery_fee",
        "refund_amount",
        "promised_minutes",
        "delivered_minutes",
    ],
)
def test_u2_clean_column_changed_in_one_order(example, example_dirs, column):
    # Order 2 takes one value from order 3, or from order 4 where 2 and 3 are the same.
    orders = example.orders.copy()
    other = orders.loc[3 if column == "promised_minutes" else 2, column]
    assert orders.loc[1, column] != other
    orders.loc[1, column] = other
    assert "U2" in failed(dataclasses.replace(example, orders=orders), example_dirs)


@pytest.mark.parametrize("column", ["rider_cost", "hour_band"])
def test_u3_order_without_rider_cost_or_band(example, example_dirs, column):
    orders = example.orders.copy()
    orders.loc[3, column] = np.nan
    assert "U3" in failed(dataclasses.replace(example, orders=orders), example_dirs)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("goods_margin", 1.0),
        ("net_revenue", 1.0),
        ("rider_cost", 57.99),
        ("packaging_cost", 7.01),
        ("direct_contribution", 70.01),
        ("store_cost", 1150.01),
        ("period", "day"),
        ("hour", 1),
        ("order_date", pd.Timestamp("2026-09-29")),
        ("hour_band", "01"),
        ("week", 10),
        ("since_launch", False),
    ],
)
def test_u9_one_wrong_value_in_one_order(example, example_dirs, column, value):
    orders = example.orders.copy()
    assert orders.loc[0, column] != value
    orders.loc[0, column] = value
    assert "U9" in failed(dataclasses.replace(example, orders=orders), example_dirs)


# --- U4 and U5: store-nights --------------------------------------------------


def test_u4_night_order_at_a_store_that_is_closed_at_night(example, tmp_path):
    raw_dir, data_dir = clean_example(tmp_path)
    stores = raw_dir / "stores.csv"
    text = stores.read_text(encoding="utf-8")
    stores.write_text(text.replace("Hyderabad,True", "Hyderabad,False"), encoding="utf-8")
    assert "U4" in failed(example, (raw_dir, data_dir))


def test_u5_missing_store_night(example, example_dirs):
    idle_row = example.store_nights.index[example.store_nights["orders"] == 0][0]
    fewer = example.store_nights.drop(index=idle_row)
    assert "U5" in failed(dataclasses.replace(example, store_nights=fewer), example_dirs)


def test_u5_store_night_replaced_by_a_copy_of_another(example, example_dirs):
    rows = example.store_nights
    swapped = pd.concat([rows.iloc[1:], rows.iloc[[1]]], ignore_index=True)
    assert "U5" in failed(dataclasses.replace(example, store_nights=swapped), example_dirs)


@pytest.mark.parametrize("column", ["city", "week", "orders", "direct_contribution", "store_cost"])
def test_u5_wrong_value_in_one_store_night(example, example_dirs, column):
    rows = example.store_nights.copy()
    rows.loc[0, column] = "Hyderabad" if column == "city" else rows.loc[0, column] + 1
    assert "U5" in failed(dataclasses.replace(example, store_nights=rows), example_dirs)


def test_u5_shared_and_idle_cost_swapped(example, example_dirs):
    # The city totals stay right, so U8 cannot notice.
    rows = example.store_nights.copy()
    rows[["shared_cost", "idle_cost"]] = rows[["idle_cost", "shared_cost"]].to_numpy()
    found = failed(dataclasses.replace(example, store_nights=rows), example_dirs)
    assert "U5" in found
    assert "U8" not in found


# --- U6 to U8: tables add up ---------------------------------------------------


@pytest.mark.parametrize("column", ["goods_margin", "rider_cost", "store_cost", "net_gmv"])
def test_u6_steps_do_not_add_up(example, example_dirs, column):
    table = example.tables["night_by_city"]
    broken = with_cell(table, 0, column, float(table[column].iloc[0]) + 1)
    assert "U6" in failed(with_table(example, "night_by_city", broken), example_dirs)


@pytest.mark.parametrize(
    "name",
    [
        "night_by_city",
        "night_by_hour",
        "night_by_city_hour",
        "night_by_week",
        "night_by_city_week",
        "night_by_store",
        "all_orders_by_city",
        "all_orders_by_city_band",
    ],
)
def test_u7_group_missing_from_a_table(example, example_dirs, name):
    table = example.tables[name]
    fewer = table[table["orders"] != table["orders"].max()]
    assert "U7" in failed(with_table(example, name, fewer), example_dirs)


def test_u7_idle_line_missing(example, example_dirs):
    table = example.tables["night_by_hour"]
    no_idle = table[table["hour_band"] != "idle"]
    assert "U7" in failed(with_table(example, "night_by_hour", no_idle), example_dirs)


@pytest.mark.parametrize("column", ["shared_cost", "idle_cost"])
def test_u8_store_cost_lost(example, example_dirs, column):
    rows = example.store_nights.copy()
    rows[column] = 0.0
    assert "U8" in failed(dataclasses.replace(example, store_nights=rows), example_dirs)


def test_u8_store_cost_moved_between_cities(example, example_dirs):
    # The total stays 9,200, but Bengaluru carries 1 rupee of Hyderabad's cost.
    rows = example.store_nights.copy()
    rows["shared_cost"] += rows["city"].map({"Bengaluru": 0.5, "Hyderabad": -0.5})
    assert rows["shared_cost"].sum() == example.store_nights["shared_cost"].sum()
    assert "U8" in failed(dataclasses.replace(example, store_nights=rows), example_dirs)


# --- U9: Python against SQL ---------------------------------------------------


@pytest.fixture(scope="module")
def recalculated(example, example_dirs):
    with connect(example, *example_dirs, EXAMPLE_NIGHTS) as con:
        return sql_tables(con)


def test_u9_notices_one_changed_cell_in_every_column_of_every_table(example, recalculated):
    checked = 0
    for name, keys in TABLE_KEYS.items():
        table = example.tables[name]
        assert cell_differences(table, recalculated[name], keys) == []
        for column in table.columns.difference(keys):
            values = table[column]
            row = int(np.flatnonzero(values.notna())[0]) if values.notna().any() else 0
            old = values.iloc[row]
            if values.dtype == bool:
                new = not old
            elif pd.api.types.is_integer_dtype(values):
                new = old + 1
            else:
                new = (0.0 if pd.isna(old) else float(old)) + 0.02
            changed = with_cell(table, row, column, new)
            found = cell_differences(changed, recalculated[name], keys)
            assert len(found) == 1, (name, column)
            assert column in found[0]
            checked += 1
    assert checked > 300


def test_u9_missing_value_against_a_number_is_a_difference(example, recalculated):
    table = example.tables["night_by_city"]
    for column in ("margin", "margin_per_order"):
        blank = with_cell(table, 0, column, float("nan"))
        assert len(cell_differences(blank, recalculated["night_by_city"], ["city"])) == 1


def test_u9_two_cities_swapped_with_the_same_totals(example, example_dirs):
    table = example.tables["night_by_city"]
    swapped = table.assign(city=table["city"].tolist()[::-1])
    found = failed(with_table(example, "night_by_city", swapped), example_dirs)
    assert "U9" in found
    assert "U7" not in found  # the totals still agree, so only U9 can notice


@pytest.mark.parametrize("name", TABLE_KEYS)
def test_u9_missing_repeated_or_absent_table(example, example_dirs, recalculated, name):
    table, keys = example.tables[name], TABLE_KEYS[name]
    assert cell_differences(table.iloc[1:], recalculated[name], keys)
    twice = pd.concat([table, table.iloc[[0]]])
    assert cell_differences(twice, recalculated[name], keys)
    absent = {n: t for n, t in example.tables.items() if n != name}
    assert "U9" in failed(dataclasses.replace(example, tables=absent), example_dirs)


def test_u9_column_missing_from_a_table(example, recalculated):
    table = example.tables["night_by_city"].drop(columns="margin")
    assert cell_differences(table, recalculated["night_by_city"], ["city"])


# --- U10, U11 and U14 ---------------------------------------------------------


def test_u10_refund_lost(example, example_dirs):
    table = example.tables["period"]
    night = table.index[table["period"] == "night"][0]
    lost = with_cell(table, night, "refund_amount", 0.0)
    assert "U10" in failed(with_table(example, "period", lost), example_dirs)


@pytest.mark.parametrize(
    ("name", "column", "value"),
    [
        ("night_by_city", "margin", float("nan")),
        ("night_by_city", "margin_per_order", float("nan")),
        ("night_by_city", "margin_per_order", float("inf")),
        ("night_by_city", "margin", float("-inf")),
        ("period", "on_time_pct", 100.5),
        ("period", "refund_rate_pct", -0.5),
        ("break_even", "break_even_orders", float("nan")),
        ("break_even", "break_even_orders", -5.0),
    ],
)
def test_u11_impossible_value(example, example_dirs, name, column, value):
    broken = with_cell(example.tables[name], 0, column, value)
    assert "U11" in failed(with_table(example, name, broken), example_dirs)


def test_u11_ratio_of_an_empty_group_must_stay_missing(example, example_dirs):
    table = example.tables["night_by_hour"]
    row = int(np.flatnonzero(table["hour_band"] == "02")[0])
    zero = with_cell(table, row, "margin_per_order", 0.0)
    assert "U11" in failed(with_table(example, "night_by_hour", zero), example_dirs)


def test_u14_cancelled_order_lost_or_replaced(example, example_dirs):
    none = dataclasses.replace(example, cancelled=example.cancelled.iloc[0:0])
    assert "U14" in failed(none, example_dirs)
    other = dataclasses.replace(example, cancelled=example.cancelled.assign(order_id="O0000001"))
    assert "U14" in failed(other, example_dirs)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("store_id", "SHYD00"),
        ("city", "Hyderabad"),
        ("order_time_ist", pd.Timestamp("2026-09-28 20:30:00")),
        ("order_date", pd.Timestamp("2026-09-28")),
        ("hour", 20),
        ("hour_band", "01"),
        ("period", "day"),
        ("week", 10),
        ("since_launch", False),
    ],
)
def test_u14_one_wrong_value_in_a_cancelled_order(example, example_dirs, column, value):
    cancelled = example.cancelled.assign(**{column: value})
    assert "U14" in failed(dataclasses.replace(example, cancelled=cancelled), example_dirs)


def test_costs_with_more_than_two_decimals_agree(tmp_path):
    dirs = clean_example(tmp_path, {**EXAMPLE_COST_SHEET, "packaging_cost_per_order": 7.125})
    assert failed(calculate(*dirs, EXAMPLE_NIGHTS), dirs) == set()


# --- U12: no IDs in shared outputs ---------------------------------------------


@pytest.mark.parametrize(
    "leak",
    ["O0000001", "O0000002-R", "C000001", "RBEN001", "C_TEST_QA", "row_O0000001", "C000001_x"],
)
def test_u12_id_in_an_output(leak):
    texts = {"a.json": '{"orders": 1000001, "store_id": "SBEN00"}', "b.json": f'["{leak}"]'}
    checks = check_no_ids(texts)
    assert {c.check: c.passed for c in checks} == {
        "U12 IDs in a.json": True,
        "U12 IDs in b.json": False,
    }


@pytest.mark.parametrize("before", ["\n", "\t", "\r"])
def test_u12_id_after_an_escaped_line_break(before):
    # JSON writes a line break as \\n, so the ID seems to follow the letter n.
    text = json.dumps({"note": f"x{before}O0000001"})
    assert not check_no_ids({"a.json": text})[0].passed


# --- U13: the numbers in the plan -----------------------------------------------


def test_u13_targets(example):
    good = Target("night_by_city", {"city": "Bengaluru"}, "margin_per_order", -2259, 0.005)
    wrong = dataclasses.replace(good, value=-2258)
    no_row = dataclasses.replace(good, where={"city": "Pune"})
    checks = check_targets(example.tables, [good, wrong, no_row])
    assert [c.passed for c in checks] == [True, False, False]
    assert all(c.check.startswith("U13 night_by_city") for c in checks)


def test_u13_missing_value_is_never_a_match(example):
    empty = Target("night_by_hour", {"hour_band": "02"}, "margin_per_order", 0, 1000)
    assert not check_targets(example.tables, [empty])[0].passed
