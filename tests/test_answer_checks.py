"""Checks A2 to A6: a correct result passes, and any single change is noticed."""

import json

import numpy as np
import pandas as pd
import pytest

from nightowl.answer_checks import (
    answers_with_queries,
    check_answer_file,
    check_reproduced,
    compare,
    reconciliation,
    run_queries,
    saved_targets,
)
from nightowl.answers import (
    QUESTIONS,
    answer_table,
    calculate_answers,
    load_inputs,
    read_questions,
)
from nightowl.config import PROJECT_ROOT
from nightowl.economics_checks import check_targets
from nightowl.eda import explore
from nightowl.quality import CheckResult
from nightowl.targets import Target
from nightowl.unit_economics import calculate
from tests.conftest import EXAMPLE_C_NIGHTS

NO_RANGES = pd.DataFrame(
    {name: [] for name in ("measure", "resampled_by", "margin_per_order", "low", "high")}
)


@pytest.fixture(scope="module")
def python(example_c_dirs):
    return calculate_answers(load_inputs(*example_c_dirs, EXAMPLE_C_NIGHTS))


@pytest.fixture(scope="module")
def sql(example_c_dirs):
    return run_queries(example_c_dirs[0], EXAMPLE_C_NIGHTS)


@pytest.fixture(scope="module")
def saved(example_c_dirs):
    """What M1 and M2 saved, as tables."""
    raw_dir, data_dir = example_c_dirs
    result = calculate(raw_dir, data_dir, EXAMPLE_C_NIGHTS)
    summary = json.loads((data_dir / "audit" / "dq_summary.json").read_text(encoding="utf-8"))
    tables = {**result.tables, **explore(result.orders, result.store_nights)}
    return summary, tables, result.costs.goods_margin


def failed(checks):
    return [check.check for check in checks if not check.passed]


# --- A2: Python against SQL ---------------------------------------------------------


def test_correct_answers_agree(python, sql):
    checks, comparisons = compare(python, sql)
    assert failed(checks) == []
    assert [check.check.split()[1] for check in checks] == list(QUESTIONS)
    assert len(comparisons) == sum(table.size for table in python.values())


EVERY_CELL_COLUMN = [
    ("q01", 1),
    ("q02", 5),
    ("q03", 3),
    ("q04", 4),
    ("q05", 4),
    ("q06", 8),
    ("q07", 5),
    ("q08", 3),
    ("q09", 5),
    ("q10", 5),
    ("q11", 1),
    ("q12", 7),
]


@pytest.mark.parametrize(
    ("question", "column"), [(q, i) for q, columns in EVERY_CELL_COLUMN for i in range(columns)]
)
@pytest.mark.parametrize("row", [0, -1], ids=["first row", "last row"])
def test_one_changed_cell_is_noticed(python, sql, question, column, row):
    table = python[question].copy()
    assert table.shape[1] == dict(EVERY_CELL_COLUMN)[question]
    value = table.iloc[row, column]
    if isinstance(value, str):
        changed = "other"
    elif pd.isna(value):
        changed = 0.0  # the day store cost is unknown, which is not the same as zero
    else:
        changed = value + (1 if value == int(value) else 2e-6)
    table = table.astype({table.columns[column]: "object"})
    table.iloc[row, column] = changed
    checks, _ = compare({**python, question: table}, sql)
    assert failed(checks) == [f"A2 {question} Python and SQL agree"]


def test_tolerance_is_one_millionth(python, sql):
    share = python["q03"]["night_share_pct"]
    for gap, expected in ((0.9e-6, []), (1.1e-6, ["A2 q03 Python and SQL agree"])):
        table = python["q03"].assign(night_share_pct=share + gap)
        assert failed(compare({**python, "q03": table}, sql)[0]) == expected


def test_a_count_must_be_exactly_equal(python, sql):
    table = python["q01"].assign(delivered_orders=10.0000001)
    assert failed(compare({**python, "q01": table}, sql)[0]) == ["A2 q01 Python and SQL agree"]


@pytest.mark.parametrize(
    "change",
    [
        lambda t: t.iloc[:-1],
        lambda t: t.iloc[::-1],
        lambda t: pd.concat([t, t.iloc[-1:]]),
        lambda t: t.assign(extra=1),
        lambda t: t.drop(columns="gmv"),
        lambda t: t[["city", "city_rank", "gmv", "refunds", "net_gmv"]],
        lambda t: t.assign(net_gmv=np.nan),
    ],
    ids=[
        "row missing",
        "rows reversed",
        "row twice",
        "column added",
        "column missing",
        "columns swapped",
        "empty value",
    ],
)
def test_a_different_shape_or_order_is_noticed(python, sql, change):
    changed = {**python, "q02": change(python["q02"])}
    assert failed(compare(changed, sql)[0]) == ["A2 q02 Python and SQL agree"]
    assert failed(compare(python, {**sql, "q02": change(sql["q02"])})[0]) == [
        "A2 q02 Python and SQL agree"
    ]


def test_a_missing_question_is_noticed(python, sql):
    without = {name: table for name, table in sql.items() if name != "q05"}
    assert failed(compare(python, without)[0]) == ["A2 q05 Python and SQL agree"]


# --- A3: what M1 and M2 saved -----------------------------------------------------------


def test_saved_results_are_reproduced(python, saved):
    checks = check_reproduced(python, *saved)
    assert failed(checks) == []
    covered = {target.table for target in saved_targets(*saved)}
    assert covered == set(QUESTIONS)


@pytest.mark.parametrize(
    ("question", "column"),
    [
        ("q01", "delivered_orders"),
        ("q02", "net_gmv"),
        ("q03", "all_orders"),
        ("q04", "average_order_value"),
        ("q05", "on_time_pct"),
        ("q06", "margin_per_order"),
        ("q06", "after_22pct_refunds_per_order"),
        ("q06", "after_100pct_refunds_per_order"),
        ("q07", "margin_per_order"),
        ("q08", "night_customers"),
        ("q09", "refund_rate_pct"),
        ("q10", "duplicate_rows"),
        ("q10", "if_tests_removed_first"),
        ("q11", "utc_rows"),
        ("q12", "control_night_orders"),
    ],
)
def test_an_answer_that_differs_from_the_saved_one_is_noticed(python, saved, question, column):
    table = python[question].assign(**{column: python[question][column] + 0.01})
    names = failed(check_reproduced({**python, question: table}, *saved))
    assert names and all(name.startswith(f"A3 {question}") for name in names)


# --- A4: the design's values ---------------------------------------------------------------


def test_reference_values_are_labelled_as_a4(python):
    right = Target("q02", {"city": "Gurugram"}, "city_rank", 1, 0)
    wrong = Target("q02", {"city": "Gurugram"}, "city_rank", 2, 0)
    checks = check_targets(python, [right, wrong], label="A4")
    assert [check.passed for check in checks] == [True, False]
    assert checks[0].check == "A4 q02 Gurugram city_rank"


# --- A6: the finished table -------------------------------------------------------------------


@pytest.fixture(scope="module")
def tables(python, sql, example_c_dirs):
    questions = read_questions(example_c_dirs[0])
    return [answer_table(results, questions, NO_RANGES) for results in (python, sql)]


def test_correct_answer_file_passes(tables):
    mine, theirs = tables
    assert failed(check_answer_file(mine, theirs, mine.to_csv(index=False))) == []


@pytest.mark.parametrize("column", range(8))
def test_any_changed_cell_in_the_file_is_noticed(tables, column):
    mine, theirs = tables
    changed = mine.astype("object").copy()
    changed.iloc[5, column] = "7" if column == 0 else "something else"
    assert failed(check_answer_file(mine, theirs, changed.to_csv(index=False)))
    assert failed(check_answer_file(mine, changed, mine.to_csv(index=False)))


def test_a_missing_answer_or_query_file_is_noticed(tables):
    mine, _ = tables
    short = mine.iloc[:11]
    assert failed(check_answer_file(short, short, short.to_csv(index=False)))
    wrong = mine.assign(query_file="sql/q99.sql")
    assert failed(check_answer_file(wrong, wrong, wrong.to_csv(index=False)))


def test_an_answer_file_with_another_number_of_rows_is_noticed(tables):
    mine, _ = tables
    for file, whole in ((mine.iloc[:11], mine), (mine, mine.iloc[:11])):
        checks = check_answer_file(whole, whole, file.to_csv(index=False))
        assert any("number of rows" in check.actual for check in checks if not check.passed)


@pytest.mark.parametrize("start", ["=", "+", "-", "@"])
def test_a_cell_that_starts_a_formula_is_noticed(tables, start):
    mine, _ = tables
    risky = mine.assign(note=start + "1")
    assert failed(check_answer_file(risky, risky, risky.to_csv(index=False))) == [
        "A6 cells a spreadsheet would read as a formula"
    ]


# --- The two reports ------------------------------------------------------------------------------

CLEANED = CheckResult("A2 orders cleaned in SQL and in Python", True, "", "0 rows differ")


def test_every_answer_stands_beside_the_text_of_its_query(tables):
    mine, _ = tables
    sections = answers_with_queries(mine).split("\n## Question ")[1:]
    assert len(sections) == 12
    for section, row in zip(sections, mine.to_dict("records"), strict=True):
        assert section.startswith(f"{row['question_number']}\n")
        for column in ("question", "answer", "definition", "alternative_interpretation", "note"):
            assert row[column] in section
        query = (PROJECT_ROOT / row["query_file"]).read_text(encoding="utf-8").strip()
        assert f"```sql\n{query}\n```" in section


def test_reconciliation_shows_every_number_of_every_question(python, sql):
    checks, comparisons = compare(python, sql)
    text = reconciliation(comparisons, checks, CLEANED)
    assert text.count("| yes |") == len(comparisons)
    assert "| no |" not in text
    for number in range(1, 13):
        assert f"## Question {number}\n" in text
    assert "-100.6666666667" in text
    assert "that the queries read: 0 rows differ." in text


def test_reconciliation_marks_a_difference(python, sql):
    table = python["q03"].assign(night_orders=7)
    checks, comparisons = compare({**python, "q03": table}, sql)
    assert reconciliation(comparisons, checks, CLEANED).count("| **no** |") == 1


def test_reconciliation_says_so_when_a_question_cannot_be_compared(python, sql):
    twice = pd.concat([python["q03"], python["q03"]], ignore_index=True)
    checks, comparisons = compare({**python, "q03": twice}, sql)
    section = reconciliation(comparisons, checks, CLEANED).split("## Question ")[3]
    assert "Not comparable: " in section
    assert "| yes |" not in section
