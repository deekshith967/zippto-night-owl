"""The cleaning in words. That the fixed figures are right is tested on the real data."""

import pytest

from nightowl import dashboard_quality as quality
from nightowl import dashboard_views, experiment_checks
from nightowl.config import OUTPUT_DIR, PROJECT_ROOT

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)


@pytest.fixture(scope="module")
def approved():
    return dashboard_views.load(OUTPUT_DIR).tables


@pytest.fixture
def tables(approved):
    """The tables as copies that a test may change."""
    return {name: table.copy() for name, table in approved.items()}


def test_every_step_with_the_rows_that_are_left(tables):
    table = quality.steps_table(tables)
    assert list(table) == [
        *("Problem", "What was done", "Rows with it", "Rows removed", "Rows left")
    ]
    assert table.iloc[:, [0, 2, 3, 4]].to_numpy().tolist() == [
        ["Raw file", "0", "0", "3,40,249"],
        ["Time recorded in UTC", "1,02,224", "0", "3,40,249"],
        ["City spelled another way", "1,02,359", "0", "3,40,249"],
        ["Order recorded twice", "3,702", "3,702", "3,36,547"],
        ["Test order", "917", "900", "3,35,647"],
        ["Refund on its own row", "10,128", "10,005", "3,25,642"],
        ["Cancelled order", "8,793", "8,661", "3,16,981"],
        ["Outside the 16 weeks", "0", "0", "3,16,981"],
    ]
    why = quality.why_points(tables)
    assert len(why) == len(table) - 1
    assert why[0].startswith(
        "**Time recorded in UTC:** Otherwise morning orders look like night orders"
    )


def test_the_kinds_of_copies_add_up():
    *kinds, total = [int(pairs.replace(",", "")) for pairs in quality.copies_table()["Pairs"]]
    assert sum(kinds) == total == quality.FACTS["duplicates"]


def test_what_was_wrong_and_what_was_fine():
    times, copies, refunds = quality.found_points()
    assert "3,413 of the orders we keep would stand in the night hours before" in times
    assert "₹19,67,844.26" in copies and "no two copies disagree" in copies
    assert "10,128 refund rows hold 10,005 different refunds, because 123" in refunds
    assert "₹40,235.69" in refunds and "exactly 6 hours after its order" in refunds
    assert "and not at that later time" in refunds
    clean = dict(quality.clean_table().to_numpy().tolist())
    assert len(clean) == 10
    assert clean["Orders of one customer within five minutes"].startswith("202 pairs.")
    assert clean["Days without orders"].endswith(
        "all 112 days have orders, from 2,463 to 3,277 a day"
    )
    assert "Whether the supplied data is true cannot be checked" in quality.headline()
    assert "3,40,249 raw rows became 3,16,981 delivered orders" in quality.totals_point()
    assert "₹17,96,31,206.20" in quality.totals_point()
    assert "₹33,74,553.45" in quality.totals_point()


def test_the_agreement_of_sql_and_python_is_not_called_a_proof():
    text = " ".join(quality.SQL_LIMITS)
    assert "If a rule is wrong, both are wrong in the same way" in text
    # The two sentences before this one were wrong, so it is held against the checks themselves.
    assert (
        "the p-values, the adjusted results and some 95% ranges, such as those of the weekly gain"
        in text
    )
    assert "SQL does work out the ranges of the city projections, and of the differences" in text
    assert {"p_value", "adjusted_low", "low"} <= set(experiment_checks.PYTHON_ONLY["effects"])
    assert "lift_low" in experiment_checks.PYTHON_ONLY["weekly"]
    sql = (PROJECT_ROOT / "sql" / "checks" / "fee_decision.sql").read_text(encoding="utf-8")
    assert (
        "AS widened_low" in sql and "degrees_of_freedom, standard_error, difference) AS low" in sql
    )
    for measure in ("night orders per user", "night contribution per user", "ordered at night"):
        assert measure in sql
    assert "lift" not in sql and "gmv_per_order" not in sql
    # 130 pairs come from the old system only, so an app copy cannot always be kept.
    assert (
        "When one copy of an order comes from the app and the other does not" in quality.LIMITS[1]
    )


def change(rule, column, value):
    def apply(table):
        table.loc[table["rule"] == rule, column] = value

    return apply


@pytest.mark.parametrize(
    ("damage", "problem"),
    [
        (change("R7", "rows_removed", 901), "do not add up at R7"),
        (change("R9", "rows_left", 1), "do not add up at R9"),
        (change("R4", "rule", "R5"), "has other steps"),
        (change("R3", "raw_rows_affected", 1), "does not fit: R3$"),
        (change("R4", "raw_rows_affected", 102_360), "does not fit: R4$"),
        (change("R6", "raw_rows_affected", 3_703), "does not fit: R6, all rows$"),
        (change("R7", "raw_rows_affected", 918), "does not fit: R7$"),
        (change("R9", "raw_rows_affected", 8_794), "does not fit: R9$"),
        (change("R8", "raw_rows_affected", 1), "does not fit: R8, all rows"),
        (change("R10", "raw_rows_affected", 1), "does not fit: R10"),
    ],
)
def test_other_steps_stop_the_app(tables, damage, problem):
    quality.check_words(tables)
    damage(tables["cleaning"])
    with pytest.raises(ValueError, match=problem):
        quality.check_words(tables)


def test_steps_that_end_elsewhere_stop_the_app(tables):
    tables["cleaning"].loc[6, ["rows_removed", "rows_left"]] = [1, 316_980]
    with pytest.raises(ValueError, match="ends at another number"):
        quality.check_words(tables)


@pytest.mark.parametrize(
    ("first", "second", "wrong"), [("R6", "R8", "R6"), ("R8", "R6", "R8, ref")]
)
def test_one_row_moved_between_two_steps_is_noticed(tables, first, second, wrong):
    """The last number of orders stays the same."""
    table = tables["cleaning"].set_index("rule")
    table.loc[first, "rows_removed"] -= 1
    table.loc[second, "rows_removed"] += 1
    table["rows_left"] = quality.RAW_ROWS - table["rows_removed"].cumsum()
    with pytest.raises(ValueError, match=f"does not fit: .*{wrong}"):
        quality.check_words({**tables, "cleaning": table.reset_index()})


@pytest.mark.parametrize("table", ["day_hours", "night_hours"])
def test_another_worth_of_the_clean_orders_stops_the_app(tables, table):
    tables[table].loc[0, "gmv"] += 0.01
    with pytest.raises(ValueError, match="does not fit: the worth of the clean orders"):
        quality.check_words(tables)
