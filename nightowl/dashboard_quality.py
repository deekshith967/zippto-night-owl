"""What the data cleaning found, changed and left alone, from the approved M1 results.

The table of steps comes from dashboard.json. The other figures are in no file that the app may
read, because their evidence stands beside single orders. They are written down once, in FACTS,
and a test on the real data compares each of them with that evidence.
"""

import pandas as pd

from nightowl.dashboard import Tables
from nightowl.review import count, rupees
from nightowl.saved_words import WordsNoLongerFit, require

RAW_ROWS, CLEAN_ORDERS = 340_249, 316_981
FACTS = {
    "raw_rows": RAW_ROWS,
    "clean_orders": CLEAN_ORDERS,
    "utc_rows": 102_224,
    "city_rows_changed": 102_359,
    "raw_test_rows": 917,
    "raw_cancelled_rows": 8_793,
    "night_orders_before_launch_if_unconverted": 3_413,
    "duplicates": 3_702,
    "duplicates_identical": 1_133,
    "duplicates_city": 1_022,
    "duplicates_time_source": 775,
    "duplicates_city_time_source": 772,
    "raw_refund_rows": 10_128,
    "duplicate_refund_rows": 123,
    "refunds_attached": 10_005,
    "close_pairs": 202,
    "days_covered": 112,
    "min_orders_per_day": 2_463,
    "max_orders_per_day": 3_277,
}
DUPLICATE_GMV_PAISE, DUPLICATE_REFUND_PAISE = 196_784_426, 4_023_569
CLEAN_GMV_PAISE, REFUND_PAISE = 17_963_120_620, 337_455_345
REFUND_GAP_HOURS = 6
# The rules as the cleaning calls them, and why each one matters.
WHY = {
    "R3": "Otherwise morning orders look like night orders, and night orders like evening orders",
    "R4": "Otherwise one city is counted as several",
    "R6": "Otherwise orders and sales are counted twice",
    "R7": "Otherwise orders that no customer placed are counted",
    "R8": "A refund is not a second order. Its amount is kept beside the order",
    "R9": "Nothing was delivered",
    "R10": "Otherwise other days would be mixed in. None was found",
}

AFFECTED_NOTE = (
    "A row can have several of these problems. “Rows with it” counts all of them. “Rows removed” "
    "can be smaller, because an earlier step had already removed some of the rows."
)
SQL_LIMITS = [
    "**What was compared:** a separate checking query, written in SQL, cleaned the raw file a "
    "second time. Every raw row had the same outcome, and every clean order had the same value in "
    "every column.",
    "**What makes it a real check:** SQL reaches several answers in another way. It uses a "
    "time zone database instead of adding 5 h 30 min, takes the city from the store instead of a "
    "list of spellings, and finds refunds and test orders by their ID instead of by status or "
    "flag.",
    "**What it does not prove:** both follow the same approved rules, and the same AI wrote both. "
    "If a rule is wrong, both are wrong in the same way, and they still agree.",
    "**What only Python works out:** the p-values, the adjusted results and some 95% ranges, such "
    "as those of the weekly gain in percent and of the order value. Tests and separate "
    "recalculations by AI checked them. SQL does work out the ranges of the city projections, and "
    "of the differences between the two groups in night orders, night contribution and users who "
    "ordered at night.",
]
LIMITS = [
    "If both copies of an order hold the same mistake, nobody can see it.",
    "When one copy of an order comes from the app and the other does not, the app copy is kept. "
    "That is a convention: nothing shows which came first. Both give the same order value, fee "
    "and customer.",
    "The files say 16 weeks from 3 August 2026. The last day, 22 November, follows from that and "
    "is not written there.",
    "The checks show that the cleaning follows the rules. They cannot show that the supplied data "
    "is true.",
]


def _amount(paise: int) -> str:
    return rupees(paise / 100)


def headline() -> str:
    return (
        "The cleaning passed its checks. Whether the supplied data is true cannot be checked here."
    )


def steps_table(tables: Tables) -> pd.DataFrame:
    """Every step of the cleaning, with the rows that are left after it."""
    rows = [
        (
            row.issue,
            row.fix,
            count(row.raw_rows_affected),
            count(row.rows_removed),
            count(row.rows_left),
        )
        for row in tables["cleaning"].itertuples(index=False)
    ]
    return pd.DataFrame(
        [("Raw file", "As supplied", "0", "0", count(RAW_ROWS)), *rows],
        columns=["Problem", "What was done", "Rows with it", "Rows removed", "Rows left"],
    )


def why_points(tables: Tables) -> list[str]:
    """Beside the table and not in it: on a phone, the last column would be out of sight."""
    return [
        f"**{row.issue}:** {WHY[row.rule]}." for row in tables["cleaning"].itertuples(index=False)
    ]


def copies_table() -> pd.DataFrame:
    """How the two copies of an order differ. Only the way of writing does."""
    rows = [
        ("Not at all", "duplicates_identical"),
        ("City spelling", "duplicates_city"),
        ("Time format and source system", "duplicates_time_source"),
        ("City spelling, time format and source system", "duplicates_city_time_source"),
        ("**All pairs**", "duplicates"),
    ]
    return pd.DataFrame(
        [(name, count(FACTS[key])) for name, key in rows],
        columns=["How the two copies differ", "Pairs"],
    )


def found_points() -> list[str]:
    """Three of the problems, with their numbers. Test and cancelled orders matter as well."""
    return [
        f"**Times.** {count(FACTS['utc_rows'])} rows were in UTC and are now in Indian time. "
        f"Without that, {count(FACTS['night_orders_before_launch_if_unconverted'])} of the "
        "orders we keep would stand in the night hours before night delivery existed. Now none do.",
        f"**Duplicates.** {count(FACTS['duplicates'])} order IDs appear twice, and none more "
        "often. Once times and cities are written in one way, no two copies disagree. Counting "
        f"both would have added {_amount(DUPLICATE_GMV_PAISE)} of delivered sales.",
        f"**Refunds.** {count(FACTS['raw_refund_rows'])} refund rows hold "
        f"{count(FACTS['refunds_attached'])} different refunds, because "
        f"{count(FACTS['duplicate_refund_rows'])} were recorded twice. The second copies would "
        f"have added {_amount(DUPLICATE_REFUND_PAISE)}. Every refund carries a time exactly "
        f"{REFUND_GAP_HOURS} hours after its order. It is counted with the order, and not at that "
        "later time.",
    ]


def clean_table() -> pd.DataFrame:
    """What was looked for and not found, or found and left alone."""
    lowest, highest = (count(FACTS[f"{end}_orders_per_day"]) for end in ("min", "max"))
    rows = [
        ("Raw rows without exactly one outcome", "None: every row is kept, merged or removed once"),
        ("Night orders before night delivery started", "None, after the times were converted"),
        ("Copies of one order that disagree", "None, in 13 compared fields"),
        ("The same order under two IDs", "None"),
        (
            "Orders of one customer within five minutes",
            f"{count(FACTS['close_pairs'])} pairs. Being close is no proof of a copy, so none was "
            "removed as a duplicate",
        ),
        ("Refunds without a matching delivered order", "None"),
        ("Test orders", "Marked by their ID and by a flag. Both agree"),
        ("Orders outside the 16 weeks", "None"),
        (
            "Days without orders",
            f"None: all {count(FACTS['days_covered'])} days have orders, from {lowest} to "
            f"{highest} a day",
        ),
        ("Another result if the rows come in another order", "None: the same after shuffling"),
    ]
    return pd.DataFrame(rows, columns=["What we looked for", "What we found"])


def totals_point() -> str:
    return (
        f"{count(RAW_ROWS)} raw rows became {count(CLEAN_ORDERS)} delivered orders by checked "
        f"rules. They are worth **{_amount(CLEAN_GMV_PAISE)}** before discounts and refunds. "
        f"Refunds of {_amount(REFUND_PAISE)} are kept beside them and are not taken off."
    )


def every_text(tables: Tables) -> list[object]:
    """Everything the page takes from here, so that a missing number is noticed at the start."""
    return [
        headline(),
        steps_table(tables),
        why_points(tables),
        copies_table(),
        found_points(),
        clean_table(),
        totals_point(),
    ]


def check_words(tables: Tables) -> None:
    """Stop if the steps of the cleaning do not lead from the raw rows to the clean orders."""
    left, steps = RAW_ROWS, {}
    for row in tables["cleaning"].itertuples(index=False):
        left -= row.rows_removed
        if row.rows_left != left:
            raise ValueError(f"the cleaning steps do not add up at {row.rule}")
        steps[row.rule] = row
    if list(steps) != list(WHY) or left != CLEAN_ORDERS:
        raise WordsNoLongerFit("the cleaning has other steps, or ends at another number of orders")
    claims = {
        "R3": (steps["R3"].raw_rows_affected, FACTS["utc_rows"]),
        "R4": (steps["R4"].raw_rows_affected, FACTS["city_rows_changed"]),
        "R6": (steps["R6"].rows_removed, FACTS["duplicates"]),
        "R6, all rows": (steps["R6"].raw_rows_affected, FACTS["duplicates"]),
        "R7": (steps["R7"].raw_rows_affected, FACTS["raw_test_rows"]),
        "R9": (steps["R9"].raw_rows_affected, FACTS["raw_cancelled_rows"]),
        "R8, all rows": (steps["R8"].raw_rows_affected, FACTS["raw_refund_rows"]),
        "R8, refunds": (steps["R8"].rows_removed, FACTS["refunds_attached"]),
        "R10": (steps["R10"].raw_rows_affected, 0),
    }
    hours = (tables[name]["gmv"].sum() for name in ("day_hours", "night_hours"))
    claims["the worth of the clean orders"] = (round(100 * sum(hours)), CLEAN_GMV_PAISE)
    require(
        {name: found == said for name, (found, said) in claims.items()},
        "the text about the cleaning does not fit",
        WordsNoLongerFit,
    )
