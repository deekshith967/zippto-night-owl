"""Explore: four filters, and every metric for exactly the orders that match them."""

import pandas as pd
import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_charts as charts
from nightowl import dashboard_experiment as fee
from nightowl import dashboard_views as views
from nightowl.dashboard import (
    ALL_HOURS,
    DAY,
    EVERYONE,
    FIRST_WEEK,
    GROUPS,
    HOURS,
    LAST_WEEK,
    METRICS,
    NIGHT,
    NO_STORE_HOURS,
    SHOWN,
    Choice,
    Result,
    explore,
)

START = Choice()
DEFAULTS = {
    "city": START.city,
    "hours": START.hours,
    "weeks": (START.first_week, START.last_week),
    "group": START.group,
}
FIRST_METRIC = "direct_contribution_per_order"  # known for every choice of filters

results = saved()
tables = results.tables


def reset() -> None:
    st.session_state.update(DEFAULTS)


def ask() -> Choice:
    """The four filters. They keep their values when another page is opened."""
    keep = {"persist_state": "session"}
    with st.container(border=True):
        first, second, third = st.columns(3)
        city = first.selectbox(
            "City",
            list(views.CITY_NAMES),
            index=list(views.CITY_NAMES).index(START.city),
            format_func=views.CITY_NAMES.get,
            key="city",
            **keep,
        )
        hours = second.selectbox(
            "Hours",
            HOURS,
            index=HOURS.index(START.hours),
            format_func=views.HOUR_NAMES.get,
            key="hours",
            help="Nobody ordered from 04:00 to 05:59.",
            **keep,
        )
        group = third.selectbox(
            "Experiment group",
            GROUPS,
            index=GROUPS.index(START.group),
            format_func=views.GROUP_NAMES.get,
            key="group",
            help="From week 9 on, one group had free night delivery and the other paid ₹25. "
            "See “About the experiment” below.",
            **keep,
        )
        weeks = st.select_slider(
            "Weeks",
            list(range(FIRST_WEEK, LAST_WEEK + 1)),
            value=DEFAULTS["weeks"],  # two values make it a range, also after a change
            key="weeks",
            help="Week 1 starts on 3 August 2026. Night delivery started in week 9, "
            "on 28 September.",
            **keep,
        )
        st.button("Reset the filters", on_click=reset, icon=":material/restart_alt:")
    return Choice(city, hours, *weeks, group)


def show_tiles(result: Result) -> None:
    """Columns, because they stack on a phone, where narrow tiles would cut off their labels."""
    tiles = views.tiles(result)
    for row in (tiles[:3], tiles[3:5], tiles[5:]):
        for column, tile in zip(st.columns(len(row)), row, strict=True):
            with column.container(border=True, height="stretch"):
                st.metric(tile.label, tile.value)
                st.caption(tile.working)
                if tile.note:
                    st.caption(tile.note)


def show_weeks(rows: list, metric: str, hours: str) -> None:
    values = [getattr(result, metric) for _, result in rows]
    if any(value is not None for value in values):
        st.caption(f"{METRICS[metric].name}, week by week.")
        if metric == "repeat_rate_pct":
            st.caption(views.WEEKLY_RATES)
        weeks = [week for week, _ in rows]
        texts = [views.value_text(metric, result) for _, result in rows]
        st.plotly_chart(
            charts.weekly(weeks, values, texts, charts.colour(hours), views.unit(metric)),
            config=charts.CONFIG,
            alt=views.spoken([(f"week {week}", result) for week, result in rows], metric),
        )
    show_reasons_and_table(rows, metric, "Week", "All metrics by week, as a table")


def show_reasons_and_table(rows: list, metric: str, first_column: str, title: str) -> None:
    for reason in views.reasons(rows, metric):
        st.caption(reason)
    with st.expander(title):
        st.table(views.as_table(rows, first_column), hide_index=True)
        if views.table_note(rows):
            st.caption(views.table_note(rows))
        if first_column == "Week" and views.week_note(rows):
            st.caption(views.week_note(rows))


def show_comparison(choice: Choice, metric: str) -> None:
    by = st.segmented_control(
        "Drill down by",
        views.COMPARISONS,
        default=views.BY_CITY,
        key="by",
        persist_state="session",
        required=True,
    )
    if by == views.BY_STORE and choice.hours not in (ALL_HOURS, NIGHT, DAY):
        st.info(NO_STORE_HOURS, icon=":material/info:")
        return
    st.caption(
        f"{METRICS[metric].name}. The other filters stay as they are: {views.describe(choice, by)}."
    )
    if by == views.BY_GROUP and choice.group == EVERYONE:  # else it is said above
        st.caption(fee.NOT_THE_EFFECT)
    rows = views.compare(tables, choice, by)
    texts = [views.value_text(metric, result) for _, result in rows]
    values = [getattr(result, metric) for _, result in rows]
    colours = [charts.colour(choice.hours)] * len(rows)
    if by == views.BY_HOURS:
        colours = [charts.colour(band) for band in views.bands_beside(choice.hours)]
    if any(value is not None for value in values):
        if len(set(colours)) > 1:
            st.caption("Blue bars are night hours. Orange bars are day hours.")
        names = [name for name, _ in rows]
        st.plotly_chart(
            charts.bars(names, values, texts, colours),
            config=charts.CONFIG,
            alt=views.spoken(rows, metric),
        )
    show_reasons_and_table(rows, metric, by, "All metrics, as a table")
    if by == views.BY_STORE:
        stores = {f"{city} {store}": store for city, store in views.stores_of(tables, choice)}
        name = st.selectbox(
            "One store by week", list(stores), index=None, placeholder="Choose a store"
        )
        if name:
            show_weeks(views.by_week(tables, choice, stores[name]), metric, choice.hours)


def show_closer(choice: Choice) -> None:
    """One metric by week, and then down to cities, hours, groups or single stores."""
    st.header("Look closer at one metric, and drill down")
    metric = st.selectbox(
        "Metric",
        list(METRICS),
        format_func=lambda name: METRICS[name].name,
        index=list(METRICS).index(FIRST_METRIC),
        key="metric",
        persist_state="session",
    )
    st.subheader("By week")
    show_weeks(views.by_week(tables, choice), metric, choice.hours)
    st.subheader("Drill down: city, hour, group, store")
    st.caption(
        "Choose “Store” to see each store, and then one store week by week. A city chosen at the "
        "top leaves only its own stores. It ends there: no page shows a single order or customer."
    )
    show_comparison(choice, metric)


st.title("Explore the orders")
st.caption(
    "The filters change this page only. The official answers are fixed on their own page. "
    "At the start, the filters are set as for the official night answers."
)
chosen = ask()
found = explore(tables, chosen)
st.header(views.describe(chosen))
if chosen.group != EVERYONE:
    st.caption(fee.NOT_THE_EFFECT)
if found.status == SHOWN:
    show_tiles(found)
    show_closer(chosen)
else:
    st.info(found.status, icon=":material/info:")

with st.expander("About the experiment", expanded=chosen.group != EVERYONE):
    st.markdown(views.as_list(fee.explore_points(results.experiment)))
with st.expander("What the metrics and the words mean"):
    st.table(views.definitions(), hide_index=True)
    st.markdown(
        "- Totals are added up first and divided once. Percentages are never averaged.\n"
        "- Repeat rates are rounded to one decimal, and to a whole percent for fewer than 1,000 "
        "customers. A zero after the point is left out, so 86% can also stand for 86.0%. The "
        "85.72% of the official answers is 85.7% here."
    )
    st.table(
        pd.DataFrame(views.MEANINGS.items(), columns=["Instead of a number", "What it means"]),
        hide_index=True,
    )
