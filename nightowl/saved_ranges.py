"""Does each 95% range belong to the value beside it, and is it as wide as it should be?

The app has no orders, so it cannot work a range out again. But the files hold more than its ends:

- nearly every method gives a range with the value exactly in its middle;
- half of its width is the standard error, which stands beside it, times a fixed factor;
- a p-value says how many standard errors a result is away from zero;
- the projections use the ranges of the contribution per user;
- the ranges of the cities, put together, are as wide as those of the experiment, and users differ
  about as much from each other in every city.

What stays open: a range and its standard error, and its p-value if there is one, that are all wrong
in the same way. The weekly gain in percent comes from a bootstrap, so its ends are only compared
with an approximation. The app does not look at the bootstrap range of one measure that no page
shows.
"""

import math
from statistics import NormalDist
from typing import Any

from nightowl.saved_words import require

Row = dict[str, Any]
Tables = dict[str, list[Row]]

# Table, value, the two ends of its range, its standard error and the degrees of freedom.
STANDARD = ("standard_error", "degrees_of_freedom")
IN_EXPERIMENT = (
    ("effects", "difference", "low", "high", *STANDARD),
    (
        "effects",
        "adjusted_difference",
        "adjusted_low",
        "adjusted_high",
        "adjusted_standard_error",
        "degrees_of_freedom",
    ),
    ("weekly", "difference", "low", "high", *STANDARD),
    ("novelty", "difference", "low", "high", *STANDARD),
    ("balance", "difference", "low", "high", "standard_error", None),
    ("projection", "network_result", "low", "high", None, None),
)
IN_DECISION = (
    ("over_time", "difference", "low", "high", *STANDARD),
    ("over_time", "free_value", "free_low", "free_high", None, None),
    ("over_time", "control_value", "control_low", "control_high", None, None),
    ("city_results", "result", "low", "high", None, None),
    ("city_results", "result", "widened_low", "widened_high", None, None),
)
# Table, value, its standard error and its p-value.
WITH_P_VALUE = (
    ("effects", "difference", "standard_error", "p_value"),
    ("effects", "adjusted_difference", "adjusted_standard_error", "adjusted_p"),
    ("novelty", "difference", "standard_error", "p_value"),
)
# How each way to count refunds is called in the two files.
VIEWS = {
    "official": "night_contribution_per_user",
    "after 22% of refunds": "night_contribution_after_22pct_refunds_per_user",
    "after all refunds": "night_contribution_after_100pct_refunds_per_user",
}
SIDES = ("free", "control")
ORDERS, MONEY = "night orders per user", "night contribution per user, before store cost"
# Normal quantiles for one range of 95%, and for eight that hold together (Bonferroni).
ONE, ONE_OF_EIGHT = 1.959963984540054, 2.7343687865331767
TOLERANCE = 1e-9
WIDTH = 1e-4  # as a share. Not every row says how many degrees of freedom it has
CITIES_ALIKE = 1.2  # the spread between users differs by up to 1.07 times between the cities
CITIES_TOGETHER = 2e-3  # as a share: the mix of cities differs a little between the groups
LIFT_POINTS = 0.5  # the bootstrap differs from the approximation by up to 0.38 points
P_VALUE = 0.01  # as a share: chi-square instead of F
DISTANCE = 1e-3  # as a share, of a result from zero


def check_ranges(experiment: Tables, decision: Tables) -> None:
    """Stop if a range does not fit its value, its standard error or the other ranges."""
    for file, tables, places in (
        ("experiment.json", experiment, IN_EXPERIMENT),
        ("fee_decision.json", decision, IN_DECISION),
    ):
        for table, value, low, high, error, freedom in places:
            for row in tables[table]:
                if not _in_the_middle(row, value, low, high):
                    raise ValueError(f"{file}: a range in {table} does not fit its {value}")
                if error and not _as_wide(row, low, high, error, freedom):
                    raise ValueError(f"{file}: a range in {table} does not fit its {error}")
    for row in experiment["balance"]:
        if row["difference"] is not None and not _same(
            row["free"] - row["control"], row["difference"]
        ):
            raise ValueError(
                f"experiment.json: the two groups before the launch, {row['variable']}"
            )
    _check_p_values(experiment)
    _check_joint_test(experiment["balance"])
    _check_weeks(experiment["weekly"], decision["over_time"])
    _check_projections(experiment, decision)
    _check_cities(experiment, decision["city_results"])


def quantile(freedom: float | None, normal: float = ONE) -> float:
    """Of the t distribution. A series is enough for thousands of users, and needs no scipy."""
    if freedom is None:
        return normal
    second = (5 * normal**5 + 16 * normal**3 + 3 * normal) / 96
    return normal + (normal**3 + normal) / 4 / freedom + second / freedom**2


def _in_the_middle(row: Row, value: str, low: str, high: str) -> bool:
    if row[low] is None and row[high] is None:
        return True  # what happened has no range, and not every measure was adjusted
    if None in (row[low], row[high], row[value]):
        return False
    if _is_bootstrap(row) and value == "difference":
        return True
    return _same((row[low] + row[high]) / 2, row[value])


def _as_wide(row: Row, low: str, high: str, error: str, freedom: str | None) -> bool:
    if row[low] is None or (_is_bootstrap(row) and error == "standard_error"):
        return True
    factor = quantile(row[freedom] if freedom else None)
    return row[error] is not None and _near(_half(row, low, high), factor * row[error], WIDTH)


def _is_bootstrap(row: Row) -> bool:
    return str(row.get("interval_method")).startswith("bootstrap")


def _check_p_values(experiment: Tables) -> None:
    """A result that moved together with its range is not where its p-value puts it."""
    claims = {}
    for table, value, error, p_value in WITH_P_VALUE:
        for row in experiment[table]:
            if row[p_value] is not None:
                away = quantile(row["degrees_of_freedom"], -NormalDist().inv_cdf(row[p_value] / 2))
                claims[f"{value} in {table}, {row.get('metric', 'the fade')}"] = _near(
                    abs(row[value]), away * row[error], DISTANCE
                )
    require(claims, "experiment.json: a result does not fit its p-value")


def _check_joint_test(balance: list[Row]) -> None:
    """The p-value that the pages give follows from its statistic."""
    [row] = [row for row in balance if row["variable"] == "joint test, HC2 robust"]
    # For an even number of terms, the tail of the chi-square distribution is a short sum.
    half, terms = row["statistic"] * row["df_terms"] / 2, int(row["df_terms"]) // 2
    tail = math.exp(-half) * sum(half**n / math.factorial(n) for n in range(terms))
    if row["df_terms"] % 2 or not _near(row["p_value"], tail, P_VALUE):
        raise ValueError("experiment.json: the p-value of the joint test does not fit")


def _check_weeks(weekly: list[Row], over_time: list[Row]) -> None:
    """The ranges of the two groups give that of the difference, and nearly that of the gain."""
    claims = {}
    for row in over_time:
        both = math.hypot(*(_half(row, f"{side}_low", f"{side}_high") for side in SIDES))
        name = f"{row['measure']}, {row['period']}"
        claims[name] = _near(both, _half(row, "low", "high"), WIDTH)
    groups = {row["period"]: row for row in over_time if row["measure"] == ORDERS}
    for week in weekly:
        row, name = groups[f"week {week['week']}"], f"the gain of week {week['week']}"
        share = math.hypot(
            *(_half(row, f"{side}_low", f"{side}_high") / row[f"{side}_value"] for side in SIDES)
        )
        ratio = row["free_value"] / row["control_value"]
        low, high = (100 * (ratio * math.exp(end) - 1) for end in (-share, share))
        claims[name] = (
            abs(week["lift_low"] - low) <= LIFT_POINTS
            and abs(week["lift_high"] - high) <= LIFT_POINTS
            and (week["lift_low"] <= 0 <= week["lift_high"]) == (week["low"] <= 0 <= week["high"])
        )
    require(claims, "these ranges do not fit those of the two groups")


def _check_projections(experiment: Tables, decision: Tables) -> None:
    """All users, times what one user of a group brings, minus the night stores."""
    users = sum(row["users"] for row in experiment["groups"])
    [each] = [
        row
        for row in decision["over_time"]
        if (row["measure"], row["period"]) == (MONEY, "weeks 9 to 16")
    ]
    claims = {}
    for row in experiment["projection"]:
        side = "free" if row["experiment_group"] == "free_delivery" else "control"
        claims[row["experiment_group"]] = all(
            _same(users * each[f"{side}_{one}"] - row["night_store_cost"], row[end])
            for one, end in (("value", "network_result"), ("low", "low"), ("high", "high"))
        )
    require(claims, "experiment.json: a projection does not fit the contribution per user")


def _check_cities(experiment: Tables, city_results: list[Row]) -> None:
    """Each widened range is wider by the approved factor, and all have the right width.

    No standard error stands beside these ranges. A city that is too narrow while another one is too
    wide shows in the spread between users that each range implies.
    """
    projected = [row for row in city_results if row["low"] is not None]
    claims, spreads = {}, {}
    for row in projected:
        freedom = row["group_users"] - 1
        wider = quantile(freedom, ONE_OF_EIGHT) / quantile(freedom)
        claims[f"{row['view']}, {row['scenario']}, {row['city']}"] = _near(
            _half(row, "widened_low", "widened_high"), wider * _half(row, "low", "high"), WIDTH
        )
        error = _half(row, "low", "high") / quantile(freedom) / row["city_users"]
        spreads.setdefault((row["view"], row["scenario"]), []).append(
            error * math.sqrt(row["group_users"])
        )
    for (view, scenario), spread in spreads.items():
        claims[f"one city against another, {view}, {scenario}"] = max(spread) <= CITIES_ALIKE * min(
            spread
        )
    users = sum(row["users"] for row in experiment["groups"])
    effects = {row["metric"]: row for row in experiment["effects"]}
    for view, metric in VIEWS.items():
        halves = [_half(row, "low", "high") for row in projected if row["view"] == view]
        together = _half(effects[metric], "low", "high")
        claims[f"all cities, {view}"] = _near(
            math.hypot(*halves) / users, together, CITIES_TOGETHER
        )
    require(claims, "fee_decision.json: the width of these ranges does not fit")


def _half(row: Row, low: str, high: str) -> float:
    return (row[high] - row[low]) / 2


def _near(one: float, two: float, share: float) -> bool:
    return math.isclose(one, two, rel_tol=share)


def _same(one: float, two: float) -> bool:
    return math.isclose(one, two, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
