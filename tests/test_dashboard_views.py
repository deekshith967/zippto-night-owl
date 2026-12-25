"""The words of the dashboard: every number, and what stands in place of a missing one."""

import dataclasses
import itertools
import json
import re
import shutil

import pandas as pd
import pytest

from nightowl import dashboard, review
from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR, PROJECT_ROOT
from nightowl.dashboard import (
    ALL_CITIES,
    ALL_HOURS,
    CITIES,
    DAY,
    DAY_HOURS,
    EVERYONE,
    GROUPS,
    HOURS,
    METRICS,
    NIGHT,
    NIGHT_HOURS,
    SHOWN,
    Choice,
    Result,
    explore,
    explore_store,
)
from nightowl.economics_checks import check_no_ids

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / views.DASHBOARD_FILE).exists(), reason="outputs/dashboard.json is missing"
)
RANGES = list(itertools.combinations_with_replacement(range(1, 17), 2))
EXPECTED = PROJECT_ROOT / "tests" / "expected"
WORDS = {
    views.HIDDEN,
    views.UNKNOWN,
    views.NOT_SPLIT,
    views.NOT_CALCULATED,
    views.NONE,
    views.BEFORE_LAUNCH,
}
# One value of a tile: a count, an amount or a percentage, with Indian grouping.
NUMBER = re.compile(r"-?₹?(\d{1,2},)*\d{1,3}(\.\d{1,2})?%?")


@pytest.fixture(scope="module")
def saved():
    return views.load(OUTPUT_DIR)


@pytest.fixture(scope="module")
def tables(saved):
    return saved.tables


FULL = Result(
    status=SHOWN,
    orders=1_234,
    gmv=617_000.0,
    gmv_per_order=500.0,
    direct_contribution_per_order=50.0,
    margin_per_order=-25.5,
    margin_basis=dashboard.AFTER_STORE_COST,
    on_time_pct=75.0,
    repeat_rate_pct=33.3,
    direct_contribution=61_700.0,
    margin=-31_467.0,
    on_time_orders=926,
)


# --- One result ------------------------------------------------------------------------------


def test_tiles_show_each_value_with_the_two_numbers_behind_it():
    found = [(tile.label, tile.value, tile.working) for tile in views.tiles(FULL)]
    assert found == [
        ("Delivered orders", "1,234", "Without duplicates, test orders and cancelled orders"),
        ("GMV", "₹6,17,000", "Before discounts and refunds"),
        ("Average order value", "₹500.00", "₹6,17,000 ÷ 1,234 orders"),
        ("Direct contribution per order, before store costs", "₹50.00", "₹61,700 ÷ 1,234 orders"),
        (
            "Contribution per order after night store cost",
            "-₹25.50",
            "-₹31,467 ÷ 1,234 orders",
        ),
        ("On-time %", "75.00%", "926 ÷ 1,234 orders"),
        (
            "Repeat rate",
            "33.3%",
            "Customers with 2 or more of these orders ÷ customers with 1 or more",
        ),
    ]


@pytest.mark.parametrize(
    ("rate", "written"),
    [(22.0, "22%"), (85.7, "85.7%"), (100.0, "100%"), (0.0, "0%"), (7.0, "7%")],
)
def test_whole_percent_repeat_rates_have_no_decimals(rate, written):
    assert views.repeat_text(rate) == written


def test_the_scale_of_a_chart_has_the_unit_of_its_metric():
    units = {name: views.unit(name) for name in METRICS}
    assert units == {
        "orders": "Orders",
        "gmv": "₹",
        "gmv_per_order": "₹ per order",
        "direct_contribution_per_order": "₹ per order",
        "margin_per_order": "₹ per order",
        "on_time_pct": "%",
        "repeat_rate_pct": "%",
    }


@pytest.mark.parametrize(
    ("basis", "word"),
    [
        (dashboard.DAY_BEFORE_STORE_COST, "Unknown"),
        (dashboard.ALL_BEFORE_STORE_COST, "Unknown"),
        (dashboard.GROUP_BEFORE_STORE_COST, "Not split"),
    ],
)
def test_a_missing_margin_is_a_word_with_a_reason_and_never_zero(basis, word):
    result = dataclasses.replace(FULL, margin_per_order=None, margin=None, margin_basis=basis)
    tile = views.tiles(result)[4]
    assert (tile.value, tile.working, tile.note) == (word, "", basis)


def test_a_hidden_repeat_rate_gives_the_reason_but_no_number():
    hidden = dataclasses.replace(FULL, repeat_rate_pct=None, repeat_note=dashboard.REPEAT_HIDDEN)
    tile = views.tiles(hidden)[6]
    assert (tile.value, tile.note) == ("Hidden", dashboard.REPEAT_HIDDEN)
    of_a_store = dataclasses.replace(hidden, repeat_note=dashboard.NO_STORE_REPEAT)
    assert views.tiles(of_a_store)[6].value == "Not calculated"


@pytest.mark.parametrize(
    ("status", "word"),
    [
        (dashboard.NO_ORDERS, "No orders"),
        (dashboard.NOT_LAUNCHED, "Not launched"),
        (dashboard.TOO_FEW, "Hidden"),
        (dashboard.NO_STORE_HOURS, "Hidden"),
    ],
)
def test_a_result_that_is_not_shown_has_the_same_word_everywhere(status, word):
    assert {views.value_text(name, Result(status)) for name in METRICS} == {word}


def test_the_filters_are_written_as_one_line():
    assert (
        views.describe(Choice()) == "All cities · Night, 00:00 to 03:59 · weeks 9 to 16 · Everyone"
    )
    one = Choice("Mumbai", "22-23", 3, 3, "control")
    assert views.describe(one) == "Mumbai · 22:00 to 23:59 · week 3 · ₹25 fee"
    assert views.describe(one, views.BY_CITY) == "22:00 to 23:59 · week 3 · ₹25 fee"
    assert views.describe(one, views.BY_HOURS) == "Mumbai · week 3 · ₹25 fee"
    assert views.describe(one, views.BY_GROUP) == "Mumbai · 22:00 to 23:59 · week 3"
    assert views.describe(one, views.BY_STORE) == views.describe(one)


def test_the_names_of_hours_and_groups_are_those_of_the_definition():
    assert views.GROUP_NAMES == {
        "everyone": "Everyone",
        "free_delivery": "Free night delivery",
        "control": "₹25 fee",
    }
    assert views.HOUR_NAMES[NIGHT] == "Night, 00:00 to 03:59"
    assert views.HOUR_NAMES[DAY] == "Day, 04:00 to 23:59"
    assert views.HOUR_NAMES["02"] == "02:00 to 02:59"


def test_the_store_cost_in_the_text_is_the_one_in_the_data(tables):
    assert set(tables["store_costs"]["store_cost"] / 7) == {2_300}
    assert "₹2,300 for every night store, every night" in dashboard.AFTER_STORE_COST


def test_every_filter_value_has_a_name():
    assert list(views.CITY_NAMES) == [ALL_CITIES, *CITIES]
    assert set(views.HOUR_NAMES) == set(HOURS)
    assert set(views.GROUP_NAMES) == set(GROUPS)
    assert views.HOUR_NAMES["02"] == "02:00 to 02:59"
    for names in (views.CITY_NAMES, views.HOUR_NAMES, views.GROUP_NAMES):
        assert len(set(names.values())) == len(names)


# --- Every choice of filters, on the saved results ---------------------------------------------


@pytest.mark.parametrize("group", GROUPS)
def test_every_choice_is_a_number_or_a_known_word(tables, group):
    """All 22,440 choices, a third in each group. No "nan", "None" or number of customers."""
    seen, choices = set(), 0
    for city, hours, (first, last) in itertools.product(views.CITY_NAMES, HOURS, RANGES):
        result = explore(tables, Choice(city, hours, first, last, group))
        choices += 1
        for name, tile in zip(METRICS, views.tiles(result), strict=True):
            value = getattr(result, name)
            if value is None:
                assert tile.value in WORDS
                assert not re.search(
                    r"\d", tile.value + tile.working.replace("2 or", "").replace("1 or", "")
                )
                assert tile.note or result.status != SHOWN
                seen.add(tile.value)
            else:
                assert NUMBER.fullmatch(tile.value), tile
            assert not re.search(r"nan|none|inf\b", " ".join(tile.__dict__.values()), re.I)
        if result.repeat_rate_pct is not None:
            decimals = views.value_text("repeat_rate_pct", result).partition(".")[2]
            assert bool(decimals) == (result.repeat_rate_pct % 1 != 0)
    assert choices == 7_480
    expected = {views.HIDDEN, views.BEFORE_LAUNCH, views.UNKNOWN}
    if group != EVERYONE:
        expected.add(views.NOT_SPLIT)
    assert seen == expected


# --- Side by side ----------------------------------------------------------------------------


@pytest.mark.parametrize("hours", [NIGHT, DAY, ALL_HOURS])
@pytest.mark.parametrize("group", GROUPS)
@pytest.mark.parametrize(("first", "last"), [(9, 16), (1, 16), (13, 13)])
def test_parts_add_up_to_the_whole(tables, hours, group, first, last):
    """Cities, hours, groups and stores each split the same orders once."""
    choice = Choice(ALL_CITIES, hours, first, last, group)
    whole = explore(tables, choice)
    for by in views.COMPARISONS:
        if by == views.BY_GROUP and group != EVERYONE:
            continue
        parts = [result for _, result in views.compare(tables, choice, by)]
        if any(part.status == dashboard.TOO_FEW for part in parts):
            assert by == views.BY_HOURS and group != EVERYONE
            continue
        assert sum(part.orders for part in parts) == whole.orders
        assert sum(part.on_time_orders for part in parts) == whole.on_time_orders
        for total in ("gmv", "direct_contribution"):
            assert sum(getattr(p, total) for p in parts) == pytest.approx(getattr(whole, total))
        if whole.margin is not None and by != views.BY_GROUP:
            assert sum(part.margin for part in parts) == pytest.approx(whole.margin)


def test_comparisons_change_one_filter_only(tables):
    choice = Choice("Mumbai", "02", 9, 12, "control")
    for by, field, values in (
        (views.BY_CITY, "city", CITIES),
        (views.BY_HOURS, "hours", NIGHT_HOURS),
        (views.BY_GROUP, "group", GROUPS[1:]),
    ):
        expected = [explore(tables, dataclasses.replace(choice, **{field: v})) for v in values]
        assert [result for _, result in views.compare(tables, choice, by)] == expected


def test_hours_stand_beside_the_other_hours_of_their_period():
    assert views.bands_beside(ALL_HOURS) == (*NIGHT_HOURS, *DAY_HOURS)
    for hours in (NIGHT, *NIGHT_HOURS):
        assert views.bands_beside(hours) == NIGHT_HOURS
    for hours in (DAY, *DAY_HOURS):
        assert views.bands_beside(hours) == DAY_HOURS


def test_night_lists_only_stores_that_open_at_night(tables):
    night = views.stores_of(tables, Choice())
    every = views.stores_of(tables, Choice(hours=DAY))
    assert (len(night), len(every)) == (16, 28)
    assert set(night) < set(every)
    assert {city for city, _ in views.stores_of(tables, Choice("Mumbai", DAY))} == {"Mumbai"}
    assert all(result.status == SHOWN for _, result in views.compare(tables, Choice(), "Store"))


def test_weeks_are_shown_one_by_one(tables):
    choice = Choice(first_week=8, last_week=11)
    weeks = views.by_week(tables, choice)
    assert [week for week, _ in weeks] == [8, 9, 10, 11]
    assert weeks[0][1].status == dashboard.NOT_LAUNCHED
    whole = explore(tables, choice)
    assert sum(result.orders for _, result in weeks[1:]) == whole.orders
    store = views.by_week(tables, Choice(), "SBEN00")
    assert sum(r.orders for _, r in store) == explore_store(tables, Choice(), "SBEN00").orders


def test_a_table_holds_every_metric_in_words(tables):
    rows = views.compare(tables, Choice(hours=DAY), views.BY_CITY)
    table = views.as_table(rows, "City")
    assert list(table) == ["City", *(metric.name for metric in METRICS.values())]
    assert table["City"].tolist() == list(CITIES)
    assert set(table["Contribution per order after night store cost"]) == {"Unknown"}


def test_each_reason_is_given_once(tables):
    rows = views.compare(tables, Choice(group="control"), views.BY_CITY)
    assert views.reasons(rows, "margin_per_order") == [
        f"Not split: {dashboard.GROUP_BEFORE_STORE_COST}"
    ]
    assert views.reasons(rows, "gmv") == []
    weeks = views.by_week(tables, Choice(first_week=7, last_week=9))
    assert views.reasons(weeks, "gmv") == [f"Not launched: {dashboard.NOT_LAUNCHED}"]
    shown = views.compare(tables, Choice(), views.BY_CITY)
    assert views.reasons(shown, "margin_per_order") == [dashboard.AFTER_STORE_COST]


def test_two_reasons_say_which_word_they_explain(tables):
    hours = views.compare(tables, Choice(hours=ALL_HOURS), views.BY_HOURS)
    assert views.reasons(hours, "margin_per_order") == [
        dashboard.SHARED_STORE_COST,
        f"Unknown: {dashboard.DAY_BEFORE_STORE_COST}",
    ]


def test_a_table_with_shared_store_costs_says_so_whatever_the_metric(tables):
    hours = views.compare(tables, Choice(), views.BY_HOURS)
    assert views.table_note(hours) == dashboard.SHARED_STORE_COST
    assert views.table_note(views.compare(tables, Choice(), views.BY_CITY)) == ""


def test_rates_of_single_weeks_are_explained_where_there_are_any(tables):
    assert "They cannot be averaged" in views.WEEKLY_RATES
    assert views.week_note(views.by_week(tables, Choice())) == views.WEEKLY_RATES
    assert views.week_note(views.by_week(tables, Choice(), "SBEN00")) == ""


def test_single_weeks_that_are_hidden_do_not_ask_for_other_weeks(tables):
    """The tile is shown for weeks 9 to 16, and no choice of weeks shows a single one."""
    choice = Choice("Hyderabad", "02", 9, 16, "control")
    assert explore(tables, choice).status == SHOWN
    weeks = views.by_week(tables, choice)
    assert {result.status for _, result in weeks} == {dashboard.NO_SINGLE_WEEKS}
    assert "Choose" not in dashboard.NO_SINGLE_WEEKS
    assert views.reasons(weeks, "gmv") == [f"Hidden: {dashboard.NO_SINGLE_WEEKS}"]


def test_a_chart_is_read_aloud_with_every_value():
    rows = [("A", FULL), ("B", dataclasses.replace(FULL, repeat_rate_pct=None))]
    assert views.spoken(rows, "repeat_rate_pct") == "Repeat rate: A 33.3%, B Hidden"


def test_every_word_has_its_meaning():
    assert set(views.MEANINGS) == WORDS
    starts = {
        "Hidden": "We know the value, but it could say something about a small group",
        "Unknown": "The data cannot tell. Day store costs are not in the data.",
        "Not split": "Both experiment groups share the night stores",
        "Not calculated": "Repeat rates are not worked out for single stores.",
        "No orders": "No delivered order matches the filters.",
        "Not launched": "Night delivery started in week 9.",
    }
    assert all(views.MEANINGS[word].startswith(start) for word, start in starts.items())
    assert "not zero" in views.MEANINGS[views.UNKNOWN]


def test_definitions_cover_every_metric():
    table = views.definitions()
    assert list(table) == ["Metric", "Top number", "Divided by"]
    lines = {name: (top, bottom) for name, top, bottom in table.itertuples(index=False)}
    assert lines["Average order value"] == ("GMV", "Delivered orders")
    assert lines["Direct contribution per order, before store costs"] == (
        "22% of (GMV minus discount), plus delivery fee, minus rider and packaging cost",
        "Delivered orders",
    )
    assert lines["On-time %"][0] == "Orders delivered within the promised minutes"
    assert lines["Repeat rate"] == (
        "Customers with two or more orders that match all the filters",
        "Customers with at least one order that matches all the filters",
    )
    assert table["Metric"].tolist() == [metric.name for metric in METRICS.values()]
    assert not table.isna().any(axis=None)


# --- Overview --------------------------------------------------------------------------------


def test_overview_night_result_is_the_official_one(saved, tables):
    night = views.night_result(saved.answers)
    assert (night.orders, review.percent(night.share_pct)) == (29_343, "16.89%")
    assert review.whole_rupees(night.result) == "-₹6,31,513"
    written = [
        review.rupees(night.per_order(total))
        for total in (night.contribution, night.store_cost, night.result)
    ]
    assert written == ["₹48.71", "₹70.23", "-₹21.52"]
    assert review.rupees(night.after_refunds) == "-₹34.44"
    assert "night -₹34.44" in saved.answers[6]["alternative_interpretation"]
    # The weekly chart below it uses the grouped tables. Both must tell the same story.
    assert explore(tables, Choice()).margin == pytest.approx(night.result)


def test_night_and_day_come_from_the_official_answers(saved):
    table = views.night_and_day(saved.answers)
    # Every label with its two numbers: a swapped heading would turn day into night.
    assert table.to_dict("split")["columns"] == ["Measure", "Night", "Day"]
    assert table.to_numpy().tolist() == [
        ["Delivered orders", "29,343", "1,44,383"],
        ["GMV (value before discounts and refunds)", "₹1,39,40,154", "₹8,30,63,651"],
        ["Average order value", "₹475.08", "₹575.30"],
        ["Direct contribution per order, before store costs", "₹48.71", "₹97.17"],
        ["Contribution per order after night store cost", "-₹21.52", "Unknown"],
        ["Delivered within the promised minutes", "80.31%", "66.58%"],
        ["Refunded value, % of GMV", "2.72%", "1.81%"],
    ]
    table = table.set_index("Measure")
    for question, row in (
        (4, "Average order value"),
        (5, "Delivered within the promised minutes"),
        (9, "Refunded value, % of GMV"),
    ):
        night, day = table.loc[row]
        assert saved.answers[question]["answer"] == f"Night {night}; day {day}"


def test_cities_stand_from_best_to_worst(saved):
    cities = views.city_margins(saved.answers)
    assert [city for city, _ in cities] == ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]
    assert [review.rupees(margin) for _, margin in cities] == [
        "-₹1.77",
        "-₹9.41",
        "-₹50.65",
        "-₹52.14",
    ]


def test_fee_effects_are_the_approved_ones(saved):
    table = views.fee_effects(saved.effects)
    assert list(table) == [
        "Per user in the experiment",
        "Free delivery",
        "₹25 fee",
        "Difference",
        "95% range of the difference",
    ]
    assert table.iloc[1, 4] == "-\u2060₹14.16 to -\u2060₹10.80"  # a minus never stands alone
    assert table.replace("\u2060", "", regex=True).to_numpy().tolist() == [
        ["Night orders per user", "0.747", "0.650", "0.097", "0.067 to 0.126"],
        [
            "Night contribution per user, before store cost",
            "₹27.82",
            "₹40.30",
            "-₹12.48",
            "-₹14.16 to -₹10.80",
        ],
    ]


# --- Official answers --------------------------------------------------------------------------


def test_answers_are_word_for_word_those_of_both_files(saved):
    table = views.answers_table(saved.answers)
    file = pd.read_csv(OUTPUT_DIR / views.CSV_FILE, encoding="utf-8-sig", dtype=str)
    assert table["No."].tolist() == list(range(1, 13))
    assert [text.replace("\\", "") for text in table["Official answer"]] == file["answer"].tolist()
    assert [entry["answer"] for entry in saved.answers.values()] == file["answer"].tolist()


def test_an_answer_with_a_ranking_is_not_turned_into_a_list():
    assert views.not_a_list("1. Bengaluru; 2. Mumbai") == "1\\. Bengaluru; 2. Mumbai"
    assert views.not_a_list("16.89%") == "16.89%"
    assert views.not_a_list("Night 2.72%") == "Night 2.72%"


def test_supporting_numbers_are_readable(saved):
    margin = views.supporting_numbers(saved.answers[6]).set_index("Period")
    assert margin.loc["day", "Night store cost"] == "Unknown"
    assert margin.loc["night", "Margin per order"] == "-₹21.52"
    # The two ways to count refunds must not change places. Both are in the official text.
    parts = {"minus 22% of refunds": "-₹24.36", "minus all refunds": "-₹34.44"}
    for name, value in parts.items():
        assert margin.loc["night", f"Margin per order, {name}"] == value
        assert f"night {value}" in saved.answers[6]["alternative_interpretation"]
    refunds = views.supporting_numbers(saved.answers[9]).set_index("Period")
    assert refunds.loc["night", "Refund rate %"] == "2.72%"
    assert refunds.loc["night", "Rate by refund time %"] == "3.63%"
    assert views.supporting_numbers(saved.answers[1]).iloc[0, 0] == "316,981"
    for entry in saved.answers.values():
        text = views.supporting_numbers(entry).to_csv()
        assert "_" not in text and "nan" not in text


def test_supporting_numbers_are_the_expected_ones(saved):
    """Every heading with its numbers. Two columns under one name would lose one of them."""
    found = []
    for number, entry in saved.answers.items():
        table = views.supporting_numbers(entry)
        hidden = len(set(views.CUSTOMER_COUNTS) & set(entry["results"][0]))
        assert len(table.columns) == len(entry["results"][0]) - hidden
        found.append(f"Question {number}\n{table.to_csv(index=False, sep='|')}")
    text = "\n".join(found).replace("\r\n", "\n")
    assert text == (EXPECTED / "supporting_numbers.txt").read_text(encoding="utf-8")


def test_customers_behind_the_repeat_rate_are_not_given(saved):
    assert {"night_customers", "repeat_customers"} <= set(saved.answers[8]["results"][0])
    assert list(views.supporting_numbers(saved.answers[8])) == ["Repeat rate %"]


def test_every_answer_has_the_text_of_its_query(saved):
    for number, query in saved.queries.items():
        assert saved.answers[number]["query_file"] == f"sql/q{number:02d}.sql"
        assert "SELECT" in query.upper()


def test_nothing_that_is_loaded_holds_an_id(saved):
    texts = {
        "answers": json.dumps(saved.answers, ensure_ascii=False),
        "csv": saved.answers_csv.decode("utf-8-sig"),
        "queries": "\n".join(saved.queries.values()),
        **{name: table.to_csv() for name, table in saved.tables.items()},
    }
    assert [check.check for check in check_no_ids(texts) if not check.passed] == []


# --- Files that are missing or do not fit together ---------------------------------------------


@pytest.fixture
def folder(tmp_path):
    for name in (*views.REPORTS, views.CSV_FILE):
        shutil.copyfile(OUTPUT_DIR / name, tmp_path / name)
    return tmp_path


def rewrite(path, **changes):
    report = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**report, **changes}), encoding="utf-8")


def read_csv(path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False)


def write_csv(path, table) -> None:
    """As the pipeline writes it, so that only the change itself can be noticed."""
    path.write_bytes(table.to_csv(index=False, lineterminator="\n").encode("utf-8-sig"))


def test_the_csv_file_may_have_the_line_ends_of_windows(folder, saved):
    path = folder / views.CSV_FILE
    write_csv(path, read_csv(path))
    written = path.read_bytes()
    assert views.load(folder).answers_csv == saved.answers_csv == written
    path.write_bytes(written.replace(b"\n", b"\r\n"))
    assert views.load(folder).answers_csv == written


def test_an_extra_value_in_front_of_every_line_stops(folder):
    """pandas would read it as the names of the rows, and not as content."""
    path = folder / views.CSV_FILE
    lines = path.read_bytes().splitlines()
    path.write_bytes(b"\n".join([lines[0], *(b"=1+1," + line for line in lines[1:]), b""]))
    with pytest.raises(ValueError, match="hold different answers"):
        views.load(folder)


@pytest.mark.parametrize("question", [3, 7, 12])
def test_an_answer_without_its_numbers_stops(folder, saved, question):
    answers = json.loads(json.dumps(list(saved.answers.values())))
    answers[question - 1]["results"] = []
    rewrite(folder / views.ANSWERS_FILE, answers=answers)
    with pytest.raises(ValueError, match="without its numbers"):
        views.load(folder)


def test_a_good_folder_loads(folder, saved):
    assert views.load(folder).answers == saved.answers


@pytest.mark.parametrize("name", [*views.REPORTS, views.CSV_FILE])
def test_a_missing_file_stops(folder, name):
    (folder / name).unlink()
    with pytest.raises(FileNotFoundError):
        views.load(folder)


@pytest.mark.parametrize("name", views.REPORTS)
def test_a_file_of_a_failed_run_stops(folder, name):
    rewrite(folder / name, status="failed")
    with pytest.raises(ValueError, match=f"{name} is not from a run that passed"):
        views.load(folder)


@pytest.mark.parametrize("name", views.REPORTS)
def test_files_from_different_orders_stop(folder, name):
    rewrite(folder / name, input_sha256="0" * 64)
    with pytest.raises(ValueError, match="different orders"):
        views.load(folder)


def test_a_missing_answer_stops(folder, saved):
    rewrite(folder / views.ANSWERS_FILE, answers=list(saved.answers.values())[:11])
    with pytest.raises(ValueError, match="does not hold the 12 answers"):
        views.load(folder)


@pytest.mark.parametrize(
    "change",
    [
        lambda table: table.replace("316,981", "316,982"),
        lambda table: table.assign(question=["=1+1", *table["question"][1:]]),
        lambda table: table.assign(note="changed"),
        lambda table: table.assign(night_customers="1"),
        lambda table: table.drop(columns="unit"),
        lambda table: table.iloc[:-1],
    ],
    ids=["answer", "question", "note", "extra column", "missing column", "missing row"],
)
def test_a_csv_file_with_other_content_stops(folder, change):
    """Visitors can download this file, so every column is compared and not only the answers."""
    path = folder / views.CSV_FILE
    write_csv(path, change(read_csv(path)))
    with pytest.raises(ValueError, match="hold different answers"):
        views.load(folder)


@pytest.mark.parametrize(
    ("question", "column"),
    [(6, "after_100pct_refunds_per_order"), (9, "refund_rate_pct"), (7, "margin_per_order")],
)
def test_a_missing_figure_of_the_overview_stops(folder, saved, question, column):
    answers = json.loads(json.dumps(list(saved.answers.values())))
    del answers[question - 1]["results"][0][column]
    rewrite(folder / views.ANSWERS_FILE, answers=answers)
    with pytest.raises(KeyError, match=column):
        views.load(folder)


def test_a_missing_table_or_effect_stops(folder):
    tables = json.loads((folder / views.DASHBOARD_FILE).read_text(encoding="utf-8"))["tables"]
    effects = json.loads((folder / views.EXPERIMENT_FILE).read_text(encoding="utf-8"))["tables"]
    del tables["stores"]
    rewrite(folder / views.DASHBOARD_FILE, tables=tables)
    with pytest.raises(ValueError, match="does not hold every table"):
        views.load(folder)
    shutil.copyfile(OUTPUT_DIR / views.DASHBOARD_FILE, folder / views.DASHBOARD_FILE)
    rewrite(folder / views.EXPERIMENT_FILE, tables={**effects, "effects": effects["effects"][:0]})
    with pytest.raises(KeyError, match="night_orders_per_user"):
        views.load(folder)


def test_the_result_file_cannot_choose_which_file_is_shown_as_a_query(folder, saved):
    answers = [{**entry, "query_file": "requirements.txt"} for entry in saved.answers.values()]
    rewrite(folder / views.ANSWERS_FILE, answers=answers)
    path = folder / views.CSV_FILE
    write_csv(path, read_csv(path).assign(query_file="requirements.txt"))
    assert views.load(folder).queries == saved.queries
