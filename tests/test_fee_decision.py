"""City results at one fee, and the experiment over time: by hand, in Python and in SQL.

Two cities, five users in each group, and city mixes that differ on purpose. A night order
earns 25% of its value plus the fee, minus 15 (10 rider, 5 packaging). A store-night costs 1.

    User  City       Group    Earned before store cost (week)      In total
    1     Bengaluru  free     10 (9), 20 (13)                      30
    2     Bengaluru  free     10 (9)                               10
    3     Bengaluru  free     nothing                               0
    4     Hyderabad  free     10 (10)                              10
    5     Hyderabad  free     day and cancelled orders only         0
    6     Bengaluru  control  35 (9), refund of 40                 35
    7     Bengaluru  control  45 (14)                              45
    8     Hyderabad  control  25 (9)                               25
    9     Hyderabad  control  35 (16)                              35
    10    Hyderabad  control  nothing                               0

Each city has 5 users and one night store, so 56 of store cost. A second store in Hyderabad
is closed at night and costs nothing.
"""

import duckdb
import numpy as np
import pandas as pd
import pytest
from scipy import stats

from nightowl.answers import load_inputs
from nightowl.config import LAUNCH_NIGHTS, SQL_DIR
from nightowl.experiment import ASSUMPTIONS, read_customers
from nightowl.fee_decision import (
    CANNOT_TELL,
    CHANGE,
    CITY_ASSUMPTION,
    CITY_NOTE,
    CITY_STATEMENTS,
    CONTRIBUTION,
    EARLY_HALF,
    EVERY_WEEK,
    HAD_ORDERED,
    LATE_HALF,
    ORDER_STATUS,
    ORDERED,
    ORDERS,
    POST_HOC,
    _projected,
    _reading,
    calculate_fee_decision,
    fee_users,
    money_word,
)
from nightowl.fee_decision_checks import (
    FEWEST_FOR_SQL,
    check_coverage,
    compare_with_sql,
    sql_tables,
)
from nightowl.model import ModelError
from tests.conftest import (
    EXAMPLE_ORDERS_CSV,
    _read,
    clean_folder,
    write_answer_files,
    write_costs,
    write_customers,
    write_raw,
)

STORES = "store_id,city,night_enabled\nSBEN00,Bengaluru,True\nSHYD00,Hyderabad,True\n"
STORES += "SHYD01,Hyderabad,False\n"
COSTS = {
    "gross_margin_on_goods": 0.25,
    "packaging_cost_per_order": 5.0,
    "night_store_cost_per_store_per_night_inr": 1.0,
}
CUSTOMERS = [f"C{number:06d}" for number in range(1, 11)]
CITY = dict(zip(CUSTOMERS, ["Bengaluru"] * 3 + ["Hyderabad"] * 2, strict=False))
CITY |= dict(zip(CUSTOMERS[5:], ["Bengaluru"] * 2 + ["Hyderabad"] * 3, strict=True))
# Customer, time, value, fee, status
ORDERS_PLACED = [
    (1, "2026-09-28 00:00:00", 100, 0, "DELIVERED"),
    (1, "2026-10-26 03:59:59", 140, 0, "DELIVERED"),
    (2, "2026-10-04 01:00:00", 100, 0, "DELIVERED"),
    (3, "2026-09-27 23:59:59", 900, 15, "DELIVERED"),
    (4, "2026-10-05 00:00:00", 100, 0, "DELIVERED"),
    (5, "2026-10-06 04:00:00", 800, 15, "DELIVERED"),
    (5, "2026-10-07 02:00:00", 700, 0, "CANCELLED"),
    (6, "2026-09-29 02:00:00", 100, 25, "DELIVERED"),
    (7, "2026-11-02 00:00:00", 140, 25, "DELIVERED"),
    (8, "2026-10-01 03:00:00", 60, 25, "DELIVERED"),
    (9, "2026-11-22 03:59:59", 100, 25, "DELIVERED"),
]


def write_folder(folder, placed=ORDERS_PLACED, city=CITY, stores=STORES):
    lines = [EXAMPLE_ORDERS_CSV.splitlines()[0]]
    for number, (who, time, value, fee, status) in enumerate(placed, start=1):
        customer = f"C{who:06d}"
        store = f"S{city[customer][:3].upper()}00"
        row = f"{customer},{store},R{store[1:4]}001,{city[customer]}"
        minutes = "9.0" if status == "DELIVERED" else ""
        lines.append(
            f"O{number:07d},{row},{time},app,{status},{value}.00,0.0,{fee}.0,,15,{minutes},False"
        )
    row = "C000006,SBEN00,RBEN001,Bengaluru,2026-09-29 08:00:00,app,REFUNDED"
    lines.append(f"O0000008-R,{row},-40.00,0.0,0.0,,15,,False")
    raw_dir = write_raw(folder / "raw", _read("\n".join(lines) + "\n"), _read(stores))
    write_costs(raw_dir, COSTS, [10] * 24)
    write_answer_files(raw_dir, CUSTOMERS, free=set(CUSTOMERS[:5]))
    write_customers(raw_dir, {customer: (city[customer], 90) for customer in CUSTOMERS})
    return clean_folder(raw_dir, folder / "data")


def in_python(raw_dir, data_dir):
    inputs = load_inputs(raw_dir, data_dir, LAUNCH_NIGHTS)
    return calculate_fee_decision(fee_users(inputs, read_customers(raw_dir)), inputs.economics)


@pytest.fixture(scope="module")
def folders(tmp_path_factory):
    return write_folder(tmp_path_factory.mktemp("fees"))


@pytest.fixture(scope="module")
def python(folders):
    return in_python(*folders)


@pytest.fixture(scope="module")
def sql(folders):
    return sql_tables(folders[0], LAUNCH_NIGHTS)


@pytest.fixture(params=["python", "sql"])
def tables(request):
    """Every hand-worked result is tested on each calculation separately."""
    return request.getfixturevalue(request.param)


def pick(table, **where):
    for column, value in where.items():
        table = table[table[column] == value]
    assert len(table) == 1, where
    return table.iloc[0]


# --- Cities ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("scenario", "city", "result"),
    [
        ("today's mix", "Bengaluru", 40 + 80 - 56),
        ("today's mix", "Hyderabad", 10 + 60 - 56),
        ("everyone pays ₹25", "Bengaluru", 80 / 2 * 5 - 56),
        ("everyone pays ₹25", "Hyderabad", 60 / 3 * 5 - 56),
        ("everyone free", "Bengaluru", 40 / 3 * 5 - 56),
        ("everyone free", "Hyderabad", 10 / 2 * 5 - 56),
    ],
)
def test_city_results_by_hand(tables, scenario, city, result):
    row = pick(tables["city_results"], view="official", scenario=scenario, city=city)
    assert row["result"] == pytest.approx(result)
    assert (row["city_users"], row["night_store_cost"]) == (5, 56)


def test_refund_views_by_hand(tables):
    """The control order in Bengaluru with a refund of 40 earns 25, or minus 5."""
    where = {"scenario": "everyone pays ₹25", "city": "Bengaluru"}
    found = tables["city_results"]
    after_22 = pick(found, view="after 22% of refunds", **where)["result"]
    assert after_22 == pytest.approx(70 / 2 * 5 - 56)
    assert pick(found, view="after all refunds", **where)["result"] == pytest.approx(
        40 / 2 * 5 - 56
    )
    today = pick(found, view="after all refunds", scenario="today's mix", city="Bengaluru")
    assert today["result"] == pytest.approx(64 - 40)


def test_city_ranges_by_hand(python):
    row = pick(python["city_results"], view="official", scenario="everyone free", city="Bengaluru")
    error = np.std([30, 10, 0], ddof=1) / np.sqrt(3)
    for level, low, high in ((0.05, "low", "high"), (0.05 / 8, "widened_low", "widened_high")):
        half = stats.t.ppf(1 - level / 2, 2) * error
        assert row[low] == pytest.approx((40 / 3 - half) * 5 - 56)
        assert row[high] == pytest.approx((40 / 3 + half) * 5 - 56)
    assert CITY_STATEMENTS == 8
    assert row["conclusion"] == CANNOT_TELL


def test_the_widened_range_decides_the_word():
    """Here the ordinary range is above zero and the widened one is not."""
    earned = pd.DataFrame({"night_orders": 1, "earned": [0.0, 1.0] * 50})
    low, high = stats.t.interval(0.95, 99, 0.5, np.std(earned["earned"], ddof=1) / 10)
    cost = 1_000 * (low - 0.001)
    row = _projected(earned, "earned", 1_000, cost)
    assert row["low"] == pytest.approx(1) and row["widened_low"] < 0
    assert row["conclusion"] == CANNOT_TELL
    assert _projected(earned, "earned", 1_000, 100.0)["conclusion"] == "earns money"


def test_todays_mix_is_observed_and_has_no_projection_range(python):
    found = python["city_results"]
    today = found[found["scenario"] == "today's mix"]
    assert today[["low", "high", "widened_low", "widened_high", "assumptions"]].isna().all().all()
    assert set(today["basis"]) == {"observed"} and set(today["conclusion"]) == {"observed"}


def test_every_projection_carries_its_assumptions(python):
    found = python["city_results"]
    projected = found[found["basis"] == "projection"]
    assert len(projected) == 2 * 2 * 3
    assert set(projected["assumptions"]) == {f"{ASSUMPTIONS} {CITY_ASSUMPTION}"}
    assert set(python["network"]["assumptions"]) == {ASSUMPTIONS}


def test_the_wording_says_what_the_city_ranges_leave_out():
    assert "not a forecast" in CITY_ASSUMPTION and "wrong assumption" in CITY_ASSUMPTION
    assert "eight official results" in CITY_NOTE and "not among the eight" in CITY_NOTE


@pytest.mark.parametrize(
    ("ends", "word"),
    [
        ((1.0, 2.0), "earns money"),
        ((-2.0, -1.0), "loses money"),
        ((-1.0, 1.0), CANNOT_TELL),
        ((0.0, 1.0), CANNOT_TELL),
        ((-1.0, 0.0), CANNOT_TELL),
        ((np.nan, np.nan), CANNOT_TELL),
    ],
)
def test_money_word(ends, word):
    assert money_word(*ends) == word


# --- Reconciliation -----------------------------------------------------------------------


def test_city_mix_by_hand(tables):
    """Free has 3 of 5 users in Bengaluru. With that mix, 6 of all 10 users would live there,
    not 5. So the network figure counts one user too many there, and one too few in Hyderabad."""
    free = pick(tables["city_mix"], scenario="everyone free", city="Bengaluru")
    assert free["users_at_group_mix"] == pytest.approx(6)
    assert free["users_more"] == pytest.approx(-1)
    assert free["city_mix_term"] == pytest.approx(-40 / 3)
    paid = pick(tables["city_mix"], scenario="everyone pays ₹25", city="Hyderabad")
    assert paid["users_more"] == pytest.approx(-1)
    assert paid["city_mix_term"] == pytest.approx(-20)


@pytest.mark.parametrize(
    ("scenario", "cities", "network", "gap"),
    [
        ("everyone pays ₹25", 144 + 44, 28 * 10 - 112, 20),
        ("everyone free", 200 / 3 - 56 - 31, 10 * 10 - 112, -25 / 3),
    ],
)
def test_reconciliation_by_hand(tables, scenario, cities, network, gap):
    row = pick(tables["network"], scenario=scenario)
    assert row["sum_of_cities"] == pytest.approx(cities)
    assert row["network_projection"] == pytest.approx(network)
    assert row["difference"] == pytest.approx(gap)
    assert row["city_mix_term"] == pytest.approx(gap)
    assert row["unexplained"] == pytest.approx(0, abs=1e-9)


# --- The fee and the margin of an order ------------------------------------------------------


def test_every_order_paid_the_assigned_fee(tables):
    found = tables["fees"].set_index("experiment_group")
    assert found.loc["free_delivery"].tolist() == [0, 4, 4]
    assert found.loc["control"].tolist() == [25, 4, 4]


def test_margin_per_order_by_hand(tables):
    """Errors of one user are added up before they are squared: 5, -2.5 and -2.5 in free,
    0, 10, -10 and 0 in control."""
    row = tables["order_margin"].iloc[0]
    assert (row["free_value"], row["control_value"]) == pytest.approx((12.5, 35))
    assert row["difference"] == pytest.approx(-22.5)
    spread = (37.5 / 16 + 200 / 16) * 7 / 6 * 7 / 6
    assert row["standard_error"] == pytest.approx(np.sqrt(spread))
    assert row["degrees_of_freedom"] == 6


def test_margin_per_order_is_labelled(python):
    """People chose to order, so this is not an effect of the fee."""
    row = python["order_margin"].iloc[0]
    assert row["status"] == ORDER_STATUS and "not an effect" in ORDER_STATUS
    assert row["reading"] == _reading(row["low"], row["high"]) == "range below zero"


def test_store_cost_is_never_split_between_the_groups(python):
    for name in ("order_margin", "over_time"):
        assert not [column for column in python[name] if "store" in column]


# --- Over time ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("measure", "period", "free", "control"),
    [
        (ORDERED, "week 9", 2 / 5, 2 / 5),
        (ORDERED, "week 10", 1 / 5, 0),
        (ORDERED, "week 13", 1 / 5, 0),
        (ORDERED, "week 16", 0, 1 / 5),
        # User 1 ordered in both halves: once in each, and once overall.
        (ORDERED, EARLY_HALF, 3 / 5, 2 / 5),
        (ORDERED, LATE_HALF, 1 / 5, 2 / 5),
        (ORDERED, EVERY_WEEK, 3 / 5, 4 / 5),
        (ORDERED, CHANGE, -2 / 5, 0),
        (HAD_ORDERED, "week 9", 2 / 5, 2 / 5),
        (HAD_ORDERED, "week 10", 3 / 5, 2 / 5),
        # User 1's second order does not count again.
        (HAD_ORDERED, "week 13", 3 / 5, 2 / 5),
        (HAD_ORDERED, "week 14", 3 / 5, 3 / 5),
        (HAD_ORDERED, "week 16", 3 / 5, 4 / 5),
        (ORDERS, EVERY_WEEK, 4 / 5, 4 / 5),
        (ORDERS, CHANGE, -2 / 5, 0),
        (CONTRIBUTION, "week 9", 20 / 5, 60 / 5),
        (CONTRIBUTION, EARLY_HALF, 30 / 5, 60 / 5),
        (CONTRIBUTION, LATE_HALF, 20 / 5, 80 / 5),
        (CONTRIBUTION, EVERY_WEEK, 50 / 5, 140 / 5),
        (CONTRIBUTION, CHANGE, -10 / 5, 20 / 5),
    ],
)
def test_over_time_by_hand(tables, measure, period, free, control):
    row = pick(tables["over_time"], measure=measure, period=period)
    assert row["free_value"] == pytest.approx(free)
    assert row["control_value"] == pytest.approx(control)
    assert row["difference"] == pytest.approx(free - control)


def test_weekly_and_cumulative_conversion_are_kept_apart(tables):
    found = tables["over_time"]
    assert len(found[found["measure"] == ORDERED]) == 8 + 4
    cumulative = found[found["measure"] == HAD_ORDERED]
    assert cumulative["period"].tolist() == [f"week {week}" for week in range(9, 17)]
    assert cumulative["free_value"].is_monotonic_increasing
    assert cumulative["control_value"].is_monotonic_increasing


def test_range_of_a_change_follows_each_user(python):
    """Early and late amounts of one user belong together, so the change is taken per user."""
    row = pick(python["over_time"], measure=CONTRIBUTION, period=CHANGE)
    free, control = [20 - 10, -10, 0, -10, 0], [-35, 45, -25, 35, 0]
    expected = stats.ttest_ind(free, control, equal_var=False).confidence_interval()
    assert (row["low"], row["high"]) == pytest.approx(tuple(expected))
    own = stats.ttest_1samp(control, 0).confidence_interval()
    assert (row["control_low"], row["control_high"]) == pytest.approx(tuple(own))
    assert row["reading"] == CANNOT_TELL


def test_everything_over_time_is_labelled_post_hoc(python):
    assert "post hoc" in POST_HOC and "not tests" in POST_HOC
    assert set(python["over_time"]["status"]) == {"descriptive, post hoc"}


@pytest.mark.parametrize(
    ("ends", "words"),
    [
        ((0.1, 0.2), "range above zero"),
        ((-0.2, -0.1), "range below zero"),
        ((-0.1, 0.1), CANNOT_TELL),
        ((0.0, 0.1), CANNOT_TELL),
        ((np.nan, np.nan), CANNOT_TELL),
    ],
)
def test_reading_says_where_the_range_lies(ends, words):
    assert _reading(*ends) == words


# --- Python against SQL ------------------------------------------------------------------------


def failed(checks):
    return [f"{check.check}: {check.actual}" for check in checks if not check.passed]


def test_python_and_sql_agree_on_the_example(python, sql):
    assert failed(compare_with_sql(python, sql)) == []


NUMBERS = [
    ("city_results", "result"),
    ("city_results", "night_orders"),
    ("city_mix", "city_mix_term"),
    ("network", "network_projection"),
    ("fees", "at_assigned_fee"),
    ("order_margin", "standard_error"),
    ("over_time", "free_total"),
    ("over_time", "difference"),
]


@pytest.mark.parametrize(("name", "column"), NUMBERS)
def test_a_change_to_one_cell_is_noticed(python, sql, name, column):
    changed = python[name].copy()
    changed[column] = changed[column].astype(float)
    changed.loc[changed.index[-1], column] += 0.00001
    assert len(failed(compare_with_sql({**python, name: changed}, sql))) == 1


def test_a_missing_row_column_or_table_is_noticed(python, sql):
    for changed in (
        python["over_time"].iloc[1:],
        python["over_time"].drop(columns="difference"),
        python["over_time"].assign(extra=1),
        pd.concat([python["over_time"], python["over_time"].iloc[:1]]),
    ):
        assert failed(compare_with_sql({**python, "over_time": changed}, sql))
    assert failed(compare_with_sql({k: v for k, v in python.items() if k != "fees"}, sql))
    assert failed(compare_with_sql(python, {k: v for k, v in sql.items() if k != "fees"}))


def test_sql_ends_are_only_skipped_for_small_groups(python, sql):
    """With five users SQL has no ends. With enough users, an empty end is a difference."""
    assert sql["over_time"]["low"].isna().all()
    assert FEWEST_FOR_SQL > 5
    large = {"free_users": 5_000, "control_users": 5_000}
    checks = compare_with_sql(
        {**python, "over_time": python["over_time"].assign(**large)},
        {**sql, "over_time": sql["over_time"].assign(**large)},
    )
    assert "low" in failed(checks)[0]


def test_skipped_rows_are_counted(python, sql):
    """A small group's word is not compared either, and the check says so."""
    cities = python["city_results"]
    other = cities.assign(conclusion=cities["conclusion"].where(cities["basis"] == "observed", "?"))
    check = compare_with_sql({**python, "city_results": other}, sql)[0]
    assert check.passed
    assert check.actual == "same, but for 18 of 18 rows without the ends of ranges"
    large = {"group_users": 5_000}
    checks = compare_with_sql(
        {**python, "city_results": other.assign(**large)},
        {**sql, "city_results": sql["city_results"].assign(**large)},
    )
    assert "conclusion" in failed(checks)[0]


def test_coverage_needs_large_groups_and_eight_statements(python):
    """The example has groups of two or three, and two cities."""
    assert [check.actual for check in check_coverage(python)] == ["2", "4"]
    assert len(failed(check_coverage(python))) == 2
    cities, over_time = python["city_results"], python["over_time"]
    four = pd.concat([cities, cities.assign(city=cities["city"] + " 2")])
    enough = {
        "city_results": four.assign(group_users=FEWEST_FOR_SQL),
        "over_time": over_time.assign(free_users=FEWEST_FOR_SQL, control_users=FEWEST_FOR_SQL),
        # One less than the number of users who ordered.
        "order_margin": python["order_margin"].assign(degrees_of_freedom=FEWEST_FOR_SQL - 1),
    }
    assert failed(check_coverage(enough)) == []
    one_less = enough["over_time"].assign(control_users=FEWEST_FOR_SQL - 1)
    assert len(failed(check_coverage({**enough, "over_time": one_less}))) == 1
    for too_few in (FEWEST_FOR_SQL - 2, np.nan):
        margin = python["order_margin"].assign(degrees_of_freedom=too_few)
        assert len(failed(check_coverage({**enough, "order_margin": margin}))) == 1


def test_sql_finds_the_supplied_files_by_itself(tmp_path, monkeypatch, sql):
    """In the project folder, no variable has to be set first."""
    write_folder(tmp_path / "data")
    monkeypatch.chdir(tmp_path)
    with duckdb.connect() as con:
        for file in ("tables.sql", "checks/fee_decision.sql"):
            con.execute((SQL_DIR / file).read_text(encoding="utf-8"))
        found = con.execute("SELECT * FROM sql_network").df()
    keys = ["scenario"]
    pd.testing.assert_frame_equal(
        found.sort_values(keys, ignore_index=True),
        sql["network"].sort_values(keys, ignore_index=True),
    )


# --- Inputs that must stop, and unusual inputs ------------------------------------------------


def test_another_fee_stops(tmp_path):
    placed = [*ORDERS_PLACED[:-1], (9, "2026-11-22 03:59:59", 100, 0, "DELIVERED")]
    with pytest.raises(ModelError, match=r"1 night order.*another fee"):
        in_python(*write_folder(tmp_path, placed))


def test_sql_also_sees_another_fee(tmp_path):
    placed = [(1, "2026-09-28 00:00:00", 100, 25, "DELIVERED"), *ORDERS_PLACED[1:]]
    raw_dir, data_dir = write_folder(tmp_path, placed)
    fees = sql_tables(raw_dir, LAUNCH_NIGHTS)["fees"].set_index("experiment_group")
    assert fees.loc["free_delivery"].tolist() == [0, 4, 3]
    with pytest.raises(ModelError, match="another fee"):
        in_python(raw_dir, data_dir)


def test_order_outside_the_home_city_stops(folders):
    inputs = load_inputs(*folders, LAUNCH_NIGHTS)
    users = fee_users(inputs, read_customers(folders[0]))
    moved = users.assign(city=users["city"].where(users["customer_id"] != "C000001", "Hyderabad"))
    with pytest.raises(ModelError, match=r"2 night order.*home city") as stopped:
        calculate_fee_decision(moved, inputs.economics)
    assert "C000001" not in str(stopped.value)


def test_night_order_of_an_unknown_user_stops(folders):
    """Such an order would otherwise vanish when the orders are joined to the users."""
    inputs = load_inputs(*folders, LAUNCH_NIGHTS)
    users = fee_users(inputs, read_customers(folders[0]))
    with pytest.raises(ModelError, match=r"2 night order.*outside the experiment"):
        calculate_fee_decision(users[users["customer_id"] != "C000001"], inputs.economics)


def test_city_with_fewer_than_two_users_in_a_group_stops(folders):
    inputs = load_inputs(*folders, LAUNCH_NIGHTS)
    users = fee_users(inputs, read_customers(folders[0]))
    for left_out in ({"C000007"}, {"C000006", "C000007"}):
        fewer = users[~users["customer_id"].isin(left_out)]
        with pytest.raises(ModelError, match="Bengaluru has fewer than two users"):
            calculate_fee_decision(fewer, inputs.economics)


def test_night_store_in_a_city_without_users_stops(tmp_path):
    stores = STORES + "SMUM00,Mumbai,True\n"
    with pytest.raises(ModelError, match="Mumbai has fewer than two users"):
        in_python(*write_folder(tmp_path, stores=stores))


def test_city_without_night_orders_still_pays_for_its_store(tmp_path):
    in_hyderabad = {4, 8, 9}
    at_noon = [(3, f"2026-10-{day} 12:00:00", 50, 15, "DELIVERED") for day in range(10, 21)]
    placed = [
        noon if row[0] in in_hyderabad else row
        for row, noon in zip(ORDERS_PLACED, at_noon, strict=True)
    ]
    raw_dir, data_dir = write_folder(tmp_path, placed)
    python, sql = in_python(raw_dir, data_dir), sql_tables(raw_dir, LAUNCH_NIGHTS)
    for scenario in ("today's mix", "everyone pays ₹25", "everyone free"):
        row = pick(python["city_results"], view="official", scenario=scenario, city="Hyderabad")
        assert row["result"] == -56
    assert row["conclusion"] == CANNOT_TELL  # nobody differs, so there is no range
    assert failed(compare_with_sql(python, sql)) == []


@pytest.mark.parametrize(("hour", "night_orders"), [("07", 0), ("02", 1)])
def test_control_with_almost_no_night_orders(tmp_path, hour, night_orders):
    """No range is possible for an order then, in Python or in SQL. The cities still work."""
    only_one = (6, f"2026-09-29 {hour}:00:00", 100, 25, "DELIVERED")
    raw_dir, data_dir = write_folder(tmp_path, [*ORDERS_PLACED[:7], only_one])
    python, sql = in_python(raw_dir, data_dir), sql_tables(raw_dir, LAUNCH_NIGHTS)
    assert failed(compare_with_sql(python, sql)) == []
    for tables in (python, sql):
        row = tables["order_margin"].iloc[0]
        assert row["control_orders"] == night_orders
        assert row[["standard_error", "degrees_of_freedom", "low", "high"]].isna().all()
        assert pd.isna(row["control_value"]) == (night_orders == 0)
        paid = pick(tables["network"], scenario="everyone pays ₹25")
        assert paid["network_projection"] == pytest.approx(35 * night_orders * 2 - 112)
    assert python["order_margin"]["reading"].tolist() == [CANNOT_TELL]


def test_order_of_users_does_not_matter(folders, python):
    inputs = load_inputs(*folders, LAUNCH_NIGHTS)
    users = fee_users(inputs, read_customers(folders[0])).sample(frac=1, random_state=3)
    again = calculate_fee_decision(users, inputs.economics)
    for name, table in python.items():
        pd.testing.assert_frame_equal(table, again[name])
