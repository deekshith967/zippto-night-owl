"""The user table and every result, against Part 10 of the M4 plan."""

import dataclasses

import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf
from scipy import stats

from nightowl import experiment
from nightowl.answers import load_inputs
from nightowl.config import LAUNCH_NIGHTS
from nightowl.economics_checks import ID_PATTERN
from nightowl.experiment import (
    ASSUMPTIONS,
    COVARIATES,
    METRICS,
    NO_FADE,
    WEEK_COLUMNS,
    adjusted_disagrees,
    build_users,
    calculate_experiment,
    conclude,
    fade_sentence,
    methods_disagree,
    money_result,
    read_customers,
)
from nightowl.metrics import EXPERIMENT_RATIOS
from nightowl.model import ModelError
from nightowl.unit_economics import night_orders
from tests.conftest import (
    EXAMPLE_C_NIGHTS,
    EXAMPLE_CUSTOMERS,
    EXAMPLE_NIGHTS,
    LAUNCH_DAY,
    TWO_WEEKS,
    clean_folder,
    write_customers,
    write_example,
)


@pytest.fixture(scope="module")
def inputs_c(experiment_c_dirs):
    return load_inputs(*experiment_c_dirs, EXAMPLE_C_NIGHTS)


@pytest.fixture(scope="module")
def users_c(inputs_c, experiment_c_dirs):
    return build_users(inputs_c, read_customers(experiment_c_dirs[0]))


@pytest.fixture(scope="module")
def inputs_d(example_d_dirs):
    return load_inputs(*example_d_dirs, LAUNCH_NIGHTS)


@pytest.fixture(scope="module")
def users_d(inputs_d, example_d_dirs):
    return build_users(inputs_d, read_customers(example_d_dirs[0]))


# --- The user table ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("column", "expected"),
    [
        # Customer            1    2    3    4    5   6   7
        ("tenure_days", [60, 60, 70, 80, 70, 100, 60]),
        ("pre_orders", [1, 0, 0, 0, 0, 0, 0]),
        ("any_pre_order", [1, 0, 0, 0, 0, 0, 0]),
        ("pre_gmv", [500, 0, 0, 0, 0, 0, 0]),
        ("night_orders", [2, 1, 1, 1, 1, 0, 0]),
        ("any_night_order", [1, 1, 1, 1, 1, 0, 0]),
        ("night_gmv", [300, 600, 400, 160, 40, 0, 0]),
        ("night_contribution", [44, 143, 82, 32, -5, 0, 0]),
        ("night_refunds", [0, 400, 40, 0, 0, 0, 0]),
        ("night_contribution_after_22pct_refunds", [44, 43, 72, 32, -5, 0, 0]),
        ("night_contribution_after_100pct_refunds", [44, -257, 42, 32, -5, 0, 0]),
        ("day_orders", [0, 1, 1, 0, 1, 0, 0]),
        ("day_contribution", [0, 25, 63, 0, 196, 0, 0]),
        ("all_contribution", [44, 168, 145, 32, 191, 0, 0]),
        ("cancelled_night_orders", [0] * 7),
        ("night_orders_placed", [2, 1, 1, 1, 1, 0, 0]),
        ("night_orders_week_9", [2, 1, 1, 1, 1, 0, 0]),
        ("night_orders_week_10", [0] * 7),
    ],
)
def test_user_table_by_hand(users_c, column, expected):
    assert users_c[column].tolist() == pytest.approx(expected)


def test_every_assigned_user_has_one_row(users_c, users_d):
    assert users_c["customer_id"].tolist() == [f"C{n:06d}" for n in range(1, 8)]
    assert users_c["experiment_group"].value_counts().to_dict() == {
        "control": 4,
        "free_delivery": 3,
    }
    assert users_c["city"].tolist()[:3] == ["Mumbai", "Mumbai", "Gurugram"]
    for users in (users_c, users_d):
        assert not users.isna().any(axis=None)


def test_weeks_and_launch_boundaries(users_d):
    """Example D has an order on both sides of the launch, and of the end of week 12."""
    weekly = users_d.set_index("customer_id")[WEEK_COLUMNS]
    weekly.columns = range(9, 17)
    found = {
        (customer[-1], week): orders
        for customer, row in weekly.iterrows()
        for week, orders in row.items()
        if orders
    }
    assert found == dict.fromkeys(
        [("1", 9), ("1", 12), ("2", 10), ("2", 13), ("4", 16), ("5", 11), ("5", 14)], 1
    )
    assert (weekly.sum(axis=1).to_numpy() == users_d["night_orders"]).all()
    assert users_d["pre_orders"].tolist() == [0, 0, 1, 0, 0, 0, 0, 0]  # F3, one second before


def test_cancelled_orders_count_once_and_only_at_night_since_launch(users_d):
    assert users_d["cancelled_night_orders"].tolist() == [0, 0, 0, 0, 0, 1, 0, 0]
    assert users_d["night_orders_placed"].tolist() == [2, 2, 0, 1, 2, 1, 0, 0]


def test_orders_placed_in_example_a_by_hand(tmp_path):
    """Customer 2 has one cancelled night order, recorded twice. Customer 5 never ordered."""
    raw_dir = write_example(tmp_path)
    write_customers(raw_dir, {name: ("Bengaluru", 60) for name in EXAMPLE_CUSTOMERS})
    clean_folder(raw_dir, tmp_path / "data")
    inputs = load_inputs(raw_dir, tmp_path / "data", EXAMPLE_NIGHTS)
    users = build_users(inputs, read_customers(raw_dir))
    placed = results(inputs, users)["effects"].set_index("metric").iloc[-1]
    assert placed.name == "night_orders_placed_per_user"
    assert (placed["free_value"], placed["control_value"]) == pytest.approx((1, 2 / 3))


def test_orders_after_launch_cannot_change_a_covariate(inputs_c, users_c, experiment_c_dirs):
    economics = inputs_c.economics
    orders = economics.orders
    since = orders["since_launch"]
    changed = orders.assign(gmv=orders["gmv"].mask(since, 9999.0))
    changed = pd.concat([changed, changed[since]])  # and every one of them twice
    other = dataclasses.replace(inputs_c, economics=dataclasses.replace(economics, orders=changed))
    found = build_users(other, read_customers(experiment_c_dirs[0]))
    baseline = [*COVARIATES, "pre_gmv"]
    pd.testing.assert_frame_equal(found[baseline], users_c[baseline])
    assert not found["night_gmv"].equals(users_c["night_gmv"])


def test_an_order_at_two_at_night_before_launch_is_only_a_pre_order(
    inputs_d, users_d, example_d_dirs
):
    orders = inputs_d.economics.orders
    before = orders[~orders["since_launch"]].iloc[:1]
    early = pd.concat([orders, before.assign(order_id="extra", period="night")])
    economics = dataclasses.replace(inputs_d.economics, orders=early)
    changed = dataclasses.replace(inputs_d, economics=economics)
    found = build_users(changed, read_customers(example_d_dirs[0]))
    assert found["pre_orders"].tolist() == [0, 0, 2, 0, 0, 0, 0, 0]
    unchanged = ["night_orders", "night_gmv", "day_orders"]
    pd.testing.assert_frame_equal(found[unchanged], users_d[unchanged])


def test_row_order_of_the_inputs_does_not_matter(inputs_d, users_d, example_d_dirs):
    def reverse(table):
        return table[::-1]

    economics = dataclasses.replace(
        inputs_d.economics,
        orders=reverse(inputs_d.economics.orders),
        cancelled=reverse(inputs_d.economics.cancelled),
    )
    shuffled = dataclasses.replace(inputs_d, raw=reverse(inputs_d.raw), economics=economics)
    found = build_users(shuffled, reverse(read_customers(example_d_dirs[0])))
    pd.testing.assert_frame_equal(found, users_d)


# --- Customer files that cannot be used ------------------------------------------------------


def test_customer_files_are_joined(experiment_c_dirs):
    customers = read_customers(experiment_c_dirs[0])
    assert len(customers) == 7
    assert customers["signup_date"].max() == LAUNCH_DAY - pd.Timedelta(days=60)


@pytest.mark.parametrize(
    ("file", "old", "new", "message"),
    [
        ("customers.csv", "C000002,Mumbai,2026-07-30\n", "", "1 customer.* only one"),
        ("customers.csv", "C000002,", "C000099,", "2 customer.* only one"),
        ("experiment_assignment.csv", "C000002,control,2026-09-28\n", "", "1 customer.* only one"),
        ("customers.csv", "C000002,", "C000001,", "more than once"),
        ("experiment_assignment.csv", "C000002,", "C000001,", "more than once"),
        ("experiment_assignment.csv", "C000002,control,2026-09-28", "C000002,control,2026-09-29",
         "1 customer.* launch day"),
        ("experiment_assignment.csv", "C000002,control,2026-09-28", "C000002,control,",
         "1 customer.* launch day"),
        ("experiment_assignment.csv", "C000002,control", "C000002,neither", "unknown group"),
        ("customers.csv", "Mumbai,2026-07-30", "Mumbai,2026-09-28", "2 customer.* before launch"),
        ("customers.csv", "Gurugram,2026-07-20", "Gurugram,", "1 customer.* before launch"),
        ("customers.csv", "Gurugram,2026-07-20", "Gurugram,20 July", "1 customer.* before launch"),
        ("customers.csv", "Gurugram,", "Gurgaon,", "1 customer.* unknown city"),
        ("customers.csv", "Gurugram,", ",", "1 customer.* unknown city"),
        ("both", "C000002,", "user-2,", "1 customer.* unexpected ID"),
    ],
)  # fmt: skip
def test_unusable_customer_files_stop(experiment_c_dirs, tmp_path, file, old, new, message):
    for name in ("customers.csv", "experiment_assignment.csv"):
        text = (experiment_c_dirs[0] / name).read_text(encoding="utf-8")
        if file in (name, "both"):
            assert old in text
            text = text.replace(old, new)
        (tmp_path / name).write_text(text, encoding="utf-8")
    with pytest.raises(ModelError, match=message) as error:
        read_customers(tmp_path)
    assert not ID_PATTERN.search(str(error.value))


# --- Results by hand: Example C ----------------------------------------------------------------


def results(inputs, users, draws=500):
    cost = inputs.economics.tables["night_total"]["store_cost"].iloc[0]
    return calculate_experiment(users, night_orders(inputs.economics.orders), cost, draws=draws)


@pytest.fixture(scope="module")
def tables_c(inputs_c, users_c):
    return results(inputs_c, users_c, draws=5000)


@pytest.fixture(scope="module")
def effects_c(tables_c):
    return tables_c["effects"].set_index("metric")


@pytest.mark.parametrize(
    ("metric", "free", "control", "difference"),
    [
        ("night_orders_per_user", 1, 0.75, 0.25),
        ("night_order_incidence", 2 / 3, 3 / 4, -0.0833),
        ("night_contribution_per_user", 25.33, 55, -29.67),
        ("night_contribution_after_22pct_refunds_per_user", 25.33, 27.50, -2.17),
        ("night_contribution_after_100pct_refunds_per_user", 25.33, -55, 80.33),
        ("all_contribution_per_user", 25.33, 126, -100.67),
        ("night_gmv_per_order", 153.33, 346.67, -193.33),
        ("night_orders_per_night_customer", 1.5, 1, 0.5),
        ("night_orders_placed_per_user", 1, 0.75, 0.25),
    ],
)
def test_effects_by_hand(effects_c, metric, free, control, difference):
    row = effects_c.loc[metric]
    assert (row["free_value"], row["control_value"], row["difference"]) == pytest.approx(
        (free, control, difference), abs=0.005
    )


def test_effects_table_has_one_row_for_each_metric(effects_c):
    assert effects_c.index.tolist() == [metric.name for metric in METRICS]
    assert set(effects_c.index) == set(EXPERIMENT_RATIOS)
    roles = effects_c.groupby("role").size().to_dict()
    assert roles == {"primary": 1, "secondary": 3, "supporting": 4, "descriptive": 1}
    descriptive = effects_c.index[~effects_c["causal"].astype(bool)].tolist()
    assert descriptive == ["night_gmv_per_order", "night_orders_per_night_customer"]


def test_primary_metric_by_hand(effects_c):
    row = effects_c.loc["night_orders_per_user"]
    assert (row["free_numerator"], row["free_denominator"]) == (3, 3)
    assert (row["control_numerator"], row["control_denominator"]) == (3, 4)
    assert row["standard_error"] == pytest.approx(0.6292, abs=0.00005)
    assert row["lift_pct"] == pytest.approx(33.33, abs=0.005)
    assert row["interval_method"] == row["test"] == "Welch"


def test_aov_is_led_by_the_clustered_regression(effects_c):
    row = effects_c.loc["night_gmv_per_order"]
    found = row[["difference", "standard_error", "degrees_of_freedom", "low", "high", "p_value"]]
    assert found.tolist() == pytest.approx([-193.33, 167.27, 4, -657.74, 271.08, 0.3121], abs=0.005)
    assert row["interval_method"] == row["test"] == "regression clustered by user"
    assert np.isnan(row["bootstrap_low"]) and np.isnan(row["bootstrap_high"])
    assert row["methods_disagree"] is None


def test_lift_is_empty_over_a_negative_control_value(effects_c):
    row = effects_c.loc["night_contribution_after_100pct_refunds_per_user"]
    assert row[["lift_pct", "lift_low", "lift_high"]].isna().all()


def test_adjusted_estimates_are_empty_if_variables_repeat(effects_c):
    """Only customer 1 ordered before launch, so two baseline variables are identical."""
    columns = [name for name in effects_c if name.startswith("adjusted_") and "method" not in name]
    assert effects_c[columns].isna().all(axis=None)


def test_exactly_three_metrics_take_part_in_holm(effects_c):
    tested = effects_c["holm_p"].dropna()
    assert tested.index.tolist() == [m.name for m in METRICS if m.role == "secondary"]
    assert (tested >= effects_c.loc[tested.index, "p_value"]).all()
    assert effects_c["p_value"].notna().sum() == 4  # these three and the primary


def test_groups_by_hand(tables_c):
    groups = tables_c["groups"].set_index("experiment_group")
    assert groups.index.tolist() == ["free_delivery", "control"]
    assert groups.loc["free_delivery"].tolist() == pytest.approx([3, 3, 2, 76, 76, 0, 10])
    assert groups.loc["control"].tolist() == pytest.approx([4, 3, 3, 220, 504, 0, 10])


def test_balance_by_hand(tables_c):
    balance = tables_c["balance"].set_index("variable")
    tenure = balance.loc["tenure_days"]
    assert (tenure["free"], tenure["control"], tenure["difference"]) == (80, 65, 15)
    # Variances 400 and 33.33: 15 / sqrt(216.67), and the error sqrt(400 / 3 + 33.33 / 4).
    assert tenure["standardised_difference"] == pytest.approx(1.0190, abs=0.00005)
    assert tenure["standard_error"] == pytest.approx(11.9024, abs=0.00005)
    assert (balance.loc["users", "free"], balance.loc["users", "control"]) == (3, 4)
    bengaluru = balance.loc["city: Bengaluru"]
    assert (bengaluru["free"], bengaluru["control"]) == pytest.approx((1 / 3, 1 / 2))
    assert np.isnan(bengaluru["p_value"])  # one test covers all cities together
    joint = balance.loc[["joint test, HC2 robust", "joint test, classic F"]]
    assert joint[["statistic", "p_value"]].isna().all(axis=None)


def test_where_the_change_comes_from_by_hand(tables_c):
    row = tables_c["economics"].iloc[0]
    assert row["from_extra_orders"] == pytest.approx(18.33, abs=0.005)
    assert row["from_each_order"] == pytest.approx(-48, abs=0.005)
    assert row["total_effect"] == pytest.approx(-29.67, abs=0.005)
    assert row["break_even_lift_pct"] == pytest.approx(189.47, abs=0.005)
    assert row["observed_lift_pct"] == pytest.approx(33.33, abs=0.005)


def test_projection_by_hand_and_with_its_assumptions(tables_c, effects_c):
    table = tables_c["projection"].set_index("experiment_group")
    ends = ["network_result", "low", "high"]
    assert table.loc["free_delivery", ends].tolist() == pytest.approx(
        [-722.67, -1118.18, -327.16], abs=0.005
    )
    assert table.loc["control", ends].tolist() == pytest.approx([-515, -1305.18, 275.18], abs=0.005)
    assert (table["network_users"] == 7).all()
    assert (table["night_store_cost"] == 900).all()
    assert table["assumptions"].tolist() == [ASSUMPTIONS] * 2
    assert ASSUMPTIONS == (
        "Projection, not a measured effect. It assumes no interference between the groups, "
        "enough store and rider capacity for the orders, and unchanged fixed costs."
    )
    assert not any("network" in name or "project" in name for name in effects_c.index)


# --- Results by hand: Example D ------------------------------------------------------------------


@pytest.fixture(scope="module")
def tables_d(inputs_d, users_d):
    return results(inputs_d, users_d)


def test_weekly_figures_by_hand(tables_d):
    weekly = tables_d["weekly"].set_index("week")
    third, fifth = 1 / 3, 1 / 5
    assert weekly.index.tolist() == list(range(9, 17))
    assert weekly["free_per_user"].tolist() == pytest.approx(
        [third, third, 0, third, third, 0, 0, 0]
    )
    assert weekly["control_per_user"].tolist() == pytest.approx(
        [0, 0, fifth, 0, 0, fifth, 0, fifth]
    )
    assert weekly["lift_pct"].dropna().to_dict() == {11: -100, 14: -100, 16: -100}
    assert "p_value" not in weekly  # no single week is called significant
    primary = tables_d["effects"].set_index("metric").loc["night_orders_per_user"]
    assert weekly["free_orders"].sum() == primary["free_numerator"] == 4
    assert weekly["control_orders"].sum() == primary["control_numerator"] == 3
    quiet = weekly.loc[15]  # nobody ordered: a difference of zero without interval
    assert (quiet["difference"], quiet["standard_error"]) == (0, 0)
    assert quiet[["low", "high"]].isna().all()


def test_primary_and_placed_orders_by_hand(tables_d):
    effects = tables_d["effects"].set_index("metric")
    row = effects.loc["night_orders_per_user"]
    names = ["free_value", "control_value", "difference", "standard_error", "low", "high"]
    assert row[names].tolist() == pytest.approx(
        [1.3333, 0.6, 0.7333, 0.7775, -1.5604, 3.0271], abs=0.00005
    )
    assert row["degrees_of_freedom"] == pytest.approx(3.47, abs=0.005)
    assert row["p_value"] == pytest.approx(0.4064, abs=0.00005)
    assert row["lift_pct"] == pytest.approx(122.22, abs=0.005)
    placed = effects.loc["night_orders_placed_per_user"]
    assert (placed["free_value"], placed["control_value"]) == pytest.approx((1.3333, 0.8), abs=5e-5)


def test_fade_by_hand(tables_d):
    row = tables_d["novelty"].iloc[0]
    names = ["difference", "standard_error", "low", "high", "p_value"]
    assert row[names].tolist() == pytest.approx([0.8667, 0.6960, -1.7246, 3.4580, 0.3222], abs=5e-5)
    assert row["lift_change"] == pytest.approx(416.67, abs=0.005)
    assert row["conclusion"] == "not shown"
    assert row["sentence"] == "No fade was shown by this test."


def test_a_group_with_one_user_stops(inputs_c, users_c):
    one_free = users_c[~users_c["customer_id"].isin(["C000004", "C000006"])]
    with pytest.raises(ValueError, match="two users"):
        results(inputs_c, one_free)


def test_users_who_never_ordered_change_the_answer(inputs_c, users_c, effects_c):
    ordered = users_c[users_c["night_orders"] > 0]
    found = results(inputs_c, ordered)["effects"].set_index("metric")
    name = "night_orders_per_user"
    assert found.loc[name, "free_value"] == 1.5 != effects_c.loc[name, "free_value"]


def test_group_without_night_orders(inputs_c, users_c):
    """Its AOV and fees are empty, and nothing is infinite."""
    zero = [c for c in users_c.select_dtypes("number") if c.startswith(("night", "any_night"))]
    is_free = users_c["experiment_group"] == "free_delivery"
    users = users_c.assign(**{c: users_c[c].mask(is_free, 0) for c in zero})
    night = night_orders(inputs_c.economics.orders)
    night = night[~night["customer_id"].isin(users.loc[is_free, "customer_id"])]
    tables = calculate_experiment(users, night, 900.0, draws=50)
    effects = tables["effects"].set_index("metric")
    assert effects.loc["night_orders_per_user", "lift_pct"] == -100
    row = effects.loc["night_gmv_per_order"]
    assert row[["free_value", "difference", "low", "p_value", "holm_p"]].isna().all()
    assert pd.isna(row["conclusion"])
    assert np.isnan(tables["groups"].set_index("experiment_group")["lowest_night_fee"].iloc[0])
    assert np.isnan(tables["economics"]["break_even_lift_pct"].iloc[0])
    for table in tables.values():
        assert not np.isinf(table.select_dtypes("number").to_numpy(float)).any()


# --- A larger made-up run: adjusted estimates and the bootstrap --------------------


@pytest.fixture(scope="module")
def trial_run(trial_source):
    inputs = load_inputs(trial_source / "raw", trial_source / "data", TWO_WEEKS)
    users = build_users(inputs, read_customers(trial_source / "raw"))
    return inputs, users, results(inputs, users, draws=5000)


FORMULA = " ~ free + C(city) + tenure_days + pre_orders + any_pre_order"


def test_adjusted_estimates_match_the_formula_of_the_plan(trial_run):
    inputs, users, tables = trial_run
    users = users.assign(free=(users["experiment_group"] == "free_delivery").astype(int))
    effects = tables["effects"].set_index("metric")
    fit = smf.ols("night_contribution" + FORMULA, users).fit(cov_type="HC2", use_t=True)
    row = effects.loc["night_contribution_per_user"]
    names = ["adjusted_difference", "adjusted_low", "adjusted_high", "adjusted_p"]
    expected = [fit.params["free"], *fit.conf_int().loc["free"], fit.pvalues["free"]]
    assert row[names].tolist() == pytest.approx(expected, rel=1e-8)

    orders = night_orders(inputs.economics.orders)[["customer_id", "gmv"]].merge(users)
    codes = pd.factorize(orders["customer_id"])[0]
    fit = smf.ols("gmv" + FORMULA, orders).fit(
        cov_type="cluster", cov_kwds={"groups": codes}, use_t=True
    )
    row = effects.loc["night_gmv_per_order"]
    expected = [fit.params["free"], *fit.conf_int().loc["free"], fit.pvalues["free"]]
    assert row[names].tolist() == pytest.approx(expected, rel=1e-8)
    assert row["adjusted_method"] == "regression clustered by user"


def test_only_context_metrics_have_no_adjusted_estimate(trial_run):
    effects = trial_run[2]["effects"].set_index("metric")
    missing = effects.index[effects["adjusted_difference"].isna()].tolist()
    assert missing == ["night_orders_per_night_customer"]


def test_every_metric_names_the_method_of_its_adjusted_estimate(trial_run):
    effects = trial_run[2]["effects"].set_index("metric")
    expected = dict.fromkeys(effects.index, "regression with HC2 errors")
    expected["night_gmv_per_order"] = "regression clustered by user"
    del expected["night_orders_per_night_customer"]  # it has no adjusted estimate
    assert effects["adjusted_method"].dropna().to_dict() == expected


def test_every_lift_interval_names_its_method(trial_run):
    assert set(trial_run[2]["effects"]["lift_method"]) == {"bootstrap of users"}


def test_every_balance_row_names_its_test(trial_run):
    balance = trial_run[2]["balance"].set_index("variable")["test"]
    cities = [name for name in balance.index if name.startswith("city: ")]
    assert len(cities) == trial_run[1]["city"].nunique()
    assert balance[cities].isna().all()  # one test covers all cities together
    assert balance.drop(cities).to_dict() == {
        "users": "chi-square, equal split",
        "city": "chi-square",
        **dict.fromkeys(["tenure_days", "any_pre_order", "pre_orders", "pre_gmv"], "Welch"),
        "joint test, HC2 robust": "F, HC2 robust",
        "joint test, classic F": "F, classic F",
    }


def test_incidence_has_the_p_value_of_two_proportions(users_c, effects_c):
    """Without a correction, chi-square on the same four counts is the same test."""
    counts = pd.crosstab(users_c["experiment_group"], users_c["any_night_order"])
    expected = stats.chi2_contingency(counts, correction=False).pvalue
    assert expected < 0.9  # equal shares would give 1 whichever test is used
    found = effects_c.loc["night_order_incidence", "p_value"]
    assert found == pytest.approx(expected, rel=1e-9)


def test_joint_tests_sit_in_the_right_rows(trial_run):
    """HC2 is the one reported. The two differ, so a swap would be noticed."""
    _, users, tables = trial_run
    users = users.assign(free=(users["experiment_group"] == "free_delivery").astype(int))
    formula = "free ~ C(city) + tenure_days + pre_orders + any_pre_order"
    balance = tables["balance"].set_index("variable")
    columns = ["statistic", "df_terms", "df_residual", "p_value"]

    classic = smf.ols(formula, users).fit()
    expected = [classic.fvalue, 6, len(users) - 7, classic.f_pvalue]
    assert balance.loc["joint test, classic F", columns].tolist() == pytest.approx(expected)

    robust = smf.ols(formula, users).fit(cov_type="HC2", use_t=True)
    wald = robust.wald_test(np.eye(7)[1:], use_f=True, scalar=True)
    expected = [float(wald.statistic), 6, len(users) - 7, float(wald.pvalue)]
    assert balance.loc["joint test, HC2 robust", columns].tolist() == pytest.approx(expected)
    assert abs(classic.fvalue - float(wald.statistic)) > 1e-3


def log_ratio_interval(users: pd.DataFrame, column: str) -> tuple[float, float]:
    """A second method for the interval of a % lift, without any resampling."""
    parts = [
        users.loc[users["experiment_group"] == group, column]
        for group in ("free_delivery", "control")
    ]
    ratio = parts[0].mean() / parts[1].mean()
    error = np.sqrt(sum(part.var() / len(part) / part.mean() ** 2 for part in parts))
    low, high = (100 * (ratio * np.exp(z * error) - 1) for z in (-1.96, 1.96))
    return low, high


def test_bootstrap_lift_agrees_with_a_formula(trial_run):
    _, users, tables = trial_run
    row = tables["effects"].set_index("metric").loc["night_orders_per_user"]
    low, high = log_ratio_interval(users, "night_orders")
    assert row["lift_low"] == pytest.approx(low, abs=0.1 * (high - low))
    assert row["lift_high"] == pytest.approx(high, abs=0.1 * (high - low))


def test_same_seed_same_result_whatever_the_row_order(trial_run):
    inputs, users, _ = trial_run
    first = results(inputs, users, draws=100)
    second = results(inputs, users.sample(frac=1, random_state=1), draws=100)
    for name, table in first.items():
        pd.testing.assert_frame_equal(table, second[name], check_exact=True)


# --- Wording, fixed before the results ----------------------------------------

UP, DOWN, ACROSS = (1.0, 3.0), (-3.0, -1.0), (-1.0, 3.0)
SMALL = (0.07, 0.13)  # as small as the real effect, so above zero but not above one


@pytest.mark.parametrize(
    ("role", "causal", "interval", "confirmed", "expected"),
    [
        ("primary", True, UP, False, "raised"),
        ("primary", True, DOWN, False, "lowered"),
        ("primary", True, SMALL, False, "raised"),
        ("primary", True, ACROSS, False, "not shown"),
        ("primary", True, (0.0, 3.0), False, "not shown"),  # it still includes zero
        ("primary", True, (-3.0, 0.0), False, "not shown"),
        ("secondary", True, UP, True, "raised"),
        ("secondary", True, DOWN, True, "lowered"),
        ("secondary", True, UP, False, "suggestive"),
        ("secondary", True, ACROSS, False, "not shown"),
        ("secondary", False, UP, True, "higher"),  # AOV
        ("secondary", False, DOWN, True, "lower"),
        ("secondary", False, DOWN, False, "suggestive"),
        ("secondary", False, ACROSS, False, "not shown"),
        ("descriptive", False, UP, False, "higher"),
        ("descriptive", False, DOWN, False, "lower"),
        ("descriptive", False, ACROSS, False, "not shown"),
        ("supporting", True, UP, False, "estimate only"),
        ("supporting", True, ACROSS, False, "estimate only"),
    ],
)
def test_every_cell_of_the_wording_table(role, causal, interval, confirmed, expected):
    words = {"role": role, "causal": causal, "interval": interval, "confirmed": confirmed}
    assert conclude(**words, unsettled=False) == expected
    assert conclude(**words, unsettled=True) == "unsettled"
    assert conclude(**{**words, "interval": (np.nan, np.nan)}, unsettled=False) is None


@pytest.mark.parametrize(
    ("difference", "interval", "adjusted", "adjusted_interval", "expected"),
    [
        (2, UP, 2, UP, False),
        (0.1, SMALL, 0.1, SMALL, False),
        (2, UP, 1, ACROSS, True),
        (1, ACROSS, 2, UP, True),
        (1, ACROSS, -1, (-3, 1), True),
        (1, ACROSS, 1, ACROSS, False),
        (2, UP, np.nan, (np.nan, np.nan), False),
    ],
)
def test_adjusted_estimate_that_disagrees(
    difference, interval, adjusted, adjusted_interval, expected
):
    assert adjusted_disagrees(difference, interval, adjusted, adjusted_interval) is expected


@pytest.mark.parametrize(
    ("clustered", "bootstrap", "expected"),
    [
        (UP, UP, False),
        (ACROSS, ACROSS, False),
        (UP, ACROSS, True),
        (ACROSS, DOWN, True),
        (UP, (np.nan, np.nan), None),
        ((np.nan, np.nan), UP, None),
    ],
)
def test_methods_disagree(clustered, bootstrap, expected):
    assert methods_disagree(clustered, bootstrap) is expected


@pytest.mark.parametrize(
    ("night", "all_orders", "expected"),
    [
        (2, UP, "agrees"),
        (0.1, SMALL, "agrees"),
        (-2, DOWN, "agrees"),
        (2, DOWN, "not settled"),
        (-2, UP, "not settled"),
        (2, ACROSS, "too imprecise"),
        (-2, ACROSS, "too imprecise"),
        (2, (np.nan, np.nan), None),
    ],
)
def test_money_rule(night, all_orders, expected):
    assert money_result(night, all_orders) == expected


def test_fade_sentences():
    assert NO_FADE == "No fade was shown by this test."
    assert fade_sentence(1.0, ACROSS) == ("not shown", NO_FADE)
    assert fade_sentence(0.04, (0.01, 0.07)) == (
        "shrank",
        "The effect shrank by 0.0400 orders per user between the two halves (0.0100 to 0.0700).",
    )
    assert fade_sentence(-0.04, (-0.07, -0.01)) == (
        "grew",
        "The effect grew by 0.0400 orders per user between the two halves (0.0100 to 0.0700).",
    )
    assert fade_sentence(0.0, (np.nan, np.nan)) == (None, None)


def with_effect(users: pd.DataFrame, column: str, extra: float) -> pd.DataFrame:
    is_free = users["experiment_group"] == "free_delivery"
    return users.assign(**{column: users[column] + extra * is_free})


def test_an_effect_that_only_the_adjusted_estimate_shows_is_unsettled(trial_run):
    """An effect of 4 orders is lost in noise that comes from the orders before launch.

    The adjustment takes that noise away, so only the adjusted interval is above zero.
    """
    inputs, users, _ = trial_run
    noisy = users.assign(night_orders=users["night_orders"] + 5 * users["pre_orders"])
    tables = results(inputs, with_effect(noisy, "night_orders", 4), draws=50)
    row = tables["effects"].set_index("metric").loc["night_orders_per_user"]
    assert row["low"] < 0 < row["high"]
    assert 0 < row["adjusted_low"] < 4 < row["adjusted_high"]
    assert row["difference"] > 0  # the same sign, so only the intervals disagree
    assert row["conclusion"] == "unsettled"


def test_secondary_claims_need_a_significant_primary(trial_run):
    """The same strong effect on contribution, with and without one on night orders."""
    inputs, users, tables = trial_run
    name = "night_contribution_per_user"
    strong = with_effect(users, "night_contribution", 500.0)
    primary = tables["effects"].set_index("metric").loc["night_orders_per_user"]
    assert primary["low"] < 0 < primary["high"]
    blocked = results(inputs, strong, draws=50)["effects"].set_index("metric")
    assert blocked.loc[name, "holm_p"] < 0.001
    assert blocked.loc[name, "conclusion"] == "suggestive"
    both = with_effect(strong, "night_orders", 5)
    allowed = results(inputs, both, draws=50)["effects"].set_index("metric")
    assert allowed.loc["night_orders_per_user", "conclusion"] == "raised"
    assert allowed.loc[name, "conclusion"] == "raised"


def test_secondary_claims_use_the_p_value_after_holm(trial_run, monkeypatch):
    inputs, users, _ = trial_run
    strong = with_effect(with_effect(users, "night_contribution", 500.0), "night_orders", 5)
    monkeypatch.setattr(experiment, "holm", lambda p_values: [0.051] * len(p_values))
    effects = results(inputs, strong, draws=50)["effects"].set_index("metric")
    assert effects.loc["night_contribution_per_user", "p_value"] < 0.001
    assert effects.loc["night_contribution_per_user", "conclusion"] == "suggestive"
