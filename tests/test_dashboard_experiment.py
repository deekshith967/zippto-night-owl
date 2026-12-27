"""The experiment in words: every number shown, and a stop where a sentence no longer fits."""

import copy
import json

import pytest

from nightowl import dashboard_experiment as fee
from nightowl.config import OUTPUT_DIR
from nightowl.dashboard_experiment import (
    CONTRIBUTION,
    CONVERSION,
    IN_THE_WEEK,
    JOINT_TEST,
    ORDER_VALUE,
    ORDERED_BEFORE,
    ORDERS,
    ORDERS_BEFORE,
    SIGNED_UP,
    SO_FAR,
)
from nightowl.saved_words import WordsNoLongerFit

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "experiment.json").exists(), reason="outputs/experiment.json is missing"
)


@pytest.fixture(scope="module")
def approved():
    return fee.read_experiment(
        *(
            json.loads((OUTPUT_DIR / name).read_text(encoding="utf-8"))["tables"]
            for name in ("experiment.json", "fee_decision.json")
        )
    )


@pytest.fixture
def found(approved):
    """A copy that a test may change."""
    return copy.deepcopy(approved)


def plain(text: str) -> str:
    return text.replace("\u2060", "")


# --- What the pages show -----------------------------------------------------------------------


def test_the_four_measures_with_their_ranges_and_readings(found):
    table = fee.measures(found).replace("\u2060", "", regex=True)
    assert list(table) == [
        "Weeks 9 to 16 together",
        "Free delivery is",
        "Difference (95% range)",
        "Free delivery",
        "₹25 fee",
    ]
    orders, conversion, value, money = table.to_numpy().tolist()
    assert orders == [
        *("Night orders per user", "Higher"),
        *("+0.097 (+0.067 to +0.126)", "0.747", "0.650"),
    ]
    assert conversion == [
        *("Conversion: users with at least one night order", "No clear difference"),
        *("+0.35 points (-0.43 points to +1.14 points)", "21.5%", "21.2%"),
    ]
    assert value == [
        *("Average night order value", "No clear difference"),
        *("+₹0.99 (-₹4.21 to +₹6.19)", "₹475.54", "₹474.54"),
    ]
    assert money == [
        *("Night contribution per user, before store cost", "Lower"),
        *("-₹12.48 (-₹14.16 to -₹10.80)", "₹27.82", "₹40.30"),
    ]


def test_the_size_of_the_groups_without_who_ordered(found):
    table = fee.groups_table(found)
    assert table.to_numpy().tolist() == [
        ["Night delivery fee", "₹0", "₹25"],
        ["Users in the group", "21,098", "20,902"],
        ["Night orders they placed", "15,754", "13,589"],
    ]
    # How many customers ordered is a point of the release review, and never shown.
    for row in found.groups.values():
        assert f"{row['night_customers']:,}" not in table.to_csv()


def test_the_differences_as_measured_and_adjusted(found):
    table = fee.adjusted_table(found).replace("\u2060", "", regex=True)
    assert list(table)[1:] == ["As measured (95% range)", "Adjusted (95% range)"]
    rows = table.to_numpy().tolist()
    assert rows[0] == [
        "Night orders per user",
        "+0.097 (+0.067 to +0.126)",
        "+0.097 (+0.067 to +0.127)",
    ]
    assert rows[1][1] == "+0.35 points (-0.43 points to +1.14 points)"
    assert rows[3][1] == "-₹12.48 (-₹14.16 to -₹10.80)"
    assert rows[3][2].startswith("-₹12.49 (")


def test_more_orders_earned_less_because_every_order_lost_the_fee(found):
    table = fee.money_table(found).replace("\u2060", "", regex=True)
    assert table["Change"].tolist() == ["+₹5.99", "-₹18.46", "-₹12.48"]
    earned, _, needed, rounded = fee.money_points(found)
    assert "earned ₹37.26 before store costs, and an order with the ₹25 fee ₹61.99" in earned
    assert "about 66% more night orders" in needed and "It had 14.85% more" in needed
    assert "a guide without a range" in needed
    assert "by one paisa" in rounded  # 5.99 - 18.46 is 12.47


def test_the_limits_of_the_experiment():
    limits = " ".join(fee.CANNOT_TELL)
    assert "**What night delivery itself changed.** Both groups had it" in limits
    assert "**What the fee does in one city.**" in limits
    assert "whether a lasting habit was formed" in limits


def test_day_orders_and_refunds_do_not_turn_the_result_around(found):
    point = fee.also_counted_point(found)
    assert (
        "₹7.47 less contribution per user, before store costs (95% range: ₹1.16 to ₹13.77 less)"
        in point
    )
    assert "₹12.73 less if 22% of refund value is lost, and ₹13.64 less if all" in point
    assert "estimates beside the planned tests" in point


def test_a_minus_is_read_aloud():
    assert fee.aloud("-₹5 and -\u2060₹1,000 to -7.5%, week 9-10") == (
        "minus ₹5 and minus ₹1,000 to minus 7.5%, week 9-10"
    )


def test_a_minus_never_stands_alone_at_the_end_of_a_line(found):
    assert fee.measures(found).iloc[3, 2] == ("-\u2060₹12.48 (-\u2060₹14.16 to -\u2060₹10.80)")


def test_the_fade_week_by_week(found):
    texts = [fee.lift_text(lift) for _, lift in fee.lifts(found)]
    assert texts == ["+36.6%", "+27.2%", "+12.0%", "+14.4%", "+10.2%", "+12.5%", "+7.5%", "0.0%"]
    assert fee.fade_title(found) == "The extra orders faded: +36.6% in week 9, about 0% in week 16"


@pytest.mark.parametrize(
    ("lift", "written"), [(-0.03, "0.0%"), (0.04, "0.0%"), (-0.06, "-0.1%"), (12.05, "+12.1%")]
)
def test_a_tiny_fall_is_not_written_as_minus_zero(lift, written):
    assert fee.lift_text(lift) == written


def test_the_fade_is_tested_and_week_16_is_left_open(found):
    clear, open_, average = (plain(point) for point in fee.fade_points(found))
    assert "0.072 extra orders per user in weeks 9 to 12 and 0.024 in weeks 13 to 16" in clear
    assert "range of this drop is 0.032 to 0.064" in clear
    assert open_.startswith("**Week 16 does not prove that the effect is gone.**")
    assert "-7.5% to +7.8%" in open_
    assert "+14.85%" in average
    # The plan says that the weekly lifts had been seen before it was written.
    assert "fixed in the plan before anyone ran it, but the weekly figures had already" in clear


def test_the_chart_of_the_fade_has_a_range_for_every_week(found):
    ranges = fee.lift_ranges(found)
    assert ranges[0] == pytest.approx((26.94, 46.81), abs=0.006)
    assert ranges[-1] == pytest.approx((-7.45, 7.82), abs=0.006)
    pairs = zip(fee.lifts(found), ranges, strict=True)
    assert all(low < lift < high for (_, lift), (low, high) in pairs)
    assert fee.lift_caption(found).endswith("They include zero in week 15 and in week 16.")
    spoken = plain(fee.lifts_spoken(found))
    assert "week 9 +36.6% (+26.9% to +46.8%), week 10" in spoken
    assert spoken.endswith("week 16 0.0% (minus 7.5% to +7.8%)")


def test_weekly_and_cumulative_conversion_have_a_table_each(found):
    weekly, so_far = (fee.conversion_by_week(found, way) for way in (IN_THE_WEEK, SO_FAR))
    weekly, so_far = (table.replace("\u2060", "", regex=True) for table in (weekly, so_far))
    columns = ["Week", "Free delivery", "₹25 fee", "Difference in points (95% range)"]
    assert list(weekly) == list(so_far) == columns
    assert weekly.iloc[0].tolist() == so_far.iloc[0].tolist()  # in the first week they are one
    assert weekly.iloc[0].tolist() == ["9", "8.6%", "6.6%", "+1.96 (+1.46 to +2.47)"]
    assert weekly.iloc[-1].tolist() == ["16", "6.9%", "7.2%", "-0.24 (-0.73 to +0.25)"]
    assert so_far.iloc[-1].tolist() == ["16", "21.5%", "21.2%", "+0.35 (-0.43 to +1.14)"]
    assert so_far["Difference in points (95% range)"].str.split(" ").str[0].tolist() == [
        *("+1.96", "+2.32", "+1.92", "+1.53", "+0.93", "+0.64", "+0.49", "+0.35")
    ]
    one, other = (fee.conversion_text(found, way) for way in (IN_THE_WEEK, SO_FAR))
    assert one.startswith("**Weekly conversion:**") and "+1.96 points in week 9 to -0.24" in one
    assert other.startswith("**Cumulative conversion:**") and "+1.96 points to +0.35" in other
    assert "does not show that free delivery fell behind" in one
    assert "The 95% range of week 16 includes zero" in other
    assert "description, not as tests" in fee.CHOSEN_LATER


def test_the_last_week_so_far_is_the_conversion_of_all_weeks(found):
    """The two tables of the page show the same number under two names."""
    *shares, difference = fee.conversion_by_week(found, SO_FAR).iloc[-1, 1:].tolist()
    same_difference, *same_shares = fee.measures(found).iloc[1, 2:5].tolist()
    assert shares == same_shares
    assert same_difference.startswith(f"{difference.split(' ')[0]} points (")


def test_shares_of_users_have_one_decimal(found):
    """With two, the number of customers could be worked out from the size of the group."""
    for way in (IN_THE_WEEK, SO_FAR):
        table = fee.conversion_by_week(found, way)
        for column in ("Free delivery", "₹25 fee"):
            assert table[column].str.fullmatch(r"\d{1,2}\.\d%").all()


def test_the_balance_test_is_a_warning_and_not_a_proof(found):
    first, test, warning, adjusted = (plain(point) for point in fee.balance_points(found))
    assert "86.8% of the free group and 85.8% of the ₹25 group" in first
    assert "about 3 days later on average" in first and "(3.41 and 3.41)" in first
    # Without "having ordered before", the test would give p = 0.096.
    assert test.startswith(
        "One joint test of city, days since sign-up, having ordered before and the number of "
        "earlier orders gives"
    )
    assert "p = 0.001" in test and "about once in 1,000 times" in test
    assert warning.startswith("**This is a warning and not a proof that the split went wrong.**")
    assert "+0.0969 instead of +0.0966" in adjusted and "-₹12.49 instead of -₹12.48" in adjusted


def test_explore_tells_the_same_story_in_short(found):
    text = plain(" ".join(fee.explore_points(found)))
    for words in ("+36.6%", "about 0% in week 16", "-7.5% to +7.8%", "₹12.48", "p = 0.001"):
        assert words in text
    assert "(21.5% with free delivery, 21.2% with the ₹25 fee)" in text
    assert "14.85% more night orders per user than the ₹25 group" in text
    assert "less night contribution per user, before store cost" in text
    assert "does not prove that the effect is gone" in text
    assert "not a proof that the split went wrong" in text


def test_explore_says_first_that_the_filters_do_not_change_the_experiment(found):
    # With one city chosen, the all-city result would read as the result of that city.
    first = plain(fee.explore_points(found)[0])
    assert "covers all four cities together" in first
    assert "The filters above do not change these results." in first


# --- Sentences that would no longer be true ------------------------------------------------------


def change(row, **values):
    row.update(values)


BROKEN_CLAIMS = {
    "also with day orders and refunds": lambda f: change(f.effects[fee.ALL_ORDERS], high=0.1),
    "the adjusted results read the same": lambda f: change(
        f.effects[CONVERSION], adjusted_low=0.012, adjusted_high=0.028
    ),
    "week 16 fits no more than a small change": lambda f: change(f.weekly[16], lift_low=-60.0),
    "extra orders earned less than the fee given up": lambda f: change(
        f.economics, from_extra_orders=20.0, total_effect=1.5
    ),
    "too few extra orders": lambda f: change(f.economics, observed_lift_pct=70.0),
    "nearly all of the gap is the fee": lambda f: change(
        f.economics, free_contribution_per_order=30.0
    ),
    "more night orders": lambda f: change(f.effects[ORDERS], low=-0.01),
    "less contribution": lambda f: change(f.effects[CONTRIBUTION], high=0.5),
    "no clear difference in who ordered": lambda f: change(f.effects[CONVERSION], low=0.001),
    "no clear difference in the order value": lambda f: change(f.effects[ORDER_VALUE], high=-1),
    "the extra orders faded": lambda f: change(f.novelty, low=-0.001),
    "about zero in week 16": lambda f: change(f.weekly[16], lift_pct=-3.0),
    "week 16 fits a fall and a gain": lambda f: change(f.weekly[16], high=-0.001),
    "conversion in week 16 includes zero": lambda f: change(
        f.over_time[IN_THE_WEEK, "week 16"], high=-0.001
    ),
    "earlier orders were almost equal": lambda f: change(f.balance[ORDERS_BEFORE], low=0.01),
    "still clear with wider ranges": lambda f: change(f.effects[ORDERS], low=0.02, high=0.173),
    "the ₹25 group nearly caught up": lambda f: change(
        f.over_time[SO_FAR, "week 16"], difference=0.015
    ),
    "not quite alike before the launch": lambda f: change(f.balance[JOINT_TEST], p_value=0.2),
    "hardly changed by the adjustment": lambda f: change(
        f.effects[ORDERS], adjusted_difference=0.05
    ),
}


def test_the_approved_results_fit_every_sentence(found):
    fee.check_words(found)


@pytest.mark.parametrize("claim", BROKEN_CLAIMS)
def test_results_that_contradict_a_sentence_stop(found, claim):
    BROKEN_CLAIMS[claim](found)
    with pytest.raises(WordsNoLongerFit, match=f"does not fit: .*{claim}"):
        fee.check_words(found)


@pytest.mark.parametrize("metric", [fee.ALL_ORDERS, fee.AFTER_SOME_REFUNDS, fee.AFTER_ALL_REFUNDS])
def test_each_wider_count_must_still_favour_the_fee(found, metric):
    change(found.effects[metric], high=0.1)
    with pytest.raises(ValueError, match="also with day orders and refunds"):
        fee.check_words(found)


OTHER_SIDE = [
    *(
        (
            "the adjusted results read the same",
            lambda f, metric=metric, low=low, high=high: change(
                f.effects[metric], adjusted_low=low, adjusted_high=high
            ),
        )
        for metric, low, high in (
            (ORDERS, -0.1, 0.1),
            (ORDER_VALUE, 1.0, 2.0),
            (CONTRIBUTION, -1.0, 1.0),
        )
    ),
    *(
        (
            "hardly changed by the adjustment",
            lambda f, metric=metric: change(
                f.effects[metric], adjusted_difference=2 * f.effects[metric]["difference"]
            ),
        )
        for metric in (ORDERS, CONTRIBUTION)
    ),
    *(
        (
            "still clear with wider ranges",
            lambda f, metric=metric: change(f.effects[metric], low=-1e3, high=1e3),
        )
        for metric in (ORDERS, CONTRIBUTION)
    ),
    (
        "nearly all of the gap is the fee",
        lambda f: change(
            f.economics, free_contribution_per_order=f.economics["control_contribution_per_order"]
        ),
    ),
    ("the extra orders faded", lambda f: change(f.novelty, low=-0.01)),
    ("the extra orders faded", lambda f: change(f.weekly[9], low=-0.01)),
    ("the extra orders faded", lambda f: change(f.weekly[16], lift_pct=50.0)),
    ("week 16 fits no more than a small change", lambda f: change(f.weekly[16], lift_high=60.0)),
    ("week 16 fits a fall and a gain", lambda f: change(f.weekly[16], lift_high=-0.1)),
    ("week 16 fits a fall and a gain", lambda f: change(f.weekly[16], lift_low=0.1)),
]


@pytest.mark.parametrize(("claim", "damage"), OTHER_SIDE)
def test_each_side_of_a_claim_counts(found, claim, damage):
    damage(found)
    with pytest.raises(ValueError, match=f"does not fit: .*{claim}"):
        fee.check_words(found)


@pytest.mark.parametrize("part", ["from_extra_orders", "from_each_order", "total_effect"])
def test_each_part_of_the_money_must_keep_its_direction(found, part):
    change(found.economics, **{part: -found.economics[part]})
    with pytest.raises(ValueError, match="extra orders earned less than the fee given up"):
        fee.check_words(found)


def test_the_share_before_the_launch_must_be_higher_in_the_free_group(found):
    change(found.balance[ORDERED_BEFORE], free=0.80)
    with pytest.raises(ValueError, match="not quite alike"):
        fee.check_words(found)


@pytest.mark.parametrize("p_value", [0.0000001, 0.049])
def test_the_split_must_be_rare_but_not_written_as_zero(found, p_value):
    change(found.balance[JOINT_TEST], p_value=p_value)
    with pytest.raises(ValueError, match="not quite alike"):
        fee.check_words(found)


def test_the_caption_names_the_weeks_whose_drawn_range_holds_zero(found):
    change(found.weekly[15], lift_low=3.0)
    assert fee.lift_caption(found).endswith("They include zero in week 16.")
    change(found.weekly[16], lift_low=0.5)
    with pytest.raises(ValueError, match="week 16 fits a fall and a gain"):
        fee.check_words(found)


def test_the_free_group_must_have_signed_up_later(found):
    change(found.balance[SIGNED_UP], free=260.0)
    with pytest.raises(ValueError, match="not quite alike"):
        fee.check_words(found)


@pytest.mark.parametrize(
    ("low", "difference", "high"), [(-0.025, -0.02, -0.015), (-0.01, 0.02, 0.05)]
)
def test_the_free_group_must_have_started_clearly_ahead(found, low, difference, high):
    """A reviewer found the first one: only the sizes of the two gaps were compared."""
    change(found.over_time[SO_FAR, "week 9"], difference=difference, low=low, high=high)
    with pytest.raises(ValueError, match="nearly caught up"):
        fee.check_words(found)


def test_almost_equal_needs_a_small_difference_and_not_only_a_wide_range(found):
    change(found.balance[ORDERS_BEFORE], free=3.0, low=-1.0, high=1.0)
    with pytest.raises(ValueError, match="almost equal"):
        fee.check_words(found)


def test_both_ways_to_count_must_include_zero_in_week_16(found):
    change(found.over_time[SO_FAR, "week 16"], low=0.001)
    with pytest.raises(ValueError, match="conversion in week 16 includes zero"):
        fee.check_words(found)


@pytest.mark.parametrize("measure", [IN_THE_WEEK, SO_FAR])
def test_a_missing_week_is_noticed(found, measure):
    del found.over_time[measure, "week 12"]
    with pytest.raises(KeyError, match="week 12"):
        fee.every_text(found)
