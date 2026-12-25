"""The saved results, read once and shared by all pages."""

import logging

import streamlit as st

from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR
from nightowl.manifest import query_path


@st.cache_resource(show_spinner="Reading the results", max_entries=1)
def _load(changed: tuple[int, ...]) -> views.Saved:
    """`changed` holds the times at which the files changed, so that new files are read."""
    return views.load(OUTPUT_DIR)


def saved() -> views.Saved:
    """The results, or a message and no page if they are missing or do not fit together."""
    try:
        files = [OUTPUT_DIR / name for name in views.FILES]
        files += [query_path(number) for number in range(1, 13)]
        return _load(tuple(path.stat().st_mtime_ns for path in files))
    except Exception:  # noqa: BLE001
        # Whatever is wrong with the files: no result is better than a wrong one.
        # The reason is for the console. The browser gets a message without paths.
        logging.getLogger(__name__).exception("the saved results cannot be read")
        st.error(
            "The saved results are missing or do not fit together. Run "
            "`python -m nightowl.pipeline` with `clean`, `economics`, `answers`, `experiment`, "
            "`decision` and `dashboard`, in this order.",
            icon=":material/error:",
        )
        st.stop()
