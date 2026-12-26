"""The last details: an audit found that these could change on a page without being noticed."""

import copy
import json
import random
import shutil

import pytest

from nightowl import dashboard_views as views
from nightowl import saved_details
from nightowl.answers import read_questions
from nightowl.approved import OTHERS
from nightowl.config import OUTPUT_DIR, RAW_DIR
from nightowl.dashboard import CITIES, DAY_HOURS, EVERYONE, TOTALS
from nightowl.pipeline import ISSUES
from nightowl.saved_words import WordsNoLongerFit, require
from tests.conftest import sign

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)


@pytest.fixture(scope="module")
def approved():
    saved = views.load(OUTPUT_DIR)
    economics = json.loads((OUTPUT_DIR / views.ECONOMICS_FILE).read_text(encoding="utf-8"))
    return saved.tables, saved.answers, economics["tables"]


@pytest.fixture
def found(approved):
    """Copies that a test may change."""
    return copy.deepcopy(approved)


def assert_refused(found, problem, error=ValueError):
    with pytest.raises(error, match=problem):
        saved_details.check_details(*found)


def test_the_approved_details_pass(found):
    saved_details.check_details(*found)


# --- Every row once --------------------------------------------------------------------------

IN_LISTS = (views.EXPERIMENT_FILE, views.DECISION_FILE, views.ECONOMICS_FILE)
TABLES = [
    (name, table)
    for name in IN_LISTS
    if (OUTPUT_DIR / name).exists()
    for table in json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))["tables"]
]


@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize(("name", "table"), TABLES)
def test_a_second_row_with_other_numbers_is_refused(tmp_path, name, table, before):
    """A check that puts rows under their names would see only one of the two."""
    for file in views.FILES:
        shutil.copyfile(OUTPUT_DIR / file, tmp_path / file)
    report = json.loads((tmp_path / name).read_text(encoding="utf-8"))
    rows = report["tables"][table]
    other = {
        column: value * 1.5 if isinstance(value, float) else value
        for column, value in rows[0].items()
    }
    rows.insert(0 if before else 1, {**other, "conclusion": "another"})
    with pytest.raises(ValueError, match=f"{name}: a row stands there twice: {table}$"):
        saved_details.check_once({name: report["tables"]})
    (tmp_path / name).write_text(json.dumps(report), encoding="utf-8")
    sign(tmp_path)
    with pytest.raises(ValueError) as refused:
        views.load(tmp_path)
    assert OTHERS not in str(refused.value)


@pytest.mark.parametrize(("name", "table"), TABLES)
def test_a_second_row_at_the_end_is_refused(tmp_path, name, table):
    """A check of the first rows only would not see it."""
    report = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))
    rows = report["tables"][table]
    rows.append(
        {
            column: value * 1.5 if isinstance(value, float) else value
            for column, value in rows[0].items()
        }
    )
    with pytest.raises(ValueError, match=f"{name}: a row stands there twice: {table}$"):
        saved_details.check_once({name: report["tables"]})
    assert_not_loaded(tmp_path, name, report)


@pytest.mark.parametrize(("name", "table"), TABLES)
def test_a_second_row_with_one_more_column_is_refused(tmp_path, name, table):
    """The column is one that names rows elsewhere, so the two rows have different names."""
    report = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))
    rows = report["tables"][table]
    added = next(column for column in saved_details.NAMES if column not in rows[0])
    rows.append({**rows[0], added: "x"})
    with pytest.raises(ValueError, match=f"{name}: rows with different columns: {table}$"):
        saved_details.check_once({name: report["tables"]})
    assert_not_loaded(tmp_path, name, report)


@pytest.mark.parametrize(("name", "table"), TABLES)
def test_a_second_row_with_one_column_swapped_is_refused(tmp_path, name, table):
    """It has as many columns as the others, so a check that only counts them would not see it."""
    report = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))
    rows = report["tables"][table]
    added = next(column for column in saved_details.NAMES if column not in rows[0])
    *kept, _ = rows[0]
    rows.append({**{column: rows[0][column] for column in kept}, added: "x"})
    assert len(rows[-1]) == len(rows[0])
    with pytest.raises(ValueError, match=f"{name}: rows with different columns: {table}$"):
        saved_details.check_once({name: report["tables"]})
    # In two tables an earlier check needs the lost column. The pages refuse any error alike.
    needed = table in ("weekly", "night_by_city_hour")
    assert_not_loaded(tmp_path, name, report, KeyError if needed else ValueError)


@pytest.mark.parametrize(("name", "table"), TABLES)
def test_a_row_with_one_more_column_is_refused_wherever_it_stands(tmp_path, name, table):
    """Between the others too: a check of the first and the last row only would not see it."""
    report = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))
    rows = report["tables"][table]
    added, other = [column for column in saved_details.NAMES if column not in rows[0]][:2]
    wrong = {**rows[0], added: "x"}
    if len(rows) == 1:
        # Then another good row is needed, or there is no place between two.
        rows = [{**row, other: number} for number, row in enumerate(rows * 2)]
        wrong = {**wrong, other: 2}
    for place in range(len(rows) + 1):
        report["tables"][table] = [*rows[:place], wrong, *rows[place:]]
        with pytest.raises(ValueError, match=f"{name}: rows with different columns: {table}$"):
            saved_details.check_once({name: report["tables"]})
    report["tables"][table] = [rows[0], wrong, *rows[1:]]
    assert_not_loaded(tmp_path, name, report)


@pytest.mark.parametrize(("name", "table"), TABLES)
def test_every_column_of_every_row_counts(name, table):
    """Not only the first rows, the number of columns, or the columns in NAMES."""
    rows = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))["tables"][table]
    if len(rows) == 1:
        added = next(column for column in saved_details.NAMES if column not in rows[0])
        rows = [{**rows[0], added: number} for number in range(2)]
    assert "note" not in {*rows[0], *saved_details.NAMES}
    saved_details.check_once({name: {table: rows}})
    for place, row in enumerate(rows):
        lost = [{key: row[key] for key in row if key != column} for column in row]
        renamed = [{key + "2" * (key == column): row[key] for key in row} for column in row]
        for changed in [*lost, *renamed, {**row, "note": "x"}]:
            different = [*rows[:place], changed, *rows[place + 1 :]]
            with pytest.raises(ValueError, match=f"{name}: rows with different columns: {table}$"):
                saved_details.check_once({name: {table: different}})


@pytest.mark.parametrize(("name", "table"), TABLES)
def test_every_row_may_stand_only_once_whatever_else_it_says(name, table):
    """Every row again in every place, with another value in every column that is no name."""
    rows = json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))["tables"][table]
    for row in rows:
        again = {key: row[key] if key in saved_details.NAMES else "another" for key in row}
        for place in range(len(rows) + 1):
            twice = [*rows[:place], again, *rows[place:]]
            with pytest.raises(ValueError, match=f"{name}: a row stands there twice: {table}$"):
                saved_details.check_once({name: {table: twice}})


def test_every_table_with_rows_is_looked_at(monkeypatch):
    """The app hands over every table of the three files that hold lists."""
    asked = []
    monkeypatch.setattr(saved_details, "check_once", asked.append)
    views.load(OUTPUT_DIR)
    files = {file: json.loads((OUTPUT_DIR / file).read_text(encoding="utf-8")) for file in IN_LISTS}
    assert asked == [{file: report["tables"] for file, report in files.items()}]


@pytest.mark.parametrize("place", ["first", "last"])
def test_all_files_and_tables_are_compared_in_one_call(place):
    """A wrong table is found among all others, whichever it is."""
    files = {
        file: json.loads((OUTPUT_DIR / file).read_text(encoding="utf-8"))["tables"]
        for file in IN_LISTS
    }
    saved_details.check_once(files)
    for name, table in TABLES:
        rows = files[name][table]
        wrong = {**rows[0], "note": "x"}
        twice = [rows[0], *rows] if place == "first" else [*rows, rows[0]]
        with pytest.raises(ValueError, match=f"{name}: a row stands there twice: {table}$"):
            saved_details.check_once({**files, name: {**files[name], table: twice}})
        if len(rows) > 1:
            different = [wrong, *rows[1:]] if place == "first" else [*rows[1:], wrong]
            with pytest.raises(ValueError, match=f"{name}: rows with different columns: {table}$"):
                saved_details.check_once({**files, name: {**files[name], table: different}})


def assert_not_loaded(folder, name, report, error=ValueError):
    """The checks of the content must notice it, and not only the last one, of the whole file."""
    for file in views.FILES:
        shutil.copyfile(OUTPUT_DIR / file, folder / file)
    (folder / name).write_text(json.dumps(report), encoding="utf-8")
    sign(folder)
    with pytest.raises(error) as refused:
        views.load(folder)
    assert OTHERS not in str(refused.value)


# --- Wording ---------------------------------------------------------------------------------


@pytest.mark.parametrize("number", range(1, 13))
def test_another_question_is_refused(found, number):
    found[1][number]["question"] += "?"
    assert_refused(found, "other wording than approved: the 12 questions$", WordsNoLongerFit)


@pytest.mark.parametrize("column", ["issue", "fix"])
def test_another_step_of_the_cleaning_is_refused(found, column):
    for row in range(len(ISSUES)):
        kept = found[0]["cleaning"].loc[row, column]
        found[0]["cleaning"].loc[row, column] = f"{kept}."
        assert_refused(found, "than approved: the steps of the cleaning$", WordsNoLongerFit)
        found[0]["cleaning"].loc[row, column] = kept


@pytest.mark.skipif(not (RAW_DIR / "questions.md").exists(), reason="data/raw is missing")
def test_the_questions_are_those_of_the_supplied_file():
    questions = read_questions(RAW_DIR)
    assert len(questions) == 12
    assert saved_details.fingerprint(list(questions.values())) == saved_details.QUESTIONS_SHA256


def test_the_steps_are_those_of_the_pipeline():
    steps = [" ".join(issue[:3]) for issue in ISSUES]
    assert saved_details.fingerprint(steps) == saved_details.CLEANING_SHA256


def test_every_failed_claim_is_named():
    require({"one": True}, "about")
    with pytest.raises(WordsNoLongerFit, match="^about: two, three$"):
        require({"one": True, "two": False, "three": False}, "about", WordsNoLongerFit)


# --- Answers ---------------------------------------------------------------------------------


@pytest.mark.parametrize("place", range(4))
def test_another_rank_of_a_city_is_refused(found, place):
    found[1][7]["results"][place]["margin_rank"] += 1
    assert_refused(found, "question 7 does not fit its numbers: the ranks$")


def test_cities_in_another_order_are_refused(found):
    """The ranks are right, and the cities are not in their order."""
    rows = found[1][7]["results"]
    rows[2]["margin_per_order"], rows[3]["margin_per_order"] = (
        rows[3]["margin_per_order"],
        rows[2]["margin_per_order"],
    )
    assert_refused(found, "question 7 does not fit its numbers: the ranks$")


@pytest.mark.parametrize("end", ["low", "high"])
def test_the_note_of_question_7_is_what_m2_worked_out(found, end):
    row = next(row for row in found[2]["ranges"] if row["measure"] == "Hyderabad minus Gurugram")
    row[end] += 0.01
    assert_refused(found, "question 7 does not fit its numbers: the note$")


def test_another_note_of_question_7_is_refused(found):
    found[1][7]["note"] = found[1][7]["note"].replace("not proven", "proven")
    assert_refused(found, "question 7 does not fit its numbers: the note$")


@pytest.mark.parametrize(
    ("number", "column", "problem"),
    [
        (1, "delivered_orders", "question 1$"),
        (10, "raw_rows", "question 10, raw rows, question 10, order IDs$"),
        (10, "different_order_ids", "question 10, order IDs$"),
        (10, "duplicate_rows", "question 10, order IDs, question 10, duplicates$"),
        (10, "exact_copies_only", "question 10, exact copies$"),
        (11, "utc_rows", "question 11$"),
    ],
)
def test_the_answers_about_raw_rows_are_those_of_the_cleaning(found, number, column, problem):
    found[1][number]["results"][0][column] += 1
    assert_refused(found, f"do not agree with the cleaning: {problem}")


# --- Behind the filters ------------------------------------------------------------------------


@pytest.mark.parametrize("column", TOTALS)
@pytest.mark.parametrize("hours", DAY_HOURS)
@pytest.mark.parametrize("city", CITIES)
def test_the_day_hours_of_every_city_are_those_of_m2(found, city, hours, column):
    table = found[0]["day_hours"]
    here = (table["city"] == city) & (table["hour_band"] == hours) & (table["week"] == 12)
    table.loc[table[here].index[0], column] += 1
    assert_refused(found, f"hold different totals: {city} {hours}$")


def test_two_swapped_bands_of_the_day_are_noticed(found):
    """Every total stays the same, so no other check sees it."""
    table = found[0]["day_hours"]
    names = {"06-11": "12-16", "12-16": "06-11"}
    table["hour_band"] = table["hour_band"].replace(names)
    assert_refused(found, "hold different totals: .*06-11.*12-16")


def test_before_the_launch_no_other_file_knows_the_hours_of_the_day(found):
    """The known limit: a swap within weeks 1 to 8 is not noticed."""
    table = found[0]["day_hours"]
    early = table["week"] < 9
    names = {"06-11": "12-16", "12-16": "06-11"}
    table.loc[early, "hour_band"] = table.loc[early, "hour_band"].replace(names)
    saved_details.check_details(*found)


def rates_of(found, city="Mumbai", hours="night"):
    table = found[0]["repeat_rates"]
    here = (table["city"] == city) & (table["hours"] == hours)
    here &= (table["first_week"] == 9) & (table["last_week"] == 16)
    return table, table[here].set_index("experiment_group").index, table[here].index


@pytest.mark.parametrize("step", [-2.0, 2.0])
def test_a_rate_that_its_groups_do_not_give_is_refused(found, step):
    table, groups, rows = rates_of(found)
    assert set(groups) == {EVERYONE, "free_delivery", "control"}
    for row in rows:
        table.loc[row, "repeat_rate_pct"] += step
        assert_refused(found, "everyone stands between the two groups$")
        table.loc[row, "repeat_rate_pct"] -= step


def test_most_wrong_rates_are_noticed_wherever_they_stand(approved):
    """Not all: the groups only say about where the rate of everyone must be."""
    table = approved[0]["repeat_rates"]
    rng = random.Random(3)
    known = table.index[table["repeat_rate_pct"].between(6, 94)]
    noticed = 0
    for row in rng.sample(list(known), 200):
        wrong = table.copy()
        wrong.loc[row, "repeat_rate_pct"] += rng.choice([-5, 5])
        try:
            saved_details._check_repeat_rates(wrong)
        except ValueError:
            noticed += 1
    assert noticed >= 180


def test_a_rate_with_more_decimals_than_approved_is_refused(found):
    """With two decimals, the number of customers behind it could be worked out."""
    table, _, rows = rates_of(found)
    table.loc[rows[0], "repeat_rate_pct"] += 0.01
    assert_refused(found, "this does not hold: no more than one decimal$")
