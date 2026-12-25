"""The Zippto Night Owl dashboard. Start it with: streamlit run streamlit_app.py

It reads grouped results from outputs/ and never the orders themselves.
"""

import streamlit as st

page = st.navigation(
    [
        st.Page(
            "app_pages/overview.py", title="Overview", icon=":material/insights:", default=True
        ),
        st.Page("app_pages/explore.py", title="Explore", icon=":material/tune:"),
        st.Page("app_pages/answers.py", title="Official answers", icon=":material/task_alt:"),
    ],
    position="top",
)
st.set_page_config(
    page_title=f"{page.title} · Zippto Night Owl", page_icon=":material/bedtime:", layout="wide"
)
page.run()

st.divider()
st.caption(
    "Zippto Night Owl. Competition dataset v1.1, 3 August to 22 November 2026, times in IST. "
    "Grouped results only: no page shows a single order or customer."
)
