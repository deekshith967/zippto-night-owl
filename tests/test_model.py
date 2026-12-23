"""Costs, order economics and store-nights, against the hand-worked example."""

import json

import pandas as pd
import pytest

from nightowl.clean import CleaningError
from nightowl.model import (
    ModelError,
    add_economics,
    allocate_store_cost,
    build_store_nights,
    load_cancelled_orders,
    load_clean_orders,
    read_costs,
)
from tests.conftest import (
    EXAMPLE_COST_SHEET,
    EXAMPLE_NIGHTS,
    EXAMPLE_RIDER_COSTS,
    clean_example,
    write_costs,
)

NIGHT_ORDERS = ["O0000001", "O0000002", "O0000003"]


@pytest.fixture
def costs(example_raw_dir):
    return read_costs(example_raw_dir)


@pytest.fixture
def orders(example_orders, costs):
    return add_economics(example_orders, costs).set_index("order_id", drop=False)


@pytest.fixture
def store_nights(orders, example_stores, costs):
    return build_store_nights(orders, example_stores, costs, EXAMPLE_NIGHTS)


@pytest.fixture
def cleaned_dir(tmp_path):
    """A data folder written by the M1 pipeline from the example, which a test may change."""
    return clean_example(tmp_path / "example")[1]


# --- Costs --------------------------------------------------------------------


def test_costs_are_read_from_the_files(costs):
    assert (costs.goods_margin, costs.packaging, costs.night_store) == (0.22, 7.0, 2300.0)
    assert costs.rider_by_hour == tuple(float(cost) for cost in EXAMPLE_RIDER_COSTS)


@pytest.mark.parametrize("name", EXAMPLE_COST_SHEET)
@pytest.mark.parametrize("value", [None, -1.0, "7", True, float("nan"), float("inf")])
def test_bad_or_missing_cost_stops(tmp_path, name, value):
    sheet = {**EXAMPLE_COST_SHEET, name: value}
    if value is None:
        del sheet[name]
    with pytest.raises(ModelError, match=name):
        read_costs(write_costs(tmp_path, sheet))


@pytest.mark.parametrize(
    "lines",
    [
        [f"{h},34" for h in range(23)],  # hour 23 is missing
        [f"{h},34" for h in [*range(24), 5]],  # hour 5 appears twice
        [f"{h},34" for h in [*range(23), 24]],  # there is no hour 24
        [*(f"{h},34" for h in range(23)), "23,-1"],
        [*(f"{h},34" for h in range(23)), "23,"],
        [*(f"{h},34" for h in range(23)), "23,free"],
    ],
)
def test_bad_rider_cost_file_stops(tmp_path, lines):
    write_costs(tmp_path)
    text = "\n".join(["hour,rider_cost_per_order", *lines]) + "\n"
    (tmp_path / "cost_rider_by_hour.csv").write_text(text, encoding="utf-8")
    with pytest.raises(ModelError, match="rider"):
        read_costs(tmp_path)


# --- Order economics ----------------------------------------------------------


@pytest.mark.parametrize(
    ("order_id", "net_revenue", "rider", "direct"),
    [
        ("O0000001", 135.00, 58, 70.00),
        ("O0000002", 77.00, 58, 12.00),
        ("O0000003", 91.00, 58, 26.00),
        ("O0000004", 147.00, 42, 98.00),
        ("O0000005", 218.50, 42, 169.50),
        ("O0000006", 191.00, 42, 142.00),
    ],
)
def test_order_economics_by_hand(orders, order_id, net_revenue, rider, direct):
    order = orders.loc[order_id]
    assert order["net_revenue"] == pytest.approx(net_revenue)
    assert order["rider_cost"] == rider
    assert order["packaging_cost"] == 7
    assert order["direct_contribution"] == pytest.approx(direct)


@pytest.mark.parametrize(
    ("order_id", "period", "hour_band", "since_launch", "week"),
    [
        ("O0000001", "night", "00", True, 9),  # 00:00:00
        ("O0000002", "night", "03", True, 9),  # 03:59:59
        ("O0000003", "night", "01", True, 9),
        ("O0000004", "day", "04-05", True, 9),  # 04:00:00
        ("O0000005", "day", "22-23", True, 9),  # 22:00:00
        ("O0000006", "day", "22-23", False, 8),  # the last second before launch
    ],
)
def test_time_boundaries(orders, order_id, period, hour_band, since_launch, week):
    order = orders.loc[order_id]
    assert (order["period"], order["hour_band"]) == (period, hour_band)
    assert (order["since_launch"], order["week"]) == (since_launch, week)


def test_each_hour_falls_in_its_band_and_gets_its_own_rider_cost(example_orders, tmp_path):
    # All 24 costs differ. In the real file, hours 0 to 3 are equal, which would hide a mistake.
    costs = read_costs(write_costs(tmp_path, rider=[100 + hour for hour in range(24)]))
    day = pd.concat([example_orders.iloc[[0]]] * 24, ignore_index=True).assign(
        order_time_ist=pd.date_range("2026-10-01 00:30", periods=24, freq="h")
    )
    result = add_economics(day, costs)
    assert result["rider_cost"].tolist() == [100 + hour for hour in range(24)]
    assert result["hour_band"].tolist() == (
        ["00", "01", "02", "03"]
        + ["04-05"] * 2
        + ["06-11"] * 6
        + ["12-16"] * 5
        + ["17-21"] * 5
        + ["22-23"] * 2
    )


def test_input_orders_are_not_changed(example_orders, costs):
    before = example_orders.copy(deep=True)
    add_economics(example_orders, costs)
    pd.testing.assert_frame_equal(example_orders, before)


# --- Store-nights -------------------------------------------------------------


def test_store_nights_by_hand(store_nights):
    table = store_nights.set_index(["store_id", "night"]).sort_index()
    first, second = EXAMPLE_NIGHTS
    assert len(table) == 4  # store C does not open at night
    assert table["orders"].to_dict() == {
        ("SBEN00", first): 2,
        ("SBEN00", second): 0,
        ("SHYD00", first): 0,
        ("SHYD00", second): 1,
    }
    assert table["direct_contribution"].tolist() == pytest.approx([82, 0, 0, 26])
    assert table["shared_cost"].tolist() == [2300, 0, 0, 2300]
    assert table["idle_cost"].tolist() == [0, 2300, 2300, 0]
    assert table["store_cost"].sum() == 9200
    assert (table["shared_cost"] + table["idle_cost"]).sum() == 9200
    assert set(table["week"]) == {9}


def test_store_cost_is_shared_between_the_orders_of_that_store_night(orders, store_nights):
    shared = allocate_store_cost(orders, store_nights).set_index("order_id")["store_cost"]
    assert shared[NIGHT_ORDERS].tolist() == [1150, 1150, 2300]
    assert (shared.drop(NIGHT_ORDERS) == 0).all()


def test_day_orders_never_count_towards_a_store_night(orders, store_nights):
    # Order 5 is at a night store on 28 September, but at 22:00.
    row = store_nights[(store_nights["store_id"] == "SBEN00") & (store_nights["orders"] > 0)]
    assert row["direct_contribution"].item() == pytest.approx(82)


@pytest.mark.parametrize(
    "change",
    [
        {"store_id": "SBEN01"},  # closed at night
        {"store_id": "SBEN99"},  # not in the store list
        {"order_date": pd.Timestamp("2026-09-27")},  # before launch
        {"order_date": pd.Timestamp("2026-09-30")},  # after the last night
    ],
)
def test_night_order_outside_the_store_nights_stops(orders, example_stores, costs, change):
    changed = orders.copy()
    for column, value in change.items():
        changed.loc["O0000003", column] = value
    with pytest.raises(ModelError, match="night order"):
        build_store_nights(changed, example_stores, costs, EXAMPLE_NIGHTS)


@pytest.mark.parametrize("value", ["", "yes", "true"])
def test_unreadable_night_enabled_stops(orders, example_stores, costs, value):
    stores = example_stores.copy()
    stores.loc[2, "night_enabled"] = value
    with pytest.raises(ModelError, match="night_enabled"):
        build_store_nights(orders, stores, costs, EXAMPLE_NIGHTS)


# --- Loading what M1 wrote ----------------------------------------------------


def test_loads_the_orders_m1_wrote(example_raw_dir, cleaned_dir, example_orders):
    pd.testing.assert_frame_equal(load_clean_orders(example_raw_dir, cleaned_dir), example_orders)


def test_cancelled_order_is_found_once_at_its_ist_time(example_raw_dir, cleaned_dir):
    cancelled = load_cancelled_orders(example_raw_dir, cleaned_dir)
    assert cancelled["order_id"].tolist() == ["O0000007"]
    row = cancelled.iloc[0]
    assert row["order_time_ist"] == pd.Timestamp("2026-09-29 02:00:00")
    assert (row["city"], row["period"], row["since_launch"]) == ("Bengaluru", "night", True)


@pytest.mark.parametrize("name", ["processed/orders_clean.parquet", "audit/row_ledger.parquet"])
def test_changed_m1_output_stops(example_raw_dir, cleaned_dir, name):
    path = cleaned_dir / name
    table = pd.read_parquet(path)
    table.iloc[1:].to_parquet(path, index=False)
    with pytest.raises(ModelError, match=path.name):
        load_clean_orders(example_raw_dir, cleaned_dir)
    with pytest.raises(ModelError, match=path.name):
        load_cancelled_orders(example_raw_dir, cleaned_dir)


def test_raw_file_changed_since_cleaning_stops(example_raw_dir, cleaned_dir):
    write_costs(example_raw_dir, {**EXAMPLE_COST_SHEET, "packaging_cost_per_order": 8.0})
    with pytest.raises(CleaningError, match="cost_sheet.json"):
        load_clean_orders(example_raw_dir, cleaned_dir)


def test_missing_or_failed_summary_stops(example_raw_dir, cleaned_dir):
    path = cleaned_dir / "audit" / "dq_summary.json"
    summary = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**summary, "status": "failed"}), encoding="utf-8")
    with pytest.raises(ModelError, match="nightowl.pipeline clean"):
        load_clean_orders(example_raw_dir, cleaned_dir)
    path.unlink()
    with pytest.raises(ModelError, match="nightowl.pipeline clean"):
        load_clean_orders(example_raw_dir, cleaned_dir)


def test_rows_of_the_rider_cost_file_may_be_in_any_order(tmp_path):
    folder = write_costs(tmp_path, rider=[100 + hour for hour in range(24)])
    path = folder / "cost_rider_by_hour.csv"
    header, *rows = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([header, *reversed(rows)]) + "\n", encoding="utf-8")
    assert read_costs(folder).rider_by_hour == tuple(100.0 + hour for hour in range(24))
