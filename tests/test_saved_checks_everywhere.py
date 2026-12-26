"""The checks between files look at every week, group, fee and city, and not only at one of each.

A reviewer narrowed the checks one by one, for example to the free group or to the first week. The
tests of single damages did not notice that. Here, each place is damaged in turn.
"""

import copy
import itertools
import json

import pytest

from nightowl import saved_checks
from nightowl.config import OUTPUT_DIR
from nightowl.dashboard import CITIES, NIGHT_HOURS, read_tables
from nightowl.dashboard_experiment import IN_THE_WEEK, SO_FAR, WEEKS

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)
NAMES = ("dashboard", "answers", "experiment", "fee_decision", "unit_economics")
TABLES = NAMES[2:]
SIDES, HALVES = ("free", "control"), ("early", "late")
PERIODS = {"early": "weeks 9 to 12", "late": "weeks 13 to 16"}


@pytest.fixture(scope="module")
def approved():
    return {
        name: json.loads((OUTPUT_DIR / f"{name}.json").read_text(encoding="utf-8"))
        for name in NAMES
    }


@pytest.fixture
def found(approved):
    """Copies that a test may change."""
    return {name: copy.deepcopy(approved[name]["tables"]) for name in TABLES}


@pytest.fixture(scope="module")
def explore_tables(approved):
    return read_tables(approved["dashboard"])


def row_of(rows, **where):
    return next(row for row in rows if all(row[key] == value for key, value in where.items()))


def over_time(found, measure, period):
    return row_of(found["fee_decision"]["over_time"], measure=measure, period=period)


def fade_fits(found):
    saved_checks._fade_fits(found["experiment"])


def periods_fit(found):
    saved_checks._periods_fit(found["experiment"], found["fee_decision"])


# --- The experiment, week by week --------------------------------------------------------------


def test_the_approved_weeks_and_periods_fit(found):
    fade_fits(found)
    periods_fit(found)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("week", WEEKS)
def test_the_orders_of_every_week_and_group_are_checked(found, week, side):
    row_of(found["experiment"]["weekly"], week=week)[f"{side}_orders"] += 1
    with pytest.raises(ValueError, match=f"orders per user, week {week}"):
        fade_fits(found)


@pytest.mark.parametrize("week", WEEKS)
def test_the_lift_of_every_week_and_both_ends_of_its_range_are_checked(found, week):
    row = row_of(found["experiment"]["weekly"], week=week)
    lift, low, high = row["lift_pct"], row["lift_low"], row["lift_high"]
    row.update(lift_pct=(lift + high) / 2)
    with pytest.raises(ValueError, match=f"do not give: the lift of week {week}"):
        fade_fits(found)
    for ends in ({"lift_low": lift + 0.1}, {"lift_high": lift - 0.1}):
        row.update({"lift_pct": lift, "lift_low": low, "lift_high": high} | ends)
        with pytest.raises(ValueError, match=f"the lift of week {week} is outside its range"):
            fade_fits(found)


@pytest.mark.parametrize("side", SIDES)
def test_both_halves_of_each_group_are_the_sum_of_their_weeks(found, side):
    """Both halves move together, so the drop between them stays the same."""
    for half in HALVES:
        found["experiment"]["novelty"][0][f"{side}_{half}_per_user"] += 0.01
    with pytest.raises(ValueError, match=f"do not give: {side}_early_per_user"):
        fade_fits(found)


@pytest.mark.parametrize("end", [("low", 0.001), ("high", -0.001)])
def test_the_drop_stands_inside_both_ends_of_its_range(found, end):
    [drop], (name, step) = found["experiment"]["novelty"], end
    drop[name] = drop["difference"] + step
    with pytest.raises(ValueError, match="the drop is outside its range"):
        fade_fits(found)


# --- Weeks and periods -------------------------------------------------------------------------


@pytest.mark.parametrize("half", HALVES)
@pytest.mark.parametrize("side", SIDES)
def test_each_half_of_each_group_is_that_of_the_fade(found, side, half):
    over_time(found, "night orders per user", PERIODS[half])[f"{side}_value"] += 0.001
    with pytest.raises(ValueError, match=f"do not fit: orders per user, {PERIODS[half]}"):
        periods_fit(found)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize(
    ("period", "week"), [("week 9", 9), ("weeks 9 to 12", 12), ("weeks 9 to 16", 16)]
)
def test_users_who_ordered_are_the_same_in_both_counts(found, period, week, side):
    over_time(found, IN_THE_WEEK, period)[f"{side}_value"] -= 0.0005
    with pytest.raises(ValueError, match=f"do not fit: first orders, week {week}"):
        periods_fit(found)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("week", WEEKS)
def test_no_week_has_more_users_than_all_weeks_so_far(found, week, side):
    so_far = over_time(found, SO_FAR, f"week {week}")[f"{side}_value"]
    over_time(found, IN_THE_WEEK, f"week {week}")[f"{side}_value"] = so_far + 0.0005
    with pytest.raises(ValueError, match=f"more users in week {week} than so far"):
        periods_fit(found)


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("week", WEEKS[1:])
def test_users_who_ordered_so_far_never_become_fewer(found, week, side):
    before = over_time(found, SO_FAR, f"week {week - 1}")[f"{side}_value"]
    over_time(found, SO_FAR, f"week {week}")[f"{side}_value"] = before - 0.0005
    with pytest.raises(ValueError, match="first orders become fewer"):
        periods_fit(found)


# --- Cities and fees ---------------------------------------------------------------------------


def by_number(approved):
    return {row["question_number"]: copy.deepcopy(row) for row in approved["answers"]["answers"]}


@pytest.mark.parametrize("city", CITIES)
def test_every_city_is_that_of_question_7(approved, found, city):
    answers = by_number(approved)
    row_of(answers[7]["results"], city=city)["margin"] += 1
    with pytest.raises(ValueError, match=f"does not agree with: question 7, {city}"):
        saved_checks._build_up_agrees(answers, found["unit_economics"])


@pytest.mark.parametrize("period", ["night", "day"])
@pytest.mark.parametrize(
    ("question", "column"),
    [(4, "orders"), (4, "gmv"), (6, "contribution_before_store_cost")],
)
def test_night_and_day_are_those_of_questions_4_and_6(approved, found, question, column, period):
    answers = by_number(approved)
    row_of(answers[question]["results"], period=period)[column] += 1
    with pytest.raises(ValueError, match=f"does not agree with: question {question}, {period}"):
        saved_checks._build_up_agrees(answers, found["unit_economics"])


@pytest.mark.parametrize("column", ["orders", "direct_contribution", "margin"])
@pytest.mark.parametrize(("city", "hour"), list(itertools.product(CITIES, NIGHT_HOURS)))
def test_every_city_and_hour_is_that_of_explore(explore_tables, found, city, hour, column):
    economics = found["unit_economics"]
    row_of(economics["night_by_city_hour"], city=city, hour_band=hour)[column] += 1
    with pytest.raises(ValueError, match=f"does not agree with Explore: {city} {hour}"):
        saved_checks._hours_agree(explore_tables, economics)


@pytest.mark.parametrize("column", ["store_nights", "orders", "break_even_orders"])
@pytest.mark.parametrize("city", ["All", *CITIES])
def test_the_break_even_of_every_city_is_checked(explore_tables, found, city, column):
    economics = found["unit_economics"]
    row_of(economics["break_even"], city=city)[column] += 1
    with pytest.raises(ValueError, match=f"the break-even does not fit: {city}, "):
        saved_checks._break_even_agrees(explore_tables, economics)


def test_every_projection_is_what_its_orders_earn_minus_the_stores(found):
    rows = found["fee_decision"]["city_results"]
    assert len(rows) == 36
    for row in rows:
        row["contribution"] += 1
        with pytest.raises(ValueError, match=f"{row['view']}, {row['scenario']}, {row['city']}"):
            saved_checks._projections_agree(
                found["unit_economics"], found["experiment"], found["fee_decision"]
            )
        row["contribution"] -= 1


def test_the_store_cost_of_every_projection_is_that_of_the_city(found):
    """The row still adds up: only the cost of the stores is another one."""
    for row in found["fee_decision"]["city_results"]:
        approved = {name: row[name] for name in ("contribution", "night_store_cost")}
        row.update({name: value + 1 for name, value in approved.items()})
        with pytest.raises(ValueError, match=f"{row['view']}, {row['scenario']}, {row['city']}"):
            saved_checks._projections_agree(
                found["unit_economics"], found["experiment"], found["fee_decision"]
            )
        row.update(approved)


@pytest.mark.parametrize("week", WEEKS)
def test_every_week_of_bengaluru_is_that_of_explore(explore_tables, found, week):
    economics = found["unit_economics"]
    row_of(economics["night_by_city_week"], city="Bengaluru", week=week)["margin_per_order"] += 0.02
    with pytest.raises(ValueError, match=f"does not agree with Explore: week {week}$"):
        saved_checks._hours_agree(explore_tables, economics)


@pytest.mark.parametrize(
    ("fee", "city"), list(itertools.product(("everyone pays ₹25", "everyone free"), CITIES))
)
def test_22_percent_of_refunds_is_checked_for_each_fee_and_city(found, fee, city):
    """The row still adds up: only its place between the other two views is wrong."""
    row = row_of(
        found["fee_decision"]["city_results"],
        view="after 22% of refunds",
        scenario=fee,
        city=city,
    )
    row.update(contribution=row["contribution"] + 1, result=row["result"] + 1)
    with pytest.raises(ValueError, match=f"22% of refunds, {fee}, {city}"):
        saved_checks._projections_agree(
            found["unit_economics"], found["experiment"], found["fee_decision"]
        )
