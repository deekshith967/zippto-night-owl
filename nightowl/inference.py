"""Statistics for the experiment (Part 4 of the M4 plan).

Arrays and tables go in, numbers come out. Nothing here knows about orders, files
or rupees. Every difference is free delivery minus control.

A result that cannot be calculated is missing (NaN), never zero.
"""

from typing import NamedTuple

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest

from nightowl.uncertainty import middle_95

LEVEL = 0.95
MISSING = float("nan")
NO_INTERVAL = (MISSING, MISSING)
# A standard error this small beside the difference is a rounding error, not a spread.
NO_SPREAD = 1e-12
# A row with this leverage fixes a coefficient on its own, and HC2 would divide by zero.
FULL_LEVERAGE = 1 - 1e-9


class Estimate(NamedTuple):
    """A difference with its 95% interval and two-sided p-value. Any part may be missing."""

    difference: float
    standard_error: float
    degrees_of_freedom: float
    low: float
    high: float
    p_value: float


class JointTest(NamedTuple):
    """An F test of several coefficients at once. Empty if it cannot be calculated."""

    statistic: float
    df_terms: float
    df_residual: float
    p_value: float


class RatioIntervals(NamedTuple):
    """Bootstrap 95% intervals of a difference and of a % lift. Either may be missing."""

    difference_low: float
    difference_high: float
    lift_low: float
    lift_high: float


EMPTY = Estimate(*[MISSING] * 6)
EMPTY_TEST = JointTest(*[MISSING] * 4)


# --- Averages of users ------------------------------------------------------------


def welch(free: np.ndarray, control: np.ndarray) -> Estimate:
    """Compare two averages without assuming that both groups vary equally."""
    parts = [_variance_of_mean(group) for group in (free, control)]
    total = sum(parts)
    difference = float(np.mean(free) - np.mean(control))
    if total == 0:
        return _estimate(difference, 0.0, MISSING)
    freedom = total**2 / sum(
        part**2 / (len(group) - 1) for part, group in zip(parts, (free, control), strict=True)
    )
    return _estimate(difference, float(np.sqrt(total)), float(freedom))


def mean_interval(values: np.ndarray) -> tuple[float, float]:
    """The 95% t interval of one group's own average."""
    standard_error = float(np.sqrt(_variance_of_mean(values)))
    found = _estimate(float(np.mean(values)), standard_error, len(values) - 1)
    return found.low, found.high


def standardised_difference(free: np.ndarray, control: np.ndarray) -> float:
    """The difference in units of the typical spread between users."""
    spread = np.sqrt((np.var(free, ddof=1) + np.var(control, ddof=1)) / 2)
    return float((np.mean(free) - np.mean(control)) / spread) if spread > 0 else MISSING


def _variance_of_mean(values: np.ndarray) -> float:
    if len(values) < 2:
        raise ValueError("each group needs at least two users")
    return float(np.var(values, ddof=1) / len(values))


def _estimate(difference: float, standard_error: float, freedom: float) -> Estimate:
    """The t interval and p-value. Without any spread there is neither."""
    if not standard_error > NO_SPREAD * max(1.0, abs(difference)):
        return Estimate(difference, standard_error, MISSING, *NO_INTERVAL, MISSING)
    half = stats.t.ppf((1 + LEVEL) / 2, freedom) * standard_error
    p_value = 2 * stats.t.sf(abs(difference) / standard_error, freedom)
    return Estimate(
        difference,
        standard_error,
        freedom,
        float(difference - half),
        float(difference + half),
        float(p_value),
    )


# --- Regression ---------------------------------------------------------------------


def regress(
    table: pd.DataFrame,
    outcome: str,
    treatment: str,
    covariates: list[str],
    cluster: str | None = None,
) -> Estimate:
    """The effect of `treatment` (1 or 0) on `outcome`, by ordinary least squares.

    Without `cluster` each row is one independent user, and the errors are HC2. With
    `cluster`, rows that share its value belong together, and the degrees of freedom are
    the number of clusters minus one.
    """
    unit = table[cluster] if cluster else pd.Series(table.index, index=table.index)
    units = unit.groupby(table[treatment]).nunique()
    x = _design(table, [treatment, *covariates])
    if len(units) < 2 or units.min() < 2 or not _solvable(x):
        return EMPTY
    if cluster is None and _leverage(x).max() > FULL_LEVERAGE:
        return EMPTY

    model = sm.OLS(table[outcome].to_numpy(float), x)
    if cluster is None:
        fit = model.fit(cov_type="HC2", use_t=True)
        freedom = fit.df_resid
    else:
        codes = pd.factorize(table[cluster])[0]
        fit = model.fit(cov_type="cluster", cov_kwds={"groups": codes}, use_t=True)
        freedom = fit.df_resid_inference
    difference, standard_error = float(fit.params[1]), float(fit.bse[1])
    if not np.isfinite([difference, standard_error]).all():
        return EMPTY
    return _estimate(difference, standard_error, float(freedom))


def joint_test(
    table: pd.DataFrame, treatment: str, covariates: list[str], *, robust: bool
) -> JointTest:
    """Do the baseline variables, taken together, predict who is in which group?

    robust=True is a Wald test with HC2 errors. robust=False is the classic F test.
    """
    x = _design(table, covariates)
    if x.shape[1] < 2 or not _solvable(x) or _leverage(x).max() > FULL_LEVERAGE:
        return EMPTY_TEST
    model = sm.OLS(table[treatment].to_numpy(float), x)
    if robust:
        every_term = np.eye(x.shape[1])[1:]
        fit = model.fit(cov_type="HC2", use_t=True)
        test = fit.wald_test(every_term, use_f=True, scalar=True)
        found = (test.statistic, test.df_num, test.df_denom, test.pvalue)
    else:
        fit = model.fit()
        found = (fit.fvalue, fit.df_model, fit.df_resid, fit.f_pvalue)
    return JointTest(*map(float, found)) if np.isfinite(found).all() else EMPTY_TEST


def _design(table: pd.DataFrame, terms: list[str]) -> np.ndarray:
    """A column of ones, then the terms. Text becomes one 0/1 column for each value but the first.

    Values are in alphabetical order, so Bengaluru is the city the others are compared with.
    """
    columns = pd.get_dummies(table[terms], drop_first=True, dtype=float)
    return np.column_stack([np.ones(len(table)), columns.to_numpy(float)])


def _solvable(x: np.ndarray) -> bool:
    """False if one column can be worked out from the others, or if no freedom is left."""
    rows, columns = x.shape
    return rows > columns and np.linalg.matrix_rank(x) == columns


def _leverage(x: np.ndarray) -> np.ndarray:
    """How strongly each row pulls the fit towards itself, from 0 to 1."""
    q, _ = np.linalg.qr(x)
    return (q**2).sum(axis=1)


# --- Counts and shares ----------------------------------------------------------------


def two_proportion_p(
    free_count: int, free_users: int, control_count: int, control_users: int
) -> float:
    """Two-proportion z test. Missing if everyone or no one did it."""
    if free_count + control_count in (0, free_users + control_users):
        return MISSING
    _, p_value = proportions_ztest([free_count, control_count], [free_users, control_users])
    return float(p_value)


def chi_square_p(counts: np.ndarray) -> float:
    """One row of counts: against an equal split. A table: are rows and columns unrelated?"""
    if counts.ndim == 1:
        return float(stats.chisquare(counts).pvalue)
    if min(counts.shape) < 2:
        return MISSING
    return float(stats.chi2_contingency(counts, correction=False).pvalue)


def holm(p_values: list[float]) -> list[float]:
    """Holm's correction, in the order given.

    A missing p-value still counts as one of the tests, so the others get no easier.
    """
    missing = np.isnan(p_values)
    corrected = multipletests(np.where(missing, 1.0, p_values), method="holm")[1]
    return [float(p) for p in np.where(missing, MISSING, corrected)]


# --- Bootstrap --------------------------------------------------------------------------


def resample_totals(values: np.ndarray, draws: int, rng: np.random.Generator) -> np.ndarray:
    """Totals of each measure (columns) in each resample (rows).

    `values` has one row for each user. Each resample draws as many users as there are, with
    repeats, so everything about one user stays together. Counting how often each user was
    drawn, then multiplying, gives the same totals as copying rows, and is faster.
    """
    users = len(values)
    measures = values.astype(float)
    totals = np.empty((draws, values.shape[1]))
    for draw in range(draws):
        times_drawn = np.bincount(rng.integers(0, users, users), minlength=users)
        totals[draw] = times_drawn @ measures
    return totals


def ratio_intervals(
    free_num: np.ndarray, free_den: np.ndarray, control_num: np.ndarray, control_den: np.ndarray
) -> RatioIntervals:
    """Intervals of one ratio, from its totals in each resample.

    No resample is skipped. If any has nothing to divide by, both intervals are empty. If
    the control value is zero or less in any, the lift has no meaning and is empty.
    """
    if (free_den == 0).any() or (control_den == 0).any():
        return RatioIntervals(*NO_INTERVAL, *NO_INTERVAL)
    free, control = free_num / free_den, control_num / control_den
    lift = NO_INTERVAL if (control <= 0).any() else middle_95(100 * (free / control - 1))
    return RatioIntervals(*middle_95(free - control), *lift)


def lift_change_interval(
    free_early: np.ndarray,
    control_early: np.ndarray,
    free_late: np.ndarray,
    control_late: np.ndarray,
) -> tuple[float, float]:
    """Early % lift minus late % lift, in points.

    Each array holds orders per user, one value for each resample.
    """
    if (control_early <= 0).any() or (control_late <= 0).any():
        return NO_INTERVAL
    return middle_95(100 * (free_early / control_early - free_late / control_late))
