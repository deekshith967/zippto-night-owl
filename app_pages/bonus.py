"""The saved results of the bonuses, read once. The approved results are checked first."""

import logging

import streamlit as st

from app_pages.saved import saved
from nightowl import bonus
from nightowl.dashboard_bonus import Tables


@st.cache_resource(show_spinner="Reading the results", max_entries=1)
def _load(changed: tuple[int, ...]) -> dict[str, Tables]:
    return bonus.load(bonus.BONUS_DIR)


def bonus_results(name: str) -> Tables:
    """The tables of one bonus, or a message and no page if a file is not the reviewed one."""
    saved()
    try:
        files = [bonus.BONUS_DIR / file for file in bonus.SAVED]
        return _load(tuple(path.stat().st_mtime_ns for path in files))[name]
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("the results of the bonuses cannot be read")
        st.error(
            "The results of this page are missing or were changed, so it is not shown. All other "
            "pages work. The console gives the reason.",
            icon=":material/error:",
        )
        st.stop()
