# M3 Plan: The 12 Official Answers

**Status:** scope set by the owner on 23 December 2026. Not committed until the owner has reviewed the results.

**Goal:** answer the 12 questions in `data/raw/questions.md`, each worked out once in Python and once in SQL.

**Method:** Python uses the approved M1 and M2 code. Each SQL query starts again from the clean orders or the raw files. Nothing is written unless every number agrees.

**Out of scope:** experiment tests and ranges (M4), dashboard (M5), memo, bonuses, publication.

## Part 1. Files

| File | Purpose |
|---|---|
| `nightowl/answers.py` | One function per question, the definitions, and the answer table |
| `nightowl/answer_checks.py` | Runs the 12 queries and compares them with Python and with the M1 and M2 outputs |
| `nightowl/metrics.py`, `model.py`, `targets.py` (added to) | Repeat rate and orders per user; reading the experiment groups; the design's reference values |
| `nightowl/pipeline.py` (added to) | The `answers` command |
| `sql/tables.sql` | Names the inputs, so that each query stays short. Holds no answer logic |
| `sql/q01.sql` to `sql/q12.sql` | One query per question |
| `tests/test_answers.py`, `test_answer_checks.py`, `test_answers_pipeline.py` | Tests |

| Output | Contents | In Git |
|---|---|---|
| `outputs/answers.csv` | The answer table: 12 rows | Yes. Needs a named exception, because `.gitignore` blocks every CSV |
| `outputs/answers.json` | Unrounded results for the dashboard and report | Yes |
| `outputs/reconciliation.md` | Every Python and SQL number side by side | Yes |

`answers.csv` has these columns: question_number, question, answer, unit, definition, query_file, alternative_interpretation (questions 6, 9 and 10 only) and note. An answer with several values is one line of text, such as "Night ₹100.00; day ₹200.00". A cell never starts with `=`, `+`, `-` or `@`, so a spreadsheet does not read it as a formula.

> **Changed on 24 December 2026:** `sql/tables.sql` now also cleans the orders, so that the queries need only the supplied files. See [DECISIONS.md](../../DECISIONS.md). The next paragraph describes the first version.

`sql/tables.sql` only names the files and gives money exact decimals. It has no filter, no time conversion and no night or launch flag, so that every query makes those decisions itself.

## Part 2. What each answer returns

Python and SQL return the same table: same columns, same rows, same order.

| Q | Columns | Python | SQL |
|---|---|---|---|
| 1 | delivered_orders | Rows in the clean table | Different delivered, non-test order IDs in the **raw** file, inside the 16 weeks after converting UTC |
| 2 | city_rank, city, gmv, refunds, net_gmv | M2 table `all_orders_by_city`, ranked by net GMV, highest first | Exact decimals from clean orders |
| 3 | night_orders, all_orders, night_share_pct | M2 period table | Clean orders |
| 4 | period, orders, gmv, average_order_value | M2 period table | Clean orders |
| 5 | period, orders, on_time_orders, on_time_pct | M2 period table | Clean orders |
| 6 | period, basis, orders, contribution_before_store_cost, night_store_cost, margin_per_order, after_22pct_refunds_per_order, after_100pct_refunds_per_order | M2 night total and period tables | Clean orders and cost files. Store cost = night stores × calendar nights × ₹2,300 |
| 7 | margin_rank, city, orders, margin, margin_per_order | M2 table `night_by_city`, ranked by margin per order, lowest first | As question 6, by city |
| 8 | night_customers, repeat_customers, repeat_rate_pct | New measure | Clean orders |
| 9 | period, gmv, refunds, refund_rate_pct, rate_by_refund_time_pct | M2 period table; last column new | Clean orders |
| 10 | raw_rows, different_order_ids, duplicate_rows, if_tests_removed_first, exact_copies_only | Rows the M1 ledger marks as duplicates | Raw rows − different order IDs |
| 11 | utc_rows | Raw rows ending in `Z` | The same, in SQL |
| 12 | free_users, free_night_orders, free_orders_per_user, control_users, control_night_orders, control_orders_per_user, lift_pct | New measure | Experiment file joined to clean orders |

**Periods.** Questions 1, 10 and 11 cover all 16 weeks. Questions 10 and 11 count raw rows. All others are since launch.

**Wording rules**

- **Q6:** the night figure is the contribution margin after the night store cost. The day figure is labelled "before store costs", because the data has no day store cost. The note gives the like-for-like figures.
- **Q7:** names the lowest city, and says that the gap to the next city could be chance if the M2 range includes zero.
- **Q12:** every assigned user counts, including those who never ordered. It compares free with paid night delivery, not night delivery with none. No significance claim before M4.

- **Q8:** the definition says that "2 or more" means night orders. Day orders do not count.

**Q9 by the refund's own time** uses the orders placed since launch, as M2 did: their refunds are grouped by the refund's own hour, and divided by the GMV of orders in that period. A refund of an earlier order is left out. A refund recorded after the 16 weeks stays in.

**Alternative interpretations** are calculated by both Python and SQL.

| Q | Alternative |
|---|---|
| 6 | After 22% and after 100% of refund value |
| 9 | Refunds counted at the refund's own time |
| 10 | Test orders removed first; only exact copies counted |

**Question wording** is read from `questions.md`, which is hash-checked, and copied as it is, including its `**` marks.

## Part 3. Checks before anything is written

| # | Check | Passes when |
|---|---|---|
| A1 | Inputs | Raw files, clean orders and ledger match the M1 summary, and the M2 output was made from the same clean orders |
| A2 | Python and SQL, for each question | Same rows in the same order. Text and counts are equal, other numbers are within 0.000001, and an empty value matches only an empty value |
| A3 | M1 and M2 outputs | Each **answer** that M1 or M2 already saved is reproduced, within 0.000001 (A2 covers the supporting columns). The ranges quoted for question 7 are calculated again and match the saved ones, within 1 paisa at the ends. For the day refund views, the figure is worked out from the saved day totals. The two groups' night orders add up to all night orders |
| A4 | Reference values | Each answer, and its rank, matches section 7.1 of the design. The alternatives match the approved plans |
| A5 | IDs | No order, customer or rider ID in any of the three outputs |
| A6 | Answer table | The table built from the SQL results is identical, cell by cell, to the one built from Python and to the CSV text as read back. It has 12 rows, each query file exists, and no cell would be read as a formula |

The run also stops if a customer appears twice in the experiment file, a group name is unknown, a group is empty, or an order's customer has no group. A stopped run leaves the old files in place, as in M1 and M2.

## Part 4. Results worked out by hand

**Example A:** the two-night example from the M2 plan, plus this experiment file. Customer 5 never ordered.

| Customer | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|
| Group | free | control | free | control | control |

| Q | By hand |
|---|---|
| 1 | 6 (order 7 is cancelled) |
| 2 | 1 Bengaluru 2,500 − 100 = 2,400; 2 Hyderabad 300 |
| 3 | 3 ÷ 5 = 60% |
| 4 | Night 1,200 ÷ 3 = 400; day 1,600 ÷ 2 = 800 |
| 5 | Night 2 ÷ 3 = 66.67%; day 1 ÷ 2 = 50% |
| 6 | Night (108 − 9,200) ÷ 3 = -3,030.67; after 22% (-9,114) ÷ 3 = -3,038; after 100% (-9,192) ÷ 3 = -3,064. Day 267.50 ÷ 2 = 133.75, and the same in both refund views |
| 7 | 1 Hyderabad (26 − 4,600) ÷ 1 = -4,574; 2 Bengaluru (82 − 4,600) ÷ 2 = -2,259 |
| 8 | Customer 1 has two night orders, customer 2 has one (their second is cancelled): 1 ÷ 2 = 50% |
| 9 | Night 100 ÷ 1,200 = 8.33%; day 0%. By the refund's own time (09:59): night 0%, day 100 ÷ 1,600 = 6.25% |
| 10 | 9 rows − 8 IDs = 1. Tests first: 1. Exact copies: 0, because the two copies differ in city spelling and time format |
| 11 | 2 |
| 12 | Free 2 orders ÷ 2 users = 1. Control 1 ÷ 3 = 0.3333. Lift 200% |

**Example B:** the 26 raw rows from the M1 tests. These cover the window edges, tests and copies.

| Q | By hand |
|---|---|
| 1 | 13 |
| 10 | 26 − 19 = 7. Tests first: 6. Exact copies: 3 (orders 1 and 15, and the test order) |
| 11 | 6 |

**Example C:** built so that common mistakes give a different number. Costs differ from the real ones: 25% margin, ₹5 packaging, ₹100 per store-night, and a rider cost of ₹10 plus the hour. Three night stores, three nights (28 to 30 September). No store has an order on the 29th.

| Order | Customer | City | Time | GMV | Discount | Fee | Promised / actual | Refund, recorded at | Direct |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1 | Mumbai | 28 Sep 00:30 | 100 | 0 | 0 | 15 / 15 | | 10 |
| 2 | 1 | Mumbai | 28 Sep 01:00 | 200 | 40 | 10 | 15 / 16 | | 34 |
| 3 | 2 | Mumbai | 30 Sep 02:00 | 600 | 0 | 10 | 15 / 9 | 400, 30 Sep 04:00 | 143 |
| 4 | 3 | Gurugram | 30 Sep 03:59:59 | 400 | 0 | 0 | 15 / 12 | 40, 30 Sep 09:59:59 | 82 |
| 5 | 4 | Bengaluru | 28 Sep 03:00 | 160 | 0 | 10 | 15 / 17 | | 32 |
| 6 | 5 | Bengaluru | 28 Sep 00:00 | 40 | 0 | 0 | 15 / 20 | | -5 |
| 7 | 5 | Bengaluru | 28 Sep 04:00 | 900 | 100 | 15 | 10 / 12 | 700, 28 Sep 10:00 | 196 |
| 8 | 3 | Gurugram | 30 Sep 12:00 | 300 | 0 | 15 | 10 / 10 | | 63 |
| 9 | 2 | Mumbai | 22 Nov 20:00 | 200 | 20 | 15 | 10 / 8 | 50, 23 Nov 02:00 | 25 |
| 10 | 1 | Bengaluru | 27 Sep 23:59:59 | 500 | 0 | 15 | 10 / 9 | 80, 28 Sep 03:30 | before launch |

Free delivery: customers 1, 4 and 6. Control: 2, 3, 5 and 7. Customers 6 and 7 never ordered.

| Q | By hand |
|---|---|
| 1 | 10 |
| 2 | 1 Gurugram 700 − 40 = 660; 2 Mumbai 1,100 − 450 = 650; 3 Bengaluru 1,100 − 700 = 400 |
| 3 | 6 ÷ 9 = 66.67% |
| 4 | Night 1,500 ÷ 6 = 250; day 1,400 ÷ 3 = 466.67 |
| 5 | Night 3 ÷ 6 = 50%; day 2 ÷ 3 = 66.67% |
| 6 | Night (296 − 900) ÷ 6 = -100.67; after 25% of refunds (-604 − 110) ÷ 6 = -119; after 100% (-604 − 440) ÷ 6 = -174. Day 284 ÷ 3 = 94.67; (284 − 187.50) ÷ 3 = 32.17; (284 − 750) ÷ 3 = -155.33 |
| 7 | 1 Gurugram 82 − 300 = -218; 2 Bengaluru (27 − 300) ÷ 2 = -136.50; 3 Mumbai (187 − 300) ÷ 3 = -37.67. By total margin, Bengaluru would be lowest |
| 8 | 1 of 5 = 20% |
| 9 | Night 440 ÷ 1,500 = 29.33%; day 750 ÷ 1,400 = 53.57%. By the refund's own time: night 50 ÷ 1,500 = 3.33%; day 1,140 ÷ 1,400 = 81.43% |
| 10, 11 | 0 duplicates; 0 in UTC |
| 12 | Free 3 ÷ 3 = 1; control 3 ÷ 4 = 0.75; lift 33.33% |

## Part 5. Tests

Tests are written first. Every test of a result runs on Python and on SQL separately.

- Every number in Part 4, and the exact list of columns in Part 2.
- **Time edges:** 03:59:59 is night and 04:00:00 is day; the last second before launch is out and the first second is in; both ends of the 16 weeks, in IST and in UTC.
- **Q2, Q7:** order of rows, and two cities with equal values.
- **Q5:** delivered exactly at the promised minute counts as on time.
- **Q6, Q7:** a store-night with no orders still costs ₹2,300.
- **Q8:** two orders on one night count as repeat; day orders and orders before launch do not.
- **Q9:** a night order refunded by day stays a night refund.
- **Q12:** a user without orders is counted; no control orders gives an empty lift, not zero or infinity.
- **Q7 wording:** a range that includes zero, one wholly below and one wholly above. If M2 has no range for the two lowest cities, the note says the gap was not tested.
- **Stop rules:** a repeated customer, an unknown group, a group with no users, and an order from a customer without a group.
- **Answer table:** all 12 rows against the exact expected text on the real data, the question text against `questions.md`, and the query file against the query that ran.
- **Checks:** for each question, change every column of a correct result in turn and expect that check to fail. Also a missing row, swapped rows, an extra column, and an empty value beside a number.
- **Files:** a failed check, an old M2 output, a changed input or an ID in the output leaves the old files untouched. Two runs give identical files.
- **Command:** `answers` really applies the reference values, and Git does not ignore `answers.csv`.
- **Real data:** all 12 agree, and match the design's values.
- **Deliberate errors** in a scratch copy of the Python and the SQL.

## Part 6. Acceptance and reviews

- [x] Full test suite, coverage of at least 80%, Ruff, and all three commands twice with identical outputs and unchanged raw files.
- [x] M3 report, AI log, development log, and the new files on the release checklist.
- [ ] Stop for the owner's review. Commit only after approval.

**Test design review of this plan:** `ecc:tdd-guide` recalculated examples A and B and found no wrong number. It raised 2 high, 8 medium and 3 low points. The high ones: nothing checked the finished answer table, and nothing tested the wording for question 7. All are included above, and Example C exists because of its list of mistakes that A and B would have missed.

`ecc:database-reviewer`, `ecc:python-reviewer`, `ecc:code-reviewer` and `ecc:security-reviewer` then reviewed the result, read-only. Findings and outcomes are in the [M3 report](../reports/2026-12-23-m3-twelve-answers.md).
