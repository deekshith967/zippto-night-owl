"""The pages as Streamlit runs them, on the saved results: what a visitor reads and can do.

There is no browser here. How the pages look was checked by hand and with screenshots.
"""

import ast
import itertools
import json
import random
import shutil
import tomllib

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from app_pages import saved as saved_module
from nightowl import dashboard, manifest, review
from nightowl import dashboard_charts as charts
from nightowl import dashboard_experiment as fee
from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR, PROJECT_ROOT, SQL_DIR
from nightowl.dashboard import (
    ALL_HOURS,
    CITIES,
    DAY,
    EVERYONE,
    GROUPS,
    HOURS,
    METRICS,
    NIGHT,
    SHOWN,
    Choice,
    explore,
)
from nightowl.economics_checks import check_no_ids
from tests.conftest import sign

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / views.DASHBOARD_FILE).exists(), reason="outputs/dashboard.json is missing"
)
OVERVIEW, EXPLORE, ANSWERS = (f"app_pages/{name}.py" for name in ("overview", "explore", "answers"))
FILTERS = {
    "city": list(views.CITY_NAMES),
    "hours": list(HOURS),
    "group": list(GROUPS),
    "weeks": [(9, 16), (1, 16), (1, 8), (1, 1), (9, 9), (9, 12), (13, 16), (10, 14), (16, 16)],
    "metric": list(METRICS),
    "by": list(views.COMPARISONS),
}


FOOTER = (
    "Zippto Night Owl. Competition dataset v1.1, 3 August to 22 November 2026, times in IST. "
    "Grouped results only: no page shows a single order or customer."
)


def start(page: str = OVERVIEW) -> AppTest:
    app = AppTest.from_file(str(PROJECT_ROOT / "streamlit_app.py"), default_timeout=60).run()
    return app if page == OVERVIEW else app.switch_page(page).run()


def choose(app: AppTest, **values) -> AppTest:
    """Set filters one after another, as a visitor does. Each one runs the page again."""
    for key, value in values.items():
        if key == "weeks":
            app.select_slider(key="weeks").set_value(value).run()
        elif key == "by":
            app.segmented_control(key="by").set_value(value).run()
        else:
            app.selectbox(key=key).set_value(value).run()
        assert not app.exception
    return app


def text(app: AppTest) -> str:
    """Everything that is written on the page, with tables and chart data."""
    parts = [
        str(element.value)
        for kind in ("title", "header", "subheader", "markdown", "caption", "info", "error", "code")
        for element in getattr(app, kind)
    ]
    parts += [f"{metric.label} {metric.value}" for metric in app.metric]
    parts += [table.value.to_csv() for table in app.table]
    parts += [str(chart.proto) for chart in app.get("plotly_chart")]
    return "\n".join(parts)


def everything(app: AppTest) -> str:
    """The page from top to bottom, with tiles, tables, filters and their help."""
    found = []
    for node in app.main:
        if node.type == "metric":
            found.append(f"[{node.label}] {node.value}")
        elif node.type == "table":
            found.append(node.value.to_csv(index=False, sep="|", lineterminator="\n").strip())
        elif node.type in ("title", "header", "subheader", "markdown", "caption"):
            found.append(node.value)
        elif node.type in ("selectbox", "select_slider"):
            found.append(f"<{node.label}> {node.value} {node.help}".strip())
        elif node.type == "expander":
            found.append(f"({node.label})")
    return "\n\n".join(found) + "\n"


def figures(app: AppTest) -> list[dict]:
    """What each chart draws: its first series, as the browser receives it."""
    return [json.loads(chart.proto.spec)["data"][0] for chart in app.get("plotly_chart")]


def captions(app: AppTest) -> list[str]:
    return [caption.value for caption in app.caption]


def tiles(app: AppTest) -> list[tuple[str, str]]:
    return [(metric.label, metric.value) for metric in app.metric]


@pytest.fixture(scope="module")
def results():
    return views.load(OUTPUT_DIR)


# --- Every page --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("page", "title"),
    [
        (OVERVIEW, "Does night delivery pay for itself?"),
        (EXPLORE, "Explore the orders"),
        (ANSWERS, "The 12 official answers"),
    ],
)
def test_page_opens_without_an_error_or_an_id(page, title):
    app = start(page)
    assert not app.exception and not app.error
    assert [element.value for element in app.title] == [title]
    written = text(app)
    assert check_no_ids({page: written})[0].passed
    assert "nan" not in written.lower().replace("finance", "")
    assert app.caption[-1].value == FOOTER


# --- Overview ----------------------------------------------------------------------------------


def test_overview_starts_with_the_result_and_has_no_filters(results):
    app = start()
    assert "No. It lost ₹6,31,513 in its first eight weeks" in app.subheader[0].value
    assert tiles(app) == [
        ("Night orders", "29,343"),
        ("Night share of all orders since launch", "16.89%"),
        ("Contribution per order, before store costs", "₹48.71"),
        ("Contribution per order, after night store cost", "-₹21.52"),
    ]
    assert not app.selectbox and not app.select_slider


def test_overview_keeps_the_approved_words():
    written = text(start())
    for sentence in (
        review.BENGALURU,
        *review.LIMITS,
        "It is unknown, not zero",
        "not proven to be worse than Gurugram",
        "**This compares two fees.** It does not show what would have happened without night",
        "The extra orders faded: +36.6% in week 9, about 0% in week 16",
        "**Week 16 does not prove that the effect is gone.**",
        "p = 0.001",
        "**This is a warning and not a proof that the split went wrong.**",
        "Eight weeks are too short to call it a habit",
        "**Refunds are not deducted,** as in the official answer. If Zippto bore all of them, a "
        "night order would lose ₹34.44.",
    ):
        assert sentence in written
    assert captions(start())[0].startswith("Weeks 9 to 16, 28 September to 22 November 2026.")


@pytest.mark.parametrize(("page", "file"), [(OVERVIEW, "overview.txt"), (EXPLORE, "explore.txt")])
def test_page_opens_word_for_word_with_the_expected_text(page, file):
    """Every sentence, tile and table. Whoever changes one must read the expected file again."""
    expected = PROJECT_ROOT / "tests" / "expected" / file
    assert everything(start(page)) == expected.read_text(encoding="utf-8")


def test_a_chosen_group_is_never_shown_without_the_warning():
    """Somebody who only sees one group must not take its totals for the effect of the fee."""
    app = start(EXPLORE)
    assert fee.NOT_THE_EFFECT not in captions(app)
    assert not about_the_experiment(app).expanded
    for values in ({"by": views.BY_GROUP}, {"group": "free_delivery"}, {"by": views.BY_CITY}):
        choose(app, **values)
        assert captions(app).count(fee.NOT_THE_EFFECT) == 1
    assert about_the_experiment(app).expanded
    choose(app, group=EVERYONE)
    assert fee.NOT_THE_EFFECT not in captions(app)


def about_the_experiment(app: AppTest):
    return next(e.proto for e in app.expander if e.label == "About the experiment")


def test_overview_charts_draw_the_approved_numbers(results):
    app = start()
    steps, cities, weeks, lifts = figures(app)
    assert steps["x"] == [
        "Direct contribution<br>(before store costs)",
        "Night store cost",
        "What is left<br>(after store cost)",
    ]
    assert steps["text"] == ["₹48.71", "-₹70.23", "-₹21.52"]
    assert steps["y"] == pytest.approx([48.7096, -70.2314, -21.5218], abs=1e-4)
    margins = [("Bengaluru", -1.77), ("Mumbai", -9.41), ("Gurugram", -50.65), ("Hyderabad", -52.14)]
    assert list(zip(cities["y"], [round(x, 2) for x in cities["x"]], strict=True)) == margins
    assert cities["text"] == ["-₹1.77", "-₹9.41", "-₹50.65", "-₹52.14"]
    lowest = " and ".join(name for name, _ in margins[2:])
    assert f"{lowest} lose the most per order" in [header.value for header in app.header]
    assert weeks["x"] == list(range(9, 17))
    expected = [
        explore(results.tables, Choice(first_week=week, last_week=week)).margin_per_order
        for week in range(9, 17)
    ]
    assert weeks["y"] == pytest.approx(expected)
    assert (weeks["text"][0], weeks["text"][-1]) == ("-₹18.96", "-₹22.73")
    # Free delivery against the ₹25 fee, from the approved experiment.
    assert lifts["x"] == list(range(9, 17))
    assert lifts["y"] == pytest.approx(
        [36.57, 27.19, 12.05, 14.42, 10.19, 12.51, 7.47, -0.03], abs=0.006
    )
    assert (lifts["text"][0], lifts["text"][-1]) == ("+36.6%", "0.0%")
    assert lifts["error_y"]["array"][-1] == pytest.approx(7.85, abs=0.006)
    assert lifts["error_y"]["arrayminus"][0] == pytest.approx(9.64, abs=0.006)


def test_overview_charts_are_read_aloud_with_the_same_numbers():
    steps, cities, weeks, lifts = (chart.proto.alt for chart in start().get("plotly_chart"))
    assert lifts.replace("\u2060", "") == (
        "Night orders per user, free delivery against the ₹25 fee, with 95% ranges: "
        "week 9 +36.6% (+26.9% to +46.8%), week 10 +27.2% (+18.1% to +37.0%), "
        "week 11 +12.0% (+4.2% to +20.6%), week 12 +14.4% (+6.2% to +22.9%), "
        "week 13 +10.2% (+2.5% to +18.4%), week 14 +12.5% (+4.3% to +20.7%), "
        "week 15 +7.5% (-0.4% to +16.1%), week 16 0.0% (-7.5% to +7.8%)"
    )
    assert steps == "Per night order: ₹48.71 earned, ₹70.23 store cost, -₹21.52 left"
    assert cities == (
        "After night store cost, per order: Bengaluru -₹1.77, Mumbai -₹9.41, "
        "Gurugram -₹50.65, Hyderabad -₹52.14"
    )
    assert weeks.startswith("Contribution per order after night store cost: week 9 -₹18.96, ")
    assert weeks.endswith(", week 16 -₹22.73")


# --- Official answers ----------------------------------------------------------------------------


def test_all_answers_are_shown_word_for_word(results):
    app = start(ANSWERS)
    assert [heading.value for heading in app.subheader] == [f"Question {n}" for n in range(1, 13)]
    large = [m.value.removeprefix("#### ") for m in app.markdown if m.value.startswith("#### ")]
    assert large == [entry["answer"] for entry in results.answers.values()]


def test_each_answer_stands_with_its_own_question_definition_numbers_and_query(results):
    """Read from the top to the bottom, card by card: nothing belongs to another question."""
    cards: dict[int, list] = {}
    for node in start(ANSWERS).main:
        if node.type == "subheader":
            cards[len(cards) + 1] = []
        elif cards and node.type in ("markdown", "caption", "table", "code"):
            cards[len(cards)].append(node.value)
    for number, entry in results.answers.items():
        expected = [
            entry["question"],
            f"#### {entry['answer']}",
            f"Unit: {entry['unit']}",
            f"**How it is counted.** {entry['definition']}",
        ]
        if entry["note"]:
            expected.append(f"**Good to know.** {entry['note']}")
        if entry["alternative_interpretation"]:
            expected.append(f"**If read differently.** {entry['alternative_interpretation']}")
        found = cards[number]
        assert found[: len(expected)] == expected
        assert found[len(expected)].equals(views.supporting_numbers(entry))
        texts = [value for value in found[len(expected) :] if isinstance(value, str)]
        assert results.queries[number].strip() in [value.strip() for value in texts]


def test_the_download_is_the_approved_file(monkeypatch):
    given = []
    monkeypatch.setattr(st, "download_button", lambda *args, **kwargs: given.append(args))
    start(ANSWERS)
    [(_, content, name, kind)] = given
    assert content == (OUTPUT_DIR / views.CSV_FILE).read_bytes()
    assert (name, kind) == ("zippto_night_owl_answers.csv", "text/csv")


def test_customers_behind_the_repeat_rate_are_not_sent_to_the_browser(results):
    counts = results.answers[8]["results"][0]
    written = text(start(ANSWERS)) + text(start()) + text(start(EXPLORE))
    for name in ("night_customers", "repeat_customers"):
        assert f"{counts[name]:,}" not in written and str(counts[name]) not in written


def test_filters_never_change_the_answers_or_the_overview():
    app = start(ANSWERS)
    answers = text(app)
    overview = text(app.switch_page(OVERVIEW).run())
    choose(
        app.switch_page(EXPLORE).run(),
        city="Mumbai",
        hours=DAY,
        group="control",
        weeks=(1, 3),
        metric="repeat_rate_pct",
    )
    assert text(app.switch_page(ANSWERS).run()) == answers
    assert text(app.switch_page(OVERVIEW).run()) == overview


def test_fixed_pages_have_no_way_to_use_the_filters():
    """Seen in the code: neither page reads the filters. Overview uses the default choice only."""
    for page in (OVERVIEW, ANSWERS):
        tree = ast.parse((PROJECT_ROOT / page).read_text(encoding="utf-8"))
        names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        attributes = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        assert "explore" not in names
        imported = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        inputs = {"session_state", "query_params", "selectbox", "select_slider"}
        assert not (attributes | names | imported) & inputs
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "Choice":
                assert page == OVERVIEW and not call.args and not call.keywords


# --- Explore -------------------------------------------------------------------------------------


def test_explore_starts_with_the_official_night_setting():
    app = start(EXPLORE)
    assert app.subheader[0].value == views.describe(Choice())
    assert ("Contribution per order after night store cost", "-₹21.52") in tiles(app)
    assert ("Repeat rate", "85.7%") in tiles(app)


def pairs_of_filters() -> list[dict]:
    """Few combinations in which every two values of any two filters meet at least once."""
    keys = list(FILTERS)
    missing = {
        ((a, x), (b, y))
        for a, b in itertools.combinations(keys, 2)
        for x in map(str, FILTERS[a])
        for y in map(str, FILTERS[b])
    }

    def covered(chosen: dict) -> set:
        named = [(key, str(chosen[key])) for key in keys]
        return set(itertools.combinations(named, 2)) & missing

    rng, found = random.Random(9), []
    while missing:
        tries = [{key: rng.choice(FILTERS[key]) for key in keys} for _ in range(60)]
        best = max(tries, key=lambda chosen: len(covered(chosen)))
        new = covered(best)
        if new:
            missing -= new
            found.append(best)
    return found


COMBINATIONS = pairs_of_filters()


@pytest.mark.parametrize("part", ["1st", "2nd", "3rd", "4th"])
def test_every_pair_of_filter_values_in_combination(results, part):
    """One visitor changes the filters again and again, and each time the page is right."""
    app = start(EXPLORE)
    for chosen in COMBINATIONS[int(part[0]) - 1 :: 4]:
        choice = Choice(chosen["city"], chosen["hours"], *chosen["weeks"], chosen["group"])
        # The filters at the top always exist. The other two only when there is a result.
        choose(app, **{key: chosen[key] for key in ("city", "hours", "group", "weeks")})
        result = explore(results.tables, choice)
        assert app.subheader[0].value == views.describe(choice)
        if result.status != SHOWN:
            assert [info.value for info in app.info] == [result.status]
            assert not app.metric and not app.get("plotly_chart")
            continue
        choose(app, metric=chosen["metric"], by=chosen["by"])
        assert tiles(app) == [(tile.label, tile.value) for tile in views.tiles(result)]
        written = text(app)
        for tile in views.tiles(result):
            assert tile.working in written and tile.note in written
        assert check_no_ids({str(chosen): written})[0].passed


def test_no_combination_is_left_out():
    met = {
        pair
        for chosen in COMBINATIONS
        for pair in itertools.combinations([(k, str(chosen[k])) for k in FILTERS], 2)
    }
    sizes = [len(values) for values in FILTERS.values()]
    assert len(met) == sum(a * b for a, b in itertools.combinations(sizes, 2))


def test_filters_are_kept_when_another_page_is_opened_and_can_be_reset():
    app = choose(start(EXPLORE), city="Hyderabad", hours=DAY, group="control", weeks=(10, 14))
    line = "Hyderabad · Day, 04:00 to 23:59 · weeks 10 to 14 · ₹25 fee"
    assert app.subheader[0].value == line
    app.switch_page(ANSWERS).run()
    app.switch_page(EXPLORE).run()
    assert app.subheader[0].value == line
    app.button[0].click().run()
    assert not app.exception and not app.warning
    assert app.subheader[0].value == views.describe(Choice())


@pytest.mark.parametrize(
    ("filters", "reason"),
    [
        ({"weeks": (1, 8)}, dashboard.NOT_LAUNCHED),
        ({"hours": "02", "group": "control", "weeks": (9, 10)}, dashboard.TOO_FEW),
    ],
)
def test_a_choice_without_a_result_gives_the_reason_and_no_numbers(filters, reason):
    app = choose(start(EXPLORE), **filters)
    assert [info.value for info in app.info] == [reason]
    assert not app.metric and not app.get("plotly_chart")
    assert "Grouped results only" in app.caption[-1].value  # the rest of the page is there


def test_one_night_hour_says_that_closing_it_would_not_save_the_cost():
    app = choose(start(EXPLORE), hours="03")
    assert dashboard.SHARED_STORE_COST in [caption.value for caption in app.caption]
    assert "Closing one hour would not save its share" in dashboard.SHARED_STORE_COST


def test_a_table_by_hour_says_so_too_when_another_metric_is_chosen():
    app = choose(start(EXPLORE), metric="gmv", by=views.BY_HOURS)
    assert dashboard.SHARED_STORE_COST in [caption.value for caption in app.caption]


def test_hidden_single_weeks_give_their_own_reason():
    app = choose(start(EXPLORE), hours="02", group="control", metric="repeat_rate_pct")
    written = [caption.value for caption in app.caption]
    assert f"Hidden: {dashboard.NO_SINGLE_WEEKS}" in written
    assert not any("Choose weeks" in line or "cannot be averaged" in line for line in written)


def test_the_reason_stands_under_both_charts():
    app = choose(start(EXPLORE), hours=DAY, metric="margin_per_order")
    assert captions(app).count(f"Unknown: {dashboard.DAY_BEFORE_STORE_COST}") == 2


def test_the_comparison_names_only_the_filters_that_apply():
    app = choose(start(EXPLORE), city="Mumbai", metric="gmv")
    assert (
        "GMV. The other filters stay as they are: Night, 00:00 to 03:59 · weeks 9 to 16 · Everyone."
    ) in captions(app)


def test_explore_charts_draw_the_chosen_metric(results):
    app = choose(start(EXPLORE), hours=DAY, weeks=(7, 10), metric="on_time_pct")
    by_week, by_city = figures(app)
    weeks = [Choice(hours=DAY, first_week=week, last_week=week) for week in range(7, 11)]
    assert by_week["x"] == [7, 8, 9, 10]
    assert by_week["y"] == pytest.approx([explore(results.tables, c).on_time_pct for c in weeks])
    cities = [Choice(city, DAY, 7, 10) for city in CITIES]
    assert by_city["y"] == list(CITIES)
    assert by_city["x"] == pytest.approx([explore(results.tables, c).on_time_pct for c in cities])
    assert by_week["line"]["color"] == charts.DAY
    assert set(by_city["marker"]["color"]) == {charts.DAY}
    spoken = [chart.proto.alt for chart in app.get("plotly_chart")]
    assert spoken[1] == "On-time %: " + ", ".join(
        f"{city} {text}" for city, text in zip(CITIES, by_city["text"], strict=True)
    )
    assert spoken[0].startswith(f"On-time %: week 7 {by_week['text'][0]}, week 8 ")
    layout = json.loads(app.get("plotly_chart")[0].proto.spec)["layout"]
    assert layout["yaxis"]["title"]["text"] == "%"


def test_weeks_without_a_value_are_gaps_and_not_zero():
    app = choose(start(EXPLORE), weeks=(7, 10), metric="gmv")
    assert figures(app)[0]["y"][:2] == [None, None]
    assert all(value > 0 for value in figures(app)[0]["y"][2:])


def test_charts_can_be_read_aloud():
    for page in (OVERVIEW, EXPLORE):
        for chart in start(page).get("plotly_chart"):
            assert "₹" in chart.proto.alt


def test_unknown_day_cost_has_a_word_a_reason_and_no_chart():
    app = choose(start(EXPLORE), hours=DAY, metric="margin_per_order")
    assert ("Contribution per order after night store cost", "Unknown") in tiles(app)
    assert f"Unknown: {dashboard.DAY_BEFORE_STORE_COST}" in [c.value for c in app.caption]
    assert not app.get("plotly_chart")  # nothing is known, so nothing is drawn


def test_a_hidden_rate_does_not_reach_the_browser(results):
    """Where a rate is hidden, the page holds the word and the reason, and no number."""
    rates = results.tables["repeat_rates"]
    hidden = rates[rates["repeat_rate_pct"].isna() & rates["city"].isin(CITIES)]
    app = start(EXPLORE)
    for row in hidden.iloc[:: len(hidden) // 4].itertuples():
        choose(app, city=row.city, hours=row.hours, group=row.experiment_group)
        choose(app, weeks=(row.first_week, row.last_week))
        choose(app, metric="repeat_rate_pct", by=views.BY_CITY)
        assert ("Repeat rate", "Hidden") in tiles(app)
        assert f"Hidden: {dashboard.REPEAT_HIDDEN}" in [caption.value for caption in app.caption]
        table = next(t.value for t in app.table if "City" in t.value).set_index("City")
        assert table.loc[row.city, "Repeat rate"] == "Hidden"
        for bars in figures(app):
            if row.city in bars["y"]:  # there are no bars if every rate is hidden
                place = bars["y"].index(row.city)
                assert (bars["x"][place], bars["text"][place]) == (0, "Hidden")


def test_one_hidden_city_does_not_take_the_chart_away(results):
    rates = results.tables["repeat_rates"]
    rates = rates[rates["city"].isin(CITIES)]
    keys = ["hours", "experiment_group", "first_week", "last_week"]
    hidden = rates["repeat_rate_pct"].isna().groupby([rates[key] for key in keys]).sum()
    hours, group, first, last = hidden[hidden.between(1, 3)].index[0]
    app = choose(start(EXPLORE), hours=hours, group=group, weeks=(first, last))
    bars = figures(choose(app, metric="repeat_rate_pct"))[-1]
    assert bars["y"] == list(CITIES)
    assert 1 <= bars["text"].count("Hidden") <= 3
    assert [x == 0 for x in bars["x"]] == [text == "Hidden" for text in bars["text"]]


def test_whole_percent_rates_have_no_decimals_on_the_page():
    app = choose(start(EXPLORE), city="Hyderabad", hours="02", weeks=(10, 16))
    assert ("Repeat rate", "20%") in tiles(app)


def test_hours_of_the_whole_day_explain_their_two_colours():
    app = choose(start(EXPLORE), hours=ALL_HOURS, by=views.BY_HOURS)
    legend = "Blue bars are night hours. Orange bars are day hours."
    assert legend in captions(app)
    colours = dict(zip(figures(app)[1]["y"], figures(app)[1]["marker"]["color"], strict=True))
    for band, name in views.HOUR_NAMES.items():
        if band in (*dashboard.NIGHT_HOURS, *dashboard.DAY_HOURS):
            night = band in dashboard.NIGHT_HOURS
            assert colours[name] == (charts.NIGHT if night else charts.DAY)
    choose(app, hours=NIGHT)
    assert legend not in [caption.value for caption in app.caption]


def test_one_store_can_be_followed_by_week(results):
    app = choose(start(EXPLORE), city="Mumbai", by=views.BY_STORE)
    picker = next(box for box in app.selectbox if box.label == "One store by week")
    assert picker.options == ["Mumbai SMUM00", "Mumbai SMUM01", "Mumbai SMUM02", "Mumbai SMUM03"]
    before = len(app.table)
    picker.set_value("Mumbai SMUM01").run()
    assert not app.exception
    assert len(app.table) == before + 1
    weeks = views.by_week(results.tables, Choice("Mumbai"), "SMUM01")
    expected = views.as_table(weeks, "Week")
    assert any(table.value.equals(expected) for table in app.table)


def test_stores_are_never_shown_for_a_single_hour():
    app = choose(start(EXPLORE), by=views.BY_STORE)
    choose(app, hours="01")
    assert [info.value for info in app.info] == [dashboard.NO_STORE_HOURS]
    assert not [box for box in app.selectbox if box.label == "One store by week"]


def test_a_repeat_rate_by_week_comes_with_a_warning():
    app = choose(start(EXPLORE), metric="repeat_rate_pct")
    assert any("They cannot be averaged" in caption.value for caption in app.caption)


# --- Results that cannot be read -----------------------------------------------------------------


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A copy of the results that a test may damage, in the place where the pages look."""
    for name in views.FILES:
        shutil.copyfile(OUTPUT_DIR / name, tmp_path / name)
    monkeypatch.setattr(saved_module, "OUTPUT_DIR", tmp_path)
    st.cache_resource.clear()
    yield tmp_path
    st.cache_resource.clear()


DAMAGE = {
    "missing": lambda path: path.unlink(),
    "cut off": lambda path: path.write_text(path.read_text(encoding="utf-8")[:500], "utf-8"),
    "a list": lambda path: path.write_text("[]", "utf-8"),
    "empty object": lambda path: path.write_text("{}", "utf-8"),
    "tables of the wrong kind": lambda path: path.write_text(
        json.dumps({**json.loads(path.read_text(encoding="utf-8")), "tables": {"stores": 3}}),
        "utf-8",
    ),
}


@pytest.mark.parametrize("page", [OVERVIEW, EXPLORE, ANSWERS])
@pytest.mark.parametrize("damage", DAMAGE)
def test_damaged_results_give_a_message_without_details(folder, caplog, page, damage):
    DAMAGE[damage](folder / views.DASHBOARD_FILE)
    app = start(page)
    assert not app.exception
    assert len(app.error) == 1
    # The page holds this message and nothing else, so no path and no reason can reach it.
    assert [node.value for node in app.main if hasattr(node, "value")] == [
        "The saved results are missing or do not fit together. Run `python -m nightowl.pipeline` "
        "with `clean`, `economics`, `answers`, `experiment`, `decision` and `dashboard`, in this "
        "order."
    ]
    assert "the saved results cannot be read" in caplog.text  # the reason is on the console


def test_new_results_are_read_without_a_restart(folder):
    app = start(ANSWERS)
    path = folder / views.ANSWERS_FILE
    report = json.loads(path.read_text(encoding="utf-8"))
    report["answers"][0]["question"] = "changed"
    path.write_text(json.dumps(report), encoding="utf-8")
    table = pd.read_csv(folder / views.CSV_FILE, dtype=str, encoding="utf-8-sig")
    table.loc[0, "question"] = "changed"
    csv = table.to_csv(index=False, lineterminator="\n")
    (folder / views.CSV_FILE).write_bytes(csv.encode("utf-8-sig"))
    sign(folder)
    assert "changed" in [element.value for element in app.run().markdown]


@pytest.mark.parametrize("name", views.FILES)
def test_a_change_of_any_result_file_is_noticed_without_a_restart(folder, name):
    app = start(ANSWERS)
    assert not app.error
    (folder / name).write_text("{}", encoding="utf-8")
    assert len(app.run().error) == 1


def test_a_changed_query_is_noticed_without_a_restart(folder, tmp_path, monkeypatch):
    """A query that did not give the answer beside it is not shown, until the results are new."""
    queries = shutil.copytree(SQL_DIR, tmp_path / "sql")
    monkeypatch.setattr(manifest, "SQL_DIR", queries)
    app = start(ANSWERS)
    (queries / "q01.sql").write_text("SELECT 'new'", encoding="utf-8")
    assert len(app.run().error) == 1 and not app.code
    texts = {n: manifest.text(manifest.query_path(n)) for n in range(1, 13)}
    sign(folder, queries=manifest.queries_hash(texts))
    assert app.run().code[0].value == "SELECT 'new'"


def test_even_an_unforeseen_error_gives_the_message_and_no_page(folder, monkeypatch, caplog):
    def fail(*_):
        raise ZeroDivisionError("nobody thought of this")

    monkeypatch.setattr(views, "load", fail)
    app = start(OVERVIEW)
    assert not app.exception and len(app.error) == 1 and not app.metric
    assert "ZeroDivisionError" in caplog.text


# --- Settings --------------------------------------------------------------------------------


def test_the_dashboard_is_local_and_shows_no_error_details():
    path = PROJECT_ROOT / ".streamlit/config.toml"
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
    assert settings["server"] == {
        "address": "localhost",
        "allowedHosts": ["localhost", "127.0.0.1"],
        "enableStaticServing": False,
        "maxUploadSize": 0,
    }
    assert settings["browser"] == {"gatherUsageStats": False}
    assert settings["client"]["showErrorDetails"] == "none"


def contrast(one: str, two: str) -> float:
    """How far two colours are apart, as the accessibility guidelines (WCAG 2) measure it."""

    def light(colour: str) -> float:
        parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        red, green, blue = (
            p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts
        )
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue

    darker, lighter = sorted([light(one), light(two)])
    return (lighter + 0.05) / (darker + 0.05)


def test_colours_can_be_told_from_the_background():
    theme = tomllib.loads((PROJECT_ROOT / ".streamlit/config.toml").read_text("utf-8"))["theme"]
    backgrounds = {"light": "#ffffff", "dark": "#171614"}
    for mode, background in backgrounds.items():
        assert contrast(theme[mode]["primaryColor"], background) >= 4.5  # small text
        for colour in (charts.NIGHT, charts.DAY, charts.LOSS, charts.MIXED):
            assert contrast(colour, background) >= 3  # bars and lines


def test_the_pages_never_read_orders():
    """Only the saved results are opened: no page names the data folders or the cleaning code."""
    for path in (PROJECT_ROOT / "streamlit_app.py", *(PROJECT_ROOT / "app_pages").glob("*.py")):
        code = path.read_text(encoding="utf-8")
        for name in (
            "RAW_DIR",
            "DATA_DIR",
            "parquet",
            "nightowl.clean",
            "nightowl.answers",
            "duckdb",
        ):
            assert name not in code


def test_the_cities_of_the_filter_are_the_four_of_the_data(results):
    assert set(results.tables["stores"]["city"]) == set(CITIES)
    assert EVERYONE in GROUPS
