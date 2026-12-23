"""Made-up orders with results worked out by hand.

Hand calculation for ORDERS_CSV (26 raw rows):

    kept 13 + duplicate 7 + test 1 + refund 1 + cancelled 1 + outside window 3 = 26

    GMV of kept orders
      100.00 + 200.50 + 300.25 + 150.00 + 80.10 + 90.20 + 110.00
      + 120.00 + 130.00 + 140.00 + 500.00 + 210.00 + 215.00 = 2346.05
    Discount   20.00 + 10.01 + 12.35 + 50.00 = 92.36
    Fees       10 orders x 15.00 = 150.00
    Refunds    60.40
"""

import io
from pathlib import Path

import pandas as pd
import pytest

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
