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


def test_a_gain_a_loss_and_what_is_left_have_their_own_colours():
    fig = charts.steps(["Earned", "Cost"], [5.0, -8.0], ["₹5.00", "-₹8.00", "-₹3.00"], "Left")
    drawn = fig.data[0]
    colours = [getattr(drawn, kind).marker.color for kind in ("increasing", "decreasing", "totals")]
    assert colours == [charts.NIGHT, charts.LOSS, charts.MIXED]
    assert len(set(colours)) == 3


def test_the_steps_start_from_a_line_at_zero_and_show_their_label_under_the_pointer():
    fig = charts.steps(["Earned", "Cost"], [5.0, -8.0], ["₹5.00", "-₹8.00", "-₹3.00"], "Left")
    [line] = fig.layout.shapes
    assert (line.y0, line.y1) == (0, 0)
    assert "%{text}" in fig.data[0].hovertemplate and "%{y}" not in fig.data[0].hovertemplate


def test_the_weekly_chart_names_both_axes():
    layout = charts.weekly([9, 10], [1.0, 2.0], ["1", "2"], NIGHT, "₹ per order").layout
    assert (layout.xaxis.title.text, layout.yaxis.title.text) == ("Week", "₹ per order")


def test_bars_start_from_a_line_at_zero():
    [line] = charts.bars(["a"], [1.0], ["1"], [NIGHT]).layout.shapes
    assert (line.x0, line.x1) == (0, 0)


def test_steps_leave_room_for_the_highest_point_on_the_way():
    """The sum is highest after the second step, not at the start or at the end."""
    fig = charts.steps(["a", "b", "c"], [100.0, 80.0, -135.0], ["", "", "", ""], "Left")
    low, high = fig.layout.yaxis.range
    assert low <= 0 and high > 180


def test_intervals_draw_each_value_with_its_own_range():
    fig = charts.intervals(
        ["A", "B"], [75_430.0, -6_086.0], ["A text", "B text"], [(29e3, 121e3), (-49e3, 37e3)]
    )
    dots = fig.data[0]
    assert (list(dots.x), list(dots.y)) == ([75_430, -6_086], ["A", "B"])
    assert list(dots.error_x.array) == [121e3 - 75_430, 37e3 + 6_086]
    assert list(dots.error_x.arrayminus) == [75_430 - 29e3, 49e3 - 6_086]
    assert dots.error_x.symmetric is False
    assert list(dots.customdata) == ["A text", "B text"] and "customdata" in dots.hovertemplate
    assert fig.layout.shapes[0].x0 == 0  # the line at zero, where a loss begins
    assert fig.layout.yaxis.autorange == "reversed"


def test_a_long_name_of_an_interval_takes_two_lines():
    fig = charts.intervals(["City, all lost"], [0.0], ["a"], [(-1.0, 1.0)])
    assert list(fig.data[0].y) == ["City<br>all lost"]


def test_intervals_fit_on_an_axis_in_lakh():
    axis = charts.intervals(["A"], [0.0], ["a"], [(-159e3, 121e3)]).layout.xaxis
    assert axis.title.text == "₹ lakh"
    assert list(axis.tickvals) == [-200_000, -100_000, 0, 100_000, 200_000]
    assert list(axis.ticktext) == ["-2", "-1", "0", "1", "2"]
    assert list(axis.range) == [-200_000, 200_000]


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
        charts.intervals(["a"], [1.0], ["1"], [(0.0, 2.0)]),
    ):
        assert fig.layout.dragmode is False
