"""Costs, cities and fees in words: every number shown, and a stop where a sentence is false."""

import copy

import pytest

from nightowl import dashboard_margins as margins
from nightowl import dashboard_views
from nightowl.config import OUTPUT_DIR
from nightowl.dashboard import CITIES, NIGHT_HOURS
from nightowl.dashboard_margins import ALL_LOST, FREE, OFFICIAL, PAID, SHARE_LOST, TODAY
from nightowl.saved_words import WordsNoLongerFit

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)


@pytest.fixture(scope="module")
def approved():
    return dashboard_views.load(OUTPUT_DIR).margins


@pytest.fixture
def found(approved):
    """A copy that a test may change."""
    return copy.deepcopy(approved)


def plain(text: str) -> str:
    return text.replace("\u2060", "")


def cells(table) -> list[list[str]]:
    return [[plain(cell) for cell in row] for row in table.to_numpy().tolist()]


# --- What the pages show -----------------------------------------------------------------------


def test_the_names_are_those_of_the_saved_results():
    """They are written again, because the module that makes them needs scipy."""
    from nightowl import fee_decision

    assert list(fee_decision.VIEWS) == list(margins.VIEWS)
    assert fee_decision.TODAY == TODAY
    assert fee_decision.SCENARIOS == {"control": PAID, "free_delivery": FREE}
    assert fee_decision.CANNOT_TELL == margins.CANNOT_TELL
    for low, high in ((1, 2), (-2, -1), (-1, 1), (0, 1), (-1, 0)):
        assert fee_decision.money_word(low, high) == margins._word(low, high)


def test_from_the_order_value_to_what_is_left(found):
    table = margins.build_up(found)
    assert list(table) == ["Per order", "Night", "Day"]
    assert cells(table) == [
        ["Order value (GMV)", "₹475.08", "₹575.30"],
        ["Minus discounts", "-₹10.84", "-₹11.73"],
        ["Order value after discounts", "₹464.24", "₹563.57"],
        ["Goods margin: 22% of that", "₹102.13", "₹123.99"],
        ["Plus delivery fee", "₹11.58", "₹15.00"],
        ["Minus rider", "-₹58.00", "-₹34.81"],
        ["Minus packaging", "-₹7.00", "-₹7.00"],
        ["**Direct contribution, before store costs**", "₹48.71", "₹97.17"],
        ["Minus night store cost", "-₹70.23", "Unknown"],
        ["**Contribution after store cost**", "-₹21.52", "Unknown"],
    ]
    total = margins.build_up(found, per_order=False)
    assert list(total) == ["Eight weeks", "Night", "Day"]
    assert cells(total)[-3:] == [
        ["**Direct contribution, before store costs**", "₹14,29,287", "₹1,40,30,314"],
        ["Minus night store cost", "-₹20,60,800", "Unknown"],
        ["**Contribution after store cost**", "-₹6,31,513", "Unknown"],
    ]
    assert margins.UNKNOWN == dashboard_views.UNKNOWN


def test_the_steps_of_the_chart_end_at_what_is_left(found):
    names, values, texts = margins.night_steps(found)
    assert names == ["Goods margin", "Delivery fee", "Rider", "Packaging", "Night store cost"]
    assert sum(values) == pytest.approx(-21.5218, abs=1e-4)
    assert texts == ["₹102.13", "₹11.58", "-₹58.00", "-₹7.00", "-₹70.23", "-₹21.52"]


def test_rider_and_waived_fees_with_their_limits(found):
    rider, waived = plain(margins.rider_point(found)), margins.waived_point(found)
    assert "₹23.19 more per order at night:** ₹58.00 against ₹34.81" in rider
    assert "₹42 from 04:00 to 05:59 and from 22:00 to 23:59, and ₹34 at all other" in rider
    assert "₹3,93,850" in waived and "15,754 night orders" in waived
    assert "This is not what a fee would have earned" in waived


def test_each_city_before_and_after_the_store_cost(found):
    table = margins.city_steps(found)
    assert list(table)[1:] == [
        "After store cost, per order",
        "After store cost, eight weeks",
        "Direct contribution per order",
        "Night store cost per order",
        "Night orders",
    ]
    assert cells(table) == [
        ["Bengaluru", "-₹1.77", "-₹17,816", "₹49.39", "-₹51.16", "10,070"],
        ["Mumbai", "-₹9.41", "-₹84,422", "₹48.01", "-₹57.42", "8,973"],
        ["Gurugram", "-₹50.65", "-₹2,65,380", "₹47.68", "-₹98.34", "5,239"],
        ["Hyderabad", "-₹52.14", "-₹2,63,896", "₹49.65", "-₹101.80", "5,061"],
        ["All cities", "-₹21.52", "-₹6,31,513", "₹48.71", "-₹70.23", "29,343"],
    ]


def test_each_city_and_hour_before_and_after(found):
    before, after = (margins.by_hour(found, x) for x in (margins.BEFORE, margins.AFTER))
    hours = [f"0{hour}:00 to 0{hour}:59" for hour in range(4)]
    assert list(before) == list(after) == ["City", *hours]
    assert cells(before)[0] == ["Bengaluru", "₹49.66", "₹48.56", "₹50.03", "₹49.60"]
    assert cells(after) == [
        ["Bengaluru", "-₹1.42", "-₹2.66", "-₹1.03", "-₹1.88"],
        ["Mumbai", "-₹9.23", "-₹9.40", "-₹10.43", "-₹8.35"],
        ["Gurugram", "-₹51.21", "-₹50.70", "-₹50.17", "-₹49.27"],
        ["Hyderabad", "-₹52.16", "-₹52.90", "-₹50.72", "-₹52.47"],
    ]
    assert "is not money to save" in margins.HOURLY_WARNING


def test_a_table_of_losses_says_so_in_words(found):
    """Some screen readers leave out a minus before ₹. Then a loss would sound like a gain."""
    for words, table in (
        (margins.HOURLY_LOSSES, margins.by_hour(found, margins.AFTER).iloc[:, 1:]),
        (margins.CITY_LOSSES, margins.city_steps(found).iloc[:, 1:3]),
        (margins.REFUND_LOSSES, margins.refunds_per_order(found).iloc[:, 1:]),
    ):
        # A sentence about the whole table would be false where a column is no loss.
        whole = words != margins.CITY_LOSSES
        assert ("every amount in this table is a loss" in words.lower()) == whole
        assert all(value.startswith("-\u2060₹") for value in table.to_numpy().ravel())
    assert margins.CITY_LOSSES.startswith("**In both “After store cost” columns, every amount is")
    steps = margins.city_steps(found)
    named = [column for column in steps if column.startswith("After store cost")]
    assert named == list(steps.columns[1:3])
    assert "Closing one hour would not by itself save its share" in margins.HOURLY_WARNING


def test_orders_that_would_pay_for_a_store(found):
    assert cells(margins.break_even_table(found)) == [
        ["Bengaluru", "45.0", "46.6", "98 of 224"],
        ["Mumbai", "40.1", "47.9", "42 of 224"],
        ["Gurugram", "23.4", "48.2", "0 of 224"],
        ["Hyderabad", "22.6", "46.3", "1 of 224"],
        ["All cities", "32.7", "47.2", "141 of 896"],
    ]


def test_each_fee_with_its_word_and_range(found):
    table = margins.fee_table(found)
    assert list(table) == [
        *("City", "What happened", "Projected: all pay ₹25", "Projected: free for all")
    ]
    rows = cells(table)
    assert [row[2] for row in rows] == [
        "Would earn: ₹75,430 (₹29,383 to ₹1,21,478)",
        "Cannot tell: -₹6,086 (-₹49,088 to ₹36,917)",
        "Would lose: -₹2,26,502 (-₹2,59,065 to -₹1,93,940)",
        "Would lose: -₹2,10,871 (-₹2,44,460 to -₹1,77,282)",
        "Would lose: -₹3,68,266 (-₹4,24,491 to -₹3,12,040)",
    ]
    assert all(row[3].startswith("Would lose: -₹") for row in rows)
    assert rows[-1][1:] == ["-₹6,31,513", rows[-1][2], rows[-1][3]]
    assert rows[-1][3] == "Would lose: -₹8,92,316 (-₹9,34,815 to -₹8,49,817)"
    assert "differs by ₹237 from the four cities" in margins.adding_up_point(found)


def test_refunds_at_each_fee(found):
    columns = ["Before refunds (official)", "If 22% of refund value is lost"]
    columns.append("If all refund value is lost")
    paid, free, today = (margins.refund_table(found, fee) for fee in (PAID, FREE, TODAY))
    assert list(paid) == list(free) == list(today) == ["City", *columns]
    assert cells(paid)[:2] == [
        [
            "Bengaluru",
            "Would earn: ₹75,430 (₹29,383 to ₹1,21,478)",
            "Would earn: ₹46,640 (₹2,373 to ₹90,907)",
            "Would lose: -₹55,433 (-₹1,01,828 to -₹9,037)",
        ],
        [
            "Mumbai",
            "Cannot tell: -₹6,086 (-₹49,088 to ₹36,917)",
            "Cannot tell: -₹30,530 (-₹71,870 to ₹10,809)",
            "Would lose: -₹1,17,197 (-₹1,59,002 to -₹75,393)",
        ],
    ]
    assert cells(today)[0] == ["Bengaluru", "-₹17,816", "-₹47,253", "-₹1,51,621"]
    per_order = margins.refunds_per_order(found)
    assert list(per_order) == ["After store cost, per night order", *columns]
    assert cells(per_order)[-1] == ["All cities", "-₹21.52", "-₹24.36", "-₹34.44"]


def test_the_gain_of_bengaluru_never_stands_alone(found):
    text = plain(margins.bengaluru_point(found))
    for words in (
        "₹75,430 (₹29,383 to ₹1,21,478) before refunds",
        "₹46,640 (₹2,373 to ₹90,907) if 22% of refund value is lost",
        "-₹55,433 (-₹1,01,828 to -₹9,037) if all of it is lost",
    ):
        assert words in text


def test_the_trend_of_bengaluru_is_called_uncertain(found):
    trend = plain(margins.bengaluru_trend(found))
    assert trend == "This trend is uncertain: the final week improved to -₹0.67 per order."


def test_the_chart_of_ranges_has_every_city_and_view(found):
    names, values, ranges = margins.interval_rows(found)
    assert names[:3] == [
        "Bengaluru, before refunds",
        "Bengaluru, 22% of refunds lost",
        "Bengaluru, all refunds lost",
    ]
    assert len(names) == len(set(names)) == len(values) == len(ranges) == 12
    assert [round(value) for value in values[:4]] == [75430, 46640, -55433, -6086]
    assert all(low < value < high for value, (low, high) in zip(values, ranges, strict=True))
    texts = [plain(text) for text in margins.interval_texts(found)]
    assert texts[3] == "-₹6,086 (-₹49,088 to ₹36,917)"
    spoken = plain(margins.intervals_spoken(found))
    for name, text in zip(names, texts, strict=True):
        assert f"{name} {text}".replace("-₹", "minus ₹") in spoken
    assert "-" not in spoken.replace("-\u2060", "-")  # some screen readers leave a minus out


def test_the_store_cost_that_the_fee_would_just_cover(found):
    table = margins.store_cost_table(found)
    assert list(table)[1:] == ["Store cost per night that ₹25 would just cover", "Cost now"]
    assert cells(table) == [
        ["Bengaluru", "₹2,637 (₹2,431 to ₹2,842)", "₹2,300"],
        ["Mumbai", "₹2,273 (₹2,081 to ₹2,465)", "₹2,300"],
        ["Gurugram", "₹1,289 (₹1,143 to ₹1,434)", "₹2,300"],
        ["Hyderabad", "₹1,359 (₹1,209 to ₹1,509)", "₹2,300"],
    ]


def test_the_fixed_sentences_keep_their_limits():
    assert "unknown, not zero" in margins.NO_DAY_STORE_COST
    assert "projections, not measured effects" in margins.PROJECTION
    assert "No figure here is the effect of the fee in one city" in margins.NOT_BY_CITY
    assert "does not say who bears them" in margins.REFUNDS_OPEN
    assert "chance only" in margins.RANGES
    assert "means only that night orders would cover the night stores" in margins.EARNS_MEANS
    assert "holds both a gain and a loss" in margins.EARNS_MEANS
    assert "The eight are the results before refunds" in margins.RANGES
    assert "are not among the eight" in margins.RANGES


# --- Sentences that would no longer be true ------------------------------------------------------


def of(found, city, fee=PAID, view=OFFICIAL, **values):
    found.results[view, fee, city].update(values)


def replace(found, name, value):
    object.__setattr__(found, name, value)


BROKEN = {
    "each lost refund makes the result worse": lambda f: of(
        f, "Mumbai", view=SHARE_LOST, result=0.0
    ),
    "the final week of Bengaluru improved": lambda f: f.bengaluru_last_week.update(
        margin_per_order=-5.0
    ),
    "the rider costs of the cost sheet": lambda f: replace(f, "rider_by_hour", [58.0] * 24),
    "the fees of the experiment": lambda f: f.fees["control"].update(assigned_fee=30),
    "every night order paid the fee of its group": lambda f: f.fees["control"].update(
        at_assigned_fee=1
    ),
    "each word fits its range": lambda f: of(f, "Mumbai", conclusion="loses money"),
    "each result stands in its range": lambda f: of(f, "Mumbai", low=1.0),
    "Bengaluru gains unless all refunds are lost": lambda f: of(
        f, "Bengaluru", view=ALL_LOST, conclusion="cannot tell"
    ),
    "only Bengaluru covers its night stores at ₹25": lambda f: of(
        f, "Gurugram", conclusion="cannot tell"
    ),
    "no city covers them with free delivery": lambda f: of(
        f, "Mumbai", FREE, SHARE_LOST, conclusion="cannot tell"
    ),
    "a night order is smaller and costs more to deliver": lambda f: f.periods["night"].update(
        gmv_per_order=600.0
    ),
    "a night order earns something before store costs": lambda f: f.periods["night"].update(
        direct_contribution_per_order=-1.0
    ),
    "about the same in every city before store costs": lambda f: f.cities["Mumbai"].update(
        direct_contribution_per_order=40.0
    ),
    "no city covers its share of the store cost in any hour": lambda f: f.hours[
        "Bengaluru", "02"
    ].update(margin_per_order=0.5),
    "every city lost money, with and without refunds": lambda f: f.cities["Bengaluru"].update(
        margin_after_22pct_refunds_per_order=0.5
    ),
    "four night stores in each city": lambda f: f.break_even["Mumbai"].update(store_nights=280),
}
# Claims about every city, hour or view: one place that does not fit is enough.
EVERYWHERE = [
    *(
        (
            "no city covers its share of the store cost in any hour",
            lambda f, place=(city, hour): f.hours[place].update(margin_per_order=0.5),
        )
        for city in CITIES
        for hour in NIGHT_HOURS
    ),
    *(
        (
            "no city covers them with free delivery",
            lambda f, view=view, city=city: of(f, city, FREE, view, conclusion="cannot tell"),
        )
        for view in margins.VIEWS
        for city in CITIES
    ),
    *(
        (
            "each lost refund makes the result worse",
            lambda f, fee=fee, city=city, before=before, view=view: of(
                f, city, fee, view, result=f.results[before, fee, city]["result"] + 1
            ),
        )
        for fee in (TODAY, PAID, FREE)
        for city in CITIES
        for before, view in ((OFFICIAL, SHARE_LOST), (SHARE_LOST, ALL_LOST))
    ),
    *(
        (
            "the final week of Bengaluru improved",
            lambda f, values=values: f.bengaluru_last_week.update(values),
        )
        for values in ({"week": 15}, {"margin_per_order": 0.5})
    ),
    ("each result stands in its range", lambda f: of(f, "Mumbai", widened_low=-30_000.0)),
    ("each result stands in its range", lambda f: of(f, "Mumbai", widened_high=20_000.0)),
    (
        "Bengaluru gains unless all refunds are lost",
        lambda f: of(f, "Bengaluru", view=SHARE_LOST, conclusion="cannot tell"),
    ),
    (
        "the night stores cost more than the orders earn",
        lambda f: f.night.update(margin_per_order=1.0),
    ),
]


def test_the_approved_results_fit_every_sentence(found):
    margins.check_words(found)


@pytest.mark.parametrize(("claim", "damage"), [*BROKEN.items(), *EVERYWHERE])
def test_results_that_contradict_a_sentence_stop(found, claim, damage):
    damage(found)
    with pytest.raises(WordsNoLongerFit, match=f"does not fit: .*{claim}"):
        margins.check_words(found)


@pytest.mark.parametrize(
    ("name", "values", "claim"),
    [
        ("results", {"conclusion": "another word"}, "each word fits its range"),
        (
            "cities",
            {"direct_contribution_per_order": 40.0},
            "about the same in every city before store costs",
        ),
        ("fees", {"at_assigned_fee": 1}, "every night order paid the fee of its group"),
        ("break_even", {"store_nights": 280}, "four night stores in each city"),
    ],
)
def test_every_row_of_a_table_counts(approved, name, values, claim):
    """One row that does not fit is enough, whichever it is."""
    for key, row in getattr(approved, name).items():
        if row.get("scenario") == TODAY or key == "All":
            continue  # what happened has no range, and the claim is about each city
        found = copy.deepcopy(approved)
        getattr(found, name)[key].update(values)
        with pytest.raises(ValueError, match=f"does not fit: .*{claim}"):
            margins.check_words(found)


def test_the_rider_must_cost_more_at_night(found):
    found.periods["night"]["rider_cost_per_order"] = 30.0
    with pytest.raises(ValueError, match="costs more to deliver"):
        margins.check_words(found)


def test_a_missing_result_is_noticed(found):
    del found.results[SHARE_LOST, PAID, "Hyderabad"]
    with pytest.raises(KeyError, match="Hyderabad"):
        margins.every_text(found)
