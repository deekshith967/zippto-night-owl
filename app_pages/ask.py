"""Bonus 3: Ask the Data. Built-in rules, no AI and no SQL. The rules are in nightowl/ask.py."""

import streamlit as st

from app_pages.saved import saved
from nightowl import ask
from nightowl import dashboard_views as views

KEPT = 8  # questions that stay on the page
PAGES = {
    ask.FORECAST: ("app_pages/forecast.py", "The four-week forecast"),
    ask.HABIT: ("app_pages/habit.py", "Night users and day orders"),
    ask.ADVICE: ("app_pages/decision.py", "What we recommend"),
}

results = saved()
asked: list[str] = st.session_state.setdefault("asked", [])


def add(question: str) -> None:
    st.session_state["asked"] = [*st.session_state["asked"], question][-KEPT:]


def clear() -> None:
    st.session_state["asked"] = []


def show(answer: ask.Reply) -> None:
    if answer.spec is None:
        st.markdown(f"**No answer.** {answer.text}")
        return
    st.markdown(f"**{answer.text}**")
    if answer.understood:
        st.caption(f"Understood as: {answer.understood}")
    if answer.table is not None:
        st.table(answer.table, hide_index=True)
    if answer.notes:
        st.markdown(views.as_list(answer.notes))
    if answer.page:
        page, label = PAGES[answer.page]
        st.page_link(page, label=label, icon=":material/arrow_forward:")


st.title("Ask the data")
st.markdown(
    "Ask in English about orders, GMV, average order value, margin, on-time rate or repeat rate. "
    "Add a city, night or day, weeks or the fee group, or compare with “by city”. Then follow up, "
    "such as “and in Mumbai?”."
)
st.header("Your questions")
if typed := st.chat_input("Your question", max_chars=ask.LONGEST):
    add(typed)
    asked = st.session_state["asked"]
if not asked:
    st.caption("Nothing asked yet. Type a question, or try one of these.")
last = None
for question in asked:
    with st.chat_message("user"):
        st.text(question)  # plain text: nothing typed can become a link or a picture
    answer = ask.reply(question, results, last)
    last = answer.spec or last
    with st.chat_message("assistant"):
        show(answer)
if asked:
    st.button("Clear the questions", on_click=clear, icon=":material/delete:")

st.subheader("Examples")
for example in ask.EXAMPLES:
    st.button(example, on_click=add, args=(example,))

st.header("How it answers")
st.markdown(
    views.as_list(
        [
            "**No AI and no SQL.** Fixed rules turn the question into the filters of the Explore "
            "page. The figure comes from the same saved results.",
            "**It refuses what it does not understand,** and names the words. It never guesses "
            "from the rest of a question.",
            "**Each answer says how the question was understood.** Without a period it uses weeks "
            "9 to 16, since launch. Without “night” or “day”, margin and repeat rate are for "
            "nights, and the rest is for all hours.",
            "**It cannot do everything:** no reasons, no single days, stores or customers, one "
            "figure and one comparison at a time. Refund rate, net GMV and night share exist only "
            "as the official answers.",
        ]
    )
)
