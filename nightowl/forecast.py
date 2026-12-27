"""Bonus 2: night orders for the four weeks after the data ends, with ranges and a backtest.

Method (section 9.2 of the design). The level is the average of the last 14 nights. It is
multiplied by a pattern of the seven weekdays, from all nights so far, each divided by the average
of its own week. The two experiment groups are forecast separately and added up. These settings
were fixed before the backtest was run, and were not tuned on it.

Backtest. From the end of every week from the third on, forecast up to four weeks with only the
nights known by then, and compare with what happened. The baseline repeats the last week. If the
method is not better than the baseline, the baseline is published (`chosen`).

Ranges. The error of a week is taken to grow with the square root of its distance, as in a random
walk, and is measured on all backtest weeks together. Single nights scatter on top of that. Both
come from few and overlapping test weeks, so the ranges are approximate.
"""

from collections.abc import Callable

import numpy as np
import pandas as pd

LEVEL_NIGHTS = 14
HORIZON_WEEKS = 4
FIRST_ORIGIN = 3  # weeks of nights before the first test forecast
RANGES = (80, 95)
METHOD, BASELINE = "method", "baseline"

Forecaster = Callable[[np.ndarray, int], np.ndarray]


def nightly(orders: pd.DataFrame, groups: pd.DataFrame, nights: pd.DatetimeIndex) -> pd.DataFrame:
    """Night orders on each night (rows) in each group (columns). No order is zero, not a gap."""
    night = orders[orders["period"] == "night"].merge(
        groups[["customer_id", "experiment_group"]], on="customer_id", validate="many_to_one"
    )
    table = night.groupby([night["order_time_ist"].dt.normalize(), "experiment_group"]).size()
    found = table.unstack(fill_value=0).reindex(nights, fill_value=0)
    if int(found.to_numpy().sum()) != len(night):
        raise ValueError("some night orders are outside the nights of the forecast")
    return found.astype("int64")


def level_and_weekday(history: np.ndarray, ahead: int) -> np.ndarray:
    """The average of the last 14 nights, times the usual share of each weekday."""
    weeks = _weeks(history)
    pattern = (weeks / weeks.mean(axis=1, keepdims=True)).mean(axis=0)
    return np.resize(history[-LEVEL_NIGHTS:].mean() * pattern, ahead)


def same_as_last_week(history: np.ndarray, ahead: int) -> np.ndarray:
    return np.resize(_weeks(history)[-1].astype(float), ahead)


FORECASTERS: dict[str, Forecaster] = {METHOD: level_and_weekday, BASELINE: same_as_last_week}


def _weeks(history: np.ndarray) -> np.ndarray:
    if len(history) % 7 or not len(history):
        raise ValueError("the history must be made of whole weeks")
    return history.reshape(-1, 7)


def backtest(series: list[np.ndarray]) -> pd.DataFrame:
    """One row for each forecast night: what each way of forecasting said, and what happened.

    `series` holds one array for each group. Each is forecast alone, then they are added up.
    """
    weeks = len(series[0]) // 7
    rows = []
    for origin in range(FIRST_ORIGIN, weeks):
        ahead = 7 * min(HORIZON_WEEKS, weeks - origin)
        known = [one[: 7 * origin] for one in series]
        actual = sum(one[7 * origin : 7 * origin + ahead] for one in series)
        said = {
            name: sum(forecaster(one, ahead) for one in known)
            for name, forecaster in FORECASTERS.items()
        }
        nights = np.arange(ahead)
        rows.append(
            pd.DataFrame(
                {"origin": origin, "horizon": nights // 7 + 1, "actual": actual.astype(float)}
                | said
            )
        )
    return pd.concat(rows, ignore_index=True)


def scores(tests: pd.DataFrame) -> pd.DataFrame:
    """The average error in % of the orders, by night and by week, for each distance and all."""
    weekly = tests.groupby(["origin", "horizon"], as_index=False).sum()
    rows = []
    for horizon in (*range(1, HORIZON_WEEKS + 1), None):
        night, week = (
            table if horizon is None else table[table["horizon"] == horizon]
            for table in (tests, weekly)
        )
        row = {"horizon": horizon, "test_weeks": len(week)}
        for name in FORECASTERS:
            row[f"{name}_night_error_pct"] = _error(night, name)
            row[f"{name}_week_error_pct"] = _error(week, name)
            row[f"{name}_week_bias_pct"] = float(
                100 * (week[name].sum() / week["actual"].sum() - 1)
            )
        rows.append(row)
    return pd.DataFrame(rows).astype({"horizon": "Int64"})


def _error(table: pd.DataFrame, name: str) -> float:
    return float(100 * (table[name] - table["actual"]).abs().sum() / table["actual"].sum())


def chosen(scored: pd.DataFrame) -> str:
    """The method only if it is better over all test weeks, by week and by night."""
    overall = scored[scored["horizon"].isna()].iloc[0]
    better = all(
        overall[f"{METHOD}_{unit}_error_pct"] < overall[f"{BASELINE}_{unit}_error_pct"]
        for unit in ("night", "week")
    )
    return METHOD if better else BASELINE


def spread(tests: pd.DataFrame, name: str) -> tuple[float, float, int]:
    """The relative error of a week one week ahead, that of a night around its week, and how
    many different starts the tests had."""
    weekly = tests.groupby(["origin", "horizon"], as_index=False).sum()
    error = weekly["actual"] / weekly[name] - 1
    week = float(np.sqrt((error**2 / weekly["horizon"]).mean()))
    around = tests.merge(
        weekly.assign(week_error=error)[["origin", "horizon", "week_error"]],
        on=["origin", "horizon"],
    )
    scatter = around["actual"] / around[name] - 1 - around["week_error"]
    return week, float(np.sqrt((scatter**2).mean())), int(weekly["origin"].nunique())


def covered(tests: pd.DataFrame, name: str, week: float, night: float, starts: int) -> dict:
    """How many test nights fell inside the ranges. The same nights set the width of the ranges."""
    error = np.sqrt(week**2 * tests["horizon"].to_numpy() + night**2)
    found = _ranges(tests[name].to_numpy(float), error, starts)
    actual = tests["actual"].to_numpy()
    return {"test_nights": len(tests)} | {
        f"inside_{share}": int(
            ((actual >= found[f"low_{share}"]) & (actual <= found[f"high_{share}"])).sum()
        )
        for share in RANGES
    }


def with_ranges(values: np.ndarray, week: float, night: float, starts: int) -> pd.DataFrame:
    """Each night with its 80% and 95% range. Wider for later weeks, and never below zero."""
    horizon = np.arange(len(values)) // 7 + 1
    error = np.sqrt(week**2 * horizon + night**2)
    return pd.DataFrame({"horizon": horizon, "orders": values} | _ranges(values, error, starts))


def total_with_ranges(values: np.ndarray, week: float, starts: int) -> dict[str, float]:
    """All four weeks together. The errors of the weeks are taken to point the same way."""
    horizon = np.arange(len(values)) // 7 + 1
    error = float((values * week * np.sqrt(horizon)).sum() / values.sum())
    total = np.array([values.sum()])
    found = _ranges(total, np.array([error]), starts)
    return {"orders": float(total[0]), **{name: float(end[0]) for name, end in found.items()}}


def _ranges(values: np.ndarray, error: np.ndarray, starts: int) -> dict[str, np.ndarray]:
    from scipy import stats  # not above: the pages read the names of this file without scipy

    found = {}
    for share in RANGES:
        # Student's t with as few degrees of freedom as there were starts: wider than a normal.
        half = stats.t.ppf(0.5 + share / 200, starts) * error * values
        found |= {f"low_{share}": np.maximum(values - half, 0), f"high_{share}": values + half}
    return found


def calculate(table: pd.DataFrame, users: pd.Series) -> dict[str, pd.DataFrame]:
    """The forecast, its scenarios and the backtest. `users` counts those of each group."""
    ahead = 7 * HORIZON_WEEKS
    dates = pd.date_range(table.index[-1] + pd.Timedelta(days=1), periods=ahead)
    series = {name: table[name].to_numpy(float) for name in table}
    scenarios = {
        "both_fees": (list(series.values()), 1.0),
        "everyone_pays": ([series["control"]], float(users.sum() / users["control"])),
    }
    nights, totals, tested = [], [], []
    for scenario, (parts, scale) in scenarios.items():
        tests = backtest(parts)
        scored = scores(tests)
        name = chosen(scored)
        values = scale * sum(FORECASTERS[name](one, ahead) for one in parts)
        week, night, starts = spread(tests, name)
        nights.append(
            with_ranges(values, week, night, starts).assign(
                scenario=scenario, night=dates.strftime("%Y-%m-%d")
            )
        )
        totals.append(
            {
                "scenario": scenario,
                "used": name,
                "last_four_weeks": float(scale * sum(one[-ahead:].sum() for one in parts)),
                **total_with_ranges(values, week, starts),
                "week_spread_pct": 100 * week,
                "night_spread_pct": 100 * night,
                "starts": starts,
                **covered(tests, name, week, night, starts),
            }
        )
        tested.append(scored.assign(scenario=scenario))
    history = pd.DataFrame(
        {"night": table.index.strftime("%Y-%m-%d"), "orders": table.sum(axis=1).to_numpy()}
    )
    return {
        "history": history,
        "nights": pd.concat(nights, ignore_index=True),
        "totals": pd.DataFrame(totals),
        "backtest": pd.concat(tested, ignore_index=True),
    }
