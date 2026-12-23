"""The numbers approved in Part 3 of the M2 plan, for check U13.

They were calculated before the code existed. If a run disagrees, stop and find
out why: do not edit a number to make a check pass.

A tolerance is half of the last digit shown in the plan, so 49.39 accepts
anything that rounds to 49.39. Ranges come from random draws, so they may
differ by up to 0.25.
"""

from dataclasses import dataclass
from typing import Any

EXACT = 0.0
WHOLE_RUPEE = 0.5
ONE_DECIMAL = 0.05
PAISE = 0.005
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
