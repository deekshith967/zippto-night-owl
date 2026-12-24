"""Checks E3 to E5 of the M4 plan: a correct result passes, and any single change is noticed."""

import duckdb
import numpy as np
import pandas as pd
import pytest

from nightowl import answer_checks
from nightowl.answer_checks import open_database
from nightowl.answers import experiment_lift, load_inputs
from nightowl.config import LAUNCH_NIGHTS
from nightowl.economics_checks import ID_PATTERN
from nightowl.experiment import WEEK_COLUMNS, build_users, calculate_experiment, read_customers
from nightowl.experiment_checks import (
    PYTHON_ONLY,
    check_totals,
    compare_tables,
    compare_users,
    sql_results,
)
from nightowl.unit_economics import night_orders
from tests.conftest import (
    EXAMPLE_C_NIGHTS,
    EXAMPLE_ORDERS_CSV,
    EXAMPLE_STORES_CSV,
    TWO_WEEKS,
    _read,
    clean_folder,
    write_answer_files,
    write_costs,
    write_customers,
    write_raw,
)


def run_both(raw_dir, data_dir, nights) -> dict:
    """The same results from Python and from SQL, and what M2 and M3 say about the totals."""
    inputs = load_inputs(raw_dir, data_dir, nights)
    users = build_users(inputs, read_customers(raw_dir))
    saved = inputs.economics.tables
    cost = saved["night_total"]["store_cost"].iloc[0]
    night = night_orders(inputs.economics.orders)
    return {
        "users": users,
        "tables": calculate_experiment(users, night, cost, draws=50),
        "sql": sql_results(raw_dir, data_dir, nights),
        "saved": saved,
        "q12": experiment_lift(inputs),
    }


@pytest.fixture(scope="module")
def example_c(experiment_c_dirs):
    return run_both(*experiment_c_dirs, EXAMPLE_C_NIGHTS)


@pytest.fixture(scope="module")
def example_d(example_d_dirs):
    return run_both(*example_d_dirs, LAUNCH_NIGHTS)


@pytest.fixture(scope="module")
def trial_results(trial_source):
    return run_both(trial_source / "raw", trial_source / "data", TWO_WEEKS)


def failed(checks) -> list[str]:
    return [f"{check.check}: {check.actual}" for check in checks if not check.passed]


def every_check(found) -> list:
    return [
        *check_totals(found["users"], found["tables"], found["saved"], found["q12"]),
        *compare_users(found["users"], found["sql"]["users"]),
        *compare_tables(found["tables"], found["sql"]),
    ]


@pytest.mark.parametrize("name", ["example_c", "example_d", "trial_results", "edge_case"])
def test_python_and_sql_agree(name, request):
    checks = every_check(request.getfixturevalue(name))
    assert failed(checks) == []
    assert {check.check.split()[0] for check in checks} == {"E3", "E4", "E5"}


# --- SQL by hand (Part 10 of the plan) ------------------------------------------------------


@pytest.mark.parametrize(
    ("metric", "column", "expected"),
    [
        ("night_orders_per_user", "difference", 0.25),
        ("night_orders_per_user", "standard_error", 0.6292),
        ("night_orders_per_user", "lift_pct", 33.3333),
        ("night_order_incidence", "difference", -0.0833),
        ("night_contribution_per_user", "difference", -29.6667),
        ("night_contribution_after_22pct_refunds_per_user", "difference", -2.1667),
        ("night_contribution_after_100pct_refunds_per_user", "difference", 80.3333),
        ("night_contribution_after_100pct_refunds_per_user", "lift_pct", np.nan),
        ("all_contribution_per_user", "difference", -100.6667),
        ("night_gmv_per_order", "difference", -193.3333),
        ("night_orders_per_night_customer", "difference", 0.5),
    ],
)
def test_sql_effects_by_hand(example_c, metric, column, expected):
    found = example_c["sql"]["effects"].set_index("metric").loc[metric, column]
    assert found == pytest.approx(expected, abs=0.00005, nan_ok=True)


def test_sql_economics_and_projection_by_hand(example_c):
    economics = example_c["sql"]["economics"].iloc[0]
    names = ["from_extra_orders", "from_each_order", "total_effect", "break_even_lift_pct"]
    assert economics[names].tolist() == pytest.approx([18.33, -48, -29.67, 189.47], abs=0.005)
    projection = example_c["sql"]["projection"].set_index("experiment_group")["network_result"]
    assert projection.to_dict() == pytest.approx(
        {"free_delivery": -722.67, "control": -515}, abs=0.005
    )


def test_sql_weeks_and_fade_by_hand(example_d):
    weekly = example_d["sql"]["weekly"].set_index("week")
    assert weekly["free_orders"].tolist() == [1, 1, 0, 1, 1, 0, 0, 0]
    assert weekly["control_orders"].tolist() == [0, 0, 1, 0, 0, 1, 0, 1]
    novelty = example_d["sql"]["novelty"].iloc[0]
    names = ["difference", "standard_error", "lift_change"]
    assert novelty[names].tolist() == pytest.approx([0.8667, 0.6960, 416.6667], abs=0.00005)
    placed = example_d["sql"]["effects"].set_index("metric").loc["night_orders_placed_per_user"]
    assert (placed["free_value"], placed["control_value"]) == pytest.approx((1.3333, 0.8), abs=5e-5)


# --- Nothing is counted twice, and nothing is infinite ----------------------------------------


@pytest.fixture(scope="module")
def edge_case(tmp_path_factory):
    return run_edge_case(tmp_path_factory.mktemp("edge"))


def run_edge_case(folder, *more_rows) -> dict:
    """Customer 1 has two refunds, two cancelled night orders and a day order. Customers 2 and
    3 have none. No one in the control group (4 to 6) ordered at night."""
    rows = [
        ("O0000001", "C000001", "2026-09-28 00:10:00", "DELIVERED", "500.00", "9.0"),
        ("O0000001-R", "C000001", "2026-09-28 06:10:00", "REFUNDED", "-100.00", ""),
        ("O0000002", "C000001", "2026-09-28 01:10:00", "DELIVERED", "300.00", "9.0"),
        ("O0000002-R", "C000001", "2026-09-28 07:10:00", "REFUNDED", "-50.00", ""),
        ("O0000003", "C000001", "2026-09-28 02:10:00", "CANCELLED", "200.00", ""),
        ("O0000004", "C000001", "2026-09-28 02:20:00", "CANCELLED", "200.00", ""),
        ("O0000005", "C000001", "2026-09-28 12:00:00", "DELIVERED", "400.00", "9.0"),
        ("O0000006", "C000004", "2026-09-28 13:00:00", "DELIVERED", "250.00", "9.0"),
        *more_rows,
    ]
    lines = [EXAMPLE_ORDERS_CSV.splitlines()[0]]
    lines += [
        f"{order},{customer},SBEN00,RBEN001,Bengaluru,{time},app,{status},{gmv},0.0,0.0,,15,"
        f"{minutes},False"
        for order, customer, time, status, gmv, minutes in rows
    ]
    orders = _read("\n".join(lines) + "\n")
    raw_dir = write_costs(write_raw(folder / "raw", orders, _read(EXAMPLE_STORES_CSV)))
    customers = [f"C{number:06d}" for number in range(1, 7)]
    write_answer_files(raw_dir, customers, free=set(customers[:3]))
    write_customers(raw_dir, {name: ("Mumbai", 60 + n) for n, name in enumerate(customers)})
    return run_both(*clean_folder(raw_dir, folder / "data"), pd.date_range("2026-09-28", periods=2))


def test_several_refunds_and_cancelled_orders_count_once(edge_case):
    for users in (edge_case["users"], edge_case["sql"]["users"]):
        first = users.set_index("customer_id").loc["C000001"]
        assert (first["night_orders"], first["night_gmv"], first["night_refunds"]) == (2, 800, 150)
        assert (first["cancelled_night_orders"], first["night_orders_placed"]) == (2, 4)
        assert first["day_orders"] == 1


def test_an_order_cancelled_after_the_16_weeks_stops_the_run(tmp_path):
    """M2 has no end date for cancelled orders, and SQL has one. The real data has no such
    order. If one ever appears, the two disagree and nothing is written."""
    late = ("O0000009", "C000002", "2026-11-23 01:00:00", "CANCELLED", "200.00", "")
    found = run_edge_case(tmp_path, late)
    assert failed(compare_users(found["users"], found["sql"]["users"])) == [
        "E4 values that differ between Python and SQL: "
        "1 in cancelled_night_orders, 1 in night_orders_placed"
    ]


def test_group_without_orders_is_empty_in_sql_too(edge_case):
    effects = edge_case["sql"]["effects"].set_index("metric")
    aov = effects.loc["night_gmv_per_order"]
    assert aov["free_value"] == 400
    assert aov[["control_value", "difference", "lift_pct"]].isna().all()
    for table in edge_case["sql"].values():
        assert not np.isinf(table.select_dtypes("number").to_numpy(float)).any()


# --- Every change is noticed --------------------------------------------------------------------


def nudge(table: pd.DataFrame, column: str, amount: float, row: int = 0) -> pd.DataFrame:
    """Change one value of a column. Text, dates and empty values change too."""
    values = table[column].astype("object").tolist()
    if isinstance(values[row], str):
        values[row] += "x"
    else:
        values[row] = 1.0 if pd.isna(values[row]) else values[row] + amount
    return table.assign(**{column: values}).infer_objects()


def test_any_changed_column_of_the_user_table_is_noticed(trial_results):
    users, sql = trial_results["users"], trial_results["sql"]["users"]
    for column in users.columns.drop("customer_id"):
        amount = 1 if pd.api.types.is_integer_dtype(users[column]) else 0.02
        checks = compare_users(nudge(users, column, amount), sql)
        assert failed(checks) == [f"E4 values that differ between Python and SQL: 1 in {column}"]


def test_user_rows_that_are_missing_extra_or_repeated_are_noticed(trial_results):
    users, sql = trial_results["users"], trial_results["sql"]["users"]
    for changed in (
        users[1:],
        pd.concat([users, users[:1]]),
        users.assign(customer_id=users["customer_id"].replace("C000003", "C000099")),
    ):
        messages = failed(compare_users(changed, sql))
        assert messages
        assert not ID_PATTERN.search(" ".join(messages))


def test_user_table_with_other_columns_is_noticed(trial_results):
    users, sql = trial_results["users"], trial_results["sql"]["users"]
    assert failed(compare_users(users.drop(columns="city"), sql))
    assert failed(compare_users(users, sql.drop(columns="pre_gmv")))


def test_money_may_differ_by_one_paisa_but_a_group_figure_may_not(trial_results):
    users, sql = trial_results["users"], trial_results["sql"]
    assert not failed(compare_users(nudge(users, "night_gmv", 0.009), sql["users"]))
    tables = trial_results["tables"]
    for amount, noticed in ((5e-7, False), (2e-6, True)):
        changed = {**tables, "effects": nudge(tables["effects"], "standard_error", amount)}
        assert bool(failed(compare_tables(changed, sql))) is noticed


AOV_ERROR = ("standard_error", "degrees_of_freedom")


def test_any_changed_group_figure_is_noticed(trial_results):
    tables, sql = trial_results["tables"], trial_results["sql"]
    for name, table in tables.items():
        assert set(PYTHON_ONLY[name]) < set(table)
        rows = len(sql[name])  # the last rows of `balance` are the joint tests, not in SQL
        for column in table.columns.difference(PYTHON_ONLY[name]):
            for row in range(rows):
                if name == "effects" and row == 3 and column in AOV_ERROR:
                    continue  # from the clustered regression, so not in SQL either
                changed = {**tables, name: nudge(table, column, 1, row)}
                assert len(failed(compare_tables(changed, sql))) == 1, (name, column, row)


def test_every_output_column_is_compared_or_listed_as_python_only(trial_results):
    """A new column cannot slip through: it must be in SQL or on the list."""
    tables, sql = trial_results["tables"], trial_results["sql"]
    assert set(tables) == set(PYTHON_ONLY)
    changed = {**tables, "weekly": tables["weekly"].assign(new=1)}
    assert failed(compare_tables(changed, sql))
    for name, table in tables.items():
        assert set(table) == set(sql[name]) | set(PYTHON_ONLY[name])
        assert not set(sql[name]) & set(PYTHON_ONLY[name])


def test_missing_table_or_row_is_noticed(trial_results):
    tables, sql = trial_results["tables"], trial_results["sql"]
    for name, rows in (("weekly", "7 and 8 rows"), ("groups", "1 and 2 rows")):
        shorter = {**tables, name: tables[name][1:]}
        assert failed(compare_tables(shorter, sql)) == [f"E5 {name}: Python and SQL agree: {rows}"]
    assert failed(compare_tables({k: t for k, t in tables.items() if k != "weekly"}, sql))
    extra = {**tables, "by_city": tables["weekly"]}
    assert failed(compare_tables(extra, sql)) == [
        "E5 by_city: Python and SQL agree: the table is missing"
    ]


@pytest.mark.parametrize(
    "column",
    [
        "night_orders",
        "night_gmv",
        "night_contribution",
        "night_refunds",
        "day_orders",
        "day_contribution",
        "cancelled_night_orders",
        *WEEK_COLUMNS,
    ],
)
def test_changed_total_is_noticed(trial_results, column):
    found = trial_results
    users = nudge(found["users"], column, 1)
    messages = failed(check_totals(users, found["tables"], found["saved"], found["q12"]))
    assert len(messages) == 1
    assert column in messages[0]


def test_total_check_notices_a_missing_user_a_blank_and_question_12(trial_results):
    found = trial_results
    others = (found["tables"], found["saved"], found["q12"])
    users = found["users"]
    assert failed(check_totals(users[1:], *others))[0] == "E3 number of users: 59"
    assert failed(check_totals(pd.concat([users, users[:1]]), *others))
    blank = users.assign(city=users["city"].where(users.index > 0))
    assert failed(check_totals(blank, *others)) == ["E3 blank values in the user table: 1"]
    for column in found["q12"]:
        changed = nudge(found["q12"], column, 1)
        assert failed(check_totals(users, found["tables"], found["saved"], changed)), column


# --- The shared SQL connection --------------------------------------------------------------------


def test_connection_writes_no_temporary_files_and_closes(experiment_c_dirs):
    with open_database(*experiment_c_dirs, EXAMPLE_C_NIGHTS) as con:
        row = con.execute("SELECT current_setting('temp_directory')").fetchone()
        assert row == ("",)
        assert con.execute("SELECT count(*) FROM clean_orders").fetchone() == (10,)
    with pytest.raises(duckdb.ConnectionException):
        con.execute("SELECT 1")


def test_connection_closes_if_loading_fails(experiment_c_dirs, tmp_path, monkeypatch):
    opened = []
    real = duckdb.connect

    def connect(*arguments, **options):
        opened.append(real(*arguments, **options))
        return opened[-1]

    (tmp_path / "tables.sql").write_text("SELECT * FROM not_there", encoding="utf-8")
    monkeypatch.setattr(answer_checks, "SQL_DIR", tmp_path)
    monkeypatch.setattr(answer_checks.duckdb, "connect", connect)
    with (
        pytest.raises(duckdb.CatalogException),
        open_database(*experiment_c_dirs, EXAMPLE_C_NIGHTS),
    ):
        pass
    with pytest.raises(duckdb.ConnectionException):
        opened[0].execute("SELECT 1")
