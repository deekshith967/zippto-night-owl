# Release Checklist

The public copy and the dashboard went online on 27 December 2026, with the approval of the owner. Sections 1 to 5 describe the state before that. The dataset names no publication terms (O4), and nobody has confirmed that publishing is allowed: the owner decided to publish, because the competition asks for a public repository, report and dashboard. That covers the number of night customers in question 8.

**Known limit of the live dashboard:** the two headers of `hosted_app.py`, which stop other websites from showing it in a frame, did not arrive at the hosted address. The log of the installation has not been checked yet.

Last checked: 26 December 2026, over the full local history (`ec4f722`, `e2889b2`, `516f7df`, `d295a71`, `467a7c7`, `18e7a23`, `2a3130e`, `f5f4766`, `6969150`, `0bc9298`, `de024b9`): every version of every file, and the commit messages. Sections 3, 4 and 6 were brought up to date on 27 December 2026, and the two withheld figures were searched for in every version of every file.

## 1. Personal details

| What | Where | Action |
|---|---|---|
| Personal email address | Author and committer details of **every** commit. It is not in any file | Publish from a new repository whose commits use a GitHub no-reply address |
| Full name | The same commit details. It is not in any file | Your choice: keep it as the author, or use a GitHub username |

No API keys, passwords or local folder paths were found in any version of a committed file, or in a commit message.

## 2. Draft answers

These files show results for the 12 official questions. They are preliminary, and competitors could read them if the repository were public before submissions close on 27 December 2026, 23:59 IST.

| File | Where in the file | Questions | In history since |
|---|---|---|---|
| `docs/design/2026-12-23-night-owl-design.md` | Section 7.1, "Reference value" column | All 12 | `ec4f722` |
| Same file | Sections 3.1, 3.4, 4.2 and 5.2 | 1, 6, 10, 11 | `ec4f722` |
| Message of commit `e2889b2`, not a file | Raw row count and delivered orders. Editing files cannot remove it | 1 and 10 | `e2889b2` |
| `docs/plans/2026-12-23-data-cleaning-plan.md` | Row counts and issue counts | 1, 10, 11 | `e2889b2` |
| `docs/reports/2026-12-23-m1-data-quality.md` | Issue table and totals | 1, 10, 11 | `e2889b2` |
| `nightowl/config.py` and `tests/` | Expected counts | 1, 10, 11 | `e2889b2` |
| `DEVELOPMENT_LOG.md` | M1 entry | 1 | `e2889b2` |
| `docs/plans/2026-12-23-m2-unit-economics-plan.md` | Parts 1 to 6. The orders on the quietest store-night are not published (section 4) | 1 to 7 and 9 | `516f7df` |
| `docs/reports/2026-12-23-m2-unit-economics.md` | All results. The number of night customers is part of question 8 | 3 to 9 | The M2 commit |
| `outputs/unit_economics.json` | All tables and checks. The orders on the quietest store-night are not published (section 4) | 2 to 7 and 9 | The M2 commit |
| `outputs/eda.json` | All tables. The number of night customers is part of question 8. `most_orders` is a single customer's figure and is not published (section 4) | 3, 4, 5, 8 and 9 | The M2 commit |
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
| The audit report of M1 to M4 | Results, and new figures that have not been checked twice yet | All 12 | Never. It is a local file, and Git ignores it since 26 December 2026. Keep it out of any public repository |
| `sql/q01.sql` to `sql/q12.sql`, `sql/tables.sql` and `nightowl/answers.py` | The method for each answer, without results | All 12 | The M3 commit |
| `docs/reports/2026-12-23-m3-twelve-answers.md` | All answers | All 12 | The M3 commit |
| `docs/plans/2026-12-23-m3-twelve-answers-plan.md` | Period and cost rules only. Its worked examples use made-up data | None | The M3 commit |
| `outputs/experiment.json` | All tables, with the number of night customers in each group | 12. Night totals by group also bear on 6 and 8 | The M4 commit |
| `docs/reports/2026-12-24-m4-experiment-readout.md` | All results | 12 | The M4 commit |
| `docs/plans/2026-12-23-m4-experiment-analysis-plan.md` | Parts 1, 3, 4 and 6: group sizes, question 12, weekly orders. Part 2 gives the highest number of night orders by a customer, which is not published (section 4) | 12 | The M4 commit |
| `nightowl/inference.py`, `nightowl/experiment.py`, `nightowl/experiment_checks.py` and `sql/checks/experiment.sql` | The method, without results | 12 | The M4 commit |
| `tests/test_inference.py`, `tests/test_simulations.py` and the four `tests/test_experiment*.py` files | Method and made-up data. A few use real group sizes or results as expected values | 12 | The M4 commit |
| `outputs/fee_decision.json` | All tables, with the number of night customers in each group | 12. Today's result by city also bears on 6 | The city results commit |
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
| `docs/reports/2026-12-27-cfo-memo.md` and `.pdf`, `docs/reports/2026-12-27-ai-judgment.md` | The recommendation with its evidence, and row counts in the examples of AI use | 1, 6, 7, 10, 11 and 12 | The commit after `904d236` |
| `docs/reports/2026-12-27-night-owl-report.md` and `.pdf`, and its four charts in `docs/reports/images/` | The public report: all answers and the main results | All 12 | The commit after `c821124` |
| `tests/page_figures.sql` and `tests/test_page_figures_real.py` | A second count of the page figures from the supplied files. No results | None | The commit after `0bc9298` |
| `bonus/`, `nightowl/habit.py`, `forecast.py`, `bonus.py`, `dashboard_bonus.py` and `ask.py`, the four new files in `app_pages/`, and their tests | Bonus results: day orders by fee group and for night customers against others, night orders for each night, and a forecast. All are totals or averages of all cities. The averages have two decimals, so that they do not give away the number of night customers. Ask the data shows only what the Explore page or an official answer shows | 1 to 12, on request | The bonus commit |
| `nightowl/approved.py`, `tests/test_approved.py` and `assets/tab_icon.png` | SHA-256 values of the result files, their tests, and the icon of the browser tab, which was drawn for this project. No results | None | The commit after `0bc9298` |
| `nightowl/lock.py` and `tests/test_pipeline_lock.py` | One command at a time. No results | None | The M4 commit |
| `validation/` (four files) | Simulations on made-up data, for the choice of the order value interval. Case C uses the real group sizes | None | The M4 commit |

`outputs/m2_review.html` also shows draft answers. Git ignores it, so keep it out of any public repository.

**Action:** remove the reference values from the design document, or replace them with a link to the final answer table. Decide whether the other files are published as they are. Results that later stages add need the same decision.

## 3. Why deleting text is not enough

Git keeps every earlier version, so an edit leaves the email and the answers readable in old commits. The original repository stays private and unchanged. What will be published is a **separate copy** of the reviewed files and commits. It is built and checked on this computer first, and is not part of this repository:

- It keeps every commit with its date and message, and all changes except those below, because the competition asks for commits across the five days. One fresh commit would hide that.
- In every commit, the email address is replaced by a GitHub no-reply address, and the two figures of section 4 by the word "withheld". The line in `nightowl/targets.py` that checks one of them is left out, and the test that counts those lines follows.
- This changes the hash of every commit. The hashes named in the documents are replaced too: with an original hash, anyone could check a guess of the email address.
- The SHA-256 values of the changed result files change too. `outputs/manifest.json` and `nightowl/approved.py` hold the values of the public versions.
- The copy says so in its README.

## 4. Data

| Check | Status |
|---|---|
| No raw, processed or audit file has ever been committed | Confirmed for all commits |
| No real order or customer record appears in a committed file | No real order or customer record, and no real pairing of an order with its customer, was found in any version of a file in the 11 commits. Some synthetic test IDs in `tests/` may equal real IDs by coincidence. The test rows and the data beside those IDs are synthetic, as `tests/conftest.py` explains |
| The competition's terms allow publishing results from this dataset (O4) | **Open. Only the organisers can answer it, and grouped results are not assumed to be allowed.** The dataset's own README states no terms. `answers.csv` and `answers.json` also copy the official question wording |
| Smallest group size that is safe to publish (O5) | **Open.** Rules are proposed and tested in the [report on the dashboard's data](reports/2026-12-25-dashboard-data.md). They are in use on this computer. Publishing them needs the owner's approval |
| Published dashboard data is aggregated only (D11) | Confirmed for `outputs/dashboard.json`: totals and rounded rates, no IDs except those of stores. The nine pages were checked too. They never give the number of customers behind a repeat rate |
| Number of night customers and of repeat customers (question 8) | **Open.** The pages leave them out. From the shares, differences and ranges on the Overview and Experiment pages, a reader can still work out the number of night customers of each group to within about 5 either way, and with question 8 and the Explore page the number of repeat customers to within about 8. These are groups of thousands, and nobody can be singled out. Also, `answers.json` and `reconciliation.md` hold both. The first is also in `targets.py`, and split by experiment group in `experiment.json` (`night_customers`) and `fee_decision.json` (`free_total` and `control_total` in the `over_time` table). It is also in `eda.json`, the design document, the M4 plan and the M2 and M4 reports. Decide before publishing |
| Highest number of night orders by a customer | **Decided on 27 December 2026: not published.** It is in `eda.json` (`most_orders`, since `d295a71`) and in Part 2 of the M4 plan (since `18e7a23`). No official answer uses it, and no page shows it. The approved files of the private original keep it |
| Orders on the quietest store-night, in total and by city | **Decided on 27 December 2026: not published.** Some of the values describe fewer than 20 customers, so all are withheld. They are in the M2 plan (Part 3, since `516f7df`), in `unit_economics.json` (`fewest_orders` in the table `break_even`, and once more in its list of checks) and in `nightowl/targets.py` (both since `d295a71`). No official answer uses them, and no page shows them. The approved files of the private original keep them |

## 5. Known limit on the M2 ranges

- [ ] Decide what to do about the ₹0.25 limit before any range is published. The ends of Hyderabad's first- and last-four-week ranges depend on the random seed: 14 of 60 other seeds missed the limit. **Do not describe the ranges as stable across seeds.** The cause and a possible cure (more draws) are in the [M2 report](reports/2026-12-23-m2-unit-economics.md). The limit has not been changed.

## 6. Software

- [x] Stop `clean` from logging database error text. Done on 25 December 2026, in the work after the dashboard commit. All six commands show an error message only if this project wrote it and it holds no ID. Tests give each command eight kinds of error that quote a row, and `clean` a damaged order file.
- [x] Pin indirect dependencies. Done on 27 December 2026, with the exact version and the SHA-256 values of every package. `requirements.lock` holds 39 packages: the 35 of the dashboard, and `rich`, `markdown-it-py`, `mdurl` and `pygments` for the host (below). `requirements-dev.lock` adds the 14 for the analysis and the tests, one of them for Windows only. Both were installed into new environments on Windows and Linux. `requirements-pip.lock` holds the pip to install them with. In a new environment of Python 3.13:

  ```
  python -m pip install --no-index --require-hashes -r requirements-pip.lock
  python -m pip --version
  python -m pip install --require-hashes --only-binary :all: -r requirements.lock
  python -m pip check
  ```

  The version must be 26.2.2. For the analysis and the tests, use `requirements-dev.lock` instead of `requirements.lock`. The [README](../README.md#install) has the full steps.

  With `--require-hashes`, pip refuses a file that is not the one recorded. This works on 64-bit Windows and Linux (glibc 2.28 or newer) with an Intel or AMD processor. Elsewhere pip stops. `requirements.txt` and `requirements-dev.txt` now lead to the lock files, so no install without hash checking is left. The lock files do not fix Python, and say nothing about known vulnerabilities (below).
- [ ] When the dashboard is hosted: check the installation there. **The dashboard is online, but the log of the installation has not been checked yet.** The installation that Streamlit's documentation describes was tried on our own computer only, on Linux with uv 0.13.13 and the pip of Python 3.13: `requirements.txt` gives exactly the 39 locked packages, and a changed hash is refused.
  - **Before the first deployment, choose Python 3.13 under "Advanced settings".** Streamlit Community Cloud takes 3.12 if nothing is chosen, and the version cannot be changed later without deleting the app. With 3.12, uv and pip both refuse the lock files and install nothing.
  - The host installs `requirements.txt` with its own uv, and with its own pip if uv fails. We cannot choose their versions, and `requirements-pip.lock` does not reach them. If that pip is older than 26.2, the weakness CVE-2026-13346 remains there. It needs a malicious package index, and we name none.
  - After that, the host installs `rich` in a step of its own, without a hash. Because `rich` is locked too, that step had nothing to install in our trial. If the host falls back to pip, public logs show that it can install `rich` again. No setting of ours prevents that.
  - After the deployment, read the log of the installation. Go on only if it shows Python 3.13, the versions of `requirements.lock`, no package installed by the step for `rich`, and no error. Write down whether uv or pip was used, and its version. If it was a pip older than 26.2, if `rich` was installed again, or if the log does not say, the owner decides whether to accept that risk before the link is shared.
- [x] Settings for the host. Done on 27 December 2026. `allowedHosts` names `zippto-nightowl-data.streamlit.app` and this computer, and `address` is gone. The host overrides five settings of every app. With the same five on this computer, error details stay hidden, every upload with content is refused and foreign names get no data connection. (Streamlit itself accepts an empty file from a visitor whose page is open. No page uses it.) One of the five cannot be undone by us: the host switches usage statistics on, so a visitor's browser may send some to Streamlit.
- [ ] After the deployment: check that the pages show their content. If they stay empty and the log says "Rejecting WebSocket connection with disallowed Origin or Host header", the proxy of the host passes on another name. Then add that name to `allowedHosts` and the public address to `corsAllowedOrigins`. Do not allow every name.
- [x] Keep other websites from showing the dashboard in a frame. Done on 27 December 2026 in `hosted_app.py`, which sends `Content-Security-Policy: frame-ancestors 'self'` and `X-Frame-Options: SAMEORIGIN`. `'none'` would be wrong here: Streamlit Community Cloud shows an app in a frame of its own address, and the page would stay empty.
- [ ] After the deployment: check that both headers arrive at the hosted address, and that a page on another website cannot show the dashboard. If the host does not start `hosted_app.py` the documented way, the page stays empty. Then deploy again with `streamlit_app.py` as the main file, and record frames as a known limit.
- [ ] Known vulnerabilities. All 53 locked packages and pip 26.2.2 were checked against the OSV database on 27 December 2026, and the records of Python before that on the same day. These are open. None is fixed by the lock files, and each needs a change of its own, with the full tests and a comparison with the approved results:
  - **Pillow 13.0.0** (CVE-2026-137940, moderate): a crafted image can crash a program that uses Pillow's `ImageMath`. It is the only locked package with a known vulnerability. No fixed release exists yet: 13.0.0 is the newest. We found no use of `ImageMath` in our code or in the other packages. Update Pillow when a fix is released.
  - **Python 3.13.2 on the computer where this was made:** 69 records cover this version. Two of them do not apply to it, and one is disputed by the Python project. Two concern code that runs at every start, but need another account on the same computer (CVE-2026-12003 and CVE-2024-3220). For the other 64, no way to reach them through the dashboard was shown, which does not prove that there is none. Python 3.13.17, the newest 3.13 with an installer for Windows, would leave 15.
  - **Python on the host:** 3.13.18 would leave 11 of the 69. We can choose 3.13 there, but not the last number. Check it in the log.
  - **pip 24.3.1 in the `.venv` on that computer:** five records apply. Update it with `requirements-pip.lock` before anything else is installed there.

## 7. Final check before going public

- [ ] Search the new repository's files **and** commit details for the email address, the two withheld figures, local paths, secrets and IDs.
- [ ] Have the security reviewer check the new repository.
- [ ] Get the owner's explicit approval to publish.
