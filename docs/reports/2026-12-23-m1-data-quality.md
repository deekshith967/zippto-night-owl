# M1 Report: Data Quality

**Date:** 23 December 2026. **Dataset:** v1.1, raw files unchanged.

**Result:** 340,249 raw rows became **316,981 delivered orders** worth **₹17,96,31,206.20**. Every raw row is accounted for, and all 50 checks pass.

To reproduce: `python -m nightowl.pipeline clean`

## What was removed, and why

| Step | Rows removed | Rows left |
|---|---|---|
| Raw file | | 340,249 |
| Second copies of the same order | 3,702 | 336,547 |
| Test orders | 900 | 335,647 |
| Refund rows, attached to their original orders | 10,005 | 325,642 |
| Cancelled orders | 8,661 | 316,981 |
| Outside the 16-week window | 0 | **316,981** |

102,224 times were converted from UTC to IST, and 102,359 city names were standardised to four.

| Clean totals | |
|---|---|
| Order value (GMV) | ₹17,96,31,206.20 |
| Discounts | ₹37,07,360.81 |
| Delivery fees | ₹46,54,295.00 |
| Refunds (kept separately, GMV not reduced) | ₹33,74,553.45 |

## Duplicates

3,702 order IDs appear exactly twice. Times and city names were standardised first, then the copies were compared on 13 business fields. **None disagreed.**

| How the two copies differ | Pairs |
|---|---|
| Not at all | 1,133 |
| City spelling | 1,022 |
| Time format and source system | 775 |
| City, time format and source system | 772 |

The `app` copy is kept when there is a choice. Preferring the other system gives the same business values, so the choice does not affect any answer. Both raw versions of every pair are saved in the audit file.

## Refunds: the 123 extra rows

The raw file has 10,128 refund rows but only 10,005 different refunds.

| | Rows | Value |
|---|---|---|
| Raw refund rows | 10,128 | ₹34,14,789.14 |
| Second copies of a refund | 123 | ₹40,235.69 |
| **Unique refunds** | **10,005** | **₹33,74,553.45** |

- 9,882 refund IDs appear once and 123 appear twice: 9,882 + 2 × 123 = 10,128.
- In all 123 pairs, the value, customer, store, rider, IST time and status are the same. 42 pairs are identical, 31 differ in city spelling, 26 in time format and source, and 24 in all three.
- Counting them would overstate refunds by ₹40,235.69.
- Each unique refund matches exactly one delivered order, with the same customer, store and rider. None exceeds its order's value.
- Every refund is recorded exactly 6 hours after its order. The order's own time is used, because 3,845 refunds carry a later date than their order, and 36 fall after the window closes.
- 5,677 refunds belong to orders placed since launch and 4,328 to earlier orders.

## Orders close together

In 202 pairs, one customer placed two different orders within five minutes. Closeness alone does not show duplication, so **none were removed as duplicates**. In 191 pairs both orders are in the clean table. In the other 11, one order was cancelled and is excluded for that reason.

## Why the result can be trusted

| Evidence | Result |
|---|---|
| Every raw row has exactly one outcome | 340,249 of 340,249 |
| Separate SQL calculation from the raw file | Same outcome for every row, and same value in every column of every clean order |
| Numbers written in the plan before the code existed | All match |
| Night orders before night delivery launched | 0. Without the time conversion there would be 3,413 |
| Raw rows shuffled and cleaned again | Same content |
| Pipeline run twice | Identical files |
| Raw file hashes, before and after | Unchanged |
| Tests | 168 passed, 98% of code covered |
| Deliberate errors introduced into a scratch copy | 24 of 24 noticed |

The SQL reaches several answers differently: it uses a time zone database instead of adding 5 h 30 min, takes the city from the store instead of a spelling list, and finds refunds and test orders by ID instead of by status or flag.

## Independent reviews

Six AI reviewers were asked to look for problems, and all six returned reports. The planner and test-design reviewers worked before the code was written; the other four reviewed the finished code. None changed any project file. **None found an error in the cleaned data.** One recounted everything from the raw file without using project code and matched every total.

After the fixes, the full test suite was run again. The four code reviewers were not asked to look a second time.

### Findings on the finished code, and what was done

"Confirmed" means a new test failed on the old code, or the claim was checked directly.

| Finding | Raised by | Severity | Outcome |
|---|---|---|---|
| Wrong "no outputs were changed" message; a partly failed restore stopped early | Python, code | High / Medium | Confirmed, fixed |
| Six of 13 duplicate fields not covered by tests | Code | High | Confirmed, tests added |
| Ctrl+C while files are replaced was not undone | Python, code, security | Medium / Low | Confirmed, fixed |
| Ledger details, duplicate audit and time zone flag not checked | Python, database, code | Medium | Confirmed, fixed (V2, V4, V12) |
| SQL did not test the "copies agree" and "refund matches" rules | Database | Medium | Confirmed, fixed (V10, V11) |
| Some plan numbers not compared automatically | Code | Medium | Confirmed, fixed |
| Audit file held raw text for only three fields; summary lacked steps and totals | Code | Medium | Confirmed, fixed |
| Plan and code gave a different order of outcomes for a refund outside the window | Python, code | Medium / Low | Confirmed, plan corrected; see D14 |
| Test for a refund of a test order passed for the wrong reason | Code | Medium | Confirmed, rewritten |
| Boundary cases missing: 04:00, 300 seconds, unknown source, misread values | Code | Low | Tests added |
| "Identical" label did not compare all raw text | Python | Low | Confirmed, fixed |
| Odd input: other-alphabet digits, very long numbers, repeated store, empty file | Python, database | Low | Confirmed, now stops with a named rule |
| SQL called a refund without an order "attached" | Database | Low | Confirmed, fixed |
| Two rule counts came only from Python | Database | Low | Confirmed, fixed; SQL counts all nine |
| Checks run before the files are written, not on the saved files | Database | Low | Covered by a test instead of a step in every run |
| DuckDB could write temporary order rows to disk | Security | Low | Switched off |
| `.gitignore` gaps outside `data/` | Security | Low | Fixed |
| Hard-to-explain code, unused parameter, always-true assertion | Python, code | Low | Simplified or removed |
| Two runs at once would clash | Python | Low | Documented: run one at a time |
| Raw file read twice per run | Code | Low | Not changed: a few seconds, and simpler to explain |
| Unexpected errors show a full error trace | Python | Low | Not changed on purpose: they should be loud |
| Indirect dependencies not pinned | Security | Low | Deferred to deployment |
| Reference answers and author email are in the repository history | Security | Low | Deferred to publication (D12, O4). Nothing is public |

## Limits

- If both copies of an order contain the same error, it cannot be seen.
- Preferring `app` is a convention. Nothing in the data proves which copy came first.
- The 16-week end date is worked out from the data, not stated in the files.
- SQL and Python follow the same approved rules, so agreement does not prove the rules are right.
- A future file with a new kind of problem stops the pipeline only if a rule covers that problem.
