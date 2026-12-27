"""The statistics, against hand-worked numbers (Part 10 of the M4 plan) and second formulas."""

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from nightowl.inference import (
    EMPTY,
    Estimate,
    chi_square_p,
    holm,
    joint_test,
    lift_change_interval,
    mean_interval,
    ratio_intervals,
    regress,
    resample_totals,
    standardised_difference,
    two_proportion_p,
    welch,
)

FREE, CONTROL = np.array([0, 2, 4]), np.array([0, 0, 3])
FOUR = 0.00005  # half of the last digit shown in the plan


def table_of(free, control) -> pd.DataFrame:
    return pd.DataFrame({"y": [*free, *control], "free": [1] * len(free) + [0] * len(control)})


def is_empty(estimate: Estimate) -> bool:
    return bool(np.isnan(list(estimate)).all())


# --- Welch, and a group's own average ---------------------------------------------------


@pytest.mark.parametrize(
    ("control", "expected"),
    [
        ([0, 0, 3], (1, 1.5275, 3.92, -3.2754, 5.2754, 0.5491)),
        ([0, 0, 3, 1, 1], (1, 1.2780, 2.93, -3.1251, 5.1251, 0.4923)),
    ],
    ids=["equal sizes", "uneven groups"],
)
def test_welch_by_hand(control, expected):
    found = welch(FREE, np.array(control))
    assert found.degrees_of_freedom == pytest.approx(expected[2], abs=0.005)
    assert found == pytest.approx(
        (*expected[:2], found.degrees_of_freedom, *expected[3:]), abs=FOUR
    )


def test_welch_matches_scipy_on_random_data():
    rng = np.random.default_rng(1)
    free, control = rng.exponential(2, 50), rng.exponential(1, 80)
    theirs = stats.ttest_ind(free, control, equal_var=False)
    low, high = theirs.confidence_interval(0.95)
    found = welch(free, control)
    assert (found.low, found.high, found.p_value, found.degrees_of_freedom) == pytest.approx(
        (low, high, theirs.pvalue, theirs.df), rel=1e-12
    )


@pytest.mark.parametrize("value", [0.0, 0.1])
def test_no_spread_gives_no_p_value_and_no_interval(value):
    found = welch(np.full(3, value + 1), np.full(4, value))
    assert found.difference == pytest.approx(1)
    assert np.isnan([found.degrees_of_freedom, found.low, found.high, found.p_value]).all()


@pytest.mark.parametrize("value", [100.1, 1e6 / 3, 1e7 / 7])
def test_rounding_in_large_amounts_is_not_a_spread(value):
    """The variance of equal amounts can be a tiny rounding error, and p would be almost zero."""
    for users in (3, 7, 11):
        found = welch(np.full(users, 2 * value), np.full(users + 2, value))
        assert np.isnan([found.low, found.high, found.p_value]).all()


def test_a_small_spread_beside_a_large_difference_still_counts():
    """The error is 8e-12 of the difference. Whole numbers of this size are exact."""
    spread = np.array([0.0, 1.0, 2.0])
    found = welch(2e11 + spread, 1e11 + spread)
    assert found.standard_error == pytest.approx(np.sqrt(2 / 3), rel=1e-9)
    assert found.degrees_of_freedom == pytest.approx(4)
    # Beside the difference: t is 2.7764 on 4 degrees of freedom, times 0.8165.
    assert (found.low - 1e11, found.high - 1e11) == pytest.approx((-2.2670, 2.2670), abs=0.0005)
    assert 0 < found.p_value < 1e-30


@pytest.mark.parametrize(
    ("free", "control"),
    [([0, 2, np.nan], CONTROL), (FREE, [0, np.nan, 3])],
    ids=["free", "control"],
)
def test_a_blank_value_gives_no_result(free, control):
    """It is not left out in silence, which would give a result for fewer users."""
    free, control = np.array(free), np.array(control)
    assert is_empty(welch(free, control))
    assert np.isnan(standardised_difference(free, control))
    blank = free if np.isnan(free).any() else control
    assert np.isnan(mean_interval(blank)).all()


@pytest.mark.parametrize("small", [np.array([]), np.array([1.0])])
def test_a_group_with_fewer_than_two_users_stops(small):
    for pair in ((small, CONTROL), (FREE, small)):
        with pytest.raises(ValueError, match="two users"):
            welch(*pair)
    with pytest.raises(ValueError, match="two users"):
        mean_interval(small)


def test_mean_interval_uses_t_with_one_sample():
    # Example C, control: 143, 82, -5 and 0. The plan's projection is 7 times this, minus 900.
    low, high = mean_interval(np.array([143, 82, -5, 0]))
    assert (7 * low - 900, 7 * high - 900) == pytest.approx((-1305.18, 275.18), abs=0.005)
    assert np.isnan(mean_interval(np.array([3, 3, 3]))).all()  # no spread, so no interval


# --- Regression ----------------------------------------------------------------------------


def test_hc2_without_covariates_is_the_welch_error():
    found = regress(table_of(FREE, CONTROL), "y", "free", [])
    assert found.difference == pytest.approx(1)
    assert found.standard_error == pytest.approx(welch(FREE, CONTROL).standard_error, rel=1e-12)
    assert found.degrees_of_freedom == 4


def test_adjusting_for_city_by_hand():
    table = table_of([2, 2, 12], [0, 10, 10]).assign(city=list("AABABB"))
    assert regress(table, "y", "free", []).difference == pytest.approx(-1.3333, abs=FOUR)
    assert regress(table, "y", "free", ["city"]).difference == pytest.approx(2)


def test_clustered_aov_by_hand():
    table = table_of([100, 200, 300], [100, 100, 250]).assign(user=list("aabcdd"))
    found = regress(table, "y", "free", [], cluster="user")
    assert found.degrees_of_freedom == 3
    assert found == pytest.approx((50, 68.0414, 3, -166.5380, 266.5380, 0.5157), abs=FOUR)


@pytest.fixture(scope="module")
def random_users() -> pd.DataFrame:
    """300 rows from 120 users, with uneven spread, for the formulas written out below."""
    rng = np.random.default_rng(7)
    user = rng.integers(0, 120, 300)
    free = user % 2
    x = rng.normal(size=300)
    noise = rng.normal(size=120)[user] + rng.normal(size=300) * (1 + free)
    city = np.array(["B", "G", "H", "M"])[rng.integers(0, 4, 120)[user]]
    return pd.DataFrame(
        {"y": 1 + free + x + noise, "free": free, "x": x, "city": city, "user": user}
    )


def written_out(table: pd.DataFrame, outcome: str, terms: list[str], method: str):
    """Coefficients and their covariance from the matrix formulas, without statsmodels."""
    y = table[outcome].to_numpy(float)
    parts = [np.ones(len(table))]
    for term in terms:
        if term == "city":
            parts += [(table["city"] == name).to_numpy(float) for name in "GHM"]
        else:
            parts.append(table[term].to_numpy(float))
    x = np.column_stack(parts)
    inverse = np.linalg.inv(x.T @ x)
    b = inverse @ x.T @ y
    e = y - x @ b
    n, k = x.shape
    if method == "classic":
        return b, inverse * (e @ e) / (n - k), n, k
    if method == "HC2":
        leverage = np.einsum("ij,jk,ik->i", x, inverse, x)
        return b, inverse @ (x.T * (e**2 / (1 - leverage))) @ x @ inverse, n, k
    scores = pd.DataFrame(x * e[:, None]).groupby(table["user"].to_numpy()).sum().to_numpy()
    groups = len(scores)
    correction = groups / (groups - 1) * (n - 1) / (n - k)
    return b, correction * inverse @ scores.T @ scores @ inverse, n, k


@pytest.mark.parametrize("cluster", [None, "user"])
def test_regression_matches_the_written_out_formula(random_users, cluster):
    b, covariance, n, k = written_out(random_users, "y", ["free", "x", "city"], cluster or "HC2")
    df = n - k if cluster is None else random_users["user"].nunique() - 1
    error = np.sqrt(covariance[1, 1])
    half = stats.t.ppf(0.975, df) * error
    p = 2 * stats.t.sf(abs(b[1] / error), df)
    found = regress(random_users, "y", "free", ["x", "city"], cluster)
    assert found == pytest.approx((b[1], error, df, b[1] - half, b[1] + half, p), rel=1e-9)


def test_repeating_every_order_does_not_shrink_the_clustered_error(random_users):
    """Ten copies of each order are not ten times the evidence."""
    copies = pd.concat([random_users] * 10, ignore_index=True)
    once, ten = (regress(t, "y", "free", [], cluster="user") for t in (random_users, copies))
    n = len(random_users)
    correction = np.sqrt((10 * n - 1) / (10 * n - 2) * (n - 2) / (n - 1))
    assert ten.standard_error == pytest.approx(once.standard_error * correction, rel=1e-9)
    ordinary = [regress(t, "y", "free", []).standard_error for t in (random_users, copies)]
    assert ordinary[1] / ordinary[0] == pytest.approx(1 / np.sqrt(10), rel=0.01)


def test_regression_is_empty_when_it_has_no_answer(random_users):
    repeated = random_users.assign(copy=2 * random_users["x"] + 1)
    assert is_empty(regress(repeated, "y", "free", ["x", "copy"]))
    assert is_empty(regress(random_users.assign(same=1), "y", "free", ["same"]))
    one_orderer = random_users[(random_users["free"] == 0) | (random_users["user"] == 1)]
    assert (one_orderer["free"] == 1).sum() > 1
    assert is_empty(regress(one_orderer, "y", "free", [], cluster="user"))
    assert is_empty(regress(random_users[random_users["free"] == 0], "y", "free", []))
    assert is_empty(regress(random_users[:0], "y", "free", [], cluster="user"))
    one_missing = random_users.assign(y=random_users["y"].where(random_users.index > 0))
    assert is_empty(regress(one_missing, "y", "free", ["x"]))


def test_clustered_regression_is_empty_with_as_many_rows_as_coefficients():
    """Its small-sample correction divides by rows minus coefficients, which is zero here."""
    table = table_of([1.0, 4.0], [2.0, 7.0]).assign(who=range(4), x=[1, 5, 2, 9], z=[3, 1, 1, 4])
    assert regress(table, "y", "free", ["x", "z"], cluster="who") is EMPTY


def test_hc2_is_empty_if_one_row_fixes_a_coefficient():
    """The only user of a city has a leverage of 1, so HC2 divides by zero."""
    table = table_of([1, 2, 4, 9], [0, 0, 3, 5]).assign(city=list("AABAABAC"))
    assert is_empty(regress(table, "y", "free", ["city"]))


# --- Joint test ------------------------------------------------------------------------------


def city_example() -> pd.DataFrame:
    """Free users: 1 of 4 in A, 2 of 3 in B and 4 of 5 in C."""
    free = [1, 0, 0, 0, 1, 1, 0, 1, 1, 1, 1, 0]
    return pd.DataFrame({"free": free, "city": list("AAAABBBCCCCC")})


@pytest.mark.parametrize(("robust", "f", "p"), [(True, 1.5, 0.2740), (False, 1.4211, 0.2908)])
def test_joint_test_by_hand(robust, f, p):
    found = joint_test(city_example(), "free", ["city"], robust=robust)
    assert found == pytest.approx((f, 2, 9, p), abs=FOUR)


@pytest.mark.parametrize("robust", [True, False])
def test_joint_test_matches_the_written_out_formula(random_users, robust):
    method = "HC2" if robust else "classic"
    b, covariance, n, k = written_out(random_users, "free", ["x", "city"], method)
    f = b[1:] @ np.linalg.solve(covariance[1:, 1:], b[1:]) / (k - 1)
    found = joint_test(random_users, "free", ["x", "city"], robust=robust)
    assert found == pytest.approx((f, k - 1, n - k, stats.f.sf(f, k - 1, n - k)), rel=1e-9)


@pytest.mark.parametrize("robust", [True, False])
def test_joint_test_is_empty_if_variables_repeat_each_other(random_users, robust):
    repeated = random_users.assign(copy=random_users["x"])
    assert np.isnan(list(joint_test(repeated, "free", ["x", "copy"], robust=robust))).all()


@pytest.mark.parametrize("robust", [True, False])
def test_joint_test_is_empty_if_one_user_fixes_a_coefficient(robust):
    """The only user in city D has a leverage of 1."""
    table = pd.concat([city_example(), pd.DataFrame({"free": [1], "city": ["D"]})])
    assert np.isnan(joint_test(table, "free", ["city"], robust=robust)).all()


# --- Counts, shares and Holm -------------------------------------------------------------------


def test_two_proportions_by_hand():
    assert two_proportion_p(2, 3, 1, 3) == pytest.approx(0.4142, abs=FOUR)
    assert np.isnan(two_proportion_p(0, 3, 0, 3))
    assert np.isnan(two_proportion_p(3, 3, 3, 3))
    # The same count in groups of another size is not "nobody", and one person is enough.
    assert two_proportion_p(50, 1000, 50, 500) == pytest.approx(0.0002526, abs=5e-8)
    assert two_proportion_p(1, 40, 0, 30) == pytest.approx(0.3831, abs=FOUR)


@pytest.mark.parametrize(
    "counts",
    [
        *[(0, 0, 1, 3), (1, 3, 0, 0), (0, 0, 0, 0)],  # a group without users
        *[(5, 3, 1, 3), (1, 3, 5, 3), (4, 3, 3, 3)],  # more people than there are in both groups
        *[(-1, 3, 0, 3), (np.nan, 3, 1, 3), (1, 3, np.nan, 3)],
    ],
)
def test_two_proportions_without_a_meaning_have_no_p_value(counts):
    # The caller adds up one 0 or 1 for each customer, so there are never more orderers than
    # users. The function does not check this: other impossible counts can give a number.
    with np.errstate(divide="ignore", invalid="ignore"):  # NumPy warns of 0 / 0
        assert np.isnan(two_proportion_p(*counts))


def test_chi_square():
    # Equal split: (60 - 50)^2 / 50 * 2 = 4 on 1 degree of freedom.
    assert chi_square_p(np.array([60, 40])) == pytest.approx(0.0455, abs=FOUR)
    # Two groups by two cities: 100 * (30 * 30 - 20 * 20)^2 / 50^4 = 4, with no correction.
    assert chi_square_p(np.array([[30, 20], [20, 30]])) == pytest.approx(0.0455, abs=FOUR)
    assert np.isnan(chi_square_p(np.array([[30], [20]])))  # one city: nothing to compare
    with np.errstate(invalid="ignore"):  # NumPy warns of 0 / 0
        assert np.isnan(chi_square_p(np.array([0, 0])))  # nobody in either group


def test_standardised_difference_by_hand():
    assert standardised_difference(FREE, CONTROL) == pytest.approx(0.5345, abs=FOUR)
    assert np.isnan(standardised_difference(np.ones(3), np.ones(3)))
    assert np.isnan(standardised_difference(np.full(3, 2.0), np.ones(3)))  # not infinite


def test_holm_by_hand():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.03, 0.01, 0.04]) == pytest.approx([0.06, 0.03, 0.06])  # order does not matter
    assert holm([0.9, 0.8, 0.7]) == [1, 1, 1]


def test_holm_counts_a_missing_p_value_as_a_test():
    found = holm([0.01, np.nan, 0.02])
    assert found[0] == pytest.approx(0.03)
    assert np.isnan(found[1])
    assert found[2] == pytest.approx(0.04)


# --- Bootstrap ------------------------------------------------------------------------------------


def test_resampling_draws_whole_users():
    """Two measures of one user move together, and a draw has as many users as the data."""
    values = np.array([[1, 10, 1], [2, 20, 1], [4, 40, 1]])
    totals = resample_totals(values, 500, np.random.default_rng(3))
    assert totals.shape == (500, 3)
    assert (totals[:, 1] == 10 * totals[:, 0]).all()
    assert (totals[:, 2] == 3).all()
    assert (totals[:, 0].min(), totals[:, 0].max()) == (3, 12)  # users are drawn with repeats
    # Mean 3 * 7/3, and variance 3 * the variance of one pick.
    assert totals[:, 0].mean() == pytest.approx(7, abs=0.3)
    assert totals[:, 0].var() == pytest.approx(3 * np.var([1, 2, 4]), rel=0.2)


def test_resampling_repeats_with_the_same_seed():
    values = np.arange(12.0).reshape(6, 2)
    first, second, other = (
        resample_totals(values, 50, np.random.default_rng(seed)) for seed in (5, 5, 6)
    )
    assert (first == second).all()
    assert (first != other).any()


def test_ratio_intervals_take_the_middle_95_percent():
    control = np.full(1001, 2.0)
    free = 2 + np.arange(1001) / 1000
    found = ratio_intervals(free, np.ones(1001), control, np.ones(1001))
    # Free runs evenly from 2 to 3: a difference of 0 to 1 and a lift of 0% to 50%.
    assert found == pytest.approx((0.025, 0.975, 1.25, 48.75))


def test_ratio_intervals_are_empty_if_any_draw_has_no_answer():
    ones, one_zero = np.ones(100), np.r_[0.0, np.ones(99)]
    no_orders = ratio_intervals(ones, one_zero, ones, ones)
    assert np.isnan(list(no_orders)).all()
    zero_control = ratio_intervals(ones, ones, one_zero, ones)
    assert not np.isnan(zero_control[:2]).any()
    assert np.isnan(zero_control[2:]).all()
    assert np.isnan(ratio_intervals(ones, ones, -ones, ones)[2:]).all()


def test_lift_change_is_early_minus_late_in_points():
    free_early, control_early = np.full(10, 3.0), np.full(10, 2.0)  # lift 50%
    free_late, control_late = np.full(10, 1.1), np.full(10, 1.0)  # lift 10%
    found = lift_change_interval(free_early, control_early, free_late, control_late)
    assert found == pytest.approx((40, 40))
    no_late = np.r_[0.0, control_late[1:]]
    no_early = np.r_[0.0, control_early[1:]]
    assert np.isnan(lift_change_interval(free_early, control_early, free_late, no_late)).all()
    assert np.isnan(lift_change_interval(free_early, no_early, free_late, control_late)).all()


def test_an_empty_estimate_has_no_numbers():
    assert is_empty(EMPTY)
