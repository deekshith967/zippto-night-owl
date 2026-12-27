"""The pages as Streamlit runs them, on the saved results: what a visitor reads and can do.

There is no browser here. How the pages look was checked by hand and with screenshots.
"""

import ast
import itertools
import json
import random
import re
import shutil
import tomllib

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from app_pages import saved as saved_module
from nightowl import dashboard, manifest, review, saved_details
from nightowl import dashboard_charts as charts
from nightowl import dashboard_experiment as fee
from nightowl import dashboard_margins as margins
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
from nightowl.saved_words import WordsNoLongerFit
from tests.conftest import approve, sign

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / views.DASHBOARD_FILE).exists(), reason="outputs/dashboard.json is missing"
)
TITLES = {
    "overview": "Does night delivery pay for itself?",
    "decision": "What should Zippto do about night delivery?",
    "economics": "What does a night order earn, and what does it cost?",
    "cities": "Which city could cover its night stores, and at which fee?",
    "experiment": "Did free night delivery pay off?",
    "explore": "Explore the orders",
    "answers": "The 12 official answers",
    "quality": "Can the data be trusted?",
    "ai_judgment": "How AI was used, and where it was wrong",
    "habit": "Do night users order more during the day?",
    "forecast": "How many night orders in the next four weeks?",
    "ask": "Ask the data",
}
MENU = {
    "overview": "Overview",
    "decision": "Decision",
    "economics": "Unit economics",
    "cities": "Cities and fee",
    "experiment": "Experiment",
    "explore": "Explore",
    "answers": "Official answers",
    "quality": "Data quality",
    "ai_judgment": "AI judgment",
    "habit": "Day habit",
    "forecast": "Forecast",
    "ask": "Ask the data",
}
PAGES = {name: f"app_pages/{name}.py" for name in TITLES}
OVERVIEW, EXPLORE, ANSWERS = (PAGES[name] for name in ("overview", "explore", "answers"))
DECISION, ECONOMICS, CITIES_AND_FEE = (PAGES[name] for name in ("decision", "economics", "cities"))
EXPERIMENT, AI_JUDGMENT = PAGES["experiment"], PAGES["ai_judgment"]
FORECAST, ASK = PAGES["forecast"], PAGES["ask"]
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
        for kind in (
            *("title", "header", "subheader", "markdown", "caption", "info", "warning", "error"),
            "code",
        )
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
        elif node.type in ("title", "header", "subheader", "markdown", "caption", "warning"):
            found.append(node.value)
        elif node.type == "page_link":
            found.append(f"-> {node.proto.label}")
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


@pytest.mark.parametrize("name", PAGES)
def test_no_level_of_the_headings_is_left_out(name):
    """A screen reader lists them as an outline: one title, then its parts, then theirs."""
    fixed = {"title": 1, "header": 2, "subheader": 3}
    levels = []
    for node in start(PAGES[name]).main:
        if node.type in fixed:
            levels.append(fixed[node.type])
        elif node.type == "markdown":
            levels += [len(marks) for marks in re.findall(r"^(#+) ", node.value, re.MULTILINE)]
    assert levels[0] == 1 and levels.count(1) == 1 and len(levels) > 3
    assert all(after <= before + 1 for before, after in itertools.pairwise(levels))


def test_the_icon_of_the_browser_tab_comes_with_the_app(monkeypatch):
    """Until the app has set one, the browser fetches the icon of the page's menu entry from Google.

    So ours must be set before the menu is built, and nothing may replace it afterwards.
    """
    calls = []

    def note(name):
        real = getattr(st, name)
        monkeypatch.setattr(
            st,
            name,
            lambda *args, **kwargs: (calls.append((name, kwargs)), real(*args, **kwargs))[1],
        )

    note("set_page_config")
    note("navigation")
    assert not start(OVERVIEW).exception
    assert [name for name, _ in calls][:2] == ["set_page_config", "navigation"]
    icon = calls[0][1]["page_icon"]
    assert [settings["page_icon"] for _, settings in calls if "page_icon" in settings] == [icon]
    assert icon == PROJECT_ROOT / "assets" / "tab_icon.png"
    start_of_file = icon.read_bytes()[:24]
    assert start_of_file[:8] == b"\x89PNG\r\n\x1a\n"
    assert [int.from_bytes(start_of_file[i : i + 4]) for i in (16, 20)] == [64, 64]  # pixels


@pytest.mark.parametrize("name", PAGES)
def test_the_browser_tab_names_the_page(monkeypatch, name):
    given = []
    real = st.set_page_config
    monkeypatch.setattr(
        st, "set_page_config", lambda **kwargs: (given.append(kwargs), real(**kwargs))
    )
    start(PAGES[name])
    assert given[-1]["page_title"] == f"{MENU[name]} · Zippto Night Owl"


@pytest.mark.parametrize(("page", "title"), [(PAGES[name], TITLES[name]) for name in PAGES])
def test_page_opens_without_an_error_or_an_id(page, title):
    app = start(page)
    assert not app.exception and not app.error
    assert [element.value for element in app.title] == [title]
    written = text(app)
    assert check_no_ids({page: written})[0].passed
    assert "nan" not in written.lower().replace("finance", "")
    assert app.caption[-1].value == FOOTER


def test_the_menu_holds_the_twelve_pages_in_order():
    tree = ast.parse((PROJECT_ROOT / "streamlit_app.py").read_text(encoding="utf-8"))
    calls = [
        call
        for call in ast.walk(tree)
        if isinstance(call, ast.Call) and getattr(call.func, "attr", "") == "Page"
    ]
    found = [call.args[0].value for call in sorted(calls, key=lambda call: call.lineno)]
    assert found == list(PAGES.values())
    icons = [word.value.value for call in calls for word in call.keywords if word.arg == "icon"]
    assert len(set(icons)) == 12 and all(icon.startswith(":material/") for icon in icons)
    assert {path.name for path in (PROJECT_ROOT / "app_pages").glob("*.py")} == {
        *(page.removeprefix("app_pages/") for page in found),
        "saved.py",
        "bonus.py",
    }


@pytest.mark.parametrize("name", PAGES)
def test_page_opens_word_for_word_with_the_expected_text(name):
    """Every sentence, tile and table. Whoever changes one must read the expected file again."""
    expected = PROJECT_ROOT / "tests" / "expected" / f"{name}.txt"
    text = everything(start(PAGES[name]))
    assert text == expected.read_text(encoding="utf-8")
    assert "{" not in text  # the name of a value in place of the value


def hourly_tables(app: AppTest) -> list:
    return [table for table in app.table if any("00:00 to" in str(name) for name in table.value)]


@pytest.mark.parametrize("name", PAGES)
def test_a_table_by_hour_never_stands_without_the_warning(name):
    """On the Explore page the hours are a filter, and the warning is tested there."""
    app = start(PAGES[name])
    warnings = [warning.value for warning in app.warning]
    assert warnings == ([margins.HOURLY_WARNING] if hourly_tables(app) else [])


@pytest.mark.parametrize("page", [OVERVIEW, ECONOMICS])
def test_the_warning_stands_directly_above_the_hourly_table_after_store_cost(page):
    nodes = [node for node in start(page).main if node.type in ("warning", "table")]
    place = next(n for n, node in enumerate(nodes) if node.type == "warning")
    after = nodes[place + 1].value
    assert "02:00 to 02:59" in after
    assert after.set_index("City").loc["Mumbai", "02:00 to 02:59"].endswith("₹10.43")


BENGALURU_TREND = ("overview", "decision", "economics")


@pytest.mark.parametrize("name", PAGES)
def test_the_four_rupees_of_bengaluru_never_stand_without_the_final_week(name):
    """Approved together (D18): the trend is uncertain, and the final week improved."""
    parts = [
        part
        for part in text(start(PAGES[name])).split("\n")
        if "about ₹4 per order in the last four weeks" in part
    ]
    assert all("the final week improved to -\u2060₹0.67" in part for part in parts)
    assert bool(parts) == (name in BENGALURU_TREND)


def test_the_hours_are_on_two_pages():
    assert len(hourly_tables(start())) == 1
    assert len(hourly_tables(start(ECONOMICS))) == 2


@pytest.mark.parametrize("name", PAGES)
def test_the_gain_of_bengaluru_never_stands_without_both_refund_views(name):
    written = text(start(PAGES[name])).replace("\u2060", "")
    amounts = ["₹75,430", "₹46,640", "-₹55,433"]
    shown = [amount in written for amount in amounts]
    assert all(shown) or not any(shown)
    assert all(shown) == (name in ("overview", "decision", "cities"))


def test_the_refund_views_are_not_behind_a_click(results):
    """A closed box does not count as shown."""
    point = margins.bengaluru_point(results.margins)
    names, _, _ = margins.interval_rows(results.margins)
    for page in (OVERVIEW, DECISION, CITIES_AND_FEE):
        app = start(page)
        behind = [node.value for box in app.expander for node in box.markdown]
        assert [m for m in app.markdown if point in m.value and m.value not in behind]
        if page != OVERVIEW:
            assert figures(app)[0]["y"] == [name.replace(", ", "<br>") for name in names]


def test_the_ranges_on_two_pages_are_the_saved_ones(results):
    names, values, ranges = margins.interval_rows(results.margins)
    for page in (DECISION, CITIES_AND_FEE):
        [chart] = figures(start(page))
        assert chart["x"] == values
        assert chart["error_x"]["array"] == [
            high - value for value, (_, high) in zip(values, ranges, strict=True)
        ]
        assert chart["customdata"] == margins.interval_texts(results.margins)


def test_the_steps_of_a_night_order_end_at_the_official_loss():
    app = start(ECONOMICS)
    [chart] = figures(app)
    assert chart["x"][-1] == "After<br>store<br>cost" and chart["text"][-1] == "-₹21.52"
    assert chart["y"][-1] == pytest.approx(sum(chart["y"][:-1]))
    assert app.get("plotly_chart")[0].proto.alt == (
        "Per night order: Goods margin ₹102.13, Delivery fee ₹11.58, Rider minus ₹58.00, "
        "Packaging minus ₹7.00, Night store cost minus ₹70.23, after store cost minus ₹21.52"
    )


def test_the_experiment_page_draws_the_same_fade_as_the_overview():
    [chart] = figures(start(EXPERIMENT))
    assert chart == figures(start())[-1]


def test_every_day_store_cost_is_unknown_and_never_zero():
    tables = [table.value for table in start(ECONOMICS).table if "Day" in table.value]
    assert len(tables) == 2
    for table in tables:
        last = table.set_index(table.columns[0])["Day"].iloc[-2:]
        assert last.tolist() == ["Unknown", "Unknown"]


def test_every_entry_named_on_the_ai_page_is_in_the_log():
    log = (PROJECT_ROOT / "docs" / "ai_log.md").read_text(encoding="utf-8")
    entries = set(re.findall(r"^\| *(\d+) *\|", log, flags=re.MULTILINE))
    tables = [table.value for table in start(AI_JUDGMENT).table if "Log entry" in table.value]
    named = [str(number) for table in tables for number in table["Log entry"]]
    assert len(named) == len(set(named)) == 19
    assert set(named) <= entries


# --- Overview ----------------------------------------------------------------------------------


def test_overview_starts_with_the_result_and_has_no_filters(results):
    app = start()
    assert "No. It lost ₹6,31,513 in its first eight weeks" in app.header[0].value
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
    official = [
        ("Bengaluru", -1.77),
        ("Mumbai", -9.41),
        ("Gurugram", -50.65),
        ("Hyderabad", -52.14),
    ]
    assert list(zip(cities["y"], [round(x, 2) for x in cities["x"]], strict=True)) == official
    assert cities["text"] == ["-₹1.77", "-₹9.41", "-₹50.65", "-₹52.14"]
    lowest = " and ".join(name for name, _ in official[2:])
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
    night = [cities["marker"]["color"], [weeks["line"]["color"]] * 4]
    assert night == [[charts.NIGHT] * 4] * 2
    axes = [json.loads(chart.proto.spec)["layout"]["yaxis"] for chart in app.get("plotly_chart")]
    titles = [axis.get("title", {}).get("text") for axis in axes[2:]]
    assert titles == ["₹ per night order", "% more orders"]
    assert lifts["error_y"]["arrayminus"][0] == pytest.approx(9.64, abs=0.006)


def test_overview_charts_are_read_aloud_with_the_same_numbers():
    steps, cities, weeks, lifts = (chart.proto.alt for chart in start().get("plotly_chart"))
    assert lifts.replace("\u2060", "") == (
        "Night orders per user, free delivery against the ₹25 fee, with 95% ranges: "
        "week 9 +36.6% (+26.9% to +46.8%), week 10 +27.2% (+18.1% to +37.0%), "
        "week 11 +12.0% (+4.2% to +20.6%), week 12 +14.4% (+6.2% to +22.9%), "
        "week 13 +10.2% (+2.5% to +18.4%), week 14 +12.5% (+4.3% to +20.7%), "
        "week 15 +7.5% (minus 0.4% to +16.1%), week 16 0.0% (minus 7.5% to +7.8%)"
    )
    assert steps == "Per night order: ₹48.71 earned, ₹70.23 store cost, minus ₹21.52 left"
    assert cities == (
        "After night store cost, per order: Bengaluru minus ₹1.77, Mumbai minus ₹9.41, "
        "Gurugram minus ₹50.65, Hyderabad minus ₹52.14"
    )
    assert weeks.startswith("Contribution per order after night store cost: week 9 minus ₹18.96, ")
    assert weeks.endswith(", week 16 minus ₹22.73")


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


def test_the_answers_page_says_what_it_leaves_out_and_beside_which_answer():
    boxes = start(ANSWERS).expander
    assert [box.label for box in boxes] == [
        f"Numbers and SQL for question {n}" for n in range(1, 13)
    ]
    why = [[caption.value for caption in box.caption] for box in boxes]
    assert why.pop(7) == ["The numbers of customers are left out to protect their privacy."]
    assert why == [[]] * 11


def test_an_answer_that_starts_with_a_number_does_not_become_a_list(results):
    """The table shows Markdown: "1. Bengaluru" would lose its number."""
    table = start(ANSWERS).table[0].value
    assert table["Official answer"][1].startswith("1\\. Bengaluru")
    shown = [answer.replace("\\", "") for answer in table["Official answer"]]
    assert shown == [entry["answer"] for entry in results.answers.values()]


def test_the_download_is_the_approved_file(monkeypatch):
    given = []
    monkeypatch.setattr(st, "download_button", lambda *args, **kwargs: given.append(args))
    start(ANSWERS)
    [(_, content, name, kind)] = given
    saved = (OUTPUT_DIR / views.CSV_FILE).read_bytes()
    assert content == saved.replace(b"\r\n", b"\n")  # Git may write the line ends of Windows
    assert (name, kind) == ("zippto_night_owl_answers.csv", "text/csv")


def stands_in(number: int, written: str) -> bool:
    """As a number of its own, and not as digits within a longer one, such as 44,267.08.

    Without its comma, a comma beside it only separates two values, as in a list or a table.
    """
    plain = rf"(?<![\d.]){number}(?!\d)"
    grouped = [
        rf"(?<![\d.]){form}(?!\d|,\d{{3}}(?!\d))" for form in (f"{number:,}", review.count(number))
    ]
    return re.search("|".join([plain, *grouped]), written) is not None


def test_a_number_is_found_however_it_is_written():
    for written in (
        *("1,234 users", "[1234,", "1234.0", "(1,234)", "x: 1234"),
        *("[5678,1234]", "[1234,5678]", "free,1234\n", "free,1234,5678\n"),
    ):
        assert stands_in(1_234, written)
    for written in ("12347.08", "11,234", "1,23,400", "0.1234", "1234123"):
        assert not stands_in(1_234, written)
    assert stands_in(123_456, "1,23,456 users") and stands_in(123_456, "123,456 users")


def test_customers_behind_the_repeat_rate_are_not_sent_to_the_browser(results):
    """Question 8, and the same count for each group of the experiment."""
    written = "".join(text(start(page)) for page in PAGES.values())
    counts = results.answers[8]["results"][0]
    hidden = [counts["night_customers"], counts["repeat_customers"]]
    hidden += [group["night_customers"] for group in results.experiment.groups.values()]
    assert len(set(hidden)) == 4
    assert "bdata" not in written  # charts hold plain numbers, so the search can read them
    assert [number for number in hidden if stands_in(number, written)] == []


def test_filters_never_change_another_page():
    fixed = [page for page in PAGES.values() if page != EXPLORE]
    app = start()
    before = {page: text(app.switch_page(page).run()) for page in fixed}
    choose(
        app.switch_page(EXPLORE).run(),
        city="Mumbai",
        hours=DAY,
        group="control",
        weeks=(1, 3),
        metric="repeat_rate_pct",
    )
    assert {page: text(app.switch_page(page).run()) for page in fixed} == before


def test_fixed_pages_have_no_way_to_use_the_filters():
    """Seen in the code: none of them reads the filters. Overview uses the default choice only."""
    for page in (page for page in PAGES.values() if page != EXPLORE):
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
        if page == ASK:  # it keeps the questions there, and only those: see test_ask.py
            inputs -= {"session_state"}
        assert not (attributes | names | imported) & inputs
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "Choice":
                assert page == OVERVIEW and not call.args and not call.keywords


# --- Explore -------------------------------------------------------------------------------------


def test_explore_starts_with_the_official_night_setting():
    app = start(EXPLORE)
    assert app.header[0].value == views.describe(Choice())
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
        assert app.header[0].value == views.describe(choice)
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
    assert app.header[0].value == line
    app.switch_page(ANSWERS).run()
    app.switch_page(EXPLORE).run()
    assert app.header[0].value == line
    app.button[0].click().run()
    assert not app.exception and not app.warning
    assert app.header[0].value == views.describe(Choice())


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
    in_rupees = [page for page in PAGES.values() if page != FORECAST]
    charts = [chart for page in in_rupees for chart in start(page).get("plotly_chart")]
    assert len(charts) == 10
    [forecast] = start(FORECAST).get("plotly_chart")
    assert forecast.proto.alt.startswith("Night orders per night since launch, and the forecast")
    assert all("₹" in chart.proto.alt for chart in charts)


def test_the_way_down_to_one_store_has_a_name_and_an_end():
    """The brief asks for a drill-down. It stops at one store in one week."""
    app = start(EXPLORE)
    assert "Drill down: city, hour, group, store" in [h.value for h in app.subheader]
    [way] = [line for line in captions(app) if "one store week by week" in line]
    assert "no page shows a single order or customer" in way
    assert app.segmented_control(key="by").label == "Drill down by"
    assert "Explore and drill down to a store" in [
        link.proto.label for link in start().get("page_link")
    ]


def test_every_link_opens_the_page_that_it_names():
    links = {
        name: {link.proto.label: link.proto.page for link in start(page).get("page_link")}
        for name, page in PAGES.items()
    }
    assert {name: found for name, found in links.items() if found} == {
        "overview": {
            "The recommendation and its reasons": "decision",
            "Explore and drill down to a store": "explore",
            "See the 12 official answers": "answers",
            "Every step, and day orders": "economics",
            "Refunds, ranges and assumptions": "cities",
            "Why more orders earned less": "experiment",
        },
        "decision": {"Each city in detail": "cities", "The experiment": "experiment"},
        "economics": {"What we recommend": "decision"},
        "cities": {"What we recommend": "decision"},
        "experiment": {"What we recommend": "decision"},
    }


@pytest.mark.parametrize("name", PAGES)
def test_no_table_shows_row_numbers(name):
    assert all(table.proto.hide_index for table in start(PAGES[name]).table)


def test_each_answer_can_be_linked_to_and_its_query_is_plain_text():
    app = start(ANSWERS)
    assert [heading.anchor for heading in app.subheader] == [f"question-{n}" for n in range(1, 13)]
    # No colours: some of those that Streamlit gives to SQL are too pale to read on white.
    assert [code.language for code in app.code] == ["plaintext"] * 12
    [download] = app.get("download_button")
    assert download.proto.label == "Download the answers (CSV)"
    assert download.proto.ignore_rerun  # the page stays where it is


def test_the_weekly_table_of_the_overview_says_that_it_is_about_nights():
    labels = [box.label for box in start().expander]
    assert labels == ["All metrics of the night orders by week, as a table"]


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


@pytest.mark.parametrize("page", PAGES.values(), ids=PAGES)
@pytest.mark.parametrize("damage", DAMAGE)
def test_damaged_results_give_a_message_without_details(folder, caplog, page, damage):
    DAMAGE[damage](folder / views.DASHBOARD_FILE)
    app = start(page)
    assert not app.exception
    assert len(app.error) == 1
    # The page holds this message and nothing else, so no path and no reason can reach it.
    assert [node.value for node in app.main if hasattr(node, "value")] == [
        "The saved results are not complete, do not fit together or are not the approved ones, "
        "so no page is shown. The console gives the reason. Run `python -m nightowl.approved`: "
        "it names every result file that was changed, is missing or does not belong there. Get "
        "the approved files back, and move any other file out of `outputs`. If it names none, "
        "the console names what else to get back, such as a query in `sql`."
    ]
    assert "the saved results cannot be read" in caplog.text  # the reason is on the console


@pytest.mark.parametrize("page", PAGES.values(), ids=PAGES)
def test_a_sentence_that_no_longer_fits_gives_a_message_of_its_own(folder, caplog, page):
    """The files are fine, so the advice to run the pipeline again would lead nowhere."""
    path = folder / views.DASHBOARD_FILE
    report = json.loads(path.read_text(encoding="utf-8"))
    report["tables"]["cleaning"]["data"][1][3] += 1  # one more city spelled another way
    path.write_text(json.dumps(report), encoding="utf-8")
    sign(folder)
    app = start(page)
    assert not app.exception
    assert [node.value for node in app.main if hasattr(node, "value")] == [
        "A sentence written on these pages no longer fits the results, so no page is shown. "
        "The console names it. Run `python -m nightowl.approved`. If it names a file that was "
        "changed, get the approved one back. If not, the sentence must be revised."
    ]
    assert "the text about the cleaning does not fit: R4" in caplog.text


@pytest.mark.parametrize(
    "module",
    ["saved_checks", "dashboard_margins", "dashboard_decision", "dashboard_quality"],
)
def test_every_check_of_words_leads_to_that_message(monkeypatch, module):
    def refuse(*_):
        raise WordsNoLongerFit("a sentence")

    st.cache_resource.clear()
    monkeypatch.setattr(getattr(views, module), "check_words", refuse)
    [error] = start(OVERVIEW).error
    st.cache_resource.clear()
    assert error.value.startswith("A sentence written on these pages no longer fits")


def test_new_results_are_read_without_a_restart(folder, monkeypatch):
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
    approved = saved_details.fingerprint([entry["question"] for entry in report["answers"]])
    monkeypatch.setattr(saved_details, "QUESTIONS_SHA256", approved)
    assert len(app.run().error) == 1 and not app.markdown  # nobody approved them yet
    approve(folder, monkeypatch)
    assert "changed" in [element.value for element in app.run().markdown]


@pytest.mark.parametrize("name", views.FILES)
def test_a_change_of_any_result_file_is_noticed_without_a_restart(folder, name):
    app = start(ANSWERS)
    assert not app.error
    (folder / name).write_text("{}", encoding="utf-8")
    assert len(app.run().error) == 1


def test_a_change_that_keeps_the_size_of_a_file_is_noticed_too(folder):
    app = start(ANSWERS)
    path = folder / views.ANSWERS_FILE
    before = path.read_bytes()
    after = before.replace(b"316,981", b"316,982")
    assert before != after and len(before) == len(after)
    path.write_bytes(after)
    assert len(app.run().error) == 1


def test_a_changed_query_is_noticed_without_a_restart(folder, tmp_path_factory, monkeypatch):
    """A query that did not give the answer beside it is not shown, until the results are new."""
    queries = shutil.copytree(SQL_DIR, tmp_path_factory.mktemp("queries") / "sql")
    monkeypatch.setattr(manifest, "SQL_DIR", queries)
    app = start(ANSWERS)
    assert not app.error
    (queries / "q01.sql").write_text("SELECT 'new'", encoding="utf-8")
    assert len(app.run().error) == 1 and not app.code
    texts = {n: manifest.text(manifest.query_path(n)) for n in range(1, 13)}
    sign(folder, queries=manifest.queries_hash(texts))
    assert len(app.run().error) == 1 and not app.code  # nobody approved them yet
    approve(folder, monkeypatch)
    assert app.run().code[0].value == "SELECT 'new'"


def test_even_an_unforeseen_error_gives_the_message_and_no_page(folder, monkeypatch, caplog):
    def fail(*_):
        raise ZeroDivisionError("nobody thought of this")

    monkeypatch.setattr(views, "load", fail)
    app = start(OVERVIEW)
    assert not app.exception and len(app.error) == 1 and not app.metric
    assert "ZeroDivisionError" in caplog.text


# --- Settings --------------------------------------------------------------------------------


def test_the_settings_name_the_host_and_show_no_error_details():
    """No address, because the host has to reach the server. README.md limits it when run here."""
    path = PROJECT_ROOT / ".streamlit/config.toml"
    settings = tomllib.loads(path.read_text(encoding="utf-8"))
    assert settings["server"] == {
        "allowedHosts": ["zippto-night-owl-deekshith.streamlit.app", "localhost", "127.0.0.1"],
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
    starts = [PROJECT_ROOT / "streamlit_app.py", PROJECT_ROOT / "hosted_app.py"]
    for path in (*starts, *(PROJECT_ROOT / "app_pages").glob("*.py")):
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
