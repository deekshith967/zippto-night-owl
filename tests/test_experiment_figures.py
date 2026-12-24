"""Every figure that SQL cannot check, calculated again another way.

The data is a made-up experiment over all eight weeks. The bootstrap is repeated by copying
the rows of the users who were drawn, regressions come from statsmodels formulas, and the
Welch figures from SciPy.
"""

import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf
from scipy import stats

from nightowl import experiment
from nightowl.experiment import METRICS, SEED, WEEK_COLUMNS, calculate_experiment
from nightowl.metrics import EXPERIMENT_RATIOS
from tests.test_simulations import Truth, made_up_experiment

DRAWS = 200
GROUPS = ("free_delivery", "control")
FORMULA = " ~ free + C(city) + tenure_days + pre_orders + any_pre_order"
EARLY, LATE = WEEK_COLUMNS[:4], WEEK_COLUMNS[4:]


@pytest.fixture(scope="module")
def made_up():
    """The user table and the night orders."""
    return made_up_experiment(Truth(users=700, early=0.3, late=0.1), np.random.default_rng(5))


@pytest.fixture(scope="module")
def tables(made_up):
    return calculate_experiment(*made_up, 1_000.0, draws=DRAWS)


@pytest.fixture(scope="module")
def redrawn(made_up):
    """For each group, a function that gives the total of some columns in every resample.

    The seed is the project's. Free delivery is drawn first, and users are in order of ID.
    """
    users = made_up[0].sort_values("customer_id")
    rng = np.random.default_rng(SEED)
    picks, members = {}, {}
    for group in GROUPS:
        members[group] = users[users["experiment_group"] == group].assign(users=1)
        size = len(members[group])
        picks[group] = [rng.integers(0, size, size) for _ in range(DRAWS)]

    def totals(group, *columns):
        per_user = members[group][list(columns)].sum(axis=1).to_numpy()
        return np.array([per_user[pick].sum() for pick in picks[group]])

    return totals


def middle(values) -> list[float]:
    return np.quantile(values, [0.025, 0.975]).tolist()


def lifts(redrawn, numerator, denominator="users") -> np.ndarray:
    free, control = (redrawn(g, *numerator) / redrawn(g, denominator) for g in GROUPS)
    return 100 * (free / control - 1)


@pytest.mark.parametrize("name", [metric.name for metric in METRICS])
def test_bootstrap_intervals_of_every_metric(tables, redrawn, name):
    row = tables["effects"].set_index("metric").loc[name]
    numerator, denominator = EXPERIMENT_RATIOS[name]
    expected = middle(lifts(redrawn, [numerator], denominator))
    assert [row["lift_low"], row["lift_high"]] == pytest.approx(expected, rel=1e-9)
    free, control = (redrawn(g, numerator) / redrawn(g, denominator) for g in GROUPS)
    difference = pytest.approx(middle(free - control), rel=1e-9)
    if name == "night_orders_per_night_customer":
        assert [row["low"], row["high"]] == difference
    if name == "night_gmv_per_order":
        assert [row["bootstrap_low"], row["bootstrap_high"]] == difference
    else:
        assert np.isnan(row["bootstrap_low"])


def test_lift_interval_of_every_week(tables, redrawn):
    for column, (_, row) in zip(WEEK_COLUMNS, tables["weekly"].iterrows(), strict=True):
        expected = middle(lifts(redrawn, [column]))
        assert [row["lift_low"], row["lift_high"]] == pytest.approx(expected, rel=1e-9), column


def test_change_in_lift_is_early_minus_late(tables, redrawn):
    row = tables["novelty"].iloc[0]
    expected = middle(lifts(redrawn, EARLY) - lifts(redrawn, LATE))
    assert [row["lift_change_low"], row["lift_change_high"]] == pytest.approx(expected, rel=1e-9)
    assert row["lift_change"] == pytest.approx(row["early_lift_pct"] - row["late_lift_pct"])
    assert row["lift_change_low"] < row["lift_change"] < row["lift_change_high"]


@pytest.mark.parametrize("metric", [m for m in METRICS if m.adjusted], ids=lambda m: m.name)
def test_every_adjusted_estimate_matches_the_formula(made_up, tables, metric):
    users, night = made_up
    users = users.assign(free=(users["experiment_group"] == "free_delivery").astype(int))
    if metric.name == "night_gmv_per_order":
        rows = night[["customer_id", "gmv"]].merge(users, on="customer_id")
        codes = pd.factorize(rows["customer_id"])[0]
        fit = smf.ols("gmv" + FORMULA, rows).fit(
            cov_type="cluster", cov_kwds={"groups": codes}, use_t=True
        )
    else:
        outcome = EXPERIMENT_RATIOS[metric.name][0]
        fit = smf.ols(outcome + FORMULA, users).fit(cov_type="HC2", use_t=True)
    row = tables["effects"].set_index("metric").loc[metric.name]
    columns = ["adjusted_difference", "adjusted_standard_error", "adjusted_low", "adjusted_high"]
    expected = [fit.params["free"], fit.bse["free"], *fit.conf_int().loc["free"]]
    assert row[columns].tolist() == pytest.approx(expected, rel=1e-8)
    if metric.test:
        assert row["adjusted_p"] == pytest.approx(fit.pvalues["free"], rel=1e-6)
    else:  # a figure that is not tested must not carry a p-value
        assert np.isnan(row["adjusted_p"]) and np.isnan(row["p_value"])


def test_balance_tests_match_scipy(made_up, tables):
    users = made_up[0]
    balance = tables["balance"].set_index("variable")
    cities = pd.crosstab(users["experiment_group"], users["city"])
    expected = stats.chi2_contingency(cities, correction=False).pvalue
    assert balance.loc["city", "p_value"] == pytest.approx(expected)
    free, control = (users[users["experiment_group"] == group] for group in GROUPS)
    for name in ("tenure_days", "any_pre_order", "pre_orders", "pre_gmv"):
        found = stats.ttest_ind(free[name], control[name], equal_var=False)
        interval = found.confidence_interval()
        row = balance.loc[name, ["low", "high", "p_value"]].tolist()
        assert row == pytest.approx([interval.low, interval.high, found.pvalue], rel=1e-8)


def test_group_sizes_have_their_own_p_value(made_up):
    users, night = made_up
    fewer = users.iloc[60:]  # free delivery comes first
    night = night[night["customer_id"].isin(fewer["customer_id"])]
    balance = calculate_experiment(fewer, night, 0.0, draws=2)["balance"].set_index("variable")
    assert balance.loc["users", "p_value"] == pytest.approx(stats.chisquare([640, 700]).pvalue)


# --- How the parts are joined --------------------------------------------------------


def rerun(made_up, **free_minus_control) -> dict[str, pd.DataFrame]:
    """The same people, with a column of the free group moved by a fixed amount."""
    users, night = made_up
    is_free = users["experiment_group"] == "free_delivery"
    moved = {name: users[name] + amount * is_free for name, amount in free_minus_control.items()}
    return calculate_experiment(users.assign(**moved), night, 0.0, draws=50)


@pytest.mark.parametrize(
    ("night_orders", "at_night", "all_orders", "expected"),
    [
        # Night orders always move the other way, so using them by mistake would show.
        (-5, 500.0, 5_000.0, "agrees"),
        (-5, 500.0, -5_000.0, "not settled"),
        (5, -500.0, -5_000.0, "agrees"),
        (5, -500.0, 5_000.0, "not settled"),
        (-5, 500.0, 0.0, "too imprecise"),
    ],
)
def test_money_result_uses_night_and_all_contribution(
    made_up, night_orders, at_night, all_orders, expected
):
    by_group = made_up[0].groupby("experiment_group")["all_contribution"].mean()
    level = by_group["control"] - by_group["free_delivery"]  # start from no difference
    tables = rerun(
        made_up,
        night_orders=night_orders,
        night_contribution=at_night,
        all_contribution=level + all_orders,
    )
    assert tables["economics"]["money_result"].iloc[0] == expected


def test_a_primary_result_below_zero_also_opens_the_secondary_tests(made_up):
    tables = rerun(made_up, night_orders=-5, night_contribution=-500.0)
    effects = tables["effects"].set_index("metric")
    assert effects.loc["night_orders_per_user", "conclusion"] == "lowered"
    assert effects.loc["night_contribution_per_user", "conclusion"] == "lowered"


def test_an_adjusted_estimate_that_disagrees_changes_the_conclusion(made_up, monkeypatch):
    monkeypatch.setattr(experiment, "adjusted_disagrees", lambda *_: True)
    conclusions = calculate_experiment(*made_up, 0.0, draws=50)["effects"]["conclusion"]
    assert set(conclusions) == {"unsettled"}


@pytest.mark.parametrize("group", GROUPS)
@pytest.mark.parametrize("earned", [0.0, -500.0])
def test_no_break_even_lift_if_either_group_earns_nothing(made_up, group, earned):
    users, night = made_up
    in_group = users["experiment_group"] == group
    everyone_earns = users["night_contribution"].abs() + 1
    changed = users.assign(night_contribution=everyone_earns.mask(in_group, earned))
    row = calculate_experiment(changed, night, 0.0, draws=2)["economics"].iloc[0]
    assert np.isnan(row["break_even_lift_pct"])
