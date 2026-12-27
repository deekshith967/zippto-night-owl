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
from nightowl.dashboard_experiment import IN_THE_WEEK, SO_FAR
from nightowl.saved_words import WordsNoLongerFit
from tests.conftest import sign

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)
DASHBOARD, ANSWERS, EXPERIMENT, DECISION, ECONOMICS = views.REPORTS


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
    content = path.read_bytes().replace(b"\r\n", b"\n")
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


def over_time(tables, measure, period):
    return row_of(tables["over_time"], measure=measure, period=period)


def up(row, amount) -> None:
    """Both groups move together, so the difference and its range still fit."""
    row["free_value"] += amount
    row["control_value"] += amount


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
    "the halves turned round": (
        DECISION,
        lambda t: [
            over_time(t, "night orders per user", period).update(period=other)
            for period, other in (
                ("weeks 9 to 12", "x"),
                ("weeks 13 to 16", "weeks 9 to 12"),
                ("x", "weeks 13 to 16"),
            )
        ],
        "the periods do not fit: orders per user, weeks 9 to 12",
    ),
    "first orders of week 9": (
        DECISION,
        lambda t: up(over_time(t, SO_FAR, "week 9"), 0.001),
        "the periods do not fit: first orders, week 9",
    ),
    "first orders of week 12": (
        DECISION,
        lambda t: up(over_time(t, SO_FAR, "week 12"), 0.001),
        "the periods do not fit: first orders, week 12",
    ),
    "users of all weeks": (
        DECISION,
        lambda t: up(over_time(t, IN_THE_WEEK, "weeks 9 to 16"), 0.001),
        "the periods do not fit: first orders, week 16",
    ),
    "first orders that become fewer": (
        DECISION,
        lambda t: up(over_time(t, SO_FAR, "week 14"), -0.02),
        "the periods do not fit: first orders become fewer",
    ),
    "more in a week than so far": (
        DECISION,
        lambda t: up(over_time(t, IN_THE_WEEK, "week 10"), 0.1),
        "the periods do not fit: more users in week 10 than so far",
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


def in_city(tables, table="night_by_city", city="Mumbai", **where):
    return row_of(tables[table], city=city, **where)


def add(row, **amounts) -> None:
    """Change totals and what they are per order together, so that the row still adds up."""
    for column, amount in amounts.items():
        row[column] += amount
        if f"{column}_per_order" in row:
            row[f"{column}_per_order"] += amount / row["orders"]


def hour(tables):
    return in_city(tables, "night_by_city_hour", hour_band="02")


def one_order_more(row) -> None:
    """The totals stay, and what they are per order follows."""
    row["orders"] += 1
    for name in [name for name in row if name.endswith("_per_order")]:
        total = row.get(name.removesuffix("_per_order"))
        row[name] = row[name] if total is None else total / row["orders"]


def move_store_cost(tables) -> None:
    """₹1,000 of store cost moves from one city to another. The total stays."""
    for city, amount in (("Mumbai", 1_000), ("Gurugram", -1_000)):
        add(in_city(tables, city=city), store_cost=amount, **dict.fromkeys(AFTER_STORES, -amount))


def projection(tables, view="official", scenario="everyone pays ₹25", city="Mumbai"):
    return row_of(tables["city_results"], view=view, scenario=scenario, city=city)


AFTER_STORES = ("margin", "margin_after_22pct_refunds", "margin_after_100pct_refunds")
# Each of these still adds up everywhere else, so that only one comparison can notice it. A
# reviewer took the comparisons out one by one, and before, the tests did not miss these.
ONE_CHECK_ONLY = {
    "night in two tables": (
        ECONOMICS,
        lambda t: add(t["period"][1], rider_cost=5.0, packaging_cost=-5.0),
        "does not agree with: night, rider_cost",
    ),
    "the cities beside all of them": (
        ECONOMICS,
        lambda t: add(in_city(t), rider_cost=5.0, packaging_cost=-5.0),
        "does not agree with: cities, rider_cost",
    ),
    "the day orders": (
        ECONOMICS,
        lambda t: one_order_more(t["period"][0]),
        "does not agree with: question 4, day",
    ),
    "the day order value": (
        ECONOMICS,
        lambda t: add(t["period"][0], gmv=10.0, goods_margin=2.2, delivery_fee=-2.2),
        "does not agree with: question 4, day",
    ),
    "the refunds of the night": (
        ECONOMICS,
        lambda t: add(
            t["night_total"][0],
            refund_amount=1_000.0,
            margin_after_22pct_refunds=-220.0,
            margin_after_100pct_refunds=-1_000.0,
        ),
        "does not agree with: question 6, after_22pct_refunds_per_order",
    ),
    "a margin after some refunds": (
        ECONOMICS,
        lambda t: add(in_city(t), margin_after_22pct_refunds=5.0),
        "add up, Mumbai: margin_after_22pct_refunds",
    ),
    "the rider cost of an hour": (
        ECONOMICS,
        lambda t: add(hour(t), rider_cost=5.0),
        "does not add up, Mumbai 02: direct contribution",
    ),
    "the orders of an hour": (
        ECONOMICS,
        lambda t: one_order_more(hour(t)),
        "does not agree with Explore: Mumbai 02",
    ),
    "the store cost of an hour": (
        ECONOMICS,
        lambda t: add(hour(t), store_cost=5.0, **dict.fromkeys(AFTER_STORES, -5.0)),
        "does not agree with Explore: Mumbai 02",
    ),
    "the contribution of an hour": (
        ECONOMICS,
        lambda t: add(hour(t), delivery_fee=5.0, direct_contribution=5.0, store_cost=5.0),
        "does not agree with Explore: Mumbai 02",
    ),
    "no number of idle orders": (
        ECONOMICS,
        lambda t: in_city(t, "night_by_city_hour", hour_band="idle").update(orders=None),
        "does not agree with Explore: Mumbai idle",
    ),
    "an hour twice": (
        ECONOMICS,
        lambda t: t["night_by_city_hour"].append(hour(t)),
        "other cities or hours",
    ),
    "the nights of the stores": (
        ECONOMICS,
        lambda t: in_city(t, "break_even").update(store_nights=280),
        "break-even does not fit: Mumbai, nights$",
    ),
    "the orders to break even": (
        ECONOMICS,
        lambda t: in_city(t, "break_even").update(orders=8_974, orders_per_store_night=8_974 / 224),
        "break-even does not fit: Mumbai, orders$",
    ),
    "the orders of a store and night": (
        ECONOMICS,
        lambda t: in_city(t, "break_even").update(orders_per_store_night=41.0),
        "break-even does not fit: Mumbai, orders a night",
    ),
    "today after refunds": (
        DECISION,
        lambda t: [
            add(projection(t, view, "today's mix"), contribution=amount, result=amount)
            for view, amount in (("after 22% of refunds", 1.98), ("after all refunds", 9.0))
        ],
        "do not agree with: after 22% of refunds, today's mix, Mumbai",
    ),
    "a projection twice": (
        DECISION,
        lambda t: t["city_results"].append(t["city_results"][0]),
        "other cities, fees or views",
    ),
    "a projection below its range": (
        EXPERIMENT,
        lambda t: t["projection"][0].update(low=-850_000.0),
        "the projection for free_delivery is outside its range",
    ),
    "the total of the money": (
        EXPERIMENT,
        lambda t: t["economics"][0].update(total_effect=-12.0),
        "the money does not add up: the total",
    ),
    "the lift beside the money": (
        EXPERIMENT,
        lambda t: t["economics"][0].update(observed_lift_pct=15.0),
        "the money does not add up: the lift",
    ),
    "what an order at ₹25 earned": (
        EXPERIMENT,
        lambda t: t["economics"][0].update(control_contribution_per_order=62.0),
        "the money does not add up: an order, control",
    ),
}
ECONOMICS_DAMAGES = {
    **ONE_CHECK_ONLY,
    "another period": (
        ECONOMICS,
        lambda t: t["period"][0].update(period="evening"),
        "other periods",
    ),
    "a city missing": (ECONOMICS, lambda t: t["night_by_city"].pop(), "other cities"),
    "a city twice": (
        ECONOMICS,
        lambda t: t["night_by_city"].append(t["night_by_city"][0]),
        "two rows for the same city",
    ),
    "the goods margin": (
        ECONOMICS,
        lambda t: add(t["period"][0], goods_margin=5.0),
        "does not add up, day: goods margin",
    ),
    "the rider cost": (
        ECONOMICS,
        lambda t: add(t["night_total"][0], rider_cost=5.0),
        "does not add up, all nights: direct contribution",
    ),
    "a value per order": (
        ECONOMICS,
        lambda t: in_city(t).update(rider_cost_per_order=57.0),
        "does not add up, Mumbai: rider_cost",
    ),
    "a margin": (ECONOMICS, lambda t: add(in_city(t), margin=5.0), "add up, Mumbai: margin"),
    "a margin after refunds": (
        ECONOMICS,
        lambda t: add(in_city(t), margin_after_100pct_refunds=5.0),
        "add up, Mumbai: margin_after_100pct_refunds",
    ),
    "the day": (
        ECONOMICS,
        lambda t: add(t["period"][0], delivery_fee=5.0, direct_contribution=5.0),
        "does not agree with: question 6, day",
    ),
    "store cost of another city": (
        ECONOMICS,
        move_store_cost,
        "does not agree with: question 7, Gurugram",
    ),
    "an hour missing": (
        ECONOMICS,
        lambda t: t["night_by_city_hour"].pop(),
        "other cities or hours",
    ),
    "a store without orders": (
        ECONOMICS,
        lambda t: in_city(t, "night_by_city_hour", hour_band="idle").update(store_cost=2_300.0),
        "does not agree with Explore: Mumbai idle",
    ),
    "an hour": (
        ECONOMICS,
        lambda t: add(
            in_city(t, "night_by_city_hour", hour_band="02"),
            delivery_fee=5.0,
            direct_contribution=5.0,
            margin=5.0,
            margin_after_22pct_refunds=5.0,
            margin_after_100pct_refunds=5.0,
        ),
        "does not agree with Explore: Mumbai 02",
    ),
    "break-even without a city": (
        ECONOMICS,
        lambda t: t["break_even"].pop(),
        "other cities to break even",
    ),
    "the orders needed": (
        ECONOMICS,
        lambda t: in_city(t, "break_even").update(break_even_orders=40.0),
        "break-even does not fit: Mumbai, needed",
    ),
    "the nights that paid": (
        ECONOMICS,
        lambda t: in_city(t, "break_even").update(store_nights_covering_cost=43),
        "break-even does not fit: covered nights",
    ),
    "a projection missing": (
        DECISION,
        lambda t: t["city_results"].pop(),
        "other cities, fees or views",
    ),
    "a projection": (
        DECISION,
        lambda t: projection(t).update(result=6_086.0),
        "do not agree with: official, everyone pays ₹25, Mumbai",
    ),
    "the store cost of a projection": (
        DECISION,
        lambda t: add(projection(t, "after all refunds"), night_store_cost=9.0, contribution=9.0),
        "do not agree with: after all refunds, everyone pays ₹25, Mumbai",
    ),
    "today": (
        DECISION,
        lambda t: add(projection(t, scenario="today's mix"), contribution=9.0, result=9.0),
        "do not agree with: official, today's mix, Mumbai",
    ),
    "a projection beside the total": (
        DECISION,
        lambda t: t["network"][0].update(sum_of_cities=-368_000.0),
        "do not agree with: cities added up, everyone pays ₹25",
    ),
    "the four cities together": (
        DECISION,
        lambda t: t["network"][0].update(network_projection=-368_000.0),
        "do not agree with: network, everyone pays ₹25",
    ),
    "the mix of the cities": (
        DECISION,
        lambda t: t["network"][0].update(city_mix_term=0.0),
        "do not agree with: mix of cities, everyone pays ₹25",
    ),
    "the orders of a fee": (
        DECISION,
        lambda t: t["fees"][0].update(night_orders=1),
        "do not agree with: fees, free_delivery",
    ),
    "a projection beside its range": (
        EXPERIMENT,
        lambda t: t["projection"][0].update(high=-900_000.0),
        "the projection for free_delivery is outside its range",
    ),
    "a part of the money": (
        EXPERIMENT,
        lambda t: t["economics"][0].update(from_extra_orders=6.5),
        "the money does not add up: the parts",
    ),
    "the parts of the money moved": (
        EXPERIMENT,
        lambda t: add(t["economics"][0], from_extra_orders=12.0, from_each_order=-12.0),
        "the money does not add up: the extra orders",
    ),
    "the orders that free delivery would need": (
        EXPERIMENT,
        lambda t: t["economics"][0].update(break_even_lift_pct=16.0),
        "the money does not add up: the orders needed",
    ),
    "a view of refunds": (
        DECISION,
        lambda t: add(
            projection(t, "after 22% of refunds", city="Bengaluru"),
            contribution=-200_000.0,
            result=-200_000.0,
        ),
        "do not agree with: 22% of refunds, everyone pays ₹25, Bengaluru",
    ),
    "the last week of Bengaluru": (
        ECONOMICS,
        lambda t: in_city(t, "night_by_city_week", "Bengaluru", week=16).update(
            margin_per_order=1.0
        ),
        "does not agree with Explore: week 16",
    ),
    "a weekly lift": (
        EXPERIMENT,
        lambda t: t["weekly"][0].update(lift_pct=45.0),
        "the weeks do not give: the lift of week 9",
    ),
    "a weekly lift beside its range": (
        EXPERIMENT,
        lambda t: t["weekly"][0].update(lift_low=40.0),
        "the lift of week 9 is outside its range",
    ),
    "half of the weeks": (
        EXPERIMENT,
        lambda t: t["novelty"][0].update(free_late_per_user=0.5),
        "the weeks do not give: free_late_per_user",
    ),
    "the drop between the halves": (
        EXPERIMENT,
        lambda t: t["novelty"][0].update(difference=0.05),
        "the weeks do not give: the drop",
    ),
    "the drop beside its range": (
        EXPERIMENT,
        lambda t: t["novelty"][0].update(high=0.04),
        "the drop is outside its range",
    ),
    "what an order earned": (
        EXPERIMENT,
        lambda t: t["economics"][0].update(free_contribution_per_order=37.5),
        "the money does not add up: an order, free",
    ),
}


@pytest.mark.parametrize("damage", ECONOMICS_DAMAGES)
def test_costs_and_projections_that_do_not_fit_are_refused(folder, damage):
    name, change, problem = ECONOMICS_DAMAGES[damage]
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
    for margin, close in ((-4.9, True), (-5.1, False), (-0.1, True), (0.1, False)):
        rows = [
            {**row, "margin_per_order": margin} if row["city"] == "Bengaluru" else row
            for row in saved.answers[7]["results"]
        ]
        answers = {**saved.answers, 7: {**saved.answers[7], "results": rows}}
        if close:
            saved_checks.check_words(saved.tables, answers, saved.experiment)
            continue
        with pytest.raises(WordsNoLongerFit, match="does not fit: Bengaluru is close"):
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
        # The p-value belongs to the statistic, so only the sentence is wrong.
        row_of(tables["balance"], variable="joint test, HC2 robust").update(
            statistic=1.4264, p_value=0.2
        )

    edit(folder, EXPERIMENT, balanced)
    assert_refused(folder, "the text about the experiment does not fit: not quite alike")


@pytest.mark.parametrize(
    ("module", "function"),
    [
        ("dashboard_margins", "check_words"),
        ("dashboard_margins", "every_text"),
        ("dashboard_decision", "check_words"),
        ("dashboard_decision", "advice"),
        ("dashboard_quality", "check_words"),
        ("dashboard_quality", "every_text"),
        ("saved_ranges", "check_ranges"),
        ("saved_details", "check_details"),
        ("saved_details", "check_once"),
    ],
)
def test_the_app_checks_and_builds_the_text_of_every_page_first(monkeypatch, module, function):
    def refuse(*_):
        raise ValueError(f"asked {module}")

    monkeypatch.setattr(getattr(views, module), function, refuse)
    with pytest.raises(ValueError, match=f"asked {module}"):
        views.load(OUTPUT_DIR)


def test_the_ranges_of_every_table_are_checked(monkeypatch):
    """The app must hand over all tables of both files, and not empty or shortened ones."""
    asked = []
    monkeypatch.setattr(views.saved_ranges, "check_ranges", lambda *tables: asked.append(tables))
    views.load(OUTPUT_DIR)
    files = [json.loads((OUTPUT_DIR / name).read_text("utf-8")) for name in (EXPERIMENT, DECISION)]
    assert asked == [tuple(file["tables"] for file in files)]
