"""The app refuses results that are damaged, incomplete, or do not belong together."""

import json
import random
import shutil
from pathlib import Path

import pandas as pd
import pytest

from nightowl import dashboard_views as views
from nightowl import saved_checks
from nightowl.config import OUTPUT_DIR
from tests.conftest import sign

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)
DASHBOARD, ANSWERS, EXPERIMENT, DECISION = views.REPORTS


@pytest.fixture
def folder(tmp_path):
    for name in views.FILES:
        shutil.copyfile(OUTPUT_DIR / name, tmp_path / name)
    return tmp_path


def edit(folder, name, change) -> None:
    """Change a report and sign it, so that only the checks of its content can notice."""
    path = folder / name
    report = json.loads(path.read_text(encoding="utf-8"))
    change(report["answers"] if name == ANSWERS else report["tables"])
    path.write_text(json.dumps(report), encoding="utf-8")
    sign(folder)


def assert_refused(folder, problem) -> None:
    with pytest.raises(ValueError, match=problem):
        views.load(folder)


# --- Origin ----------------------------------------------------------------------------------


def test_the_approved_results_are_accepted(folder):
    views.load(folder)
    sign(folder)
    views.load(folder)


@pytest.mark.parametrize("name", [*views.REPORTS, views.CSV_FILE])
def test_a_file_changed_after_its_run_is_refused(folder, name):
    """One more space: no other check could notice it."""
    path = folder / name
    content = path.read_bytes()
    path.write_bytes(content.replace(b"\n", b"\r\n"))
    views.load(folder)  # Git may write the line ends of Windows
    if name != views.CSV_FILE:
        path.write_bytes(content + b" ")
        assert_refused(folder, f"{name} has changed since the pipeline wrote it")


@pytest.mark.parametrize("name", [*views.REPORTS, views.CSV_FILE])
@pytest.mark.parametrize(
    ("origin", "words"),
    [
        ("raw_files", r"supplied files \(cost_sheet.json\)"),
        ("code", "code"),
        ("nights", "nights"),
        ("queries", "queries"),
    ],
)
def test_results_of_different_runs_are_refused(folder, name, origin, words):
    """The case of the audit: another cost sheet, and only some commands run again."""
    path = folder / "manifest.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    made_from = content["files"][name]["made_from"]
    change = {"cost_sheet.json": "0"} if origin == "raw_files" else {"first": "0"}
    old = made_from[origin]
    made_from[origin] = {**old, **change} if isinstance(old, dict) else "0"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert_refused(folder, f"were made from other {words}$")


def test_queries_that_did_not_give_the_answers_are_refused(folder):
    sign(folder, queries="0")
    assert_refused(folder, "the queries are not those of the answers")


def test_every_file_is_read_only_once(folder, monkeypatch):
    """So the numbers shown are those that were checked, also if a run replaces files just then."""
    read, real = [], Path.read_bytes
    monkeypatch.setattr(Path, "read_bytes", lambda path: (read.append(path.name), real(path))[1])
    monkeypatch.setattr(Path, "read_text", None)
    monkeypatch.setattr(views, "text", lambda path: path.open(encoding="utf-8").read())
    views.load(folder)
    assert sorted(read) == sorted(views.FILES)


@pytest.mark.parametrize("name", [*views.REPORTS, views.CSV_FILE])
def test_a_file_without_an_entry_is_refused(folder, name):
    path = folder / "manifest.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    del content["files"][name]
    path.write_text(json.dumps(content), encoding="utf-8")
    assert_refused(folder, f"{name} is not in manifest.json")


# --- The tables behind the filters -----------------------------------------------------------


def cell(table, column, value, row=0):
    def change(tables):
        tables[table]["data"][row][tables[table]["columns"].index(column)] = value

    return change


def each(table, column, value):
    def change(tables):
        place = tables[table]["columns"].index(column)
        for row in tables[table]["data"]:
            row[place] = value

    return change


GRIDS = (*saved_checks.KEYS, "store_costs", "repeat_rates")
DAMAGED_TABLES = {
    "table missing": (lambda t: t.pop("cleaning"), "does not hold the table cleaning"),
    "table too many": (lambda t: t.update(users=t["stores"]), "tables that nobody approved"),
    "column renamed": (
        lambda t: t["stores"]["columns"].__setitem__(5, "users"),
        "stores: other columns than approved",
    ),
    "empty table": (lambda t: t["cleaning"]["data"].clear(), "cleaning is empty"),
    "text": (cell("day_hours", "gmv", "many"), "gmv is not a number everywhere"),
    "true": (each("day_hours", "on_time_orders", True), "on_time_orders is not a number"),
    "null": (cell("night_hours", "store_cost", None), "store_cost has an impossible value"),
    "endless": (cell("night_hours", "gmv", float("inf")), "gmv has an impossible value"),
    "below zero": (cell("night_groups", "gmv", -1.0), "gmv is below zero"),
    "half an order": (cell("stores", "orders", 400.5), "orders is not a whole number"),
    "no orders": (cell("night_groups", "orders", 0), "a row without orders"),
    "late": (cell("day_hours", "on_time_orders", 10**6), "more orders on time than orders"),
    "above 100%": (cell("repeat_rates", "repeat_rate_pct", 100.1), "above 100%"),
    "unknown city": (cell("day_hours", "city", "Pune"), "2 rows are missing or not expected"),
    "week 17": (cell("night_hours", "week", 17), "2 rows are missing or not expected"),
}


@pytest.mark.parametrize("damage", DAMAGED_TABLES)
def test_a_damaged_table_is_refused(folder, damage):
    change, problem = DAMAGED_TABLES[damage]
    edit(folder, DASHBOARD, change)
    assert_refused(folder, problem)


@pytest.mark.parametrize("table", GRIDS)
def test_a_missing_or_double_row_is_refused(folder, table):
    """Before, a missing row only made the totals smaller."""
    edit(folder, DASHBOARD, lambda tables: tables[table]["data"].pop(7))
    assert_refused(folder, f"{table}: 1 rows are missing")
    shutil.copyfile(OUTPUT_DIR / DASHBOARD, folder / DASHBOARD)
    edit(folder, DASHBOARD, lambda tables: tables[table]["data"].append(tables[table]["data"][7]))
    assert_refused(folder, f"{table}: a row stands there twice")


def test_a_changed_total_in_any_table_is_noticed():
    """100 cells chosen at random. Every total also stands in another table."""
    report = json.loads((OUTPUT_DIR / DASHBOARD).read_text(encoding="utf-8"))["tables"]
    saved = views.load(OUTPUT_DIR)
    answers = saved.answers
    experiment, decision = (
        json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))["tables"]
        for name in (EXPERIMENT, DECISION)
    )
    chooser = random.Random(1)
    for _ in range(100):
        name = chooser.choice([*saved_checks.KEYS, "store_costs"])
        table = pd.DataFrame(**report[name])
        column = chooser.choice([c for c in (*saved_checks.TOTALS, "store_cost") if c in table])
        row = chooser.randrange(len(table))
        # Fewer on-time orders are still possible, so nothing but the comparison can object.
        table.loc[row, column] = table.loc[row, column] - 1
        with pytest.raises(ValueError, match="different totals|does not agree"):
            saved_checks.check_agreement(
                {**saved.tables, name: table}, answers, experiment, decision
            )


# --- The answers -----------------------------------------------------------------------------


def result(question, column, value, row=0):
    return lambda answers: answers[question - 1]["results"][row].__setitem__(column, value)


DAMAGED_ANSWERS = {
    "column missing": (
        lambda a: (
            a[1]["results"][0].pop("net_gmv") and [r.pop("net_gmv", 0) for r in a[1]["results"]]
        ),
        "question 2: other columns",
    ),
    "column too many": (result(1, "customer", 1), "question 1: other columns"),
    "row missing": (lambda a: a[6]["results"].pop(), "question 7: other rows"),
    "row twice": (lambda a: a[4]["results"].append(a[4]["results"][0]), "question 5: other rows"),
    "city unknown": (result(7, "city", "Pune"), "question 7: other rows"),
    "text": (result(3, "night_orders", "many"), "question 3: no number"),
    "null": (result(9, "refunds", None), "question 9: no number"),
    "night cost null": (result(6, "night_store_cost", None), "question 6"),
    "nothing divided by nothing": (
        lambda x: x[4]["results"][0].update(on_time_orders=0, orders=0),
        "question 5: on_time_pct does not fit its numbers",
    ),
    "day cost given": (result(6, "night_store_cost", 0.0, 1), "a store cost for the day"),
    "zero orders": (result(4, "orders", 0), "question 4: average_order_value does not fit"),
    "ratio": (result(8, "repeat_rate_pct", 80.0), "question 8: repeat_rate_pct does not fit"),
    "answer": (lambda a: a[0].update(answer="1"), "question 1: the answer does not fit"),
}


@pytest.mark.parametrize("damage", DAMAGED_ANSWERS)
def test_a_damaged_answer_is_refused(folder, damage):
    change, problem = DAMAGED_ANSWERS[damage]
    edit(folder, ANSWERS, change)
    rewrite_csv(folder)
    assert_refused(folder, problem)


@pytest.mark.parametrize("part", ["definition", "alternative_interpretation", "note", "unit"])
def test_other_words_beside_an_answer_are_refused(folder, part):
    edit(folder, ANSWERS, lambda answers: answers[5].update({part: "changed"}))
    rewrite_csv(folder)
    assert_refused(folder, f"question 6: the {part} does not fit its numbers")


def rewrite_csv(folder) -> None:
    """The download with the same change, so that comparing the two files notices nothing."""
    answers = json.loads((folder / ANSWERS).read_text(encoding="utf-8"))["answers"]
    table = pd.DataFrame(answers).drop(columns="results")
    csv = table.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")
    (folder / views.CSV_FILE).write_bytes(csv)
    sign(folder)


# --- Agreement -------------------------------------------------------------------------------


def more_night_stores_cost(tables):
    """Another cost per store in every table, as after a new cost sheet."""
    for name in ("night_hours", "store_costs"):
        place = tables[name]["columns"].index("store_cost")
        for row in tables[name]["data"]:
            row[place] *= 2


def row_of(rows, **where):
    return next(row for row in rows if all(row[key] == value for key, value in where.items()))


def test_new_costs_on_one_page_and_old_costs_on_the_other_are_refused(folder):
    """The audit saw ₹5.75 on the Overview and ₹49.50 on Explore. Both files are signed here."""
    edit(folder, DASHBOARD, more_night_stores_cost)
    assert_refused(folder, "Explore does not agree with question 6, night store cost|6, night")


DISAGREEMENTS = {
    "users": (
        EXPERIMENT,
        lambda t: t["groups"][0].update(users=1),
        "does not agree with question 12",
    ),
    "night customers": (
        EXPERIMENT,
        lambda t: t["groups"][0].update(night_customers=1),
        "does not agree with question 8",
    ),
    "weekly orders": (
        EXPERIMENT,
        lambda t: t["weekly"][3].update(free_orders=1),
        "does not agree with Explore by week",
    ),
    "a value": (
        EXPERIMENT,
        lambda t: t["effects"][0].update(free_value=0.8),
        "night_orders_per_user does not fit its numbers",
    ),
    "a lift": (
        EXPERIMENT,
        lambda t: t["effects"][0].update(lift_pct=15.0),
        "does not agree with question 12",
    ),
    "a difference": (
        EXPERIMENT,
        lambda t: t["effects"][1].update(difference=0.004),
        "the difference of night_order_incidence does not fit",
    ),
    "a range beside its value": (
        EXPERIMENT,
        lambda t: row_of(t["effects"], metric="night_gmv_per_order").update(low=2.0),
        "the difference of night_gmv_per_order does not fit",
    ),
    "a week missing": (EXPERIMENT, lambda t: t["weekly"].pop(), "other weeks"),
    "another week": (
        DECISION,
        lambda t: row_of(t["over_time"], measure="night orders per user", period="week 12").update(
            low=0.001
        ),
        "does not agree with experiment.json: week 12",
    ),
    "the end of the weeks": (
        DECISION,
        lambda t: row_of(
            t["over_time"],
            measure="had ordered at night by the end of the period",
            period="week 16",
        ).update(high=0.02),
        "does not agree with experiment.json: week 16",
    ),
    "conversion of a week": (
        DECISION,
        lambda t: row_of(
            t["over_time"], measure="ordered at night in the period", period="week 10"
        ).update(free_value=0.5),
        "the difference of ordered at night in the period does not fit",
    ),
}


@pytest.mark.parametrize("damage", DISAGREEMENTS)
def test_files_that_disagree_are_refused(folder, damage):
    name, change, problem = DISAGREEMENTS[damage]
    edit(folder, name, change)
    assert_refused(folder, problem)


def test_another_repeat_rate_on_explore_is_refused(folder):
    def change(tables):
        table = tables["repeat_rates"]
        start = ["night", "all cities", "everyone", 9, 16]
        row = next(row for row in table["data"] if row[:5] == start)
        assert row[5] == 85.7
        row[5] = 85.8

    edit(folder, DASHBOARD, change)
    assert_refused(folder, "Explore does not agree with question 8")


def test_a_hidden_official_repeat_rate_is_refused(folder):
    def change(tables):
        for row in tables["repeat_rates"]["data"]:
            row[5] = None if row[:5] == ["night", "all cities", "everyone", 9, 16] else row[5]

    edit(folder, DASHBOARD, change)
    assert_refused(folder, "Explore does not agree with question 8")


# --- Words -----------------------------------------------------------------------------------


def test_sentences_that_no_longer_fit_are_refused():
    saved = views.load(OUTPUT_DIR)
    answers = {**saved.answers, 8: {**saved.answers[8], "answer": "90.00%"}}
    with pytest.raises(ValueError, match="does not fit: the repeat rate of question 8 is 85.72%$"):
        saved_checks.check_words(saved.tables, answers, saved.experiment)
    rows = [
        {**row, "margin_per_order": {"Bengaluru": 3.0, "Mumbai": -60.0}.get(row["city"], -50.0)}
        for row in saved.answers[7]["results"]
    ]
    answers = {**saved.answers, 7: {**saved.answers[7], "results": rows}}
    with pytest.raises(ValueError, match="Hyderabad lose the most, Bengaluru is close"):
        saved_checks.check_words(saved.tables, answers, saved.experiment)
    cheap = saved.tables["night_hours"].assign(store_cost=0.0)
    costs = saved.tables["store_costs"].assign(store_cost=0.0)
    tables = {**saved.tables, "night_hours": cheap, "store_costs": costs}
    with pytest.raises(ValueError, match="lost money.*₹4 in the last four weeks.*₹2,300"):
        saved_checks.check_words(tables, saved.answers, saved.experiment)
    groups = saved.tables["night_groups"]
    free = groups["experiment_group"] == "free_delivery"
    groups = groups.assign(orders=groups["orders"].where(~free, 1))
    with pytest.raises(ValueError, match="about 54% of night orders were free"):
        saved_checks.check_words(
            {**saved.tables, "night_groups": groups}, saved.answers, saved.experiment
        )


def test_the_app_also_checks_the_sentences_about_the_experiment(folder):
    def balanced(tables):
        row_of(tables["balance"], variable="joint test, HC2 robust")["p_value"] = 0.2

    edit(folder, EXPERIMENT, balanced)
    assert_refused(folder, "the text about the experiment does not fit: not quite alike")
