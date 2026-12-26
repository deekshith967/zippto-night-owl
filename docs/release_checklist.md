# Release Checklist

Nothing has been published, and the repository has no remote. Every item here must be settled before it becomes public.

Last checked: 26 December 2026, over the full local history (`ec4f722`, `e2889b2`, `516f7df`, `d295a71`, `467a7c7`, `18e7a23`, `2a3130e`, `f5f4766`, `6969150`, `0bc9298`) and the pages that followed it.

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
| `nightowl/targets.py` | Expected results. M3 adds every answer, and M4 the experiment's results | All 12 | The M2, M3 and M4 commits |
| `nightowl/review.py` | The approved Bengaluru sentence | 6 | The M2 commit |
| `tests/test_real_data.py` | M2 tests: supporting figures, such as median order values. M3 adds the text of every answer. M4 adds checks of the experiment, without figures | All 12 | The M2, M3 and M4 commits |
| `tests/test_review.py` | Number-formatting tests that use real totals | 5 and 6 | The M2 commit |
| `DEVELOPMENT_LOG.md` | M2 entry | 6 and 7 | The M2 commit |
| `DEVELOPMENT_LOG.md` | M4 entry | 12 | The M4 commit |
| `docs/ai_log.md` | Items 35, 72 and 73: experiment figures | 12 | The M4 commit, and the commit after the dashboard |
| `docs/ai_log.md` | Bengaluru margins, refund rates and the question 6 answer in the list of mistakes | 6 and 9 | `516f7df` |
| `outputs/answers.csv`, `outputs/answers.json`, `outputs/reconciliation.md` | The final answers | All 12 | The M3 commit |
| `outputs/answers_with_queries.md` | The final answers, each with its query | All 12 | The Stage 1 commit |
| `sql/README.md` and `sql/run.py` | How to run the queries. The README gives the raw row count | 10 | The Stage 1 commit |
| `tests/test_sql_standalone.py` | Made-up data. No results | None | The Stage 1 commit |
| The audit report of M1 to M4 | Results, and new figures that have not been checked twice yet | All 12 | Never. It is a local file that Git does **not** ignore, so `git add .` would include it. Add files by name, and check the report before adding it |
| `sql/q01.sql` to `sql/q12.sql`, `sql/tables.sql` and `nightowl/answers.py` | The method for each answer, without results | All 12 | The M3 commit |
| `docs/reports/2026-12-23-m3-twelve-answers.md` | All answers | All 12 | The M3 commit |
| `docs/plans/2026-12-23-m3-twelve-answers-plan.md` | Period and cost rules only. Its worked examples use made-up data | None | The M3 commit |
| `outputs/experiment.json` | All tables | 12. Night totals by group also bear on 6 and 8 | The M4 commit |
| `docs/reports/2026-12-24-m4-experiment-readout.md` | All results | 12 | The M4 commit |
| `docs/plans/2026-12-23-m4-experiment-analysis-plan.md` | Parts 1, 3, 4 and 6: group sizes, question 12, weekly orders | 12 | The M4 commit |
| `nightowl/inference.py`, `nightowl/experiment.py`, `nightowl/experiment_checks.py` and `sql/checks/experiment.sql` | The method, without results | 12 | The M4 commit |
| `tests/test_inference.py`, `tests/test_simulations.py` and the four `tests/test_experiment*.py` files | Method and made-up data. A few use real group sizes or results as expected values | 12 | The M4 commit |
| `outputs/fee_decision.json` | All tables | 12. Today's result by city also bears on 6 | The city results commit |
| `docs/reports/2026-12-24-fee-decision.md` | All results | 6 and 12 | The city results commit |
| `nightowl/targets.py`, `tests/test_real_data.py` and `tests/test_fee_decision_pipeline.py` | City results, conversion and contribution over time | 6 and 12 | The city results commit |
| `nightowl/fee_decision.py`, `nightowl/fee_decision_checks.py`, `sql/checks/fee_decision.sql` and `tests/test_fee_decision.py` | The method, without results. The tests use made-up data | 12 | The city results commit |
| `DEVELOPMENT_LOG.md` and `docs/ai_log.md` | City results in words | 6 and 12 | The city results commit |
| `outputs/dashboard.json` | All tables | 1, 3 to 8, 10 and 11. The groups also bear on 12 | The dashboard commit |
| `docs/reports/2026-12-25-dashboard-data.md`, `nightowl/targets.py` and `tests/test_dashboard_real.py` | Numbers of rows and hidden rates. The targets repeat three repeat rates. The report also gives the fade and the balance test | 8 and 12 | The dashboard commit, and the one after it |
| `nightowl/dashboard.py`, `dashboard_data.py`, `dashboard_checks.py`, `disclosure.py`, `sql/checks/dashboard.sql`, `tests/test_dashboard.py` and `tests/test_dashboard_data.py` | The method, without results. The tests use made-up data | None | The dashboard commit |
| `app_pages/`, `streamlit_app.py`, `.streamlit/config.toml`, `nightowl/dashboard_views.py` and `nightowl/dashboard_charts.py` | The pages. One heading names the two cities that lose the most. The other results come from `outputs/` | 7 | The dashboard commit |
| `tests/expected/`, `tests/test_app_pages.py` and `tests/test_dashboard_views.py` | The full text of all nine pages and the numbers behind every answer | All 12 | The dashboard commit |
| `outputs/manifest.json` | File names and SHA-256 values. No results | None | The commit after the dashboard |
| `nightowl/dashboard_experiment.py`, `nightowl/saved_checks.py`, `tests/test_dashboard_experiment.py` and `tests/test_saved_checks.py` | The experiment texts of the pages, and the checks between the result files. They hold a few results in words | 8 and 12 | The commit after the dashboard |
| `nightowl/manifest.py`, `nightowl/publish.py`, `tests/test_manifest.py` and `tests/test_publish.py` | How results are recorded and replaced. No results | None | The commit after the dashboard |
| `nightowl/dashboard_decision.py`, `dashboard_margins.py`, `dashboard_quality.py`, `saved_ranges.py`, `saved_details.py`, `saved_words.py`, the six new files in `app_pages/`, and their tests | The recommendation in words, its limits (24%, 58%, 93%, 6%, 21.3% and 20.3%), the fixed M1 figures and the AI judgment page. The other results come from `outputs/` | 1, 6, 7, 10, 11 and 12 | The commit after `0bc9298` |
| `tests/page_figures.sql` and `tests/test_page_figures_real.py` | A second count of the page figures from the supplied files. No results | None | The commit after `0bc9298` |
| `nightowl/approved.py`, `tests/test_approved.py` and `assets/tab_icon.png` | SHA-256 values of the result files, their tests, and the icon of the browser tab, which was drawn for this project. No results | None | The commit after `0bc9298` |
| `nightowl/lock.py` and `tests/test_pipeline_lock.py` | One command at a time. No results | None | The M4 commit |
| `validation/` (four files) | Simulations on made-up data, for the choice of the order value interval. Case C uses the real group sizes | None | The M4 commit |

`outputs/m2_review.html` also shows draft answers. Git ignores it, so keep it out of any public repository.

**Action:** remove the reference values from the design document, or replace them with a link to the final answer table. Decide whether the other files are published as they are. Results that later stages add need the same decision.

## 3. Why deleting text is not enough

Git keeps every earlier version, so an edit leaves the email and the answers readable in old commits. The simplest safe route is to publish a **new repository with one fresh commit** made from reviewed files, and keep this one private. Rewriting this history would also work, but is easier to get wrong.

## 4. Data

| Check | Status |
|---|---|
| No raw, processed or audit file has ever been committed | Confirmed for all commits |
| No real order or customer ID appears in a committed file | Documents, code and outputs checked, M4 included: none. The IDs in `tests/` are low numbers in the same form, so many equal a real ID by coincidence. The data beside them is made up. Before publishing, say so in `tests/` or change their form |
| The competition's terms allow publishing results from this dataset (O4) | **Open. Only the organisers can answer it, and grouped results are not assumed to be allowed.** The dataset's own README states no terms. `answers.csv` and `answers.json` also copy the official question wording |
| Smallest group size that is safe to publish (O5) | **Open.** Rules are proposed and tested in the [report on the dashboard's data](reports/2026-12-25-dashboard-data.md). They are in use on this computer. Publishing them needs the owner's approval |
| Published dashboard data is aggregated only (D11) | Confirmed for `outputs/dashboard.json`: totals and rounded rates, no IDs except those of stores. The nine pages were checked too. They never give the number of customers behind a repeat rate |
| Number of night customers and of repeat customers (question 8) | **Open.** The pages leave them out. From the shares, differences and ranges on the Overview and Experiment pages, a reader can still work out the number of night customers of each group to within about 5 either way, and with question 8 and the Explore page the number of repeat customers to within about 8. These are groups of thousands, and nobody can be singled out. Also, `answers.json` and `reconciliation.md` hold both. The first is also in `targets.py`, and split by group in `experiment.json`. It is also in `eda.json`, the design document, the M4 plan and the M2 and M4 reports. Decide before publishing |

## 5. Known limit on the M2 ranges

- [ ] Decide what to do about the ₹0.25 limit before any range is published. The ends of Hyderabad's first- and last-four-week ranges depend on the random seed: 14 of 60 other seeds missed the limit. **Do not describe the ranges as stable across seeds.** The cause and a possible cure (more draws) are in the [M2 report](reports/2026-12-23-m2-unit-economics.md). The limit has not been changed.

## 6. Software

- [x] Stop `clean` from logging database error text. Done on 25 December 2026, in the work after the dashboard commit. All six commands show an error message only if this project wrote it and it holds no ID. Tests give each command eight kinds of error that quote a row, and `clean` a damaged order file.
- [ ] Pin indirect dependencies.
- [ ] Before the dashboard is hosted: `address` and `allowedHosts` in `.streamlit/config.toml` allow this computer only. Change them for the host, and keep the limit on uploads, the hidden error details and no usage statistics.
- [ ] Check all dependencies for known vulnerabilities.

## 7. Final check before going public

- [ ] Search the new repository's files **and** commit details for the email address, local paths, secrets and IDs.
- [ ] Have the security reviewer check the new repository.
- [ ] Get the owner's explicit approval to publish.
