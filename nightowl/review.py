"""The local M2 review page: each chart beside its table, with the approved wording.

Results in the sentences are read from the tables, so the two cannot disagree.
The exceptions are given values such as the ₹2,300 cost, and the approved
sentences below, which the U13 targets and the tests on real data protect. The page
is for the owner's review. It holds draft answers and is never published.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd
import plotly.graph_objects as go
from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape
from markupsafe import Markup
from plotly.offline import get_plotlyjs

from nightowl import charts

Tables = dict[str, pd.DataFrame]
# For each table column: its heading and how to write its values.
Columns = dict[str, tuple[str, Callable[[object], str]]]

# Approved wording (D18). Do not shorten it: the average alone looks too good.
BENGALURU = (
    "Bengaluru: Close to break-even over eight weeks, "
    "but losing about ₹4 per order in the last four weeks."
)
# Approved with the scenario (D17): it may not be shown without these.
SCENARIO_WARNINGS = [
    "Hypothetical. This is not a finding and not a recommendation to close stores.",
    "It assumes that no orders are lost, delivery stays as fast, rider cost does not rise, and "
    "a closed store saves its full ₹2,300. The data tests none of these.",
    "“Rarely or never seen” means the average store would be busier than 95% of the "
    "store-nights in the data.",
]
LIMITS = [
    "Day store cost is not in the data, so full day profit is unknown.",
    "The ₹2,300 is one figure for every store. Real costs probably differ.",
    "What happened to refunded goods, and the cost of cancelled orders, are unknown.",
    "About 54% of night orders had free delivery because of the experiment. The night margin is "
    "for this mix, not for either delivery fee alone.",
    "Eight weeks cannot show seasonal effects.",
    "Customers chose when to order and cities differ in many ways. These comparisons describe; "
    "they do not prove causes.",
]


@dataclass(frozen=True)
class Section:
    """One part of the page. `basis` says how many orders it uses."""

    title: str
    basis: str
    text: list[str]
    columns: Columns
    rows: pd.DataFrame
    figure: go.Figure | None = None
    warnings: list[str] = field(default_factory=list)


# --- Writing numbers --------------------------------------------------------------


def rupees(value: object, decimals: int = 2) -> str:
    """Indian digit grouping: 1394015.4 becomes ₹13,94,015.40."""
    number = float(value)
    if math.isnan(number):
        return "no orders"
    whole, _, part = f"{abs(number):.{decimals}f}".partition(".")
    sign = "-" if number < 0 and float(f"{abs(number):.{decimals}f}") else ""
    return f"{sign}₹{_grouped(whole)}{'.' + part if part else ''}"


def _grouped(digits: str) -> str:
    """The last three digits together, then pairs."""
    head, tail = digits[:-3], digits[-3:]
    pairs = []
    while head:
        pairs.insert(0, head[-2:])
        head = head[:-2]
    return ",".join([*pairs, tail])


def whole_rupees(value: object) -> str:
    return rupees(value, 0)


def count(value: object) -> str:
    return _grouped(str(int(value)))


def number(value: object) -> str:
    return "no orders" if pd.isna(value) else f"{float(value):.1f}"


def includes_zero(low: float, high: float) -> bool:
    return low <= 0 <= high


def two_decimals(value: object) -> str:
    return "no orders" if pd.isna(value) else f"{float(value):.2f}"


def needed(value: object) -> str:
    return "cannot be calculated" if pd.isna(value) else f"{float(value):.1f}"


def percent(value: object) -> str:
    return "no orders" if pd.isna(value) else f"{float(value):.2f}%"


# --- Sections -----------------------------------------------------------------------


def build_sections(tables: Tables) -> list[Section]:
    """The page in reading order: the answer first, then what explains it."""
    return [
        _build_up(tables),
        _cities(tables),
        _weeks(tables),
        _halves(tables),
        _hours(tables),
        _volume(tables),
        _stores(tables),
        _scenario(tables),
        _when(tables),
        _weekdays(tables),
        _weekly_orders(tables),
        _baskets(tables),
        _service(tables),
        _refunds(tables),
        _promos(tables),
        _customers(tables),
        _cancellations(tables),
    ]


def _one(table: pd.DataFrame, **where: object) -> pd.Series:
    """The only row that matches."""
    for column, value in where.items():
        table = table[table[column] == value]
    if len(table) != 1:
        raise ValueError(f"expected one row for {where}, found {len(table)}")
    return table.iloc[0]


def _night_basis(tables: Tables) -> str:
    return f"{count(tables['night_total']['orders'].iloc[0])} night orders since launch"


def _all_basis(tables: Tables) -> str:
    night, day = (_one(tables["period"], period=p)["orders"] for p in ("night", "day"))
    return f"{count(night + day)} orders since launch: {count(night)} night, {count(day)} day"


def _build_up(tables: Tables) -> Section:
    total = tables["night_total"].iloc[0]
    day = _one(tables["period"], period="day")
    extra_rider = total["rider_cost_per_order"] - day["rider_cost_per_order"]
    lines = [
        ("GMV", "gmv"),
        ("Discount", "discount"),
        ("22% margin on goods", "goods_margin"),
        ("+ Delivery fee", "delivery_fee"),
        ("− Rider", "rider_cost"),
        ("− Packaging", "packaging_cost"),
        ("= Direct contribution", "direct_contribution"),
        ("− Night store cost", "store_cost"),
        ("= Contribution margin", "margin"),
        ("After 22% of refunds", "margin_after_22pct_refunds"),
        ("After 100% of refunds", "margin_after_100pct_refunds"),
    ]
    rows = pd.DataFrame(
        {
            "step": [label for label, _ in lines],
            "total": [whole_rupees(total[name]) for _, name in lines],
            "night": [rupees(total[f"{name}_per_order"]) for _, name in lines],
            "day": [
                rupees(day[f"{name}_per_order"]) if f"{name}_per_order" in day else "not provided"
                for _, name in lines
            ],
        }
    )
    return Section(
        "From order value to margin",
        _all_basis(tables),
        [
            f"A night order earns {rupees(total['direct_contribution_per_order'])} before the "
            f"store cost. The store cost is {rupees(total['store_cost_per_order'])} per order, so "
            f"the margin is {rupees(total['margin_per_order'])} per order and "
            f"{whole_rupees(total['margin'])} in total.",
            "Low volume is not the only cause. A rider costs "
            f"{rupees(total['rider_cost_per_order'])} per night order against "
            f"{rupees(day['rider_cost_per_order'])} by day. The extra "
            f"{rupees(extra_rider)} on each night order adds up to "
            f"{whole_rupees(extra_rider * total['orders'])}.",
            f"A day order earns {rupees(day['direct_contribution_per_order'])} before store costs. "
            "The data has no day store cost, so this is not a day profit.",
            "The official margin does not deduct refunds. The 22% view is the main sensitivity. "
            "The 100% view is a cautious downside, not a proven loss.",
        ],
        {
            "step": ("Step", str),
            "total": ("Night total", str),
            "night": ("Per night order", str),
            "day": ("Per day order", str),
        },
        rows,
        charts.margin_steps(tables["night_total"]),
    )


def _cities(tables: Tables) -> Section:
    ranges = tables["ranges"]
    by_night = ranges[ranges["resampled_by"] == "night"]
    rows = tables["night_by_city"].merge(
        by_night[["measure", "low", "high"]], left_on="city", right_on="measure"
    )
    text = []
    if "Hyderabad minus Gurugram" in set(by_night["measure"]):
        gap = _one(by_night, measure="Hyderabad minus Gurugram")
        meaning = (
            "includes zero, so the data cannot say which of the two is worse"
            if includes_zero(gap["low"], gap["high"])
            else "leaves out zero"
        )
        text.append(
            f"Hyderabad minus Gurugram is {rupees(gap['margin_per_order'])} per order. The range, "
            f"{rupees(gap['low'])} to {rupees(gap['high'])}, {meaning}."
        )
    weekly = _one(ranges, measure="Bengaluru", resampled_by="week")
    weekly_meaning = "includes" if includes_zero(weekly["low"], weekly["high"]) else "leaves out"
    return Section(
        "Margin by city",
        _night_basis(tables),
        [
            BENGALURU,
            *text,
            "Lines show the middle 95% of 10,000 resamples of whole nights. They do not cover a "
            "trend, a wrong cost or a future change in demand. Resampling whole weeks instead "
            f"gives Bengaluru {rupees(weekly['low'])} to {rupees(weekly['high'])}, which "
            f"{weekly_meaning} zero. With so few weeks, that range is probably still too narrow.",
        ],
        {
            "city": ("City", str),
            "orders": ("Night orders", count),
            "direct_contribution_per_order": ("Direct per order", rupees),
            "margin_per_order": ("Margin per order", rupees),
            "low": ("95% range, low", rupees),
            "high": ("95% range, high", rupees),
            "margin_after_22pct_refunds_per_order": ("After 22% of refunds", rupees),
            "margin_after_100pct_refunds_per_order": ("After 100% of refunds", rupees),
            "margin": ("Total margin", whole_rupees),
        },
        rows.sort_values("margin_per_order", ascending=False),
        charts.city_margins(ranges),
    )


def _weeks(tables: Tables) -> Section:
    weeks = tables["night_city_weeks"]
    half = _one(tables["halves"], city="Bengaluru")
    last = weeks[weeks["city"] == "Bengaluru"].sort_values("week").iloc[-1]
    return Section(
        "Margin by city and week",
        _night_basis(tables),
        [
            BENGALURU,
            f"The trend is uncertain. Bengaluru went from {rupees(half['first_margin_per_order'])} "
            f"per order in the first half to {rupees(half['last_margin_per_order'])} in the last. "
            f"The 95% range of that change is {rupees(half['change_low'])} to "
            f"{rupees(half['change_high'])}, but the split was chosen after seeing the data, so "
            "the range makes the fall look more certain than it is.",
            f"The final week improved to {rupees(last['margin_per_order'])}. The fall needs "
            "watching and is not certain to continue.",
        ],
        {
            "city": ("City", str),
            "week": ("Week", count),
            "orders": ("Night orders", count),
            "orders_per_store_night": ("Orders per store per night", number),
            "direct_contribution_per_order": ("Direct per order", rupees),
            "margin_per_order": ("Margin per order", rupees),
        },
        weeks,
        charts.weekly_margins(tables["night_by_city_week"]),
    )


def _halves(tables: Tables) -> Section:
    halves = tables["halves"]
    clear = halves[(halves["change_low"] > 0) | (halves["change_high"] < 0)]["city"]
    verdict = (
        f"leaves out zero only for {', '.join(clear)}"
        if len(clear)
        else ("includes zero for every city")
    )
    return Section(
        "First and last four weeks",
        _night_basis(tables),
        [
            f"Each half is resampled on its own nights. The range of the change {verdict}. The "
            "split was chosen after seeing the data, so treat it as a description."
        ],
        {
            "city": ("City", str),
            "first_margin_per_order": ("First half, margin per order", rupees),
            "first_low": ("95% range, low", rupees),
            "first_high": ("95% range, high", rupees),
            "last_margin_per_order": ("Last half, margin per order", rupees),
            "last_low": ("95% range, low", rupees),
            "last_high": ("95% range, high", rupees),
            "change": ("Change", rupees),
            "change_low": ("Range of change, low", rupees),
            "change_high": ("Range of change, high", rupees),
        },
        halves,
    )


def _hours(tables: Tables) -> Section:
    return Section(
        "Margin by hour, in two views",
        _night_basis(tables),
        [
            "The official view shares each store's ₹2,300 across that night's orders, as the cost "
            "sheet says. Every hour then looks much the same.",
            "The equal-hours view charges each of the four hours ₹575 on every store-night, "
            "whether or not it has orders. It shows how few orders the late hours bring.",
            "Neither view proves that closing earlier would save money, because the ₹2,300 is one "
            "cost for the whole night. The idle line holds the cost of store-nights with no "
            "orders.",
        ],
        {
            "hour_band": ("Hour", str),
            "orders": ("Night orders", count),
            "direct_contribution_per_order": ("Direct per order", rupees),
            "official_margin_per_order": ("Margin per order, official", rupees),
            "equal_hours_margin_per_order": ("Margin per order, equal hours", rupees),
            "official_margin": ("Total, official", whole_rupees),
            "equal_hours_margin": ("Total, equal hours", whole_rupees),
        },
        tables["hour_views"],
        charts.hour_margins(tables["hour_views"]),
    )


def _volume(tables: Tables) -> Section:
    return Section(
        "Orders each store needs to break even",
        _night_basis(tables),
        [
            "Break-even is ₹2,300 divided by what a night order earns before the store cost. "
            "Orders earn much the same in every city; the number of orders differs."
        ],
        {
            "city": ("City", str),
            "orders_per_store_night": ("Orders per store per night", number),
            "break_even_orders": ("Needed to break even", needed),
            "store_nights_covering_cost": ("Store-nights that paid ₹2,300", count),
            "store_nights": ("All store-nights", count),
            "fewest_orders": ("Fewest orders", count),
            "median_orders": ("Median orders", number),
            "most_orders": ("Most orders", count),
        },
        tables["break_even"],
        charts.volume(tables["break_even"]),
    )


def _stores(tables: Tables) -> Section:
    stores = tables["night_stores"]
    positive = int((stores["margin"] > 0).sum())
    smallest = stores.loc[stores["margin"] > 0, "margin"].min()
    if positive == 0:
        extra = ""
    elif positive == 1:
        extra = f" Its total is {whole_rupees(smallest)}."
    else:
        extra = f" The smallest of their totals is {whole_rupees(smallest)}."
    return Section(
        "Margin by store",
        _night_basis(tables),
        [
            f"Stores with a margin above zero: {positive} of {len(stores)}.{extra} "
            "A small total above zero is not a proven profit."
        ],
        {
            "store_id": ("Store", str),
            "city": ("City", str),
            "orders": ("Night orders", count),
            "orders_per_store_night": ("Orders per night", number),
            "margin_per_order": ("Margin per order", rupees),
            "margin": ("Total margin", whole_rupees),
        },
        stores.sort_values("margin", ascending=False),
        charts.store_margins(stores),
    )


def _scenario(tables: Tables) -> Section:
    rows = tables["store_scenario"]
    marks = rows["rarely_seen"].map({True: "rarely or never seen", False: ""})
    stores = rows["stores"].astype("str") + rows["is_today"].map({True: " (today)", False: ""})
    return Section(
        "Hypothetical: the same orders from fewer stores",
        _night_basis(tables),
        ["It shows the size of the volume problem. A trial would be needed to test it."],
        {
            "city": ("City", str),
            "stores": ("Stores", str),
            "margin_per_order": ("Margin per order", rupees),
            "margin": ("Total margin", whole_rupees),
            "orders_per_store_night": ("Orders per store per night", number),
            "how_busy": ("How busy", str),
            "nights_above_busiest": ("Nights above the busiest seen", count),
        },
        rows.assign(how_busy=marks, stores=stores),
        warnings=SCENARIO_WARNINGS,
    )


def _when(tables: Tables) -> Section:
    hours = tables["orders_by_hour"]
    return Section(
        "When people order",
        _all_basis(tables),
        ["Orders by the hour in which they were placed."],
        {
            "hour": ("Hour", lambda hour: f"{hour:02d}:00"),
            "period": ("Period", str),
            "orders": ("Orders", count),
        },
        hours,
        charts.orders_by_hour(hours),
    )


def _weekdays(tables: Tables) -> Section:
    days = tables["orders_by_weekday"].pivot(index="weekday", columns="period", values="orders")
    in_order = tables["orders_by_weekday"]["weekday"].drop_duplicates()
    return Section(
        "Orders by weekday",
        _all_basis(tables),
        ["By the date of the order, so 02:00 on Tuesday counts as Tuesday."],
        {
            "weekday": ("Weekday", str),
            "night": ("Night orders", count),
            "day": ("Day orders", count),
        },
        days.loc[in_order].reset_index(),
    )


def _weekly_orders(tables: Tables) -> Section:
    weeks = tables["orders_by_week"].pivot(index="week", columns="period")
    weeks.columns = [f"{period}_{name}" for name, period in weeks.columns]
    first, last = weeks.index[0], weeks.index[-1]
    night, day = weeks["night_orders"], weeks["day_orders"]
    return Section(
        "Orders by week",
        _all_basis(tables),
        [
            f"Night orders went from {count(night[first])} in week {first} to "
            f"{count(night[last])} in week {last}. Day orders went from {count(day[first])} to "
            f"{count(day[last])}.",
            "This page does not explain the change in night orders. The delivery fee experiment "
            "ran in these weeks, and its effect will be analysed separately.",
            "The scale does not start at zero, so that small changes can be seen.",
        ],
        {
            "week": ("Week", count),
            "night_orders": ("Night orders", count),
            "night_index_first_week_100": ("Night, first week = 100", number),
            "day_orders": ("Day orders", count),
            "day_index_first_week_100": ("Day, first week = 100", number),
        },
        weeks.reset_index(),
        charts.weekly_orders(tables["orders_by_week"]),
    )


def _baskets(tables: Tables) -> Section:
    return Section(
        "Order value",
        _all_basis(tables),
        ["The mean is above the median because a few large orders lift it."],
        {
            "city": ("City", str),
            "period": ("Period", str),
            "orders": ("Orders", count),
            "mean_gmv": ("Mean order value", rupees),
            "median_gmv": ("Median order value", rupees),
        },
        tables["baskets"],
    )


def _service(tables: Tables) -> Section:
    night, day = (_one(tables["service"], city="All", period=p) for p in ("night", "day"))
    return Section(
        "Delivery speed",
        _all_basis(tables),
        [
            f"On-time is {percent(night['on_time_pct'])} at night and "
            f"{percent(day['on_time_pct'])} by day, but the promises differ: "
            f"{night['promised_minutes']} minutes at night and {day['promised_minutes']} by day.",
            f"The actual averages are {night['average_minutes']:.2f} minutes at night and "
            f"{day['average_minutes']:.2f} by day. Within 10 minutes: "
            f"{percent(night['within_10_pct'])} at night, {percent(day['within_10_pct'])} by day.",
        ],
        {
            "city": ("City", str),
            "period": ("Period", str),
            "orders": ("Orders", count),
            "promised_minutes": ("Promise, minutes", str),
            "average_minutes": ("Average minutes", two_decimals),
            "on_time_pct": ("On time", percent),
            "within_10_pct": ("Within 10 minutes", percent),
            "within_15_pct": ("Within 15 minutes", percent),
        },
        tables["service"],
        charts.service_speed(tables["service"]),
    )


def _refunds(tables: Tables) -> Section:
    night, day = (_one(tables["refund_rates"], city="All", period=p) for p in ("night", "day"))
    bands = tables["all_orders_by_city_band"]
    totals = pd.DataFrame([night, day]).assign(hour_band=["all night", "all day"])
    return Section(
        "Refund rate",
        _all_basis(tables),
        [
            f"Refunds are {percent(night['refund_rate_pct'])} of order value at night and "
            f"{percent(day['refund_rate_pct'])} by day, by the hour of the original order. Refunds "
            "are recorded hours later, so using their own time would put them in the wrong hour.",
            "One cell can rest on few refunds, so a single dark cell proves little. Hour bands "
            "with no orders are left out.",
        ],
        {
            "city": ("City", str),
            "hour_band": ("Hours", str),
            "orders": ("Orders", count),
            "refund_amount": ("Refund value", rupees),
            "refund_rate_pct": ("Refund rate", percent),
        },
        pd.concat([totals, bands[bands["orders"] > 0]], ignore_index=True),
        charts.refund_rates(bands),
    )


def _promos(tables: Tables) -> Section:
    return Section(
        "Discounts",
        _all_basis(tables),
        [
            "SAVE15 and NIGHT15 have the same terms: 15% off, up to ₹75. The last column shows "
            "how often the ₹75 limit applied."
        ],
        {
            "period": ("Period", str),
            "promo_code": ("Promo", str),
            "orders": ("Orders", count),
            "share_of_orders_pct": ("Share of orders", percent),
            "average_discount": ("Average discount", rupees),
            "at_cap_pct": ("At the ₹75 limit", percent),
        },
        tables["promos"],
    )


def _customers(tables: Tables) -> Section:
    return Section(
        "Night customers",
        _night_basis(tables),
        ["Totals only. If a few customers placed most orders, the last column would be high."],
        {
            "customers": ("Night customers", count),
            "average_orders": ("Average orders", two_decimals),
            "median_orders": ("Median orders", number),
            "most_orders": ("Most orders", count),
            "top_10_pct_share_of_orders_pct": ("Orders from the busiest 10%", percent),
        },
        tables["night_customers"],
    )


def _cancellations(tables: Tables) -> Section:
    placed = tables["cancellations"][["delivered_orders", "cancelled_orders"]].sum().sum()
    return Section(
        "Cancelled orders",
        f"{count(placed)} delivered and cancelled orders since launch",
        ["The files give no cost for a cancelled order, so margins may be slightly flattering."],
        {
            "period": ("Period", str),
            "delivered_orders": ("Delivered", count),
            "cancelled_orders": ("Cancelled", count),
            "cancelled_pct": ("Cancelled share", percent),
        },
        tables["cancellations"],
    )


# --- Page -----------------------------------------------------------------------------


def review_page(tables: Tables) -> str:
    """The whole page in one file. It loads nothing from the internet."""
    environment = Environment(
        loader=PackageLoader("nightowl"),
        autoescape=select_autoescape(),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    parts = [
        {
            "section": section,
            "id": f"part-{position}",
            "chart": _chart_html(section.figure, f"chart-{position}"),
            "headings": [heading for heading, _ in section.columns.values()],
            "cells": _cells(section),
        }
        for position, section in enumerate(build_sections(tables), start=1)
    ]
    return environment.get_template("review.html").render(
        parts=parts, limits=LIMITS, plotly_js=Markup(get_plotlyjs())
    )


def text_without_library(page: str) -> str:
    """The page without the chart library, whose code is not ours to check for IDs."""
    return page.replace(get_plotlyjs(), "")


def _chart_html(figure: go.Figure | None, name: str) -> Markup | None:
    if figure is None:
        return None
    # A fixed div_id keeps two runs identical. Plotly would pick a random one.
    return Markup(
        figure.to_html(
            full_html=False,
            include_plotlyjs=False,
            div_id=name,
            config={"displayModeBar": False, "responsive": True},
        )
    )


def _cells(section: Section) -> list[list[str]]:
    return [
        [write(row[name]) for name, (_, write) in section.columns.items()]
        for row in section.rows.to_dict("records")
    ]
