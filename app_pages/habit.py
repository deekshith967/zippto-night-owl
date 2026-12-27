"""Bonus 1: whether night orders go together with more day orders."""

import streamlit as st

from app_pages.bonus import bonus_results
from nightowl import dashboard_bonus as words
from nightowl import dashboard_views as views

found = bonus_results("habit")

st.title(words.HABIT_TITLE)
st.header(words.HABIT_SHORT)
st.markdown(words.randomised_point(found))

st.header("The randomised comparison: free nights against ₹25")
st.table(words.randomised_table(found), hide_index=True)
st.caption(words.RANDOM_CAPTION)
st.markdown(words.BORDERLINE)

st.header("The observed comparison: night customers against the others")
st.table(words.descriptive_table(found), hide_index=True)
st.markdown(views.as_list(words.descriptive_points(found)))

st.header("What this cannot show")
st.markdown(views.as_list(words.HABIT_LIMITS))
