"""What night delivery earns and costs, in words: per order, by city and hour, and at each fee.

Nothing is estimated here. The figures come from unit_economics.json, fee_decision.json and
experiment.json. This file selects them, rounds them and adds the words. All that it works out
are differences, products and quotients of saved figures. `check_words` stops the app if new
results no longer fit the fixed sentences.
"""

from dataclasses import dataclass
from typing import Any

import pandas as pd

from nightowl.dashboard import CITIES, DAY, NIGHT, NIGHT_HOURS
from nightowl.dashboard_experiment import aloud, joined, range_text
from nightowl.review import count, needed, rupees, whole_rupees
from nightowl.saved_words import WordsNoLongerFit, require

# As fee_decision.json calls them. That module needs scipy, which the app does without.
TODAY, PAID, FREE = "today's mix", "everyone pays ₹25", "everyone free"
OFFICIAL, SHARE_LOST, ALL_LOST = "official", "after 22% of refunds", "after all refunds"
VIEWS = (OFFICIAL, SHARE_LOST, ALL_LOST)
EARNS, LOSES, CANNOT_TELL = "earns money", "loses money", "cannot tell"
# On the pages a projection never sounds like something that happened.
IN_WORDS = {EARNS: "Would earn", LOSES: "Would lose", CANNOT_TELL: "Cannot tell"}
ALL_CITIES = "All cities"
UNKNOWN = "Unknown"
FEE = 25
STORE_COST_A_NIGHT = 2_300
# Rupees per delivery and hour of the day, from the cost sheet.
NIGHT_RIDER, EDGE_RIDER, DAY_RIDER = 58, 42, 34
EDGE_HOURS = (4, 5, 22, 23)

NIGHT_IN_SHORT = (
    "A night order is smaller than a day order and costs more to deliver. It still earns "
    "something, but the night stores cost more than all night orders earn together."
)
SAME_BEFORE_STORES = (
    "Before the store cost, a night order earns about the same in every city. The difference is "
    "how many orders share the cost of a store."
)
CITIES_IN_SHORT = (
    "The projection says: with ₹25 for everyone, Bengaluru would have covered its night stores "
    "before refunds, but not if Zippto bore all refunds. For Mumbai the data cannot tell. Gurugram "
    "and Hyderabad would not have covered them. With free delivery for everyone, no city would."
)
COVERED_COST = (
    "This is only the ₹25 projection from above, before refunds, written as a cost per store and "
    "night. **Nothing in the data shows that a store can be run at such a cost.** For Bengaluru, "
    "the amount falls below ₹2,300 if all refund value is lost."
)
NO_DAY_STORE_COST = (
    "**The day store cost is unknown, not zero.** The data does not have it. So the two columns "
    "can only be compared down to the direct contribution, and nobody can say from this data what "
    "a day order finally earns."
)
HOURLY_WARNING = (
    "**The store cost of an hour is not money to save.** A night store costs ₹2,300 a night, and "
    "that one bill is split over the hours by their orders. Closing one hour would not by itself "
    "save its share."
)
# In words, because some screen readers leave out a minus before ₹.
HOURLY_LOSSES = (
    "**Every amount in this table is a loss** per night order, after a share of the night store "
    "cost."
)
CITY_LOSSES = "**In both “After store cost” columns, every amount is a loss.**"
REFUND_LOSSES = "**Every amount in this table is a loss,** with or without refunds."
PROJECTION = (
    "**Only the first column happened. The other two are projections, not measured effects.** They "
    "give every user of a city the average contribution of the users there who had that fee. They "
    "describe these eight weeks and are not a forecast."
)
NOT_BY_CITY = (
    "**No figure here is the effect of the fee in one city.** The experiment measured one effect, "
    "for all cities together."
)
ASSUMED = [
    "The orders of one group did not change those of the other, although both shared stores and "
    "riders.",
    "Stores and riders could have handled the orders, and the fixed costs stay as they are.",
    "The users of a city who had one fee stand for all users of that city, and people keep "
    "ordering in their own city. The two groups were not quite alike before the launch, and the "
    "projections do not correct for that.",
]
RANGES = (
    "The ranges of the cities are widened so that all eight statements, four cities at two fees, "
    "hold together at least about 95 times in 100. The eight are the results before refunds. The "
    "ranges after refunds are widened in the same way, but are not among the eight. All ranges "
    "cover chance only, not another season or a wrong assumption."
)
EARNS_MEANS = (
    "**“Would earn” means only that night orders would cover the night stores.** Costs such as "
    "marketing, support and technology are not in the data. **“Cannot tell”** means that the range "
    "holds both a gain and a loss."
)
FEE_CAPTION = (
    "Weeks 9 to 16, after the night store cost and before refunds. The range in brackets shows how "
    "far chance alone could move a figure. The ranges of the four cities are wider than usual, so "
    "that all of them can be relied on together."
)
READ_RANGES = (
    "A line that crosses ₹0 means that we cannot tell. With 22% of refunds lost, the line of "
    "Bengaluru ends just above ₹0. ₹1 lakh is ₹1,00,000."
)
ROUNDED = "Every amount is rounded on its own, so a column can be one paisa off."
REFUNDS_OPEN = (
    "**Refunds decide a lot.** The data does not say who bears them. The official result leaves "
    "them out. 22% of their value is lost if Zippto loses only its own margin on the goods, and "
    "all of it if Zippto pays every refund itself."
)

Row = dict[str, Any]


@dataclass(frozen=True)
class Margins:
    """The saved rows that the pages show, by name."""

    periods: dict[str, Row]
    night: Row
    cities: dict[str, Row]
    hours: dict[tuple[str, str], Row]
    break_even: dict[str, Row]
    results: dict[tuple[str, str, str], Row]
    projections: dict[str, Row]  # for all cities together, as in the M4 readout
    added_up: dict[str, float]  # the four cities, which differ a little from it
    fees: dict[str, Row]
    rider_by_hour: list[float]
    bengaluru_last_week: Row


def read_margins(
    economics: Row, experiment: dict[str, list[Row]], decision: dict[str, list[Row]]
) -> Margins:
    """From the whole of unit_economics.json and the tables of the other two files."""
    tables = economics["tables"]
    scenario = {"control": PAID, "free_delivery": FREE}
    return Margins(
        periods={row["period"]: row for row in tables["period"]},
        night=tables["night_total"][0],
        cities={row["city"]: row for row in tables["night_by_city"]},
        hours={(row["city"], row["hour_band"]): row for row in tables["night_by_city_hour"]},
        break_even={row["city"]: row for row in tables["break_even"]},
        results={
            (row["view"], row["scenario"], row["city"]): row for row in decision["city_results"]
        },
        projections={scenario[row["experiment_group"]]: row for row in experiment["projection"]},
        added_up={row["scenario"]: row["sum_of_cities"] for row in decision["network"]},
        fees={row["experiment_group"]: row for row in decision["fees"]},
        rider_by_hour=economics["costs"]["rider_by_hour"],
        bengaluru_last_week=max(
            (row for row in tables["night_by_city_week"] if row["city"] == "Bengaluru"),
            key=lambda row: row["week"],
        ),
    )


# --- From the order value to the contribution --------------------------------------------------


def build_up(found: Margins, per_order: bool = True) -> pd.DataFrame:
    """Every step from the order value to what is left, for night and day."""
    night, day = (_steps(found.periods[period], per_order) for period in (NIGHT, DAY))
    write = rupees if per_order else whole_rupees
    share = found.night["orders"] if per_order else 1
    rows = [
        (name, *(joined(write(value)) for value in values))
        for name, *values in zip(STEPS, night, day, strict=True)
    ]
    rows += [
        ("Minus night store cost", joined(write(-found.night["store_cost"] / share)), UNKNOWN),
        (
            "**Contribution after store cost**",
            joined(write(found.night["margin"] / share)),
            UNKNOWN,
        ),
    ]
    return pd.DataFrame(rows, columns=["Per order" if per_order else "Eight weeks", "Night", "Day"])


STEPS = (
    "Order value (GMV)",
    "Minus discounts",
    "Order value after discounts",
    "Goods margin: 22% of that",
    "Plus delivery fee",
    "Minus rider",
    "Minus packaging",
    "**Direct contribution, before store costs**",
)


def _steps(row: Row, per_order: bool) -> list[float]:
    share = row["orders"] if per_order else 1
    values = (
        row["gmv"],
        -row["discount"],
        row["gmv"] - row["discount"],
        row["goods_margin"],
        row["delivery_fee"],
        -row["rider_cost"],
        -row["packaging_cost"],
        row["direct_contribution"],
    )
    return [value / share for value in values]


def night_steps(found: Margins) -> tuple[list[str], list[float], list[str]]:
    """The chart of one night order: names, values, and labels that end with what is left."""
    row = found.night
    names = ["Goods margin", "Delivery fee", "Rider", "Packaging", "Night store cost"]
    values = [
        row["goods_margin_per_order"],
        row["delivery_fee_per_order"],
        -row["rider_cost_per_order"],
        -row["packaging_cost_per_order"],
        -row["store_cost_per_order"],
    ]
    return names, values, [rupees(value) for value in (*values, row["margin_per_order"])]


def rider_point(found: Margins) -> str:
    night, day = (found.periods[period]["rider_cost_per_order"] for period in (NIGHT, DAY))
    return (
        f"**The rider costs {rupees(night - day)} more per order at night:** {rupees(night)} "
        f"against {rupees(day)} on average in the day. The cost sheet sets ₹{NIGHT_RIDER} from "
        f"00:00 to 03:59, ₹{EDGE_RIDER} from 04:00 to 05:59 and from 22:00 to 23:59, and "
        f"₹{DAY_RIDER} at all other times."
    )


def waived_point(found: Margins) -> str:
    free = found.fees["free_delivery"]["night_orders"]
    return (
        f"**Delivery fees not collected: {whole_rupees(free * FEE)}.** The experiment gave "
        f"{count(free)} night orders free delivery instead of a ₹{FEE} fee. This is not what a fee "
        "would have earned: with a fee, some of these orders would not have been placed."
    )


# --- By city and by hour -------------------------------------------------------------------------


def city_steps(found: Margins) -> pd.DataFrame:
    """What each city had left, and why. The result comes first, in sight on a phone."""
    rows = [(city, found.cities[city]) for city in in_order(found)]
    return pd.DataFrame(
        [
            (
                name,
                joined(rupees(row["margin_per_order"])),
                joined(whole_rupees(row["margin"])),
                joined(rupees(row["direct_contribution_per_order"])),
                joined(rupees(-row["store_cost_per_order"])),
                count(row["orders"]),
            )
            for name, row in [*rows, (ALL_CITIES, found.night)]
        ],
        columns=[
            "City",
            "After store cost, per order",
            "After store cost, eight weeks",
            "Direct contribution per order",
            "Night store cost per order",
            "Night orders",
        ],
    )


def bengaluru_trend(found: Margins) -> str:
    """Approved with the sentence about ₹4 (D18): it may not stand without this."""
    last = joined(rupees(found.bengaluru_last_week[AFTER]))
    return f"This trend is uncertain: the final week improved to {last} per order."


def in_order(found: Margins) -> list[str]:
    """The cities as on the Overview: the smallest loss per order first."""
    return sorted(CITIES, key=lambda city: -found.cities[city]["margin_per_order"])


BEFORE, AFTER = "direct_contribution_per_order", "margin_per_order"
REFUND_COLUMNS = (
    AFTER,
    "margin_after_22pct_refunds_per_order",
    "margin_after_100pct_refunds_per_order",
)


def by_hour(found: Margins, column: str) -> pd.DataFrame:
    """Rupees per order for each city and night hour, before or after the store cost."""
    rows = [
        (
            city,
            *(joined(rupees(found.hours[city, hour][column])) for hour in NIGHT_HOURS),
        )
        for city in in_order(found)
    ]
    hours = [f"{hour}:00 to {hour}:59" for hour in NIGHT_HOURS]
    return pd.DataFrame(rows, columns=["City", *hours])


def break_even_table(found: Margins) -> pd.DataFrame:
    """How many orders a store had per night, and how many would have paid for it."""
    return pd.DataFrame(
        [
            (
                city,
                needed(row["orders_per_store_night"]),
                needed(row["break_even_orders"]),
                f"{count(row['store_nights_covering_cost'])} of {count(row['store_nights'])}",
            )
            for city, row in (
                (ALL_CITIES if city == "All" else city, found.break_even[city])
                for city in (*in_order(found), "All")
            )
        ],
        columns=[
            "City",
            "Orders per store and night",
            "Needed to cover ₹2,300",
            "Store-nights that covered it",
        ],
    )


# --- At each fee ---------------------------------------------------------------------------------


FEE_COLUMNS = ["City", "What happened", "Projected: all pay ₹25", "Projected: free for all"]


def fee_table(found: Margins) -> pd.DataFrame:
    """What was left after the night stores, and what each fee would have left. No refunds."""
    rows = [
        (city, *(result_text(found.results[OFFICIAL, fee, city]) for fee in (TODAY, PAID, FREE)))
        for city in in_order(found)
    ]
    rows.append(
        (
            ALL_CITIES,
            joined(whole_rupees(found.night["margin"])),
            *(_network_text(found.projections[fee]) for fee in (PAID, FREE)),
        )
    )
    return pd.DataFrame(rows, columns=FEE_COLUMNS)


def refund_table(found: Margins, fee: str) -> pd.DataFrame:
    """The same result under the three ways to count refunds."""
    rows = [
        (city, *(result_text(found.results[view, fee, city]) for view in VIEWS))
        for city in in_order(found)
    ]
    return pd.DataFrame(
        rows,
        columns=[
            "City",
            "Before refunds (official)",
            "If 22% of refund value is lost",
            "If all refund value is lost",
        ],
    )


def refunds_per_order(found: Margins) -> pd.DataFrame:
    """What a night order left in fact, with and without refunds."""
    rows = [(city, found.cities[city]) for city in in_order(found)]
    return pd.DataFrame(
        [
            (name, *(joined(rupees(row[column])) for column in REFUND_COLUMNS))
            for name, row in [*rows, (ALL_CITIES, found.night)]
        ],
        columns=[
            "After store cost, per night order",
            "Before refunds (official)",
            "If 22% of refund value is lost",
            "If all refund value is lost",
        ],
    )


def result_text(row: Row) -> str:
    """A projection starts with what it would mean. What happened has no range."""
    if row["scenario"] == TODAY:
        return joined(whole_rupees(row["result"]))
    return f"{IN_WORDS[row['conclusion']]}: {amount(row)}"


def amount(row: Row) -> str:
    """A projected result with its widened range."""
    return _with_range(row["result"], row["widened_low"], row["widened_high"])


def _network_text(row: Row) -> str:
    return f"{IN_WORDS[_word(row['low'], row['high'])]}: {network_amount(row)}"


def network_amount(row: Row) -> str:
    return _with_range(row["network_result"], row["low"], row["high"])


def _with_range(value: float, low: float, high: float) -> str:
    return f"{joined(whole_rupees(value))} ({range_text(whole_rupees(low), whole_rupees(high))})"


def _word(low: float, high: float) -> str:
    if low > 0:
        return EARNS
    return LOSES if high < 0 else CANNOT_TELL


def bengaluru_point(found: Margins) -> str:
    """Bengaluru's gain never stands without the two refund views."""
    official, some, everything = (found.results[view, PAID, "Bengaluru"] for view in VIEWS)
    return (
        "**Bengaluru's projected gain depends on refunds.** At ₹25 for everyone it is "
        f"{amount(official)} before refunds, {amount(some)} if 22% of refund value is "
        f"lost, and {amount(everything)} if all of it is lost."
    )


def adding_up_point(found: Margins) -> str:
    """Why the four cities do not add up to the last row."""
    gap = abs(found.added_up[PAID] - found.projections[PAID]["network_result"])
    return (
        "The last row is the projection for all users together, with its ordinary 95% range. At "
        f"₹25 it differs by {whole_rupees(gap)} from the four cities added up, because the cities "
        "are not quite equally represented in the two groups."
    )


def interval_rows(found: Margins) -> tuple[list[str], list[float], list[tuple[float, float]]]:
    """Every city at ₹25 under the three refund views, for one chart. No view stands alone."""
    names = {
        OFFICIAL: "before refunds",
        SHARE_LOST: "22% of refunds lost",
        ALL_LOST: "all refunds lost",
    }
    rows = [
        (f"{city}, {name}", found.results[view, PAID, city])
        for city in in_order(found)
        for view, name in names.items()
    ]
    return (
        [name for name, _ in rows],
        [row["result"] for _, row in rows],
        [(row["widened_low"], row["widened_high"]) for _, row in rows],
    )


def interval_texts(found: Margins) -> list[str]:
    """What the pointer shows on each dot."""
    return [amount(found.results[view, PAID, city]) for city in in_order(found) for view in VIEWS]


def intervals_spoken(found: Margins) -> str:
    """The chart in words, for a screen reader."""
    names, *_ = interval_rows(found)
    rows = (f"{name} {text}" for name, text in zip(names, interval_texts(found), strict=True))
    return aloud("Projected result if everyone paid ₹25: " + "; ".join(rows))


def covered_cost(found: Margins, city: str, end: str = "result", view: str = OFFICIAL) -> float:
    """The projection at ₹25 as a cost per store and night that it would just cover."""
    row = found.results[view, PAID, city]
    return (row[end] + row["night_store_cost"]) / found.break_even[city]["store_nights"]


def store_cost_table(found: Margins) -> pd.DataFrame:
    """What a night store could cost at ₹25, beside what it costs."""
    rows = []
    for city in in_order(found):
        ends = (covered_cost(found, city, end) for end in ("result", "widened_low", "widened_high"))
        now = found.results[OFFICIAL, PAID, city]["night_store_cost"]
        nights = found.break_even[city]["store_nights"]
        rows.append((city, _with_range(*ends), whole_rupees(now / nights)))
    return pd.DataFrame(
        rows, columns=["City", "Store cost per night that ₹25 would just cover", "Cost now"]
    )


# --- Do the words still fit? ---------------------------------------------------------------------


def every_text(found: Margins) -> list[object]:
    """Everything the pages take from here, so that a missing number is noticed at the start."""
    return [
        *(build_up(found, per_order) for per_order in (True, False)),
        *(by_hour(found, column) for column in (BEFORE, AFTER)),
        *(refund_table(found, fee) for fee in (TODAY, PAID, FREE)),
        *(
            build(found)
            for build in (
                night_steps,
                rider_point,
                waived_point,
                city_steps,
                break_even_table,
                fee_table,
                refunds_per_order,
                bengaluru_point,
                bengaluru_trend,
                adding_up_point,
                interval_rows,
                intervals_spoken,
                store_cost_table,
            )
        ),
    ]


def check_words(found: Margins) -> None:
    """Stop if new results would contradict a sentence above. Numbers may change, claims not."""
    rates = dict(enumerate(found.rider_by_hour))
    expected = {
        hour: NIGHT_RIDER if hour < 4 else EDGE_RIDER if hour in EDGE_HOURS else DAY_RIDER
        for hour in range(24)
    }
    projected = [row for row in found.results.values() if row["scenario"] != TODAY]
    night, day = (found.periods[period] for period in (NIGHT, DAY))
    earned = [row[BEFORE] for row in found.cities.values()]
    claims = {
        "the rider costs of the cost sheet": rates == expected,
        "the fees of the experiment": {
            group: row["assigned_fee"] for group, row in found.fees.items()
        }
        == {"free_delivery": 0, "control": FEE},
        "every night order paid the fee of its group": all(
            row["night_orders"] == row["at_assigned_fee"] for row in found.fees.values()
        ),
        "each word fits its range": all(
            row["conclusion"] == _word(row["widened_low"], row["widened_high"]) for row in projected
        ),
        "each result stands in its range": all(
            row["widened_low"] <= row["low"] <= row["result"] <= row["high"] <= row["widened_high"]
            for row in projected
        ),
        "each lost refund makes the result worse": all(
            found.results[OFFICIAL, fee, city]["result"]
            > found.results[SHARE_LOST, fee, city]["result"]
            > found.results[ALL_LOST, fee, city]["result"]
            for fee in (TODAY, PAID, FREE)
            for city in CITIES
        ),
        "the final week of Bengaluru improved": found.bengaluru_last_week["week"] == 16
        and -4 < found.bengaluru_last_week[AFTER] < 0,
        "Bengaluru gains unless all refunds are lost": [
            found.results[view, PAID, "Bengaluru"]["conclusion"] for view in VIEWS
        ]
        == [EARNS, EARNS, LOSES],
        "only Bengaluru covers its night stores at ₹25": {
            city: found.results[OFFICIAL, PAID, city]["conclusion"] for city in CITIES
        }
        == {
            "Bengaluru": EARNS,
            "Mumbai": CANNOT_TELL,
            "Gurugram": LOSES,
            "Hyderabad": LOSES,
        },
        "no city covers them with free delivery": all(
            found.results[view, FREE, city]["conclusion"] == LOSES
            for view in VIEWS
            for city in CITIES
        ),
        "a night order is smaller and costs more to deliver": night["gmv_per_order"]
        < day["gmv_per_order"]
        and night["rider_cost_per_order"] > day["rider_cost_per_order"],
        "a night order earns something before store costs": night[BEFORE] > 0,
        "the night stores cost more than the orders earn": found.night[AFTER] < 0,
        "about the same in every city before store costs": max(earned) / min(earned) < 1.05,
        "every city lost money, with and without refunds": all(
            row[column] < 0
            for row in (*found.cities.values(), found.night)
            for column in REFUND_COLUMNS
        ),
        "no city covers its share of the store cost in any hour": all(
            found.hours[city, hour][AFTER] < 0 for city in CITIES for hour in NIGHT_HOURS
        ),
        "four night stores in each city": all(
            row["store_nights"] == 4 * 56 for name, row in found.break_even.items() if name != "All"
        ),
    }
    require(claims, "the text about costs and fees does not fit", WordsNoLongerFit)
