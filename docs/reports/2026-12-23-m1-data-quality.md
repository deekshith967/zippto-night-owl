# M1 Report: Data Quality

**Date:** 23 December 2026. **Dataset:** v1.1, raw files unchanged.

**Result:** 340,249 raw rows became **316,981 delivered orders** worth **₹17,96,31,206.20**. Every raw row is accounted for, and all 55 checks pass.

To reproduce: `python -m nightowl.pipeline clean`

## What was wrong, and what was done

| Rule | Issue | Raw rows affected | Fix | Rows removed | Rows left |
|---|---|---|---|---|---|
| | Raw file | | | | 340,249 |
| R3 | Time recorded in UTC | 102,224 | Converted to IST | 0 | 340,249 |
| R4 | City spelled another way (9 spellings) | 102,359 | Mapped to four names | 0 | 340,249 |
| R6 | Order recorded twice | 3,702 | Kept one copy | 3,702 | 336,547 |
| R7 | Test order | 917 | Removed | 900 | 335,647 |
| R8 | Refund on its own row | 10,128 | Attached to its order | 10,005 | 325,642 |
| R9 | Cancelled order | 8,793 | Excluded | 8,661 | 316,981 |
| R10 | Outside the 16 weeks | 0 | Excluded | 0 | **316,981** |

"Affected" counts every raw row with the issue, so one row can appear under several. "Removed" can be smaller because an earlier rule had already removed some rows: for example, 17 of the 917 test rows were second copies.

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
| Tests | 246 passed, 98% of code covered |
| Deliberate errors introduced into a scratch copy | 80 of 80 noticed |

The SQL reaches several answers differently: it uses a time zone database instead of adding 5 h 30 min, takes the city from the store instead of a spelling list, and finds refunds and test orders by ID instead of by status or flag.

## Independent reviews

Six AI reviewers took part, in two rounds. All of them returned reports, none changed a project file, and **none found an error in the cleaned data.** Two of them recalculated the totals from the raw file without using project code, and every total matched.

- **Round 1:** the planner and test-design reviewers worked before the code was written. The Python, database, code and security reviewers checked the finished code.
- **Round 2:** all six checked the work after the first fixes. Every earlier high or medium finding was confirmed as resolved, or its explanation was accepted. They raised new medium findings, listed below, which are now fixed.

### Round 1 findings on the finished code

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

### Round 2 findings

| Finding | Raised by | Severity | Outcome |
|---|---|---|---|
| Report and summary lacked one table with the raw count, fix and rows left for every issue | Planner | Medium | Added above and to the summary. The raw counts are now checked |
| SQL's own duplicate check was tested for one field only | Code, test design | Medium | Every field is now tested |
| The rule in D14 was tested in Python but not in SQL | Planner, test design | Medium | Tested in both, before and after the window |
| The shuffle check passed its test even without shuffling | Test design | Medium | A test now confirms the order really changes |
| Tests would not notice if five columns, or most raw fields, stopped being compared | Test design | Medium | Each column and field is tested on its own |
| One blank `delivered_minutes` against a value was untested | Test design | Medium | Tested both ways. The code was already right |
| A failed first run was untested | Test design | Medium | Tested. The code was already right |
| "Orders that should not be there" check was untested | Test design | Medium | Tested. The check was already right |
| Ctrl+C at one exact moment could leave a file missing | Python, security | Low | Fixed and tested at all 16 possible moments |
| A refund of a test order would have stopped the run | Python, database, code | Low | Fixed. None exists in this data |
| Labels in the duplicate audit were checked only in total | Database | Low | Every row's label is now checked in SQL |
| "Close pairs removed as duplicates" could only ever be zero | Test design | Low | Replaced with a count that can fail: 191 kept + 11 with a cancelled order = 202 |
| Some statements in the documents were wrong or out of date | Code, planner | Low | Corrected |
| Raw file read twice per run; unexpected errors show a full trace | Code, Python | Low | Not changed; the reviewers accepted the reasons |
| Dependencies not fully pinned; draft answers and author email in the history | Security | Low | Deferred to deployment and publication; accepted for a local repository |

After these fixes I changed a scratch copy of the code in 80 ways, one at a time, including the ones reviewers had shown to slip through. The tests noticed all 80. They covered the duplicate fields in Python and SQL, every compared column, time boundaries, refunds, D14, the checks themselves and file replacement.

**Closing check.** The three reviewers who raised medium findings in round 2 looked again. All of those findings are settled, and they found nothing critical, high or medium. The code reviewer reported four small points: a comment about where two expected counts came from, and three code details without a test. All four are fixed. The code reviewer then undid each code fix in a scratch copy, saw a test fail each time, and confirmed all four as settled.

## Limits

- If both copies of an order contain the same error, it cannot be seen.
- Preferring `app` is a convention. Nothing in the data proves which copy came first.
- The end date is not written in the files. It follows from the README: 16 weeks from 3 August 2026 end on 22 November. The data agrees: no order falls after that day.
- SQL and Python follow the same approved rules, so agreement does not prove the rules are right.
- A future file with a new kind of problem stops the pipeline only if a rule covers that problem.
