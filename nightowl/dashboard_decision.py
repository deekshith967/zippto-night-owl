"""The recommendation to the CFO: what to do, how sure we are, and what must be found out first.

Every number comes from the saved results, by way of dashboard_margins and dashboard_experiment.
The advice itself is a judgement, and the words are fixed. `check_words` stops the app if new
results no longer support them.
"""

from dataclasses import dataclass

from nightowl import dashboard_margins as margins
from nightowl.dashboard_experiment import (
    CONTRIBUTION,
    ORDERS,
    WEEKS,
    Experiment,
    also_counted_point,
    fade_title,
    joined,
    lift_text,
    range_text,
)
from nightowl.dashboard_margins import (
    ALL_LOST,
    CANNOT_TELL,
    FREE,
    LOSES,
    OFFICIAL,
    PAID,
    SHARE_LOST,
    VIEWS,
    Margins,
    amount,
    network_amount,
)
from nightowl.review import rupees, whole_rupees
from nightowl.saved_words import WordsNoLongerFit, require

TITLE = "What should Zippto do about night delivery?"
SHORT = "Charge ₹25 rather than nothing, and decide city by city whether to keep night delivery."
AT_A_GLANCE = (
    "**What we recommend:** charge ₹25 rather than nothing. At that fee, keep nights in Bengaluru "
    "for now, on conditions, and run a limited trial in Mumbai. In Gurugram and Hyderabad, do not "
    "continue as now."
)
IN_ONE_PARAGRAPH = (
    "Of the two fees that were tested, ₹25 is the better one on this evidence. It does not make "
    "night delivery profitable: in our projection, the four cities together still would not have "
    "covered their night stores at ₹25. Whether nights are worth keeping differs from "
    "city to city, and depends on two facts that are not in the data: who bears refunds, and which "
    "store costs can be avoided."
)
# Approved in the city report, where a test on the real data works them out again.
UNSURE_FROM_REFUNDS, ZERO_AT_REFUNDS, LOSS_FROM_REFUNDS = 24, 58, 93
UNSURE_FROM_STORE_COST = 6
UNSURE_FROM_GOODS_MARGIN, ZERO_AT_GOODS_MARGIN = 21.3, 20.3  # the cost sheet says 22
CLOSE_TO_ZERO = 0.05  # as a share of the night store cost
TO_FIND_OUT = [
    "**Who bears refunds, and how much of them?** The answer alone can turn Bengaluru's projected "
    "gain at ₹25 into a loss.",
    "**How much of the ₹2,300 a night can really be avoided?** Rent, contracts and staff may "
    "cost the same with the lights off. Without a saving, a pause makes the result worse.",
    "**Is ₹2,300 right for every store?** The cost sheet has one figure for all 16 night stores.",
    "**Is the goods margin at night really 22%?** The cost sheet has one figure for all orders, "
    f"and below about {UNSURE_FROM_GOODS_MARGIN}% we can no longer tell whether Bengaluru would "
    "gain.",
    "**What would night customers do instead?** The data does not show whether they would order in "
    "the day, or leave.",
]
WHAT_WOULD_CHANGE_IT = [
    f"Bengaluru: Zippto loses more than about {UNSURE_FROM_REFUNDS}% of refund value. Or, with no "
    f"refunds lost, a night store costs about {UNSURE_FROM_STORE_COST}% more than ₹2,300. From "
    "there we can no longer tell whether the city covers its night stores, even at ₹25. If both "
    "happen, less is enough.",
    f"Bengaluru: the goods margin is really about {UNSURE_FROM_GOODS_MARGIN}% or less, and not the "
    "22% of the cost sheet.",
    "Mumbai: the trial at ₹25 ends clearly above or below the costs that can be avoided.",
    "Gurugram and Hyderabad: far more orders per store, or a store cost that is really much lower. "
    "The data shows neither, and nothing here says that they can be reached.",
    "The fee: a test of other amounts. Only ₹0 and ₹25 were tried, so nothing is known about a fee "
    "between them or above.",
]
NOT_SHOWN = [
    "Launching night delivery was not an experiment. Nothing here shows what Zippto would have "
    "earned without it.",
    "Eight weeks in one season are no forecast. They cannot show a lasting habit, or rule one out.",
    "Full profit is unknown: the day store cost and the costs of the company are not in the data.",
]


@dataclass(frozen=True)
class Advice:
    """One part of the recommendation: where it applies, what to do, and why."""

    where: str
    action: str
    reasons: list[str]


def see_refunds(found: Margins) -> str:
    """Beside the table of the fees: the gain of Bengaluru never stands alone."""
    before, some, everything = (
        joined(whole_rupees(found.results[view, PAID, "Bengaluru"]["result"])) for view in VIEWS
    )
    return (
        f"**Bengaluru's projected {before} depends on refunds.** It is {some} if 22% of refund "
        f"value is lost, and {everything} if all of it is. The next section shows the ranges."
    )


def advice(found: Margins, experiment: Experiment) -> list[Advice]:
    return [
        Advice(
            "Night delivery fee",
            "Prefer ₹25 to free delivery",
            fee_reasons(found, experiment),
        ),
        Advice(
            "Bengaluru",
            "Keep night delivery at ₹25 for now, on conditions",
            [
                margins.bengaluru_point(found),
                "**Condition 1:** finance confirms that Zippto loses less than about "
                f"{UNSURE_FROM_REFUNDS}% of refund value.",
                f"**Why this limit:** above about {UNSURE_FROM_REFUNDS}% we can no longer tell "
                "whether the city would cover its night stores. Above about "
                f"{ZERO_AT_REFUNDS}% the projection itself is a loss, and above about "
                f"{LOSS_FROM_REFUNDS}% its whole range is. Each limit holds only if nothing else "
                "changes. If 22% of refund value is lost, a store cost 1% higher already makes the "
                "answer unclear.",
                "**Condition 2:** the result is checked every four weeks, and the result at which "
                "nights stop is agreed before. With both fees in use, the city lost about ₹4 per "
                f"order in the last four weeks. {margins.bengaluru_trend(found)}",
                *bengaluru_limits(found),
            ],
        ),
        Advice("Mumbai", "Run a limited trial at ₹25", mumbai_reasons(found)),
        Advice(
            "Gurugram and Hyderabad",
            "Do not continue as now",
            weak_city_reasons(found),
        ),
    ]


def fee_reasons(found: Margins, experiment: Experiment) -> list[str]:
    """What was measured first, and only then what is projected from it."""
    orders, money = experiment.effects[ORDERS], experiment.effects[CONTRIBUTION]
    last = experiment.weekly[WEEKS[-1]]
    return [
        "**Measured in the experiment:** with free delivery, users ordered at "
        f"night more often: {orders['lift_pct']:.2f}% more orders per user. But they brought "
        f"{rupees(-money['difference'])} less contribution per user than with ₹25, before store "
        f"costs (95% range: {rupees(-money['high'])} to {rupees(-money['low'])} less).",
        f"**{fade_title(experiment)}.** The 95% range of week 16 is "
        f"{range_text(lift_text(last['lift_low']), lift_text(last['lift_high']))}, so it does not "
        "prove that the gain is gone. Even if some gain remains, free delivery gives up the fee on "
        "every order, also on those that would have been placed anyway.",
        also_counted_point(experiment),
        "**Projected from it, not measured, and before refunds:** with ₹25 for everyone, all night "
        "stores together would have ended the eight weeks at "
        f"{network_amount(found.projections[PAID])}. With free "
        f"delivery for everyone it would have been {network_amount(found.projections[FREE])}. In "
        f"fact it was {joined(whole_rupees(found.night['margin']))}, with about half of the users "
        "on each fee.",
        "**This is a preference between two fees, and no guarantee of a profit.**",
    ]


def bengaluru_limits(found: Margins) -> list[str]:
    """What else could turn the answer, and what to do then: unclear is not the same as a loss."""
    still_earned = whole_rupees(margins.covered_cost(found, "Bengaluru", view=ALL_LOST))
    return [
        "**The gain also rests on the goods margin of 22%.** That figure comes from the cost sheet "
        f"and was not measured. At about {UNSURE_FROM_GOODS_MARGIN}% we can no longer tell, and at "
        f"about {ZERO_AT_GOODS_MARGIN}% the projection is zero, even before refunds. Then the "
        "advice below applies in the same way: run a trial while the answer is unclear, and do not "
        "continue as now if it is a loss.",
        f"**If Zippto loses more than about {UNSURE_FROM_REFUNDS}% of refund value, do not simply "
        f"close.** Up to about {ZERO_AT_REFUNDS}% the projection is still a gain, but not a "
        "certain one: run a limited trial at ₹25, with the same three things agreed as for Mumbai. "
        "Above that it is a loss: do not continue as now. Even then, a pause is only worth "
        "considering if finance confirms that it avoids more than the night orders would still "
        f"earn. If all refund value is lost, that is about {still_earned} per store and night, if "
        "none of these orders moved to the day.",
        "**If the agreed stop level is reached, nights stop.** Set it from the costs that can "
        "really be avoided, as in Mumbai.",
    ]


def mumbai_reasons(found: Margins) -> list[str]:
    official, some, everything = (found.results[view, PAID, "Mumbai"] for view in VIEWS)
    return [
        "**The data cannot tell whether Mumbai covers its night-store costs at ₹25.** The "
        f"projection is {amount(official)}, and this range includes zero.",
        f"If 22% of refund value is lost it is {amount(some)}, which still cannot tell. If all of "
        f"it is lost it is {amount(everything)}, a loss.",
        "Agree three things before the trial starts: how long it runs, the result at which nights "
        "stop, and what happens if the result is still unclear. That could well happen, because "
        "the projection is close to ₹0. Set the stop level from the costs that can really be "
        "avoided, not from ₹2,300.",
    ]


def weak_city_reasons(found: Margins) -> list[str]:
    first, second = (found.results[OFFICIAL, PAID, city] for city in ("Gurugram", "Hyderabad"))
    return [
        "**Neither tested fee covers their night stores.** At ₹25 the projection is "
        f"{amount(first)} for Gurugram and {amount(second)} for Hyderabad, before refunds. Free "
        "delivery is lower still.",
        "**A pause is only worth considering if finance confirms that the store costs can actually "
        f"be avoided.** At ₹25 the night orders themselves would still earn "
        f"{whole_rupees(first['contribution'])} and {whole_rupees(second['contribution'])} before "
        "store costs.",
        "If none of these orders moved to the day, a pause would pay only if it avoids more than "
        "that: about "
        f"{whole_rupees(margins.covered_cost(found, 'Gurugram'))} per store and night in Gurugram "
        f"and {whole_rupees(margins.covered_cost(found, 'Hyderabad'))} in Hyderabad, before "
        "refunds. If less can be avoided, staying open at ₹25 would lose less than a pause. The "
        "data does not show how many orders would move, and each one that does lowers these "
        "amounts.",
        "The projection describes the result of each city. It does not say that the fee works "
        "differently there.",
    ]


# --- Do the words still fit? ---------------------------------------------------------------------


def _goods_margins(found: Margins) -> list[float]:
    """The goods margin in percent at which Bengaluru's range, and then its result, reach zero.

    The same orders at another margin: all other parts of the contribution stay as they are.
    """
    row = found.results[OFFICIAL, PAID, "Bengaluru"]
    orders = row["night_orders"] * row["city_users"] / row["group_users"]
    other = margins.FEE - margins.NIGHT_RIDER - found.night["packaging_cost_per_order"]
    goods = row["contribution"] - orders * other
    return [round(22 * (1 - row[end] / goods), 1) for end in ("widened_low", "result")]


def check_words(found: Margins, experiment: Experiment) -> None:
    """Stop if new results would no longer support the advice."""

    def words(city: str, fee: str) -> list[str]:
        return [found.results[view, fee, city]["conclusion"] for view in VIEWS]

    paid, free = found.projections[PAID], found.projections[FREE]
    before, some, everything = (found.results[view, PAID, "Bengaluru"] for view in VIEWS)
    # The end of the range falls almost evenly with the share of refunds that is lost.
    unsure = 22 * before["widened_low"] / (before["widened_low"] - some["widened_low"])
    zero = 100 * before["result"] / (before["result"] - everything["result"])
    lost = 100 * before["widened_high"] / (before["widened_high"] - everything["widened_high"])
    cost, cost_too = (100 * row["widened_low"] / row["night_store_cost"] for row in (before, some))
    weak, mumbai = ("Gurugram", "Hyderabad"), found.results[OFFICIAL, PAID, "Mumbai"]
    covered = [margins.covered_cost(found, "Bengaluru", view=view) for view in VIEWS]
    claims = {
        "₹25 earns more than free delivery": experiment.effects[CONTRIBUTION]["high"] < 0,
        "a loss at ₹25 for all cities together": paid["high"] < 0,
        "a larger loss with free delivery": free["high"] < paid["low"],
        "the limits of Bengaluru": [round(unsure), round(zero), round(lost), round(cost)]
        == [UNSURE_FROM_REFUNDS, ZERO_AT_REFUNDS, LOSS_FROM_REFUNDS, UNSURE_FROM_STORE_COST],
        "both changes of Bengaluru together": 0 < cost_too < 1,
        "the goods margin that Bengaluru needs": _goods_margins(found)
        == [UNSURE_FROM_GOODS_MARGIN, ZERO_AT_GOODS_MARGIN],
        "its night orders cover ₹2,300 unless all refunds are lost": min(covered[:2])
        > margins.STORE_COST_A_NIGHT
        > covered[2]
        > 0,
        "Mumbai cannot be told unless all refunds are lost": words("Mumbai", PAID)
        == [CANNOT_TELL, CANNOT_TELL, LOSES],
        "the projection of Mumbai is close to zero": abs(mumbai["result"])
        < CLOSE_TO_ZERO * mumbai["night_store_cost"],
        "Gurugram and Hyderabad lose at both fees": all(
            set(words(city, fee)) == {LOSES} for city in weak for fee in (PAID, FREE)
        ),
        "free delivery is lower still": all(
            found.results[OFFICIAL, FREE, city]["result"]
            < found.results[OFFICIAL, PAID, city]["result"]
            for city in weak
        ),
        "their night orders earn something before store costs": all(
            found.results[view, PAID, city]["contribution"] > 0
            for city in weak
            for view in (OFFICIAL, SHARE_LOST, ALL_LOST)
        ),
    }
    require(claims, "the recommendation does not fit the results", WordsNoLongerFit)
