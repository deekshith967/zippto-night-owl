# Release Checklist

Nothing has been published, and the repository has no remote. Every item here must be settled before it becomes public.

Last checked: 23 December 2026, over the full local history (`ec4f722`, `e2889b2`, `516f7df`, `d295a71`) and the uncommitted M3 files.

## 1. Personal details

| What | Where | Action |
|---|---|---|
| Personal email address | Author and committer details of **every** commit. It is not in any file | Publish from a new repository whose commits use a GitHub no-reply address |
| Full name | The same commit details. It is not in any file | Your choice: keep it as the author, or use a GitHub username |

No API keys, passwords or local folder paths were found in any committed file.

## 2. Draft answers

These files show results for the 12 official questions. They are preliminary, and competitors could read them if the repository were public before submissions close on 27 December 2026, 23:59 IST.

| File | Where in the file | Questions | In history since |
|---|---|---|---|
| `docs/design/2026-12-23-night-owl-design.md` | Section 7.1, "Reference value" column | All 12 | `ec4f722` |
| Same file | Sections 3.1, 3.4, 4.2 and 5.2 | 1, 6, 10, 11 | `ec4f722` |
| `docs/plans/2026-12-23-data-cleaning-plan.md` | Row counts and issue counts | 1, 10, 11 | `e2889b2` |
| `docs/reports/2026-12-23-m1-data-quality.md` | Issue table and totals | 1, 10, 11 | `e2889b2` |
| `nightowl/config.py` and `tests/` | Expected counts | 1, 10, 11 | `e2889b2` |
| `DEVELOPMENT_LOG.md` | M1 entry | 1 | `e2889b2` |
| `docs/plans/2026-12-23-m2-unit-economics-plan.md` | Parts 1 to 6 | 1 to 7 and 9 | `516f7df` |
| `docs/reports/2026-12-23-m2-unit-economics.md` | All results. The number of night customers is part of question 8 | 3 to 9 | The M2 commit |
| `outputs/unit_economics.json` | All tables | 2 to 7 and 9 | The M2 commit |
| `outputs/eda.json` | All tables. The number of night customers is part of question 8 | 3, 4, 5, 8 and 9 | The M2 commit |
| `nightowl/targets.py` | Expected results. M3 adds every answer | All 12 | The M2 commit; M3 not committed yet |
| `nightowl/review.py` | The approved Bengaluru sentence | 6 | The M2 commit |
| `tests/test_real_data.py` | M2 tests: supporting figures, such as median order values. M3 adds the text of every answer | All 12 | The M2 commit; M3 not committed yet |
| `tests/test_review.py` | Number-formatting tests that use real totals | 5 and 6 | The M2 commit |
| `DEVELOPMENT_LOG.md` | M2 entry | 6 and 7 | The M2 commit |
| `docs/ai_log.md` | Bengaluru margins, refund rates and the question 6 answer in the list of mistakes | 6 and 9 | `516f7df` |
| `outputs/answers.csv`, `outputs/answers.json`, `outputs/reconciliation.md` | The final answers | All 12 | M3, not committed yet |
| `sql/q01.sql` to `sql/q12.sql`, `sql/tables.sql` and `nightowl/answers.py` | The method for each answer, without results | All 12 | M3, not committed yet |
| `docs/reports/2026-12-23-m3-twelve-answers.md` | All answers | All 12 | M3, not committed yet |
| `docs/plans/2026-12-23-m3-twelve-answers-plan.md` | Period and cost rules only. Its worked examples use made-up data | None | M3, not committed yet |

`outputs/m2_review.html` also shows draft answers. Git ignores it, so keep it out of any public repository.

**Action:** remove the reference values from the design document, or replace them with a link to the final answer table. Decide whether the other files are published as they are. Results that later stages add need the same decision.

## 3. Why deleting text is not enough

Git keeps every earlier version, so an edit leaves the email and the answers readable in old commits. The simplest safe route is to publish a **new repository with one fresh commit** made from reviewed files, and keep this one private. Rewriting this history would also work, but is easier to get wrong.

## 4. Data

| Check | Status |
|---|---|
| No raw, processed or audit file has ever been committed | Confirmed for all commits |
| No real order or customer ID appears in a committed file | Documents checked. The IDs in `tests/` are made up |
| The competition's terms allow publishing results from this dataset (O4) | **Open.** The dataset's own README states no terms. `answers.csv` and `answers.json` also copy the official question wording |
| Smallest group size that is safe to publish (O5) | **Open** |
| Published dashboard data is aggregated only (D11) | To check when it exists |

## 5. Known limit on the M2 ranges

- [ ] Decide what to do about the ₹0.25 limit before any range is published. The ends of Hyderabad's first- and last-four-week ranges depend on the random seed: 14 of 60 other seeds missed the limit. **Do not describe the ranges as stable across seeds.** The cause and a possible cure (more draws) are in the [M2 report](reports/2026-12-23-m2-unit-economics.md). The limit has not been changed.

## 6. Software

- [ ] Pin indirect dependencies.
- [ ] Check all dependencies for known vulnerabilities.

## 7. Final check before going public

- [ ] Search the new repository's files **and** commit details for the email address, local paths, secrets and IDs.
- [ ] Have the security reviewer check the new repository.
- [ ] Get the owner's explicit approval to publish.
