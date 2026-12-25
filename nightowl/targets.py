"""The numbers approved in the M2 plan (check U13), the design (A4) and the M4 plan (E7), and
those of the fee decision (F7) and the dashboard (D6).

They were calculated before the code existed, except EFFECT_TARGETS and part of FEE_TARGETS,
which were recorded after the first run. If a run disagrees, stop and find out why: do not
edit a number to make a check pass.

A tolerance is half of the last digit written here, so 49.39 accepts
anything that rounds to 49.39. Ranges come from random draws, so they may
differ by up to 0.25.
"""

from dataclasses import dataclass
from typing import Any

EXACT = 0.0
WHOLE_RUPEE = 0.5
ONE_DECIMAL = 0.05
PAISE = 0.005
THREE_DECIMALS = 0.0005
FOUR_DECIMALS = 0.00005
RANGE = 0.25
# Keeps a value that sits exactly on a rounding edge from failing.
EDGE = 1e-6


@dataclass(frozen=True)
class Target:
    """One number: which table, which row, which column, and how close it must be."""

    table: str
    where: dict[str, Any]
    column: str
    value: float
    tolerance: float


def _rows(
    table: str, key: str, columns: dict[str, float], rows: dict[Any, tuple[float, ...]]
) -> list[Target]:
    """Targets written as a small table: `columns` gives each column's tolerance."""
    return [
        Target(table, {key: name}, column, value, tolerance)
        for name, values in rows.items()
        for (column, tolerance), value in zip(columns.items(), values, strict=True)
    ]


PERIODS = _rows(
    "period",
    "period",
    {
        "orders": EXACT,
        "gmv_per_order": PAISE,
        "discount_per_order": PAISE,
        "goods_margin_per_order": PAISE,
        "delivery_fee_per_order": PAISE,
        "rider_cost_per_order": PAISE,
        "packaging_cost_per_order": PAISE,
        "direct_contribution_per_order": PAISE,
        "refund_amount": PAISE,
        "refund_rate_pct": PAISE,
        "on_time_orders": EXACT,
        "on_time_pct": PAISE,
        "average_minutes": PAISE,
        "within_10_pct": PAISE,
        "within_15_pct": PAISE,
    },
    {
        "night": (
            *(29_343, 475.08, 10.84, 102.13, 11.58, 58.00, 7.00, 48.71),
            *(378_998.28, 2.72, 23_566, 80.31, 12.51, 28.35, 80.31),
        ),
        "day": (
            *(144_383, 575.30, 11.73, 123.99, 15.00, 34.81, 7.00, 97.17),
            *(1_503_782.75, 1.81, 96_136, 66.58, 9.12, 66.58, 96.79),
        ),
    },
)

NIGHT_TOTAL = [
    Target("night_total", {}, column, value, tolerance)
    for column, value, tolerance in (
        ("gmv", 13_940_154, WHOLE_RUPEE),
        ("discount", 318_079, WHOLE_RUPEE),
        ("goods_margin", 2_996_857, WHOLE_RUPEE),
        ("delivery_fee", 339_725, WHOLE_RUPEE),
        ("rider_cost", 1_701_894, WHOLE_RUPEE),
        ("packaging_cost", 205_401, WHOLE_RUPEE),
        ("direct_contribution", 1_429_287, WHOLE_RUPEE),
        ("store_cost", 2_060_800, WHOLE_RUPEE),
        ("store_cost_per_order", 70.23, PAISE),
        ("margin", -631_513, WHOLE_RUPEE),
        ("margin_per_order", -21.52, PAISE),
        ("margin_after_22pct_refunds", -714_893, WHOLE_RUPEE),
        ("margin_after_22pct_refunds_per_order", -24.36, PAISE),
        ("margin_after_100pct_refunds", -1_010_512, WHOLE_RUPEE),
        ("margin_after_100pct_refunds_per_order", -34.44, PAISE),
    )
]

CITIES = [
    *_rows(
        "night_by_city",
        "city",
        {
            "orders": EXACT,
            "direct_contribution_per_order": PAISE,
            "margin_per_order": PAISE,
            "margin_after_22pct_refunds_per_order": PAISE,
            "margin_after_100pct_refunds_per_order": PAISE,
            "store_cost": WHOLE_RUPEE,
        },
        {
            "Bengaluru": (10_070, 49.39, -1.77, -4.69, -15.06, 515_200),
            "Mumbai": (8_973, 48.01, -9.41, -12.34, -22.73, 515_200),
            "Gurugram": (5_239, 47.68, -50.65, -53.49, -63.53, 515_200),
            "Hyderabad": (5_061, 49.65, -52.14, -54.67, -63.64, 515_200),
        },
    ),
    *_rows(
        "break_even",
        "city",
        {
            "orders_per_store_night": ONE_DECIMAL,
            "break_even_orders": ONE_DECIMAL,
            "store_nights": EXACT,
            "store_nights_covering_cost": EXACT,
        },
        {
            "Bengaluru": (45.0, 46.6, 224, 98),
            "Mumbai": (40.1, 47.9, 224, 42),
            "Gurugram": (23.4, 48.2, 224, 0),
            "Hyderabad": (22.6, 46.3, 224, 1),
        },
    ),
    *_rows(
        "all_orders_by_city",
        "city",
        {"net_gmv": PAISE},
        {
            "Bengaluru": (32_123_771.74,),
            "Mumbai": (29_164_027.49,),
            "Gurugram": (17_017_372.66,),
            "Hyderabad": (16_815_852.52,),
        },
    ),
    Target("break_even", {"city": "All"}, "store_nights", 896, EXACT),
    # Withheld from the public copy: the orders on the quietest store-night (fewest_orders).
    Target("break_even", {"city": "All"}, "median_orders", 31, EXACT),
    Target("break_even", {"city": "All"}, "most_orders", 66, EXACT),
]

HOURS = _rows(
    "hour_views",
    "hour_band",
    {
        "orders": EXACT,
        "direct_contribution_per_order": PAISE,
        "official_margin_per_order": PAISE,
        "equal_hours_margin_per_order": PAISE,
    },
    {
        "00": (12_281, 48.85, -21.24, 6.90),
        "01": (8_796, 48.20, -21.84, -10.38),
        "02": (5_303, 48.93, -21.55, -48.22),
        "03": (2_963, 49.24, -21.68, -124.64),
    },
)

WEEKS = [
    Target("night_by_city_week", {"city": city, "week": week}, "margin_per_order", value, PAISE)
    for city, values in {
        "Bengaluru": (2.80, 1.02, 0.64, -2.55, -5.28, -3.51, -7.82, -0.67),
        "Mumbai": (-8.43, -10.69, -9.53, -11.27, -11.28, -7.23, -8.52, -8.59),
        "Gurugram": (-55.43, -43.57, -44.57, -52.80, -53.53, -51.58, -48.58, -56.32),
        "Hyderabad": (-47.08, -48.15, -50.45, -57.41, -51.50, -50.27, -53.61, -60.16),
    }.items()
    for week, value in enumerate(values, start=9)
]

SCENARIO = [
    Target("store_scenario", {"city": city, "stores": stores}, "margin_per_order", value, PAISE)
    for city, values in {
        "Bengaluru": (-1.77, 11.02, 23.81),
        "Mumbai": (-9.41, 4.95, 19.30),
        "Gurugram": (-50.65, -26.07, -1.49),
        "Hyderabad": (-52.14, -26.69, -1.24),
    }.items()
    for stores, value in zip((4, 3, 2), values, strict=True)
]

CANCELLED = _rows(
    "cancellations",
    "period",
    {"cancelled_orders": EXACT, "cancelled_pct": PAISE},
    {"night": (1_253, 4.10), "day": (3_684, 2.49)},
)

TABLE_TARGETS = [
    *PERIODS,
    *NIGHT_TOTAL,
    *CITIES,
    *HOURS,
    *WEEKS,
    *SCENARIO,
    *CANCELLED,
]


def _range(measure: str, unit: str, low: float, high: float) -> list[Target]:
    where = {"measure": measure, "resampled_by": unit}
    return [
        Target("ranges", where, "low", low, RANGE),
        Target("ranges", where, "high", high, RANGE),
    ]


RANGES = [
    *_range("Bengaluru", "night", -3.41, -0.13),
    *_range("Mumbai", "night", -11.09, -7.81),
    *_range("Gurugram", "night", -53.05, -48.25),
    *_range("Hyderabad", "night", -56.28, -47.98),
    *_range("Hyderabad minus Gurugram", "night", -6.12, 3.19),
    *_range("Hyderabad minus Gurugram", "week", -4.40, 1.97),
    *_range("Bengaluru", "week", -4.13, 0.37),
    Target(
        "ranges",
        {"measure": "Hyderabad minus Gurugram", "resampled_by": "night"},
        "margin_per_order",
        -1.49,
        PAISE,
    ),
]

HALVES = _rows(
    "halves",
    "city",
    {
        "first_margin_per_order": PAISE,
        "first_low": RANGE,
        "first_high": RANGE,
        "last_margin_per_order": PAISE,
        "last_low": RANGE,
        "last_high": RANGE,
        "change_low": RANGE,
        "change_high": RANGE,
    },
    {
        "Bengaluru": (0.56, -1.89, 2.99, -4.28, -6.06, -2.64, -7.86, -1.90),
        "Mumbai": (-9.93, -12.07, -7.97, -8.87, -11.60, -6.41, -2.31, 4.35),
        "Gurugram": (-48.95, -52.60, -45.54, -52.43, -55.65, -49.25, -8.17, 1.37),
        "Hyderabad": (-50.60, -56.77, -44.75, -53.79, -59.32, -48.11, -11.23, 5.28),
    },
)

RANGE_TARGETS = [*RANGES, *HALVES]


def _one_row(question: str, tolerance: float, **values: float) -> list[Target]:
    """Targets for an answer that is a single row."""
    return [Target(question, {}, column, value, tolerance) for column, value in values.items()]


# Section 7.1 of the design. The alternatives come from section 3.1 of the design
# (tests removed first), the M1 plan (exact copies) and the M2 plan (the rest).
ANSWER_TARGETS = [
    *_one_row("q01", EXACT, delivered_orders=316_981),
    *_rows(
        "q02",
        "city",
        {"city_rank": EXACT, "net_gmv": PAISE},
        {
            "Bengaluru": (1, 32123771.74),
            "Mumbai": (2, 29164027.49),
            "Gurugram": (3, 17017372.66),
            "Hyderabad": (4, 16815852.52),
        },
    ),
    *_one_row("q03", PAISE, night_share_pct=16.89),
    *_rows("q04", "period", {"average_order_value": PAISE}, {"night": (475.08,), "day": (575.30,)}),
    *_rows("q05", "period", {"on_time_pct": PAISE}, {"night": (80.31,), "day": (66.58,)}),
    *_rows("q06", "period", {"margin_per_order": PAISE}, {"night": (-21.52,), "day": (97.17,)}),
    Target("q06", {"period": "night"}, "after_22pct_refunds_per_order", -24.36, PAISE),
    Target("q06", {"period": "night"}, "after_100pct_refunds_per_order", -34.44, PAISE),
    *_rows(
        "q07",
        "city",
        {"margin_rank": EXACT, "margin_per_order": PAISE},
        {
            "Hyderabad": (1, -52.14),
            "Gurugram": (2, -50.65),
            "Mumbai": (3, -9.41),
            "Bengaluru": (4, -1.77),
        },
    ),
    *_one_row("q08", EXACT, night_customers=8_968),
    *_one_row("q08", PAISE, repeat_rate_pct=85.72),
    *_rows("q09", "period", {"refund_rate_pct": PAISE}, {"night": (2.72,), "day": (1.81,)}),
    Target("q09", {"period": "night"}, "rate_by_refund_time_pct", 3.63, PAISE),
    *_one_row(
        "q10", EXACT, duplicate_rows=3_702, if_tests_removed_first=3_685, exact_copies_only=1_133
    ),
    *_one_row("q11", EXACT, utc_rows=102_224),
    *_one_row("q12", EXACT, free_users=21_098, control_users=20_902),
    *_one_row("q12", FOUR_DECIMALS, free_orders_per_user=0.7467, control_orders_per_user=0.6501),
    *_one_row("q12", PAISE, lift_pct=14.85),
]

# Part 3 of the M4 plan: the groups before launch. None of these is an effect of the fee.
BALANCE = [
    *_rows(
        "balance",
        "variable",
        {"p_value": THREE_DECIMALS},
        {
            "users": (0.339,),
            "city": (0.492,),
            "tenure_days": (0.009,),
            "any_pre_order": (0.002,),
            "pre_orders": (0.826,),
            "pre_gmv": (0.534,),
        },
    ),
    *_rows(
        "balance",
        "variable",
        {"standardised_difference": THREE_DECIMALS},
        {
            "tenure_days": (-0.026,),
            "any_pre_order": (0.031,),
            "pre_orders": (-0.002,),
            "pre_gmv": (-0.006,),
        },
    ),
    *_rows(
        "balance",
        "variable",
        {"free": PAISE, "control": PAISE},
        {"tenure_days": (253.62, 256.57), "pre_gmv": (1_961.78, 1_972.91)},
    ),
    *_rows(
        "balance",
        "variable",
        {"free": THREE_DECIMALS, "control": THREE_DECIMALS},
        {"pre_orders": (3.408, 3.414)},
    ),
    *_rows(
        "balance",
        "variable",
        {"free": FOUR_DECIMALS, "control": FOUR_DECIMALS},
        {"any_pre_order": (0.8682, 0.8577)},
    ),
    *_rows(
        "balance",
        "variable",
        # EDGE makes "exact" mean within 0.000001 for the p-values. They are 0.0000025 apart.
        {"statistic": FOUR_DECIMALS, "df_terms": EXACT, "df_residual": EXACT, "p_value": EXACT},
        {
            "joint test, HC2 robust": (3.7456, 6, 41_993, 0.0009953664),
            "joint test, classic F": (3.7446, 6, 41_993, 0.0009978675),
        },
    ),
]

# Recorded after the first run, on 24 December 2026. They guard against later changes and are
# not evidence that the first run was right. A separate script, which shared no code with the
# project and read the raw files itself, had given the same figures. The ends of the lift
# intervals are the exception: it drew them with another seed, so they were close, not equal.
EFFECT_TARGETS = [
    *_rows(
        "effects",
        "metric",
        {
            **{"difference": FOUR_DECIMALS, "low": FOUR_DECIMALS, "high": FOUR_DECIMALS},
            **{"adjusted_low": FOUR_DECIMALS, "adjusted_high": FOUR_DECIMALS},
            **{"lift_low": RANGE, "lift_high": RANGE},
        },
        {
            "night_orders_per_user": (0.0966, 0.0670, 0.1262, 0.0673, 0.1266, 10.17, 19.74),
            "night_order_incidence": (0.0035, -0.0043, 0.0114, -0.0043, 0.0114, -2.01, 5.41),
            "night_contribution_per_user": (
                *(-12.4774, -14.1554, -10.7993, -14.1722, -10.8135, -34.14, -27.55),
            ),
            "night_gmv_per_order": (0.9932, -4.2074, 6.1939, -4.0646, 6.3378, -0.88, 1.33),
            "all_contribution_per_user": (
                *(-7.4650, -13.7721, -1.1580, -12.2975, -1.9459, -3.68, -0.33),
            ),
        },
    ),
    *_rows(
        "effects",
        "metric",
        {"holm_p": THREE_DECIMALS},
        {
            "night_order_incidence": (0.755,),
            "night_contribution_per_user": (0.0,),
            "night_gmv_per_order": (0.755,),
        },
    ),
    *_rows(
        "weekly",
        "week",
        {"difference": FOUR_DECIMALS},
        {9: (0.0290,), 12: (0.0114,), 13: (0.0082,), 16: (0.0000,)},
    ),
    *_one_row("novelty", FOUR_DECIMALS, difference=0.0477, low=0.0317, high=0.0637),
    *_one_row("novelty", PAISE, early_lift_pct=22.37, late_lift_pct=7.46),
    *_one_row("economics", PAISE, break_even_lift_pct=66.37, from_extra_orders=5.99),
    *_rows(
        "projection",
        "experiment_group",
        {"network_result": WHOLE_RUPEE},
        {"free_delivery": (-892_316,), "control": (-368_266,)},
    ),
]

EXPERIMENT_TARGETS = [
    *BALANCE,
    *EFFECT_TARGETS,
    *_rows(
        "groups",
        "experiment_group",
        {
            "users": EXACT,
            "night_orders": EXACT,
            "lowest_night_fee": EXACT,
            "highest_night_fee": EXACT,
        },
        {"free_delivery": (21_098, 15_754, 0, 0), "control": (20_902, 13_589, 25, 25)},
    ),
    # Question 12 again: the experiment must start from the same figures.
    *_rows(
        "effects",
        "metric",
        {"free_value": FOUR_DECIMALS, "control_value": FOUR_DECIMALS, "lift_pct": PAISE},
        {"night_orders_per_user": (0.7467, 0.6501, 14.85)},
    ),
    *_rows(
        "projection",
        "experiment_group",
        {"night_store_cost": WHOLE_RUPEE},
        {"free_delivery": (2_060_800,), "control": (2_060_800,)},
    ),
]


# --- The fee decision ----------------------------------------------------------------------


def _city(view: str, scenario: str, results: dict[str, float]) -> list[Target]:
    where = {"view": view, "scenario": scenario}
    return [
        Target("city_results", {**where, "city": city}, "result", value, WHOLE_RUPEE)
        for city, value in results.items()
    ]


def _over_time(
    measure: str, tolerance: float, periods: dict[str, tuple[float, float]]
) -> list[Target]:
    """The value of free delivery, and its difference from control."""
    return [
        Target("over_time", {"measure": measure, "period": period}, column, value, tolerance)
        for period, values in periods.items()
        for column, value in zip(("free_value", "difference"), values, strict=True)
    ]


# An audit with its own scripts found these before the code existed.
FEE_TARGETS_BEFORE = [
    *_city(
        "official",
        "everyone pays ₹25",
        {"Bengaluru": 75_430, "Mumbai": -6_086, "Gurugram": -226_502, "Hyderabad": -210_871},
    ),
    *_city(
        "official",
        "everyone free",
        {"Bengaluru": -109_314, "Mumbai": -161_126, "Gurugram": -304_977, "Hyderabad": -316_978},
    ),
    *_one_row("order_margin", PAISE, free_value=37.26, control_value=61.99, difference=-24.73),
    *_one_row("order_margin", PAISE, low=-25.87, high=-23.59),
    *_over_time(
        "ordered at night in the period",
        FOUR_DECIMALS,
        {
            "week 9": (0.0857, 0.0196),
            "weeks 9 to 12": (0.1861, 0.0153),
            "weeks 13 to 16": (0.1760, 0.0026),
            "week 16": (0.0692, -0.0024),
        },
    ),
]
# Recorded after the first run, on 24 December 2026. They guard against later changes and are
# not evidence that the first run was right.
FEE_TARGETS_AFTER = [
    *_city(
        "after 22% of refunds",
        "everyone pays ₹25",
        {"Bengaluru": 46_640, "Mumbai": -30_530, "Gurugram": -240_784, "Hyderabad": -221_347},
    ),
    *_city(
        "after all refunds",
        "everyone pays ₹25",
        {"Bengaluru": -55_433, "Mumbai": -117_197, "Gurugram": -291_421, "Hyderabad": -258_490},
    ),
    *_rows(
        "network",
        "scenario",
        {"city_mix_term": PAISE, "unexplained": PAISE},
        {"everyone pays ₹25": (236.61, 0), "everyone free": (-79.27, 0)},
    ),
    *_over_time(
        "night contribution per user, before store cost",
        FOUR_DECIMALS,
        {
            "weeks 9 to 12": (14.6807, -5.1989),
            "weeks 13 to 16": (13.1403, -7.2785),
            "change: weeks 13 to 16 minus weeks 9 to 12": (-1.5404, -2.0796),
        },
    ),
    *_over_time(
        "had ordered at night by the end of the period",
        FOUR_DECIMALS,
        {"week 9": (0.0857, 0.0196), "week 12": (0.1861, 0.0153), "week 16": (0.2153, 0.0035)},
    ),
]
FEE_TARGETS = [*FEE_TARGETS_BEFORE, *FEE_TARGETS_AFTER]


def _repeat(group: str, rate: float) -> Target:
    """The night repeat rate since launch, as rounded for the dashboard."""
    where = {
        "hours": "night",
        "city": "all cities",
        "experiment_group": group,
        "first_week": 9,
        "last_week": 16,
    }
    return Target("repeat_rates", where, "repeat_rate_pct", rate, EXACT)


# A study of the filters found these before the code existed.
DASHBOARD_TARGETS = [
    _repeat("everyone", 85.7),
    _repeat("free_delivery", 88.1),
    _repeat("control", 83.3),
]
