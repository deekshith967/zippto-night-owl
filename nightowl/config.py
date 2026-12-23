"""Fixed values approved in the design document, the cleaning plan and the M2 plan."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
SQL_DIR = PROJECT_ROOT / "sql"
OUTPUT_DIR = PROJECT_ROOT / "outputs"

# All times are IST. Each window includes its start and excludes its end.
WINDOW_START = pd.Timestamp("2026-08-03 00:00:00")
WINDOW_END = pd.Timestamp("2026-11-23 00:00:00")
NIGHT_LAUNCH = pd.Timestamp("2026-09-28 00:00:00")
NIGHT_END_HOUR = 4
UTC_TO_IST = pd.Timedelta(hours=5, minutes=30)
# Every night from launch to the end of the data: 56 of them.
LAUNCH_NIGHTS = pd.date_range(NIGHT_LAUNCH, WINDOW_END, inclusive="left")

# First and last hour of each band, both included.
HOUR_BANDS = {
    "00": (0, 0),
    "01": (1, 1),
    "02": (2, 2),
    "03": (3, 3),
    "04-05": (4, 5),
    "06-11": (6, 11),
    "12-16": (12, 16),
    "17-21": (17, 21),
    "22-23": (22, 23),
}

# Keys are the raw spelling after trimming and lower-casing.
CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}

STATUSES = ("DELIVERED", "CANCELLED", "REFUNDED")
SOURCES = ("app", "legacy_pos")
TEST_CUSTOMER = "C_TEST_QA"
REFUND_SUFFIX = "-R"

ORDER_COLUMNS = [
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "created_at",
    "source_system",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
]

# SHA-256 of every file supplied with dataset v1.1.
RAW_HASHES = {
    "README.md": "a26302af0458a483b89f3dcfd8d970adb097de0d5f43f3168236ec2bae2c2107",
    "cost_rider_by_hour.csv": "4f8ba6517b8b0ee5b9c973fd2251528237cc6de68f49ccd79a35f2b010ec9340",
    "cost_sheet.json": "fc6edd8559a59e517c8d1db386a632f9e3e6b2519b9c3c671a541ebe90a920e7",
    "customers.csv": "27f8a912c85715843d158ba13d9fd1bff4f69c5de262e88b216a5da3da02323a",
    "experiment_assignment.csv": "93f293de82d980d78f0d2a9793a25604db3c3939819ba5575467c3433e50a721",
    "orders.csv": "edc4f4fe34450a0651fdc2e34a60a2aca5d440c7de36e5461391f58b191b643a",
    "questions.md": "182127572eda790da460d73f006decd3d777f2bfa7633bf92853fa56c13bb916",
    "riders.csv": "08f1467ad0ae74ebe0b993a83b5646badde1343a4dbf73bbf1af531f36f2bfa9",
    "stores.csv": "1cb786716e2d85a68eefa7f1b2af90df827f821b33f6dbe6423703759534adfc",
}


@dataclass(frozen=True)
class ExpectedCounts:
    """Numbers stated in the approved plan. Money is in whole paise.

    They come from read-only exploration done before this code existed, except
    the last two, which were added at the quality gate. If a run disagrees,
    find out why: do not edit a number to make a check pass.
    """

    raw_rows: int = 340_249
    utc_rows: int = 102_224
    city_rows_changed: int = 102_359
    duplicates: int = 3_702
    duplicates_identical: int = 1_133
    duplicates_city: int = 1_022
    duplicates_time_source: int = 775
    duplicates_city_time_source: int = 772
    most_copies_of_one_order: int = 2
    duplicate_delivered_rows: int = 3_461
    duplicate_cancelled_rows: int = 101
    duplicate_refund_rows: int = 123
    duplicate_test_rows: int = 17
    raw_test_rows: int = 917
    test_rows: int = 900
    raw_refund_rows: int = 10_128
    refunds_attached: int = 10_005
    raw_cancelled_rows: int = 8_793
    cancelled_rows: int = 8_661
    outside_window_rows: int = 0
    clean_orders: int = 316_981
    raw_delivered_paise: int = 18_159_993_646
    duplicate_delivered_paise: int = 196_784_426
    test_delivered_paise: int = 88_600
    gmv_paise: int = 17_963_120_620
    discount_paise: int = 370_736_081
    delivery_fee_paise: int = 465_429_500
    refund_paise: int = 337_455_345
    refunds_since_launch: int = 5_677
    refunds_before_launch: int = 4_328
    days_covered: int = 112
    min_orders_per_day: int = 2_463
    max_orders_per_day: int = 3_277
    night_orders_before_launch_if_unconverted: int = 3_413
    close_pairs: int = 202
    close_pairs_both_kept: int = 191
    close_pairs_with_a_cancelled_order: int = 11


REAL_DATA_EXPECTED = ExpectedCounts()
