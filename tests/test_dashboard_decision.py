"""The recommendation: conditional, with its figures, and gone if the results change."""

import copy

import pytest

from nightowl import dashboard_decision as decision
from nightowl import dashboard_views
from nightowl.config import OUTPUT_DIR
from nightowl.dashboard_experiment import CONTRIBUTION
from nightowl.dashboard_margins import ALL_LOST, FREE, OFFICIAL, PAID, SHARE_LOST
from nightowl.saved_words import WordsNoLongerFit

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)


@pytest.fixture(scope="module")
def approved():
    return dashboard_views.load(OUTPUT_DIR)


@pytest.fixture
def found(approved):
    """Copies that a test may change: the margins and the experiment."""
    return copy.deepcopy(approved.margins), copy.deepcopy(approved.experiment)


def parts(found) -> dict[str, tuple[str, str]]:
    return {
        part.where: (part.action, " ".join(part.reasons).replace("\u2060", ""))
        for part in decision.advice(*found)
    }


def test_the_fee_is_a_preference_and_not_a_guarantee(found):
    action, why = parts(found)["Night delivery fee"]
    assert action == "Prefer ₹25 to free delivery"
    measured, projected = why.split("**Projected from it, not measured, and before refunds:**")
    assert "ordered at night more often: 14.85% more orders per user" in measured
    assert "₹12.48 less contribution per user than with ₹25, before store costs" in measured
    assert "(95% range: ₹10.80 to ₹14.16 less)" in measured
    assert "+36.6% in week 9, about 0% in week 16" in measured
    assert "-7.5% to +7.8%, so it does not prove that the gain is gone" in measured
    assert "₹7.47 less contribution per user, before store costs (95% range: ₹1.16" in measured
    assert "₹12.73 less if 22% of refund value is lost, and ₹13.64 less if all" in measured
    assert "do not say whether nights build a daytime habit" in measured
    assert "₹3,68,266" not in measured  # a projection never stands under what was measured
    assert "with ₹25 for everyone" in projected
    assert "at -₹3,68,266 (-₹4,24,491 to -₹3,12,040)" in projected
    assert "-₹8,92,316 (-₹9,34,815 to -₹8,49,817)" in projected
    assert "In fact it was -₹6,31,513" in projected
    assert "no guarantee of a profit" in projected
    assert projected.count("before refunds") == 0 and "and before refunds:**" in why
    assert "It does not make night delivery profitable" in decision.IN_ONE_PARAGRAPH


def test_bengaluru_is_conditional_with_both_refund_views(found):
    action, why = parts(found)["Bengaluru"]
    assert action == "Keep night delivery at ₹25 for now, on conditions"
    for words in ("₹75,430", "₹46,640", "-₹55,433", "Condition 1", "Condition 2"):
        assert words in why
    # A quarter would be too much: the range reaches zero at 23.9%.
    assert "Zippto loses less than about 24% of refund value" in why and "quarter" not in why
    assert "above about 24% we can no longer tell" in why
    assert "Above about 58% the projection itself is a loss" in why
    assert "above about 93% its whole range is" in why
    assert "Each limit holds only if nothing else changes" in why
    assert "a store cost 1% higher already makes the answer unclear" in why
    beside_the_table = decision.see_refunds(found[0]).replace("\u2060", "")
    for words in ("₹75,430", "₹46,640 if 22%", "-₹55,433 if all"):
        assert words in beside_the_table
    assert "the final week improved to -₹0.67" in why
    changes = " ".join(decision.WHAT_WOULD_CHANGE_IT)
    assert "more than about 24% of refund value" in changes and "about 6% more" in changes
    assert "most of the refund" not in changes  # far too late: 24% already changes the answer
    assert "with no refunds lost, a night store" in changes and "less is enough" in changes


def test_a_failed_condition_in_bengaluru_leads_to_a_trial_and_not_to_a_closure(found):
    """Unclear means a trial. A projected loss is treated as in Gurugram and Hyderabad."""
    [refunds] = [r for r in decision.bengaluru_limits(found[0]) if "do not simply close" in r]
    unclear, loss = refunds.split("Above that it is a loss")
    assert unclear.startswith("**If Zippto loses more than about 24% of refund value, do not")
    assert "Up to about 58% the projection is still a gain, but not a certain one" in unclear
    assert "run a limited trial at ₹25" in unclear and "trial" not in loss
    assert loss.startswith(": do not continue as now.")
    assert "only worth considering if finance confirms that it avoids more" in loss
    assert "If all refund value is lost, that is about ₹2,053 per store and night" in loss
    assert "if none of these orders moved to the day" in loss
    assert "₹2,637" not in refunds  # before refunds: not the case once this condition has failed


def test_the_stop_level_of_bengaluru_is_not_the_start_of_a_trial(found):
    _, why = parts(found)["Bengaluru"]
    assert "**If the agreed stop level is reached, nights stop.** Set it from the costs" in why


def test_the_goods_margin_that_bengaluru_needs_is_stated(found):
    """The limits of the fee report, where a test on the real orders works them out again."""
    _, why = parts(found)["Bengaluru"]
    assert "from the cost sheet and was not measured" in why
    assert "At about 21.3% we can no longer tell, and at about 20.3% the projection is" in why
    assert "Then the advice below applies in the same way: run a trial while the answer is" in why
    assert "while the answer is unclear, and do not continue as now if it is a loss." in why
    assert "about 21.3% or less" in " ".join(decision.WHAT_WOULD_CHANGE_IT)
    open_points = " ".join(decision.TO_FIND_OUT)
    assert "Is the goods margin at night really 22%?" in open_points
    assert "below about 21.3% we can no longer tell whether Bengaluru would gain" in open_points


def test_the_overview_names_the_same_actions_as_the_decision_page(found):
    actions = {where: action for where, (action, _) in parts(found).items()}
    short = decision.AT_A_GLANCE
    assert "charge ₹25 rather than nothing" in short and "charge ₹25" in decision.SHORT.lower()
    for where, words in (
        ("Bengaluru", "keep nights in Bengaluru for now, on conditions"),
        ("Mumbai", "run a limited trial in Mumbai"),
        ("Gurugram and Hyderabad", "In Gurugram and Hyderabad, do not continue as now"),
    ):
        assert words in short and where in words
        assert actions[where].split()[0].lower() in words.lower()


def test_mumbai_says_that_the_data_cannot_tell(found):
    action, why = parts(found)["Mumbai"]
    assert action == "Run a limited trial at ₹25"
    assert why.startswith(
        "**The data cannot tell whether Mumbai covers its night-store costs at ₹25.**"
    )
    assert "-₹6,086 (-₹49,088 to ₹36,917), and this range includes zero" in why
    assert "-₹30,530 (-₹71,870 to ₹10,809), which still cannot tell" in why
    assert "-₹1,17,197 (-₹1,59,002 to -₹75,393), a loss" in why
    assert "how long it runs, the result at which nights stop" in why
    assert "what happens if the result is still unclear. That could well happen" in why
    assert "from the costs that can really be avoided, not from ₹2,300" in why


def test_a_pause_needs_costs_that_can_be_avoided(found):
    action, why = parts(found)["Gurugram and Hyderabad"]
    assert action == "Do not continue as now"
    assert (
        "**A pause is only worth considering if finance confirms that the store costs can "
        "actually be avoided.**" in why
    )
    assert "-₹2,26,502 (-₹2,59,065 to -₹1,93,940) for Gurugram" in why
    assert "-₹2,10,871 (-₹2,44,460 to -₹1,77,282) for Hyderabad" in why
    assert "would still earn ₹2,88,698 and ₹3,04,329 before store costs" in why
    assert "If none of these orders moved to the day, a pause would pay only if" in why
    assert "about ₹1,289 per store and night in Gurugram and ₹1,359 in Hyderabad" in why
    assert "The data does not show how many orders would move" in why
    assert "staying open at ₹25 would lose less than a pause" in why
    assert "It does not say that the fee works differently there" in why


def test_no_word_goes_further_than_the_evidence(found):
    everything = " ".join(
        [
            decision.TITLE,
            decision.SHORT,
            decision.IN_ONE_PARAGRAPH,
            *decision.TO_FIND_OUT,
            *decision.WHAT_WOULD_CHANGE_IT,
            *decision.NOT_SHOWN,
            *(why for _, why in parts(found).values()),
        ]
    )
    for words in ("40%", "45%", "close the store", "guaranteed", "proves", "habit was"):
        assert words not in everything
    assert "Launching night delivery was not an experiment" in everything


# --- Advice that the results no longer support ---------------------------------------------------


def of(found, city, fee, view, **values):
    found[0].results[view, fee, city].update(values)


BROKEN = {
    "the limits of Bengaluru": lambda f: of(f, "Bengaluru", PAID, SHARE_LOST, widened_low=15_000.0),
    "both changes of Bengaluru together": lambda f: of(
        f, "Bengaluru", PAID, SHARE_LOST, night_store_cost=200_000.0
    ),
    "the goods margin that Bengaluru needs": lambda f: of(
        f, "Bengaluru", PAID, OFFICIAL, night_orders=2_000
    ),
    "its night orders cover ₹2,300 unless all refunds are lost": lambda f: of(
        f, "Bengaluru", PAID, ALL_LOST, result=1_000.0
    ),
    "₹25 earns more than free delivery": lambda f: f[1].effects[CONTRIBUTION].update(high=0.1),
    "a loss at ₹25 for all cities together": lambda f: f[0].projections[PAID].update(high=1.0),
    "a larger loss with free delivery": lambda f: f[0].projections[FREE].update(high=-400_000),
    "Mumbai cannot be told unless all refunds are lost": lambda f: of(
        f, "Mumbai", PAID, SHARE_LOST, conclusion="loses money"
    ),
    "the projection of Mumbai is close to zero": lambda f: of(
        f, "Mumbai", PAID, OFFICIAL, result=38_000.0
    ),
    "Gurugram and Hyderabad lose at both fees": lambda f: of(
        f, "Hyderabad", FREE, ALL_LOST, conclusion="cannot tell"
    ),
    "free delivery is lower still": lambda f: of(f, "Gurugram", FREE, OFFICIAL, result=-1.0),
    "their night orders earn something before store costs": lambda f: of(
        f, "Hyderabad", PAID, ALL_LOST, contribution=-1.0
    ),
}
OTHER_CITY = [
    # Each view counts: 22% of refunds lost, and an amount below nothing if all are lost.
    (
        "its night orders cover ₹2,300 unless all refunds are lost",
        lambda f: of(f, "Bengaluru", PAID, SHARE_LOST, result=-1_000.0),
    ),
    (
        "its night orders cover ₹2,300 unless all refunds are lost",
        lambda f: of(f, "Bengaluru", PAID, ALL_LOST, result=-600_000.0),
    ),
    (
        "both changes of Bengaluru together",
        lambda f: of(f, "Bengaluru", PAID, SHARE_LOST, widened_low=-500.0),
    ),
    ("free delivery is lower still", lambda f: of(f, "Hyderabad", FREE, OFFICIAL, result=-1.0)),
    (
        "the limits of Bengaluru",
        lambda f: of(f, "Bengaluru", PAID, ALL_LOST, widened_high=-12_000.0),
    ),
    # Each of the next two moves one limit alone: 58% and then 6%.
    ("the limits of Bengaluru", lambda f: of(f, "Bengaluru", PAID, ALL_LOST, result=-70_000.0)),
    (
        "the limits of Bengaluru",
        lambda f: of(f, "Bengaluru", PAID, OFFICIAL, night_store_cost=400_000.0),
    ),
    (
        "both changes of Bengaluru together",
        lambda f: of(f, "Bengaluru", PAID, SHARE_LOST, widened_low=-1.0),
    ),
    (
        "the projection of Mumbai is close to zero",
        lambda f: of(f, "Mumbai", PAID, OFFICIAL, result=-30_000.0),
    ),
]


for _city in ("Gurugram", "Hyderabad"):
    OTHER_CITY += [
        (
            "Gurugram and Hyderabad lose at both fees",
            lambda f, city=_city, fee=fee: of(f, city, fee, OFFICIAL, conclusion="cannot tell"),
        )
        for fee in (PAID, FREE)
    ]
    OTHER_CITY += [
        (
            "their night orders earn something before store costs",
            lambda f, city=_city, view=view: of(f, city, PAID, view, contribution=-1.0),
        )
        for view in (OFFICIAL, SHARE_LOST, ALL_LOST)
    ]


def test_the_approved_results_support_the_advice(found):
    decision.check_words(*found)


@pytest.mark.parametrize(("claim", "damage"), [*BROKEN.items(), *OTHER_CITY])
def test_results_that_no_longer_support_the_advice_stop(found, claim, damage):
    damage(found)
    with pytest.raises(WordsNoLongerFit, match=f"does not fit the results: .*{claim}"):
        decision.check_words(*found)
