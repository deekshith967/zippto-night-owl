"""What the pages of bonuses 1 and 2 say. The figures come from bonus/, the words from here.

The fixed sentences fit the reviewed files. `bonus.load` refuses all others.
"""

import pandas as pd

from nightowl.forecast import BASELINE, HORIZON_WEEKS
from nightowl.review import count, rupees

Tables = dict[str, pd.DataFrame]
NO_BREAK = "\u2060"

# --- Bonus 1 --------------------------------------------------------------------------------------

HABIT_TITLE = "Do night users order more during the day?"
HABIT_SHORT = "The data does not show it."
RANDOM_CAPTION = (
    "All 42,000 assigned users, also those who never ordered. Weeks 9 to 16. “Adjusted” takes "
    "small differences between the groups before launch into account: city, time since joining and "
    "earlier orders."
)
HABIT_LIMITS = [
    "**Free against paid nights, not nights against none.** Both groups could order at night. So "
    "this cannot show what launching night delivery did to day orders.",
    "**The second comparison is no proof of cause.** Night customers chose to order at night. Who "
    "orders more anyway could be in either group.",
    "**A small effect is possible.** The ranges do not rule it out.",
    "**Eight weeks.** A habit that takes longer to form would not be seen.",
    "**The main results were known before.** The method was written down on 23 December, after "
    "they had been seen. The rows on halves and on "
    "money, and the comparison in weeks 13 to 16, were added on 27 December.",
]


def signed(value: float, decimals: int = 2) -> str:
    """With a plus or minus sign, which never stands alone at the end of a line."""
    text = f"{abs(value):.{decimals}f}"
    sign = "" if float(text) == 0 else "-" if value < 0 else "+"
    return f"{sign}{NO_BREAK}{text}" if sign else text


def between(low: float, high: float, decimals: int = 2) -> str:
    return f"{signed(low, decimals)} to {signed(high, decimals)}"


def randomised_table(found: Tables) -> pd.DataFrame:
    rows = []
    for row in found["randomised"].to_dict("records"):
        plain = rupees if row["outcome"] == "day_contribution" else "{:.2f}".format
        rows.append(
            {
                "Weeks 9 to 16, per user": row["name"],
                "Free nights": plain(row["free"]),
                "₹25 fee": plain(row["control"]),
                "Difference (95% range)": f"{signed(row['difference'])} "
                f"({between(row['low'], row['high'])})",
                "Adjusted (95% range)": f"{signed(row['adjusted_difference'])} "
                f"({between(row['adjusted_low'], row['adjusted_high'])})",
            }
        )
    return pd.DataFrame(rows)


def randomised_point(found: Tables) -> str:
    main = found["randomised"].iloc[0]
    most = 100 * main["high"] / main["control"]
    return (
        f"**Offering free night delivery is not shown to change day orders.** The difference is "
        f"{signed(main['difference'])} orders per user in eight weeks, and the 95% range "
        f"({between(main['low'], main['high'])}) includes zero. At the top of the range, day "
        f"orders would be {most:.1f}% higher."
    )


BORDERLINE = (
    "After the adjustment, two of the four rows just exclude zero: day orders in weeks 13 to 16, "
    "and day contribution. Corrected for looking at four measures (Holm's method), neither stays "
    "clear, so we do not count them as a finding. A longer test could settle it."
)


def descriptive_table(found: Tables) -> pd.DataFrame:
    row = found["descriptive"].iloc[0]
    return pd.DataFrame(
        [
            {
                "Day orders per user": name,
                "Weeks 1 to 8, before launch": f"{row[f'{who}_before']:.2f}",
                "Weeks 9 to 16": f"{row[f'{who}_after']:.2f}",
            }
            for who, name in (("night", "Ordered at night at least once"), ("other", "Never did"))
        ]
    )


def descriptive_points(found: Tables) -> list[str]:
    row, later = found["descriptive"].iloc[0], found["followed"].iloc[0]
    return [
        f"**Day orders of night customers did not grow more.** Their change differs from that of "
        f"the others by {signed(row['difference'])} orders per user, with a 95% range from "
        f"{between(row['low'], row['high'])}.",
        f"**Nor did they grow later.** We compared people who ordered at night in weeks 9 to 12 "
        f"with others who were alike before launch. In weeks 13 to 16 their day orders differ by "
        f"{signed(later['difference'])} per user, with a 95% range from "
        f"{between(later['low'], later['high'])}.",
        "**Nor did day orders fall.** We see no sign that night orders replaced day orders.",
    ]


# --- Bonus 2 --------------------------------------------------------------------------------------

FORECAST_TITLE = "How many night orders in the next four weeks?"
SCENARIOS = {
    "both_fees": "As now: half free, half ₹25",
    "everyone_pays": "Everyone pays ₹25",
}
USED = {"baseline": "The last week, repeated", "method": "14-night level × weekday"}
CHART_CAPTION = (
    "Night orders of all four cities on each night, as now. The grey bands are the 80% and 95% "
    "ranges of single nights."
)
UNSCORED = (
    "This forecast is **not scored**. It uses only orders up to 22 November 2026, and the data "
    "holds nothing after that. The errors below come from weeks inside the data."
)
METHOD_POINTS = [
    "**Two ways were tested.** One repeats the last week. The other takes the average of the last "
    "14 nights times the usual pattern of the weekdays, for each experiment group. Its settings "
    "were fixed before the test and not tuned.",
    "**The rule:** our own way is used only if it is better both by night and by week. For nights "
    "as now it was better by night and worse by week, so the simple one is shown. If everyone "
    "pays, it was better at both.",
    "**The test:** from the end of each night week from the third to the seventh, forecast up to "
    "four weeks with only the nights known by then. That gives 14 test weeks, which overlap.",
]
FORECAST_LIMITS = [
    "**Few tests.** Only two test weeks lie four weeks ahead. The ranges are approximate.",
    "**No growth, festivals or weather.** No customer in the data joined after launch, so new "
    "customers are not in the forecast.",
    "**Do not subtract the two rows.** They come from two ways of forecasting. The difference is "
    "not the effect of the fee: see the Experiment page.",
    "**“Everyone pays” is a projection.** It assumes that all users would order like those who "
    "paid ₹25.",
    "**Orders, not profit.** More orders at a loss are no success: see the Decision page.",
]


def forecast_short(found: Tables) -> str:
    row = found["totals"].set_index("scenario").loc["both_fees"]
    return (
        f"About {count(round(row['orders'], -2))} night orders from 23 November to 20 December 2026"
    )


def forecast_point(found: Tables) -> str:
    row = found["totals"].set_index("scenario").loc["both_fees"]
    return (
        f"The 95% range is {_rounded(row, 95)}. The last four weeks had "
        f"{count(row['last_four_weeks'])}, so we expect about the same, and no growth."
    )


def _rounded(row: pd.Series, share: int) -> str:
    """To hundreds: the ranges are not more exact than that."""
    return " to ".join(count(round(row[f"{end}_{share}"], -2)) for end in ("low", "high"))


def totals_table(found: Tables) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Four weeks, all cities": SCENARIOS[row["scenario"]],
                "Night orders": count(round(row["orders"], -2)),
                "80% range": _rounded(row, 80),
                "95% range": _rounded(row, 95),
                "Way used": USED[row["used"]],
            }
            for _, row in found["totals"].iterrows()
        ]
    )


def weekly_table(found: Tables) -> pd.DataFrame:
    nights = found["nights"]
    nights = nights[nights["scenario"] == "both_fees"]
    starts = nights.groupby("horizon")["night"].min()
    weeks = nights.groupby("horizon")["orders"].sum()
    return pd.DataFrame(
        {
            "Week starting": [f"{pd.Timestamp(day):%d %B %Y}".lstrip("0") for day in starts],
            "Night orders, as now": [count(round(value)) for value in weeks],
        }
    )


def backtest_table(found: Tables, scenario: str) -> pd.DataFrame:
    rows = found["backtest"]
    rows = rows[rows["scenario"] == scenario]
    return pd.DataFrame(
        [
            {
                "Weeks ahead": "All" if pd.isna(row["horizon"]) else f"{row['horizon']:.0f}",
                "Test weeks": str(row["test_weeks"]),
                "Our way, by night": f"{row['method_night_error_pct']:.1f}%",
                "Last week repeated, by night": f"{row['baseline_night_error_pct']:.1f}%",
                "Our way, by week": f"{row['method_week_error_pct']:.1f}%",
                "Last week repeated, by week": f"{row['baseline_week_error_pct']:.1f}%",
            }
            for _, row in rows.iterrows()
        ]
    )


def backtest_note(found: Tables) -> str:
    totals = found["totals"].set_index("scenario").loc["both_fees"]
    rows = found["backtest"]
    whole = rows[(rows["scenario"] == "both_fees") & rows["horizon"].isna()].iloc[0]
    bias = whole[f"{'baseline' if totals['used'] == BASELINE else 'method'}_week_bias_pct"]
    return (
        f"Average error, as a share of the orders. The forecasts were {bias:.1f}% too high on "
        f"average, because orders were still falling from their start. Of "
        f"{totals['test_nights']} test nights, {totals['inside_80']} lay inside the 80% range and "
        f"{totals['inside_95']} inside the 95% range. The same nights set the width of the ranges, "
        "so this is no independent proof."
    )


def outlook(found: Tables) -> tuple[tuple, tuple, dict[str, tuple[list[float], list[float]]]]:
    """What the chart draws. Whole orders, because a decimal would look exact."""
    past, nights = found["history"], found["nights"]
    nights = nights[nights["scenario"] == "both_fees"]
    ranges = {
        f"{share}% range": (
            nights[f"low_{share}"].round().tolist(),
            nights[f"high_{share}"].round().tolist(),
        )
        for share in (95, 80)
    }
    ahead = nights["night"].tolist(), nights["orders"].round().tolist()
    return (past["night"].tolist(), past["orders"].tolist()), ahead, ranges


def spoken(found: Tables) -> str:
    weeks = weekly_table(found)
    said = ", ".join(f"{row.iloc[0]}: {row.iloc[1]}" for _, row in weeks.iterrows())
    return (
        f"Night orders per night since launch, and the forecast for {HORIZON_WEEKS} weeks with its "
        f"ranges. Forecast by week starting {said}."
    )
