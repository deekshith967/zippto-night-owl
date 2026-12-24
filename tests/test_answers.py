"""The 12 answers against results worked out by hand (Part 4 of the M3 plan).

Every result is tested twice: once from Python and once from the SQL query.
"""

import numpy as np
import pandas as pd
import pytest

from nightowl.answer_checks import run_queries
from nightowl.answers import (
    QUESTIONS,
    _ranked,
    answer_table,
    calculate_answers,
    city_gap_note,
    load_inputs,
    read_questions,
)
from nightowl.config import LAUNCH_NIGHTS
from nightowl.metrics import orders_per_user, repeat_rate
from nightowl.model import ModelError, read_groups
from tests.conftest import (
    EXAMPLE_C_NIGHTS,
    EXAMPLE_CUSTOMERS,
    EXAMPLE_FREE,
    EXAMPLE_NIGHTS,
    clean_folder,
    write_answer_files,
    write_costs,
    write_raw,
)

AFTER, BEFORE = "after night store cost", "before store costs"

COLUMNS = {
    "q01": ["delivered_orders"],
    "q02": ["city_rank", "city", "gmv", "refunds", "net_gmv"],
    "q03": ["night_orders", "all_orders", "night_share_pct"],
    "q04": ["period", "orders", "gmv", "average_order_value"],
    "q05": ["period", "orders", "on_time_orders", "on_time_pct"],
    "q06": [
        "period",
        "basis",
        "orders",
        "contribution_before_store_cost",
        "night_store_cost",
        "margin_per_order",
        "after_22pct_refunds_per_order",
        "after_100pct_refunds_per_order",
    ],
    "q07": ["margin_rank", "city", "orders", "margin", "margin_per_order"],
    "q08": ["night_customers", "repeat_customers", "repeat_rate_pct"],
    "q09": ["period", "gmv", "refunds", "refund_rate_pct", "rate_by_refund_time_pct"],
    "q10": [
        "raw_rows",
        "different_order_ids",
        "duplicate_rows",
        "if_tests_removed_first",
        "exact_copies_only",
    ],
    "q11": ["utc_rows"],
    "q12": [
        "free_users",
        "free_night_orders",
        "free_orders_per_user",
        "control_users",
        "control_night_orders",
        "control_orders_per_user",
        "lift_pct",
    ],
}

# None is a value that does not exist, such as the day store cost.
BY_HAND = {
    "A": {
        "q01": [(6,)],
        "q02": [(1, "Bengaluru", 2500, 100, 2400), (2, "Hyderabad", 300, 0, 300)],
        "q03": [(3, 5, 60)],
        "q04": [("night", 3, 1200, 400), ("day", 2, 1600, 800)],
        "q05": [("night", 3, 2, 200 / 3), ("day", 2, 1, 50)],
        "q06": [
            ("night", AFTER, 3, 108, 9200, -9092 / 3, -3038, -3064),
            ("day", BEFORE, 2, 267.5, None, 133.75, 133.75, 133.75),
        ],
        "q07": [(1, "Hyderabad", 1, -4574, -4574), (2, "Bengaluru", 2, -4518, -2259)],
        "q08": [(2, 1, 50)],
        "q09": [("night", 1200, 100, 100 / 12, 0), ("day", 1600, 0, 0, 6.25)],
        "q10": [(9, 8, 1, 1, 0)],
        "q11": [(2,)],
        "q12": [(2, 2, 1, 3, 1, 1 / 3, 200)],
    },
    # The 26 messy rows at the top of conftest.py. Night orders: 2, 4 and 5. The refund
    # decides who is first in question 2. Costs: 5 stores x 56 nights x 2,300 = 644,000.
    #   night  order 2: 0.22 x 180.50 + 0 - 58 - 7 = -25.29;  order 4: 33 + 15 - 65 = -17;
    #          order 5: 0.22 x 70.09 + 15 - 65 = -34.5802
    #   day    0.22 x (1,785.45 - 62.35) + 105 fees - (6 x 34 + 3 x 42) riders - 63 = 91.082
    "B": {
        "q01": [(13,)],
        "q02": [
            (1, "Mumbai", 875.25, 0, 875.25),
            (2, "Bengaluru", 920.50, 60.40, 860.10),
            (3, "Gurugram", 310.30, 0, 310.30),
            (4, "Hyderabad", 110, 0, 110),
        ],
        "q03": [(3, 12, 25)],
        "q04": [("night", 3, 430.60, 430.60 / 3), ("day", 9, 1785.45, 1785.45 / 9)],
        "q05": [("night", 3, 2, 200 / 3), ("day", 9, 9, 100)],
        "q06": [
            ("night", AFTER, 3, -76.8702, 644_000, *[-644_076.8702 / 3] * 3),
            ("day", BEFORE, 9, 91.082, None, 91.082 / 9, 77.794 / 9, 30.682 / 9),
        ],
        "q07": [
            (1, "Bengaluru", 1, -257_625.29, -257_625.29),
            (2, "Gurugram", 1, -128_834.5802, -128_834.5802),
            (3, "Mumbai", 1, -128_817, -128_817),
            (4, "Hyderabad", 0, -128_800, None),
        ],
        "q08": [(3, 0, 0)],
        "q09": [
            ("night", 430.60, 0, 0, 0),
            ("day", 1785.45, 60.40, 6040 / 1785.45, 6040 / 1785.45),
        ],
        "q10": [(26, 19, 7, 6, 3)],
        "q11": [(6,)],
        "q12": [(8, 1, 0.125, 8, 2, 0.25, -50)],
    },
    "C": {
        "q01": [(10,)],
        "q02": [
            (1, "Gurugram", 700, 40, 660),
            (2, "Mumbai", 1100, 450, 650),
            (3, "Bengaluru", 1100, 700, 400),
        ],
        "q03": [(6, 9, 200 / 3)],
        "q04": [("night", 6, 1500, 250), ("day", 3, 1400, 1400 / 3)],
        "q05": [("night", 6, 3, 50), ("day", 3, 2, 200 / 3)],
        "q06": [
            ("night", AFTER, 6, 296, 900, -604 / 6, -119, -174),
            ("day", BEFORE, 3, 284, None, 284 / 3, 96.5 / 3, -466 / 3),
        ],
        "q07": [
            (1, "Gurugram", 1, -218, -218),
            (2, "Bengaluru", 2, -273, -136.5),
            (3, "Mumbai", 3, -113, -113 / 3),
        ],
        "q08": [(5, 1, 20)],
        "q09": [
            ("night", 1500, 440, 440 / 15, 50 / 15),
            ("day", 1400, 750, 750 / 14, 1140 / 14),
        ],
        "q10": [(15, 15, 0, 0, 0)],
        "q11": [(0,)],
        "q12": [(3, 3, 1, 4, 3, 0.75, 100 / 3)],
    },
}


def both(dirs, nights) -> dict[str, dict[str, pd.DataFrame]]:
    return {
        "python": calculate_answers(load_inputs(*dirs, nights)),
        "sql": run_queries(dirs[0], nights),
    }


@pytest.fixture(scope="module")
def results(example_dirs, example_b_dirs, example_c_dirs):
    return {
        "A": both(example_dirs, EXAMPLE_NIGHTS),
        "B": both(example_b_dirs, LAUNCH_NIGHTS),
        "C": both(example_c_dirs, EXAMPLE_C_NIGHTS),
    }


def assert_rows(table: pd.DataFrame, rows: list[tuple]) -> None:
    found = [tuple(None if pd.isna(v) else v for v in row) for row in table.itertuples(index=False)]
    assert len(found) == len(rows)
    for mine, expected in zip(found, rows, strict=True):
        assert mine == pytest.approx(expected, abs=1e-9)


@pytest.mark.parametrize("engine", ["python", "sql"])
@pytest.mark.parametrize(
    ("example", "question"), [(name, q) for name, answers in BY_HAND.items() for q in answers]
)
def test_answer_matches_the_hand_calculation(results, example, question, engine):
    table = results[example][engine][question]
    assert list(table) == COLUMNS[question]
    assert_rows(table, BY_HAND[example][question])


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_there_are_exactly_twelve_answers(results, engine):
    assert list(results["A"][engine]) == list(COLUMNS) == list(QUESTIONS)


# --- Edge cases ---------------------------------------------------------------------

HEADER = (
    "order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,gmv,discount,"
    "delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test"
)
STORES = [("SMUM00", "Mumbai"), ("SBEN00", "Bengaluru")]


def small_project(folder, orders, customers, free, shops=STORES):
    """Orders given as (customer, store, time, gmv). Every order is on time with no discount."""
    city = dict(shops)
    lines = [
        f"O{n:07d},{customer},{store},R{store[1:4]}001,{city[store]},{time},app,DELIVERED,"
        f"{gmv}.00,0.0,15.0,,15,9.0,False"
        for n, (customer, store, time, gmv) in enumerate(orders, start=1)
    ]
    rows = pd.DataFrame([line.split(",") for line in lines], columns=HEADER.split(","))
    stores = pd.DataFrame(shops, columns=["store_id", "city"]).assign(night_enabled="True")
    raw_dir = write_costs(write_raw(folder / "raw", rows, stores))
    write_answer_files(raw_dir, customers, free)
    return clean_folder(raw_dir, folder / "data")


@pytest.fixture(scope="module")
def ties(tmp_path_factory):
    """Two equal cities. One customer orders at night, and nobody in the control group does."""
    orders = [
        ("C000001", "SMUM00", "2026-09-28 01:00:00", 100),
        ("C000001", "SBEN00", "2026-09-29 01:00:00", 100),
        ("C000002", "SMUM00", "2026-09-28 12:00:00", 300),
        ("C000002", "SBEN00", "2026-09-29 12:00:00", 300),
    ]
    folder = tmp_path_factory.mktemp("ties")
    return both(small_project(folder, orders, ["C000001", "C000002"], {"C000001"}), EXAMPLE_NIGHTS)


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_equal_cities_share_a_rank_and_are_listed_by_name(ties, engine):
    for question, rank in (("q02", "city_rank"), ("q07", "margin_rank")):
        table = ties[engine][question]
        assert table["city"].tolist() == ["Bengaluru", "Mumbai"]
        assert table[rank].tolist() == [1, 1]


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_no_lift_when_the_control_group_never_ordered(ties, engine):
    assert_rows(ties[engine]["q12"], [(1, 2, 2, 1, 0, 0, None)])


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_day_orders_do_not_make_a_night_customer_a_repeat_customer(tmp_path, engine):
    orders = [
        ("C000001", "SMUM00", "2026-09-28 03:59:59", 100),
        ("C000001", "SMUM00", "2026-09-28 04:00:00", 100),  # day
        ("C000001", "SMUM00", "2026-09-27 23:59:59", 100),  # before launch
        ("C000002", "SMUM00", "2026-09-29 00:00:00", 100),
        ("C000002", "SMUM00", "2026-09-29 00:09:00", 100),  # the same night counts as two
    ]
    dirs = small_project(tmp_path, orders, ["C000001", "C000002"], {"C000001"})
    assert_rows(both(dirs, EXAMPLE_NIGHTS)[engine]["q08"], [(2, 1, 50)])


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_open_stores_without_night_orders_still_cost_money(tmp_path, engine):
    """The margin per order is unknown for such a city, so it cannot be the lowest."""
    orders = [
        ("C000001", "SMUM00", "2026-09-28 01:00:00", 100),
        ("C000002", "SBEN00", "2026-09-28 12:00:00", 100),
    ]
    dirs = small_project(tmp_path, orders, ["C000001", "C000002"], {"C000001"})
    direct = 22 + 15 - 58 - 7
    assert_rows(
        both(dirs, EXAMPLE_NIGHTS)[engine]["q07"],
        [(1, "Mumbai", 1, direct - 4600, direct - 4600), (2, "Bengaluru", 0, -4600, None)],
    )


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_the_city_after_a_tie_is_third(tmp_path, engine):
    orders = [
        ("C000001", "SMUM00", "2026-09-28 01:00:00", 100),
        ("C000001", "SBEN00", "2026-09-28 01:00:00", 100),
        ("C000002", "SHYD00", "2026-09-28 01:00:00", 90),
    ]
    shops = [*STORES, ("SHYD00", "Hyderabad")]
    dirs = small_project(tmp_path, orders, ["C000001", "C000002"], {"C000001"}, shops)
    by_sales = both(dirs, EXAMPLE_NIGHTS)[engine]["q02"]
    assert by_sales["city"].tolist() == ["Bengaluru", "Mumbai", "Hyderabad"]
    assert by_sales["city_rank"].tolist() == [1, 1, 3]


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_a_rounding_error_does_not_break_a_tie_between_cities(tmp_path, engine):
    """Mumbai makes in 12 orders exactly 12 times what Bengaluru makes in one."""
    one = 19_204
    twelve = [12 * one - 230_000 - 11 * 10, *[10] * 11]
    margin = (22 * one - 465_000) / 100  # 22% of the order + 15 - 58 - 7 - 4600
    assert 12 * margin / 12 != margin  # what floating point makes of it
    orders = [
        ("C000001", "SBEN00", "2026-09-28 01:00:00", one),
        *[
            ("C000002", "SMUM00", f"2026-09-28 01:{minute:02d}:00", gmv)
            for minute, gmv in enumerate(twelve)
        ],
    ]
    dirs = small_project(tmp_path, orders, ["C000001", "C000002"], {"C000001"})
    table = both(dirs, EXAMPLE_NIGHTS)[engine]["q07"]
    assert table["city"].tolist() == ["Bengaluru", "Mumbai"]
    assert table["margin_rank"].tolist() == [1, 1]


@pytest.mark.parametrize("engine", ["python", "sql"])
def test_no_repeat_rate_without_night_customers(tmp_path, engine):
    orders = [("C000001", "SMUM00", "2026-09-28 12:00:00", 100)]
    dirs = small_project(tmp_path, orders, ["C000001", "C000002"], {"C000001"})
    assert_rows(both(dirs, EXAMPLE_NIGHTS)[engine]["q08"], [(0, 0, None)])


def test_a_rounding_error_does_not_break_a_tie():
    """0.1 + 0.2 is a little more than 0.3 in floating point."""
    table = pd.DataFrame({"city": ["B", "A"], "value": [0.3, 0.1 + 0.2]})
    ranked = _ranked(table, "value", "place", lowest_first=True)
    assert ranked["place"].tolist() == [1, 1]
    assert ranked["city"].tolist() == ["A", "B"]


def test_measures_with_no_customers_are_missing_and_not_zero():
    nobody = pd.Series([], dtype=str)
    assert np.isnan(repeat_rate(nobody)["repeat_rate_pct"].iloc[0])


def test_users_who_never_ordered_are_counted():
    groups = pd.DataFrame(
        {"customer_id": list("abcd"), "experiment_group": ["free_delivery"] * 2 + ["control"] * 2}
    )
    row = orders_per_user(pd.Series(["a", "a", "a", "c"]), groups).iloc[0]
    assert row["free_orders_per_user"] == 1.5
    assert row["control_orders_per_user"] == 0.5
    assert row["lift_pct"] == pytest.approx(200)


# --- Experiment file ------------------------------------------------------------------


def write_groups(folder, lines):
    text = "\n".join(["customer_id,experiment_group,assigned_at", *lines]) + "\n"
    (folder / "experiment_assignment.csv").write_text(text, encoding="utf-8")
    return folder


FREE, CONTROL = "C000001,free_delivery,2026-09-28", "C000002,control,2026-09-28"


@pytest.mark.parametrize(
    ("lines", "message"),
    [
        ([FREE, CONTROL, CONTROL], "more than once"),
        ([FREE, CONTROL, "C000003,Control,2026-09-28"], "unknown group"),
        ([FREE], "no users"),
        ([], "no users"),
    ],
)
def test_unusable_experiment_file_stops(tmp_path, lines, message):
    with pytest.raises(ModelError, match=message):
        read_groups(write_groups(tmp_path, lines))


def test_order_from_a_customer_without_a_group_stops(tmp_path):
    orders = [("C000009", "SMUM00", "2026-09-28 01:00:00", 100)]
    dirs = small_project(tmp_path, orders, ["C000001", "C000002"], {"C000001"})
    with pytest.raises(ModelError, match="without an experiment group"):
        load_inputs(*dirs, EXAMPLE_NIGHTS)


# --- Question file --------------------------------------------------------------------


def test_questions_are_copied_word_for_word(tmp_path):
    write_answer_files(tmp_path, EXAMPLE_CUSTOMERS, EXAMPLE_FREE)
    questions = read_questions(tmp_path)
    assert list(questions) == list(QUESTIONS)
    assert questions["q01"] == "What is **answer 1**?"
    assert questions["q12"] == "What is **answer 12**?"


@pytest.mark.parametrize("change", [("12. ", "13. "), ("12. What is **answer 12**?\n", "")])
def test_missing_or_renumbered_question_stops(tmp_path, change):
    path = write_answer_files(tmp_path, EXAMPLE_CUSTOMERS, EXAMPLE_FREE) / "questions.md"
    path.write_text(path.read_text(encoding="utf-8").replace(*change), encoding="utf-8")
    with pytest.raises(ModelError, match="questions 1 to 12"):
        read_questions(tmp_path)


# --- Wording of question 7 --------------------------------------------------------------


def ranges(low, high, gap=-218 + 136.5, measure="Gurugram minus Bengaluru"):
    return pd.DataFrame(
        {
            "measure": [measure, measure],
            "resampled_by": ["week", "night"],
            "margin_per_order": [gap, gap],
            "low": [-99.0, low],
            "high": [-98.0, high],
        }
    )


@pytest.fixture
def cities(results):
    """Gurugram is lowest at -218 per order, then Bengaluru at -136.50."""
    return results["C"]["python"]["q07"]


def test_gap_that_could_be_chance_is_not_called_a_real_difference(cities):
    note = city_gap_note(cities, ranges(-170, 6))
    assert "Gurugram" in note and "Bengaluru" in note
    assert "₹81.50" in note and "-₹170.00 to ₹6.00" in note
    assert "includes zero" in note
    assert "not proven to be worse" in note


@pytest.mark.parametrize(("low", "high"), [(-170, -6), (6, 170)])
def test_range_without_zero_is_described_as_such(cities, low, high):
    note = city_gap_note(cities, ranges(low, high))
    assert "leaves out zero" in note
    assert "not proven" not in note


def test_range_named_the_other_way_round_is_used(cities):
    note = city_gap_note(cities, ranges(-6, 170, 81.5, "Bengaluru minus Gurugram"))
    assert "₹81.50" in note and "includes zero" in note


def test_gap_without_a_range_is_said_to_be_untested(cities):
    note = city_gap_note(cities, ranges(-6, 6, measure="Hyderabad minus Gurugram"))
    assert "not been tested" in note
    assert "Hyderabad" not in note


# --- The answer table --------------------------------------------------------------------


@pytest.fixture(scope="module")
def table(results, example_c_dirs):
    return answer_table(
        results["C"]["python"], read_questions(example_c_dirs[0]), ranges(-170, 6)
    ).set_index("question_number")


def test_answer_table_has_the_required_columns(table):
    assert list(table.reset_index()) == [
        "question_number",
        "question",
        "answer",
        "unit",
        "definition",
        "query_file",
        "alternative_interpretation",
        "note",
    ]
    assert table.index.tolist() == list(range(1, 13))
    assert table["query_file"].tolist() == [f"sql/q{n:02d}.sql" for n in range(1, 13)]
    required = table.drop(columns=["alternative_interpretation", "note"])
    assert (required != "").all(axis=None)


def test_only_three_questions_have_an_alternative(table):
    filled = table["alternative_interpretation"] != ""
    assert table.index[filled].tolist() == [6, 9, 10]


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (1, "10"),
        (2, "1. Gurugram ₹660.00; 2. Mumbai ₹650.00; 3. Bengaluru ₹400.00"),
        (3, "66.67%"),
        (4, "Night ₹250.00; day ₹466.67"),
        (5, "Night 50.00%; day 66.67%"),
        (6, "Night -₹100.67 (after night store cost); day ₹94.67 (before store costs)"),
        (7, "Gurugram, -₹218.00 per night order"),
        (8, "20.00%"),
        (9, "Night 29.33%; day 53.57%"),
        (10, "0"),
        (11, "0"),
        (12, "Free delivery 1.0000; control 0.7500; lift +33.33%"),
    ],
)
def test_answer_text(table, number, text):
    assert table.loc[number, "answer"] == text


def test_alternatives_use_the_other_columns(table):
    six, nine = (table.loc[n, "alternative_interpretation"] for n in (6, 9))
    assert "Day figures are before store costs" in six
    for value in ("-₹119.00", "-₹174.00", "₹32.17", "-₹155.33"):
        assert value in six
    assert "night 3.33%" in nine and "day 81.43%" in nine


def test_alternatives_for_duplicates_are_told_apart(results, example_b_dirs):
    table = answer_table(
        results["B"]["python"], read_questions(example_b_dirs[0]), ranges(-1, 1)
    ).set_index("question_number")
    assert table.loc[10, "answer"] == "7"
    text = table.loc[10, "alternative_interpretation"]
    assert text.index("6 if test orders") < text.index("3 if only exact copies")


def test_question_6_keeps_night_and_day_apart(table):
    note = table.loc[6, "note"]
    assert "no day store cost" in note
    assert "₹49.33" in note and "₹94.67" in note  # like for like, before store costs


def test_every_definition_that_depends_on_night_says_when_night_is(table):
    for number in (3, 4, 5, 6, 8, 9, 12):
        assert "00:00:00 to 03:59:59 IST" in table.loc[number, "definition"]


def test_question_12_says_what_was_compared(table):
    assert "never ordered" in table.loc[12, "definition"]
    assert "not night delivery against none" in table.loc[12, "note"]


def test_no_cell_can_be_read_as_a_spreadsheet_formula(table):
    text = table.reset_index(drop=True).stack()
    assert not text.str.startswith(("=", "+", "-", "@")).any()
