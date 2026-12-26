"""Data quality: what was wrong in the supplied orders, what was fine, and what stays open."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_quality as quality
from nightowl import dashboard_views as views

results = saved()

st.title("Can the data be trusted?")
st.header(quality.headline())
st.markdown(quality.totals_point())
st.caption("All 16 weeks, 3 August to 22 November 2026. The supplied files were never changed.")

st.header("What was wrong, and what was done")
st.table(quality.steps_table(results.tables), hide_index=True)
st.caption(quality.AFFECTED_NOTE)
st.markdown("**Why each step matters**\n" + views.as_list(quality.why_points(results.tables)))

st.subheader("Three of these problems in detail")
st.markdown(views.as_list(quality.found_points()))

st.subheader("The duplicates in detail")
st.table(quality.copies_table(), hide_index=True)

st.header("What was checked and found clean")
st.table(quality.clean_table(), hide_index=True)

st.header("Python and SQL agree. What does that prove?")
st.markdown(views.as_list(quality.SQL_LIMITS))

st.header("What cannot be known")
st.markdown(views.as_list(quality.LIMITS))
