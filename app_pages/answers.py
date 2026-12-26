"""The 12 official answers, word for word as they were approved. There are no filters here."""

import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_views as views

results = saved()
answers = results.answers

st.title("The 12 official answers")
st.caption(
    "These answers are fixed. The filters on the Explore page do not change them. Python and SQL "
    "calculated each one separately, and both agree. Counts are written as 316,981 here, and as "
    "3,16,981 on the other pages."
)
st.header("All answers")
st.table(views.answers_table(answers), hide_index=True)
st.download_button(
    "Download the answers (CSV)",
    results.answers_csv,
    "zippto_night_owl_answers.csv",
    "text/csv",
    icon=":material/download:",
    on_click="ignore",
)

st.header("One by one")
for number, entry in answers.items():
    with st.container(border=True):
        st.subheader(f"Question {number}", anchor=f"question-{number}")
        st.markdown(entry["question"])
        st.markdown(f"#### {entry['answer']}")
        st.caption(f"Unit: {entry['unit']}")
        st.markdown(f"**How it is counted.** {entry['definition']}")
        if entry["note"]:
            st.markdown(f"**Good to know.** {entry['note']}")
        if entry["alternative_interpretation"]:
            st.markdown(f"**If read differently.** {entry['alternative_interpretation']}")
        with st.expander(f"Numbers and SQL for question {number}"):
            st.table(views.supporting_numbers(entry), hide_index=True)
            if number == 8:
                st.caption("The numbers of customers are left out to protect their privacy.")
            # Without colours: some of those for SQL are too pale to read on white.
            st.code(results.queries[number], None)
