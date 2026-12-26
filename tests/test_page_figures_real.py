"""The new pages against the supplied files: their figures are worked out again in SQL.

tests/page_figures.sql counts from the raw files, without the project's code or queries. The
ranges and the way amounts are written are worked out again here. Skipped without the raw data.

Not counted again here: the weekly, conversion, balance and adjusted figures of the Experiment
page, the last weeks of Bengaluru (compared with Explore, which has its own recount), and three
searches of M1 (two IDs for one order, one outcome for each row, shuffled rows).
The last test compares those three with the evidence of M1.
"""

import json
import math
import re

import duckdb
import pytest
from scipy import stats

from nightowl import dashboard_margins as margins
from nightowl import dashboard_quality as quality
from nightowl import dashboard_views as views
from nightowl.clean import BUSINESS_FIELDS
from nightowl.config import DATA_DIR, OUTPUT_DIR, PROJECT_ROOT, RAW_DIR

pytestmark = [
    pytest.mark.real_data,
    pytest.mark.skipif(
        not (RAW_DIR / "orders.csv").exists() or not (OUTPUT_DIR / "manifest.json").exists(),
        reason="data/raw/orders.csv or outputs/manifest.json is not present",
    ),
]
CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")
HOURS = ("00", "01", "02", "03")
STEPS = ("gmv", "discount", "net", "margin", "fee", "rider", "packaging", "direct")
VIEWS = ("before", "some", "all")
STORE_COST = 2300 * 4 * 56


@pytest.fixture(scope="module")
def counted():
    """(figure, a, b) -> value, all from the raw files."""
    with duckdb.connect() as con:
        con.execute("SET VARIABLE raw_dir = $1", [RAW_DIR.as_posix()])
        con.execute((PROJECT_ROOT / "tests" / "page_figures.sql").read_text(encoding="utf-8"))
        rows = con.execute("SELECT figure, a, b, value FROM figures").fetchall()
    found = {(figure, a, b): value for figure, a, b, value in rows}
    assert len(found) == len(rows)
    return found


@pytest.fixture(scope="module")
def saved():
    return views.load(OUTPUT_DIR)


def money(value: float, decimals: int = 0) -> str:
    """₹ in Indian groups, written again without the project's code."""
    digits = f"{abs(value):.{decimals}f}"
    whole, dot, rest = digits.partition(".")
    groups = [whole[-3:]]
    whole = whole[:-3]
    while whole:
        groups.append(whole[-2:])
        whole = whole[:-2]
    minus = "-" if value < 0 and float(digits) else ""
    return f"{minus}₹{','.join(reversed(groups))}{dot}{rest}"


def number(value: float) -> str:
    return money(value).replace("₹", "")


def cells(table) -> list[list[str]]:
    return [[cell.replace("\u2060", "") for cell in row] for row in table.to_numpy().tolist()]


def test_every_step_from_the_order_value_to_the_contribution(counted, saved):
    def column(period: str, share: float) -> list[float]:
        step = {name: counted["step", period, name] / share for name in STEPS}
        return [
            step["gmv"],
            -step["discount"],
            step["net"],
            step["margin"],
            step["fee"],
            -step["rider"],
            -step["packaging"],
            step["direct"],
        ]

    orders = {period: counted["step", period, "orders"] for period in ("night", "day")}
    cost = 4 * STORE_COST
    for per_order, decimals in ((True, 2), (False, 0)):
        share = orders if per_order else {"night": 1, "day": 1}
        night = column("night", share["night"])
        night += [-cost / share["night"], night[-1] - cost / share["night"]]
        day = [money(value, decimals) for value in column("day", share["day"])]
        found = cells(margins.build_up(saved.margins, per_order))
        assert [row[1] for row in found] == [money(value, decimals) for value in night]
        assert [row[2] for row in found] == [*day, "Unknown", "Unknown"]


def test_rider_and_waived_fees(counted, saved):
    night, day = (
        counted["step", period, "rider"] / counted["step", period, "orders"]
        for period in ("night", "day")
    )
    assert f"{money(night - day, 2)} more per order" in margins.rider_point(saved.margins)
    free = counted["group", "free_delivery", "orders"]
    waived = margins.waived_point(saved.margins)
    assert f"{money(25 * free)}.** The experiment gave {number(free)} night" in waived


def test_each_city_before_and_after_the_store_cost(counted, saved):
    expected = []
    for city in CITIES:
        orders, before = counted["city", city, "orders"], counted["city", city, "before"]
        left = counted["left", city, "before"]
        each = [money(value, 2) for value in (before, -STORE_COST / orders)]
        expected.append([city, money(left / orders, 2), money(left), *each, number(orders)])
    orders = counted["step", "night", "orders"]
    before, cost = counted["step", "night", "direct"], 4 * STORE_COST
    each = [money(value, 2) for value in (before / orders, -cost / orders)]
    left = before - cost
    last = ["All cities", money(left / orders, 2), money(left), *each, number(orders)]
    assert cells(margins.city_steps(saved.margins)) == [*expected, last]


@pytest.mark.parametrize(
    ("column", "figure"), [(margins.BEFORE, "hour before"), (margins.AFTER, "hour after")]
)
def test_each_city_and_hour(counted, saved, column, figure):
    found = cells(margins.by_hour(saved.margins, column))
    assert found == [
        [city, *(money(counted[figure, city, hour], 2) for hour in HOURS)] for city in CITIES
    ]


def test_break_even(counted, saved):
    expected = []
    for city in CITIES:
        nights = counted["store nights", city, ""]
        expected.append(
            [
                city,
                f"{counted['city', city, 'orders'] / nights:.1f}",
                f"{2300 / counted['city', city, 'before']:.1f}",
                f"{counted['covering nights', city, '']:.0f} of {nights:.0f}",
            ]
        )
    orders, direct = (counted["step", "night", name] for name in ("orders", "direct"))
    covering = sum(counted["covering nights", city, ""] for city in CITIES)
    each = [f"{orders / 896:.1f}", f"{2300 / (direct / orders):.1f}", f"{covering:.0f} of 896"]
    assert cells(margins.break_even_table(saved.margins)) == [*expected, ["All cities", *each]]


def projected(counted, city: str, group: str, view: str) -> tuple[float, float, float]:
    """Everybody has this fee: the result and the range that holds for eight statements."""
    size, mean, spread = (
        counted[f"sample {part}", f"{city} {group}", view] for part in ("size", "mean", "spread")
    )
    users = counted["users", city, ""]
    error = stats.t.ppf(1 - 0.05 / 8 / 2, size - 1) * spread / math.sqrt(size)
    return tuple(users * value - STORE_COST for value in (mean, mean - error, mean + error))


def in_words(value: float, low: float, high: float) -> str:
    word = "Would earn" if low > 0 else "Would lose" if high < 0 else "Cannot tell"
    return f"{word}: {money(value)} ({money(low)} to {money(high)})"


@pytest.mark.parametrize(
    ("fee", "group"), [(margins.PAID, "control"), (margins.FREE, "free_delivery")]
)
def test_each_city_at_each_fee_under_each_refund_view(counted, saved, fee, group):
    expected = [
        [city, *(in_words(*projected(counted, city, group, view)) for view in VIEWS)]
        for city in CITIES
    ]
    assert cells(margins.refund_table(saved.margins, fee)) == expected
    column = 2 if fee == margins.PAID else 3
    table = cells(margins.fee_table(saved.margins))
    assert [row[column] for row in table[:4]] == [row[1] for row in expected]


def test_today_with_and_without_refunds(counted, saved):
    left = [[counted["left", city, view] for view in VIEWS] for city in CITIES]
    assert [row[1:] for row in cells(margins.refund_table(saved.margins, margins.TODAY))] == [
        [money(value) for value in row] for row in left
    ]
    per_order = [
        [money(value / counted["city", city, "orders"], 2) for value in row]
        for city, row in zip(CITIES, left, strict=True)
    ]
    orders = counted["step", "night", "orders"]
    per_order.append([money(sum(column) / orders, 2) for column in zip(*left, strict=True)])
    assert [row[1:] for row in cells(margins.refunds_per_order(saved.margins))] == per_order


def test_all_cities_together_at_each_fee(counted, saved):
    last = cells(margins.fee_table(saved.margins))[-1]
    total = sum(counted["left", city, "before"] for city in CITIES)
    assert last[:2] == ["All cities", money(total)]
    for column, group in ((2, "control"), (3, "free_delivery")):
        size, mean, spread = (counted["group", group, part] for part in ("users", "mean", "spread"))
        error = stats.t.ppf(0.975, size - 1) * spread / math.sqrt(size)
        ends = (42_000 * value - 4 * STORE_COST for value in (mean, mean - error, mean + error))
        assert last[column] == in_words(*ends)


def test_the_store_cost_that_25_rupees_would_just_cover(counted, saved):
    expected = []
    for city in CITIES:
        value, low, high = (
            (end + STORE_COST) / 224 for end in projected(counted, city, "control", "before")
        )
        expected.append([city, f"{money(value)} ({money(low)} to {money(high)})", "₹2,300"])
    assert cells(margins.store_cost_table(saved.margins)) == expected


def test_the_parts_of_the_money(counted, saved):
    free, control = (
        {part: counted["group", group, part] for part in ("users", "orders", "direct", "mean")}
        for group in ("free_delivery", "control")
    )
    each = [group["direct"] / group["orders"] for group in (free, control)]
    rates = [group["orders"] / group["users"] for group in (free, control)]
    parts = saved.experiment.economics
    assert parts["from_extra_orders"] == pytest.approx((rates[0] - rates[1]) * each[1], abs=1e-6)
    assert parts["from_each_order"] == pytest.approx(rates[0] * (each[0] - each[1]), abs=1e-6)
    assert parts["total_effect"] == pytest.approx(free["mean"] - control["mean"], abs=1e-6)
    needed = 100 * (each[1] / each[0] - 1)
    assert parts["break_even_lift_pct"] == pytest.approx(needed, abs=1e-6)


def test_the_steps_of_the_cleaning(counted, saved):
    data = {a: value for (figure, a, _), value in counted.items() if figure == "data"}
    facts = quality.FACTS
    assert facts["raw_rows"] == data["raw rows"]
    assert facts["clean_orders"] == data["clean orders"]
    assert facts["utc_rows"] == data["UTC rows"]
    assert facts["city_rows_changed"] == data["city rows"]
    assert facts["raw_test_rows"] == data["test rows"]
    assert facts["raw_cancelled_rows"] == data["cancelled rows"]
    assert facts["duplicates"] == data["raw rows"] - data["order IDs"]
    assert facts["raw_refund_rows"] == data["refund rows"]
    assert facts["refunds_attached"] == data["refunds"]
    assert facts["duplicate_refund_rows"] == data["refund rows"] - data["refunds"]
    early = facts["night_orders_before_launch_if_unconverted"]
    assert (early, 0) == (data["early at night if not converted"], data["early at night"])
    assert round(100 * data["clean sales"]) == quality.CLEAN_GMV_PAISE
    assert round(100 * data["clean refunds"]) == quality.REFUND_PAISE
    assert round(100 * data["second copies, sales"]) == quality.DUPLICATE_GMV_PAISE
    assert round(100 * data["second copies, refunds"]) == quality.DUPLICATE_REFUND_PAISE
    rows = {row[0]: row[2:5] for row in cells(quality.steps_table(saved.tables))}
    assert rows["Test order"][:2] == [number(data[f"test {name}"]) for name in ("rows", "orders")]
    assert rows["Cancelled order"][0] == number(data["cancelled rows"])
    assert rows["City spelled another way"][0] == number(data["city rows"])
    assert rows["Outside the 16 weeks"] == ["0", "0", number(data["clean orders"])]
    assert data["outside the weeks"] == 0
    left = data["raw rows"]
    for name, removed in (
        ("Order recorded twice", facts["duplicates"]),
        ("Test order", data["test orders"]),
        ("Refund on its own row", data["refunds"]),
        ("Cancelled order", data["cancelled orders"]),
    ):
        left -= removed
        assert rows[name][1:] == [number(removed), number(left)]


def test_the_copies_the_days_and_what_was_found_clean(counted):
    facts = quality.FACTS
    pairs = {a: value for (figure, a, _), value in counted.items() if figure == "pairs"}
    assert pairs.pop("disagree") == 0
    assert len(pairs) == 5 and {name: facts[name] for name in pairs} == pairs
    days = {a: value for (figure, a, _), value in counted.items() if figure == "days"}
    assert len(days) == 3 and {name: facts[name] for name in days} == days
    assert counted["data", "close pairs", ""] == facts["close_pairs"]
    assert counted["data", "refunds at another time or without an order", ""] == 0
    assert quality.REFUND_GAP_HOURS == 6  # as in the query
    assert counted["data", "markers of a test that disagree", ""] == 0


@pytest.mark.skipif(
    not (DATA_DIR / "audit" / "dq_summary.json").exists(), reason="the M1 evidence is not present"
)
def test_every_fixed_statement_stands_in_the_evidence_and_the_report_of_m1():
    evidence = json.loads((DATA_DIR / "audit" / "dq_summary.json").read_text(encoding="utf-8"))
    checks = {check["check"]: check["actual"] for check in evidence["checks"]}
    assert all(check["passed"] for check in evidence["checks"])
    observed = evidence["observations"]
    for name, value in quality.FACTS.items():
        found = {**evidence["rule_counts"], **observed}.get(name, checks.get(f"plan: {name}"))
        assert int(found) == value, name
    assert observed["refund_gap_hours"] == [quality.REFUND_GAP_HOURS]
    assert observed["most_copies_of_one_order"] == 2
    assert observed["duplicate_delivered_paise"] == quality.DUPLICATE_GMV_PAISE
    assert observed["duplicate_refund_paise"] == quality.DUPLICATE_REFUND_PAISE
    assert evidence["totals_paise"]["gmv"] == quality.CLEAN_GMV_PAISE
    assert evidence["totals_paise"]["refund_amount"] == quality.REFUND_PAISE
    assert len(BUSINESS_FIELDS) == 13
    nothing_found = [
        "V1 raw rows without exactly one outcome",
        "V8 night orders before night delivery existed",
        "V9 same order under two IDs",
        "V10 refunds without one matching delivered order",
        "V11 orders whose copies disagree",
    ]
    assert [checks[name] for name in nothing_found] == ["0"] * 5
    assert checks["V7 same content when raw rows are shuffled"] == "True"
    report = PROJECT_ROOT / "docs" / "reports" / "2026-12-23-m1-data-quality.md"
    written = report.read_text(encoding="utf-8")
    apart = {"min_orders_per_day", "max_orders_per_day", "days_covered"}  # in the evidence only
    for name in set(quality.FACTS) - apart:
        # As a number of its own: "202" also stands in the year of the report.
        assert re.search(rf"(?<![\d,]){quality.FACTS[name]:,}(?!,?\d)", written), name
