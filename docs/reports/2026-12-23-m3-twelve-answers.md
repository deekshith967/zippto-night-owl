# M3 Report: The 12 Official Answers

**Date:** 23 December 2026. **Dataset:** v1.1, raw files unchanged.

**Result:** all 12 questions are answered. Python and SQL agree on every one of 102 compared values, and every answer matches the reference values in the approved design.

To reproduce, run in this order: `python -m nightowl.pipeline clean`, then `economics`, then `answers`.

> **Changed on 24 December 2026.** At first nine of the queries (2 to 9 and 12) started from the orders that our Python code had cleaned, so they could not run from the repository alone. `sql/tables.sql` now cleans the supplied files itself, and all 12 run without any file made by Python. No answer changed. The steps are in [sql/README.md](../../sql/README.md). Where this report describes the old arrangement, a note says so.

## The answers

Questions 1, 10 and 11 cover all 16 weeks. The others cover orders since 28 September 2026, 00:00 IST. "Night" means midnight to 03:59:59 IST.

| # | Question, in short | Answer |
|---|---|---|
| 1 | Delivered orders after cleaning | **316,981** |
| 2 | Net GMV by city, ranked | **1. Bengaluru ₹3,21,23,771.74; 2. Mumbai ₹2,91,64,027.49; 3. Gurugram ₹1,70,17,372.66; 4. Hyderabad ₹1,68,15,852.52** |
| 3 | Night share of orders | **16.89%** |
| 4 | Average order value | **Night ₹475.08; day ₹575.30** |
| 5 | On-time rate | **Night 80.31%; day 66.58%** |
| 6 | Contribution margin per order | **Night -₹21.52 (after night store cost); day ₹97.17 (before store costs)** |
| 7 | City with the lowest margin per night order | **Hyderabad, -₹52.14** |
| 8 | Night repeat rate | **85.72%** |
| 9 | Refund rate | **Night 2.72%; day 1.81%** |
| 10 | Duplicate rows removed | **3,702** |
| 11 | Raw rows in UTC | **102,224** |
| 12 | Night orders per assigned user | **Free delivery 0.7467; control 0.6501; lift +14.85%** |

The full table, with the official wording, units and definitions, is in [answers.csv](../../outputs/answers.csv).

## How to read four of them

- **Question 6.** The data has no day store cost, so the two figures are not like for like. Before store costs, an order contributes ₹48.71 at night and ₹97.17 by day.
- **Question 7.** Hyderabad has the lowest figure, but is not proven to be worse than Gurugram. The gap is ₹1.49 per order, and its 95% range, -₹6.14 to ₹3.16, includes zero. The ends of this range are approximate, as the [M2 report](2026-12-23-m2-unit-economics.md) explains.
- **Question 5.** Night orders are promised in 15 minutes and day orders in 10, so the two rates measure different promises.
- **Question 12.** Both groups could order at night. The control group paid the ₹25 night delivery fee. This compares free with paid night delivery, not night delivery with none. Whether the lift could be chance is tested in M4.

## Other ways to read the questions

| # | Other reading | Result |
|---|---|---|
| 6 | Also deduct the 22% goods margin on refunded value | Night -₹24.36; day ₹94.88 |
| 6 | Also deduct the full refunded value | Night -₹34.44; day ₹86.76 |
| 9 | Count a refund when it was recorded, not when its order was placed | Night 3.63%; day 1.66% |
| 10 | Remove test orders first | 3,685 |
| 10 | Count only exact copies of a row | 1,133 |

## Python against SQL

Each question has one Python function in `nightowl/answers.py` and one query in `sql/`. Counts and names must be equal, and other numbers may differ by 0.000001 at most. In fact, no pair differs at any of the 10 decimals shown.

| # | Query | Values compared | Agree |
|---|---|---|---|
| 1 | [q01.sql](../../sql/q01.sql) | 1 | Yes |
| 2 | [q02.sql](../../sql/q02.sql) | 20 | Yes |
| 3 | [q03.sql](../../sql/q03.sql) | 3 | Yes |
| 4 | [q04.sql](../../sql/q04.sql) | 8 | Yes |
| 5 | [q05.sql](../../sql/q05.sql) | 8 | Yes |
| 6 | [q06.sql](../../sql/q06.sql) | 16 | Yes |
| 7 | [q07.sql](../../sql/q07.sql) | 20 | Yes |
| 8 | [q08.sql](../../sql/q08.sql) | 3 | Yes |
| 9 | [q09.sql](../../sql/q09.sql) | 10 | Yes |
| 10 | [q10.sql](../../sql/q10.sql) | 5 | Yes |
| 11 | [q11.sql](../../sql/q11.sql) | 1 | Yes |
| 12 | [q12.sql](../../sql/q12.sql) | 7 | Yes |

Every pair of values is in the [reconciliation](../../outputs/reconciliation.md).

## Evidence

| Check | Result |
|---|---|
| Checks on the real data | 90 of 90: 1 on the input files, 12 Python against SQL, 29 against what M1 and M2 saved, 40 reference values, 3 searches for IDs, 5 on the finished table |
| Automated tests | 829 pass, with 99% of the code covered. M3 added 290 |
| Results worked out by hand | Three small examples, each tested in Python and in SQL |
| Deliberate errors in a scratch copy | 97 of 99 noticed. The other two cannot change a result, because the pipeline stops on any input where they would matter |
| All three commands, run twice | Identical files |
| Raw files, cleaned orders and M2 outputs | Unchanged |

**A correction to my own testing.** My first run of the deliberate errors showed 87 of 90 noticed. That was too good: one test always fails in a scratch copy, so errors in the `answers` command looked noticed when they were not. Unchanged copies are now tested first, as a control.

## Independent reviews

Claude Opus 5.6 wrote and corrected everything. The reviewers are separate AI agents that only read and reported. I confirmed each finding before accepting it.

| Reviewer | When | Critical | High | Medium | Low |
|---|---|---|---|---|---|
| Test design | On the plan, before any code | 0 | 2 | 8 | 3 |
| Database | On the finished queries | 0 | 0 | 0 | 5 |
| Python | On the finished code | 0 | 0 | 1 | 6 |
| Code | On the finished work | 0 | 0 | 1 | 6 |
| Security | On the finished work | 0 | 0 | 2 | 2 |

**No reviewer found a wrong answer.** The code reviewer recalculated all 12 from the raw files without the project's code. The database reviewer did the same for questions 1, 6, 7, 8, 9 and 12.

| Finding | Raised by | Severity | Outcome |
|---|---|---|---|
| The plan had no check on the finished answer file | Test design | High | Added (A6) |
| The plan had no test for the wording of question 7 | Test design | High | Added |
| The two worked examples would let several wrong methods pass, and other test gaps | Test design | Medium, low | A third example and more tests added before the code |
| The range in the question 7 note was copied from a saved file that nothing checked | Python, security | Medium | Calculated again on every run, and must match the saved one |
| "(before store costs)" in answer 6 could be read as covering the night figure too | Code | Medium | Each figure has its own label |
| The release checklist did not list the M3 files | Security | Medium | Added |
| A damaged M2 file stopped the run with an unclear error | Python, security | Low | The likely kinds now give a clear message. Rarer ones still stop the run with a technical error, and nothing is written |
| The other readings of question 6 did not say that the day figures leave out store costs | Code | Low | Label added |
| Definitions 6, 8 and 12 left something unsaid | Code | Low | Completed |
| Rounding errors could separate two equal cities | Python | Low | Ranks use six decimals |
| The finished JSON was searched for IDs before its list of checks was added | Security | Low | Searched again when complete, with a test |
| The rule that no cell may look like a formula was stated but not checked | Python | Low | Now a check |
| Query 6 took night or day from the rider cost file | Database | Low | Uses the order's own time |
| The steps for running a query by hand left out the cleaning command | Database | Low | Added |
| Gaps in tests: a refund at exactly 04:00, a city without night orders, M2 output from other nights | Python, code | Low | Tests added |
| The reconciliation did not say that nine queries start from the cleaned orders | Code, database | Low | It says so now |
| If two cities tied for lowest, answer 7 would name only one | Python | Low | Left. There is no tie, and a check on each rank stops the run if that changes |
| With no night orders at all, query 6 would have no night row | Database | Low | Left. The real data has 29,343 |
| The M2 report and checklist changed in the same work | Code | Low | Kept. The owner asked for that follow-up |

**Closing check.** The Python, code and security reviewers looked again. Every high and medium finding is settled. They raised a few new low points, all about wording, labels or a missing test, and these are fixed too. The database reviewer had no finding above low, so it was not asked again.

## Limits

- **Shared cleaning (settled on 24 December 2026).** Nine queries (2 to 9 and 12) started from the cleaned orders, as Python does, so agreement there did not test the cleaning. SQL now cleans the orders itself, and a check compares them with Python's, row by row.
- **Shared definitions.** Python and SQL follow the same approved definitions, so agreement does not prove that the answer key uses them too. The table above gives the other readings.
- **No significance test yet** for the lift in question 12.
- The limits in the M2 report also apply to questions 6 and 7.
