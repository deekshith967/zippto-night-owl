"""Overview: the fixed results in the order in which somebody would ask for them."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_charts as charts
from nightowl import dashboard_decision as decision
from nightowl import dashboard_experiment as fee
from nightowl import dashboard_margins as margins
from nightowl import dashboard_views as views
from nightowl.dashboard import Choice
from nightowl.review import BENGALURU, LIMITS, count, percent, rupees, whole_rupees

results = saved()
night = views.night_result(results.answers)
before, cost, after = (
    night.per_order(x) for x in (night.contribution, night.store_cost, night.result)
)

st.title("Does night delivery pay for itself?")
st.header(f"No. It lost {whole_rupees(-night.result)} in its first eight weeks.")
st.markdown(
    f"A night order earned **{rupees(before)}** after rider and packaging, but the night stores "
    f"cost **{rupees(cost)}** per order. So each night order **lost {rupees(-after)}**. "
    "Whether closing would save as much depends above all on how much of the store cost can "
    "really be avoided. The data does not show that."
)
st.markdown(decision.AT_A_GLANCE)
st.caption(
    "Weeks 9 to 16, 28 September to 22 November 2026. Night is 00:00 to 03:59. These figures "
    "are fixed and match the official answers."
)
with st.container(horizontal=True):
    st.page_link(
        "app_pages/decision.py", label="The recommendation and its reasons", icon=":material/gavel:"
    )
    st.page_link(
        "app_pages/explore.py", label="Explore and drill down to a store", icon=":material/tune:"
    )
    st.page_link(
        "app_pages/answers.py", label="See the 12 official answers", icon=":material/task_alt:"
    )

with st.container(horizontal=True):
    st.metric("Night orders", count(night.orders), border=True)
    st.metric("Night share of all orders since launch", percent(night.share_pct), border=True)
    st.metric("Contribution per order, before store costs", rupees(before), border=True)
    st.metric("Contribution per order, after night store cost", rupees(after), border=True)

st.header("Why nights lose money")
st.plotly_chart(
    charts.steps(
        ["Direct contribution<br>(before store costs)", "Night store cost"],
        [before, -cost],
        [rupees(before), rupees(-cost), rupees(after)],
        "What is left<br>(after store cost)",
    ),
    config=charts.CONFIG,
    alt=fee.aloud(
        f"Per night order: {rupees(before)} earned, {rupees(cost)} store cost, {rupees(after)} left"
    ),
)
st.markdown(
    "- **Direct contribution** is what an order earns before any store cost: 22% of the order "
    "value after discounts, plus the delivery fee, minus rider and packaging.\n"
    "- **Night store cost** is ₹2,300 for every night store on every night, however many orders "
    "come in. More orders per store would spread it further.\n"
    "- **Refunds are not deducted,** as in the official answer. If Zippto bore all of them, a "
    f"night order would lose {rupees(-night.after_refunds)}.\n"
    + views.as_list([margins.rider_point(results.margins), margins.waived_point(results.margins)])
)
st.page_link(
    "app_pages/economics.py", label="Every step, and day orders", icon=":material/payments:"
)

st.header("Gurugram and Hyderabad lose the most per order")
cities = views.city_margins(results.answers)
st.plotly_chart(
    charts.bars(
        [city for city, _ in cities],
        [margin for _, margin in cities],
        [rupees(margin) for _, margin in cities],
        [charts.NIGHT] * len(cities),
    ),
    config=charts.CONFIG,
    alt=fee.aloud(
        "After night store cost, per order: "
        + ", ".join(f"{city} {rupees(margin)}" for city, margin in cities)
    ),
)
st.caption("Contribution per night order after night store cost.")
st.markdown(
    f"- {BENGALURU} {margins.bengaluru_trend(results.margins)}\n- {results.answers[7]['note']}"
)
st.table(margins.city_steps(results.margins), hide_index=True)
st.markdown(margins.CITY_LOSSES)

st.subheader("Hour by hour, no city covers its share of the store cost")
st.warning(margins.HOURLY_WARNING, icon=":material/warning:")
st.table(margins.by_hour(results.margins, margins.AFTER), hide_index=True)
st.markdown(margins.HOURLY_LOSSES)

st.header("The result at each fee")
st.table(margins.fee_table(results.margins), hide_index=True)
st.caption(margins.FEE_CAPTION)
st.markdown(
    views.as_list(
        [
            margins.PROJECTION,
            margins.NOT_BY_CITY,
            margins.bengaluru_point(results.margins),
            margins.EARNS_MEANS,
            margins.adding_up_point(results.margins),
        ]
    )
)
st.page_link(
    "app_pages/cities.py", label="Refunds, ranges and assumptions", icon=":material/location_city:"
)

st.header("The loss from week to week")
weeks = views.by_week(results.tables, Choice())
st.plotly_chart(
    charts.weekly(
        [week for week, _ in weeks],
        [week.margin_per_order for _, week in weeks],
        [rupees(week.margin_per_order) for _, week in weeks],
        charts.NIGHT,
        "₹ per night order",
    ),
    config=charts.CONFIG,
    alt=views.spoken([(f"week {week}", result) for week, result in weeks], "margin_per_order"),
)
st.caption("All cities, contribution per night order after night store cost.")
with st.expander("All metrics of the night orders by week, as a table"):
    st.table(views.as_table(weeks, "Week"), hide_index=True)
    st.caption(views.week_note(weeks))

st.header("Night beside day")
st.table(views.night_and_day(results.answers), hide_index=True)
repeat = results.answers[8]
st.markdown(
    "- **Compare the contributions before store costs only.** The data has no day store cost. It "
    "is unknown, not zero, so nobody can say from this data what a day order finally earns.\n"
    f"- {results.answers[5]['note']}\n"
    f"- **Night customers come back:** {repeat['answer']} of customers with a night order "
    "placed two or more night orders in these eight weeks. About half of all users had "
    "free night delivery then, so this is not the rate at ₹25, and not the rate for free. Eight "
    "weeks are too short to call it a habit."
)

experiment = results.experiment
st.header(fee.MORE_ORDERS_LESS_MONEY)
st.table(fee.measures(experiment), hide_index=True)
st.markdown(views.as_list(fee.measure_points()))

st.subheader(fee.fade_title(experiment))
lifts = fee.lifts(experiment)
lift_texts = [fee.lift_text(lift) for _, lift in lifts]
st.plotly_chart(
    charts.weekly(
        [week for week, _ in lifts],
        [lift for _, lift in lifts],
        lift_texts,
        charts.NIGHT,
        "% more orders",
        fee.lift_ranges(experiment),
    ),
    config=charts.CONFIG,
    alt=fee.lifts_spoken(experiment),
)
st.caption(fee.lift_caption(experiment))
st.markdown(views.as_list(fee.fade_points(experiment)))

st.subheader("The two groups were not quite alike before the launch")
st.markdown(views.as_list(fee.balance_points(experiment)))
st.page_link(
    "app_pages/experiment.py",
    label="Why more orders earned less",
    icon=":material/science:",
)

st.header("What these figures cannot tell")
st.markdown(views.as_list(LIMITS))
st.caption(
    "The last point is about hours, cities and customers. In the experiment, users were split at "
    "random, so it can say more about causes."
)
