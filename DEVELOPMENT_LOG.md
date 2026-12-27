# Development Log

What was actually done, newest first. Decisions are in [DECISIONS.md](DECISIONS.md).

## 27 December 2026: three bonuses

- **Day habit:** day orders are compared between the fee groups (randomised) and between night customers and others (observed). Neither shows more day orders.
- **Forecast:** night orders for 23 November to 20 December, with ranges and a backtest. Our own way won by night (4.0% against 4.7%) and lost by week (3.0% against 2.6%). The rule was to win on both, so the simple way is shown: the last week, repeated.
- **Ask the data:** fixed rules, no AI and no SQL. A first trial gave wrong figures for two questions: "How many refunds?" got the refund rate, and "average orders by city" got totals. Both are now refused, and are tests.
- The results are in `bonus/`, apart from the approved ones in `outputs/`. A second calculation in DuckDB and plain Python, without project code, agreed. It read order rows and was not kept.
- The new modules first changed the fingerprint of the calculating code, so a new run of the pipeline would have given a `manifest.json` that nobody approved. They now stand on the list of modules that do not count for it in `nightowl/manifest.py`, and a test checks this.
- No approved result, query or earlier calculation changed. No independent reviewer has looked at the bonuses.
- **Full run: 3,713 tests collected, 3,713 passed, 0 failed, 0 skipped, in 45 parts.** Of these, 186 are new.

## 27 December 2026: the report for the judges

- [Report](docs/reports/2026-12-27-night-owl-report.md) on M1 to M7, also as [PDF](docs/reports/2026-12-27-night-owl-report.pdf), with four charts drawn from the approved result files. It gives no number of night customers and neither withheld figure.
- One AI reviewer checked it and found no wrong number. The main gaps were the step from order value to net revenue and the conditions for Bengaluru. Both are added.
- Only documents changed. No code, test, query or result did.

## 27 December 2026: CFO memo (M6) and AI judgment (M7)

- **CFO memo:** one page, as [text](docs/reports/2026-12-27-cfo-memo.md) and as [PDF](docs/reports/2026-12-27-cfo-memo.pdf). It gives the same recommendation as the Decision page. The PDF is made from the text file.
- **AI judgment:** a [document](docs/reports/2026-12-27-ai-judgment.md) with the three parts that the brief asks for. The AI judgment page did not say where AI helped, so it has a new section on that.
- No calculation, SQL file, approved result or privacy rule changed.
- One AI reviewer checked both. It found no wrong figure and nothing that blocks. Its main points were that the memo left out some limits for Bengaluru, and that nobody had to set the stop levels. Both are fixed.
- **Full run: 3,527 tests collected, 3,527 passed, 0 failed, 0 skipped, in 44 parts.**

## 27 December 2026: the dashboard is prepared for hosting

- **Nothing is published or deployed.** These changes are on this computer only, and the real host is still not verified.
- `.streamlit/config.toml` names the hosted address and no longer limits the server to this computer. For local use, the command in the [README](README.md#open-the-dashboard) does that.
- **Error details stay hidden on the host too.** Streamlit Community Cloud overrides our setting, and a visitor would have seen the type of an error and lines of code. `streamlit_app.py` now sets it again.
- **Other websites cannot show the dashboard in a frame** if it is started with the new `hosted_app.py`. Until now any website could.
- `rich`, `markdown-it-py`, `mdurl` and `pygments` are in `requirements.lock`, now 39 packages. The host installs `rich` without a hash if it is missing. The versions and hashes of the other packages did not change.
- `tests/test_app_security.py` now runs its tests against three servers: the dashboard by itself, with the start file, and with the start file and the settings that the host forces. New are tests for the hosted name, the frames and all nine pages.
- **Two figures will not be published:** the highest number of night orders by a customer, and the orders on the quietest store-night. The approved results of the private original keep them. The public copy will say "withheld". A reviewer found two places that the first search had missed: the M2 plan, and the list of checks in `unit_economics.json`.
- Checked in new environments made from the lock files. On Windows there are 53 packages. On Linux, `requirements.txt` gave 39 with uv and with pip, and the host's own step for `rich` then installed nothing. In a real browser, with the settings that the host forces except usage statistics, all nine pages open, 24 filter combinations show the values calculated from the raw files, and the downloaded answers equal the approved ones.
- **Full run on Windows: 3,527 tests collected, 3,527 passed, 0 failed, 0 skipped, in 44 parts.** That is the 3,326 of the entry below and 201 more in `tests/test_app_security.py`, which now has 286. On Linux only these 286 were run, and they pass.

## 27 December 2026: acceptance check of the dashboard

- **One sentence added.** On the Explore page, the box "About the experiment" showed the result for all cities under the name of the chosen city, without saying so. It now starts with "The experiment covers all four cities together. The filters above do not change these results." A new test checks it. No number, calculation or approved result changed.
- All 22,440 filter choices of the Explore page were calculated again from the raw files, without the dashboard's own code: 16,500 are shown and 5,940 are refused with a reason, with 0 differences. The same holds for 1,008 checks of single stores.
- In a real browser, on Windows and on a Linux copy with only the packages of `requirements.lock` and without `data/`, all nine pages open without an error. 24 filter combinations showed the values calculated from the raw files.
- **Full run on Windows: 3,326 tests collected, 3,326 passed, 0 failed, 0 skipped, in 44 parts.**
- **Still open:** there is no live link. With the current `.streamlit/config.toml`, the server refuses the data connection under a hosted address, so a visitor would see an empty page. The [release checklist](docs/release_checklist.md) has what has to be decided first.

## 27 December 2026: one way to install, with hash checking

- **The unsafe ways are gone.** `sql/README.md` told people to run `pip install duckdb==2.0.1`, and `requirements.txt` and `requirements-dev.txt` installed packages without checking a hash. The first now leads to the main README. The other two now lead to the lock files and keep the list of chosen packages as comments. `requirements.txt` had to stay, because Streamlit Community Cloud installs it by itself.
- **pip comes first.** `requirements-pip.lock` installs pip 26.2.2 from its fixed address, with its SHA-256. pip 24.3.1, which Python 3.13.2 brings, can be made to write a file outside its temporary folder by a malicious index (CVE-2026-13346). With `--no-index` in the command, pip 24.3.1 sent no request to a test index of ours. With the option only in the file, it still asked the index.
- No package version and no hash in the two lock files changed, only their comments. The [README](README.md#install) has the steps for Windows and Linux.
- Checked in new environments on Windows and on Linux (Ubuntu 26.04 under WSL2): both lock files install, `pip check` finds nothing broken, and pip refuses a changed hash, a package missing from the lock file and a package without a hash. uv, which Streamlit Community Cloud tries first, refuses all three as well.
- **Full run on Windows, in a new environment made by these steps: 3,325 tests collected, 3,325 passed, 0 failed, 0 skipped, in 44 parts.** On Linux only the install was checked this time.
- `requirements.txt` and `requirements-dev.txt` were also installed as they are, with pip on Windows and Linux and with uv on Linux. Each gave exactly the packages locked for that system: 35 for the dashboard on both, and with the analysis and test tools 50 on Windows and 49 on Linux, not counting pip. The difference is `colorama`, which pytest needs on Windows only, so its line in `requirements-dev.lock` is marked `sys_platform == "win32"`. On Python 3.12, which Streamlit Community Cloud takes if nothing is chosen, uv and pip refuse them and install nothing.
- **Still open:** the real host is not verified, because nothing has been deployed. The project's own `.venv` on this computer keeps pip 24.3.1. Pillow and Python keep the known vulnerabilities found earlier. The [release checklist](docs/release_checklist.md#6-software) has what to do about each.

## 27 December 2026: plain requests under a foreign host name (finding C2-06)

- The setting `allowedHosts` protects only the data connection, which carries every page. Plain requests also answer under a foreign host name. In a real browser, such a name got the empty start page and no result. The comment in `.streamlit/config.toml` promised more than that and is corrected. No setting and no application code changed.
- Added 37 cases to `tests/test_app_security.py`, now 85. Under a foreign host name, plain requests show no result and do not repeat the name, and redirects stay on the same server. No answer lets a foreign website read it, the agent API is off, and the address of the download is not given away. With each of these protections switched off in a copy, the matching tests failed.
- **Still open:** any website can show the dashboard in a frame. That has to be set at the host, and is now in the [release checklist](docs/release_checklist.md). No real DNS attack and no real host or proxy was tried.
- **Latest full run on Windows: 3,325 tests collected, 3,325 passed, 0 failed, 0 skipped, in 44 parts.** That is the 3,253 of the entry below, the 37 new ones, and 35 that were added to the experiment and lock tests later the same day.
- **The whole set was also run on Linux: 3,325 collected, 3,325 passed, 0 failed, 0 skipped.** That was Ubuntu 26.04 under WSL2 with Python 3.13.18 and the packages of `requirements-dev.lock`, on a copy of the project with the raw data.

## 27 December 2026: security tests for the dashboard server

- Added `tests/test_app_security.py` with 48 cases. They start the real server and check what it refuses: foreign host names and websites on the data connection, addresses that try to reach other files, uploads, and values that no filter offers. They also check that errors show no details. No application code or setting changed.
- **Full run on Windows: 3,253 tests collected, 3,253 passed, 0 failed, in 44 parts.** That is the 3,205 of the entry below and the 48 new ones.
- On Linux the 48 new cases were run, and they pass. The whole set of 3,253 has not been run there.

## 26 December 2026: fixes after the acceptance audit of the nine pages

- An audit with seven separate AI reviewers found no wrong figure. It did find gaps in the advice, sentences that were wrong or said too much, and checks that missed errors. The owner approved the fixes. Mistakes are numbers 98 to 114 in the [AI log](docs/ai_log.md), and the choices are in [DECISIONS.md](DECISIONS.md).
- The Decision page says what to do in Bengaluru if refunds cost more than expected, and that the gain rests on a goods margin of 22%. The recommendation also stands at the top of the Overview, and the drill-down on Explore is named as one.
- The app checks more before it shows a number: how wide the 95% ranges are, the numbers by hour of the day, the repeat rates, and the wording of the questions (`nightowl/saved_ranges.py` and `nightowl/saved_details.py`).
- We planted 4,303 errors in the result files again. Before, 2,174 got past the app, and 63 of them changed a page as it opens. With these checks it was 1,696 and six. The six were ends of the weekly gain in percent, by at most 0.7 points. 44 could only show on Explore after a filter is changed, and 1,646 were in columns that no page shows. A second row with other numbers is another kind: 576 of 1,192 got past the app, and now none does.
- **Every result file must now be the approved one.** `nightowl/approved.py` holds the SHA-256 of all ten. A changed, missing or additional file stops the app, except the local review page and three files that Windows and macOS add. The same 4,303 errors were tried again, with 56 files that were damaged without being signed again (missing, cut off, one digit changed or a wrong origin): all 4,359 are refused, 1,696 of them only by this comparison. No program writes these values. How to approve new results is in the [report](docs/reports/2026-12-25-dashboard-data.md#to-approve-new-results).
- Easier to read: on five pages the sentence below the title is a heading of the right level, and the SQL queries have no pale colours. The icon in the browser tab is a file of the project (`assets/tab_icon.png`), so nothing is loaded from Google any more.
- Four files that had been approved before were changed with the owner's permission: `app_pages/saved.py`, `app_pages/explore.py`, `app_pages/answers.py` and one line of the M1 report. No calculation, official answer or saved result changed.
- All 3,205 tests pass on Windows (2,618 before). The last four were added on 27 December 2026: they show that the order in which a computer lists the raw files changes no result. On Linux only a part was run, and it passes: the two test files concerned, and many repeats of the four new tests and of the test that starts several commands at once.
- Every line of code but one runs in the tests: the last line of `nightowl/approved.py`, which starts the command, was only tried by hand. The planted errors above show again that this is not proof.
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
