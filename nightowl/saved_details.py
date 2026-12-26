"""The last details that a page shows: wording, ranks, rows of the raw file, day hours and rates.

An audit changed the saved results in more than 4,000 places and signed them again. The changes
that reached a page without being noticed were of these kinds, and of the ranges in saved_ranges.
"""

import hashlib
from typing import Any

import pandas as pd

from nightowl import dashboard_quality as quality
from nightowl.answers import QUESTIONS
from nightowl.dashboard import CITIES, EVERYONE, LAUNCH_WEEK, TOTALS, Tables
from nightowl.model import EXPERIMENT_GROUPS
from nightowl.saved_words import WordsNoLongerFit, require

Row = dict[str, Any]

# Of the 12 questions in questions.md, and of the names and remedies of the cleaning steps. The app
# may not read the supplied files. Tests compare both with their sources.
QUESTIONS_SHA256 = "64ad4f381b0bc4b162727d39ab72810fe94f1b8fa213da430da7d487f19a8433"
CLEANING_SHA256 = "8dc3def870b465382ac8dfeacfb8e8560a91c931a728c4ec874b91e3e12af350"
TOLERANCE = 1e-3
# Every user is in one of two groups of nearly the same size. So the rate of both together stands
# close to the middle: neither group has less than 40% of the customers.
FROM_THE_MIDDLE = 0.1
# What a row is about. Together these name one row in every table that is a list.
NAMES = [
    *("view", "scenario", "city", "hour_band", "store_id", "stores", "week", "period"),
    *("measure", "resampled_by", "metric", "variable", "experiment_group"),
]


def fingerprint(texts: list[str]) -> str:
    return hashlib.sha256("\n".join(texts).encode("utf-8")).hexdigest()


def check_once(files: dict[str, dict[str, list[Row]]]) -> None:
    """No table has two rows about the same thing. Of two, some checks would see only the last.

    All rows of a table have the same columns. One more column could give the second row new names.
    """
    for file, tables in files.items():
        names = {
            table: [tuple(row.get(name) for name in NAMES) for row in rows]
            for table, rows in tables.items()
        }
        require(
            {table: len(set(found)) == len(found) for table, found in names.items()},
            f"{file}: a row stands there twice",
        )
        require(
            {table: len({frozenset(row) for row in rows}) <= 1 for table, rows in tables.items()},
            f"{file}: rows with different columns",
        )


def check_details(tables: Tables, answers: dict[int, Row], economics: dict[str, list[Row]]) -> None:
    _check_wording(tables, answers)
    _check_question_7(answers[7], pd.DataFrame(economics["ranges"]))
    _check_rows_of_the_raw_file(answers)
    _check_day_hours(tables["day_hours"], pd.DataFrame(economics["all_orders_by_city_band"]))
    _check_repeat_rates(tables["repeat_rates"])


def _check_wording(tables: Tables, answers: dict[int, Row]) -> None:
    questions = [entry["question"] for entry in answers.values()]
    steps = tables["cleaning"][["rule", "issue", "fix"]].itertuples(index=False, name=None)
    require(
        {
            "the 12 questions": fingerprint(questions) == QUESTIONS_SHA256,
            "the steps of the cleaning": fingerprint([" ".join(step) for step in steps])
            == CLEANING_SHA256,
        },
        "other wording than approved",
        WordsNoLongerFit,
    )


def _check_question_7(entry: Row, ranges: pd.DataFrame) -> None:
    """The lowest city comes first, and the note gives the range that M2 worked out."""
    table = pd.DataFrame(entry["results"])
    require(
        {
            "the ranks": list(table["margin_rank"]) == list(range(1, len(CITIES) + 1))
            and table["margin_per_order"].is_monotonic_increasing,
            "the note": entry["note"] == QUESTIONS["q07"].note(table, ranges),
        },
        "question 7 does not fit its numbers",
    )


def _check_rows_of_the_raw_file(answers: dict[int, Row]) -> None:
    """The counts of questions 1, 10 and 11 are those of the page about the data."""
    [rows], facts = answers[10]["results"], quality.FACTS
    require(
        {
            "question 1": answers[1]["results"][0]["delivered_orders"] == facts["clean_orders"],
            "question 10, raw rows": rows["raw_rows"] == facts["raw_rows"],
            "question 10, order IDs": rows["raw_rows"] - rows["different_order_ids"]
            == rows["duplicate_rows"],
            "question 10, duplicates": rows["duplicate_rows"] == facts["duplicates"],
            "question 10, exact copies": rows["exact_copies_only"] == facts["duplicates_identical"],
            "question 11": answers[11]["results"][0]["utc_rows"] == facts["utc_rows"],
        },
        "the answers do not agree with the cleaning",
    )


def _check_day_hours(hours: pd.DataFrame, economics: pd.DataFrame) -> None:
    """Since the launch, M2 has the same totals. Before it, no other file knows the hours."""
    keys = ["city", "hour_band"]
    found = hours[hours["week"] >= LAUNCH_WEEK].groupby(keys)[TOTALS].sum()
    expected = economics.set_index(keys)[TOTALS].reindex(found.index)
    same = ((found - expected).abs() <= TOLERANCE).all(axis=1)
    require(
        {" ".join(place): bool(holds) for place, holds in same.items()},
        "day_hours and unit_economics.json hold different totals",
    )


def _check_repeat_rates(table: pd.DataFrame) -> None:
    """No more decimals than approved, and everyone together between the two groups."""
    rates = table.dropna(subset="repeat_rate_pct")
    decimals = (rates["repeat_rate_pct"].round(1) - rates["repeat_rate_pct"]).abs() < 1e-9
    place = ["hours", "city", "first_week", "last_week"]
    wide = rates.pivot(index=place, columns="experiment_group", values="repeat_rate_pct").dropna()
    both = wide[list(EXPERIMENT_GROUPS)]
    apart = both.max(axis=1) - both.min(axis=1)
    # Rates of few customers are whole percents, and may be half a point off. Others have a decimal.
    # Everyone has more customers than either group: with a decimal there, it has one as well.
    whole = wide % 1 == 0
    whole[EVERYONE] = whole.all(axis=1)
    off = whole * 0.45 + 0.05
    rounding = off[EVERYONE] + off[list(EXPERIMENT_GROUPS)].mean(axis=1)
    gap = (wide[EVERYONE] - both.mean(axis=1)).abs()
    require(
        {
            "no more than one decimal": bool(decimals.all()),
            "everyone stands between the two groups": bool(
                (gap <= FROM_THE_MIDDLE * apart + rounding + TOLERANCE).all()
            ),
        },
        "repeat_rates: this does not hold",
    )
