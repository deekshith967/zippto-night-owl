# Data Cleaning Implementation Plan

> **For implementers:** work task by task with superpowers:executing-plans. Write each test before its code. Do not start until the plan is approved.

**Status:** approved and carried out on 23 December 2026. Results are in the [M1 report](../reports/2026-12-23-m1-data-quality.md). Changes made along the way are in Part 10.

**Goal:** turn the raw order file into one trusted table of delivered orders, with a record of what happened to every raw row.

**Architecture:** Python (pandas) cleans the data. DuckDB SQL then recalculates the results directly from the raw CSV, using separate logic. Files are written only if every check passes.

**Tech stack:** Python 3.13, pandas 3.1.2, DuckDB 2.0.1, PyArrow 26.0.1, pytest 9.2.0. All installed.

**Spec:** [design document](../design/2026-12-23-night-owl-design.md), sections 3.1, 3.2, 5.2 and 5.3, and [DECISIONS.md](../../DECISIONS.md).

**In scope:** M1 data quality. **Out of scope:** store-night costs, margins, the 12 answers, experiment, dashboard, forecast and chat. Those start from this phase's output.

## Global constraints

- Files in `data/raw/` are opened read-only. Their SHA-256 hashes are checked before **and after** each run.
- All outputs go under `data/processed/` and `data/audit/`. Git ignores both.
- Order window (IST): `2026-08-03 00:00:00 <= order time < 2026-11-23 00:00:00`.
- Nothing is fixed by guessing. An unknown value stops the run.
- Money totals are compared in whole paise, so rounding cannot hide a difference.

---

## Part 1. Cleaning rules

Rules run in this order. "Stop" means the run ends with an error and writes no cleaned output.

| # | Rule | Expected effect | Stop if |
|---|---|---|---|
| R1 | Check the hashes of all raw files | 9 files match | Any file is missing or changed |
| R2 | Load every column as text and number each raw row from 1 | 340,249 rows, 15 columns | Columns differ |
| R3 | Convert `created_at` to IST: add 5 h 30 min if it ends in `Z`, otherwise keep it | 102,224 rows converted, 238,025 kept | A value fits neither format, or `Z` does not match `legacy_pos` |
| R4 | Trim city, ignore case, and map to 4 names | 102,359 rows changed | A name is unknown, or differs from the store's city |
| R5 | Convert numbers and flags to proper types | 0 rows changed in meaning | A value cannot be read; an unknown status; GMV not negative on a refund, or not positive on any other row; `delivered_minutes` missing on a delivered order |
| R6 | Remove repeated `order_id`s (Part 2) | 3,702 rows removed | Copies disagree on any business field |
| R7 | Remove test orders (`is_test`) | 900 rows removed | A row with a `T` ID or customer `C_TEST_QA` is not flagged as a test, or the reverse |
| R8 | Attach refunds to their original orders (Part 3) | 10,005 rows moved | Any stopping check in Part 3 fails |
| R9 | Exclude cancelled orders | 8,661 rows excluded | |
| R10 | Keep orders placed inside the window | 0 rows excluded | |

City map: `bombay`, `mumbai` to Mumbai; `bangalore`, `blr`, `bengaluru` to Bengaluru; `gurgaon`, `gurugram` to Gurugram; `hyd`, `hyderabad` to Hyderabad.

**Left as they are, because they are valid:**

- Blank `promo_code` (280,899 raw rows): no promo was used.
- Blank `delivered_minutes` (18,921 raw rows): cancelled and refund rows only.
- Very large orders (up to ₹4,088.40): no evidence of error.
- 202 pairs where a customer ordered twice within five minutes: order values differ, so they are treated as separate orders. The count is reported.

## Part 2. Duplicate resolution

1. Standardise time, city and types first (R3 to R5).
2. Compare all copies of an `order_id` on 13 business fields: customer, store, rider, standard city, IST time, status, GMV, discount, delivery fee, promo code, promised minutes, delivered minutes and test flag.
3. If any field differs, stop. Write every version to `data/audit/duplicate_conflicts.parquet`.
4. Otherwise keep one copy: `app` before `legacy_pos`, then the lowest raw row number.
5. Record every removed row beside the row kept.

| Validation | Expected |
|---|---|
| Rows removed | 3,702 |
| Largest number of copies | 2 |
| Conflicts | 0 |
| Identical in every raw column | 1,133 |
| Differ in city spelling only | 1,022 |
| Differ in time format and source only | 775 |
| Differ in city, time format and source | 772 |
| Removed rows by type | 3,461 delivered, 101 cancelled, 123 refunds, 17 test |
| Mixed-source pairs showing the same moment after conversion | 1,547 of 1,547 |

**The choice does not affect results.** A test reverses the preference to `legacy_pos` and confirms that every business field in the final table stays the same.

## Part 3. Refund attribution

1. Remove the `-R` ending to find the original order ID.
2. Join to the cleaned delivered orders.
3. Store the refund as a positive `refund_amount`, with its own ID and time kept for reference.
4. The order's own city, hour and week are used from then on. The refund's time never decides anything.

| Validation | Expected | Stops the run |
|---|---|---|
| Refunds with a delivered, non-test original order | 10,005 of 10,005 | Yes |
| Refunds per order | At most 1 | Yes |
| Customer, store or rider differs from the original | 0 | Yes |
| Refund larger than the order's GMV | 0 | Yes |
| Refund value before and after attaching | ₹33,74,553.45 both | Yes |
| Refund time minus order time | Exactly 6 hours for all | No, reported only |
| Attached to orders since launch / before launch | 5,677 / 4,328 | No, reported only |

## Part 4. Before-and-after counts

| Step | Rows removed | Rows left |
|---|---|---|
| Raw file | | 340,249 |
| Duplicates (R6) | 3,702 | 336,547 |
| Test orders (R7) | 900 | 335,647 |
| Refund rows attached to orders (R8) | 10,005 | 325,642 |
| Cancelled (R9) | 8,661 | 316,981 |
| Outside the window (R10) | 0 | **316,981** |

**Money control totals for delivered orders**

| | GMV |
|---|---|
| Raw delivered rows | ₹18,15,99,936.46 |
| Less duplicates | ₹19,67,844.26 |
| Less test orders | ₹886.00 |
| **Clean delivered orders** | **₹17,96,31,206.20** |

The ₹886.00 covers all 886 raw delivered test rows at ₹1 each, including their duplicates, so the "duplicates" line covers non-test rows only.

Clean discounts total ₹37,07,360.81 and delivery fees ₹46,54,295.00.

## Part 5. Proof that no valid record is lost

| # | Check | How it works | Expected |
|---|---|---|---|
| V1 | **Row ledger** | Each raw row gets exactly one outcome: kept, duplicate, test, refund attached, cancelled or outside window | 340,249 rows, none missing, none counted twice |
| V2 | **Independent recount** | DuckDB SQL reads the raw CSV and works out each row's outcome with its own logic | Every row has the same outcome as in the ledger |
| V3 | **Two-way comparison** | Compare the set of valid delivered IDs in the raw file with the clean table | 0 missing, 0 extra |
| V4 | **Values unchanged** | Compare GMV, discount, fee, minutes and IDs in the clean table with the raw row each came from | 0 differences |
| V5 | **Money totals** | Clean totals against totals recalculated from the raw CSV in SQL, in paise | Exact match |
| V6 | **Coverage** | Delivered orders by day | All 112 days present, 2,463 to 3,277 orders each |
| V7 | **Order of the file does not matter** | Shuffle the raw rows and clean again | Same business content |
| V8 | **Time zone sense check** | Count night orders before launch, when there was no night service | 0 after conversion; 3,413 if conversion is skipped |
| V9 | **Missed duplicates** | Look for different IDs with the same customer, store, time and GMV | 0 |

V2 matters most. It would catch a mistake in the Python logic that the Python tests share. It cannot catch a wrong rule, because both sides follow the same approved rules.

V8 is the strongest evidence for the time zone rule, since it uses a fact about the business and not the cleaning logic.

## Part 6. Outputs

| File | Contents | Rows |
|---|---|---|
| `data/processed/orders_clean.parquet` | Delivered orders | 316,981 |
| `data/audit/row_ledger.parquet` | Raw row number, order ID, outcome, and the row kept in its place if a duplicate | 340,249 |
| `data/audit/duplicate_audit.parquet` | Raw values of both copies, what differed, which was kept | 3,702 |
| `data/audit/dq_summary.json` | Counts, rules, totals and check results. No IDs | |

**`orders_clean` columns:** `order_id`, `customer_id`, `store_id`, `rider_id`, `city`, `order_time_ist`, `gmv`, `discount`, `delivery_fee`, `promo_code`, `promised_minutes`, `delivered_minutes`, `refund_amount` (0 if none), `refund_order_id`, `refund_time_ist`, `source_system`, `was_utc`, `raw_row`.

Night flags, weeks, costs and experiment groups are added in the next phase, not here.

---

## Part 7. Implementation tasks

### File structure

| File | Responsibility |
|---|---|
| `nightowl/__init__.py` | Empty package marker |
| `nightowl/config.py` | Paths, hashes, dates, city map, expected counts |
| `nightowl/clean.py` | Rules R1 to R10. No file writing |
| `nightowl/quality.py` | Checks V1 to V9 and the summary |
| `nightowl/pipeline.py` | Runs cleaning, then checks, then writes |
| `sql/checks/row_outcomes.sql` | Independent recount for V2 |
| `tests/conftest.py` | Small made-up dataset, written to a temporary folder as CSV |
| `tests/test_clean.py`, `tests/test_quality.py`, `tests/test_real_data.py` | Tests |

All errors use one class, `CleaningError(rule: str, message: str, rows: DataFrame | None)`, so a failure always names its rule.

### Review focus

Conditions the real file does not contain, each pinned by a test in the task shown:

1. A failed run after a successful one must not leave a mix of old and new files (Task 5).
2. Three copies of the same order: keep one, record two (Task 2).
3. A refund whose original order is cancelled, a test order or missing: stop (Task 3).
4. A time with neither expected format, such as `+05:30` at the end: stop, never guess (Task 1).
5. A UTC order late on 22 November that falls on 23 November in IST: marked outside the window, not lost (Task 3).

### Task 1: Load and standardise (R1 to R5)

**Files:** create `nightowl/__init__.py`, `nightowl/config.py`, `nightowl/clean.py`, `tests/conftest.py`, `tests/test_clean.py`

**Produces:**
- `verify_raw_files(raw_dir: Path, expected: dict[str, str]) -> None`
- `read_orders(raw_dir: Path) -> DataFrame` (text columns plus `raw_row`)
- `standardise(raw: DataFrame, stores: DataFrame) -> DataFrame` (adds `order_time_ist`, `was_utc`, `city_raw`, `created_at_raw`; types converted)

- [x] Write tests:
  - `2026-09-27T18:30:00Z` becomes `2026-09-28 00:00:00`; `2026-09-28 00:00:00` is unchanged.
  - `"bengaluru "`, `BLR`, `Bangalore` all become `Bengaluru`; `Pune` raises `CleaningError` with rule `R4`.
  - A `Mumbai` order at a Bengaluru store raises `R4`.
  - `2026-09-28T00:00:00+05:30` raises `R3`; a `Z` time on an `app` row raises `R3`.
  - Status `RETURNED`, a blank GMV, and a delivered row without minutes each raise `R5`.
  - One changed byte in a raw file raises `R1`.
  - The input table is not modified.
- [x] Run `pytest tests/test_clean.py`; expect failures because the functions do not exist.
- [x] Implement the three functions and `CleaningError`.
- [x] Run again; expect all to pass.

### Task 2: Resolve duplicates (R6)

**Files:** modify `nightowl/clean.py`, `tests/test_clean.py`

**Consumes:** output of `standardise`. **Produces:** `resolve_duplicates(orders: DataFrame, prefer: str = "app") -> tuple[DataFrame, DataFrame]` (kept rows, audit)

- [x] Write tests:
  - A pair differing only in city spelling, time format and source gives one row, from `app`.
  - Two `app` copies keep the lower `raw_row`.
  - Three copies keep one and audit two.
  - A pair with GMV 100.00 and 100.01 raises `R6`, and the error holds both rows.
  - Blank promo code on both copies counts as equal.
  - The audit names what differed: `identical`, `city`, `time+source` or `city+time+source`.
- [x] Run; expect failure. Implement. Run; expect pass.

### Task 3: Test orders, refunds, cancellations and window (R7 to R10)

**Files:** modify `nightowl/clean.py`, `tests/test_clean.py`

**Consumes:** kept rows. **Produces:**
- `attach_refunds(kept: DataFrame) -> DataFrame`
- `clean_orders(raw: DataFrame, stores: DataFrame, prefer: str = "app") -> CleanResult`
- `CleanResult`: frozen dataclass with `orders`, `ledger`, `duplicate_audit`

Outcome names: `kept`, `duplicate`, `test`, `refund_attached`, `cancelled`, `outside_window`. If several apply, the first in the order duplicate, test, cancelled, window, refund wins (changed; see Part 10).

- [x] Write tests:
  - A refund of -60.00 for an order of 100.00 gives `refund_amount` 60.00, GMV still 100.00, and one row.
  - A refund stamped `2026-11-23 04:00:00` for an order at `2026-11-22 22:00:00` is attached.
  - Refunds pointing to a missing, cancelled or test order each raise `R8`. So do two refunds for one order, and a refund above GMV.
  - `2026-08-03 00:00:00` is kept; `2026-11-23 00:00:00` is `outside_window`; `2026-11-22T18:30:00Z` is `outside_window`.
  - Order ID `T0000001` with `is_test` False raises `R7`.
  - Ledger length equals raw length and each `raw_row` appears once.
- [x] Run; expect failure. Implement. Run; expect pass.

### Task 4: Independent checks (V1 to V9)

**Files:** create `nightowl/quality.py`, `sql/checks/row_outcomes.sql`, `tests/test_quality.py`

**Consumes:** `CleanResult`, the raw folder. **Produces:**
- `run_checks(result: CleanResult, raw_dir: Path, expected: ExpectedCounts | None) -> list[CheckResult]`
- `CheckResult`: frozen dataclass with `check`, `passed`, `expected`, `actual`
- `ExpectedCounts`: frozen dataclass in `config.py` holding the fixed numbers from Parts 1 to 5

V1 to V9 compare the result with the raw file supplied, so they work on any dataset. The fixed numbers in this plan are compared only when `expected` is given, which the pipeline always does for the real data.

`row_outcomes.sql` returns `raw_row, outcome`. It must read the raw CSV itself and must not use any table or function from `clean.py`. Row numbers must follow the file's order, so a test compares `order_id` for every row number with the Python load.

- [x] Write tests that damage a correct result and expect the named check to fail:
  - Delete one valid order from `orders`: V3 and V5 fail.
  - Change one ledger outcome: V2 fails.
  - Change one GMV by ₹0.01: V4 and V5 fail.
  - Drop one ledger row: V1 fails.
  - Skip the time conversion on a pre-launch UTC order: V8 fails.
- [x] Run; expect failure. Implement. Run; expect pass.

These tests matter because a check that never fails proves nothing.

### Task 5: Run it and accept the result

**Files:** create `nightowl/pipeline.py`, `tests/test_real_data.py`; modify `DEVELOPMENT_LOG.md`

**Produces:** `python -m nightowl.pipeline clean`

It checks hashes, cleans, runs V1 to V9, writes to a temporary folder, checks hashes again, and only then replaces the final files. If anything fails it exits with code 1 and leaves earlier outputs untouched.

- [x] Write tests:
  - After a forced failure, existing outputs are byte-for-byte unchanged.
  - On the real data, every number in Parts 1 to 5 matches. These tests are skipped, with a visible message, if the raw files are absent.
  - Running twice gives identical content.
- [x] Run; expect failure. Implement. Run the full suite, `ruff check .` and coverage; expect passes and at least 80%.
- [x] Run the pipeline, then review `dq_summary.json` against this plan.
- [x] Ask `ecc:python-reviewer` and `ecc:database-reviewer` to review the code and SQL. Confirm each finding against the data before acting on it.
- [x] Update the development log and present results for review.
- [x] Commit locally once the whole phase passes: code, tests, SQL and documents only.

## Part 8. If an actual number differs from this plan

The numbers here came from read-only exploration, not from the final code. If they disagree:

1. Stop. Do not change the expected number to make a test pass.
2. Find which rows differ, using the ledger.
3. Report the cause before changing either the code or the plan.

## Part 9. Limitations

- An error recorded identically in both copies of an order cannot be seen.
- "Prefer `app`" is a convention. The data has no "last updated" field to prove which copy is original.
- The 16-week end date is derived, not stated in the files.
- V2 shares the approved rules with the Python code, so it checks the work, not the rules.

## Part 10. Changes made during implementation

No expected number was changed. These were added or corrected:

| Change | Why |
|---|---|
| V10: every raw refund row is traced, and SQL confirms that each refund matches one delivered order | Totals alone would not notice a refund attached to the wrong order |
| V11: SQL confirms that no copies of an order disagree | The SQL recount had trusted the Python rule |
| V12: the duplicate audit is compared with the raw file | Nothing checked it |
| V2 also compares ledger details, rule counts and all 15 raw columns. V4 compares every clean column, including city, time, refund columns and `was_utc` | The plan named only some of them |
| A refund whose order is outside the window is marked `outside_window`, not `refund_attached` | It leaves with its order. No row is affected today |
| Extra stops: ID format, `-R` ending if and only if the status is `REFUNDED`, negative discount or fee, more than two decimals, money above seven digits, minutes above three digits or not whole, impossible dates, unknown store or source, an empty file, a repeated store | The approved rule is to stop rather than guess. No row is affected today |
| Audit labels name any raw field that differs, not only city, time and source | "Identical" should mean identical |
| Ledger also has `status` and `attached_to_order_id`; `kept_raw_row` is filled for every row | Needed to trace refunds |
| Summary also has file hashes, one table of issues with raw counts, fixes and rows left, and facts that are reported but not tested. It replaces the `dq_log` table in the design | Lets a reader confirm which run produced the files |
| `CleanResult` also holds `rule_counts` | The summary and SQL comparison need them |
| `row_outcomes.sql` also builds the expected clean orders, conflicting copies, bad refunds and close pairs | V4, V10, V11 and the close-pair count use them |
| The duplicate conflicts file is deleted after the next good run | An old conflict should not look current |
| If replacing the files fails or is interrupted, the previous files are put back | The plan only covered failures before that point |
| Added `pyproject.toml` and `tests/test_pipeline.py` | Test and lint settings; tests for the pipeline |
