"""The review page: approved wording, honest charts, and numbers that match the tables."""

import re

import pandas as pd
import pytest

from nightowl import charts, review
from nightowl.eda import explore
from nightowl.review import build_sections, count, needed, percent, review_page, rupees
from nightowl.uncertainty import uncertainty_tables
from nightowl.unit_economics import calculate
from tests.conftest import TWO_WEEKS


@pytest.fixture(scope="module")
def tables(two_weeks_source):
    result = calculate(two_weeks_source / "raw", two_weeks_source / "data", TWO_WEEKS)
    return {
        **result.tables,
        **uncertainty_tables(result.store_nights, draws=200),
        **explore(result.orders, result.store_nights),
    }


@pytest.fixture(scope="module")
def sections(tables):
    return {section.title: section for section in build_sections(tables)}


@pytest.fixture(scope="module")
def page(tables):
    return review.text_without_library(review_page(tables))


@pytest.mark.parametrize(
    ("value", "decimals", "written"),
    [
        (13940154.4, 0, "₹1,39,40,154"),
        (-631513, 0, "-₹6,31,513"),
        (-21.516, 2, "-₹21.52"),
        (999.5, 2, "₹999.50"),
        (1000, 2, "₹1,000.00"),
        (0, 0, "₹0"),
        (-0.001, 2, "₹0.00"),
        (float("nan"), 2, "no orders"),
    ],
)
def test_rupees_use_indian_grouping(value, decimals, written):
    assert rupees(value, decimals) == written


def test_other_formats():
    assert count(173726) == "1,73,726"
    assert percent(80.314) == "80.31%"
    assert percent(float("nan")) == "no orders"
    assert needed(float("nan")) == "cannot be calculated"


# --- Approved wording ---------------------------------------------------------------


def test_bengaluru_wording_is_the_approved_sentence(sections):
    approved = (
        "Close to break-even over eight weeks, but losing about ₹4 per order in the last four "
        "weeks."
    )
    for title in ("Margin by city", "Margin by city and week"):
        assert approved in " ".join(sections[title].text)
    beside = " ".join(sections["Margin by city and week"].text)
    assert "The trend is uncertain" in beside
    assert "The final week improved" in beside


def test_whole_week_range_is_said_to_be_too_narrow(sections):
    text = " ".join(sections["Margin by city"].text)
    assert "With so few weeks, that range is probably still too narrow." in text


def test_scenario_shows_every_assumption_and_warning(sections):
    scenario = sections["Hypothetical: the same orders from fewer stores"]
    warnings = " ".join(scenario.warnings)
    for words in (
        "not a finding",
        "not a recommendation",
        "no orders are lost",
        "delivery stays as fast",
        "rider cost does not rise",
        "a closed store saves its full ₹2,300",
        "The data tests none of these",
        "Rarely or never seen",
    ):
        assert words in warnings


def test_actual_minutes_stand_beside_on_time(sections):
    headings = {heading for heading, _ in sections["Delivery speed"].columns.values()}
    assert {"On time", "Average minutes", "Within 10 minutes", "Within 15 minutes"} <= headings


def test_every_section_says_how_many_orders_it_uses(sections):
    assert all(re.search(r"\d+ .*orders", section.basis) for section in sections.values())


def test_halves_name_only_the_cities_whose_change_leaves_out_zero(tables):
    halves = tables["halves"].assign(change_low=[-7.8, -8.1, -2.2], change_high=[-1.9, 1.3, 4.3])
    text = " ".join(review._halves({**tables, "halves": halves}).text)
    assert "leaves out zero only for Bengaluru." in text
    none = halves.assign(change_low=-1.0, change_high=1.0)
    text = " ".join(review._halves({**tables, "halves": none}).text)
    assert "includes zero for every city." in text


def test_ranges_say_whether_they_include_zero(tables):
    ranges = tables["ranges"]
    gap = ranges["measure"] == "Hyderabad minus Gurugram"
    for low, high, words in (
        (-6.1, 3.2, "includes zero, so the data cannot say which"),
        (-6.1, -3.2, "-₹6.10 to -₹3.20, leaves out zero."),
    ):
        changed = ranges.assign(
            low=ranges["low"].mask(gap, low), high=ranges["high"].mask(gap, high)
        )
        assert words in " ".join(review._cities({**tables, "ranges": changed}).text)


def test_rider_cost_is_named_as_a_second_cause(sections, tables):
    text = " ".join(sections["From order value to margin"].text)
    assert "Low volume is not the only cause" in text
    period = tables["period"].set_index("period")["rider_cost_per_order"]
    assert rupees(period["night"]) in text and rupees(period["day"]) in text


def test_scenario_marks_the_number_of_stores_today(tables):
    scenario = tables["store_scenario"]
    today = scenario.assign(is_today=scenario["stores"] == 4)
    written = review._scenario({**tables, "store_scenario": today}).rows["stores"]
    assert set(written) == {"4 (today)", "3", "2"}


def test_a_table_without_exactly_one_matching_row_stops(tables):
    cities = tables["night_by_city"]
    assert review._one(cities, city="Hyderabad")["city"] == "Hyderabad"
    with pytest.raises(ValueError, match="expected one row for .*Atlantis.*found 0"):
        review._one(cities, city="Atlantis")
    with pytest.raises(ValueError, match="found 2"):
        review._one(pd.concat([cities, cities]), city="Hyderabad")


@pytest.mark.parametrize(
    ("margins", "sentence"),
    [
        ([-5_000.0, -100.0], "above zero: 0 of 2. A small"),
        ([-5_000.0, 1_200.0], "above zero: 1 of 2. Its total is ₹1,200. A small"),
        ([3_400.0, 1_200.0], "above zero: 2 of 2. The smallest of their totals is ₹1,200. A small"),
    ],
)
def test_stores_above_zero_are_counted_and_described(tables, margins, sentence):
    stores = tables["night_stores"].head(2).assign(margin=margins)
    assert sentence in review._stores({**tables, "night_stores": stores}).text[0]


# --- Page -----------------------------------------------------------------------------


def test_page_is_complete_and_self_contained(page, sections):
    assert page.count("<table>") == len(sections)
    assert page.count('class="plotly-graph-div"') == sum(
        section.figure is not None for section in sections.values()
    )
    assert "Do not publish" in page
    assert not re.search(r"https?://", page)
    assert not re.search(r">\s*(nan|None|inf)\s*<", page)


def test_page_is_the_same_every_time(tables, page):
    assert review.text_without_library(review_page(tables)) == page


def test_table_values_are_escaped(tables):
    promos = tables["promos"].assign(promo_code="<script>x</script>")
    assert "<script>x</script>" not in review_page({**tables, "promos": promos})


# --- Charts show the numbers in the tables ----------------------------------------------


def test_steps_end_at_the_official_margin(tables):
    trace = charts.margin_steps(tables["night_total"]).data[0]
    total = tables["night_total"].iloc[0]
    values = dict(zip(trace.x, trace.y, strict=True))
    relative = [v for v, kind in zip(trace.y, trace.measure, strict=True) if kind == "relative"]
    assert sum(relative) == pytest.approx(total["margin_per_order"])
    assert values["Margin"] == total["margin_per_order"]


def test_city_chart_draws_the_night_range(tables):
    trace = charts.city_margins(tables["ranges"]).data[0]
    ranges = tables["ranges"].set_index(["measure", "resampled_by"])
    for city, value, up, down in zip(
        trace.y, trace.x, trace.error_x.array, trace.error_x.arrayminus, strict=True
    ):
        row = ranges.loc[(city, "night")]
        assert (value, value + up, value - down) == pytest.approx(
            (row["margin_per_order"], row["high"], row["low"])
        )
    assert not any("minus" in city for city in trace.y)


def test_bar_charts_start_at_zero_and_use_one_scale(sections):
    for section in sections.values():
        if section.figure is None:
            continue
        layout = section.figure.layout
        # A second scale would be an axis laid over the first one.
        assert "overlaying" not in str(layout.to_plotly_json())
        for axis in (layout.xaxis, layout.yaxis):
            if axis.range and any(trace.type == "bar" for trace in section.figure.data):
                assert axis.range[0] == 0


def test_night_and_day_keep_their_colours(tables):
    for figure in (
        charts.orders_by_hour(tables["orders_by_hour"]),
        charts.service_speed(tables["service"]),
    ):
        colours = {trace.name.split()[0]: trace.marker.color for trace in figure.data}
        assert colours == {"Night": charts.NIGHT, "Day": charts.DAY}


def test_hour_chart_leaves_out_the_idle_line(tables):
    figure = charts.hour_margins(tables["hour_views"])
    assert list(figure.data[0].x) == ["00:00", "01:00", "02:00", "03:00"]
    official = tables["hour_views"].set_index("hour_band")["official_margin_per_order"]
    drawn = [float("nan") if v is None else v for v in figure.data[0].y]
    assert drawn == pytest.approx(official.drop("idle").tolist(), nan_ok=True)


def test_quoted_refund_rates_are_in_the_table(sections, tables):
    totals = sections["Refund rate"].rows.query("city == 'All'").set_index("hour_band")
    for period in ("night", "day"):
        row = tables["period"].set_index("period").loc[period]
        assert totals.loc[f"all {period}", "orders"] == row["orders"]
        assert totals.loc[f"all {period}", "refund_rate_pct"] == pytest.approx(
            row["refund_rate_pct"]
        )


def test_extra_rider_cost_is_not_presented_as_the_total(sections):
    text = " ".join(sections["From order value to margin"].text)
    assert "The extra ₹24.00 on each night order adds up to" in text


def test_refund_cells_match_the_table(tables):
    bands = tables["all_orders_by_city_band"]
    trace = charts.refund_rates(bands).data[0]
    drawn = pd.DataFrame(list(trace.z), index=trace.y, columns=trace.x)
    rows = bands[bands["orders"] > 0]
    for row in rows.itertuples():
        assert drawn.loc[row.city, row.hour_band] == pytest.approx(row.refund_rate_pct)
