"""The saved results, read once and shared by all pages."""

import logging

import streamlit as st

from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR
from nightowl.manifest import query_path
from nightowl.saved_words import WordsNoLongerFit


@st.cache_resource(show_spinner="Reading the results", max_entries=1)
def _load(changed: tuple[int, ...]) -> views.Saved:
    """`changed` holds the times at which the files changed, so that new files are read."""
    return views.load(OUTPUT_DIR)


def saved() -> views.Saved:
    """The results, or a message and no page if they are not complete, fitting and approved."""
    try:
        files = [OUTPUT_DIR / name for name in views.FILES]
        files += [query_path(number) for number in range(1, 13)]
        return _load(tuple(path.stat().st_mtime_ns for path in files))
    except WordsNoLongerFit:
        # The approved results would give the same message again. Others may have been put there.
        logging.getLogger(__name__).exception("a sentence no longer fits the results")
        st.error(
            "A sentence written on these pages no longer fits the results, so no page is shown. "
            "The console names it. Run `python -m nightowl.approved`. If it names a file that was "
            "changed, get the approved one back. If not, the sentence must be revised.",
            icon=":material/error:",
        )
        st.stop()
    except Exception:  # noqa: BLE001
        # Whatever is wrong with the files: no result is better than a wrong one.
        # The reason is for the console. The browser gets a message without paths.
        logging.getLogger(__name__).exception("the saved results cannot be read")
        st.error(
            "The saved results are not complete, do not fit together or are not the approved ones, "
            "so no page is shown. The console gives the reason. Run `python -m nightowl.approved`: "
            "it names every result file that was changed, is missing or does not belong there. Get "
            "the approved files back, and move any other file out of `outputs`. If it names none, "
            "the console names what else to get back, such as a query in `sql`.",
            icon=":material/error:",
        )
        st.stop()
