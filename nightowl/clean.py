"""Cleaning rules R1 to R10 from docs/plans/2026-12-23-data-cleaning-plan.md.

Nothing here writes files or guesses. A value that no rule covers raises
CleaningError, which names the rule.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from nightowl.config import (
    CITY_MAP,
    ORDER_COLUMNS,
    REFUND_SUFFIX,
    SOURCES,
    STATUSES,
    TEST_CUSTOMER,
    UTC_TO_IST,
    WINDOW_END,
    WINDOW_START,
)

# [0-9] and not \d, because \d also accepts digits from other alphabets.
IST_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}"
UTC_PATTERN = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"

ID_PATTERNS = {
    "order_id": r"[OT][0-9]{7}(-R)?",
    "customer_id": rf"C[0-9]{{6}}|{TEST_CUSTOMER}",
    "rider_id": r"R[A-Z]{3}[0-9]{3}",
}
MONEY_PATTERN = r"-?[0-9]{1,7}(\.[0-9]{1,2})?"
WHOLE_MINUTES_PATTERN = r"[0-9]{1,3}"
MINUTES_PATTERN = r"[0-9]{1,3}(\.0)?"
MONEY_COLUMNS = ["gmv", "discount", "delivery_fee"]

# Every raw column except the ID, which is the same on all copies of an order.
RAW_FIELDS = [column for column in ORDER_COLUMNS if column != "order_id"]
# Shorter names for two of them in the audit's "difference" column.
SHORT_NAMES = {"created_at": "time", "source_system": "source"}

# Two copies of an order must agree on all of these.
BUSINESS_FIELDS = [
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "order_time_ist",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
]

CLEAN_COLUMNS = [
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "order_time_ist",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "refund_amount",
    "refund_order_id",
    "refund_time_ist",
    "source_system",
    "was_utc",
    "raw_row",
]


class CleaningError(Exception):
    """The data broke a rule, so cleaning stopped."""

    def __init__(self, rule: str, message: str, rows: pd.DataFrame | None = None) -> None:
        super().__init__(f"{rule}: {message}")
        self.rule = rule
        self.rows = rows


@dataclass(frozen=True)
class CleanResult:
    """The clean orders, and what happened to every raw row."""

    orders: pd.DataFrame
    ledger: pd.DataFrame
    duplicate_audit: pd.DataFrame
    rule_counts: dict[str, int]


def to_paise(rupees: pd.Series) -> pd.Series:
    """Whole paise, rounded, so that money totals are exact."""
    return (rupees * 100).round().astype("int64")


def _stop_if(bad: pd.Series, rule: str, message: str, rows: pd.DataFrame) -> None:
    if bad.any():
        broken = rows[bad]
        first = ", ".join(str(n) for n in broken["raw_row"].head(5))
        raise CleaningError(rule, f"{message} ({len(broken)} rows, first: {first})", broken)


# --- R1 and R2: load ----------------------------------------------------------


def verify_raw_files(raw_dir: Path, expected: dict[str, str]) -> None:
    """R1: every raw file must be present and unchanged."""
    for name, digest in expected.items():
        path = raw_dir / name
        if not path.is_file():
            raise CleaningError("R1", f"raw file is missing: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise CleaningError("R1", f"raw file has changed: {name}")


def read_orders(raw_dir: Path) -> pd.DataFrame:
    """R2: read every value as text and number the rows from 1."""
    orders = _read_text(raw_dir / "orders.csv")
    if list(orders.columns) != ORDER_COLUMNS:
        # Without a header, the first line is an order. So say what is missing, not what is there.
        missing = [column for column in ORDER_COLUMNS if column not in orders.columns]
        problem = f"missing {', '.join(missing)}" if missing else "other columns or another order"
        raise CleaningError("R2", f"unexpected columns in orders.csv: {problem}")
    if orders.empty:
        raise CleaningError("R2", "orders.csv has no rows")
    return orders.assign(raw_row=np.arange(1, len(orders) + 1))


def read_stores(raw_dir: Path) -> pd.DataFrame:
    """Read the stores. Each must appear once, because orders look up their city here."""
    stores = _read_text(raw_dir / "stores.csv")
    if not {"store_id", "city"} <= set(stores.columns) or stores["store_id"].duplicated().any():
        raise CleaningError("R2", "stores.csv must have one row per store, with its city")
    return stores


def _read_text(path: Path) -> pd.DataFrame:
    # keep_default_na=False keeps blanks as "" and text such as "NA" as typed.
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


# --- R3 to R5: standardise ----------------------------------------------------


def standardise(raw: pd.DataFrame, stores: pd.DataFrame) -> pd.DataFrame:
    """R3 to R5: IST times, four city names, and proper types.

    The original text of every column is kept beside it, ending in _raw.
    """
    times, was_utc = _to_ist(raw)
    city = _standard_city(raw, stores)
    _check_values(raw)
    typed = raw.assign(
        order_time_ist=times,
        was_utc=was_utc,
        city=city,
        promised_minutes=raw["promised_minutes"].astype("int64"),
        delivered_minutes=pd.to_numeric(raw["delivered_minutes"]).astype("Int64"),
        is_test=raw["is_test"] == "True",
        **{column: pd.to_numeric(raw[column]).astype("float64") for column in MONEY_COLUMNS},
    ).drop(columns="created_at")
    return pd.concat([typed, raw[RAW_FIELDS].add_suffix("_raw")], axis=1)


def _to_ist(raw: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    created = raw["created_at"]
    was_utc = created.str.fullmatch(UTC_PATTERN)
    is_ist = created.str.fullmatch(IST_PATTERN)
    _stop_if(~(was_utc | is_ist), "R3", "unknown time format", raw)
    from_legacy = raw["source_system"] == "legacy_pos"
    _stop_if(was_utc != from_legacy, "R3", "time zone does not match the source system", raw)

    text = created.str.replace("T", " ").str.removesuffix("Z")
    times = pd.to_datetime(text, format=TIME_FORMAT, errors="coerce")
    _stop_if(times.isna(), "R3", "impossible date or time", raw)
    ist = times.where(~was_utc, times + UTC_TO_IST)
    return ist.astype("datetime64[us]"), was_utc


def _standard_city(raw: pd.DataFrame, stores: pd.DataFrame) -> pd.Series:
    city = raw["city"].str.strip().str.lower().map(CITY_MAP)
    _stop_if(city.isna(), "R4", "unknown city", raw)
    store_city = raw["store_id"].map(stores.set_index("store_id")["city"])
    _stop_if(store_city.isna(), "R4", "unknown store", raw)
    _stop_if(city != store_city, "R4", "city differs from the store's city", raw)
    return city


def _check_values(raw: pd.DataFrame) -> None:
    for column, pattern in ID_PATTERNS.items():
        _stop_if(~raw[column].str.fullmatch(pattern), "R5", f"unexpected {column}", raw)
    for column, allowed in (
        ("status", STATUSES),
        ("source_system", SOURCES),
        ("is_test", ("True", "False")),
    ):
        _stop_if(~raw[column].isin(allowed), "R5", f"unexpected {column}", raw)

    for column in MONEY_COLUMNS:
        _stop_if(~raw[column].str.fullmatch(MONEY_PATTERN), "R5", f"unreadable {column}", raw)
    is_refund = raw["status"] == "REFUNDED"
    gmv = pd.to_numeric(raw["gmv"])
    _stop_if(is_refund & (gmv >= 0), "R5", "refund value is not negative", raw)
    _stop_if(~is_refund & (gmv <= 0), "R5", "order value is not positive", raw)
    for column in ("discount", "delivery_fee"):
        _stop_if(pd.to_numeric(raw[column]) < 0, "R5", f"negative {column}", raw)
    has_suffix = raw["order_id"].str.endswith(REFUND_SUFFIX)
    _stop_if(is_refund != has_suffix, "R5", "refund status and order ID disagree", raw)

    promised_ok = raw["promised_minutes"].str.fullmatch(WHOLE_MINUTES_PATTERN)
    _stop_if(~promised_ok, "R5", "unreadable promised_minutes", raw)
    minutes = raw["delivered_minutes"]
    minutes_ok = minutes.str.fullmatch(MINUTES_PATTERN) | (minutes == "")
    _stop_if(~minutes_ok, "R5", "unreadable delivered_minutes", raw)
    no_minutes = (raw["status"] == "DELIVERED") & (minutes == "")
    _stop_if(no_minutes, "R5", "delivered order without delivered_minutes", raw)


# --- R6: duplicates -----------------------------------------------------------


def resolve_duplicates(
    orders: pd.DataFrame, prefer: str = "app"
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """R6: keep one copy of each order, and record every copy removed.

    Copies must agree on all business fields. If any pair does not, stop.
    """
    ranked = orders.assign(rank=(orders["source_system"] != prefer).astype("int64")).sort_values(
        ["order_id", "rank", "raw_row"]
    )
    is_extra = ranked.duplicated("order_id")
    kept = ranked[~is_extra].drop(columns="rank").sort_values("raw_row")
    pairs = ranked[is_extra].merge(
        kept, on="order_id", suffixes=("_removed", "_kept"), validate="many_to_one"
    )

    same = [_same(pairs[f"{f}_removed"], pairs[f"{f}_kept"]) for f in BUSINESS_FIELDS]
    conflict = ~np.logical_and.reduce(same)
    if conflict.any():
        ids = pairs.loc[conflict, "order_id"].unique()
        versions = orders[orders["order_id"].isin(ids)].sort_values(["order_id", "raw_row"])
        raise CleaningError("R6", f"copies disagree for {len(ids)} order(s)", versions)
    return kept.reset_index(drop=True), _audit(pairs)


def _same(left: pd.Series, right: pd.Series) -> pd.Series:
    """Equal, or both blank. One blank against a value is a difference."""
    equal = (left == right).fillna(False).astype(bool)
    return equal | (left.isna() & right.isna())


def _audit(pairs: pd.DataFrame) -> pd.DataFrame:
    """Every removed copy beside the copy kept, both exactly as typed in the raw file."""
    difference = pd.Series("", index=pairs.index, dtype="str")
    raw_text = {}
    for field in RAW_FIELDS:
        kept, removed = pairs[f"{field}_raw_kept"], pairs[f"{field}_raw_removed"]
        raw_text[f"{field}_kept"], raw_text[f"{field}_removed"] = kept, removed
        name = SHORT_NAMES.get(field, field)
        # Where the two texts differ, add this field's name to the label.
        difference = difference.where(kept == removed, difference + "+" + name)
    audit = pd.DataFrame(
        {
            "order_id": pairs["order_id"],
            "kept_raw_row": pairs["raw_row_kept"],
            "removed_raw_row": pairs["raw_row_removed"],
            "difference": difference.str.removeprefix("+").replace("", "identical"),
            **raw_text,
        }
    )
    return audit.sort_values("removed_raw_row").reset_index(drop=True)


# --- R7 to R10: test orders, refunds, cancellations, window -------------------


def _check_test_markers(kept: pd.DataFrame) -> None:
    by_id = kept["order_id"].str.startswith("T")
    by_customer = kept["customer_id"] == TEST_CUSTOMER
    disagree = (by_id != kept["is_test"]) | (by_customer != kept["is_test"])
    _stop_if(disagree, "R7", "test order markers disagree", kept)


def attach_refunds(kept: pd.DataFrame) -> pd.DataFrame:
    """R8: delivered orders, each with its refund as a positive amount.

    A refund never becomes an order row. Its own time is kept for reference
    but decides nothing: the original order's time is used.
    """
    live = kept[~kept["is_test"]]
    delivered = live[live["status"] == "DELIVERED"]
    refunds = live[live["status"] == "REFUNDED"]
    refunds = refunds.assign(parent_id=refunds["order_id"].str.removesuffix(REFUND_SUFFIX))

    _stop_if(refunds["parent_id"].duplicated(keep=False), "R8", "order refunded twice", refunds)
    known = refunds["parent_id"].isin(delivered["order_id"])
    _stop_if(~known, "R8", "refund has no delivered original order", refunds)

    parent = delivered.set_index("order_id").loc[refunds["parent_id"]].set_index(refunds.index)
    for column in ("customer_id", "store_id", "rider_id"):
        differs = refunds[column] != parent[column]
        _stop_if(differs, "R8", f"refund has a different {column}", refunds)
    too_large = to_paise(-refunds["gmv"]) > to_paise(parent["gmv"])
    _stop_if(too_large, "R8", "refund is larger than the order", refunds)

    details = pd.DataFrame(
        {
            "order_id": refunds["parent_id"],
            "refund_amount": -refunds["gmv"],
            "refund_order_id": refunds["order_id"],
            "refund_time_ist": refunds["order_time_ist"],
        }
    )
    attached = delivered.merge(details, on="order_id", how="left", validate="one_to_one")
    attached = attached.assign(refund_amount=attached["refund_amount"].fillna(0.0))
    # A safety net: the checks above should already make this impossible.
    if to_paise(attached["refund_amount"]).sum() != to_paise(-refunds["gmv"]).sum():
        raise CleaningError("R8", "refund value changed while attaching")
    return attached


def clean_orders(raw: pd.DataFrame, stores: pd.DataFrame, prefer: str = "app") -> CleanResult:
    """Run R3 to R10 on raw text rows."""
    standard = standardise(raw, stores)
    kept, audit = resolve_duplicates(standard, prefer)
    _check_test_markers(kept)
    delivered = attach_refunds(kept)

    time = delivered["order_time_ist"]
    in_window = (time >= WINDOW_START) & (time < WINDOW_END)
    orders = delivered.loc[in_window, CLEAN_COLUMNS].sort_values("order_id")
    ledger = _ledger(standard, kept, set(delivered.loc[~in_window, "order_id"]))

    outcomes = ledger["outcome"].value_counts()
    counts = {
        "raw_rows": len(raw),
        "utc_rows": int(standard["was_utc"].sum()),
        "city_rows_changed": int((standard["city_raw"] != standard["city"]).sum()),
        "duplicates": int(outcomes.get("duplicate", 0)),
        "test_rows": int(outcomes.get("test", 0)),
        "refunds_attached": int(outcomes.get("refund_attached", 0)),
        "cancelled_rows": int(outcomes.get("cancelled", 0)),
        "outside_window_rows": int(outcomes.get("outside_window", 0)),
        "clean_orders": len(orders),
    }
    return CleanResult(orders.reset_index(drop=True), ledger, audit, counts)


def _ledger(standard: pd.DataFrame, kept: pd.DataFrame, outside: set[str]) -> pd.DataFrame:
    """One outcome for every raw row. The first that applies wins."""
    original_id = kept["order_id"].str.removesuffix(REFUND_SUFFIX)
    outcome = np.select(
        [
            kept["is_test"],
            kept["status"] == "CANCELLED",
            original_id.isin(outside),  # a refund leaves with its order
            kept["status"] == "REFUNDED",
        ],
        ["test", "cancelled", "outside_window", "refund_attached"],
        "kept",
    )
    of_order = pd.DataFrame(
        {
            "order_id": kept["order_id"],
            "kept_raw_row": kept["raw_row"],
            "outcome": pd.Series(outcome, index=kept.index, dtype="str"),
            "attached_to_order_id": original_id.where(outcome == "refund_attached"),
        }
    )
    ledger = standard[["raw_row", "order_id", "status"]].merge(
        of_order, on="order_id", how="left", validate="many_to_one"
    )
    is_extra = ledger["raw_row"] != ledger["kept_raw_row"]
    return ledger.assign(
        outcome=ledger["outcome"].mask(is_extra, "duplicate"),
        attached_to_order_id=ledger["attached_to_order_id"].mask(is_extra),
    ).sort_values("raw_row", ignore_index=True)
