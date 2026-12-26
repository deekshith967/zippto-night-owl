"""Decision: what we recommend to the CFO, how sure it is, and what to find out first."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_charts as charts
from nightowl import dashboard_decision as decision
from nightowl import dashboard_margins as margins
from nightowl import dashboard_views as views

results = saved()
found = results.margins

st.title(decision.TITLE)
st.header(decision.SHORT)
st.markdown(decision.IN_ONE_PARAGRAPH)

st.header("The recommendation")
for part in decision.advice(found, results.experiment):
    with st.container(border=True):
        st.subheader(f"{part.where}: {part.action}", anchor=False)
        st.markdown(views.as_list(part.reasons))

st.header("The result in each city at each fee")
st.table(margins.fee_table(found), hide_index=True)
st.caption(margins.FEE_CAPTION)
st.markdown(
    views.as_list(
        [
            margins.PROJECTION,
            margins.NOT_BY_CITY,
            margins.EARNS_MEANS,
            decision.see_refunds(found),
        ]
    )
)

st.header("How much depends on refunds")
st.markdown(margins.REFUNDS_OPEN)
names, values, ranges = margins.interval_rows(found)
st.plotly_chart(
    charts.intervals(names, values, margins.interval_texts(found), ranges),
    config=charts.CONFIG,
    alt=margins.intervals_spoken(found),
)
st.caption(
    "If everyone paid ₹25: the result of each city after the night store cost, for three shares of "
    f"the refund value lost. {margins.READ_RANGES}"
)
with st.expander("The same as a table"):
    st.table(margins.refund_table(found, margins.PAID), hide_index=True)

st.header("Find out first")
st.markdown(views.as_list(decision.TO_FIND_OUT))

st.header("What would change this recommendation")
st.markdown(views.as_list(decision.WHAT_WOULD_CHANGE_IT))

st.header("What it assumes, and what it cannot show")
st.markdown("**The projections assume that:**\n" + views.as_list(margins.ASSUMED))
st.markdown("**It cannot show:**\n" + views.as_list(decision.NOT_SHOWN))
st.caption(margins.RANGES)
with st.container(horizontal=True):
    st.page_link(
        "app_pages/cities.py", label="Each city in detail", icon=":material/location_city:"
    )
    st.page_link("app_pages/experiment.py", label="The experiment", icon=":material/science:")
