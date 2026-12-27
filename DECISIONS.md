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

- **Error messages.** If a library error could quote a customer's row, `economics`, `answers` and `experiment` now log only its type. `clean` still logged the full text until 25 December 2026. Now all six commands follow the same rule, described below.
- **One command at a time.** All four commands now take a lock (`nightowl/lock.py`), because two at once could lose files. It protects the commands, not direct calls to the Python functions.
- **Shared helpers.** In `pipeline.py`, `_write_answers` became `_write_texts`, and `_read_report` can name the command to run first. In `answer_checks.py`, opening the database became its own function. `metrics.py` and `targets.py` only gained entries.

What must be removed or settled before anything is made public is in the [release checklist](docs/release_checklist.md).

## Settled while making the 12 queries run alone, 24 December 2026

An audit of M1 to M4 found that nine queries needed a file that Python makes and Git ignores. The audit report is a local file and is not in this repository. No approved rule, definition or answer changed.

- **`sql/tables.sql` cleans the supplied files itself.** It follows R3 to R10 and stops if a file breaks a rule. This replaces the M3 plan's rule that `tables.sql` only names the files. The 12 queries are unchanged.
- **Night and launch dates stay in each query,** so that every query still shows its own definition.
- **One more check in `answers`.** It stops unless the orders cleaned in SQL and in Python are the same, row by row. `experiment` has no such check. Its SQL side now starts from the orders that SQL cleaned, and its totals for every user are compared with Python's.
- **The queries are shown beside the answers** in a separate file, `outputs/answers_with_queries.md`. Whole queries inside the cells of `answers.csv` would be hard to read, and that file stays as it was approved.

## Approved with the city results, 24 December 2026

| # | Decision |
|---|---|
| D21 | **City projections.** Each city is shown in three ways: today's mix of fees, everyone paying ₹25 and everyone free. Eight statements (four cities, two fees) share one correction for multiple comparisons, and a range that includes zero reads "cannot tell". |
| D22 | **Store cost is not split between the groups.** Contribution per user and per order in the experiment is shown before the ₹2,300 store cost. |
| D23 | **Figures over time are descriptive and post hoc.** Ordering in a week and having ordered so far are shown apart. Week 16 is never described as "no effect", and eight weeks are never described as a habit. |
| D24 | **Order of work.** The dashboard comes next, before the habit bonus. |

Settled while building it. No approved figure or definition changed:

- **The two refund views are sensitivities.** They use the same widened ranges but are not among the eight statements. The report always gives them beside Bengaluru's result.
- **The fee's effect is not tested city by city.** That would add four comparisons to an experiment planned without them. The report says not to judge it by whether two ranges overlap.
- **A new file for the checks,** `nightowl/fee_decision_checks.py`, keeps the calculation and its checks apart, as for the experiment.

Results are in [Free or ₹25, City by City](docs/reports/2026-12-24-fee-decision.md).

## The dashboard's data, 25 December 2026

Set by the owner with the approval of Stage 3 (Phases 1 to 5, local only):

| # | Decision |
|---|---|
| D25 | **Official answers and filters are separate.** The 12 answers stay fixed on their own page. Filters only change the Explore page. |
| D26 | **A minimum of 20 customers is only a first safeguard.** Overlapping filters and differences between them must be tested, and hidden groups must not be possible to work out. |
| D27 | **Nothing is published during Stage 3.** No repository, no deployment and no upload. |

Rules of Phase 1. The owner took Phase 1 as the basis for the pages on 25 December 2026. **Publishing is not approved** (O4 and O5 are still open). Reasons and evidence are in [The Dashboard's Data](docs/reports/2026-12-25-dashboard-data.md):

- **At least 20 customers in a group and 5 behind each figure.** This is the proposed answer to O5 for publication.
- **One night hour of one experiment group only for weeks 9 to 12, 13 to 16 or 9 to 16.** Stores are never split by hour.
- **A repeat rate needs 100 customers, with 10 on each side.** It has one decimal from 1,000 customers and is a whole percent below that.
- **No filter for 04:00 to 05:59,** because nobody ordered then.

## The dashboard's pages, 25 December 2026

Set by the owner with the order for Phase 2: three pages only (Overview, Explore, Official answers), local only, and contribution before store costs always kept apart from contribution after night store costs.

Settled while building them:

- **The pages never give a number of customers behind a repeat rate.** That includes question 8, where `answers.json` holds two such numbers.
- **A missing value is a word with a reason, never a zero or an empty cell.** "Hidden", "Unknown", "Not split", "Not calculated", "No orders" and "Not launched" each have one meaning.
- **Day and all hours of one experiment group say "Unknown", not "Not split".** The day store cost is unknown whatever the group.
- **The pages stop with a general message if the result files do not fit together.** The reason goes to the console only.
- **Only this computer can open the dashboard.** Hosting needs a new decision about the address, and the owner's approval. *(Decided on 27 December 2026: see "Preparing for hosting" below.)*

## Fixes after the audit, 25 December 2026

The owner approved three groups of fixes before more pages are built. No definition, assumption, official answer or M1 to M4 result changed.

- **The Overview and Explore pages tell the whole experiment.** They show that the gain in orders fades, the pre-launch balance test, conversion, order value and contribution. Orders in a week and "ordered at least once so far" are kept apart. The pages do not say that the effect is zero in week 16, or that the random split failed.
- **Shares of customers in those texts have one decimal, differences have two.** A finer share could give away a number of customers.
- **`outputs/manifest.json` records what each result was made from:** the supplied files, the night dates, the calculating code and, for the answers, the 12 queries. It holds only file names and SHA-256 values.
- **A mix of results stops.** A command stops if an earlier result was made from something else or was changed afterwards, and says which command to run again. The app shows no numbers if its files differ in origin, are incomplete or contradict each other.
- **A change to calculating code or to a query makes the saved results out of date,** even if no number would change. Running the commands again is cheap, and a wrong guess is not. The commands check this. The app only checks that its files come from the same version, and a test compares the saved results with today's code.
- **Results are replaced as one set.** A note on disk (`.publishing.json`) says which files are being replaced. If a run is killed, the next one puts the old set back. A read-only file stops the run before anything moves.
- **An error message is shown only if this project wrote it and it holds no customer or order ID.** For any other error the console gives its type and the line of code, or the file name if a file could not be opened. This applies to all six commands.

## Six more pages, 25 December 2026

The owner approved nine pages: the three above, and Decision, Unit economics, Cities and fee, Experiment, Data quality and AI judgment. Local only. No definition, official answer, M1 to M4 result or saved file changed.

The recommendation to the CFO, with the owner's conditions:

- **₹25 is the preferred fee compared with free delivery.** It is no guarantee of a profit. What the experiment measured always stands apart from what is projected from it.
- **Bengaluru: keep night delivery for now, on conditions.** Both refund views always stand beside the gain.
- **Mumbai: a limited trial at ₹25.** The data cannot tell whether it covers its night-store costs.
- **Gurugram and Hyderabad: do not continue as now.** A pause is only worth considering if finance confirms that the store costs can actually be avoided.
- **No page gives an effect of the fee in one city.**

Settled while building them:

- **A projection is worded as one:** "Would earn", "Would lose" or "Cannot tell", never "earns".
- **The warning about the store cost of an hour stands directly above every table by hour after that cost.**
- **The fixed figures of the Data quality page are written in the code,** because their evidence stands beside single orders. Tests compare each one with the supplied files and with the M1 report.
- **The app stops if new results no longer fit a sentence of these pages,** also of the recommendation.

## Changes after the acceptance audit, 26 December 2026

The owner approved these changes to the nine pages. No definition, calculation, official answer or saved result changed. Four files that had been approved before were changed with the owner's explicit permission: `app_pages/saved.py`, `app_pages/explore.py`, `app_pages/answers.py` and one line of the M1 report.

- **If Zippto loses more than about 24% of refund value, Bengaluru gets a limited trial at ₹25 and not a closure.** Above about 58% the projection is a loss, and the advice is the same as for Gurugram and Hyderabad: do not continue as now, and pause only if finance confirms that this avoids more than the night orders would still earn. If the agreed stop level is reached, nights stop.
- **The page says that Bengaluru's gain rests on the goods margin of 22%.** At about 21.3% the data can no longer tell, and at about 20.3% the projection is zero.
- **The recommendation stands at the top of the Overview,** in three sentences.
- **The drill-down is named as one, and it ends at one store by week.** Smaller groups would come too close to single customers.
- **The app checks the width of the 95% ranges on the pages, and the numbers by hour of the day.** The ranges of the weekly gain in percent are only checked roughly. It also stops if the wording of a question or of a cleaning step is not the approved one.
- **A sentence that no longer fits has its own message.** Running the pipeline again does not help there.
- **The app shows only the approved result files.** Their SHA-256 values are in `nightowl/approved.py`, under version control. Any changed, missing or additional file stops the app, except the local review page and three files that Windows and macOS add. No program may write these values: new results are approved by a person, as described in the [report](docs/reports/2026-12-25-dashboard-data.md#to-approve-new-results).
- **The app loads nothing from other websites.** The icon in the browser tab is a file of the project.

## Preparing for hosting, 27 December 2026

The owner approved these for the files on this computer. Publishing and deploying still need a separate approval.

- **Two figures are not published:** the highest number of night orders by a customer, and the orders on the quietest store-night, in total and by city. They can describe fewer than 20 customers. The approved results of the private original keep them. The public copy will say "withheld" instead, and give no other number.
- **The settings name the host.** `.streamlit/config.toml` no longer limits the address, because a host has to reach the server. On your own computer, `--server.address localhost` in the command does that.
- **Other websites may not show the dashboard in a frame.** Streamlit has no setting for it, so `hosted_app.py` sends the two headers. They allow the dashboard's own address, because Streamlit Community Cloud shows an app in a frame of its own.
- **`streamlit_app.py` hides error details itself,** because the host overrides the setting.
- **`rich` and three packages it needs are locked too.** The dashboard does not use them. The host installs `rich` by itself without a hash, unless it is already there.

## Open questions

| # | Question | Needed before |
|---|---|---|
| O4 | Do the competition's terms allow publishing aggregates of this dataset? **Unresolved. Only the organisers can answer it** | Any publication |
| O5 | How small may a published group be before it risks exposing individuals? | Any publication. Proposal above |
