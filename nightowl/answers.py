"""The 12 official answers, calculated in Python (Part 2 of the M3 plan).

The unit economics come from the approved M2 tables, so a figure here cannot
differ from the one in the M2 report. sql/q01.sql to q12.sql calculate every
answer again without this code, and answer_checks.py compares the two.

Results stay unrounded. Only the text in the answer table is rounded.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from nightowl.clean import read_orders
from nightowl.config import NIGHT_END_HOUR, ORDER_COLUMNS
from nightowl.metrics import orders_per_user, per, repeat_rate
from nightowl.model import LEDGER_FILE, ModelError, read_groups
from nightowl.review import rupees
from nightowl.unit_economics import Economics, calculate, night_orders, refund_views

AFTER_STORE_COST = "after night store cost"
BEFORE_STORE_COST = "before store costs"
SINCE_LAUNCH = "Orders since 28 September 2026, 00:00 IST."
NIGHT_AND_DAY = "Night is 00:00:00 to 03:59:59 IST; the rest is day."


@dataclass(frozen=True)
class Inputs:
    """Everything the 12 calculations read."""

    raw: pd.DataFrame
    ledger: pd.DataFrame
    groups: pd.DataFrame
    economics: Economics


def load_inputs(raw_dir: Path, data_dir: Path, nights: pd.DatetimeIndex) -> Inputs:
    """Load the files. `calculate` first checks that they are the ones M1 checked."""
    economics = calculate(raw_dir, data_dir, nights)
    groups = read_groups(raw_dir)
    unassigned = ~economics.orders["customer_id"].isin(groups["customer_id"])
    if unassigned.any():
        raise ModelError(f"{unassigned.sum()} order(s) from a customer without an experiment group")
    return Inputs(
        raw=read_orders(raw_dir),
        ledger=pd.read_parquet(data_dir / LEDGER_FILE),
        groups=groups,
        economics=economics,
    )


# --- The 12 calculations ----------------------------------------------------------


def delivered_orders(inputs: Inputs) -> pd.DataFrame:
    """Question 1."""
    return pd.DataFrame({"delivered_orders": [len(inputs.economics.orders)]})


def net_gmv_by_city(inputs: Inputs) -> pd.DataFrame:
    """Question 2, highest first."""
    table = inputs.economics.tables["all_orders_by_city"]
    ranked = _ranked(table, "net_gmv", "city_rank", lowest_first=False)
    return ranked.rename(columns={"refund_amount": "refunds"})[
        ["city_rank", "city", "gmv", "refunds", "net_gmv"]
    ]


def night_share(inputs: Inputs) -> pd.DataFrame:
    """Question 3."""
    table = inputs.economics.tables["period"]
    night = table.loc[table["period"] == "night", "orders"].sum()
    counts = pd.DataFrame({"night_orders": [night], "all_orders": [table["orders"].sum()]})
    return counts.assign(night_share_pct=100 * per(counts["night_orders"], counts["all_orders"]))


def average_order_value(inputs: Inputs) -> pd.DataFrame:
    """Question 4."""
    table = _night_then_day(inputs).rename(columns={"gmv_per_order": "average_order_value"})
    return table[["period", "orders", "gmv", "average_order_value"]]


def on_time(inputs: Inputs) -> pd.DataFrame:
    """Question 5."""
    return _night_then_day(inputs)[["period", "orders", "on_time_orders", "on_time_pct"]]


def margin_per_order(inputs: Inputs) -> pd.DataFrame:
    """Question 6. The data has no day store cost, so that cost is missing, not zero."""
    tables, costs = inputs.economics.tables, inputs.economics.costs
    period = tables["period"]
    day = period[period["period"] == "day"]
    day = day.assign(
        basis=BEFORE_STORE_COST,
        store_cost=float("nan"),
        margin=day["direct_contribution"],
        margin_per_order=day["direct_contribution_per_order"],
    )
    night = tables["night_total"].assign(period="night", basis=AFTER_STORE_COST)
    both = pd.concat([night, refund_views(day, costs)], ignore_index=True)
    names = {
        "period": "period",
        "basis": "basis",
        "orders": "orders",
        "direct_contribution": "contribution_before_store_cost",
        "store_cost": "night_store_cost",
        "margin_per_order": "margin_per_order",
        "margin_after_22pct_refunds_per_order": "after_22pct_refunds_per_order",
        "margin_after_100pct_refunds_per_order": "after_100pct_refunds_per_order",
    }
    return both[list(names)].rename(columns=names)


def night_margin_by_city(inputs: Inputs) -> pd.DataFrame:
    """Question 7, lowest first."""
    table = inputs.economics.tables["night_by_city"]
    ranked = _ranked(table, "margin_per_order", "margin_rank", lowest_first=True)
    return ranked[["margin_rank", "city", "orders", "margin", "margin_per_order"]]


def night_repeat_rate(inputs: Inputs) -> pd.DataFrame:
    """Question 8."""
    return repeat_rate(night_orders(inputs.economics.orders)["customer_id"])


def refund_rate(inputs: Inputs) -> pd.DataFrame:
    """Question 9, by the order's time. The last column uses the refund's own time."""
    table = _night_then_day(inputs).rename(columns={"refund_amount": "refunds"})
    orders = inputs.economics.orders
    recent = orders[orders["since_launch"]]
    # An order without a refund has no refund time. It counts as day here, and adds ₹0.
    at_night = recent["refund_time_ist"].dt.hour < NIGHT_END_HOUR
    refund_period = at_night.map({True: "night", False: "day"})
    by_refund_time = recent.groupby(refund_period)["refund_amount"].sum()
    refunds = table["period"].map(by_refund_time).fillna(0)
    return table.assign(rate_by_refund_time_pct=100 * per(refunds, table["gmv"]))[
        ["period", "gmv", "refunds", "refund_rate_pct", "rate_by_refund_time_pct"]
    ]


def duplicate_rows(inputs: Inputs) -> pd.DataFrame:
    """Question 10, from the ledger of what cleaning did with each raw row."""
    raw = inputs.raw
    real_orders = raw[raw["is_test"] == "False"]
    return pd.DataFrame(
        {
            "raw_rows": [len(raw)],
            "different_order_ids": [raw["order_id"].nunique()],
            "duplicate_rows": [(inputs.ledger["outcome"] == "duplicate").sum()],
            "if_tests_removed_first": [real_orders["order_id"].duplicated().sum()],
            "exact_copies_only": [raw.duplicated(ORDER_COLUMNS).sum()],
        }
    )


def utc_rows(inputs: Inputs) -> pd.DataFrame:
    """Question 11."""
    return pd.DataFrame({"utc_rows": [inputs.raw["created_at"].str.endswith("Z").sum()]})


def experiment_lift(inputs: Inputs) -> pd.DataFrame:
    """Question 12."""
    night = night_orders(inputs.economics.orders)
    return orders_per_user(night["customer_id"], inputs.groups)


def _night_then_day(inputs: Inputs) -> pd.DataFrame:
    return inputs.economics.tables["period"].sort_values(
        "period", ascending=False, ignore_index=True
    )


def _ranked(table: pd.DataFrame, column: str, name: str, *, lowest_first: bool) -> pd.DataFrame:
    """Rank 1 comes first. Cities with equal values share a rank and are listed by name.

    Six decimals decide the rank, so a floating point error cannot separate equal values.
    """
    rank = table[column].round(6).rank(method="min", ascending=lowest_first, na_option="bottom")
    ranked = table.assign(**{name: rank.astype("int64")})
    return ranked.sort_values([name, "city"], ignore_index=True)


# --- Writing the answers ----------------------------------------------------------


def _percent(value: float) -> str:
    return "not available" if pd.isna(value) else f"{value:.2f}%"


def _night_and_day(table: pd.DataFrame, column: str, write: Callable[[float], str]) -> str:
    """Such as "night ₹100.00; day ₹200.00"."""
    pairs = zip(table["period"], table[column], strict=True)
    return "; ".join(f"{period} {write(value)}" for period, value in pairs)


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def _cities_text(table: pd.DataFrame) -> str:
    rows = zip(table["city_rank"], table["city"], table["net_gmv"], strict=True)
    return "; ".join(f"{rank}. {city} {rupees(value)}" for rank, city, value in rows)


def _margin_text(table: pd.DataFrame) -> str:
    """Each figure carries its own basis, because only the night one includes a store cost."""
    rows = zip(table["period"], table["margin_per_order"], table["basis"], strict=True)
    return _sentence(
        "; ".join(f"{period} {rupees(value)} ({basis})" for period, value, basis in rows)
    )


def _margin_after_refunds(table: pd.DataFrame) -> str:
    after_22 = _night_and_day(table, "after_22pct_refunds_per_order", rupees)
    after_100 = _night_and_day(table, "after_100pct_refunds_per_order", rupees)
    return (
        f"If the goods margin (22%) on refunded value is also deducted: {after_22}. "
        f"If the full refunded value is deducted: {after_100}. "
        "Day figures are before store costs."
    )


def _like_for_like(table: pd.DataFrame, _ranges: pd.DataFrame) -> str:
    before = table.assign(value=per(table["contribution_before_store_cost"], table["orders"]))
    figures = _night_and_day(before, "value", rupees)
    return (
        "The data has no day store cost, so the two figures are not like for like. "
        f"Before store costs, the contribution per order is {figures}."
    )


def _lowest_city(table: pd.DataFrame) -> str:
    lowest = table.iloc[0]
    return f"{lowest['city']}, {rupees(lowest['margin_per_order'])} per night order"


def city_gap_note(table: pd.DataFrame, ranges: pd.DataFrame) -> str:
    """Whether the lowest city is clearly below the next one, from the M2 ranges."""
    lowest, second = table.iloc[0], table.iloc[1]
    first_name, second_name = lowest["city"], second["city"]
    gap = rupees(second["margin_per_order"] - lowest["margin_per_order"])
    text = f"{first_name} is {gap} per order below {second_name}, the next lowest."

    names = [f"{first_name} minus {second_name}", f"{second_name} minus {first_name}"]
    found = ranges[ranges["measure"].isin(names) & (ranges["resampled_by"] == "night")]
    if found.empty:
        return f"{text} Whether this gap could be chance has not been tested."

    row = found.iloc[0]
    text += f" The 95% range for {row['measure']} is {rupees(row['low'])} to {rupees(row['high'])}."
    if row["low"] <= 0 <= row["high"]:
        return (
            f"{text} It includes zero, so {first_name} has the lowest figure "
            f"but is not proven to be worse than {second_name}."
        )
    return f"{text} It leaves out zero, so chance alone is an unlikely reason for the gap."


def _duplicates_otherwise(table: pd.DataFrame) -> str:
    row = table.iloc[0]
    return (
        f"{row['if_tests_removed_first']:,} if test orders are removed first; "
        f"{row['exact_copies_only']:,} if only exact copies of a row are counted."
    )


def _lift_text(table: pd.DataFrame) -> str:
    row = table.iloc[0]
    lift = "not available" if pd.isna(row["lift_pct"]) else f"{row['lift_pct']:+.2f}%"
    return (
        f"Free delivery {row['free_orders_per_user']:.4f}; "
        f"control {row['control_orders_per_user']:.4f}; lift {lift}"
    )


# --- The 12 questions ---------------------------------------------------------------


def _nothing(*_: pd.DataFrame) -> str:
    return ""


@dataclass(frozen=True)
class Question:
    """How one question is calculated, written and explained."""

    unit: str
    definition: str
    calculate: Callable[[Inputs], pd.DataFrame]
    answer: Callable[[pd.DataFrame], str]
    alternative: Callable[[pd.DataFrame], str] = _nothing
    note: Callable[[pd.DataFrame, pd.DataFrame], str] = _nothing  # also gets the M2 ranges


QUESTIONS = {
    "q01": Question(
        unit="orders",
        definition="Delivered orders from 3 August to 22 November 2026 (IST), without duplicate "
        "rows, test orders and cancelled orders. A refunded order still counts as delivered.",
        calculate=delivered_orders,
        answer=lambda t: f"{t['delivered_orders'].iloc[0]:,}",
    ),
    "q02": Question(
        unit="₹",
        definition=f"{SINCE_LAUNCH} GMV minus the refunds of those orders, by city, highest "
        "first. Discounts are not deducted.",
        calculate=net_gmv_by_city,
        answer=_cities_text,
    ),
    "q03": Question(
        unit="% of orders",
        definition=f"{SINCE_LAUNCH} Night orders divided by all orders. {NIGHT_AND_DAY}",
        calculate=night_share,
        answer=lambda t: _percent(t["night_share_pct"].iloc[0]),
    ),
    "q04": Question(
        unit="₹ per order",
        definition=f"{SINCE_LAUNCH} Total GMV divided by orders, before discounts and refunds. "
        f"{NIGHT_AND_DAY}",
        calculate=average_order_value,
        answer=lambda t: _sentence(_night_and_day(t, "average_order_value", rupees)),
    ),
    "q05": Question(
        unit="% of orders",
        definition=f"{SINCE_LAUNCH} Orders delivered in no more than the promised minutes, "
        f"divided by all orders. {NIGHT_AND_DAY}",
        calculate=on_time,
        answer=lambda t: _sentence(_night_and_day(t, "on_time_pct", _percent)),
        note=lambda *_: (
            "Night orders are promised in 15 minutes and day orders in 10, so the "
            "two figures measure different promises."
        ),
    ),
    "q06": Question(
        unit="₹ per order",
        definition=f"{SINCE_LAUNCH} 22% of (GMV minus discount), plus the delivery fee, minus "
        "rider cost and ₹7 packaging. The night total also deducts ₹2,300 for every night "
        "store on every night, with or without orders. Each total is then divided by its "
        "orders. Refunds are not deducted. "
        f"{NIGHT_AND_DAY}",
        calculate=margin_per_order,
        answer=_margin_text,
        alternative=_margin_after_refunds,
        note=_like_for_like,
    ),
    "q07": Question(
        unit="₹ per night order",
        definition=f"{SINCE_LAUNCH} The night margin of question 6 for each city: its total "
        "margin divided by its night orders. The answer is the city with the lowest figure.",
        calculate=night_margin_by_city,
        answer=_lowest_city,
        note=city_gap_note,
    ),
    "q08": Question(
        unit="% of night customers",
        definition=f"{SINCE_LAUNCH} Customers with two or more night orders, divided by "
        "customers with at least one. Day orders do not count. Two orders on one night do. "
        f"{NIGHT_AND_DAY}",
        calculate=night_repeat_rate,
        answer=lambda t: _percent(t["repeat_rate_pct"].iloc[0]),
    ),
    "q09": Question(
        unit="% of GMV",
        definition=f"{SINCE_LAUNCH} Refunded value divided by GMV. A refund belongs to the "
        f"period in which its order was placed. {NIGHT_AND_DAY}",
        calculate=refund_rate,
        answer=lambda t: _sentence(_night_and_day(t, "refund_rate_pct", _percent)),
        alternative=lambda t: (
            "If refunds are counted at the time they were recorded: "
            f"{_night_and_day(t, 'rate_by_refund_time_pct', _percent)}."
        ),
    ),
    "q10": Question(
        unit="raw rows",
        definition="Raw rows, all 16 weeks, minus different order IDs. One row was kept for "
        "each ID. This includes second copies of cancelled, refund and test rows.",
        calculate=duplicate_rows,
        answer=lambda t: f"{t['duplicate_rows'].iloc[0]:,}",
        alternative=_duplicates_otherwise,
    ),
    "q11": Question(
        unit="raw rows",
        definition="Rows of the raw file, all 16 weeks and before any cleaning, whose "
        "timestamp ends in Z.",
        calculate=utc_rows,
        answer=lambda t: f"{t['utc_rows'].iloc[0]:,}",
    ),
    "q12": Question(
        unit="night orders per assigned user; lift in %",
        definition=f"{SINCE_LAUNCH} Night orders of each group divided by all users assigned to "
        "it, including those who never ordered. Lift is free delivery divided by control, "
        f"minus 1. {NIGHT_AND_DAY}",
        calculate=experiment_lift,
        answer=_lift_text,
        note=lambda *_: (
            "Both groups could order at night. The control group paid the ₹25 night "
            "delivery fee, so this compares free with paid night delivery, not night delivery "
            "against none."
        ),
    ),
}


def calculate_answers(inputs: Inputs) -> dict[str, pd.DataFrame]:
    """The unrounded result of every question."""
    return {name: question.calculate(inputs) for name, question in QUESTIONS.items()}


def read_questions(raw_dir: Path) -> dict[str, str]:
    """The official wording, word for word."""
    text = (raw_dir / "questions.md").read_text(encoding="utf-8")
    found = re.findall(r"^([0-9]+)\. (.+)$", text, flags=re.MULTILINE)
    if [int(number) for number, _ in found] != list(range(1, len(QUESTIONS) + 1)):
        raise ModelError("questions.md must list questions 1 to 12, once each and in order")
    return dict(zip(QUESTIONS, (wording.strip() for _, wording in found), strict=True))


def answer_table(
    results: dict[str, pd.DataFrame], questions: dict[str, str], ranges: pd.DataFrame
) -> pd.DataFrame:
    """One row for each question, ready to be read by people."""
    return pd.DataFrame(
        [
            {
                "question_number": number,
                "question": questions[name],
                "answer": question.answer(results[name]),
                "unit": question.unit,
                "definition": question.definition,
                "query_file": f"sql/{name}.sql",
                "alternative_interpretation": question.alternative(results[name]),
                "note": question.note(results[name], ranges),
            }
            for number, (name, question) in enumerate(QUESTIONS.items(), start=1)
        ]
    )
