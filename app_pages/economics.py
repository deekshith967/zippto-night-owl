"""Unit economics: from the order value to what is left, for night and day, city and hour."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_charts as charts
from nightowl import dashboard_margins as margins
from nightowl import dashboard_views as views
from nightowl.dashboard_experiment import aloud
from nightowl.review import BENGALURU

results = saved()
found = results.margins

st.title("What does a night order earn, and what does it cost?")
st.markdown(margins.NIGHT_IN_SHORT)
st.caption("Weeks 9 to 16, 28 September to 22 November 2026. Delivered orders of all users.")

st.header("One night order, step by step")
names, values, texts = margins.night_steps(found)
st.plotly_chart(
    charts.steps(
        [name.replace(" ", "<br>") for name in names], values, texts, "After<br>store<br>cost"
    ),
    config=charts.CONFIG,
    alt=aloud(
        "Per night order: "
        + ", ".join(
            f"{name} {text}" for name, text in zip([*names, "after store cost"], texts, strict=True)
        )
    ),
)
st.caption("The goods margin is 22% of the order value after discounts.")

st.header("From the order value to the contribution")
st.table(margins.build_up(found), hide_index=True)
st.caption(margins.ROUNDED)
st.markdown(
    views.as_list(
        [margins.NO_DAY_STORE_COST, margins.rider_point(found), margins.waived_point(found)]
    )
)
with st.expander("The same steps for all orders together"):
    st.table(margins.build_up(found, per_order=False), hide_index=True)

st.header("Each city, before and after the night store cost")
st.table(margins.city_steps(found), hide_index=True)
st.markdown(margins.CITY_LOSSES)
st.markdown(margins.SAME_BEFORE_STORES)
st.caption(f"{BENGALURU} {margins.bengaluru_trend(found)}")

st.header("Each city, hour by hour")
st.markdown("**Before store costs:** direct contribution per order.")
st.table(margins.by_hour(found, margins.BEFORE), hide_index=True)
st.markdown("**After a share of the night store cost,** per order.")
st.warning(margins.HOURLY_WARNING, icon=":material/warning:")
st.table(margins.by_hour(found, margins.AFTER), hide_index=True)
st.markdown(margins.HOURLY_LOSSES)

st.header("How many orders would pay for a night store?")
st.table(margins.break_even_table(found), hide_index=True)
st.markdown(
    "This uses what an order earned in these weeks, with about half of the users on each fee. More "
    "orders would only help if each one still earned the same."
)

st.header("If Zippto also loses money on refunds")
st.markdown(margins.REFUNDS_OPEN)
st.table(margins.refunds_per_order(found), hide_index=True)
st.markdown(margins.REFUND_LOSSES)
st.page_link("app_pages/decision.py", label="What we recommend", icon=":material/gavel:")
