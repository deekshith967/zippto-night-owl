"""The 12 queries need the raw files, sql/tables.sql and nothing else.

tables.sql cleans the orders itself. These tests show that it gets the same orders as
Python on made-up data, and that the inputs which stop rules R2 to R8 in Python stop it too.
"""

import re
import runpy
import shutil
import subprocess
import sys

import duckdb
import pandas as pd
import pytest

from nightowl.answer_checks import check_cleaning, open_database, run_queries
from nightowl.answers import QUESTIONS
from nightowl.clean import CleaningError, clean_orders, read_orders
from nightowl.config import CITY_MAP, LAUNCH_NIGHTS, SQL_DIR
from tests.conftest import (
    EXAMPLE_C_NIGHTS,
    EXAMPLE_NIGHTS,
    TWO_WEEKS,
    clean_folder,
    write_answer_files,
    write_costs,
    write_raw,
)
from tests.test_answers import BY_HAND, COLUMNS, assert_rows, both
from tests.test_clean import add_row, change, refund_rows

CUSTOMERS = [f"C{number:06d}" for number in range(1, 17)]
SAME = "0 rows differ"


def complete(folder, orders, stores):
    """The raw folder of example B, with every file the queries read."""
    raw_dir = write_costs(write_raw(folder / "raw", orders, stores))
    return write_answer_files(raw_dir, CUSTOMERS, free=set(CUSTOMERS[::2]))


def cleaned_in_sql(raw_dir, setting=""):
    with open_database(raw_dir, LAUNCH_NIGHTS) as con:
        if setting:
            con.execute(setting)
            con.execute((SQL_DIR / "tables.sql").read_text(encoding="utf-8"))
        return con.execute("SELECT * FROM clean_orders ORDER BY order_id").df()


# --- Raw files and sql/ in an empty folder ----------------------------------------------


@pytest.fixture(scope="module")
def judge(example_b_dirs, tmp_path_factory):
    """What somebody has who downloads the repository and the dataset: no cleaned file."""
    folder = tmp_path_factory.mktemp("judge")
    shutil.copytree(SQL_DIR, folder / "sql")
    shutil.copytree(example_b_dirs[0], folder / "data" / "raw")
    return folder


@pytest.mark.parametrize("question", QUESTIONS)
def test_each_query_runs_alone(judge, monkeypatch, question):
    """A new connection each time, so that no query can lean on another one."""
    monkeypatch.chdir(judge)
    with duckdb.connect() as con:
        con.execute((judge / "sql" / "tables.sql").read_text(encoding="utf-8"))
        table = con.execute((judge / "sql" / f"{question}.sql").read_text(encoding="utf-8")).df()
    assert list(table) == COLUMNS[question]
    assert_rows(table, BY_HAND["B"][question])


def run_script(judge, *arguments):
    command = [sys.executable, "-B", "-I", str(judge / "sql" / "run.py"), *arguments]
    return subprocess.run(
        command, cwd=judge.parent, capture_output=True, encoding="utf-8", timeout=120, check=False
    )


def test_script_prints_every_answer(judge):
    done = run_script(judge)
    assert done.returncode == 0, done.stderr
    assert re.findall(r"^Question (\d+)$", done.stdout, re.MULTILINE) == [
        str(number) for number in range(1, 13)
    ]
    assert "644000.0" in done.stdout and "860.1" in done.stdout
    assert "None" not in done.stdout  # the day store cost is unknown, so its cell is empty


def test_script_prints_one_answer(judge):
    done = run_script(judge, "7")
    assert done.returncode == 0, done.stderr
    assert "Question 7" in done.stdout and "Question 8" not in done.stdout
    assert "-257625.29" in done.stdout


@pytest.mark.parametrize("arguments", [["13"], ["0"], ["seven"], ["1", "2"], ["-1"]])
def test_script_explains_a_wrong_number(judge, arguments):
    done = run_script(judge, *arguments)
    assert done.returncode == 2
    assert "python sql/run.py" in done.stderr


@pytest.mark.parametrize("line", ["O0099999,C000001", 'O0099999,"C000001', "O0099999" + ",x" * 20])
def test_script_does_not_show_a_row_it_cannot_read(judge, tmp_path, line):
    """Far down the file, where DuckDB has stopped guessing the format and quotes the line."""
    folder = shutil.copytree(judge, tmp_path / "judge")
    path = folder / "data" / "raw" / "orders.csv"
    header, *rows = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join([header, *rows * 1_500, line, *rows]) + "\n", encoding="utf-8")
    done = run_script(folder)
    assert done.returncode == 1
    assert "cannot be read" in done.stderr
    assert not re.search(r"C0000|O0099", done.stderr + done.stdout)


def test_script_names_a_broken_rule(judge, tmp_path):
    folder = shutil.copytree(judge, tmp_path / "judge")
    replace(folder / "data" / "raw" / "orders.csv", "Bombay", "Pune")
    done = run_script(folder)
    assert done.returncode == 1
    assert "R4 city unknown" in done.stderr


def test_script_says_which_file_is_missing(judge, tmp_path):
    folder = shutil.copytree(judge, tmp_path / "judge")
    (folder / "data" / "raw" / "stores.csv").unlink()
    done = run_script(folder)
    assert done.returncode == 1
    assert "stores.csv" in done.stderr
    assert "Traceback" not in done.stderr


def test_script_never_writes_order_rows_to_disk(judge, monkeypatch, capsys):
    """DuckDB would put rows in a temporary folder if the memory ran out."""
    connect, seen = duckdb.connect, []

    def watched(*arguments, **options):
        con = connect(*arguments, **options)
        seen.append(con.execute("SELECT current_setting('temp_directory')").fetchone())
        return con

    monkeypatch.setattr(duckdb, "connect", watched)
    monkeypatch.setattr(sys, "argv", ["run.py", "11"])
    with pytest.raises(SystemExit) as done:
        runpy.run_path(str(judge / "sql" / "run.py"), run_name="__main__")
    assert (done.value.code, seen) == (0, [("",)])
    assert "Question 11" in capsys.readouterr().out


# --- The same orders as Python -------------------------------------------------------------


@pytest.mark.parametrize(
    ("example", "nights"),
    [
        ("example_dirs", EXAMPLE_NIGHTS),
        ("example_b_dirs", LAUNCH_NIGHTS),
        ("example_c_dirs", EXAMPLE_C_NIGHTS),
    ],
)
def test_sql_cleans_like_python(request, example, nights):
    check = check_cleaning(*request.getfixturevalue(example), nights)
    assert (check.passed, check.actual) == (True, SAME)


def test_sql_cleans_two_weeks_like_python(two_weeks):
    assert check_cleaning(two_weeks / "raw", two_weeks / "data", TWO_WEEKS).passed


def test_hand_calculated_totals(example_b_dirs):
    orders = cleaned_in_sql(example_b_dirs[0])
    totals = orders[["gmv", "discount", "delivery_fee", "refund_amount"]].sum()
    assert len(orders) == orders["order_id"].nunique() == 13
    assert totals.tolist() == pytest.approx([2346.05, 92.36, 150.00, 60.40])
    refunded = orders[orders["refund_time_ist"].notna()]
    assert refunded["order_id"].tolist() == ["O0000014"]


@pytest.mark.parametrize(
    "tamper",
    [
        lambda t: t.iloc[1:],
        lambda t: pd.concat([t, t.iloc[:1]]),
        lambda t: t.assign(gmv=t["gmv"].where(t.index != 3, t["gmv"] + 0.01)),
        lambda t: t.assign(gmv=t["gmv"].where(t.index != 3, t["gmv"] + 0.004)),
        lambda t: t.assign(city=t["city"].where(t.index != 3, "Hyderabad")),
        lambda t: t.assign(refund_time_ist=pd.NaT),
        lambda t: t.assign(delivered_minutes=t["delivered_minutes"] + 1),
    ],
    ids=[
        "row missing",
        "row twice",
        "one paisa",
        "less than a paisa",
        "city",
        "refund time",
        "minutes",
    ],
)
def test_a_different_cleaned_file_is_noticed(example_b_dirs, tmp_path, tamper):
    raw_dir, data_dir = example_b_dirs
    copy = shutil.copytree(data_dir, tmp_path / "data", ignore=shutil.ignore_patterns("raw"))
    path = copy / "processed" / "orders_clean.parquet"
    tamper(pd.read_parquet(path)).to_parquet(path, index=False)
    check = check_cleaning(raw_dir, copy, LAUNCH_NIGHTS)
    assert not check.passed
    assert check.actual != SAME


@pytest.mark.parametrize(
    "column",
    [
        "order_id",
        "customer_id",
        "city",
        "order_time_ist",
        "gmv",
        "discount",
        "delivery_fee",
        "promised_minutes",
        "delivered_minutes",
        "refund_amount",
        "refund_time_ist",
    ],
)
def test_one_changed_value_in_any_column_is_noticed(example_b_dirs, tmp_path, column):
    raw_dir, data_dir = example_b_dirs
    copy = shutil.copytree(data_dir, tmp_path / "data", ignore=shutil.ignore_patterns("raw"))
    path = copy / "processed" / "orders_clean.parquet"
    table = pd.read_parquet(path)
    refunded = table["refund_time_ist"].notna()  # the one order with a value in every column
    values = table.loc[refunded, column]
    if "time" in column:
        changed = values + pd.Timedelta(seconds=1)
    else:
        changed = values + ("x" if column in ("order_id", "customer_id", "city") else 1)
    table.loc[refunded, column] = changed
    table.to_parquet(path, index=False)
    assert check_cleaning(raw_dir, copy, LAUNCH_NIGHTS).actual == "2 rows differ"


def test_city_names_are_the_ones_python_uses(example_b_dirs):
    with open_database(example_b_dirs[0], LAUNCH_NIGHTS) as con:
        assert dict(con.execute("SELECT * FROM city_names").fetchall()) == CITY_MAP


@pytest.mark.parametrize("zone", ["UTC", "Asia/Kolkata", "America/New_York"])
def test_the_time_zone_of_the_computer_does_not_matter(example_b_dirs, zone):
    orders = cleaned_in_sql(example_b_dirs[0], f"SET TimeZone = '{zone}'")
    pd.testing.assert_frame_equal(orders, cleaned_in_sql(example_b_dirs[0]))
    times = orders.set_index("order_id")["order_time_ist"]
    assert times["O0000006"] == pd.Timestamp("2026-10-08 04:00:00")  # 22:30 UTC, day before


@pytest.mark.parametrize(
    "setting",
    [
        "TimeZone = 'America/New_York'",
        "Calendar = 'buddhist'",
        "integer_division = true",
        "default_collation = 'nocase'",
        "default_order = 'DESC'",
        "default_null_order = 'NULLS_FIRST'",
    ],
)
def test_other_settings_of_the_session_do_not_matter(judge, monkeypatch, setting):
    monkeypatch.chdir(judge)
    with duckdb.connect() as con:
        con.execute(f"SET {setting}")
        con.execute((judge / "sql" / "tables.sql").read_text(encoding="utf-8"))
        for question, rows in BY_HAND["B"].items():
            query = (judge / "sql" / f"{question}.sql").read_text(encoding="utf-8")
            assert_rows(con.execute(query).df(), rows)


def test_capitals_matter_even_if_the_session_ignores_them(raw, stores, tmp_path):
    raw_dir = complete(tmp_path, change(raw, 25, status="Delivered"), stores)
    with duckdb.connect() as con:
        con.execute("SET default_collation = 'nocase'")
        con.execute("SET VARIABLE raw_dir = ?", [raw_dir.as_posix()])
        with pytest.raises(duckdb.InvalidInputException, match="R5"):
            con.execute((SQL_DIR / "tables.sql").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("time", "source", "found"),
    [
        ("2026-08-02 23:59:59", "app", None),
        ("2026-08-02T18:29:59Z", "legacy_pos", None),
        ("2026-08-02T18:30:00Z", "legacy_pos", "2026-08-03 00:00:00"),
        ("2026-08-03 00:00:00", "app", "2026-08-03 00:00:00"),
        ("2026-11-22T18:29:59Z", "legacy_pos", "2026-11-22 23:59:59"),
        ("2026-11-22T18:30:00Z", "legacy_pos", None),
    ],
)
def test_edges_of_the_sixteen_weeks(raw, stores, tmp_path, time, source, found):
    changed = change(raw, 25, created_at=time, source_system=source)
    raw_dir = complete(tmp_path, changed, stores)
    orders = cleaned_in_sql(raw_dir).set_index("order_id")
    question_1 = run_queries(raw_dir, LAUNCH_NIGHTS)["q01"]  # it has its own dates
    assert_rows(question_1, [(12 if found is None else 13,)])
    if found is None:
        assert "O0000016" not in orders.index
    else:
        assert orders.loc["O0000016", "order_time_ist"] == pd.Timestamp(found)


def test_every_raw_row_counts_in_the_questions_about_rows(raw, stores, tmp_path):
    """Two more rows: a UTC row a second time, and an order with its fee typed differently."""
    more = add_row(add_row(raw, like=3), like=25, delivery_fee="15.00")
    dirs = clean_folder(complete(tmp_path, more, stores), tmp_path / "data")
    (rows, ids, copies, no_tests, exact), (utc_rows,) = (
        BY_HAND["B"][question][0] for question in ("q10", "q11")
    )
    for answers in both(dirs, LAUNCH_NIGHTS).values():
        assert_rows(answers["q10"], [(rows + 2, ids, copies + 2, no_tests + 2, exact + 1)])
        assert_rows(answers["q11"], [(utc_rows + 1,)])


def test_three_copies_typed_differently_count_once(raw, stores, tmp_path):
    changed = add_row(change(raw, 2, gmv="100.0", delivered_minutes="9"), like=1, city="BLR")
    raw_dir = complete(tmp_path, changed, stores)
    assert len(cleaned_in_sql(raw_dir)) == 13
    assert check_cleaning(*clean_folder(raw_dir, tmp_path / "data"), LAUNCH_NIGHTS).passed


def test_full_refund_and_refund_of_a_test_order_are_no_problem(raw, stores, tmp_path):
    """The test refund has no original order, but R7 removes it before R8 looks."""
    test_refund = {"order_id": "T0000009-R", "status": "REFUNDED", "gmv": "-1.00"}
    changed = add_row(refund_rows(raw, gmv="-500.00"), like=21, **test_refund)
    raw_dir = complete(tmp_path, changed, stores)
    orders = cleaned_in_sql(raw_dir)
    assert (len(orders), orders["refund_amount"].sum()) == (13, 500)
    assert check_cleaning(*clean_folder(raw_dir, tmp_path / "data"), LAUNCH_NIGHTS).passed


# --- Where Python stops, SQL stops -----------------------------------------------------------

STOPS = [
    *(
        ("R3", 25, {"created_at": time})
        for time in (
            "2026-10-05T12:00:00+05:30",
            "2026-10-05T12:00:00",
            "05-10-2026 12:00:00",
            "2026-13-05 12:00:00",
            "2026-10-05 24:00:00",  # DuckDB alone would accept this as the next day
            "2026-10-05T12:00:00Z",
            "-026-10-05 12:00:00",
            "",
        )
    ),
    ("R3", 10, {"created_at": "2026-10-07 22:30:00"}),  # legacy row without Z
    ("R3", 10, {"created_at": "-026-10-07T17:00:00Z"}),
    ("R4", 25, {"city": "Pune"}),
    ("R4", 25, {"city": ""}),
    ("R4", 25, {"city": "Bengaluru"}),  # not the store's city
    ("R4", 25, {"store_id": "SPUN00"}),
    *(
        ("R5", 25, values)
        for values in (
            {"status": "RETURNED"},
            {"gmv": ""},
            {"gmv": "abc"},
            {"gmv": "210.005"},  # DuckDB alone would round it
            {"gmv": "0.0"},
            {"gmv": "-5.0"},
            {"discount": "-1.0"},
            {"discount": ""},
            {"delivery_fee": "-1.0"},
            {"delivery_fee": "x"},
            {"delivered_minutes": ""},
            {"delivered_minutes": "9.5"},
            {"promised_minutes": ""},
            {"promised_minutes": "10.5"},
            {"is_test": "yes"},
            {"order_id": ""},
            {"order_id": "O0000016 "},
            {"order_id": "O0000016-R"},
            {"customer_id": ""},
            {"rider_id": ""},
            {"source_system": "web"},
            {"gmv": "\uff12\uff11\uff10"},
        )
    ),
    ("R5", 21, {"order_id": "O0000099-R"}),  # refund ID on a delivered test row
    *(
        ("R6", row, values)
        for row, values in (
            (2, {"gmv": "100.01"}),
            (2, {"promo_code": "SAVE15"}),
            (2, {"discount": "0.01"}),
            (2, {"delivery_fee": "0.0"}),
            (2, {"status": "CANCELLED"}),
            (2, {"store_id": "SBEN01"}),
            (4, {"rider_id": "RBEN002"}),
            (4, {"customer_id": "C000009"}),
            (6, {"delivered_minutes": "10.0"}),
            (6, {"promised_minutes": "15"}),
            (8, {"created_at": "2026-10-06T18:30:01Z"}),
            (19, {"gmv": "-60.41"}),
            (23, {"delivered_minutes": "9.0"}),
        )
    ),
    ("R7", 25, {"is_test": "True"}),
    ("R7", 25, {"customer_id": "C_TEST_QA"}),
    ("R7", 25, {"order_id": "T0000009"}),
]


def assert_both_stop(folder, orders, stores, rule):
    with pytest.raises(CleaningError) as python:
        clean_orders(orders, stores)
    assert python.value.rule == rule
    with pytest.raises(duckdb.InvalidInputException, match=rf"cleaning rule.*{rule}"):
        cleaned_in_sql(complete(folder, orders, stores))


@pytest.mark.parametrize(("rule", "row", "values"), STOPS)
def test_sql_stops_where_python_stops(raw, stores, tmp_path, rule, row, values):
    assert_both_stop(tmp_path, change(raw, row, **values), stores, rule)


@pytest.mark.parametrize(
    "values",
    [
        {"order_id": "O0000099-R"},
        {
            "order_id": "O0000015-R",  # its order was cancelled
            "customer_id": "C000015",
            "store_id": "SHYD00",
            "rider_id": "RHYD001",
            "city": "Hyderabad",
        },
        {"gmv": "-500.01"},
        {"customer_id": "C000009"},
        {"rider_id": "RBEN002"},
        {"store_id": "SBEN01"},
    ],
)
def test_sql_stops_at_a_refund_python_refuses(raw, stores, tmp_path, values):
    assert_both_stop(tmp_path, refund_rows(raw, **values), stores, "R8")


def test_a_stop_names_the_rule_and_quotes_no_order(raw, stores, tmp_path):
    raw_dir = complete(tmp_path, change(raw, 25, gmv="abc", city="Pune"), stores)
    with pytest.raises(duckdb.InvalidInputException) as error:
        cleaned_in_sql(raw_dir)
    assert "R4" in str(error.value) and "R5" in str(error.value)
    assert not re.search(r"abc|Pune|O0000016|C000016", str(error.value))


@pytest.mark.parametrize(
    "edit",
    [
        lambda text: text.splitlines()[0] + "\n",
        lambda text: text.replace("promo_code", "promo", 1),
        lambda text: text.replace(",gmv,", ",GMV,", 1),
        lambda text: text.replace("discount,delivery_fee", "delivery_fee,discount", 1),
        lambda text: "".join(f"{line},x\n" for line in text.splitlines()),
        lambda text: "a line before the header\n" + text,
        lambda text: text + "# the end\n",
    ],
    ids=["no rows", "other name", "capitals", "other order", "one more", "line before", "comment"],
)
def test_another_layout_of_the_order_file_stops_both(raw, stores, tmp_path, edit):
    raw_dir = complete(tmp_path, raw, stores)
    path = raw_dir / "orders.csv"
    path.write_text(edit(path.read_text(encoding="utf-8")), encoding="utf-8")
    with pytest.raises((CleaningError, ValueError)):
        clean_orders(read_orders(raw_dir), stores)
    with pytest.raises(duckdb.Error):
        cleaned_in_sql(raw_dir)


def test_no_clean_orders_after_a_stop_even_if_the_session_carries_on(raw, stores, tmp_path):
    """Such as a program that runs one statement at a time and goes on after an error."""
    good = complete(tmp_path / "good", raw, stores)
    bad = complete(tmp_path / "bad", change(raw, 25, city="Pune"), stores)
    with open_database(good, LAUNCH_NIGHTS) as con:
        assert run_and_carry_on(con, bad) == 2  # the rule, and the table that needs it
        assert "clean_orders" not in tables_left(con)


def run_and_carry_on(con, raw_dir):
    """Every statement of tables.sql, whatever fails. Return the number that failed."""
    con.execute("SET VARIABLE raw_dir = ?", [raw_dir.as_posix()])
    failed = 0
    for statement in duckdb.extract_statements(
        (SQL_DIR / "tables.sql").read_text(encoding="utf-8")
    ):
        try:
            con.execute(statement)
        except duckdb.Error:
            failed += 1
    return failed


def tables_left(con):
    return {name for (name,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}


@pytest.mark.parametrize(
    "file",
    [
        "orders.csv",
        "stores.csv",
        "experiment_assignment.csv",
        "cost_sheet.json",
        "cost_rider_by_hour.csv",
    ],
)
def test_no_old_rows_are_used_when_a_file_is_missing(raw, stores, tmp_path, file):
    """The same session first reads good files, then a folder in which one is missing."""
    good = complete(tmp_path / "good", raw, stores)
    bad = complete(tmp_path / "bad", raw, stores)
    (bad / file).unlink()
    with open_database(good, LAUNCH_NIGHTS) as con:
        assert "clean_orders" in tables_left(con)
        assert run_and_carry_on(con, bad) > 1
        assert "clean_orders" not in tables_left(con)


def test_no_old_nights_are_used_when_a_date_is_wrong(raw, stores, tmp_path):
    raw_dir = complete(tmp_path, raw, stores)
    with open_database(raw_dir, LAUNCH_NIGHTS) as con:
        con.execute("SET VARIABLE first_night = 'no date'")
        assert run_and_carry_on(con, raw_dir) == 1
        assert "service_dates" not in tables_left(con)


def test_your_own_table_cannot_stand_in_for_the_rule_check(raw, stores, tmp_path):
    bad = complete(tmp_path, change(raw, 25, city="Pune"), stores)
    with duckdb.connect(tmp_path / "own.duckdb") as con:
        con.execute("CREATE TABLE rules_kept AS SELECT true AS all_kept")
        assert run_and_carry_on(con, bad) == 2
        assert "clean_orders" not in tables_left(con)


def test_tables_of_the_same_name_in_your_own_database_are_safe(raw, stores, tmp_path):
    names = tuple(re.findall(r"TEMP TABLE (\w+)", (SQL_DIR / "tables.sql").read_text("utf-8")))
    assert len(names) == 11
    with duckdb.connect(tmp_path / "own.duckdb") as con:
        for name in names:
            con.execute(f"CREATE TABLE {name} AS SELECT 'mine' AS owner")
        assert run_and_carry_on(con, complete(tmp_path, raw, stores)) == 0
        assert con.execute("SELECT count(*) FROM clean_orders").fetchone() == (13,)
        for name in names:
            assert con.execute(f"SELECT * FROM own.main.{name}").fetchall() == [("mine",)]


def without_line(path, start):
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(x for x in lines if not x.startswith(start)), encoding="utf-8")


def replace(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def with_line(path, line):
    path.write_text(path.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("file", "edit", "message"),
    [
        ("cost_rider_by_hour.csv", lambda p: without_line(p, "3,"), "costs"),
        ("cost_rider_by_hour.csv", lambda p: with_line(p, "3,58"), "costs"),
        ("cost_rider_by_hour.csv", lambda p: replace(p, "3,58", "24,58"), "costs"),
        ("cost_rider_by_hour.csv", lambda p: replace(p, "3,58", "3,"), "costs"),
        ("cost_rider_by_hour.csv", lambda p: replace(p, "3,58", "3,-58"), "costs"),
        ("cost_sheet.json", lambda p: p.write_text("{}", encoding="utf-8"), "costs"),
        ("cost_sheet.json", lambda p: replace(p, "2300.0", "-2300.0"), "costs"),
        ("stores.csv", lambda p: with_line(p, "SBEN00,Bengaluru,True"), "stores"),
        ("stores.csv", lambda p: with_line(p, "SMUM09,Mumbai,yes"), "stores"),
        ("experiment_assignment.csv", lambda p: without_line(p, "C000002"), "groups"),
        ("experiment_assignment.csv", lambda p: with_line(p, "C000002,control,"), "groups"),
        ("experiment_assignment.csv", lambda p: with_line(p, "C000099,Control,"), "groups"),
    ],
)
def test_other_files_that_would_give_a_wrong_answer_stop(
    raw, stores, tmp_path, file, edit, message
):
    raw_dir = complete(tmp_path, raw, stores)
    edit(raw_dir / file)
    with pytest.raises(duckdb.InvalidInputException, match=message):
        cleaned_in_sql(raw_dir)
