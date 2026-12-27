"""The free delivery experiment in words: what it showed, how it faded, and what to be careful with.

The Overview, Experiment and Explore pages take their sentences from here, so they cannot tell
different stories. Every number comes from experiment.json and fee_decision.json. The words around
the numbers are fixed, so `check_words` stops the app if new results no longer fit them.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd

from nightowl.review import count, rupees
from nightowl.saved_words import WordsNoLongerFit, require

ORDERS, CONVERSION = "night_orders_per_user", "night_order_incidence"
ORDER_VALUE, CONTRIBUTION = "night_gmv_per_order", "night_contribution_per_user"
# The two ways to count who ordered, as fee_decision.json calls them.
IN_THE_WEEK = "ordered at night in the period"
SO_FAR = "had ordered at night by the end of the period"
CONTRIBUTION_BY_WEEK = "night contribution per user, before store cost"
HALVES = ("weeks 9 to 12", "weeks 13 to 16")
WEEKS = tuple(range(9, 17))
# How much wider a 95% range becomes if it has to hold for four measures at once (Bonferroni).
WIDER = 2.498 / 1.960
ORDERED_BEFORE, SIGNED_UP, ORDERS_BEFORE = "any_pre_order", "tenure_days", "pre_orders"
JOINT_TEST = "joint test, HC2 robust"
ALL_ORDERS = "all_contribution_per_user"
AFTER_SOME_REFUNDS = "night_contribution_after_22pct_refunds_per_user"
AFTER_ALL_REFUNDS = "night_contribution_after_100pct_refunds_per_user"

CHOSEN_LATER = (
    "These two tables were chosen after the results were known. Read their ranges as a "
    "description, not as tests."
)
HIGHER, LOWER, UNCLEAR = "Higher", "Lower", "No clear difference"
MORE_ORDERS_LESS_MONEY = "Free night delivery: extra orders that faded, and less money"
NOT_THE_EFFECT = (
    "The group filter shows the orders of each group. It does not show the effect of the fee: "
    "the groups differ in size, and these totals do not count users who never ordered. “About the "
    "experiment” below shows the effect."
)

CANNOT_TELL = [
    "**What night delivery itself changed.** Both groups had it. Only the fee was different.",
    "**What the fee does in one city.** The experiment was not planned for that. The page “Cities "
    "and fee” shows projections by city, and not effects.",
    "**What happens after eight weeks.** They were too few to show where the gain settles, or "
    "whether a lasting habit was formed.",
    "**What another fee would do.** Only ₹0 and ₹25 were tried.",
    "**Why people did not order.** The data has no visits, so “conversion” means that a user "
    "ordered at least once.",
]

Row = dict[str, Any]


@dataclass(frozen=True)
class Experiment:
    """The saved rows that the pages show, by name."""

    effects: dict[str, Row]
    weekly: dict[int, Row]
    novelty: Row
    balance: dict[str, Row]
    over_time: dict[tuple[str, str], Row]
    groups: dict[str, Row]
    economics: Row


def read_experiment(experiment: dict[str, list[Row]], decision: dict[str, list[Row]]) -> Experiment:
    """From the tables of experiment.json and fee_decision.json."""
    return Experiment(
        effects={row["metric"]: row for row in experiment["effects"]},
        weekly={row["week"]: row for row in experiment["weekly"]},
        novelty=experiment["novelty"][0],
        balance={row["variable"]: row for row in experiment["balance"]},
        over_time={(row["measure"], row["period"]): row for row in decision["over_time"]},
        groups={row["experiment_group"]: row for row in experiment["groups"]},
        economics=experiment["economics"][0],
    )


# --- The groups and the four measures ----------------------------------------------------------


def groups_table(found: Experiment) -> pd.DataFrame:
    """How large the groups are. The number of customers who ordered is never given."""
    free, control = (found.groups[group] for group in ("free_delivery", "control"))
    return pd.DataFrame(
        [
            ("Night delivery fee", "₹0", "₹25"),
            ("Users in the group", count(free["users"]), count(control["users"])),
            ("Night orders they placed", *(count(row["night_orders"]) for row in (free, control))),
        ],
        columns=["Weeks 9 to 16", "Free delivery", "₹25 fee"],
    )


def _count(value: float) -> str:
    return f"{value:.3f}"


def _share(value: float) -> str:
    """One decimal: with two, the number of customers behind a share could be worked out."""
    return f"{100 * value:.1f}%"


def _points(value: float) -> str:
    return f"{100 * value:+.2f} points"


def _signed(write: Callable[[float], str]) -> Callable[[float], str]:
    return lambda value: ("+" if value > 0 else "") + write(value)


def _reading(low: float, high: float) -> str:
    if low > 0:
        return HIGHER
    return LOWER if high < 0 else UNCLEAR


def range_text(low: str, high: str) -> str:
    return joined(f"{low} to {high}")


def joined(text: str) -> str:
    """The invisible joiner keeps a minus and its amount on one line."""
    return text.replace("-", "-\u2060")


def aloud(text: str) -> str:
    """For a screen reader. Some leave out a minus before ₹, and a loss would sound like a gain."""
    return re.sub(r"(?<!\w)-\u2060?(?=[₹\d])", "minus ", text)


def measures(found: Experiment) -> pd.DataFrame:
    """Four measures. On a phone, only the first columns are in sight: what differs, and how far."""
    rows = []
    for metric, name, write, write_difference in (
        (ORDERS, "Night orders per user", _count, _signed(_count)),
        (CONVERSION, "Conversion: users with at least one night order", _share, _points),
        (ORDER_VALUE, "Average night order value", rupees, _signed(rupees)),
        (
            CONTRIBUTION,
            "Night contribution per user, before store cost",
            rupees,
            _signed(rupees),
        ),
    ):
        row = found.effects[metric]
        rows.append(
            (
                name,
                _reading(row["low"], row["high"]),
                f"{joined(write_difference(row['difference']))} "
                f"({range_text(write_difference(row['low']), write_difference(row['high']))})",
                write(row["free_value"]),
                write(row["control_value"]),
            )
        )
    return pd.DataFrame(
        rows,
        columns=[
            "Weeks 9 to 16 together",
            "Free delivery is",
            "Difference (95% range)",
            "Free delivery",
            "₹25 fee",
        ],
    )


def measure_points() -> list[str]:
    return [
        "Users were split at random between free night delivery and a ₹25 fee, but the groups were "
        "not quite alike (see below). Users who never ordered count too, except in the order "
        "value.",
        "**More orders, but not clearly more customers.** The free group ordered more often. "
        "Whether more of its users ordered at night at all cannot be told: that range includes "
        "zero. This does not prove that there is no difference.",
        "**Less money.** The extra orders did not make up for the delivery fee given away.",
        "The order value compares orders and not users, so it describes the two groups and does "
        "not prove what the fee does.",
        "**This compares two fees.** It does not show what would have happened without night "
        "delivery.",
        "Both groups shared stores and riders. We assume that the orders of one group did not "
        "change those of the other. This design cannot test it.",
        "The ranges are not widened for comparing four measures. The results for orders and "
        "contribution are so far from zero that this would not change them.",
    ]


def adjusted_table(found: Experiment) -> pd.DataFrame:
    """The same differences after taking the groups' earlier differences into account."""
    rows = []
    for metric, name, write in (
        (ORDERS, "Night orders per user", _signed(_count)),
        (CONVERSION, "Conversion", _points),
        (ORDER_VALUE, "Average night order value", _signed(rupees)),
        (CONTRIBUTION, "Night contribution per user, before store cost", _signed(rupees)),
    ):
        row = found.effects[metric]
        texts = [
            f"{joined(write(row[f'{kind}difference']))} "
            f"({range_text(write(row[f'{kind}low']), write(row[f'{kind}high']))})"
            for kind in ("", "adjusted_")
        ]
        rows.append((name, *texts))
    return pd.DataFrame(
        rows, columns=["Free delivery minus ₹25", "As measured (95% range)", "Adjusted (95% range)"]
    )


# --- Why more orders did not mean more money -----------------------------------------------------


def money_table(found: Experiment) -> pd.DataFrame:
    """The change in contribution per user, in its two parts."""
    parts = found.economics
    write = _signed(rupees)
    return pd.DataFrame(
        [
            ("Extra orders, at what a ₹25 order earns", joined(write(parts["from_extra_orders"]))),
            ("Less earned on every free order", joined(write(parts["from_each_order"]))),
            ("**Together**", joined(write(parts["total_effect"]))),
        ],
        columns=["Night contribution per user, before store cost", "Change"],
    )


def money_points(found: Experiment) -> list[str]:
    parts = found.economics
    return [
        f"A free night order earned {rupees(parts['free_contribution_per_order'])} before store "
        f"costs, and an order with the ₹25 fee {rupees(parts['control_contribution_per_order'])}. "
        "The order value was about the same, so nearly all of the gap is the missing fee.",
        "The fee was given up on every order, also on those that would have been placed anyway. "
        "The extra orders were too few to make up for that.",
        f"Free delivery would have needed about {parts['break_even_lift_pct']:.0f}% more night "
        f"orders per user to earn as much as the ₹25 fee. It had {parts['observed_lift_pct']:.2f}% "
        "more. The first figure is a guide without a range: it assumes that an order keeps earning "
        "what it earned here.",
        "The parts are rounded, so they can differ from the total by one paisa.",
    ]


def also_counted_point(found: Experiment) -> str:
    """The two objections of a reader: day orders and refunds."""
    whole, some, everything = (
        found.effects[metric] for metric in (ALL_ORDERS, AFTER_SOME_REFUNDS, AFTER_ALL_REFUNDS)
    )
    return (
        "**Day orders and refunds do not turn this around.** Counting day and night orders, free "
        f"delivery brought {rupees(-whole['difference'])} less contribution per user, before store "
        f"costs (95% range: {rupees(-whole['high'])} to {rupees(-whole['low'])} less). For night "
        "orders it brought "
        f"{rupees(-some['difference'])} less if 22% of refund value is lost, and "
        f"{rupees(-everything['difference'])} less if all of it is. These are extra estimates "
        "beside the planned tests, and they do not say whether nights build a daytime habit."
    )


# --- The fade ----------------------------------------------------------------------------------


def lifts(found: Experiment) -> list[tuple[int, float]]:
    """How many more night orders per user the free group placed in each week, in percent."""
    return [(week, found.weekly[week]["lift_pct"]) for week in WEEKS]


def lift_ranges(found: Experiment) -> list[tuple[float, float]]:
    """The 95% range of each week's lift, in percent."""
    return [(found.weekly[week]["lift_low"], found.weekly[week]["lift_high"]) for week in WEEKS]


def lift_caption(found: Experiment) -> str:
    unclear = [
        str(week)
        for week, (low, high) in zip(WEEKS, lift_ranges(found), strict=True)
        if low <= 0 <= high
    ]
    return (
        "How many more night orders per user the free group placed than the ₹25 group. The thin "
        f"lines are 95% ranges. They include zero in week {' and in week '.join(unclear)}."
    )


def lifts_spoken(found: Experiment) -> str:
    """The chart in words, for a screen reader."""
    weeks = (
        aloud(f"week {week} {lift_text(lift)} ({range_text(lift_text(low), lift_text(high))})")
        for (week, lift), (low, high) in zip(lifts(found), lift_ranges(found), strict=True)
    )
    return (
        "Night orders per user, free delivery against the ₹25 fee, with 95% ranges: "
        + ", ".join(weeks)
    )


def lift_text(value: float) -> str:
    """Rounded first, so that a tiny fall is not written as -0.0%."""
    rounded = round(value, 1)
    return f"{rounded:+.1f}%" if rounded else "0.0%"


def fade_title(found: Experiment) -> str:
    """Week 16 is written as "about 0%", and check_words makes sure that this is so."""
    first = lift_text(found.weekly[WEEKS[0]]["lift_pct"])
    return f"The extra orders faded: {first} in week 9, about 0% in week 16"


def fade_points(found: Experiment) -> list[str]:
    last, drop = found.weekly[WEEKS[-1]], found.novelty
    early, late = (found.over_time["night orders per user", half] for half in HALVES)
    whole = found.effects[ORDERS]["lift_pct"]
    return [
        f"**The fall is clear.** Free delivery brought {_count(early['difference'])} extra orders "
        f"per user in weeks 9 to 12 and {_count(late['difference'])} in weeks 13 to 16. The 95% "
        f"range of this drop is {_count(drop['low'])} to {_count(drop['high'])}, so chance alone "
        "is an unlikely explanation. The test was fixed in the plan before anyone ran it, but the "
        "weekly figures had already been seen.",
        "**Week 16 does not prove that the effect is gone.** Its 95% range is "
        f"{range_text(lift_text(last['lift_low']), lift_text(last['lift_high']))}, which fits a "
        "small fall as well as a small gain.",
        f"So the average of all eight weeks, {whole:+.2f}%, says little about what free delivery "
        "would bring from here on.",
    ]


# --- Who ordered: in one week, and so far ------------------------------------------------------


def conversion_by_week(found: Experiment, measure: str) -> pd.DataFrame:
    """One of the two ways to count. Each has its own table, so nobody can mix them up."""
    rows = []
    for week in WEEKS:
        row = found.over_time[measure, f"week {week}"]
        shares = (_share(row[f"{side}_value"]) for side in ("free", "control"))
        rows.append((str(week), *shares, _difference(row)))
    return pd.DataFrame(
        rows, columns=["Week", "Free delivery", "₹25 fee", "Difference in points (95% range)"]
    )


def _difference(row: Row) -> str:
    """The difference with its 95% range in brackets, in points."""
    middle, low, high = (f"{100 * row[name]:+.2f}" for name in ("difference", "low", "high"))
    return f"{joined(middle)} ({range_text(low, high)})"


def conversion_text(found: Experiment, measure: str) -> str:
    """What one of the two tables counts, and how its difference moved."""
    first, last = (
        _points(found.over_time[measure, f"week {week}"]["difference"])
        for week in (WEEKS[0], WEEKS[-1])
    )
    if measure == IN_THE_WEEK:
        return (
            "**Weekly conversion:** users who ordered at night during that one week. The "
            f"difference went from {first} in week 9 to {last} in week 16. The 95% range of "
            "week 16 includes zero, so it does not show that free delivery fell behind."
        )
    return (
        "**Cumulative conversion:** users who had placed their first night order by the end of "
        "that week. Each user counts once, so it can only grow. The difference went from "
        f"{first} to {last}: more users of the free group had a first night order early, and the "
        "₹25 group nearly caught up. The 95% range of week 16 includes zero."
    )


# --- Before the launch -------------------------------------------------------------------------


def balance_points(found: Experiment) -> list[str]:
    before, test = found.balance[ORDERED_BEFORE], found.balance[JOINT_TEST]
    days, earlier = found.balance[SIGNED_UP], found.balance[ORDERS_BEFORE]
    orders, money = found.effects[ORDERS], found.effects[CONTRIBUTION]
    return [
        f"Before week 9, {_share(before['free'])} of the free group and "
        f"{_share(before['control'])} of the ₹25 group had already placed an order. The free group "
        f"had signed up about {days['control'] - days['free']:.0f} days later on average. Earlier "
        f"orders per user were almost equal ({earlier['free']:.2f} and {earlier['control']:.2f}).",
        "One joint test of city, days since sign-up, having ordered before and the number of "
        "earlier orders gives "
        f"p = {test['p_value']:.3f}: a fair random split would show differences at least this "
        f"large about once in {_once_in(test['p_value'])} times.",
        "**This is a warning and not a proof that the split went wrong.** Rare splits do happen "
        "by chance.",
        "Taking these differences into account hardly changes the results: "
        f"{orders['adjusted_difference']:+.4f} instead of {orders['difference']:+.4f} night "
        f"orders per user, and {joined(rupees(money['adjusted_difference']))} instead of "
        f"{joined(rupees(money['difference']))} contribution per user. Differences that "
        "nobody measured cannot be taken into account.",
    ]


def _once_in(p_value: float) -> str:
    """One digit is enough: 0.000995 becomes 1,000."""
    return f"{float(f'{1 / p_value:.1g}'):,.0f}"


def explore_points(found: Experiment) -> list[str]:
    """The short version for the page with the filters."""
    first, last = found.weekly[WEEKS[0]], found.weekly[WEEKS[-1]]
    conversion, money = found.effects[CONVERSION], found.effects[CONTRIBUTION]
    return [
        "**The experiment covers all four cities together.** The filters above do not change "
        "these results.",
        "From week 9 on, one group had free night delivery and the other paid ₹25. Users were "
        "split at random.",
        f"**Over weeks 9 to 16,** the free group placed {found.effects[ORDERS]['lift_pct']:.2f}% "
        f"more night orders per user than the ₹25 group, but brought "
        f"{rupees(-money['difference'])} less night contribution per user, before store cost.",
        f"**The extra orders faded:** {lift_text(first['lift_pct'])} in week 9, about 0% in "
        "week 16. The 95% range of week 16 is "
        f"{range_text(lift_text(last['lift_low']), lift_text(last['lift_high']))}, so it does not "
        "prove that the effect is gone.",
        "No clear difference was found in the share of users who ordered at night at least once "
        f"({_share(conversion['free_value'])} with free delivery, "
        f"{_share(conversion['control_value'])} with the ₹25 fee) or in the order value.",
        "**The groups were not quite alike before the launch** "
        f"(p = {found.balance[JOINT_TEST]['p_value']:.3f}). That is a warning and not a proof "
        "that the split went wrong. The Overview explains it.",
    ]


# --- Do the words still fit? -------------------------------------------------------------------


def every_text(found: Experiment) -> list[object]:
    """Everything the pages take from here, so that a missing number is noticed at the start."""
    points = (money_points, fade_points, balance_points, explore_points)
    return [
        groups_table(found),
        measures(found),
        adjusted_table(found),
        money_table(found),
        also_counted_point(found),
        lifts(found),
        lift_caption(found),
        lifts_spoken(found),
        fade_title(found),
        *(conversion_by_week(found, measure) for measure in (IN_THE_WEEK, SO_FAR)),
        *(conversion_text(found, measure) for measure in (IN_THE_WEEK, SO_FAR)),
        *(build(found) for build in points),
    ]


def check_words(found: Experiment) -> None:
    """Stop if new results would contradict a sentence above. Numbers may change, claims not."""
    effects, weekly, drop = found.effects, found.weekly, found.novelty
    before, test = found.balance[ORDERED_BEFORE], found.balance[JOINT_TEST]
    days = found.balance[SIGNED_UP]
    earlier, start = found.balance[ORDERS_BEFORE], found.over_time[SO_FAR, f"week {WEEKS[0]}"]
    end = found.over_time[SO_FAR, f"week {WEEKS[-1]}"]
    adjusted = [
        abs(effects[metric]["adjusted_difference"] / effects[metric]["difference"] - 1)
        for metric in (ORDERS, CONTRIBUTION)
    ]
    parts = found.economics
    claims = {
        "extra orders earned less than the fee given up": parts["from_extra_orders"] > 0
        and parts["from_each_order"] < 0
        and parts["total_effect"] < 0,
        "too few extra orders": parts["observed_lift_pct"] < parts["break_even_lift_pct"],
        "nearly all of the gap is the fee": 0.95
        < (parts["control_contribution_per_order"] - parts["free_contribution_per_order"]) / 25
        < 1.05,
        "also with day orders and refunds": all(
            effects[metric]["high"] < 0
            for metric in (ALL_ORDERS, AFTER_SOME_REFUNDS, AFTER_ALL_REFUNDS)
        ),
        "the adjusted results read the same": all(
            _reading(effects[metric]["low"], effects[metric]["high"])
            == _reading(effects[metric]["adjusted_low"], effects[metric]["adjusted_high"])
            for metric in (ORDERS, CONVERSION, ORDER_VALUE, CONTRIBUTION)
        ),
        "more night orders": effects[ORDERS]["low"] > 0,
        "less contribution": effects[CONTRIBUTION]["high"] < 0,
        "no clear difference in who ordered": _includes_zero(effects[CONVERSION]),
        "no clear difference in the order value": _includes_zero(effects[ORDER_VALUE]),
        "the extra orders faded": drop["low"] > 0
        and weekly[WEEKS[0]]["low"] > 0
        and weekly[WEEKS[-1]]["lift_pct"] < weekly[WEEKS[0]]["lift_pct"],
        "about zero in week 16": abs(weekly[WEEKS[-1]]["lift_pct"]) < 0.5,
        "week 16 fits no more than a small change": max(
            abs(weekly[WEEKS[-1]][end]) for end in ("lift_low", "lift_high")
        )
        < 10,
        "week 16 fits a fall and a gain": _includes_zero(weekly[WEEKS[-1]])
        and weekly[WEEKS[-1]]["lift_low"] < 0 < weekly[WEEKS[-1]]["lift_high"],
        "conversion in week 16 includes zero": all(
            _includes_zero(found.over_time[measure, f"week {WEEKS[-1]}"])
            for measure in (IN_THE_WEEK, SO_FAR)
        ),
        "the ₹25 group nearly caught up": start["low"] > 0
        and abs(end["difference"]) < start["difference"] / 2,
        # Below, it would be written as 0.000. Above, it would not be a rare split.
        "not quite alike before the launch": 0.0005 <= test["p_value"] < 0.01
        and before["free"] > before["control"]
        and days["free"] < days["control"],
        "earlier orders were almost equal": _includes_zero(earlier)
        and abs(earlier["free"] / earlier["control"] - 1) < 0.01,
        "still clear with wider ranges": all(
            abs(effects[metric]["difference"])
            > WIDER * (effects[metric]["high"] - effects[metric]["low"]) / 2
            for metric in (ORDERS, CONTRIBUTION)
        ),
        "hardly changed by the adjustment": max(adjusted) < 0.05,
    }
    require(claims, "the text about the experiment does not fit", WordsNoLongerFit)


def _includes_zero(row: Row) -> bool:
    return row["low"] <= 0 <= row["high"]
