# Development Log

What was actually done, newest first. Decisions are in [DECISIONS.md](DECISIONS.md).

## 26 December 2026: fixes after the acceptance audit of the nine pages

- An audit with seven separate AI reviewers found no wrong figure. It did find gaps in the advice, sentences that were wrong or said too much, and checks that missed errors. The owner approved the fixes. Mistakes are numbers 98 to 114 in the [AI log](docs/ai_log.md), and the choices are in [DECISIONS.md](DECISIONS.md).
- The Decision page says what to do in Bengaluru if refunds cost more than expected, and that the gain rests on a goods margin of 22%. The recommendation also stands at the top of the Overview, and the drill-down on Explore is named as one.
- The app checks more before it shows a number: how wide the 95% ranges are, the numbers by hour of the day, the repeat rates, and the wording of the questions (`nightowl/saved_ranges.py` and `nightowl/saved_details.py`).
- We planted 4,303 errors in the result files again. Before, 2,174 got past the app, and 63 of them changed a page as it opens. With these checks it was 1,696 and six. The six were ends of the weekly gain in percent, by at most 0.7 points. 44 could only show on Explore after a filter is changed, and 1,646 were in columns that no page shows. A second row with other numbers is another kind: 576 of 1,192 got past the app, and now none does.
- **Every result file must now be the approved one.** `nightowl/approved.py` holds the SHA-256 of all ten. A changed, missing or additional file stops the app, except the local review page and three files that Windows and macOS add. The same 4,303 errors were tried again, with 56 files that were damaged without being signed again (missing, cut off, one digit changed or a wrong origin): all 4,359 are refused, 1,696 of them only by this comparison. No program writes these values. How to approve new results is in the [report](docs/reports/2026-12-25-dashboard-data.md#to-approve-new-results).
- Easier to read: on five pages the sentence below the title is a heading of the right level, and the SQL queries have no pale colours. The icon in the browser tab is a file of the project (`assets/tab_icon.png`), so nothing is loaded from Google any more.
- Four files that had been approved before were changed with the owner's permission: `app_pages/saved.py`, `app_pages/explore.py`, `app_pages/answers.py` and one line of the M1 report. No calculation, official answer or saved result changed.
- All 3,201 tests pass (2,618 before), and every line of code but one runs in them: the last line of `nightowl/approved.py`, which starts the command, was only tried by hand. The planted errors above show again that this is not proof.
- Nothing is committed or published.

## 25 December 2026: nine dashboard pages (Stage 3, Phase B)

- Added six pages: Decision, Unit economics, Cities and fee, Experiment, Data quality and AI judgment. The Overview now also shows why nights lose money (rider cost and waived fees) and the result by city, hour and fee. The Explore and Official answers pages are unchanged. What each page shows is in [The Dashboard's Data](docs/reports/2026-12-25-dashboard-data.md#the-nine-pages).
- The Decision page prefers ₹25 to free delivery and promises no profit. Bengaluru stays on conditions, with both refund views always beside it. For Mumbai the data cannot tell. A pause in Gurugram and Hyderabad only makes sense if finance confirms that the store costs can be avoided.
- No calculation, definition or saved result changed. The pages read the approved files. A second count in SQL, from the supplied files, gives the same figures for most of the new pages. Its test names what it leaves out.
- Seven AI reviewers looked at the pages in two rounds or more, one of them in four. Their subjects were data, statistics, finance, code and tests, security, usability, and the claims about AI. **They found no wrong figure on a page, but several sentences that were wrong or said too much.** The mistakes, also those found in other ways, are numbers 81 to 97 in the [AI log](docs/ai_log.md).
- The app now also stops if a value does not stand in the middle of its 95% range (`nightowl/saved_ranges.py`). A new test changes every number that these pages read from three files, one at a time. Changed like that, only the ends of the weekly gain ranges still go unnoticed. (The width of the ranges is checked since 26 December, see above.)
- All 2,618 tests pass (2,082 before), and every line of code runs in them. Full coverage was not enough here either: we counted all 127 errors that we planted as noticed, but 17 of 44 that the code reviewer planted got past the tests. More tests now catch these, apart from a few that cannot change a shown number.
- All nine pages were opened in a real browser, on a desktop and a phone width, in light and dark mode. No page showed an error or had to be scrolled sideways as a whole.
- Nothing is committed or published.

## 25 December 2026: fixes after the audit of the dashboard

- Fixed five problems before building more pages. The table is in [The Dashboard's Data](docs/reports/2026-12-25-dashboard-data.md#fixes-after-the-audit), and the decisions are in [DECISIONS.md](DECISIONS.md).
- The Overview and Explore pages now say that the gain from free delivery faded, and that the two groups already differed before the launch. They show conversion, order value and contribution with ranges.
- `outputs/manifest.json` records what each result was made from. The commands and the app stop at results that do not belong together, were edited, or contradict each other.
- A read-only result file stops a run before anything moves, and the next run undoes one that was killed. Neither leaves a mixed set or blocks later runs. No command shows a customer's row in an error message.
- All 2,082 tests pass (1,807 before), and every line of code runs in them. All 77 errors we planted in the new code are noticed, four of them only after more tests.
- All six commands were run again from the supplied files: all 16 results are identical to the approved ones.
- Three AI reviewers who had not written the code checked it, and two of them also checked the corrections. Their most serious findings were a false sentence about how a test was planned, and commands that accepted an edited result. Both are fixed. The remaining limits are in the report.
- Nothing is committed or published.

## 25 December 2026: three dashboard pages (Stage 3, Phase 2)

- Built the Overview, Explore and Official answers pages. To open them: `.venv\Scripts\streamlit run streamlit_app.py`, then http://localhost:8501. They read grouped results from `outputs/` and never the orders.
- The filters change the Explore page only. The 12 answers are shown word for word as approved, each with its definition, its numbers and its SQL.
- All 1,807 tests pass (1,589 before), and every line of code runs in them. The two lines that no test reached before now have one.
- Full coverage was not enough. In three rounds a reviewer planted 27 errors, and 21 got past the tests of that moment, such as "Night" and "Day" swapped in a table heading. After more tests, all 99 errors we planted are noticed, and all of the reviewer's.
- Five AI reviewers took part: data, code, privacy and security, usability, and tests. The data reviewer compared all 22,440 filter combinations and found no wrong number. The high findings were one piece of advice that could not be followed, and gaps in the tests. They are fixed and were checked again. What is left is in [The Dashboard's Data](docs/reports/2026-12-25-dashboard-data.md).
- No earlier output changed. Nothing is committed or published.

## 25 December 2026: the dashboard's data (Stage 3, Phase 1)

- Added the `dashboard` command. It writes `outputs/dashboard.json`, the grouped totals behind the four filters. Definitions, privacy rules, evidence and limits are in [The Dashboard's Data](docs/reports/2026-12-25-dashboard-data.md). The pages came in Phase 2.
- All 22,440 combinations of filters match a separate count from single orders. Python and SQL agree on every row, and the totals add up to the M2, M3 and M4 results.
- A minimum of 20 customers did not protect small groups. The rules now also look at the customers behind each figure and at what can be worked out.
- Four AI reviewers found no wrong number. Their medium findings were gaps in checks and tests, and one wrong sentence. All are fixed, and three of them checked the fixes.
- All 47 checks and 1,589 tests pass (1,459 before), with 99% of the code covered. No earlier output changed. Nothing is committed or published.

## 24 December 2026: which fee works in which city

- Added the `decision` command (D21 to D23). Results, limits and evidence are in [Free or ₹25, City by City](docs/reports/2026-12-24-fee-decision.md).
- Free delivery loses money in all four cities. At ₹25, Bengaluru's night orders would have covered its night stores before refunds and at a 22% refund loss. If Zippto bears all refunds, Bengaluru loses money. For Mumbai we cannot tell, and Gurugram and Hyderabad lose money. The loss per user from free delivery was larger in the second four weeks.
- The four cities differ from the M4 network projection by ₹236.61 (₹25) and -₹79.27 (free). Different city mixes explain both in full.
- A separate SQL calculation starts from the supplied files and works out every figure and range another way.
- All 159 checks and 1,459 tests pass, with 99% of the code covered. Python and SQL agree on all 1,073 numbers, and two runs of all five commands give identical files. The tests notice 75 of 76 planted errors, and the last cannot change a result.
- Four AI reviewers took part: statistics, SQL, Python, and code and documents. All of them also checked the fixes. They found no wrong result. Both high findings were about wording and are fixed.
- `experiment.json`, the 12 answers, the M4 readout and every other earlier output are unchanged.

## 24 December 2026: the 12 queries run from the supplied files alone

- An audit of M1 to M4 found that nine of the 12 queries needed a file that Python makes and Git ignores. The audit report is a local file and is not in this repository. `sql/tables.sql` now cleans the supplied files itself. The queries and the 12 answers are unchanged.
- Added `sql/run.py`, instructions in [sql/README.md](sql/README.md), and `outputs/answers_with_queries.md`, which shows each answer with its full query.
- All 12 run in a separate folder with only the raw files, and in an environment with only DuckDB. SQL and Python clean the orders alike: 0 rows differ. They agree on all 102 values.
- The `answers` command now makes 92 checks (90 before) and `experiment` still makes 121. All pass, and two runs give identical files. `answers.csv` and the M2 and M4 outputs did not change.
- 1,304 tests pass, with 99% of the code covered. Of 94 errors planted in a scratch copy, 93 were noticed. The last one cannot change a result, because no order can appear twice there. The last three changed lines of SQL came after that round, and the final reviewer tested them.
- Four AI reviews took place: SQL, data quality, business definitions and test coverage. They found no wrong answer and nothing critical or high. All medium findings are fixed. The low findings left are listed in the limits of `sql/README.md`.
- The SQL reviewer then checked the fixes and raised two low points about reused sessions. Both were fixed, and the owner asked for one more independent review of them.
- That reviewer reproduced both problems and confirmed both fixes: 18 kinds of bad input left no old orders, and no saved table was lost. It raised more low points for unusual use. Two are fixed, and the rest are in the limits of `sql/README.md`, which advises a new connection.
- Stage 2 has not started.

## 24 December 2026: M4 experiment analysis

- Carried out the approved M4 plan (D19, D20). Results, limits, evidence and reviews are in the [M4 readout](docs/reports/2026-12-24-m4-experiment-readout.md).
- Free delivery raised night orders by 0.097 per user (+14.9%) and lowered night contribution by ₹12.48 per user. The gain in orders shrank over the eight weeks. The two assumptions behind this are in the readout.
- Wrote the statistics, the analysis, a second calculation in SQL and the `experiment` command, with tests first. The code was reviewed and corrected before it touched the real data.
- A separate script recalculated 233 figures from the raw files, and none differs. All 121 checks and 1,120 tests pass, two runs of all four commands give identical files, and no M1 to M3 output changed.
- An audit before the commit showed that two commands running at the same time could lose a file. A lock now allows only one.
- Six AI reviews of the code, two of the readout and one of the lock took place. They found no wrong figure. All high and medium findings are fixed.
- Accepted and committed the same day as `18e7a23`. Nothing has been published.

## 23 December 2026: M3 twelve official answers

- M2 was accepted. Looked into why some of its ranges depend on the random seed, and recorded the cause in the [M2 report](docs/reports/2026-12-23-m2-unit-economics.md). The limit was not changed.
- Answered the 12 questions, each with a Python function and a separate SQL query. Results, reviews and limits are in the [M3 report](docs/reports/2026-12-23-m3-twelve-answers.md).
- Added the `answers` command. It writes the answer table, the unrounded results and the reconciliation only if every check passes.
- Python and SQL agree on all 102 values. All 90 checks and 829 tests pass, two runs give identical files, and the raw files are unchanged.
- Five AI reviews took place: test design before the code, then database, Python, code and security. They found no wrong answer. All high and medium findings are fixed.
- Accepted and committed the same day as `467a7c7`. Nothing has been published.

## 23 December 2026: M2 unit economics

- Carried out the approved M2 plan. Results, reviews and limits are in the [M2 report](docs/reports/2026-12-23-m2-unit-economics.md).
- The night service lost ₹6,31,513 since launch, or ₹21.52 per order. No city makes money at night over the eight weeks.
- Wrote the calculations, a second calculation in SQL, the ranges, the exploratory tables, a local review page and the `economics` command.
- Every target in the plan was reproduced. All 246 checks and 539 tests pass, two runs give identical files, and the raw files are unchanged.
- Five AI reviews took place: database, Python, statistics, code and security. They found no wrong result. Their medium findings were gaps in checks and tests, wording on the review page and missing checklist entries. All are fixed except one known limit on a range target, explained in the report.
- Nothing has been published. M3 has not started.

## 23 December 2026: M1 quality gate and M2 plan

- D14 was approved: a refund leaves with its order when the order is outside the window.
- All six reviewers checked the M1 fixes. No high findings and no data errors. Their new medium findings were missing tests and one missing table; all are fixed.
- Now 246 tests and 55 checks, all passing. The cleaned order file is identical to the approved one.
- Wrote the [M2 plan](docs/plans/2026-12-23-m2-unit-economics-plan.md). Three reviewers checked the first draft, and their confirmed findings are corrected in it. It was approved the same day (D15 to D18).
- The code reviewer rechecked its last four small findings: all settled.
- Listed where the author's email and the draft answers sit in the local history, in the [release checklist](docs/release_checklist.md). Nothing has been published.

## 23 December 2026: M1 data cleaning

- The cleaning plan was approved and carried out. Results, reviews and limits are in the [M1 report](docs/reports/2026-12-23-m1-data-quality.md).
- Wrote the cleaning rules, a separate SQL recount, the checks, the pipeline and 168 tests (246 after the quality gate). Tests were written before the code they cover.
- 316,981 clean orders. All 50 checks (now 55) pass, two runs give identical files, and the raw files are unchanged.
- Six AI reviews took place: planning and test design before the code, then Python, database, code quality and security. They found gaps in the checks but no error in the data. Confirmed findings were fixed, and the full suite was run again.
- Real AI mistakes are recorded in the [AI judgment log](docs/ai_log.md).
- Nothing has been published. M2 has not started.

## 23 December 2026: first commit and cleaning plan

- Made the first local commit, `ec4f722`: seven setup and documentation files, no data, no remote.
- Collected the remaining figures for the plan with read-only queries on the raw files. No project code was written and no cleaned data was produced.
- Looked for the same order entered under two different IDs. None was found.
- Wrote the [data cleaning plan](docs/plans/2026-12-23-data-cleaning-plan.md). It was approved later the same day.

## 23 December 2026: initial setup

**Scope:** environment and repository setup only. No analytics, dashboard, forecasting or chat code was written.

### Actions

1. Inspected the workspace. It held the nine raw files and the design document.
2. Initialised a local Git repository on branch `main`. No commit, no remote.
3. Created `.gitignore`, covering all of `data/`, row-level exports, secrets and the environment.
4. Checked that the approved versions resolve together before installing.
5. Created `.venv` with Python 3.13.2.
6. Created `requirements.txt` and `requirements-dev.txt`, and installed them into `.venv`.
7. Verified the environment (below).
8. Created this log, [DECISIONS.md](DECISIONS.md) and [RESEARCH_AND_ARCHITECTURE.md](RESEARCH_AND_ARCHITECTURE.md).

### Versions installed and tested

| Package | Version | Package | Version |
|---|---|---|---|
| streamlit | 1.69.0 | scipy | 1.18.1 |
| pandas | 3.1.2 | statsmodels | 0.15.0 |
| numpy | 2.5.5 | jinja2 | 3.1.6 |
| plotly | 7.2.0 | pytest | 9.2.0 |
| pyarrow | 26.0.1 | pytest-cov | 7.1.0 |
| duckdb | 2.0.1 | ruff | 0.17.8 |

With indirect dependencies, 50 packages were installed.

### Verification

| Check | Result |
|---|---|
| `pip check` | No broken requirements |
| Imports and versions | All match the pins and load from `.venv` |
| Anthropic, LangChain, Prophet | Not installed |
| Small synthetic checks: Parquet round trip, DuckDB with pandas, robust regression, Welch and Holm tests, Plotly, Jinja2 | Passed |
| Small Streamlit test app: a filter changes a metric | Passed |
| SHA-256 of all nine raw files, before and after | Unchanged |
| Global Python package list, before and after | Unchanged |

The synthetic checks ran in a temporary folder outside the project. They show that the packages work together, not that any project calculation is correct.

### Problems found

- **Development release selected.** pip chose `wrapt 2.6.0.dev1`, because `formulaic` (needed by `statsmodels`) names a pre-release in its requirement. Fixed by pinning the stable `wrapt==2.5.2`.
- **AI mistake: outdated DuckDB call.** The AI's check used `fetchone()` on a query result, which DuckDB 2.0 removed. The check failed with a clear error and was corrected to `fetchall()`. Calling `fetchone()` on a connection still works. Project code must follow the 2.0 behaviour.

### After the review

- The setup was approved. Decisions D9 to D13 were added to [DECISIONS.md](DECISIONS.md).
- The setup and documentation files were approved for the first local commit.
