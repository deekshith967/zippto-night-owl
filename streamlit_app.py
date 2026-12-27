"""The Zippto Night Owl dashboard. How to start it: README.md

It reads grouped results from outputs/ and never the orders themselves.
"""

from pathlib import Path

import streamlit as st

# Streamlit Community Cloud overrides this line of .streamlit/config.toml. Visitors would then see
# the type of an error and lines of code.
st.set_option("client.showErrorDetails", "none")

# Before the menu: until an icon is set, the browser fetches that of the menu entry from Google.
st.set_page_config(page_icon=Path(__file__).parent / "assets" / "tab_icon.png", layout="wide")

page = st.navigation(
    {
        # Without a name, pages stand in the menu themselves. The others open under theirs.
        "": [
            st.Page(
                "app_pages/overview.py", title="Overview", icon=":material/insights:", default=True
            ),
            st.Page("app_pages/decision.py", title="Decision", icon=":material/gavel:"),
        ],
        "Why": [
            st.Page("app_pages/economics.py", title="Unit economics", icon=":material/payments:"),
            st.Page("app_pages/cities.py", title="Cities and fee", icon=":material/location_city:"),
            st.Page("app_pages/experiment.py", title="Experiment", icon=":material/science:"),
        ],
        "Data": [
            st.Page("app_pages/explore.py", title="Explore", icon=":material/tune:"),
            st.Page("app_pages/answers.py", title="Official answers", icon=":material/task_alt:"),
            st.Page("app_pages/quality.py", title="Data quality", icon=":material/verified:"),
            st.Page("app_pages/ai_judgment.py", title="AI judgment", icon=":material/smart_toy:"),
        ],
        "Bonus": [
            st.Page("app_pages/habit.py", title="Day habit", icon=":material/wb_sunny:"),
            st.Page("app_pages/forecast.py", title="Forecast", icon=":material/trending_up:"),
            st.Page("app_pages/ask.py", title="Ask the data", icon=":material/chat:"),
        ],
    },
    position="top",
)
st.set_page_config(page_title=f"{page.title} · Zippto Night Owl")
page.run()

st.divider()
st.caption(
    "Zippto Night Owl. Competition dataset v1.1, 3 August to 22 November 2026, times in IST. "
    "Grouped results only: no page shows a single order or customer."
)
