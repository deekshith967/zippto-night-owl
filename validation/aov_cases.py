"""Cases A to F in Part 4 of the M4 plan: how often three AOV intervals hold the true difference.

NO REAL DATA IS READ. Users, order counts and order values are all made up. Not every setting
is independent of the real data, though:

  A, B, D  round numbers, chosen by hand to resemble totals of both experiment groups
           together: how many users ordered at night, how often, and how much values vary
  C        invented, except for its group sizes, which are the experiment's real ones
  E, F     invented

The money scale is arbitrary in all six.

Each repetition makes up two groups, builds each 95% interval, and records whether it holds
the true difference:

  clustered    regression of order value on group, errors clustered by user
  bootstrap    resampling of whole users, middle 95% of the draws
  independent  treats every order as independent, which is wrong; shown as a warning

This is a sensitivity and reproducibility check of a choice already made: the clustered
regression as AOV's primary interval. It is not independent confirmation, and the rule was not
pre-registered. METHOD_CHOICE below gives the order of events.

Run:     python validation/aov_cases.py        (about 6 minutes on 16 processors)
Writes:  validation/aov_cases.json, with the settings, seeds and counts

Nothing is dropped. An interval that cannot be calculated, because a group or any bootstrap
draw has no orders, counts as not holding the truth, and is also counted as undefined.
"""

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import scipy
from aov_case_e import Group, clustered_interval
from scipy import stats

SEEDS = (2026, 4711)
PARTS = 16  # each seed's work is split into 16 parts; the seed is [seed, case number, part]
REPETITIONS = 3008  # for each case and seed
DRAWS = 999
PROCESSES = 16
MONEY_SCALE = 500.0  # arbitrary: AOV of the control group. It cannot change coverage
UNDEFINED = (np.nan, np.nan)

METHOD_CHOICE = (
    "1. Before the first simulation, a qualitative rule was written: take the method closer to "
    "95% in the realistic cases, A and B; if the two are within simulation error of each other, "
    "take the clustered regression, because Holm's p-value comes from it. No number was set.",
    "2. The first simulation (seed 2026) was run, and the clustered regression was chosen. Seed "
    "4711 was run later, during a review.",
    "3. After those results had been seen, 'within simulation error' was given a number: less "
    "than 0.8 points apart in A and in B, on both seeds. The 0.8 was not specified in advance.",
    "4. A, B and D were then made again in this script, with round settings, also picked after "
    "the first results, and the same seeds, to check the choice.",
)


class Side(NamedTuple):
    """How one group is made up."""

    users: int
    share_ordering: float
    orders: str  # "poisson": 1 to 12 orders; "long tail": 1 to 60, a few users with very many
    orders_setting: float  # the Poisson mean before zeros are left out, or the tail's power
    log_value_sd: float  # how skewed order values are
    same_user_share: float  # share of that spread (as a variance) that is fixed for each user
    count_value_link: float  # users with more orders also place larger ones
    true_aov: float = MONEY_SCALE


class Case(NamedTuple):
    name: str
    free: Side
    control: Side


TYPICAL = Side(21_000, 0.21, "poisson", 3.0, 0.45, 0.3, 0.05)
EXTREME = Side(21_000, 0.25, "long tail", 1.6, 1.2, 0.5, 0.25)
SMALL_EXTREME = EXTREME._replace(users=300)
# Order matters: the position of a case is part of its seed.
CASES = (
    Case("A. Realistic, no difference", TYPICAL, TYPICAL),
    Case(
        "B. Realistic, AOV 3% lower in free",
        TYPICAL._replace(orders_setting=3.15, true_aov=0.97 * MONEY_SCALE),
        TYPICAL,
    ),
    Case(
        "C. Full size, very skewed, a few users with up to 60 orders",
        EXTREME._replace(users=21_098),
        EXTREME._replace(users=20_902),
    ),
    Case("D. As A, but 300 users a side", TYPICAL._replace(users=300), TYPICAL._replace(users=300)),
    Case("E. As C, but 300 users a side", SMALL_EXTREME, SMALL_EXTREME),
    Case(
        "F. As C, but 300 free and 1,500 control users",
        SMALL_EXTREME,
        EXTREME._replace(users=1500),
    ),
)


def order_count_chances(side: Side) -> np.ndarray:
    """The chance that a user places 0, 1, 2 and so on orders."""
    if side.orders == "poisson":
        weights = stats.poisson.pmf(np.arange(1, 13), side.orders_setting)
    else:
        weights = np.arange(1, 61) ** -side.orders_setting
    share = side.share_ordering
    return np.r_[1 - share, share * weights / weights.sum()]


def make_group(side: Side, rng: np.random.Generator) -> tuple[Group, float]:
    """One made-up group, and the variance of its AOV if orders were independent."""
    chances = order_count_chances(side)
    counts = np.arange(len(chances))
    link = np.exp(side.count_value_link * np.log(np.maximum(counts, 1)))
    base = side.true_aov / ((chances * counts * link).sum() / (chances * counts).sum())

    orders = rng.choice(len(chances), side.users, p=chances)
    orders = orders[orders > 0]
    user = np.repeat(np.arange(len(orders)), orders)
    variance = side.log_value_sd**2
    user_part = rng.normal(0, np.sqrt(variance * side.same_user_share), len(orders))
    order_part = rng.normal(0, np.sqrt(variance * (1 - side.same_user_share)), len(user))
    log_value = side.count_value_link * np.log(orders[user]) + user_part[user] + order_part
    value = base * np.exp(log_value - variance / 2)
    independent = value.var(ddof=1) / len(value) if len(value) > 1 else np.nan
    return Group(orders.astype(float), np.bincount(user, value, len(orders))), independent


def resampled_aov(group: Group, users: int, rng: np.random.Generator) -> np.ndarray | None:
    """AOV when all users are drawn with repeats. How many of them ordered varies too."""
    result = np.empty(DRAWS)
    for draw, picked in enumerate(rng.binomial(users, len(group.orders) / users, DRAWS)):
        if picked == 0:
            return None
        chosen = rng.integers(0, len(group.orders), picked)
        result[draw] = group.gmv[chosen].sum() / group.orders[chosen].sum()
    return result


def one_repetition(case: Case, rng: np.random.Generator) -> tuple[float, ...]:
    """The two ends of the clustered, bootstrap and independent intervals."""
    free, free_variance = make_group(case.free, rng)
    control, control_variance = make_group(case.control, rng)
    clustered = clustered_interval(free, control) or UNDEFINED

    free_aov = resampled_aov(free, case.free.users, rng)
    control_aov = resampled_aov(control, case.control.users, rng)
    if free_aov is None or control_aov is None:
        bootstrap = UNDEFINED
    else:
        bootstrap = tuple(np.quantile(free_aov - control_aov, [0.025, 0.975]))

    difference = sum(clustered) / 2  # the middle of the symmetric interval
    half = 1.96 * np.sqrt(free_variance + control_variance)
    return (*clustered, *bootstrap, difference - half, difference + half)


def run_part(job: tuple[int, int, int]) -> np.ndarray:
    seed, number, part = job
    rng = np.random.default_rng([seed, number, part])
    return np.array([one_repetition(CASES[number], rng) for _ in range(REPETITIONS // PARTS)])


def summary(case: Case, ends: np.ndarray) -> dict[str, Any]:
    """Coverage over every repetition. The last four figures compare defined pairs only."""
    truth = case.free.true_aov - case.control.true_aov
    low, high = ends[:, ::2], ends[:, 1::2]
    held = (low <= truth) & (truth <= high)  # False where an interval is undefined
    result: dict[str, Any] = {"repetitions": len(ends)}
    for column, method in enumerate(("clustered", "bootstrap", "independent")):
        result[method] = {
            "held": int(held[:, column].sum()),
            "coverage_percent": round(100 * float(held[:, column].mean()), 2),
            "undefined": int(np.isnan(low[:, column]).sum()),
        }
    result["only_clustered_held"] = int((held[:, 0] & ~held[:, 1]).sum())
    result["only_bootstrap_held"] = int((held[:, 1] & ~held[:, 0]).sum())

    both = ~np.isnan(low[:, :2]).any(axis=1)
    low, high = low[both, :2], high[both, :2]
    width = high - low
    gap = np.maximum(abs(low[:, 0] - low[:, 1]), abs(high[:, 0] - high[:, 1])) / width[:, 0]
    excludes_zero = (low > 0) | (high < 0)
    disagree = excludes_zero[:, 0] != excludes_zero[:, 1]
    result["bootstrap_width_against_clustered_percent"] = round(
        100 * float(width[:, 1].mean() / width[:, 0].mean()), 1
    )
    result["larger_end_gap_median_percent_of_width"] = round(100 * float(np.median(gap)), 1)
    result["larger_end_gap_over_10_percent_of_width"] = round(100 * float((gap > 0.1).mean()), 1)
    result["disagree_about_zero_percent"] = round(100 * float(disagree.mean()), 2)
    return result


def main() -> None:
    jobs = [(seed, n, part) for n in range(len(CASES)) for seed in SEEDS for part in range(PARTS)]
    with ProcessPoolExecutor(PROCESSES) as pool:
        ends = dict(zip(jobs, pool.map(run_part, jobs), strict=True))
    report = {
        "purpose": "sensitivity and reproducibility check of a choice already made; not "
        "independent confirmation of a pre-registered rule",
        "method_choice": METHOD_CHOICE,
        "data": "made up; no real data was read",
        "settings_origin": {
            "A, B, D": "round numbers chosen to resemble combined totals of both groups",
            "C": "invented, except for the experiment's real group sizes",
            "E, F": "invented",
            "money scale": "arbitrary",
        },
        "seeds": SEEDS,
        "seed_format": "[seed, case number from 0, part from 0 to 15]",
        "bootstrap_draws": DRAWS,
        "versions": {"numpy": np.__version__, "scipy": scipy.__version__},
        "cases": [
            {
                "name": case.name,
                "free": case.free._asdict(),
                "control": case.control._asdict(),
                "results": {
                    str(seed): summary(
                        case, np.concatenate([ends[seed, n, part] for part in range(PARTS)])
                    )
                    for seed in SEEDS
                },
            }
            for n, case in enumerate(CASES)
        ],
    }
    text = json.dumps(report, indent=2) + "\n"
    Path(__file__).with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
