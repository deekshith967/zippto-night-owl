"""AI judgment: where AI helped, who checked what, where it was wrong, and what stays open.

The rows on mistakes are taken from docs/ai_log.md. The number is the number of the entry there.
The written version is docs/reports/2026-12-27-ai-judgment.md.
"""

import pandas as pd
import streamlit as st

from app_pages.saved import saved
from nightowl import dashboard_views as views

HELPED = [
    (
        "**Data exploration and cleaning**",
        "Found the problems in the raw orders: times in UTC, duplicate rows, other spellings of "
        "the cities, test orders and refund rows. The Data quality page counts them",
    ),
    (
        "**SQL and Python**",
        "Wrote the calculations, a second calculation in SQL, and one query for each of the 12 "
        "official questions",
    ),
    (
        "**Debugging**",
        "Reproduced a fault that the owner had asked about: two commands running at once could "
        "delete each other's results (entry 39)",
    ),
    (
        "**Experiment analysis**",
        "Wrote the plan, compared the groups before the launch, and calculated the effects with "
        "their 95% ranges",
    ),
    (
        "**Dashboard and documents**",
        "Built these pages and the rules that hide small groups. Wrote the reports and drafted "
        "the recommendation",
    ),
]
CHECKS = [
    (
        "**Human review**",
        "The project owner",
        "Approved the definitions, which the AI proposed, and accepted the "
        "phases before these pages. Questioned reasoning and wording: five examples are below.",
        "The log records no result that the owner recalculated. It does not say that a person "
        "checked every number or every line. Some smaller rules were settled by the AI while "
        "building.",
    ),
    (
        "**Automated tests**",
        "Programs, written by the AI",
        "Run every line of the code, and compare most results of Python with SQL. Separately, the "
        "app stops when saved results do not fit together.",
        "That the rules are right. Tests can also miss errors: see entries 90 and 105 below.",
    ),
    (
        "**Independent reviewer checks**",
        "Other AI agents, which did not write the code and did not change the project files",
        "Read the work, planted errors, and recalculated results from the supplied files.",
        "They are not human. They worked from the same approved rules and share many blind spots "
        "with the AI that wrote the code.",
    ),
]
OWNER = [
    (
        1,
        "The AI proposed to count all refund value as Zippto's loss in the main adjusted figure. "
        "The company keeps a 22% margin, so that is not proven",
        "The official result deducts no refunds. 22% is the main view beside it, and all of it is "
        "a labelled downside",
    ),
    (
        29,
        "The AI's experiment plan said that a limit was fixed before a simulation. It was not",
        "The order of events was corrected. No method or result changed",
    ),
    (
        39,
        "The owner asked what happens if two commands run at once. The AI tried it: one could "
        "delete the result of the other",
        "Only one command can run at a time",
    ),
    (
        42,
        "The AI's audit report listed one planted error both as missed and as caught",
        "The M4 readout now lists the five that got past the tests apart from the four that later "
        "tests noticed",
    ),
    (
        57,
        "The AI proposed 20 customers as the smallest group to show. The owner said that this is "
        "no proof of privacy. The AI then found groups in which only two customers had a discount, "
        "and it could be worked out",
        "Stricter rules, and a check of what can be worked out",
    ),
]
MISTAKES = [
    (
        50,
        "It wrote that nights lose money “under either fee”. That is true for the four cities "
        "together, and it hid that Bengaluru would have covered its night stores at ₹25, before "
        "refunds",
        "The AI's own audit, city by city",
        "A separate result for each city. The approved M4 report was not changed and still has "
        "the sentence",
    ),
    (
        51,
        "Its audit then gave Bengaluru's gain without saying that it becomes a loss if Zippto "
        "bears all refunds",
        "An AI reviewer of the statistics, and adding the refund views",
        "The gain is always shown with both refund views",
    ),
    (
        43,
        "Nine of the 12 official queries did not run from the project alone. They needed a file "
        "that Python makes first, and the report did not say that a judge could not run them",
        "The AI's own audit",
        "Each query now runs from the supplied files, and is tested that way",
    ),
    (
        37,
        "It reported that a separate script had recalculated both joint tests. The script had done "
        "one of the two, and had left out other tables",
        "An AI reviewer of the statistics",
        "The script was extended and run again: 233 figures, none different",
    ),
    (
        11,
        "It reported that the tests noticed all 24 planted errors. The list was its own and too "
        "narrow",
        "AI reviewers, who planted other errors",
        "Each gap got its own test",
    ),
    (
        76,
        "A damaged file could make a command print a customer's order row. The AI had known this "
        "and left it for later",
        "An AI reviewer of the reliability, with a damaged file",
        "All commands use one safe rule for error messages",
    ),
    (
        64,
        "The first page for question 8 showed how many customers are behind the repeat rate. The "
        "project's own privacy rule forbids that",
        "An AI reviewer of the privacy",
        "The two numbers are no longer sent to the browser",
    ),
    (
        82,
        "Its recommendation for Bengaluru said that the advice changes if Zippto bears “most” "
        "refunds. The answer already becomes unclear at about 24%",
        "An AI reviewer of the finances",
        "The limits stand on the Decision page, and the app stops if they no longer fit",
    ),
    (
        88,
        "The first version of this page credited the owner with a finding of the AI, and chose "
        "mistakes that flattered the AI",
        "An AI reviewer, who compared the page with the log",
        "Entries corrected, and more serious mistakes added",
    ),
    (
        90,
        "All tests passed and every line was covered. An AI reviewer then got 30 of 103 planted "
        "errors past the tests",
        "An AI reviewer of the code",
        "More tests, and one check removed that others already covered",
    ),
    (
        72,
        "The Overview gave the gain in night orders for eight weeks together, and not that it had "
        "faded from 36.6% in week 9 to about 0% in week 16",
        "The AI's own audit",
        "The pages show the fade, with its ranges",
    ),
    (
        77,
        "It wrote that the test of the fade was planned before the results were seen. The weekly "
        "figures had already been seen",
        "An AI reviewer who read the plan",
        "The sentence was corrected",
    ),
    (
        98,
        "It gave as a limit that the app cannot tell whether a 95% range is as wide as it should "
        "be. It can, because the standard error is saved beside almost every range",
        "The AI's own test, not the reviewers",
        "The app checks how wide the ranges are, those of the weekly gain only roughly",
    ),
    (
        105,
        "With every line of code tested, 2,174 of 4,303 errors that it planted in the result files "
        "still got past the app. 63 of them changed a page",
        "The AI's own test, not the reviewers",
        "More checks stopped all but 1,696. Now every file must be the approved one, and none "
        "gets past",
    ),
]
OPEN = [
    "**Whether the rules are right.** Everything rests on the approved definitions, such as a 22% "
    "margin and one store cost for all. If one is wrong, every check can still pass.",
    "**Whether the supplied data is true.** The checks only show that it was handled by the rules.",
    "**That the saved files were right when they were approved.** The app refuses every file that "
    "was changed since. That comparison cannot find an error that was already there. Without it, "
    "the other checks missed 1,696 of the 4,303 planted errors.",
    "**What launching night delivery changed.** The experiment compares two fees, not nights with "
    "no nights.",
    "**What the fee does in one city,** or what another fee than ₹0 or ₹25 would do.",
    "**Who bears refunds, what a store costs in the day, and which store costs can be avoided.** "
    "None of it is in the data.",
    "**Whether the recommendation is right.** The AI drafted it. It is a judgement built on the "
    "results, and the decision belongs to people.",
    "**Whether the 12 answers match those of the organisers.** Their solution is not public, so "
    "nothing here was compared with it.",
]

saved()  # like every page: no text about results that do not fit together
st.title("How AI was used, and where it was wrong")
st.markdown(
    "An AI, Claude Opus 5.6 in Claude Code, proposed the definitions, wrote the code, the SQL, the "
    "tests and the texts, and drafted the recommendation. The project owner approved the "
    "definitions and the phases. This page says who checked what, and what nobody could check."
)

st.header("Where AI helped")
st.table(pd.DataFrame(HELPED, columns=["Work", "What the AI did here"]), hide_index=True)

st.header("Three kinds of checks, which are not the same")
st.table(
    pd.DataFrame(CHECKS, columns=["Check", "By", "What it did", "What it does not show"]),
    hide_index=True,
)

st.header("What the project owner challenged")
st.table(
    pd.DataFrame(OWNER, columns=["Log entry", "What was wrong", "What changed"]), hide_index=True
)

st.header("What the AI got wrong")
st.markdown(
    "These are some of the mistakes that could have misled a reader most. According to the log, "
    "none of its mistakes changed a figure in the 12 official answers."
)
st.table(
    pd.DataFrame(MISTAKES, columns=["Log entry", "Mistake", "Found by", "What changed"]),
    hide_index=True,
)
st.caption(
    "The full log, with every recorded mistake and the advice that was not followed, is in the "
    "project files: docs/ai_log.md."
)

st.header("What AI did not establish")
st.markdown(views.as_list(OPEN))
