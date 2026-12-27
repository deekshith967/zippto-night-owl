# AI Judgment: Where AI Helped, How It Was Checked, and Where It Was Wrong

**Date:** 27 December 2026. Every example comes from the project's own [AI log](../ai_log.md), reports and Git history. Numbers in brackets are entries in that log.

**In short:** an AI, Claude Opus 5.6 in Claude Code, did most of the building. Nothing was accepted only because an AI wrote it. The mistake that mattered most was a true sentence about all cities together that hid a different answer for Bengaluru.

## 1. Where AI helped

| Work | What the AI did here | Result |
|---|---|---|
| Data exploration and cleaning | Found the planted problems in the raw orders: 1,02,224 rows stamped in UTC, 3,702 duplicate rows, nine other spellings of the cities, test orders and refund rows | 3,40,249 raw rows became 3,16,981 delivered orders, each row accounted for ([M1](2026-12-23-m1-data-quality.md)) |
| SQL and Python | Wrote the pipeline, and a second calculation in SQL. Wrote one query for each of the 12 official questions | Each query runs alone from the supplied files ([SQL](../../sql/README.md)) |
| Debugging | Reproduced what the owner had asked about: two commands running at once could delete each other's results (39) | Only one command can run at a time |
| Experiment analysis | Wrote the plan, compared the groups before launch, and calculated effects with 95% ranges | Free delivery: 14.9% more night orders, ₹12.48 less contribution per user ([M4](2026-12-24-m4-experiment-readout.md)) |
| Dashboard | Built the nine pages, and the rules that hide small groups | [The dashboard's data](2026-12-25-dashboard-data.md) |
| Documentation | Wrote the reports, the [CFO memo](2026-12-27-cfo-memo.md) and this page | The recommendation is an AI draft for people to decide on |

## 2. How the AI's work was checked

| Check | What it found or proved | What it cannot show |
|---|---|---|
| **Python against SQL** | M4: 1,134,000 values in the user table and 260 in the group tables, none different. City results: 1,073 numbers, none different | Both follow the same approved rules. A wrong rule would show in neither |
| **Separate recalculation** | A script that shares no code with the project worked out 233 experiment figures from the raw files, none different | It was also written by the AI. It was not kept, because it handles user-level rows, so nobody can run it again |
| **Automated tests** | The full suite has 3,527 tests, and all pass. Errors were also planted on purpose to test the tests | Tests miss things: a reviewer once got 30 of 103 planted errors past them (90) |
| **Fingerprints of approved results** | The dashboard refuses to show results if any of ten result files differs from the approved version | It cannot find an error that was there at approval |
| **Independent reviewers** | Other AI agents that did not write the code read it, planted errors and recalculated results | They are not human, and share many blind spots with the AI that wrote the code |
| **Privacy checks** | A reviewer found that a page showed how many customers were behind the repeat rate (64). It was removed | Hidden numbers can still be narrowed down from shares and ranges. This is a stated limit |
| **Owner's review** | The owner approved the definitions and the phases, and challenged the reasoning: for example, counting all refund value as Zippto's loss (1) | The log records no result that the owner recalculated by hand |

A reviewer's claim counted only after a failing test, a query on the data or a direct look at the code confirmed it.

## 3. One place where AI was wrong

**What it got wrong.** The AI's experiment report said that, in the projection, the night service "loses money under either fee". That is true for the four cities together: -₹3,68,266 at ₹25 and -₹8,92,316 if free. But the report did not show the cities one by one. At ₹25, Bengaluru is projected to cover its night stores, with ₹75,430 left before refunds. A CFO who read only that sentence could have closed the one city worth keeping (50).

**How it was found.** In an audit of M1 to M4, made before the dashboard was built, the AI worked out each city separately and saw that its own sentence hid Bengaluru.

**The correction was wrong at first too.** The audit gave Bengaluru's gain without saying that it depends on refunds. Adding the approved refund views showed it, and an AI reviewer of the statistics rated leaving it out as a high finding. If Zippto loses all refund value, the gain becomes a loss of ₹55,433 (51).

**How it was corrected.**

- A separate calculation and [report by city](2026-12-24-fee-decision.md) were added, checked in both Python and SQL (commit `f5f4766`).
- The gain is always shown with its refund conditions, also in the CFO memo.
- The approved experiment report was not rewritten. It still has the sentence, which is correct for the network.

**What we learned.** A figure can pass every check and still mislead. The tests asked "is this number right?" and not "does this total hide a different answer?". So a result for the whole network is now read city by city before it becomes advice, and a gain is never given without what could reverse it.

The log holds 114 entries. According to it, no mistake changed a figure in the 12 official answers.

## Human responsibility and limits

- **People decide.** The owner approved the definitions and the phases. The CFO decides what to do with the recommendation.
- **Approval is not recalculation.** We do not claim that a person checked every number or every line.
- **What no check covers:** whether the approved rules are right, whether the supplied data is true, and whether our 12 answers match the organisers' solution, which we have not seen.
