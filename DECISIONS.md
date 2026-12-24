# Decisions

The approved [design document](docs/design/2026-12-23-night-owl-design.md) holds the methodology and architecture. This file records approvals and anything decided after it. **Where the two differ, this file wins.**

## Approved on 23 December 2026

| # | Decision |
|---|---|
| D1 | The design document is approved, subject to D2 to D8. |
| D2 | **Forecast window.** 23 November to 20 December 2026 is a past period, treated as out-of-sample. Training uses no observations from it. |
| D3 | **Public data.** Raw data, duplicate audit records and row-level customer or order data are not committed until publication permission and identifier exposure are checked. This replaces section 4.1 of the design, which planned to commit processed tables. |
| D4 | **Experiment claims.** The experiment tests free against paid night delivery. It does not test having night delivery against not having it, and no document may say it does. |
| D5 | **Network projections** are labelled as scenarios with stated assumptions, not as proven profit effects. |
| D6 | **Ask the Data** uses built-in rules. No API key, and `anthropic` is not installed. |
| D7 | **Report** is a PDF. |
| D8 | **Git** is local only. Creating a public GitHub repository and publishing are not approved yet. |

## Approved after the setup review, 23 December 2026

| # | Decision |
|---|---|
| D9 | **Commits** are made for meaningful, verified milestones, not to fill a daily checklist. The first local commit holds setup and documentation files only. |
| D10 | **Forecast evaluation.** Backtesting and model selection use held-out weeks inside the 16-week data. The 23 November to 20 December forecast uses only observations before 23 November, is labelled **unscored**, and carries no accuracy claim. |
| D11 | **Public dashboard data is aggregated only.** Replacing customer IDs does not make row-level data safe to publish. Detailed calculations stay internal, filters are served by precomputed grouped tables, and repeat rate is published only as an aggregate. |
| D12 | **Before any publication**, competition data permissions and possible identifier exposure are checked. |
| D13 | **Cleaning** starts only after its implementation plan is approved. Raw files are never changed and cleaned outputs go to a separate location. |

### Effect on the design document

- Sections 4.1 and 8.3: the live app will not load an order-level table. It reads aggregate tables instead.
- Section 8.1: the drill-down cannot end at individual orders. It stops at an aggregate level, to be settled in the dashboard plan.
- Repeat rate cannot be added up across groups, so each filter combination offered must be precomputed.

## Approved after M1, 23 December 2026

| # | Decision |
|---|---|
| D14 | **A refund leaves with its order.** If an order is outside the 16-week window, its refund is excluded too and marked `outside_window`, because refunds always follow the original order. The plan's wording said otherwise. No row is affected today. |

## Approved with the M2 plan, 23 December 2026

| # | Decision |
|---|---|
| D15 | **M2 definitions.** Part 2 of the [M2 plan](docs/plans/2026-12-23-m2-unit-economics-plan.md) is approved as written. |
| D16 | **Delivery speed.** Actual delivery minutes, and the share delivered within 10 and within 15 minutes, are shown beside the official on-time figures. |
| D17 | **Store-count scenario.** It is included, labelled as hypothetical, with all assumptions and warnings visible. |
| D18 | **Bengaluru wording:** "Close to break-even over eight weeks, but losing about ₹4 per order in the last four weeks." The text beside it says that the trend is uncertain and that the final week improved. |

## Approved with the M4 plan, 24 December 2026

| # | Decision |
|---|---|
| D19 | **M4 plan.** The corrected [M4 plan](docs/plans/2026-12-23-m4-experiment-analysis-plan.md) is approved, with the twelve additions to the design in its Part 12. |
| D20 | **Average night order value.** The interval that leads comes from a regression clustered by user. The bootstrap is shown beside it. This replaces the line in section 3.7 of the design that named the bootstrap alone. |

Settled while building M4, before the first run on the real data:

- **"The primary is significant" means its own unadjusted test at 5%.** The secondary metrics depend on that test, even if the adjusted estimate were to disagree and the primary were worded "unsettled". It did not happen.
- **Small differences from the function signatures in Part 8.** `chi_square_p` takes no expected counts, `lift_change_interval` takes four named arrays, `robust` in `joint_test` must be named, and `calculate_experiment` also takes the night orders. SQL also checks the Welch standard errors. No method changed.

Changes that M4 made to code shared with M1 to M3. No earlier output changed:

- **Error messages.** If a library error could quote a customer's row, `economics`, `answers` and `experiment` now log only its type. `clean` is unchanged and still logs the full text: a **required fix before publication**, listed in the [release checklist](docs/release_checklist.md).
- **One command at a time.** All four commands now take a lock (`nightowl/lock.py`), because two at once could lose files. It protects the commands, not direct calls to the Python functions.
- **Shared helpers.** In `pipeline.py`, `_write_answers` became `_write_texts`, and `_read_report` can name the command to run first. In `answer_checks.py`, opening the database became its own function. `metrics.py` and `targets.py` only gained entries.

What must be removed or settled before anything is made public is in the [release checklist](docs/release_checklist.md).

## Settled while making the 12 queries run alone, 24 December 2026

An audit of M1 to M4 found that nine queries needed a file that Python makes and Git ignores. The audit report is a local file and is not in this repository. No approved rule, definition or answer changed.

- **`sql/tables.sql` cleans the supplied files itself.** It follows R3 to R10 and stops if a file breaks a rule. This replaces the M3 plan's rule that `tables.sql` only names the files. The 12 queries are unchanged.
- **Night and launch dates stay in each query,** so that every query still shows its own definition.
- **One more check in `answers`.** It stops unless the orders cleaned in SQL and in Python are the same, row by row. `experiment` has no such check. Its SQL side now starts from the orders that SQL cleaned, and its totals for every user are compared with Python's.
- **The queries are shown beside the answers** in a separate file, `outputs/answers_with_queries.md`. Whole queries inside the cells of `answers.csv` would be hard to read, and that file stays as it was approved.

## Open questions

| # | Question | Needed before |
|---|---|---|
| O4 | Do the competition's terms allow publishing aggregates of this dataset? | Any publication |
| O5 | How small may a published group be before it risks exposing individuals? | The dashboard data plan |
