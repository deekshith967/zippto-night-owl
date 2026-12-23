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

## Made during M1, awaiting confirmation

| # | Decision |
|---|---|
| D14 | **A refund leaves with its order.** If an order is outside the 16-week window, its refund is marked `outside_window` too, because refunds always follow the original order. The plan's wording said otherwise. No row is affected today. |

## Open questions

| # | Question | Needed before |
|---|---|---|
| O4 | Do the competition's terms allow publishing aggregates of this dataset? | Any publication |
| O5 | How small may a published group be before it risks exposing individuals? | The dashboard data plan |
