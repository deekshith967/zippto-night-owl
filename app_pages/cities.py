"""Cities and fee: what each city had left, and what it would have had at ₹25 or for free."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_charts as charts
from nightowl import dashboard_margins as margins
from nightowl import dashboard_views as views

results = saved()
found = results.margins

st.title("Which city could cover its night stores, and at which fee?")
st.markdown(margins.CITIES_IN_SHORT)
st.caption(
    "Weeks 9 to 16, 28 September to 22 November 2026. The result after the night store cost of "
    "₹2,300 per store and night. Each city has four night stores."
)

st.header("What happened, and what each fee would have brought")
st.table(margins.fee_table(found), hide_index=True)
st.caption(margins.FEE_CAPTION)
st.markdown(
    views.as_list(
        [
            margins.PROJECTION,
            margins.NOT_BY_CITY,
            margins.bengaluru_point(found),
            margins.EARNS_MEANS,
            margins.adding_up_point(found),
        ]
    )
)

st.header("How much depends on refunds")
st.markdown(margins.REFUNDS_OPEN)
st.subheader("If everyone paid ₹25")
names, values, ranges = margins.interval_rows(found)
st.plotly_chart(
    charts.intervals(names, values, margins.interval_texts(found), ranges),
    config=charts.CONFIG,
    alt=margins.intervals_spoken(found),
)
st.caption(margins.READ_RANGES)
st.table(margins.refund_table(found, margins.PAID), hide_index=True)
st.subheader("If delivery were free for everyone")
st.table(margins.refund_table(found, margins.FREE), hide_index=True)
st.subheader("What happened, with about half of the users on each fee")
st.table(margins.refund_table(found, margins.TODAY), hide_index=True)

st.header("What a store could cost at ₹25")
st.table(margins.store_cost_table(found), hide_index=True)
st.markdown(margins.COVERED_COST)

st.header("What the projections assume")
st.markdown(views.as_list(margins.ASSUMED))
st.caption(margins.RANGES)
st.page_link("app_pages/decision.py", label="What we recommend", icon=":material/gavel:")
