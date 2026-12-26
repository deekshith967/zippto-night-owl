"""What the dashboard pages say: numbers become words here, and no page formats its own.

Nothing here uses Streamlit, so every text can be tested without a browser. The Overview and
the official answers read the saved results. Only the Explore page uses the filters.
"""

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from nightowl import (
    approved,
    dashboard_decision,
    dashboard_margins,
    dashboard_quality,
    saved_checks,
    saved_details,
    saved_ranges,
)
from nightowl.config import HOUR_BANDS
from nightowl.dashboard import (
    ALL_BEFORE_STORE_COST,
    ALL_CITIES,
    ALL_HOURS,
    CITIES,
    DAY,
    DAY_BEFORE_STORE_COST,
    DAY_HOURS,
    EVERYONE,
    METRICS,
    NIGHT,
    NIGHT_HOURS,
    NO_ORDERS,
    NO_SINGLE_WEEKS,
    NO_STORE_REPEAT,
    NOT_LAUNCHED,
    SHARED_STORE_COST,
    SHOWN,
    TOO_FEW,
    Choice,
    Result,
    Tables,
    explore,
    explore_store,
    read_tables,
)
from nightowl.dashboard_experiment import Experiment, aloud, every_text, read_experiment
from nightowl.dashboard_margins import Margins, read_margins
from nightowl.manifest import MANIFEST_FILE, query_path, text
from nightowl.model import EXPERIMENT_GROUPS
from nightowl.review import count, percent, rupees, whole_rupees

DASHBOARD_FILE, ANSWERS_FILE, EXPERIMENT_FILE = "dashboard.json", "answers.json", "experiment.json"
DECISION_FILE, ECONOMICS_FILE = "fee_decision.json", "unit_economics.json"
REPORTS = (DASHBOARD_FILE, ANSWERS_FILE, EXPERIMENT_FILE, DECISION_FILE, ECONOMICS_FILE)
CSV_FILE = "answers.csv"
# No page shows these three, but they are results of the same run and approved together.
NOT_SHOWN = ("eda.json", "reconciliation.md", "answers_with_queries.md")
# Everything that `load` reads. The manifest says which run each of the others comes from.
FILES = (*REPORTS, CSV_FILE, MANIFEST_FILE, *NOT_SHOWN)

CITY_NAMES = {ALL_CITIES: "All cities", **{city: city for city in CITIES}}
GROUP_NAMES = {EVERYONE: "Everyone", "free_delivery": "Free night delivery", "control": "₹25 fee"}
HOUR_NAMES = {
    ALL_HOURS: "All hours",
    NIGHT: "Night, 00:00 to 03:59",
    DAY: "Day, 04:00 to 23:59",
    **{
        band: f"{HOUR_BANDS[band][0]:02d}:00 to {HOUR_BANDS[band][1]:02d}:59"
        for band in (*NIGHT_HOURS, *DAY_HOURS)
    },
}

# Instead of a number. None of them can be mistaken for zero.
HIDDEN, UNKNOWN, NOT_SPLIT = "Hidden", "Unknown", "Not split"
NOT_CALCULATED, NONE, BEFORE_LAUNCH = "Not calculated", "No orders", "Not launched"
MEANINGS = {
    HIDDEN: "We know the value, but it could say something about a small group of customers.",
    UNKNOWN: "The data cannot tell. Day store costs are not in the data. That is not zero.",
    NOT_SPLIT: "Both experiment groups share the night stores, so neither has a cost of its own.",
    NOT_CALCULATED: "Repeat rates are not worked out for single stores.",
    NONE: "No delivered order matches the filters.",
    BEFORE_LAUNCH: "Night delivery started in week 9.",
}

WEEKLY_RATES = (
    "Each week counts only the orders of that week, so these repeat rates are usually lower than "
    "the rate for all the weeks together. They cannot be averaged."
)

BY_CITY, BY_HOURS, BY_GROUP, BY_STORE = "City", "Hours", "Experiment group", "Store"
COMPARISONS = (BY_CITY, BY_HOURS, BY_GROUP, BY_STORE)


# --- Reading the saved results ---------------------------------------------------------------


@dataclass(frozen=True)
class Saved:
    """Everything the app reads. The answers and the experiment never meet the filters."""

    tables: Tables
    answers: dict[int, dict[str, Any]]
    experiment: Experiment
    margins: Margins
    answers_csv: bytes
    queries: dict[int, str]


def load(output_dir: Path) -> Saved:
    """The saved results, if they are complete, belong together and agree with each other.

    Anything else raises an error, and then no page shows a number.
    """
    files = {name: (output_dir / name).read_bytes() for name in FILES}  # each one only once
    reports = {name: json.loads(files[name]) for name in REPORTS}
    tables = read_tables(reports[DASHBOARD_FILE])
    for name, report in reports.items():
        if report.get("status") != "passed":
            raise ValueError(f"{name} is not from a run that passed")
    if len({report["input_sha256"] for report in reports.values()}) != 1:
        raise ValueError("the result files come from different orders: run the pipeline again")
    answers = {entry["question_number"]: entry for entry in reports[ANSWERS_FILE]["answers"]}
    if list(answers) != list(range(1, 13)):
        raise ValueError(f"{ANSWERS_FILE} does not hold the 12 answers")
    if not all(entry["results"] for entry in answers.values()):
        raise ValueError(f"{ANSWERS_FILE} holds an answer without its numbers")
    # The download is written from the answers, so nothing else in the CSV file can reach it.
    csv = _answers_csv(answers)
    if files[CSV_FILE].replace(b"\r\n", b"\n") != csv:
        raise ValueError(f"{CSV_FILE} and {ANSWERS_FILE} hold different answers")
    queries = {number: text(query_path(number)) for number in answers}
    effects, decision = (reports[name]["tables"] for name in (EXPERIMENT_FILE, DECISION_FILE))
    experiment = read_experiment(effects, decision)
    saved_checks.check_origin(files, queries)
    saved_checks.check_tables(tables)
    saved_checks.check_answers(answers)
    saved_checks.check_agreement(tables, answers, effects, decision)
    economics = reports[ECONOMICS_FILE]
    saved_checks.check_economics(tables, answers, economics["tables"], effects, decision)
    saved_ranges.check_ranges(effects, decision)
    saved_details.check_details(tables, answers, economics["tables"])
    lists = (EXPERIMENT_FILE, DECISION_FILE, ECONOMICS_FILE)
    saved_details.check_once({name: reports[name]["tables"] for name in lists})
    margins = read_margins(economics, effects, decision)
    saved_checks.check_words(tables, answers, experiment)
    dashboard_margins.check_words(margins)
    dashboard_decision.check_words(margins, experiment)
    dashboard_quality.check_words(tables)
    saved = Saved(tables, answers, experiment, margins, csv, queries)
    _build_every_fixed_text(saved)
    # Last, because the checks above say what is wrong and this one only that something is.
    approved.check_approved(files, output_dir)
    return saved


def _build_every_fixed_text(saved: Saved) -> None:
    """A missing figure stops here, with a message, and not halfway down a page."""
    night_result(saved.answers)
    night_and_day(saved.answers)
    city_margins(saved.answers)
    answers_table(saved.answers)
    for entry in saved.answers.values():
        supporting_numbers(entry)
    as_table(by_week(saved.tables, Choice()), "Week")
    every_text(saved.experiment)
    dashboard_margins.every_text(saved.margins)
    dashboard_decision.advice(saved.margins, saved.experiment)
    dashboard_quality.every_text(saved.tables)


def _answers_csv(answers: dict[int, dict[str, Any]]) -> bytes:
    """The answers as in the CSV file of the pipeline: everything but the supporting numbers."""
    table = pd.DataFrame(answers.values()).drop(columns="results")
    return table.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")


# --- One result in words ---------------------------------------------------------------------


@dataclass(frozen=True)
class Tile:
    """One metric on the page: its value, how it is worked out, and why it may be missing."""

    label: str
    value: str
    working: str
    note: str = ""


def tiles(result: Result) -> list[Tile]:
    return [
        Tile(metric.name, value_text(name, result), _working(name, result), _note(name, result))
        for name, metric in METRICS.items()
    ]


def value_text(name: str, result: Result) -> str:
    """One metric of one result, or the word that stands for a missing one."""
    if result.status != SHOWN:
        return {NO_ORDERS: NONE, NOT_LAUNCHED: BEFORE_LAUNCH}.get(result.status, HIDDEN)
    value = getattr(result, name)
    if value is None and name == "repeat_rate_pct":
        return NOT_CALCULATED if result.repeat_note == NO_STORE_REPEAT else HIDDEN
    if value is None:
        unknown = result.margin_basis in (DAY_BEFORE_STORE_COST, ALL_BEFORE_STORE_COST)
        return UNKNOWN if unknown else NOT_SPLIT
    if name == "repeat_rate_pct":
        return repeat_text(value)
    write = {"orders": count, "gmv": whole_rupees, "on_time_pct": percent}
    return write.get(name, rupees)(value)


def unit(name: str) -> str:
    """What the scale of a chart counts. The full name of the metric stands above the chart."""
    units = {"orders": "Orders", "gmv": "₹", "on_time_pct": "%", "repeat_rate_pct": "%"}
    return units.get(name, "₹ per order")


def repeat_text(rate: float) -> str:
    """As saved: one decimal, or a whole percent without decimals for fewer customers."""
    return f"{rate:g}%"


def _working(name: str, result: Result) -> str:
    """The two numbers behind a ratio. Numbers of customers are never given."""
    if name == "repeat_rate_pct":
        return "Customers with 2 or more of these orders ÷ customers with 1 or more"
    if name == "orders":
        return "Without duplicates, test orders and cancelled orders"
    if name == "gmv":
        return "Before discounts and refunds"
    top = {
        "gmv_per_order": result.gmv,
        "direct_contribution_per_order": result.direct_contribution,
        "margin_per_order": result.margin,
        "on_time_pct": result.on_time_orders,
    }[name]
    if top is None:
        return ""
    write = count if name == "on_time_pct" else whole_rupees
    return f"{write(top)} ÷ {count(result.orders)} orders"


def _note(name: str, result: Result) -> str:
    notes = {"margin_per_order": result.margin_basis, "repeat_rate_pct": result.repeat_note}
    return notes.get(name, "")


def describe(choice: Choice, without: str = "") -> str:
    """The filters as one line, so that a screenshot says what it shows.

    `without` is a comparison, such as "City": that filter does not apply to it.
    """
    weeks = f"weeks {choice.first_week} to {choice.last_week}"
    if choice.first_week == choice.last_week:
        weeks = f"week {choice.first_week}"
    parts = {
        BY_CITY: CITY_NAMES[choice.city],
        BY_HOURS: HOUR_NAMES[choice.hours],
        "Weeks": weeks,
        BY_GROUP: GROUP_NAMES[choice.group],
    }
    return " · ".join(text for name, text in parts.items() if name != without)


# --- Several results side by side ------------------------------------------------------------

Named = list[tuple[str, Result]]


def compare(tables: Tables, choice: Choice, by: str) -> Named:
    """The same filters for each city, hour band, group or store."""
    if by == BY_CITY:
        return [(city, explore(tables, _with(choice, city=city))) for city in CITIES]
    if by == BY_HOURS:
        return [
            (HOUR_NAMES[band], explore(tables, _with(choice, hours=band)))
            for band in bands_beside(choice.hours)
        ]
    if by == BY_GROUP:
        return [
            (GROUP_NAMES[group], explore(tables, _with(choice, group=group)))
            for group in EXPERIMENT_GROUPS
        ]
    return [
        (f"{city} {store_id}", explore_store(tables, choice, store_id))
        for city, store_id in stores_of(tables, choice)
    ]


def _with(choice: Choice, **changes: str | int) -> Choice:
    return Choice(**{**choice.__dict__, **changes})


def bands_beside(hours: str) -> tuple[str, ...]:
    """The single bands within a choice of hours. For one band, the others of its period."""
    if hours == ALL_HOURS:
        return (*NIGHT_HOURS, *DAY_HOURS)
    return NIGHT_HOURS if hours == NIGHT or hours in NIGHT_HOURS else DAY_HOURS


def stores_of(tables: Tables, choice: Choice) -> list[tuple[str, str]]:
    """City and ID of each store that is open in the chosen hours."""
    # Only the stores that open at night have a night store cost.
    source = tables["store_costs" if choice.hours == NIGHT else "stores"]
    stores = source[["city", "store_id"]].drop_duplicates()
    if choice.city != ALL_CITIES:
        stores = stores[stores["city"] == choice.city]
    return sorted(stores.itertuples(index=False, name=None))


def by_week(
    tables: Tables, choice: Choice, store_id: str | None = None
) -> list[tuple[int, Result]]:
    """Each week of the choice alone. Other weeks would not help where one week is too few."""
    found = []
    for week in range(choice.first_week, choice.last_week + 1):
        one_week = _with(choice, first_week=week, last_week=week)
        if store_id:
            result = explore_store(tables, one_week, store_id)
        else:
            result = explore(tables, one_week)
        found.append((week, Result(NO_SINGLE_WEEKS) if result.status == TOO_FEW else result))
    return found


def as_table(rows: list[tuple[Any, Result]], first_column: str) -> pd.DataFrame:
    """Every metric of every row, in words."""
    return pd.DataFrame(
        [
            {
                first_column: str(name),
                **{metric.name: value_text(key, result) for key, metric in METRICS.items()},
            }
            for name, result in rows
        ]
    )


def reasons(rows: list[tuple[Any, Result]], metric: str) -> list[str]:
    """Why values of one metric are missing, or how they were reached. Each reason once."""
    found = []
    for _, result in rows:
        reason = _note(metric, result) if result.status == SHOWN else result.status
        missing = getattr(result, metric) is None
        found.append(f"{value_text(metric, result)}: {reason}" if missing else reason)
    return [reason for reason in dict.fromkeys(found) if reason]


def table_note(rows: list[tuple[Any, Result]]) -> str:
    """A table with every metric also holds shared store costs, whatever metric is chosen."""
    shared = any(result.margin_basis == SHARED_STORE_COST for _, result in rows)
    return SHARED_STORE_COST if shared else ""


def week_note(rows: list[tuple[Any, Result]]) -> str:
    """Beside the rate of all weeks, the rates of single weeks would look like a mistake."""
    shown = any(result.repeat_rate_pct is not None for _, result in rows)
    return WEEKLY_RATES if shown else ""


def spoken(rows: list[tuple[Any, Result]], metric: str) -> str:
    """Every value of a chart in one sentence, for a screen reader."""
    values = ", ".join(f"{name} {value_text(metric, result)}" for name, result in rows)
    return aloud(f"{METRICS[metric].name}: {values}")


# --- The Overview: fixed, from the official answers and the approved experiment ----------------


@dataclass(frozen=True)
class Night:
    """The result of all night orders since launch, from the answers to questions 3 and 6."""

    orders: int
    share_pct: float
    contribution: float
    store_cost: float
    after_refunds: float  # per order, if all refunded value is lost as well

    @property
    def result(self) -> float:
        return self.contribution - self.store_cost

    def per_order(self, total: float) -> float:
        return total / self.orders


def night_result(answers: dict[int, dict[str, Any]]) -> Night:
    share = answers[3]["results"][0]
    margin = period_rows(answers, 6)[NIGHT]
    return Night(
        orders=margin["orders"],
        share_pct=share["night_share_pct"],
        contribution=margin["contribution_before_store_cost"],
        store_cost=margin["night_store_cost"],
        after_refunds=margin["after_100pct_refunds_per_order"],
    )


def period_rows(answers: dict[int, dict[str, Any]], question: int) -> dict[str, dict[str, Any]]:
    """The night row and the day row of one official answer."""
    return {row["period"]: row for row in answers[question]["results"]}


def night_and_day(answers: dict[int, dict[str, Any]]) -> pd.DataFrame:
    """Night beside day, all from the official answers."""
    value, on_time, margin, refunds = (period_rows(answers, n) for n in (4, 5, 6, 9))

    def both(write: Callable, rows: dict[str, dict[str, Any]], column: str) -> list[str]:
        return [write(rows[period][column]) for period in (NIGHT, DAY)]

    before = [
        rupees(margin[period]["contribution_before_store_cost"] / margin[period]["orders"])
        for period in (NIGHT, DAY)
    ]
    rows = [
        ("Delivered orders", *both(count, value, "orders")),
        ("GMV (value before discounts and refunds)", *both(whole_rupees, value, "gmv")),
        ("Average order value", *both(rupees, value, "average_order_value")),
        ("Direct contribution per order, before store costs", *before),
        (
            "Contribution per order after night store cost",
            rupees(margin[NIGHT]["margin_per_order"]),
            UNKNOWN,
        ),
        ("Delivered within the promised minutes", *both(percent, on_time, "on_time_pct")),
        ("Refunded value, % of GMV", *both(percent, refunds, "refund_rate_pct")),
    ]
    return pd.DataFrame(rows, columns=["Measure", "Night", "Day"])


def city_margins(answers: dict[int, dict[str, Any]]) -> list[tuple[str, float]]:
    """Contribution per night order after store cost, best city first."""
    rows = [(row["city"], row["margin_per_order"]) for row in answers[7]["results"]]
    return sorted(rows, key=lambda row: -row[1])


def as_list(points: list[str]) -> str:
    """Sentences as a list in Markdown."""
    return "\n".join(f"- {point}" for point in points)


# --- The official answers --------------------------------------------------------------------

CUSTOMER_COUNTS = ["night_customers", "repeat_customers"]
# Where a readable name cannot be made from the name of the column.
COLUMN_NAMES = {
    "gmv": "GMV",
    "net_gmv": "Net GMV",
    "utc_rows": "UTC rows",
    "different_order_ids": "Different order IDs",
    "after_22pct_refunds_per_order": "Margin per order, minus 22% of refunds",
    "after_100pct_refunds_per_order": "Margin per order, minus all refunds",
}


def answers_table(answers: dict[int, dict[str, Any]]) -> pd.DataFrame:
    """All 12 at a glance, word for word."""
    return pd.DataFrame(
        [
            (number, plain(entry["question"]), not_a_list(entry["answer"]))
            for number, entry in answers.items()
        ],
        columns=["No.", "Question", "Official answer"],
    )


def plain(text: str) -> str:
    """Without Markdown's bold marks, for places that show them as stars."""
    return text.replace("**", "")


def not_a_list(text: str) -> str:
    """Markdown would turn an answer that starts with "1. " into a list."""
    return re.sub(r"^(\d+)\.(?=\s)", r"\1\\.", text)


def supporting_numbers(entry: dict[str, Any]) -> pd.DataFrame:
    """The results behind one answer, with readable names and rounded numbers.

    Without the numbers of customers behind the repeat rate: the pages never give them.
    """
    table = pd.DataFrame(entry["results"]).drop(columns=CUSTOMER_COUNTS, errors="ignore")
    return pd.DataFrame(
        {
            COLUMN_NAMES.get(name, name.replace("_pct", " %").replace("_", " ").capitalize()): [
                _cell(name, value) for value in table[name]
            ]
            for name in table
        }
    )


def _cell(name: str, value: str | float | None) -> str:
    if pd.isna(value):
        return UNKNOWN  # only the day store cost, which the data does not have
    if isinstance(value, str):
        return value
    if name.endswith("_pct"):
        return percent(value)
    if name.endswith("orders_per_user"):
        return f"{value:.4f}"
    # Counts are grouped as in the official answers, such as 316,981.
    return rupees(value) if isinstance(value, float) else f"{value:,}"


def definitions() -> pd.DataFrame:
    """The top and the bottom number of every metric on the Explore page."""
    return pd.DataFrame(
        [(metric.name, metric.numerator, metric.denominator) for metric in METRICS.values()],
        columns=["Metric", "Top number", "Divided by"],
    )
