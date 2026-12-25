"""The charts draw what they are given: every value, every label, and no missing value as zero."""

import pytest

from nightowl import dashboard_charts as charts
from nightowl.dashboard_charts import DAY, NIGHT


def test_steps_end_at_what_is_left():
    fig = charts.steps(
        ["Earned", "Cost"], [48.71, -70.23], ["₹48.71", "-₹70.23", "-₹21.52"], "Left"
    )
    drawn = fig.data[0]
    assert list(drawn.x) == ["Earned", "Cost", "Left"]
    assert drawn.y[-1] == pytest.approx(-21.52)
    assert list(drawn.measure) == ["relative", "relative", "total"]
    assert list(drawn.text) == ["₹48.71", "-₹70.23", "-₹21.52"]
    low, high = fig.layout.yaxis.range
    assert low < -21.52 and high > 48.71  # every bar and its label fit


def test_a_missing_bar_has_no_length_and_shows_its_word():
    fig = charts.bars(["A", "B"], [None, 20.0], ["Hidden", "20%"], [NIGHT, NIGHT])
    drawn = fig.data[0]
    assert list(drawn.x) == [0, 20]
    assert list(drawn.text) == ["Hidden", "20%"]
    assert "%{text}" in drawn.hovertemplate and "%{x}" not in drawn.hovertemplate


@pytest.mark.parametrize(
    ("values", "below", "above"),
    [([5.0, 10.0], 0, 10), ([-5.0, -10.0], -10, 0), ([-5.0, 10.0], -5, 10), ([None], 0, 0)],
)
def test_bars_start_at_zero_and_leave_room_for_their_labels(values, below, above):
    names = [str(n) for n in range(len(values))]
    fig = charts.bars(names, values, names, [NIGHT] * len(values))
    low, high = fig.layout.xaxis.range
    assert low < below or low == below == 0
    assert high > above
    assert not fig.layout.xaxis.visible  # one scale, read from the labels


def test_bars_stand_in_the_given_order_from_the_top():
    fig = charts.bars(["B", "A"], [1.0, 2.0], ["1", "2"], [NIGHT, DAY])
    assert list(fig.data[0].y) == ["B", "A"]
    assert fig.layout.yaxis.autorange == "reversed"
    assert fig.layout.yaxis.automargin and fig.layout.yaxis.showticklabels is not False
    assert list(fig.data[0].marker.color) == [NIGHT, DAY]


def test_a_missing_week_leaves_a_gap():
    fig = charts.weekly([9, 10, 11], [20.0, None, 22.0], ["20%", "Hidden", "22%"], NIGHT, "Rate")
    line = fig.data[0]
    assert list(line.y) == [20, None, 22]
    assert line.connectgaps is False
    assert list(line.customdata) == ["20%", "Hidden", "22%"]
    assert list(line.text) == ["20%", "", "22%"]  # the first and the last known week


def test_only_the_first_and_the_last_known_week_carry_a_label():
    texts = ["Hidden", "20%", "21%", "22%"]
    fig = charts.weekly([9, 10, 11, 12], [None, 20.0, 21.0, 22.0], texts, NIGHT, "%")
    assert list(fig.data[0].text) == ["", "20%", "", "22%"]
    assert list(fig.data[0].customdata) == texts  # the others appear under the pointer


def test_the_weekly_scale_includes_zero():
    small_change = charts.weekly([1, 2], [556.0, 561.0], ["556", "561"], DAY, "₹")
    assert small_change.layout.yaxis.rangemode == "tozero"
    assert not small_change.layout.shapes
    loss = charts.weekly([1, 2], [-20.0, 5.0], ["-20", "5"], NIGHT, "₹")
    assert loss.layout.shapes[0].y0 == 0  # a line at zero, where a loss begins


def test_ranges_are_drawn_around_the_values_and_count_for_the_line_at_zero():
    ranges = [(26.0, 47.0), (-7.0, 8.0)]
    fig = charts.weekly([9, 16], [36.0, 1.0], ["+36%", "+1%"], NIGHT, "%", ranges)
    bars = fig.data[0].error_y
    assert (list(bars.array), list(bars.arrayminus)) == ([11.0, 7.0], [10.0, 8.0])
    assert bars.symmetric is False
    assert list(fig.data[0].textposition) == ["top right", "bottom left"]
    assert fig.layout.shapes[0].y0 == 0
    without = charts.weekly([9, 16], [36.0, 1.0], ["+36%", "+1%"], NIGHT, "%")
    assert without.data[0].error_y.array is None and not without.layout.shapes


def test_weeks_without_any_value_can_be_drawn():
    fig = charts.weekly([9], [None], ["Hidden"], NIGHT, "Rate")
    assert list(fig.data[0].text) == [""]
    assert list(fig.layout.xaxis.range) == [8.5, 9.5]


@pytest.mark.parametrize(
    ("hours", "expected"),
    [
        ("all hours", charts.MIXED),
        ("night", NIGHT),
        ("02", NIGHT),
        ("day", DAY),
        ("06-11", DAY),
    ],
)
def test_night_and_day_keep_their_colours(hours, expected):
    assert charts.colour(hours) == expected


def test_scrolling_past_a_chart_does_not_change_it():
    for fig in (
        charts.steps(["a"], [1.0], ["1", "1"], "b"),
        charts.bars(["a"], [1.0], ["1"], [NIGHT]),
        charts.weekly([1], [1.0], ["1"], NIGHT, "a"),
    ):
        assert fig.layout.dragmode is False
