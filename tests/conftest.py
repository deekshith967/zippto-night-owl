"""Made-up orders with results worked out by hand.

Every order, customer and rider row in tests/ is synthetic. None was copied from the supplied
data, and none is the record of an actual customer or order. The IDs have the same form as the
real ones, so many equal a real ID by coincidence, but the rows beside them are invented. Some
store codes, the cities and the cost figures are the supplied ones. Expected results of the
real data are grouped totals. The tests that need the real rows read them from data/raw, which
is not in Git.

Hand calculation for ORDERS_CSV (26 raw rows):

    kept 13 + duplicate 7 + test 1 + refund 1 + cancelled 1 + outside window 3 = 26

    GMV of kept orders
      100.00 + 200.50 + 300.25 + 150.00 + 80.10 + 90.20 + 110.00
      + 120.00 + 130.00 + 140.00 + 500.00 + 210.00 + 215.00 = 2346.05
    Discount   20.00 + 10.01 + 12.35 + 50.00 = 92.36
    Fees       10 orders x 15.00 = 150.00
    Refunds    60.40
"""

import hashlib
import io
import json
import random
import shutil
from pathlib import Path

import pandas as pd
import pytest

from nightowl import approved, pipeline
from nightowl.clean import clean_orders, read_orders, read_stores
from nightowl.manifest import content_hash
from nightowl.unit_economics import Economics, calculate, night_orders

STORES_CSV = """store_id,city,night_enabled
SBEN00,Bengaluru,True
SBEN01,Bengaluru,True
SMUM00,Mumbai,True
SGUR00,Gurugram,True
SHYD00,Hyderabad,True
"""

# The first column is the hand-assigned outcome. It is removed before the
# rows are given to the code under test.
ORDERS_CSV = """\
expect,order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test
kept,O0000001,C000001,SBEN00,RBEN001,Bengaluru,2026-10-05 12:00:00,app,DELIVERED,100.00,0.0,15.0,,10,9.0,False
duplicate,O0000001,C000001,SBEN00,RBEN001,Bengaluru,2026-10-05 12:00:00,app,DELIVERED,100.00,0.0,15.0,,10,9.0,False
duplicate,O0000002,C000002,SBEN00,RBEN001,BLR,2026-10-05T19:30:00Z,legacy_pos,DELIVERED,200.50,20.00,0.0,SAVE15,10,11.0,False
kept,O0000002,C000002,SBEN00,RBEN001,Bengaluru,2026-10-06 01:00:00,app,DELIVERED,200.50,20.00,0.0,SAVE15,10,11.0,False
kept,O0000003,C000003,SMUM00,RMUM001,Bombay,2026-10-06 13:00:00,app,DELIVERED,300.25,0.0,15.0,,10,9.0,False
duplicate,O0000003,C000003,SMUM00,RMUM001,Mumbai,2026-10-06 13:00:00,app,DELIVERED,300.25,0.0,15.0,,10,9.0,False
kept,O0000004,C000004,SMUM00,RMUM001,Mumbai,2026-10-07 00:00:00,app,DELIVERED,150.00,0.0,15.0,,10,9.0,False
duplicate,O0000004,C000004,SMUM00,RMUM001,Mumbai,2026-10-06T18:30:00Z,legacy_pos,DELIVERED,150.00,0.0,15.0,,10,9.0,False
kept,O0000005,C000005,SGUR00,RGUR001,Gurgaon,2026-10-08 03:59:59,app,DELIVERED,80.10,10.01,15.0,SAVE15,10,9.0,False
kept,O0000006,C000006,SGUR00,RGUR001,gurugram,2026-10-07T22:30:00Z,legacy_pos,DELIVERED,90.20,0.0,15.0,,10,9.0,False
kept,O0000007,C000007,SHYD00,RHYD001,Hyd,2026-10-09 10:00:00,app,DELIVERED,110.00,0.0,0.0,,10,9.0,False
kept,O0000008,C000008,SBEN00,RBEN001,bengaluru ,2026-10-09 11:00:00,app,DELIVERED,120.00,12.35,15.0,SAVE15,10,9.0,False
kept,O0000009,C000009,SBEN00,RBEN001,Bangalore,2026-08-03T00:30:00Z,legacy_pos,DELIVERED,130.00,0.0,15.0,,10,9.0,False
outside_window,O0000010,C000010,SHYD00,RHYD001,Hyderabad,2026-08-02 23:59:59,app,DELIVERED,135.00,0.0,15.0,,10,9.0,False
kept,O0000011,C000011,SGUR00,RGUR001,Gurugram,2026-11-22 23:59:59,app,DELIVERED,140.00,0.0,15.0,,10,9.0,False
outside_window,O0000012,C000012,SMUM00,RMUM001,Mumbai,2026-11-23 00:00:00,app,DELIVERED,160.00,0.0,15.0,,10,9.0,False
outside_window,O0000013,C000013,SHYD00,RHYD001,Hyderabad,2026-11-22T18:30:00Z,legacy_pos,DELIVERED,170.00,0.0,15.0,,10,9.0,False
kept,O0000014,C000014,SBEN00,RBEN001,Bengaluru,2026-11-22 22:00:00,app,DELIVERED,500.00,50.00,0.0,SAVE15,10,9.0,False
duplicate,O0000014-R,C000014,SBEN00,RBEN001,BLR,2026-11-22T22:30:00Z,legacy_pos,REFUNDED,-60.40,0.0,0.0,,10,,False
refund_attached,O0000014-R,C000014,SBEN00,RBEN001,Bengaluru,2026-11-23 04:00:00,app,REFUNDED,-60.40,0.0,0.0,,10,,False
test,T0000001,C_TEST_QA,SGUR00,RGUR001,Gurugram,2026-10-09 15:00:00,app,DELIVERED,1.00,0.0,0.0,,10,9.0,True
duplicate,T0000001,C_TEST_QA,SGUR00,RGUR001,Gurugram,2026-10-09 15:00:00,app,DELIVERED,1.00,0.0,0.0,,10,9.0,True
cancelled,O0000015,C000015,SHYD00,RHYD001,Hyderabad,2026-10-10 09:00:00,app,CANCELLED,250.00,0.0,15.0,,10,,False
duplicate,O0000015,C000015,SHYD00,RHYD001,Hyderabad,2026-10-10 09:00:00,app,CANCELLED,250.00,0.0,15.0,,10,,False
kept,O0000016,C000016,SMUM00,RMUM001,Mumbai,2026-10-10 20:00:00,app,DELIVERED,210.00,0.0,15.0,,10,9.0,False
kept,O0000017,C000016,SMUM00,RMUM001,Mumbai,2026-10-10 20:04:00,app,DELIVERED,215.00,0.0,15.0,,10,9.0,False
"""


def _read(text: str) -> pd.DataFrame:
    return pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)


def write_raw(folder: Path, orders: pd.DataFrame, stores: pd.DataFrame) -> Path:
    """Write orders and stores as the raw CSV files the code reads."""
    folder.mkdir(parents=True, exist_ok=True)
    orders.drop(columns="raw_row", errors="ignore").to_csv(
        folder / "orders.csv", index=False, lineterminator="\n"
    )
    stores.to_csv(folder / "stores.csv", index=False, lineterminator="\n")
    return folder


@pytest.fixture
def stores() -> pd.DataFrame:
    return _read(STORES_CSV)


@pytest.fixture
def expected_outcomes() -> list[str]:
    return _read(ORDERS_CSV)["expect"].tolist()


@pytest.fixture
def raw() -> pd.DataFrame:
    """Raw rows as text, numbered from 1. Row n has index n - 1."""
    orders = _read(ORDERS_CSV).drop(columns="expect")
    return orders.assign(raw_row=range(1, len(orders) + 1))


@pytest.fixture
def raw_dir(tmp_path: Path, raw: pd.DataFrame, stores: pd.DataFrame) -> Path:
    return write_raw(tmp_path / "raw", raw, stores)


# --- M2: the hand-worked example in Part 9 of the M2 plan ----------------------
#
# Two nights, 28 and 29 September. Store A is SBEN00, B is SHYD00 and C is
# SBEN01, which is closed at night. Order 7 is cancelled and recorded twice.

EXAMPLE_STORES_CSV = """store_id,city,night_enabled
SBEN00,Bengaluru,True
SHYD00,Hyderabad,True
SBEN01,Bengaluru,False
"""

EXAMPLE_ORDERS_CSV = """\
order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test
O0000001,C000001,SBEN00,RBEN001,Bengaluru,2026-09-28 00:00:00,app,DELIVERED,500.00,0.0,25.0,,15,9.0,False
O0000002,C000001,SBEN00,RBEN001,BLR,2026-09-27T22:29:59Z,legacy_pos,DELIVERED,400.00,50.0,0.0,NIGHT15,15,15.0,False
O0000002-R,C000001,SBEN00,RBEN001,Bengaluru,2026-09-28 09:59:59,app,REFUNDED,-100.00,0.0,0.0,,15,,False
O0000003,C000002,SHYD00,RHYD001,Hyd,2026-09-29 01:30:00,app,DELIVERED,300.00,0.0,25.0,,15,18.0,False
O0000004,C000003,SBEN01,RBEN001,Bangalore,2026-09-28 04:00:00,app,DELIVERED,600.00,0.0,15.0,,10,10.0,False
O0000005,C000001,SBEN00,RBEN001,Bengaluru,2026-09-28 22:00:00,app,DELIVERED,1000.00,75.0,15.0,SAVE15,10,16.0,False
O0000006,C000004,SBEN00,RBEN001,Bengaluru,2026-09-27 23:59:59,app,DELIVERED,800.00,0.0,15.0,,10,9.0,False
O0000007,C000002,SBEN00,RBEN001,Bengaluru,2026-09-29 02:00:00,app,CANCELLED,350.00,0.0,25.0,,15,,False
O0000007,C000002,SBEN00,RBEN001,BLR,2026-09-28T20:30:00Z,legacy_pos,CANCELLED,350.00,0.0,25.0,,15,,False
"""

EXAMPLE_COST_SHEET = {
    "gross_margin_on_goods": 0.22,
    "packaging_cost_per_order": 7.0,
    "night_store_cost_per_store_per_night_inr": 2300.0,
}
EXAMPLE_RIDER_COSTS = [58] * 4 + [42] * 2 + [34] * 16 + [42] * 2
EXAMPLE_NIGHTS = pd.date_range("2026-09-28", "2026-09-29")


def write_costs(folder: Path, sheet: dict | None = None, rider: list | None = None) -> Path:
    """Write the two cost files. `rider` holds the cost for hours 0, 1, 2 and so on."""
    sheet = EXAMPLE_COST_SHEET if sheet is None else sheet
    rider = EXAMPLE_RIDER_COSTS if rider is None else rider
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "cost_sheet.json").write_text(json.dumps(sheet), encoding="utf-8")
    lines = ["hour,rider_cost_per_order", *(f"{hour},{cost}" for hour, cost in enumerate(rider))]
    (folder / "cost_rider_by_hour.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


# C000005 never ordered. Control has three users and free delivery two.
EXAMPLE_FREE = {"C000001", "C000003"}
EXAMPLE_CUSTOMERS = [f"C{number:06d}" for number in range(1, 6)]


def write_answer_files(folder: Path, customers: list[str], free: set[str]) -> Path:
    """The experiment groups, and a stand-in for the file with the 12 questions."""
    lines = ["customer_id,experiment_group,assigned_at"]
    for customer in customers:
        group = "free_delivery" if customer in free else "control"
        lines.append(f"{customer},{group},2026-09-28")
    (folder / "experiment_assignment.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    questions = [f"{number}. What is **answer {number}**?" for number in range(1, 13)]
    text = "# Questions\n\n- A definition.\n\n" + "\n".join(questions) + "\n"
    (folder / "questions.md").write_text(text, encoding="utf-8")
    return folder


def write_example(folder: Path) -> Path:
    """The example as raw files. Returns the folder that holds them."""
    write_raw(folder / "raw", _read(EXAMPLE_ORDERS_CSV), _read(EXAMPLE_STORES_CSV))
    write_answer_files(folder / "raw", EXAMPLE_CUSTOMERS, EXAMPLE_FREE)
    return write_costs(folder / "raw")


def clean_example(folder: Path, cost_sheet: dict | None = None) -> tuple[Path, Path]:
    """The example as raw files, and what the M1 pipeline makes of them."""
    raw_dir = write_costs(write_example(folder), cost_sheet)
    return clean_folder(raw_dir, folder)


def clean_folder(raw_dir: Path, data_dir: Path) -> tuple[Path, Path]:
    """Run the M1 pipeline on made-up raw files."""
    files = sorted(raw_dir.iterdir())  # the summary keeps this order, and Linux lists in any order
    raw_hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    pipeline.run_cleaning(raw_dir, data_dir, raw_hashes, expected=None)
    return raw_dir, data_dir


def sign(folder: Path, **origin: str) -> None:
    """Note the files as they are now in the manifest, as if the pipeline had written them.

    So a test can reach the checks behind the first one, which refuses every changed file.
    """
    path = folder / "manifest.json"
    entries = json.loads(path.read_text(encoding="utf-8"))["files"]
    for name, entry in entries.items():
        if (folder / name).exists():
            entry["sha256"] = content_hash((folder / name).read_bytes())
        entry["made_from"].update(origin)
    # As the pipeline writes it, so that signing files that did not change changes nothing.
    path.write_text(json.dumps({"files": entries}, indent=2) + "\n", encoding="utf-8", newline="\n")


def approve(folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Let one test show files that it changed on purpose. The app itself has no way to do this."""
    files = {name: content_hash((folder / name).read_bytes()) for name in approved.APPROVED}
    monkeypatch.setattr(approved, "APPROVED", files)


def added_files(project: Path, before: dict[str, bytes], after: dict[str, bytes]) -> set[str]:
    """The files that a command added. Also checks that it changed no other file.

    Only the manifest may change: it gets an entry for every new result, and keeps the others.
    """
    manifest = str(project / "outputs" / "manifest.json")
    old = {name: content for name, content in before.items() if name != manifest}
    assert {name: after[name] for name in old} == old
    new = {Path(name).relative_to(project).as_posix() for name in set(after) - {*old, manifest}}
    entries = json.loads(after[manifest])["files"]
    kept = json.loads(before[manifest])["files"] if manifest in before else {}
    results = {name.removeprefix("outputs/") for name in new if name.startswith("outputs/")}
    assert set(entries) == {*kept, *results}
    assert {name: entries[name] for name in kept} == kept
    return new


TWO_WEEKS = pd.date_range("2026-09-28", periods=14)


def two_weeks_orders() -> pd.DataFrame:
    """Three cities, 14 nights, 1 to 3 night orders per store and one order at noon."""
    header = EXAMPLE_ORDERS_CSV.splitlines()[0]
    cities = [("SBEN00", "Bengaluru"), ("SGUR00", "Gurugram"), ("SHYD00", "Hyderabad")]
    lines = []
    for night, date in enumerate(TWO_WEEKS):
        for place, (store, city) in enumerate(cities):
            hours = [*range(1 + (night + place) % 3), 12]
            for hour in hours:
                number = len(lines) + 1
                time = f"{date:%Y-%m-%d} {hour:02d}:{night:02d}:00"
                night_order = hour < 4
                promo = "NIGHT15" if hour == 1 else ""
                lines.append(
                    f"O{number:07d},C{number % 40:06d},{store},R{store[1:4]}001,{city},{time},app,"
                    f"DELIVERED,{300 + 10 * night + 50 * place}.00,{20.0 if promo else 0.0},"
                    f"{25.0 if night_order else 15.0},{promo},{15 if night_order else 10},"
                    f"{8 + (night + hour) % 9}.0,False"
                )
    # Two cancelled orders that must not count: one before launch, and one test order.
    lines.append(
        "O0009001,C000001,SBEN00,RBEN001,Bengaluru,2026-09-20 01:00:00,app,CANCELLED,"
        "350.00,0.0,25.0,,15,,False"
    )
    lines.append(
        "T0000001,C_TEST_QA,SBEN00,RBEN001,Bengaluru,2026-09-29 01:00:00,app,CANCELLED,"
        "350.00,0.0,25.0,,15,,True"
    )
    refund = "O0000001-R,C000001,SBEN00,RBEN001,Bengaluru,2026-09-28 09:00:00,app,REFUNDED"
    lines.append(f"{refund},-60.00,0.0,0.0,,15,,False")
    return _read("\n".join([header, *lines]) + "\n")


@pytest.fixture(scope="session")
def two_weeks_source(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Two whole weeks, cleaned. Copy it before changing anything: see `two_weeks`."""
    folder = tmp_path_factory.mktemp("two_weeks")
    stores = _read(EXAMPLE_STORES_CSV.replace("SBEN01,Bengaluru,False", "SGUR00,Gurugram,True"))
    raw_dir = write_costs(write_raw(folder / "raw", two_weeks_orders(), stores))
    customers = [f"C{number:06d}" for number in range(40)]
    write_answer_files(raw_dir, customers, free=set(customers[::2]))
    clean_folder(raw_dir, folder / "data")
    return folder


@pytest.fixture
def two_weeks(two_weeks_source: Path, tmp_path: Path) -> Path:
    """A copy that a test may change. Holds raw/ and data/."""
    return Path(shutil.copytree(two_weeks_source, tmp_path / "project"))


@pytest.fixture
def example_stores() -> pd.DataFrame:
    return _read(EXAMPLE_STORES_CSV)


@pytest.fixture
def example_raw_dir(tmp_path: Path) -> Path:
    return write_example(tmp_path / "example")


@pytest.fixture
def example_orders(example_raw_dir: Path) -> pd.DataFrame:
    """Orders 1 to 6, cleaned by the M1 code."""
    return clean_orders(read_orders(example_raw_dir), read_stores(example_raw_dir)).orders


@pytest.fixture(scope="session")
def example_dirs(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Raw and data folders of the example. Shared by many tests, so never change them."""
    return clean_example(tmp_path_factory.mktemp("example"))


@pytest.fixture(scope="session")
def example(example_dirs: tuple[Path, Path]) -> Economics:
    """The example after every step. Shared by many tests, so never change it."""
    return calculate(*example_dirs, EXAMPLE_NIGHTS)


@pytest.fixture(scope="session")
def example_since_launch(example: Economics) -> pd.DataFrame:
    return example.orders[example.orders["since_launch"]]


@pytest.fixture(scope="session")
def example_night(example: Economics) -> pd.DataFrame:
    return night_orders(example.orders)


# --- M3: Example C in Part 4 of the M3 plan ------------------------------------
#
# Each value is chosen so that a common mistake gives a different answer. The
# costs differ from the real ones, and no store has an order on 29 September.

EXAMPLE_C_STORES_CSV = """store_id,city,night_enabled
SBEN00,Bengaluru,True
SGUR00,Gurugram,True
SMUM00,Mumbai,True
"""

EXAMPLE_C_ORDERS_CSV = """\
order_id,customer_id,store_id,rider_id,city,created_at,source_system,status,gmv,discount,delivery_fee,promo_code,promised_minutes,delivered_minutes,is_test
O0000001,C000001,SMUM00,RMUM001,Mumbai,2026-09-28 00:30:00,app,DELIVERED,100.00,0.0,0.0,,15,15.0,False
O0000002,C000001,SMUM00,RMUM001,Mumbai,2026-09-28 01:00:00,app,DELIVERED,200.00,40.0,10.0,NIGHT15,15,16.0,False
O0000003,C000002,SMUM00,RMUM001,Mumbai,2026-09-30 02:00:00,app,DELIVERED,600.00,0.0,10.0,,15,9.0,False
O0000003-R,C000002,SMUM00,RMUM001,Mumbai,2026-09-30 04:00:00,app,REFUNDED,-400.00,0.0,0.0,,15,,False
O0000004,C000003,SGUR00,RGUR001,Gurugram,2026-09-30 03:59:59,app,DELIVERED,400.00,0.0,0.0,,15,12.0,False
O0000004-R,C000003,SGUR00,RGUR001,Gurugram,2026-09-30 09:59:59,app,REFUNDED,-40.00,0.0,0.0,,15,,False
O0000005,C000004,SBEN00,RBEN001,Bengaluru,2026-09-28 03:00:00,app,DELIVERED,160.00,0.0,10.0,,15,17.0,False
O0000006,C000005,SBEN00,RBEN001,Bengaluru,2026-09-28 00:00:00,app,DELIVERED,40.00,0.0,0.0,,15,20.0,False
O0000007,C000005,SBEN00,RBEN001,Bengaluru,2026-09-28 04:00:00,app,DELIVERED,900.00,100.0,15.0,SAVE15,10,12.0,False
O0000007-R,C000005,SBEN00,RBEN001,Bengaluru,2026-09-28 10:00:00,app,REFUNDED,-700.00,0.0,0.0,,10,,False
O0000008,C000003,SGUR00,RGUR001,Gurugram,2026-09-30 12:00:00,app,DELIVERED,300.00,0.0,15.0,,10,10.0,False
O0000009,C000002,SMUM00,RMUM001,Mumbai,2026-11-22 20:00:00,app,DELIVERED,200.00,20.0,15.0,SAVE15,10,8.0,False
O0000009-R,C000002,SMUM00,RMUM001,Mumbai,2026-11-23 02:00:00,app,REFUNDED,-50.00,0.0,0.0,,10,,False
O0000010,C000001,SBEN00,RBEN001,Bengaluru,2026-09-27 23:59:59,app,DELIVERED,500.00,0.0,15.0,,10,9.0,False
O0000010-R,C000001,SBEN00,RBEN001,Bengaluru,2026-09-28 03:30:00,app,REFUNDED,-80.00,0.0,0.0,,10,,False
"""

EXAMPLE_C_COST_SHEET = {
    "gross_margin_on_goods": 0.25,
    "packaging_cost_per_order": 5.0,
    "night_store_cost_per_store_per_night_inr": 100.0,
}
EXAMPLE_C_RIDER_COSTS = [10 + hour for hour in range(24)]
EXAMPLE_C_NIGHTS = pd.date_range("2026-09-28", "2026-09-30")
EXAMPLE_C_CUSTOMERS = [f"C{number:06d}" for number in range(1, 8)]
EXAMPLE_C_FREE = {"C000001", "C000004", "C000006"}


@pytest.fixture(scope="session")
def example_b_dirs(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """The 26 rows at the top of this file, with groups and costs."""
    folder = tmp_path_factory.mktemp("example_b")
    orders = _read(ORDERS_CSV).drop(columns="expect")
    raw_dir = write_costs(write_raw(folder / "raw", orders, _read(STORES_CSV)))
    customers = [f"C{number:06d}" for number in range(1, 17)]
    write_answer_files(raw_dir, customers, free=set(customers[::2]))
    return clean_folder(raw_dir, folder / "data")


@pytest.fixture(scope="session")
def example_c_dirs(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    folder = tmp_path_factory.mktemp("example_c")
    raw_dir = write_raw(folder / "raw", _read(EXAMPLE_C_ORDERS_CSV), _read(EXAMPLE_C_STORES_CSV))
    write_costs(raw_dir, EXAMPLE_C_COST_SHEET, EXAMPLE_C_RIDER_COSTS)
    write_answer_files(raw_dir, EXAMPLE_C_CUSTOMERS, EXAMPLE_C_FREE)
    return clean_folder(raw_dir, folder / "data")


# --- M4: the experiment ---------------------------------------------------------
#
# Examples C and D of the M4 plan (Part 10), and two weeks of made-up orders. Each writes
# customers.csv before cleaning, because cleaning records the hash of every raw file.

LAUNCH_DAY = pd.Timestamp("2026-09-28")


def write_customers(folder: Path, customers: dict[str, tuple[str, int]]) -> Path:
    """`customers` gives the city of each customer, and the days from signing up to launch."""
    lines = ["customer_id,city,signup_date"]
    for customer, (city, tenure) in customers.items():
        lines.append(f"{customer},{city},{LAUNCH_DAY - pd.Timedelta(days=tenure):%Y-%m-%d}")
    (folder / "customers.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return folder


EXPERIMENT_C_CUSTOMERS = {
    "C000001": ("Mumbai", 60),
    "C000002": ("Mumbai", 60),
    "C000003": ("Gurugram", 70),
    "C000004": ("Bengaluru", 80),
    "C000005": ("Bengaluru", 70),
    "C000006": ("Hyderabad", 100),
    "C000007": ("Bengaluru", 60),
}


@pytest.fixture(scope="session")
def experiment_c_dirs(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Example C again, with customers.csv. Shared by many tests, so never change it."""
    folder = tmp_path_factory.mktemp("experiment_c")
    raw_dir = write_raw(folder / "raw", _read(EXAMPLE_C_ORDERS_CSV), _read(EXAMPLE_C_STORES_CSV))
    write_costs(raw_dir, EXAMPLE_C_COST_SHEET, EXAMPLE_C_RIDER_COSTS)
    write_answer_files(raw_dir, EXAMPLE_C_CUSTOMERS, EXAMPLE_C_FREE)
    write_customers(raw_dir, EXPERIMENT_C_CUSTOMERS)
    return clean_folder(raw_dir, folder / "data")


# F1 to F3 are customers 1 to 3 (free delivery). K1 to K5 are customers 4 to 8 (control).
# K3's cancelled order was recorded twice, once in UTC.
EXAMPLE_D_ORDERS = [
    ("C000001", "2026-09-28 00:00:00", "DELIVERED"),
    ("C000001", "2026-10-25 03:59:59", "DELIVERED"),
    ("C000002", "2026-10-05 00:00:00", "DELIVERED"),
    ("C000002", "2026-10-26 00:00:00", "DELIVERED"),
    ("C000003", "2026-09-27 23:59:59", "DELIVERED"),
    ("C000004", "2026-11-22 03:59:59", "DELIVERED"),
    ("C000005", "2026-10-12 03:00:00", "DELIVERED"),
    ("C000005", "2026-11-02 01:00:00", "DELIVERED"),
    ("C000006", "2026-10-01 01:00:00", "CANCELLED"),
    ("C000007", "2026-09-27 01:00:00", "CANCELLED"),
    ("C000008", "2026-10-01 12:00:00", "CANCELLED"),
]
EXAMPLE_D_CUSTOMERS = [f"C{number:06d}" for number in range(1, 9)]


@pytest.fixture(scope="session")
def example_d_dirs(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Eight weeks, for the weekly figures, the fade and cancelled orders."""
    folder = tmp_path_factory.mktemp("example_d")
    lines = [EXAMPLE_ORDERS_CSV.splitlines()[0]]
    for number, (customer, time, status) in enumerate(EXAMPLE_D_ORDERS, start=1):
        minutes = "9.0" if status == "DELIVERED" else ""
        lines.append(
            f"O{number:07d},{customer},SBEN00,RBEN001,Bengaluru,{time},app,{status},100.00,0.0,25.0,,15,{minutes},False"
        )
    lines.append(
        "O0000009,C000006,SBEN00,RBEN001,BLR,2026-09-30T19:30:00Z,legacy_pos,CANCELLED,100.00,0.0,25.0,,15,,False"
    )
    orders = _read("\n".join(lines) + "\n")
    raw_dir = write_costs(write_raw(folder / "raw", orders, _read(EXAMPLE_STORES_CSV)))
    write_answer_files(raw_dir, EXAMPLE_D_CUSTOMERS, free=set(EXAMPLE_D_CUSTOMERS[:3]))
    write_customers(raw_dir, dict.fromkeys(EXAMPLE_D_CUSTOMERS, ("Bengaluru", 90)))
    return clean_folder(raw_dir, folder / "data")


TRIAL_CUSTOMERS = [f"C{number:06d}" for number in range(60)]
# Drawn at random: every second customer would follow the pattern of the cities and history.
TRIAL_FREE = set(random.Random(1).sample(TRIAL_CUSTOMERS, 30))
TRIAL_CITIES = ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")


def trial_orders() -> pd.DataFrame:
    """The two weeks of `two_weeks_orders`, plus history before launch and cancelled night orders.

    Customers 40 to 59 never order at night. Free delivery users pay no night fee.
    """
    orders = two_weeks_orders()
    at_night = orders["created_at"].str.slice(11, 13).astype(int) < 4
    free = orders["customer_id"].isin(TRIAL_FREE)
    orders = orders.assign(delivery_fee=orders["delivery_fee"].mask(at_night & free, "0.0"))
    at_noon, at_one = orders.iloc[1], orders.iloc[3]
    history = [
        {
            **at_noon,
            "order_id": f"O{5000000 + 10 * number + copy:07d}",
            "customer_id": customer,
            "created_at": f"2026-08-{5 + number % 20:02d} {10 + copy}:15:00",
            "gmv": f"{200 + 7 * number + 30 * copy}.00",
        }
        for number, customer in enumerate(TRIAL_CUSTOMERS)
        for copy in range(number % 4)
    ]
    cancelled = [
        {**at_one, "order_id": f"O{6000000 + number:07d}", "customer_id": f"C{number:06d}",
         "created_at": f"2026-10-0{1 + number % 5} 02:{number:02d}:00", "status": "CANCELLED", "delivered_minutes": ""}
        for number in (2, 3, 7, 45)
    ]  # fmt: skip
    return pd.concat([orders, pd.DataFrame(history), pd.DataFrame(cancelled)], ignore_index=True)


@pytest.fixture(scope="session")
def trial_source(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The trial after the clean, economics and answers commands. Copy it first: see `trial`."""
    project = tmp_path_factory.mktemp("trial")
    stores = _read(EXAMPLE_STORES_CSV.replace("SBEN01,Bengaluru,False", "SGUR00,Gurugram,True"))
    raw_dir = write_costs(write_raw(project / "raw", trial_orders(), stores))
    write_answer_files(raw_dir, TRIAL_CUSTOMERS, TRIAL_FREE)
    write_customers(
        raw_dir,
        {
            customer: (TRIAL_CITIES[(number // 2) % 4], 60 + 13 * number % 200)
            for number, customer in enumerate(TRIAL_CUSTOMERS)
        },
    )
    clean_folder(raw_dir, project / "data")
    folders = (raw_dir, project / "data", project / "outputs")
    pipeline.run_economics(*folders, TWO_WEEKS, targets=())
    pipeline.run_answers(*folders, TWO_WEEKS, targets=())
    return project


@pytest.fixture
def trial(trial_source: Path, tmp_path: Path) -> Path:
    """A copy that a test may change. Holds raw/, data/ and outputs/."""
    return Path(shutil.copytree(trial_source, tmp_path / "trial"))
