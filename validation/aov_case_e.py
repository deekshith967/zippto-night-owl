"""Case E in Part 4 of the M4 plan: how often two AOV intervals hold the true difference.

NO REAL DATA IS READ OR HELD. Every setting is invented, and the money scale is arbitrary.

Case E is a stress test. It is not part of the rule for choosing AOV's primary interval, and its
extra seeds were run after that choice. METHOD_CHOICE in aov_cases.py gives the order of events.

Each repetition makes up two groups with the same true AOV, builds a 95% interval in
two ways, and records whether each holds the true difference, which is zero:

  clustered  regression of order value on group, errors clustered by user
  bootstrap  resampling of whole users, middle 95% of the draws

Run:     python validation/aov_case_e.py        (about two minutes on 16 processors)
Writes:  validation/aov_case_e.json, with the settings, seeds and counts

Nothing is dropped. If an interval cannot be calculated, because a group or any
bootstrap draw has no orders, the repetition still counts, as not holding the truth,
and the number of such repetitions is reported.
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

import numpy as np
import scipy
from scipy import stats

USERS = 300  # in each group
SHARE_ORDERING = 0.25
MOST_ORDERS = 60
ORDERS_POWER = 1.6  # the chance of k orders falls as k to the power -1.6
LOG_VALUE_SD = 1.2  # very skewed order values
SAME_USER_SHARE = 0.5  # share of that spread (as a variance) that is fixed for each user
COUNT_VALUE_LINK = 0.25  # users with more orders also place larger ones
TRUE_AOV = 500.0  # in both groups. An arbitrary money scale: it cannot change coverage

REPETITIONS = 3008  # for each seed
DRAWS = 999
PROCESSES = 16

# The third number of a seed is the part. The first two seeds come from the runs of all six
# cases, which split the work into 16 parts; case E was number 4. The other eight were added
# because those two differed by more than chance usually gives.
CASE_NUMBER = 4
PARTS = {2026: 16, 4711: 16, **dict.fromkeys(range(11, 19), 1)}


class Group(NamedTuple):
    """One number for each user who ordered."""

    orders: np.ndarray
    gmv: np.ndarray


def order_count_chances() -> np.ndarray:
    counts = np.arange(1, MOST_ORDERS + 1)
    weights = counts**-ORDERS_POWER
    return np.r_[1 - SHARE_ORDERING, SHARE_ORDERING * weights / weights.sum()]


def base_value(chances: np.ndarray) -> float:
    """The order value of a one-order user that makes the group's AOV equal TRUE_AOV."""
    counts = np.arange(len(chances))
    link = np.exp(COUNT_VALUE_LINK * np.log(np.maximum(counts, 1)))
    return TRUE_AOV / ((chances * counts * link).sum() / (chances * counts).sum())


def make_group(chances: np.ndarray, base: float, rng: np.random.Generator) -> Group:
    orders = rng.choice(len(chances), USERS, p=chances)
    orders = orders[orders > 0]
    user = np.repeat(np.arange(len(orders)), orders)
    variance = LOG_VALUE_SD**2
    user_part = rng.normal(0, np.sqrt(variance * SAME_USER_SHARE), len(orders))
    order_part = rng.normal(0, np.sqrt(variance * (1 - SAME_USER_SHARE)), len(user))
    log_value = COUNT_VALUE_LINK * np.log(orders[user]) + user_part[user] + order_part
    value = base * np.exp(log_value - variance / 2)
    return Group(orders.astype(float), np.bincount(user, value, len(orders)))


def clustered_interval(free: Group, control: Group) -> tuple[float, float] | None:
    """The interval statsmodels gives with cov_type="cluster" and use_t=True."""
    if min(len(free.orders), len(control.orders)) < 2:
        return None
    aov = [group.gmv.sum() / group.orders.sum() for group in (free, control)]
    variance = sum(
        ((group.gmv - mean * group.orders) ** 2).sum() / group.orders.sum() ** 2
        for group, mean in zip((free, control), aov, strict=True)
    )
    clusters = len(free.orders) + len(control.orders)
    rows = free.orders.sum() + control.orders.sum()
    error = np.sqrt(variance * clusters / (clusters - 1) * (rows - 1) / (rows - 2))
    half = stats.t.ppf(0.975, clusters - 1) * error
    return aov[0] - aov[1] - half, aov[0] - aov[1] + half


def resampled_aov(group: Group, rng: np.random.Generator) -> np.ndarray | None:
    """AOV when all 300 users are drawn with repeats. How many of them ordered varies too."""
    result = np.empty(DRAWS)
    for draw, picked in enumerate(rng.binomial(USERS, len(group.orders) / USERS, DRAWS)):
        if picked == 0:
            return None
        chosen = rng.integers(0, len(group.orders), picked)
        result[draw] = group.gmv[chosen].sum() / group.orders[chosen].sum()
    return result


def bootstrap_interval(
    free: Group, control: Group, rng: np.random.Generator
) -> tuple[float, float] | None:
    free_aov, control_aov = resampled_aov(free, rng), resampled_aov(control, rng)
    if free_aov is None or control_aov is None:
        return None
    low, high = np.quantile(free_aov - control_aov, [0.025, 0.975])
    return low, high


def run_part(job: tuple[int, int, int]) -> np.ndarray:
    """Counts: held by clustered, held by bootstrap, clustered undefined, bootstrap undefined."""
    seed, part, repetitions = job
    rng = np.random.default_rng([seed, CASE_NUMBER, part])
    chances = order_count_chances()
    base = base_value(chances)
    counts = np.zeros(4, dtype=int)
    for _ in range(repetitions):
        free, control = make_group(chances, base, rng), make_group(chances, base, rng)
        intervals = clustered_interval(free, control), bootstrap_interval(free, control, rng)
        for method, interval in enumerate(intervals):
            if interval is None:
                counts[method + 2] += 1
            elif interval[0] <= 0 <= interval[1]:
                counts[method] += 1
    return counts


def summary(repetitions: int, counts: np.ndarray) -> dict[str, float]:
    clustered, bootstrap, clustered_undefined, bootstrap_undefined = (int(n) for n in counts)
    return {
        "repetitions": repetitions,
        "clustered_held": clustered,
        "bootstrap_held": bootstrap,
        "clustered_coverage_percent": round(100 * clustered / repetitions, 2),
        "bootstrap_coverage_percent": round(100 * bootstrap / repetitions, 2),
        "clustered_undefined": clustered_undefined,
        "bootstrap_undefined": bootstrap_undefined,
    }


def main() -> None:
    jobs = [
        (seed, part, REPETITIONS // parts) for seed, parts in PARTS.items() for part in range(parts)
    ]
    jobs.sort(key=lambda job: -job[2])  # the long jobs first, so that they run side by side
    by_seed = {seed: np.zeros(4, dtype=int) for seed in PARTS}
    with ProcessPoolExecutor(PROCESSES) as pool:
        for (seed, _, _), counts in zip(jobs, pool.map(run_part, jobs), strict=True):
            by_seed[seed] = by_seed[seed] + counts
    report = {
        "data": "made up; every setting is invented and the money scale is arbitrary",
        "settings": {
            "users_per_group": USERS,
            "share_ordering": SHARE_ORDERING,
            "most_orders": MOST_ORDERS,
            "orders_power": ORDERS_POWER,
            "log_value_sd": LOG_VALUE_SD,
            "same_user_share": SAME_USER_SHARE,
            "count_value_link": COUNT_VALUE_LINK,
            "true_aov_both_groups": TRUE_AOV,
            "true_difference": 0,
            "repetitions_per_seed": REPETITIONS,
            "bootstrap_draws": DRAWS,
            "seed_format": f"[seed, {CASE_NUMBER}, part]",
            "parts_per_seed": {str(seed): parts for seed, parts in PARTS.items()},
        },
        "versions": {"numpy": np.__version__, "scipy": scipy.__version__},
        "seeds": {str(seed): summary(REPETITIONS, n) for seed, n in by_seed.items()},
        "all_seeds": summary(REPETITIONS * len(PARTS), sum(by_seed.values())),
    }
    text = json.dumps(report, indent=2) + "\n"
    Path(__file__).with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
