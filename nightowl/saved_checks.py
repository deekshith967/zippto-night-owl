"""Checks that the app makes before it shows a number.

The pipeline checks each result file when it writes it. The app gets the files later, perhaps
from different runs, damaged or changed by hand. So here they are checked together:

- origin: every file is the one that the pipeline wrote, and all are made from the same files,
  code and queries;
- tables: every row and column is there, once, with a value that is possible;
- answers: all 12 are complete, and their text fits their numbers;
- agreement: numbers that stand in more than one file are the same;
- words: the sentences on the pages still fit the numbers.

Whatever does not hold raises a ValueError. The app then shows a message and no page.
"""

import itertools
import math
from typing import Any

import numpy as np
import pandas as pd

from nightowl.answers import QUESTIONS
from nightowl.dashboard import (
    ALL_CITIES,
    ALL_HOURS,
    BLOCKS,
    CITIES,
    DAY,
    DAY_HOURS,
    FIRST_WEEK,
    GROUPS,
    HOURS,
    LAST_WEEK,
    LAUNCH_WEEK,
    NIGHT,
    NIGHT_HOURS,
    TOTALS,
    Choice,
    Tables,
    explore,
    is_published,
)
from nightowl.dashboard_data import CHOICE_KEYS, COLUMNS, KEYS, STORE_COST_KEYS
from nightowl.dashboard_experiment import Experiment
from nightowl.dashboard_experiment import check_words as check_experiment_words
from nightowl.manifest import MANIFEST_FILE, content_hash, differences, entries_in, queries_hash
from nightowl.model import EXPERIMENT_GROUPS

Row = dict[str, Any]
Answers = dict[int, Row]

# Far below one paisa, also after adding up a whole table.
TOLERANCE = 1e-3
# For ratios, percentages and shares. Every one of them is saved without rounding.
RATIO_TOLERANCE = 1e-6
ALL_WEEKS, NIGHT_WEEKS = range(FIRST_WEEK, LAST_WEEK + 1), range(LAUNCH_WEEK, LAST_WEEK + 1)
WHOLE = {"orders", "on_time_orders", "raw_rows_affected"}
STORE_COST_A_WEEK = 7 * 2_300.0


def _require(holds: bool, problem: str) -> None:
    if not holds:
        raise ValueError(problem)


# --- Origin ----------------------------------------------------------------------------------


def check_origin(files: dict[str, bytes], queries: dict[int, str]) -> None:
    """Every file is unchanged since its run, and all come from the same data and code.

    It gets the bytes that the app goes on to use, so nobody can swap a file after the check.
    """
    entries = entries_in(files[MANIFEST_FILE])
    names = [name for name in files if name != MANIFEST_FILE]
    for name in names:
        _require(name in entries, f"{name} is not in {MANIFEST_FILE}")
        same = content_hash(files[name]) == entries[name]["sha256"]
        _require(same, f"{name} has changed since the pipeline wrote it")
    first = entries[names[0]]["made_from"]
    for name in names[1:]:
        other = differences(first, entries[name]["made_from"])
        _require(not other, f"{names[0]} and {name} were made from other {other}")
    _require(queries_hash(queries) == first["queries"], "the queries are not those of the answers")


# --- The tables behind the filters -------------------------------------------------------------


def check_tables(tables: Tables) -> None:
    """Without this, a missing row would only make a total smaller."""
    for name, columns in COLUMNS.items():
        _require(name in tables, f"dashboard.json does not hold the table {name}")
        _require(list(tables[name]) == columns, f"{name}: other columns than approved")
    unknown = sorted(set(tables) - set(COLUMNS))
    _require(not unknown, f"dashboard.json holds tables that nobody approved: {unknown}")
    for name, table in tables.items():
        _check_values(name, table)
    for name, expected in _grids(tables).items():
        keys = {**KEYS, "store_costs": STORE_COST_KEYS, "repeat_rates": CHOICE_KEYS}[name]
        found = list(tables[name][keys].itertuples(index=False, name=None))
        _require(len(found) == len(set(found)), f"{name}: a row stands there twice")
        wrong = len(set(found) ^ expected)
        _require(not wrong, f"{name}: {wrong} rows are missing or not expected")


def _check_values(name: str, table: pd.DataFrame) -> None:
    _require(len(table) > 0, f"{name} is empty")
    totals = {*TOTALS, "store_cost", "raw_rows_affected", "repeat_rate_pct"}
    for column in totals & set(table):
        values = table[column]
        _require(values.dtype.kind in "iuf", f"{name}: {column} is not a number everywhere")
        # An empty rate is a hidden one. No other value may be empty.
        known = values.dropna() if column == "repeat_rate_pct" else values
        _require(bool(np.isfinite(known).all()), f"{name}: {column} has an impossible value")
        if column != "direct_contribution":
            _require(bool((known >= 0).all()), f"{name}: {column} is below zero")
        if column in WHOLE:
            _require(bool((known % 1 == 0).all()), f"{name}: {column} is not a whole number")
    if "orders" in table:
        _require(bool((table["orders"] > 0).all()), f"{name}: a row without orders")
        late = table["on_time_orders"] > table["orders"]
        _require(not late.any(), f"{name}: more orders on time than orders")
    if name == "repeat_rates":
        _require(bool((table["repeat_rate_pct"].dropna() <= 100).all()), f"{name}: above 100%")


def _grids(tables: Tables) -> dict[str, set[tuple]]:
    """The rows that each table must have. Every one of them has orders in the approved data."""
    product = itertools.product
    stores = set(tables["stores"][["city", "store_id"]].itertuples(index=False, name=None))
    at_night = set(tables["store_costs"][["city", "store_id"]].itertuples(index=False, name=None))
    choices = (
        (hours, city, group, first, last)
        for hours, city, group in product(HOURS, (ALL_CITIES, *CITIES), GROUPS)
        for first, last in itertools.combinations_with_replacement(
            NIGHT_WEEKS if hours == NIGHT or hours in NIGHT_HOURS else ALL_WEEKS, 2
        )
        if is_published(Choice(city, hours, first, last, group))
    )
    return {
        "day_hours": set(product(CITIES, DAY_HOURS, ALL_WEEKS, EXPERIMENT_GROUPS)),
        "night_hours": set(product(CITIES, NIGHT_HOURS, NIGHT_WEEKS)),
        "night_groups": set(product(CITIES, NIGHT_WEEKS, EXPERIMENT_GROUPS)),
        "night_blocks": {
            (city, band, *block, group)
            for city, band, block, group in product(CITIES, NIGHT_HOURS, BLOCKS, EXPERIMENT_GROUPS)
        },
        "stores": {
            (*store, period, week, group)
            for period, some, weeks in ((DAY, stores, ALL_WEEKS), (NIGHT, at_night, NIGHT_WEEKS))
            for store, week, group in product(some, weeks, EXPERIMENT_GROUPS)
        },
        "store_costs": {(*store, week) for store, week in product(at_night, NIGHT_WEEKS)},
        "repeat_rates": set(choices),
    }


# --- The 12 answers ----------------------------------------------------------------------------

BOTH_PERIODS = [(NIGHT,), (DAY,)]
EACH_CITY = [(city,) for city in sorted(CITIES)]
ONE_ROW = [()]
# The names of the rows, the rows, and the other columns of the results behind each answer.
ANSWER_SHAPES = {
    1: ([], ONE_ROW, "delivered_orders"),
    2: (["city"], EACH_CITY, "city_rank gmv refunds net_gmv"),
    3: ([], ONE_ROW, "night_orders all_orders night_share_pct"),
    4: (["period"], BOTH_PERIODS, "orders gmv average_order_value"),
    5: (["period"], BOTH_PERIODS, "orders on_time_orders on_time_pct"),
    6: (
        ["period", "basis"],
        [(NIGHT, "after night store cost"), (DAY, "before store costs")],
        "orders contribution_before_store_cost night_store_cost margin_per_order "
        "after_22pct_refunds_per_order after_100pct_refunds_per_order",
    ),
    7: (["city"], EACH_CITY, "margin_rank orders margin margin_per_order"),
    8: ([], ONE_ROW, "night_customers repeat_customers repeat_rate_pct"),
    9: (["period"], BOTH_PERIODS, "gmv refunds refund_rate_pct rate_by_refund_time_pct"),
    10: (
        [],
        ONE_ROW,
        "raw_rows different_order_ids duplicate_rows if_tests_removed_first exact_copies_only",
    ),
    11: ([], ONE_ROW, "utc_rows"),
    12: (
        [],
        ONE_ROW,
        "free_users free_night_orders free_orders_per_user control_users control_night_orders "
        "control_orders_per_user lift_pct",
    ),
}
# Question, result, and the two numbers it is divided from. The last one is 100 for a percentage.
RATIOS = [
    (3, "night_share_pct", "night_orders", "all_orders", 100),
    (4, "average_order_value", "gmv", "orders", 1),
    (5, "on_time_pct", "on_time_orders", "orders", 100),
    (7, "margin_per_order", "margin", "orders", 1),
    (8, "repeat_rate_pct", "repeat_customers", "night_customers", 100),
    (9, "refund_rate_pct", "refunds", "gmv", 100),
    (12, "free_orders_per_user", "free_night_orders", "free_users", 1),
    (12, "control_orders_per_user", "control_night_orders", "control_users", 1),
]


def check_answers(answers: Answers) -> None:
    """Every number is there, and the text of each answer is what these numbers give."""
    results = {number: _results(number, entry) for number, entry in answers.items()}
    for number, column, top, bottom, factor in RATIOS:
        table = results[number]
        gap = (table[column] - factor * table[top] / table[bottom]).abs().max(skipna=False)
        _require(gap <= RATIO_TOLERANCE, f"question {number}: {column} does not fit its numbers")
    for number, table in results.items():
        _check_text(number, answers[number], table)


def _results(number: int, entry: Row) -> pd.DataFrame:
    keys, rows, measures = ANSWER_SHAPES[number]
    columns, table = measures.split(), pd.DataFrame(entry["results"])
    _require(set(table) == {*keys, *columns}, f"question {number}: other columns than expected")
    found = sorted(table[keys].itertuples(index=False, name=None)) if keys else [()] * len(table)
    _require(found == sorted(rows), f"question {number}: other rows than expected")
    values = table[columns]
    if number == 6:  # the one number that is unknown: the data has no day store cost
        cost = table.set_index("period")["night_store_cost"]
        _require(pd.isna(cost[DAY]), "question 6: a store cost for the day")
        values = values.fillna({"night_store_cost": 0.0})
    numbers = all(values[column].dtype.kind in "iuf" for column in columns)
    _require(numbers and bool(np.isfinite(values).all(axis=None)), f"question {number}: no number")
    return table


def _check_text(number: int, entry: Row, table: pd.DataFrame) -> None:
    question = QUESTIONS[f"q{number:02d}"]
    expected = {
        "answer": question.answer(table),
        "unit": question.unit,
        "definition": question.definition,
        "alternative_interpretation": question.alternative(table),
    }
    if number != 7:  # its note also needs the ranges of M2, which the app does not have
        expected["note"] = question.note(table, pd.DataFrame())
    for part, words in expected.items():
        _require(entry[part] == words, f"question {number}: the {part} does not fit its numbers")


# --- Agreement ---------------------------------------------------------------------------------


def check_agreement(
    tables: Tables,
    answers: Answers,
    experiment: dict[str, list[Row]],
    decision: dict[str, list[Row]],
) -> None:
    """The same number in two files, or on two pages, is the same."""
    _tables_agree(tables)
    _explore_agrees_with_answers(tables, answers)
    _experiment_agrees(tables, answers, experiment)
    _weeks_agree(experiment, decision)


def _tables_agree(tables: Tables) -> None:
    """Tables that hold the same orders in other groups give the same totals."""
    stores = tables["stores"]
    by_night, by_day = (stores[stores["period"] == period] for period in (NIGHT, DAY))
    night = tables["night_groups"]
    first_week = night["week"].map(
        {week: first for first, last in BLOCKS for week in range(first, last + 1)}
    )
    hours = tables["night_hours"]
    hours = hours.assign(
        first_week=hours["week"].map(lambda w: next(a for a, b in BLOCKS if a <= w <= b))
    )
    group = "experiment_group"
    pairs = [
        ("night_groups", night, "night_hours", hours, ["city", "week"]),
        ("night_groups", night, "stores", by_night, ["city", "week", group]),
        ("day_hours", tables["day_hours"], "stores", by_day, ["city", "week", group]),
        (
            "night_groups",
            night.assign(first_week=first_week),
            "night_blocks",
            tables["night_blocks"],
            ["city", "first_week", group],
        ),
        (
            "night_hours",
            hours,
            "night_blocks",
            tables["night_blocks"],
            ["city", "hour_band", "first_week"],
        ),
    ]
    for one, first, two, second, keys in pairs:
        _same_totals(f"{one} and {two}", first, second, keys, TOTALS)
    _same_totals(
        "night_hours and store_costs",
        hours,
        tables["store_costs"],
        ["city", "week"],
        ["store_cost"],
    )


def _same_totals(
    names: str, one: pd.DataFrame, two: pd.DataFrame, keys: list[str], columns: list[str]
) -> None:
    first, second = (table.groupby(keys)[columns].sum() for table in (one, two))
    same = first.index.equals(second.index) and bool(
        ((first - second).abs() <= TOLERANCE).all(axis=None)
    )
    _require(same, f"{names} hold different totals")


def _explore_agrees_with_answers(tables: Tables, answers: Answers) -> None:
    """The Explore page, with the filters of an official answer, gives that answer."""
    rows = {
        number: pd.DataFrame(answers[number]["results"]).set_index(ANSWER_SHAPES[number][0][0])
        for number in (2, 4, 5, 6, 7)
    }
    share, delivered = answers[3]["results"][0], answers[1]["results"][0]["delivered_orders"]
    everything = explore(tables, Choice(hours=ALL_HOURS))
    pairs = [
        ("1", explore(tables, Choice(hours=ALL_HOURS, first_week=1)).orders, delivered),
        ("3, all orders", everything.orders, share["all_orders"]),
        ("3, night orders", explore(tables, Choice()).orders, share["night_orders"]),
    ]
    for period in (NIGHT, DAY):
        found = explore(tables, Choice(hours=period))
        value, on_time, margin = (rows[number].loc[period] for number in (4, 5, 6))
        pairs += [
            (f"4, {period}", found.orders, value["orders"]),
            (f"4, {period}", found.gmv, value["gmv"]),
            (f"5, {period}", found.orders, on_time["orders"]),
            (f"5, {period}", found.on_time_orders, on_time["on_time_orders"]),
            (f"6, {period}", found.orders, margin["orders"]),
            (
                f"6, {period}",
                found.direct_contribution,
                margin["contribution_before_store_cost"],
            ),
        ]
        final = found.margin_per_order if period == NIGHT else found.direct_contribution_per_order
        pairs.append((f"6, {period}", final, margin["margin_per_order"]))
    night = rows[6].loc[NIGHT]
    cost = night["contribution_before_store_cost"] - night["night_store_cost"]
    pairs.append(("6, night store cost", explore(tables, Choice()).margin, cost))
    for city in CITIES:
        at_night, all_day = (explore(tables, Choice(city, hours)) for hours in (NIGHT, ALL_HOURS))
        sales, margin = rows[2].loc[city], rows[7].loc[city]
        pairs += [
            (f"2, {city}", all_day.gmv, sales["gmv"]),
            (f"2, {city}", sales["gmv"] - sales["refunds"], sales["net_gmv"]),
            (f"7, {city}", at_night.orders, margin["orders"]),
            (f"7, {city}", at_night.margin, margin["margin"]),
        ]
    for name, found, saved in pairs:
        _require(_close(found, saved), f"Explore does not agree with question {name}")

    rate = explore(tables, Choice()).repeat_rate_pct
    # Explore rounds this rate to one decimal.
    official = answers[8]["results"][0]["repeat_rate_pct"]
    _require(
        rate is not None and _close(rate, official, 0.05 + RATIO_TOLERANCE),
        "Explore does not agree with question 8",
    )


def _experiment_agrees(tables: Tables, answers: Answers, experiment: dict[str, list[Row]]) -> None:
    groups = pd.DataFrame(experiment["groups"]).set_index("experiment_group")
    effects = {row["metric"]: row for row in experiment["effects"]}
    lift = answers[12]["results"][0]
    night = tables["night_groups"].groupby("experiment_group")[TOTALS].sum()
    by_week = tables["night_groups"].groupby(["week", "experiment_group"])["orders"].sum()
    pairs = [
        ("question 8", groups["night_customers"].sum(), answers[8]["results"][0]["night_customers"])
    ]
    for group, side in (("free_delivery", "free"), ("control", "control")):
        saved, shown = groups.loc[group], night.loc[group]
        pairs += [
            ("question 12", saved["users"], lift[f"{side}_users"]),
            ("question 12", saved["night_orders"], lift[f"{side}_night_orders"]),
            ("Explore", saved["night_orders"], shown["orders"]),
            ("Explore", saved["night_contribution"], shown["direct_contribution"]),
            ("Explore", effects["night_gmv_per_order"][f"{side}_numerator"], shown["gmv"]),
        ]
        for metric, top, bottom in (
            ("night_orders_per_user", "night_orders", "users"),
            ("night_order_incidence", "night_customers", "users"),
            ("night_contribution_per_user", "night_contribution", "users"),
            ("night_gmv_per_order", None, "night_orders"),
        ):
            row = effects[metric]
            pairs.append((metric, row[f"{side}_denominator"], saved[bottom]))
            if top:
                pairs.append((metric, row[f"{side}_numerator"], saved[top]))
            value = row[f"{side}_numerator"] / row[f"{side}_denominator"]
            _require(
                _close(row[f"{side}_value"], value, RATIO_TOLERANCE),
                f"experiment.json: {metric} does not fit its numbers",
            )
        pairs += [
            ("Explore by week", row[f"{side}_orders"], by_week[row["week"], group])
            for row in experiment["weekly"]
        ]
    for name, found, saved in pairs:
        _require(_close(found, saved), f"experiment.json does not agree with {name}")
    _require(
        _close(effects["night_orders_per_user"]["lift_pct"], lift["lift_pct"], RATIO_TOLERANCE),
        "experiment.json does not agree with question 12",
    )
    for row in [*effects.values(), *experiment["weekly"]]:
        _check_difference("experiment.json", row, "value" if "free_value" in row else "per_user")


def _weeks_agree(experiment: dict[str, list[Row]], decision: dict[str, list[Row]]) -> None:
    """fee_decision.json follows the weeks of experiment.json, and ends at its totals."""
    weekly = {f"week {row['week']}": row for row in experiment["weekly"]}
    _require(
        list(weekly) == [f"week {week}" for week in NIGHT_WEEKS], "experiment.json: other weeks"
    )
    effects = {row["metric"]: row for row in experiment["effects"]}
    over_time = {(row["measure"], row["period"]): row for row in decision["over_time"]}
    ends = {
        "night orders per user": ("weeks 9 to 16", "night_orders_per_user"),
        "night contribution per user, before store cost": (
            "weeks 9 to 16",
            "night_contribution_per_user",
        ),
        "had ordered at night by the end of the period": ("week 16", "night_order_incidence"),
    }
    pairs = [
        (over_time["night orders per user", period], "value", row, "per_user")
        for period, row in weekly.items()
    ] + [
        (over_time[measure, period], "value", effects[metric], "value")
        for measure, (period, metric) in ends.items()
    ]
    for one, first, two, second in pairs:
        same = (
            _close(one[a], two[b], RATIO_TOLERANCE)
            for a, b in (
                (f"free_{first}", f"free_{second}"),
                (f"control_{first}", f"control_{second}"),
                ("low", "low"),
                ("high", "high"),
            )
        )
        _require(
            all(same), f"fee_decision.json does not agree with experiment.json: {one['period']}"
        )
    for row in over_time.values():
        _check_difference("fee_decision.json", row, "value")


def _check_difference(file: str, row: Row, suffix: str) -> None:
    """The difference is free minus ₹25, and stands inside its own range."""
    name = row.get("metric") or row.get("measure") or "a week"
    difference = row[f"free_{suffix}"] - row[f"control_{suffix}"]
    inside = row["low"] <= row["difference"] <= row["high"]
    same = _close(row["difference"], difference, RATIO_TOLERANCE)
    _require(same and inside, f"{file}: the difference of {name} does not fit its numbers")


def _close(one: float, two: float, tolerance: float = TOLERANCE) -> bool:
    """False for a missing number too."""
    return one is not None and two is not None and math.fabs(one - two) <= tolerance


# --- Words -------------------------------------------------------------------------------------


def check_words(tables: Tables, answers: Answers, experiment: Experiment) -> None:
    """The headings and sentences of the pages that are fixed, and not made from the numbers."""
    margins = {row["city"]: row["margin_per_order"] for row in answers[7]["results"]}
    last_weeks = explore(tables, Choice("Bengaluru", first_week=13)).margin_per_order
    groups = tables["night_groups"].groupby("experiment_group")["orders"].sum()
    claims = {
        "night delivery lost money": explore(tables, Choice()).margin < 0,
        "Gurugram and Hyderabad lose the most": set(sorted(margins, key=margins.get)[:2])
        == {"Gurugram", "Hyderabad"},
        "Bengaluru is close to break-even": -5 < margins["Bengaluru"] < 0,
        "Bengaluru lost about ₹4 in the last four weeks": round(last_weeks) == -4,
        "about 54% of night orders were free": round(100 * groups["free_delivery"] / groups.sum())
        == 54,
        "a night store costs ₹2,300 a night": bool(
            (tables["store_costs"]["store_cost"] == STORE_COST_A_WEEK).all()
        ),
        "the repeat rate of question 8 is 85.72%": answers[8]["answer"] == "85.72%",
    }
    wrong = [claim for claim, holds in claims.items() if not holds]
    _require(not wrong, f"the text of the pages does not fit: {', '.join(wrong)}")
    check_experiment_words(experiment)
