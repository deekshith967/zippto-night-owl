"""Acceptance tests on the full raw dataset. Skipped if it is not present."""

import dataclasses
import json
import shutil

import duckdb
import numpy as np
import pandas as pd
import pytest

from nightowl.answer_checks import check_cleaning, compare, run_queries
from nightowl.answers import (
    QUESTIONS,
    answer_table,
    calculate_answers,
    experiment_lift,
    load_inputs,
    read_questions,
)
from nightowl.clean import clean_orders, read_orders, verify_raw_files
from nightowl.config import (
    DATA_DIR,
    LAUNCH_NIGHTS,
    NIGHT_END_HOUR,
    NIGHT_LAUNCH,
    OUTPUT_DIR,
    RAW_DIR,
    RAW_HASHES,
    REAL_DATA_EXPECTED,
    SQL_DIR,
)
from nightowl.economics_checks import check_targets, run_economics_checks
from nightowl.eda import explore
from nightowl.experiment import EARLY, LATE, build_users, calculate_experiment, read_customers
from nightowl.experiment_checks import check_totals, compare_tables, compare_users, sql_results
from nightowl.fee_decision import CANNOT_TELL, _projected, calculate_fee_decision, fee_users
from nightowl.fee_decision_checks import FEWEST_FOR_SQL, check_saved, compare_with_sql, sql_tables
from nightowl.inference import welch
from nightowl.model import read_groups
from nightowl.pipeline import _records
from nightowl.quality import observe, run_checks
from nightowl.targets import (
    ANSWER_TARGETS,
    EXPERIMENT_TARGETS,
    FEE_TARGETS,
    RANGE_TARGETS,
    TABLE_TARGETS,
)
from nightowl.uncertainty import uncertainty_tables
from nightowl.unit_economics import calculate, night_orders
from tests.test_clean import BUSINESS_COLUMNS
from tests.test_experiment import log_ratio_interval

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


# --- The 12 answers -------------------------------------------------------------------


@pytest.fixture(scope="module")
def answers(economics):
    return calculate_answers(load_inputs(RAW_DIR, DATA_DIR, LAUNCH_NIGHTS))


@pytest.fixture(scope="module")
def answer_rows(answers, economics):
    ranges = uncertainty_tables(economics.store_nights)["ranges"]
    return answer_table(answers, read_questions(RAW_DIR), ranges).set_index("question_number")


def test_python_and_sql_agree_and_match_the_design(answers):
    checks, comparisons = compare(answers, run_queries(RAW_DIR, LAUNCH_NIGHTS))
    targets = check_targets(answers, ANSWER_TARGETS, label="A4")
    assert [c for c in [*checks, *targets] if not c.passed] == []
    assert (len(checks), len(comparisons), len(targets)) == (12, 102, 40)


def test_sql_and_python_clean_the_real_orders_alike(economics):
    assert check_cleaning(RAW_DIR, DATA_DIR, LAUNCH_NIGHTS).actual == "0 rows differ"


def test_queries_give_the_same_answers_from_the_raw_files_alone(answers, tmp_path, monkeypatch):
    """An empty folder with the raw files only. No variables are set, so the defaults must hold."""
    (tmp_path / "data" / "raw").mkdir(parents=True)
    for name in RAW_HASHES:
        shutil.copy(RAW_DIR / name, tmp_path / "data" / "raw")
    monkeypatch.chdir(tmp_path)
    with duckdb.connect(config={"temp_directory": ""}) as con:
        con.execute((SQL_DIR / "tables.sql").read_text(encoding="utf-8"))
        by_hand = {
            name: con.execute((SQL_DIR / f"{name}.sql").read_text(encoding="utf-8")).df()
            for name in QUESTIONS
        }
    assert [c for c in compare(answers, by_hand)[0] if not c.passed] == []


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (1, "316,981"),
        (
            2,
            "1. Bengaluru ₹3,21,23,771.74; 2. Mumbai ₹2,91,64,027.49; "
            "3. Gurugram ₹1,70,17,372.66; 4. Hyderabad ₹1,68,15,852.52",
        ),
        (3, "16.89%"),
        (4, "Night ₹475.08; day ₹575.30"),
        (5, "Night 80.31%; day 66.58%"),
        (6, "Night -₹21.52 (after night store cost); day ₹97.17 (before store costs)"),
        (7, "Hyderabad, -₹52.14 per night order"),
        (8, "85.72%"),
        (9, "Night 2.72%; day 1.81%"),
        (10, "3,702"),
        (11, "102,224"),
        (12, "Free delivery 0.7467; control 0.6501; lift +14.85%"),
    ],
)
def test_text_of_each_answer(answer_rows, number, text):
    assert answer_rows.loc[number, "answer"] == text


def test_wording_that_depends_on_the_real_data(answer_rows, economics):
    lines = (RAW_DIR / "questions.md").read_text(encoding="utf-8").splitlines()
    assert all(f"{n}. {text}" in lines for n, text in answer_rows["question"].items())
    assert "not proven to be worse than Gurugram" in answer_rows.loc[7, "note"]
    assert "night ₹48.71; day ₹97.17" in answer_rows.loc[6, "note"]
    # The note to question 5 states both promises, and the definition of question 6 the costs.
    recent = economics.orders[economics.orders["since_launch"]]
    promised = recent.groupby("period")["promised_minutes"].unique().map(list).to_dict()
    assert promised == {"day": [10], "night": [15]}
    night = recent[recent["period"] == "night"]
    group = night["customer_id"].map(read_groups(RAW_DIR).set_index("customer_id").squeeze())
    fees = night.groupby(group)["delivery_fee"].unique().map(list).to_dict()
    assert fees == {"control": [25], "free_delivery": [0]}  # the note to question 12
    costs = economics.costs
    assert (costs.goods_margin, costs.packaging, costs.night_store) == (0.22, 7, 2300)


# --- The experiment -------------------------------------------------------------------
#
# A failing test prints what it compares, so these compare totals and counts, never users.


@pytest.fixture(scope="module")
def experiment_inputs(economics):
    return load_inputs(RAW_DIR, DATA_DIR, LAUNCH_NIGHTS)


@pytest.fixture(scope="module")
def experiment_users(experiment_inputs):
    return build_users(experiment_inputs, read_customers(RAW_DIR))


@pytest.fixture(scope="module")
def experiment_tables(experiment_inputs, experiment_users):
    cost = experiment_inputs.economics.tables["night_total"]["store_cost"].iloc[0]
    night = night_orders(experiment_inputs.economics.orders)
    return calculate_experiment(experiment_users, night, cost)


def test_every_experiment_check_and_reference_value(
    experiment_inputs, experiment_users, experiment_tables
):
    from_sql = sql_results(RAW_DIR, LAUNCH_NIGHTS)
    saved = experiment_inputs.economics.tables
    checks = [
        *check_totals(
            experiment_users, experiment_tables, saved, experiment_lift(experiment_inputs)
        ),
        *compare_users(experiment_users, from_sql["users"]),
        *compare_tables(experiment_tables, from_sql),
        *check_targets(experiment_tables, EXPERIMENT_TARGETS, label="E7"),
    ]
    assert [c for c in checks if not c.passed] == []


NO_JOINT_TEST = {"statistic", "df_terms", "df_residual"}
NO_BOOTSTRAP_BESIDE = {"bootstrap_low", "bootstrap_high", "methods_disagree"}
NOT_TESTED = {"test", "p_value", "adjusted_p", "holm_p"}
ERRORS = {"standard_error", "low", "high"}


def allowed_empty(table: str, row: pd.Series) -> set[str]:
    """The cells that have no meaning for this row. Every other cell must hold a value."""
    if table == "balance":
        name = row["variable"]
        differences = {"difference", "standardised_difference", *ERRORS}
        if name.startswith("joint test"):
            return {"free", "control", *differences}
        if name.startswith("city: "):
            return {"test", "p_value", *ERRORS, *NO_JOINT_TEST}
        return {
            "users": differences | NO_JOINT_TEST,
            "city": {"free", "control"} | differences | NO_JOINT_TEST,
        }.get(name, NO_JOINT_TEST)
    if table != "effects" or row["metric"] == "night_gmv_per_order":
        return set()
    if row["metric"] == "night_orders_per_night_customer":
        adjusted = {name for name in row.index if name.startswith("adjusted")}
        return (
            NO_BOOTSTRAP_BESIDE | NOT_TESTED | adjusted | {"standard_error", "degrees_of_freedom"}
        )
    return (
        NO_BOOTSTRAP_BESIDE
        | {
            "primary": {"holm_p"},
            "secondary": set(),
            "supporting": NOT_TESTED,
        }[row["role"]]
    )


def test_every_experiment_figure_is_present(experiment_tables):
    for name, table in experiment_tables.items():
        for number, row in table.iterrows():
            assert set(row.index[row.isna()]) == allowed_empty(name, row), (name, number)


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        ("night_orders_per_user", 1.66097504932e-10),
        ("night_order_incidence", 0.377279457721),
        ("night_gmv_per_order", 0.708141714169),
    ],
)
def test_headline_p_values_match_a_separate_calculation(experiment_tables, metric, expected):
    """A reviewer's script worked these out from the raw files, without any code of ours."""
    found = experiment_tables["effects"].set_index("metric").loc[metric, "p_value"]
    assert found == pytest.approx(expected, rel=1e-9, abs=0)


def test_the_approved_file_holds_what_the_code_calculates(experiment_tables):
    """The code and the file in outputs/ agree, also on words and methods.

    This does not prove either right, because the same code made both. Whether the file is
    still the approved one is checked by its fingerprint, in tests/test_approved.py.
    """
    saved = json.loads((OUTPUT_DIR / "experiment.json").read_text(encoding="utf-8"))["tables"]
    calculated = _records(experiment_tables)
    assert list(calculated) == list(saved)
    for name, rows in saved.items():
        assert len(calculated[name]) == len(rows)
        for number, (found, row) in enumerate(zip(calculated[name], rows, strict=True)):
            assert list(found) == list(row), (name, number)
            for column, value in row.items():
                # abs=0, because some p-values are far below the tolerance that pytest adds.
                exact = not isinstance(value, float)
                near = value if exact else pytest.approx(value, rel=1e-9, abs=0)
                assert found[column] == near, (name, number, column)


def test_everyone_signed_up_before_the_data_starts():
    """So that every user has the same eight weeks of history."""
    latest = read_customers(RAW_DIR)["signup_date"].max()
    assert latest <= NIGHT_LAUNCH - pd.Timedelta(weeks=8)


def test_bootstrap_lift_agrees_with_a_formula_on_the_real_data(experiment_users, experiment_tables):
    row = experiment_tables["effects"].set_index("metric").loc["night_orders_per_user"]
    low, high = log_ratio_interval(experiment_users, "night_orders")
    assert row["lift_low"] == pytest.approx(low, abs=0.1 * (high - low))
    assert row["lift_high"] == pytest.approx(high, abs=0.1 * (high - low))


def test_shuffled_groups_give_five_percent_false_alarms(experiment_users):
    """The real outcomes with 2,000 made-up assignments, which cannot have had an effect."""
    users = experiment_users
    outcomes = pd.DataFrame(
        {
            "orders": users["night_orders"],
            "incidence": users["any_night_order"],
            "contribution": users["night_contribution"],
            "fade": users[EARLY].sum(axis=1) - users[LATE].sum(axis=1),
        }
    ).to_numpy(float)
    size = int((users["experiment_group"] == "free_delivery").sum())
    rng = np.random.default_rng(20261224)
    alarms = np.zeros(outcomes.shape[1])
    for _ in range(2_000):
        mixed = rng.permutation(outcomes)
        alarms += [welch(*np.split(column, [size])).p_value < 0.05 for column in mixed.T]
    shares = alarms / 2_000
    assert ((shares >= 0.035) & (shares <= 0.065)).all(), shares.tolist()


# --- The fee decision -----------------------------------------------------------------


@pytest.fixture(scope="module")
def night_users(experiment_inputs):
    return fee_users(experiment_inputs, read_customers(RAW_DIR))


@pytest.fixture(scope="module")
def fee_tables(night_users, experiment_inputs):
    return calculate_fee_decision(night_users, experiment_inputs.economics)


@pytest.fixture(scope="module")
def fee_sql():
    return sql_tables(RAW_DIR, LAUNCH_NIGHTS)


def test_every_fee_decision_check(fee_tables, fee_sql, experiment_inputs, experiment_tables):
    checks = [
        *check_saved(fee_tables, experiment_inputs.economics.tables, experiment_tables),
        *compare_with_sql(fee_tables, fee_sql),
        *check_targets(fee_tables, FEE_TARGETS, label="F7"),
    ]
    assert [c for c in checks if not c.passed] == []


def test_sql_covers_every_end_of_a_range_on_the_real_data(fee_tables, fee_sql):
    """The comparison may only skip small groups, and there are none."""
    assert fee_tables["city_results"]["group_users"].min() >= FEWEST_FOR_SQL
    projected = fee_sql["city_results"].query("basis == 'projection'")
    assert not projected.isna().any().any()
    assert not fee_sql["over_time"].isna().any().any()
    assert not fee_sql["order_margin"].isna().any().any()


def test_what_the_cities_allow_us_to_say(fee_tables):
    found = fee_tables["city_results"].set_index(["view", "scenario", "city"])["conclusion"]
    found = found.sort_index()
    paid = found["official", "everyone pays ₹25"]
    assert paid.to_dict() == {
        **{"Bengaluru": "earns money", "Mumbai": CANNOT_TELL},
        **{"Gurugram": "loses money", "Hyderabad": "loses money"},
    }
    assert set(found["official", "everyone free"]) == {"loses money"}
    # Mumbai's ordinary range excludes zero here, and the widened one does not.
    assert found["after 22% of refunds", "everyone pays ₹25", "Mumbai"] == CANNOT_TELL
    # Bengaluru depends on what a refund really costs, so the readout must say so.
    assert found["after 22% of refunds", "everyone pays ₹25", "Bengaluru"] == "earns money"
    assert found["after all refunds", "everyone pays ₹25", "Bengaluru"] == "loses money"


def test_how_fragile_bengaluru_is(night_users, experiment_inputs):
    """The figures marked † in the fee report, which the saved results do not have.

    Each limit is a pair: the report's figure must lie between a value on one side of the
    change and a value on the other.
    """
    city = night_users[night_users["city"] == "Bengaluru"]
    paid = city[city["experiment_group"] == "control"].set_index("customer_id")
    orders = night_orders(experiment_inputs.economics.orders)
    goods = (orders["gmv"] - orders["discount"]).groupby(orders["customer_id"]).sum()
    goods = goods.reindex(paid.index).fillna(0.0)
    refunds = paid["night_contribution"] - paid["night_contribution_after_100pct_refunds"]

    def result(refund_share=0.0, margin=0.22, store_cost=1.0):
        earned = paid["night_contribution"] - refund_share * refunds + (margin - 0.22) * goods
        return _projected(paid.assign(earned=earned), "earned", len(city), 515_200 * store_cost)

    def crosses_zero(column, name, first, second):
        return result(**{name: first})[column] > 0 > result(**{name: second})[column]

    assert result()["result"] == pytest.approx(75_430, abs=0.5)
    assert crosses_zero("widened_low", "refund_share", 0.235, 0.245)
    assert crosses_zero("result", "refund_share", 0.575, 0.585)
    assert crosses_zero("widened_high", "refund_share", 0.925, 0.935)
    assert crosses_zero("widened_low", "margin", 0.2135, 0.2125)
    assert crosses_zero("result", "margin", 0.2035, 0.2025)
    assert crosses_zero("widened_low", "store_cost", 1.055, 1.065)
    assert crosses_zero("result", "store_cost", 1.145, 1.155)
    before = city.groupby("experiment_group")["any_pre_order"].mean()
    assert before.round(3).to_dict() == {"control": 0.850, "free_delivery": 0.869}


def test_no_cancelled_night_order_paid_another_fee(raw, experiment_inputs):
    """The check in the command covers delivered orders. This covers the cancelled ones."""
    cancelled = experiment_inputs.economics.cancelled
    wanted = cancelled[cancelled["since_launch"] & (cancelled["period"] == "night")]["order_id"]
    rows = raw.drop_duplicates("order_id").set_index("order_id").loc[wanted]
    groups = read_groups(RAW_DIR).set_index("customer_id")["experiment_group"]
    fee = rows["delivery_fee"].astype(float).to_numpy()
    paid = rows["customer_id"].map(groups).map({"free_delivery": 0.0, "control": 25.0}).to_numpy()
    assert len(fee) == 1_253
    assert int((fee != paid).sum()) == 0
