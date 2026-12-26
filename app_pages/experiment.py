"""Experiment: free night delivery against a ₹25 fee, measured on two random groups of users."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_charts as charts
from nightowl import dashboard_experiment as fee
from nightowl import dashboard_views as views

experiment = saved().experiment

st.title("Did free night delivery pay off?")
st.header("No. It brought more orders, mostly at first, and less money.")
st.caption(
    "Weeks 9 to 16, 28 September to 22 November 2026. The planned comparison counts every user of "
    "each group, also those who never ordered."
)

st.header("The two groups")
st.table(fee.groups_table(experiment), hide_index=True)
st.markdown(
    "Each user was put into one of the groups at random and stayed there for all eight weeks."
)

st.header("What free delivery changed")
st.table(fee.measures(experiment), hide_index=True)
st.markdown(views.as_list(fee.measure_points()))

st.header("Why more orders did not bring more money")
st.table(fee.money_table(experiment), hide_index=True)
st.markdown(views.as_list([*fee.money_points(experiment), fee.also_counted_point(experiment)]))

st.header(fee.fade_title(experiment))
lifts = fee.lifts(experiment)
st.plotly_chart(
    charts.weekly(
        [week for week, _ in lifts],
        [lift for _, lift in lifts],
        [fee.lift_text(lift) for _, lift in lifts],
        charts.NIGHT,
        "% more orders",
        fee.lift_ranges(experiment),
    ),
    config=charts.CONFIG,
    alt=fee.lifts_spoken(experiment),
)
st.caption(fee.lift_caption(experiment))
st.markdown(views.as_list(fee.fade_points(experiment)))

st.header("Who ordered: in one week, and so far")
for column, measure in zip(st.columns(2), (fee.IN_THE_WEEK, fee.SO_FAR), strict=True):
    column.markdown(fee.conversion_text(experiment, measure))
    column.table(fee.conversion_by_week(experiment, measure), hide_index=True)
st.caption(fee.CHOSEN_LATER)

st.header("Were the groups alike before the launch? Not quite")
st.markdown(views.as_list(fee.balance_points(experiment)))
st.table(fee.adjusted_table(experiment), hide_index=True)

st.header("What the experiment cannot tell")
st.markdown(views.as_list(fee.CANNOT_TELL))
st.page_link("app_pages/decision.py", label="What we recommend", icon=":material/gavel:")
