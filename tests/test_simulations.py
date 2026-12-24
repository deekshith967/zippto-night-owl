"""The experiment's methods on thousands of made-up datasets whose true answer is known.

No real data is read. Seeds and limits were fixed before the first run. Two standard errors
of a share near 95% over 2,000 datasets are 1 point, so the limits leave 1.5 points.

Nothing is dropped: a dataset without an interval counts as not holding the truth.
"""

import os
from collections.abc import Callable, Iterator
from concurrent.futures import ProcessPoolExecutor
from typing import NamedTuple

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from nightowl.experiment import WEEK_COLUMNS, calculate_experiment
from nightowl.inference import ratio_intervals, regress, resample_totals, welch

SEED = 20261224
DATASETS = 2_000
DRAWS = 999
PARTS = 16
PROCESSES = 8  # more would fill the memory of a 16 GB computer
COVERS = (0.935, 0.965)
FALSE_ALARMS = (0.035, 0.065)
CITIES = ["Bengaluru", "Gurugram", "Hyderabad", "Mumbai"]


@pytest.fixture(scope="module")
def simulate() -> Iterator[Callable[..., np.ndarray]]:
    """A function that gives one row for each dataset. All tests share the same processes.

    The work is always split into 16 parts, each with its own seed, so the number of
    processes cannot change a result.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("OPENBLAS_NUM_THREADS", "1")  # one thread for each process
        with ProcessPoolExecutor(min(PROCESSES, os.cpu_count() or 1)) as pool:

            def run(work: Callable[..., list], datasets: int, *settings) -> np.ndarray:
                jobs = [([SEED, part], datasets // PARTS, *settings) for part in range(PARTS)]
                parts = list(pool.map(work, *zip(*jobs, strict=True)))
                return np.array([row for part in parts for row in part], dtype=float)

            yield run


def held(ends: np.ndarray, truth: float) -> np.ndarray:
    """For each interval (low, high): does it hold the truth? An empty one does not."""
    return (ends[..., 0] <= truth) & (truth <= ends[..., 1])


def is_empty(ends: np.ndarray) -> np.ndarray:
    return np.isnan(ends).any(axis=-1)


# --- Average order value: three intervals for the same difference ---------------------


class Side(NamedTuple):
    """One group in case B of Part 4 of the plan, unless `users` or `share` is changed."""

    users: int
    aov: float
    mean_orders: float
    share: float = 0.21  # who order at all


CASE_B = (Side(21_000, 485.0, 3.15), Side(21_000, 500.0, 3.0))
SPARSE = (Side(25, 485.0, 3.15), Side(25, 500.0, 3.0))


def made_up_orders(side: Side, rng: np.random.Generator) -> tuple[np.ndarray, pd.DataFrame]:
    """Orders and GMV of every user, and the same orders one by one.

    A user's orders are alike, and people who order more often also spend a little more.
    """
    counts = np.arange(1, 13)
    chances = stats.poisson.pmf(counts, side.mean_orders)
    chances = chances / chances.sum()
    base = side.aov * (chances * counts).sum() / (chances * counts * counts**0.05).sum()
    orders = rng.choice(counts, side.users, p=chances) * (rng.random(side.users) < side.share)
    user = np.repeat(np.arange(side.users), orders)
    of_the_user = rng.normal(0, 0.45 * np.sqrt(0.3), side.users)[user]
    of_the_order = rng.normal(0, 0.45 * np.sqrt(0.7), len(user))
    gmv = base * orders[user] ** 0.05 * np.exp(of_the_user + of_the_order - 0.45**2 / 2)
    per_user = np.column_stack([np.bincount(user, gmv, side.users), orders])
    return per_user, pd.DataFrame({"user": user, "gmv": gmv})


def aov_intervals(seed: list[int], datasets: int, free: Side, control: Side) -> list[list]:
    """The clustered, bootstrap and independent-orders intervals of each dataset."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(datasets):
        totals, orders = zip(*(made_up_orders(side, rng) for side in (free, control)), strict=True)
        table = pd.concat(
            [orders[0].assign(free=1), orders[1].assign(free=0, user=orders[1]["user"] + 10**6)]
        )
        clustered = regress(table, "gmv", "free", [], cluster="user")
        draws = [resample_totals(group, DRAWS, rng) for group in totals]
        bootstrap = ratio_intervals(*draws[0].T, *draws[1].T)
        independent = (np.nan, np.nan)
        if min(map(len, orders)) > 1:
            found = welch(*(group["gmv"].to_numpy() for group in orders))
            independent = (found.low, found.high)
        rows.append(
            [
                (clustered.low, clustered.high),
                (bootstrap.difference_low, bootstrap.difference_high),
                independent,
            ]
        )
    return rows


def test_aov_intervals_hold_the_truth_95_percent_of_the_time(simulate):
    ends = simulate(aov_intervals, DATASETS, *CASE_B)
    assert is_empty(ends).sum(axis=0).tolist() == [0, 0, 0]
    clustered, bootstrap, independent = held(ends, truth=-15.0).mean(axis=0)
    assert COVERS[0] <= clustered <= COVERS[1]
    assert COVERS[0] <= bootstrap <= COVERS[1]
    assert independent < 0.90  # orders of one user are not independent


def test_empty_intervals_are_counted_and_not_dropped(simulate):
    """Twenty-five users a side: often a resample, or a whole group, has no orders."""
    ends = simulate(aov_intervals, 320, *SPARSE)
    assert len(ends) == 320
    empty = is_empty(ends)[:, :2]
    assert (empty.sum(axis=0) > 0).all()
    holds = held(ends, truth=-15.0)[:, :2]
    assert not holds[empty].any()
    for method in range(2):
        with_all = holds[:, method].mean()
        without_the_empty = holds[~empty[:, method], method].mean()
        assert with_all < without_the_empty


# --- The whole analysis ---------------------------------------------------------------


class Truth(NamedTuple):
    """What is built into a made-up experiment. An effect is in orders per assigned user."""

    users: int = 1_500  # in each group
    early: float = 0.0  # effect in weeks 9 to 12
    late: float = 0.0  # effect in weeks 13 to 16
    imbalance: bool = False  # free delivery gets more users from the cities that order less


def made_up_experiment(truth: Truth, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    """A user table and night orders like those of the project. About 80% never order."""
    alike, tilted = [0.25] * 4, [0.15, 0.35, 0.35, 0.15]
    shares = (tilted if truth.imbalance else alike, alike)
    city = np.concatenate([rng.choice(CITIES, truth.users, p=share) for share in shares])
    free = np.repeat([1, 0], truth.users)
    everyone = len(free)
    orders_at_all = rng.random(everyone) < np.where(
        np.isin(city, ["Bengaluru", "Mumbai"]), 0.3, 0.1
    )
    # The effect is extra orders, equally likely for any free delivery user in any city.
    extra = np.repeat([truth.early / 4, truth.late / 4], 4) * free[:, None]
    weekly = rng.poisson(0.4 * orders_at_all[:, None] + extra)
    orders = weekly.sum(axis=1)

    user = np.repeat(np.arange(everyone), orders)
    gmv = 480 * np.exp(rng.normal(0, 0.25, everyone)[user] + rng.normal(0, 0.4, len(user)))
    night_gmv = np.bincount(user, gmv, everyone)
    earned = np.bincount(user, 0.22 * gmv - 55, everyone)
    refunds = night_gmv * (rng.random(everyone) < 0.03)
    day = rng.poisson(3, everyone) * 97.0
    pre_orders = rng.poisson(3.4, everyone)
    ids = np.array([f"user {number:05d}" for number in range(everyone)])
    users = pd.DataFrame(
        {
            "customer_id": ids,
            "experiment_group": np.where(free == 1, "free_delivery", "control"),
            "city": city,
            "tenure_days": rng.integers(30, 480, everyone),
            "pre_orders": pre_orders,
            "any_pre_order": (pre_orders > 0).astype(int),
            "pre_gmv": pre_orders * rng.lognormal(6.3, 0.4, everyone),
            "night_orders": orders,
            "any_night_order": (orders > 0).astype(int),
            "night_gmv": night_gmv,
            "night_contribution": earned,
            "night_contribution_after_22pct_refunds": earned - 0.22 * refunds,
            "night_contribution_after_100pct_refunds": earned - refunds,
            "all_contribution": earned + day,
            "night_orders_placed": orders + rng.binomial(orders, 0.04),
            **dict(zip(WEEK_COLUMNS, weekly.T, strict=True)),
        }
    )
    night = pd.DataFrame(
        {
            "order_id": np.arange(len(user)),
            "customer_id": ids[user],
            "gmv": gmv,
            "delivery_fee": np.where(free[user] == 1, 0.0, 25.0),
        }
    )
    return users, night


TESTED = [
    "night_orders_per_user",
    "night_order_incidence",
    "night_contribution_per_user",
    "night_gmv_per_order",
]


def analyse(truth: Truth, rng: np.random.Generator, draws: int) -> dict[str, pd.DataFrame]:
    return calculate_experiment(*made_up_experiment(truth, rng), 0.0, draws=draws)


def false_claims(seed: list[int], datasets: int) -> list[list[bool]]:
    """No effect at all. For each dataset: which tests fire, which intervals hold zero, and
    whether the finished analysis claims anything."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(datasets):
        tables = analyse(Truth(), rng, draws=1)
        effects = tables["effects"].set_index("metric")
        tested, fade = effects.loc[TESTED], tables["novelty"].iloc[0]
        p_values = [*tested["p_value"], tested["adjusted_p"].iloc[0], fade["p_value"]]
        lows = [*tested["low"], tested["adjusted_low"].iloc[0], fade["low"]]
        highs = [*tested["high"], tested["adjusted_high"].iloc[0], fade["high"]]
        claims = effects["conclusion"].isin(["raised", "lowered", "higher", "lower"])
        rows.append(
            [
                *(p < 0.05 for p in p_values),
                *(low <= 0 <= high for low, high in zip(lows, highs, strict=True)),
                claims[TESTED].any(),
            ]
        )
    return rows


def test_without_an_effect_five_percent_of_tests_fire(simulate):
    shares = simulate(false_claims, DATASETS).mean(axis=0)
    fired, holds, any_claim = shares[:6], shares[6:12], shares[12]
    assert ((fired >= FALSE_ALARMS[0]) & (fired <= FALSE_ALARMS[1])).all(), fired
    assert ((holds >= COVERS[0]) & (holds <= COVERS[1])).all(), holds
    # The four planned claims together: the primary goes first, and Holm corrects the rest.
    assert any_claim <= FALSE_ALARMS[1]


def lift_intervals(seed: list[int], datasets: int, truth: Truth) -> list[tuple[float, float]]:
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(datasets):
        users, _ = made_up_experiment(truth, rng)
        draws = [
            resample_totals(group[["night_orders", "any_night_order"]].to_numpy(), DRAWS, rng)
            for _, group in users.assign(any_night_order=1).groupby("experiment_group", sort=False)
        ]
        found = ratio_intervals(*draws[0].T, *draws[1].T)
        rows.append((found.lift_low, found.lift_high))
    return rows


def test_bootstrap_lift_holds_the_truth_95_percent_of_the_time(simulate):
    """0.2 of users order 3.2 times each: 0.64 orders per user, plus 0.096, is a lift of 15%."""
    ends = simulate(lift_intervals, DATASETS, Truth(early=0.048, late=0.048))
    assert is_empty(ends).sum() == 0
    assert COVERS[0] <= held(ends, truth=15.0).mean() <= COVERS[1]


# --- Planted effects are found --------------------------------------------------------


def estimates(seed: list[int], datasets: int, truth: Truth) -> list[list[float]]:
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(datasets):
        tables = analyse(truth, rng, draws=1)
        primary = tables["effects"].set_index("metric").loc["night_orders_per_user"]
        rows.append(
            [
                primary["difference"],
                primary["adjusted_difference"],
                tables["novelty"]["difference"].iloc[0],
            ]
        )
    return rows


@pytest.mark.parametrize(
    ("truth", "unadjusted_is_right"),
    [
        (Truth(early=0.05, late=0.05), True),
        (Truth(early=0.12, late=0.02), True),
        # Orders by city: 0.96 or 0.32 per user. The tilt alone moves the average by -0.128.
        (Truth(early=0.05, late=0.05, imbalance=True), False),
    ],
)
def test_planted_effects_are_recovered_on_average(simulate, truth, unadjusted_is_right):
    found = simulate(estimates, 320, truth)
    planted = truth.early + truth.late
    expected = np.array([planted, planted, truth.early - truth.late])
    error = found.std(axis=0, ddof=1) / np.sqrt(len(found))
    is_right = np.abs(found.mean(axis=0) - expected) < 4 * error
    assert is_right.tolist() == [unadjusted_is_right, True, True]


def test_one_full_size_run_words_the_planted_effects():
    """A lift and a fade, 21,000 users a side, through to the conclusions."""
    truth = Truth(users=21_000, early=0.12, late=0.03)
    tables = analyse(truth, np.random.default_rng([SEED, 1]), draws=500)
    primary = tables["effects"].set_index("metric").loc["night_orders_per_user"]
    assert primary["low"] <= 0.15 <= primary["high"]
    assert primary["conclusion"] == "raised"
    assert primary["lift_low"] <= 100 * 0.15 / 0.64 <= primary["lift_high"]
    fade = tables["novelty"].iloc[0]
    assert fade["low"] <= 0.09 <= fade["high"]
    assert fade["conclusion"] == "shrank"


def test_an_effect_hidden_by_the_city_mix_is_reported_as_unsettled():
    truth = Truth(users=21_000, early=0.064, late=0.064, imbalance=True)
    tables = analyse(truth, np.random.default_rng([SEED, 2]), draws=50)
    primary = tables["effects"].set_index("metric").loc["night_orders_per_user"]
    assert primary["low"] < 0 < primary["high"]
    assert primary["adjusted_low"] <= 0.128 <= primary["adjusted_high"]
    assert primary["adjusted_low"] > 0
    assert primary["conclusion"] == "unsettled"
    city = tables["balance"].set_index("variable").loc["city", "p_value"]
    assert city < 0.001  # and the balance table shows why
