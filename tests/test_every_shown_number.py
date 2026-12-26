"""Change every number that the pages take from three files, one at a time. Does the app stop?

A list of planted errors only shows that the errors on the list are noticed. This looks at all the
numbers, and names those that can change without the app noticing.
"""

import copy
import json
import math

import pandas as pd
import pytest
from scipy import stats

from nightowl import (
    dashboard_decision,
    dashboard_experiment,
    dashboard_margins,
    saved_checks,
    saved_details,
    saved_ranges,
)
from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR
from nightowl.dashboard import read_tables

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)
EXPERIMENT, DECISION, ECONOMICS = views.EXPERIMENT_FILE, views.DECISION_FILE, views.ECONOMICS_FILE
# The range of a weekly gain in percent comes from a bootstrap. The app compares its ends with an
# approximation, so it cannot notice a change of 3% of an end. The tests of the ranges below show
# how large a change it does notice.
NOT_GUARDED = {(EXPERIMENT, "weekly", "lift_low"), (EXPERIMENT, "weekly", "lift_high")}


class Seen(dict):
    """A row that remembers which of its numbers were read."""

    def __init__(self, row):
        super().__init__(row)
        self.read = set()

    def __getitem__(self, key):
        self.read.add(key)
        return super().__getitem__(key)


class App:
    def __init__(self):
        self.reports = {
            name: json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))
            for name in views.REPORTS
        }
        self.tables = read_tables(self.reports[views.DASHBOARD_FILE])
        self.answers = {
            row["question_number"]: row for row in self.reports[views.ANSWERS_FILE]["answers"]
        }

    def parts(self):
        effects, decision = (self.reports[name]["tables"] for name in (EXPERIMENT, DECISION))
        return (
            dashboard_margins.read_margins(self.reports[ECONOMICS], effects, decision),
            dashboard_experiment.read_experiment(effects, decision),
        )

    def written(self) -> str:
        """Every text and table that is made from the three files."""
        margins, experiment = self.parts()
        return _flat(
            [
                dashboard_experiment.every_text(experiment),
                dashboard_margins.every_text(margins),
                [vars(part) for part in dashboard_decision.advice(margins, experiment)],
                dashboard_decision.see_refunds(margins),
            ]
        )

    def check(self) -> None:
        """What `load` does with the content of the files, the quickest check first."""
        effects, decision, economics = (
            self.reports[name]["tables"] for name in (EXPERIMENT, DECISION, ECONOMICS)
        )
        saved_ranges.check_ranges(effects, decision)
        saved_details.check_details(self.tables, self.answers, economics)
        margins, experiment = self.parts()
        dashboard_margins.check_words(margins)
        dashboard_decision.check_words(margins, experiment)
        saved_checks.check_economics(self.tables, self.answers, economics, effects, decision)
        saved_checks.check_agreement(self.tables, self.answers, effects, decision)
        saved_checks.check_words(self.tables, self.answers, experiment)


def _flat(part) -> str:
    if isinstance(part, pd.DataFrame):
        return part.to_csv()
    if isinstance(part, dict):
        return _flat([*part.items()])
    if isinstance(part, list | tuple):
        return "|".join(_flat(one) for one in part)
    return str(part)


@pytest.fixture(scope="module")
def app():
    return App()


def numbers_read(app, file) -> list[tuple[str, int, str]]:
    """Each number that the texts of the pages look at."""
    kept = app.reports[file]["tables"]
    seen = {name: [Seen(row) for row in rows] for name, rows in kept.items()}
    app.reports[file]["tables"] = seen
    try:
        app.written()
    finally:
        app.reports[file]["tables"] = kept
    return [
        (table, place, column)
        for table, rows in seen.items()
        for place, row in enumerate(rows)
        for column in sorted(row.read)
        if type(row[column]) in (int, float) and column != "week"
    ]


def changed(value: float, share: float) -> float:
    if isinstance(value, int):
        return value + (1 if share > 0 else -1)
    return value * (1 + share) or share


@pytest.mark.parametrize("share", [0.03, -0.03])
@pytest.mark.parametrize("file", [EXPERIMENT, DECISION, ECONOMICS])
def test_no_shown_number_can_change_unnoticed(app, file, share):
    before = app.written()
    missed, shown = set(), 0
    for table, place, column in numbers_read(app, file):
        row = app.reports[file]["tables"][table][place]
        value = row[column]
        row[column] = changed(value, share)
        try:
            if app.written() == before:
                continue
            shown += 1
            app.check()
        except (ValueError, KeyError):
            continue
        else:
            missed.add((file, table, column))
        finally:
            row[column] = value
    assert shown > 50
    assert missed == {place for place in NOT_GUARDED if place[0] == file}


def test_the_approved_numbers_pass(app):
    app.check()


# --- The middle of a range ---------------------------------------------------------------------


PLACES = [
    *((EXPERIMENT, *place[:4]) for place in saved_ranges.IN_EXPERIMENT),
    *((DECISION, *place[:4]) for place in saved_ranges.IN_DECISION),
]


def test_no_place_is_left_out():
    """The next test goes through the same list, so it would not miss an entry that is gone."""
    places = {(table, low) for table, _, low, *_ in saved_ranges.IN_EXPERIMENT}
    assert places == {
        ("effects", "low"),
        ("effects", "adjusted_low"),
        ("weekly", "low"),
        ("novelty", "low"),
        ("balance", "low"),
        ("projection", "low"),
    }
    places = {(table, low) for table, _, low, *_ in saved_ranges.IN_DECISION}
    assert places == {
        ("over_time", "low"),
        ("over_time", "free_low"),
        ("over_time", "control_low"),
        ("city_results", "low"),
        ("city_results", "widened_low"),
    }


def test_a_bootstrap_range_excuses_only_itself(app):
    """An adjusted range beside it must still have its value in the middle."""
    tables = tables_of(app)
    row = next(row for row in tables[0]["effects"] if row["adjusted_low"] is not None)
    row["interval_method"] = "bootstrap of users"
    saved_ranges.check_ranges(*tables)
    row["adjusted_low"] -= 0.01
    with pytest.raises(ValueError, match="a range in effects does not fit its adjusted_difference"):
        saved_ranges.check_ranges(*tables)


def tables_of(app):
    return [copy.deepcopy(app.reports[name]["tables"]) for name in (EXPERIMENT, DECISION)]


def rows_with_a_range(tables, low):
    return [row for row in tables if row[low] is not None]


@pytest.mark.parametrize(("file", "table", "value", "low", "high"), PLACES)
def test_every_row_with_a_range_is_checked_at_both_ends(app, file, table, value, low, high):
    tables = tables_of(app)
    rows = rows_with_a_range(tables[file == DECISION][table], low)
    rows = [
        row
        for row in rows
        if value != "difference" or "bootstrap" not in str(row.get("interval_method"))
    ]
    assert rows
    saved_ranges.check_ranges(*tables)
    for row in rows:
        for end in (low, high):
            for other in (row[end] + 0.01, None):
                kept, row[end] = row[end], other
                with pytest.raises(ValueError, match=f"{file}: a range in {table} does not fit"):
                    saved_ranges.check_ranges(*tables)
                row[end] = kept


# --- The width of a range ----------------------------------------------------------------------


@pytest.mark.parametrize("share", [0.99, 1.01], ids=["narrower", "wider"])
@pytest.mark.parametrize(("file", "table", "value", "low", "high"), PLACES)
def test_a_range_that_is_too_narrow_or_too_wide_is_noticed(
    app, file, table, value, low, high, share
):
    """The value stays exactly in the middle, so only its width is wrong."""
    tables = tables_of(app)
    rows = rows_with_a_range(tables[file == DECISION][table], low)
    rows = [row for row in rows if (table, row.get("metric")) != NO_PAGE_SHOWS]
    assert rows
    for row in rows:
        kept = row[low], row[high]
        row[low], row[high] = (row[value] + share * (end - row[value]) for end in kept)
        with pytest.raises(ValueError, match="fit"):
            saved_ranges.check_ranges(*tables)
        row[low], row[high] = kept
    saved_ranges.check_ranges(*tables)


# The only measure whose range comes from a bootstrap and has no standard error.
NO_PAGE_SHOWS = ("effects", "night_orders_per_night_customer")


def test_the_one_range_without_a_check_is_on_no_page(app):
    effects = app.reports[EXPERIMENT]["tables"]["effects"]
    assert [row["metric"] for row in effects if row["standard_error"] is None] == [NO_PAGE_SHOWS[1]]
    before = app.written()
    row = next(row for row in effects if row["metric"] == NO_PAGE_SHOWS[1])
    kept = dict(row)
    row.update(low=-1.0, high=1.0, difference=0.0)
    try:
        assert app.written() == before
    finally:
        row.update(kept)


@pytest.mark.parametrize("error", ["standard_error", "adjusted_standard_error"])
def test_a_missing_or_changed_standard_error_is_noticed(app, error):
    tables = tables_of(app)
    rows = [
        row
        for table in (*tables[0].values(), *tables[1].values())
        for row in table
        if row.get(error) is not None and "reading" not in row
    ]
    assert len(rows) >= 8
    for row in rows:
        kept = row[error]
        for other in (None, 1.01 * kept):
            row[error] = other
            with pytest.raises(ValueError, match="does not fit its"):
                saved_ranges.check_ranges(*tables)
        row[error] = kept


@pytest.mark.parametrize("change", [-1.0, 1.0])
@pytest.mark.parametrize("end", ["lift_low", "lift_high"])
def test_an_end_of_a_weekly_gain_that_is_a_point_off_is_noticed(app, end, change):
    tables = tables_of(app)
    for row in tables[0]["weekly"]:
        row[end] += change
        with pytest.raises(ValueError, match=f"the gain of week {row['week']}$"):
            saved_ranges.check_ranges(*tables)
        row[end] -= change


def test_a_weekly_gain_says_the_same_about_zero_as_its_difference(app):
    """Week 15 includes zero by less than half a point, and the caption names such weeks."""
    tables = tables_of(app)
    row = next(row for row in tables[0]["weekly"] if row["week"] == 15)
    assert -0.5 < row["lift_low"] < 0
    row["lift_low"] = 0.05
    with pytest.raises(ValueError, match="the gain of week 15$"):
        saved_ranges.check_ranges(*tables)


@pytest.mark.parametrize(
    ("table", "value", "low", "high", "shown"),
    [
        ("effects", "adjusted_difference", "adjusted_low", "adjusted_high", 4),
        ("novelty", "difference", "low", "high", 1),
    ],
)
def test_a_result_that_moves_together_with_its_range_is_noticed(
    app, table, value, low, high, shown
):
    """The range still fits the value and the standard error. Only the p-value tells."""
    tables = tables_of(app)
    p_value = "adjusted_p" if table == "effects" else "p_value"
    rows = [row for row in tables[0][table] if row[p_value] is not None]
    assert len(rows) == shown
    for row in rows:
        kept, step = dict(row), 0.02 * abs(row[value])
        for end in (value, low, high):
            row[end] += step
        with pytest.raises(ValueError, match=f"not fit its p-value: {value} in {table}"):
            saved_ranges.check_ranges(*tables)
        row.update(kept)
    saved_ranges.check_ranges(*tables)


@pytest.mark.parametrize("view", list(saved_ranges.VIEWS))
def test_the_ranges_of_the_cities_are_as_wide_together_as_that_of_the_experiment(app, view):
    """Both ranges of each city are 1% too wide, so only the comparison with the whole tells."""
    tables = tables_of(app)
    for row in tables[1]["city_results"]:
        if row["view"] == view and row["low"] is not None:
            for end in ("low", "high", "widened_low", "widened_high"):
                row[end] = row["result"] + 1.01 * (row[end] - row["result"])
    with pytest.raises(ValueError, match=f"does not fit: all cities, {view}$"):
        saved_ranges.check_ranges(*tables)


@pytest.mark.parametrize("share", [0.1, 0.75])
@pytest.mark.parametrize("scenario", [dashboard_margins.PAID, dashboard_margins.FREE])
def test_one_city_cannot_be_too_narrow_while_another_one_makes_up_for_it(app, scenario, share):
    """All cities together keep the right width, and each widened range the right factor."""
    tables = tables_of(app)
    narrow, wide = (
        next(
            row
            for row in tables[1]["city_results"]
            if (row["view"], row["scenario"], row["city"]) == ("official", scenario, city)
        )
        for city in ("Gurugram", "Hyderabad")
    )
    half, other = ((row["high"] - row["low"]) / 2 for row in (narrow, wide))
    more = math.sqrt(other**2 + (1 - share**2) * half**2) / other
    for row, factor in ((narrow, share), (wide, more)):
        for end in ("low", "high", "widened_low", "widened_high"):
            row[end] = row["result"] + factor * (row[end] - row["result"])
    with pytest.raises(ValueError, match="does not fit: one city against another, official"):
        saved_ranges.check_ranges(*tables)


@pytest.mark.parametrize("terms", [6.0, 5.0])
def test_the_p_value_of_the_joint_test_follows_from_its_statistic(app, terms):
    tables = tables_of(app)
    row = next(r for r in tables[0]["balance"] if r["variable"] == "joint test, HC2 robust")
    row["df_terms"] = terms
    if terms == 6.0:
        row["p_value"] *= 1.05
    else:  # exactly what the short sum gives for four terms, which is not the test with five
        half = row["statistic"] * terms / 2
        row["p_value"] = math.exp(-half) * (1 + half)
    with pytest.raises(ValueError, match="the p-value of the joint test"):
        saved_ranges.check_ranges(*tables)


@pytest.mark.parametrize("freedom", [1_500, 8_967, 41_543.08])
@pytest.mark.parametrize("normal", [saved_ranges.ONE, saved_ranges.ONE_OF_EIGHT])
def test_the_series_gives_the_quantiles_of_scipy(freedom, normal):
    exact = stats.t.ppf(stats.norm.cdf(normal), freedom)
    assert saved_ranges.quantile(freedom, normal) == pytest.approx(exact, rel=1e-8)
    assert saved_ranges.quantile(None) == pytest.approx(stats.norm.ppf(0.975), rel=1e-12)
    assert stats.norm.cdf(saved_ranges.ONE_OF_EIGHT) == pytest.approx(1 - 0.05 / 8 / 2, rel=1e-12)


@pytest.mark.parametrize("side", ["free", "control"])
def test_the_groups_before_the_launch_give_their_difference(app, side):
    tables = tables_of(app)
    rows = [row for row in tables[0]["balance"] if row["difference"] is not None]
    assert len(rows) == 8
    for row in rows:
        row[side] += 0.001
        with pytest.raises(ValueError, match="the two groups before the launch"):
            saved_ranges.check_ranges(*tables)
        row[side] -= 0.001
