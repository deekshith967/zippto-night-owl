"""Bonus 2: night orders for the next four weeks, with ranges and an honest backtest."""

import streamlit as st

from app_pages.bonus import bonus_results
from nightowl import dashboard_bonus as words
from nightowl import dashboard_charts as charts
from nightowl import dashboard_views as views

found = bonus_results("forecast")

st.title(words.FORECAST_TITLE)
st.header(words.forecast_short(found))
st.markdown(words.forecast_point(found))
st.markdown(words.UNSCORED)
st.plotly_chart(
    charts.outlook(*words.outlook(found)), config=charts.CONFIG, alt=words.spoken(found)
)
st.caption(words.CHART_CAPTION)
st.table(words.weekly_table(found), hide_index=True)

st.header("Two scenarios")
st.table(words.totals_table(found), hide_index=True)

st.header("How well did it work on weeks that we know?")
st.markdown(views.as_list(words.METHOD_POINTS))
st.subheader("As now: half free, half ₹25")
st.table(words.backtest_table(found, "both_fees"), hide_index=True)
st.caption(words.backtest_note(found))
st.subheader("Everyone pays ₹25")
st.table(words.backtest_table(found, "everyone_pays"), hide_index=True)

st.header("What this forecast leaves out")
st.markdown(views.as_list(words.FORECAST_LIMITS))
