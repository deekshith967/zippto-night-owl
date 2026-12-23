# Zippto Night Owl: Design Document

| | |
|---|---|
| Status | **Approved on 23 December 2026**, with the changes in [DECISIONS.md](../../DECISIONS.md) |
| Date | 23 December 2026 |
| Submission closes | 27 December 2026, 23:59 IST |
| Methodology | The seven approved decisions, with the five refinements (section 3) |

## 1. Purpose

Zippto launched midnight to 4 AM delivery in four cities on 28 September 2026 and waived the night delivery fee for a random half of users. The CFO says nights burn cash. Growth says they build a habit. This project settles two decisions with evidence:

1. Should night delivery continue, and in which cities?
2. Should night delivery be free?

### Goals

- Correct, reproducible answers to all 12 official questions.
- An honest experiment readout, including what it cannot show.
- A public dashboard whose numbers always match the report.
- Code small and clear enough to explain line by line in a 20-minute walkthrough.

### Non-goals

- Real-time data, user accounts or write access.
- Estimating full daytime profitability. Day store costs are not in the data.
- Proving long-term habit. The experiment covers eight weeks.

### What would make this a failure

- Two places showing different values for the same metric.
- A headline that hides a limitation we know about.
- Code the author cannot explain.

### How it is scored

| Area | Points | Where this design earns them |
|---|---|---|
| Data quality | 12 | 5.2, M1 |
| Unit economics | 18 | 3.4 to 3.6, M2 |
| 12 questions | 20 | 7.1 |
| Experiment analysis | 20 | 3.7, M4 |
| Dashboard | 12 | Section 8, M5 |
| CFO memo | 10 | M6 |
| AI judgment | 8 | M7 |
| Bonus | up to +30 | Sections 9 and 10, B1 to B3 |

The project is half of the final mark. The other half is the walkthrough, which will ask about a cleaning decision, how margin was computed, and whether the experiment could be wrong.

## 2. Approaches considered

| Approach | Strength | Weakness | Decision |
|---|---|---|---|
| **A. Python package, DuckDB answer queries, Streamlit** | One set of metric functions feeds the report, dashboard and chat. Testable. | More structure to set up | **Chosen** |
| B. Notebook plus Looker Studio | Fast start | Metric logic is duplicated in the BI tool, tests are hard, the chat needs a separate app | Rejected |
| C. SQL-only models (dbt style) | Clear lineage | Statistics and forecasting still need Python, and it adds a tool to explain | Rejected |

Python is the primary language, as decided in review. DuckDB SQL supplies the readable query beside each official answer and acts as a second calculation.

## 3. Methodology

### 3.1 Cleaning order

Each step records rows in, rows affected and rows out.

1. Load raw files as text and check their SHA-256 hashes.
2. Convert timestamps ending in `Z` from UTC to IST (+05:30). The rest are already IST.
3. Trim and standardise city names, then check each against the store's city.
4. Compare each repeated `order_id` across all business fields. **Stop the build if any pair conflicts.**
5. Keep one row per `order_id`: prefer `app`, then the earliest raw row. Save both versions in an audit table.
6. Remove test orders (`is_test`).
7. Separate refunds, strip `-R`, and attach each to its original order as a positive `refund_amount`.
8. Keep delivered orders placed in the 16-week window.

Step 5 comes before step 6 so that question 10 counts every duplicate row in the raw file (3,702). Reversing the order gives 3,685.

### 3.2 Time boundaries (IST)

```
All 16 weeks:  2026-08-03 00:00:00 <= order time < 2026-11-23 00:00:00
Since launch:  2026-09-28 00:00:00 <= order time < 2026-11-23 00:00:00
Night:         00:00:00 <= clock time < 04:00:00
```

The end date is derived from the README's start date and "16 weeks"; neither file states it. Refunds use their original order's time, so 36 raw refund rows stamped after the window are kept.

### 3.3 Hour bands

`00`, `01`, `02`, `03`, `04-05`, `06-11`, `12-16`, `17-21`, `22-23`. Rider cost is constant within every band. There are no delivered orders in `04-05`; the band stays in the model so that a gap is visible.

### 3.4 Financial definitions

| Term | Formula |
|---|---|
| GMV | Order value before discounts and refunds |
| Net revenue | `0.22 * (GMV - discount) + delivery_fee` |
| Direct contribution | `net revenue - rider cost - 7` |
| Night store cost | `2,300` per night-enabled store per night |
| **Official contribution margin** | `direct contribution - night store cost` |
| Net GMV | `GMV - refunds` (discounts are not subtracted) |

The net revenue formula is quoted from `cost_sheet.json`. Day store costs are not provided, so day margin is always labelled "before store costs". The like-for-like comparison is direct contribution per order: about ₹48.71 at night and ₹97.17 by day.

### 3.5 Refund sensitivity

The official margin does not deduct refunds, because the cost sheet does not.

| View | Formula | Label |
|---|---|---|
| Official | `CM` | Mandatory answer |
| 22% impact | `CM - 0.22 * refund` | **Primary sensitivity** |
| 100% impact | `CM - refund` | Conservative downside, not a proven loss |

- **22% impact** assumes the goods are recovered or never leave, so only the gross margin is lost.
- **100% impact** assumes the goods are a total loss.
- **Limitation:** the data does not say what happened to refunded goods, so neither view is an observed loss. Refund handling costs are also unknown.
- **No double-counting:** refund rows never become rows in the orders table. A refund is subtracted once, only in net GMV and these two views.

### 3.6 Night store cost

The model builds the complete grid first: 16 night-enabled stores x 56 nights = 896 store-nights. Orders are attached afterwards, so a store-night with no orders still carries ₹2,300. None were found in this dataset, but the rule is kept and tested.

```
City CM per night order  = (direct contribution - 2,300 * store-nights in the city) / night orders
Order's allocated cost   = 2,300 / orders in that store-night
Idle cost                = 2,300 for each store-night with no orders, shown on its own line
Hour bands + idle cost   = 896 * 2,300 = 20,60,800
```

| Cost | Treatment |
|---|---|
| Goods margin, delivery fee, rider, packaging | Directly attributable to an order |
| ₹2,300 | Directly attributable to a store-night; **allocated** to orders and hours |

An equal-hours split (₹575 per hour) is shown beside the official view as a sensitivity, because order share hides weak late hours. Neither view shows that closing an hour early would save money.

**Audit trail:** `store_nights.parquet` holds one row per store-night with its order count, direct contribution, ₹2,300 cost, allocated cost and idle cost. A test checks that allocated plus idle cost equals ₹20,60,800 in total and by city.

### 3.7 Experiment

**Unit and denominator:** the assigned user. All 42,000 users count (21,098 free delivery, 20,902 control), including those who never ordered.

| Metric | Role |
|---|---|
| Night orders per assigned user | **Primary** (question 12, "frequency") |
| Night-order incidence: share of assigned users with at least one night order | Secondary. Stands in for "conversion", since there is no visit data |
| Direct contribution per assigned user, **before store costs** | Secondary |
| GMV per night order (AOV) | Secondary, among orderers only |
| Night orders per night customer | Descriptive |

AOV and orders per night customer compare people who chose to order, so they are not clean causal effects. The report says so.

**Randomisation checks:** group sizes, city mix, tenure, and pre-launch orders, GMV and activity, with standardised differences. Known result: ordering at all before launch was 86.8% in free delivery and 85.8% in control (p = 0.002), and average tenure was 253.6 and 256.6 days (p = 0.009). Both standardised differences are about 0.03, which is small. The imbalance is disclosed in the report, dashboard and memo risks.

**Estimates, always shown side by side**

| | Method |
|---|---|
| Unadjusted | Difference in means with a Welch 95% interval; % lift with a 95% bootstrap interval that resamples users |
| Adjusted (robustness) | Linear regression on treatment, city, tenure, pre-launch orders and any pre-launch order, with heteroskedasticity-robust errors |

- Incidence also gets a two-proportion test.
- AOV uses a user-level bootstrap, because one user's orders are not independent.
- Holm correction covers the three secondary metrics.
- Bootstraps use a fixed seed and 5,000 resamples.

**Novelty:** weekly lift with intervals, plus one planned comparison. For each user, take orders in weeks 9 to 12 minus orders in weeks 13 to 16, then compare the groups.

**Honesty note:** we had already seen group averages and weekly lifts when this plan was fixed. It was set before any test of the treatment effect, but it is not a pre-registration, and the report will say so.

**Shared store costs in the comparison**

- Both groups are served by the same stores on the same nights, so the ₹2,300 is a shared cost.
- It is **not** split between groups. Any split would be arbitrary and would look like a causal result.
- If the same stores stay open under either policy, the cost is identical and cancels out of the difference. The comparison therefore uses contribution before store costs.
- The experiment gives no evidence about whether free delivery changes fixed costs, because it never varied store opening.
- A separate **network scenario**, labelled as a projection, asks what the total would be if everyone behaved like one group:

```
network result = contribution per assigned user * 42,000 - 20,60,800
```

This assumes no interference between groups, no capacity limits and unchanged fixed costs.

## 4. System architecture

```
 data/raw (9 files, never modified, hash-checked)
        |
        v
 [clean.py] --------> data quality log + duplicate audit
        |
        v
 [model.py] --------> orders, store_nights, users  (data/processed/*.parquet)
        |
        v
 [metrics.py]  one definition of every metric
        |
   +----+---------------+------------------+
   v                    v                  v
 [answers.py]     [experiment.py]    [forecast.py] [habit.py]
   |  ^                 |                  |
   |  | must match      |                  |
   |  sql/q01..q12      |                  |
   +----------+---------+------------------+
              v
        outputs/*.json, *.csv
              |
      +-------+----------------+
      v                        v
 report (HTML -> PDF)    streamlit_app.py  (dashboard + Ask the Data)
```

**Rule:** the dashboard and chat call `metrics.py`. They never contain their own formulas.

### 4.1 Repository layout

```
README.md                   how to run, links, headline results
requirements.txt            what the live app needs
requirements-dev.txt        adds analysis and test tools
streamlit_app.py            dashboard entry point
nightowl/
  config.py                 dates, costs, city map, hashes
  clean.py                  section 3.1
  model.py                  builds the three tables
  metrics.py                metric definitions
  answers.py                the 12 answers
  experiment.py             section 3.7
  habit.py                  bonus 1
  forecast.py               bonus 2
  chat/spec.py              query spec and validator
  chat/interpret.py         question -> spec
  chat/answer.py            spec -> answer
  report.py                 report and memo from outputs
  pipeline.py               runs everything in order
app_pages/                  one file per dashboard page
sql/q01.sql ... q12.sql     the query beside each answer
scripts/fetch_data.py       downloads the dataset, checks hashes
data/processed/             small tables the live app reads
outputs/                    answers, experiment results, forecast, report
docs/                       design, methodology, AI log, walkthrough notes
tests/
```

Raw data stays out of Git because it is 37 MB and publicly downloadable. `fetch_data.py` retrieves it and checks the hashes. Processed tables are committed because the live app needs them.

### 4.2 Tables

| Table | One row per | Rows | Main columns |
|---|---|---|---|
| `orders` | Clean delivered order | 316,981 | order, customer, store, city, group, IST time, week, hour, hour band, night flag, since-launch flag, GMV, discount, fee, on-time flag, refund amount, net revenue, rider cost, direct contribution, allocated store cost |
| `store_nights` | Night-enabled store and night | 896 | store, city, date, week, orders, direct contribution, store cost, allocated cost, idle cost |
| `users` | Assigned user | 42,000 | group, city, tenure, pre-launch orders and GMV, night and day orders since launch, night orders by week, night contribution |
| `duplicate_audit` | Repeated order ID | 3,702 | both raw versions, what differed, which was kept |
| `dq_log` | Cleaning issue | one per issue | issue, rows affected, fix, rows before and after |

## 5. Analytical pipeline

`python -m nightowl.pipeline` runs every stage. It fails loudly instead of publishing partial results.

### 5.1 Stages

| Stage | Input | Output | Stops if |
|---|---|---|---|
| Fetch | Dataset link | `data/raw` | A hash differs |
| Clean | Raw files | Clean rows, DQ log, duplicate audit | Unknown city, bad timestamp, conflicting duplicate, refund with no parent |
| Model | Clean rows, costs | Three tables | Any reconciliation in 5.3 fails |
| Answers | Tables | `answers.csv`, `answers.json` | Python and SQL differ |
| Experiment | `users`, `orders` | `experiment.json` | Group sizes are not 21,098 and 20,902 |
| Bonus | Tables | `habit.json`, `forecast.csv` | Backtest is missing |
| Report | All outputs | HTML and PDF | A referenced number is missing |

### 5.2 Data quality log (M1)

| Issue | Raw rows affected | Fix |
|---|---|---|
| Repeated order IDs | 3,702 extra (1,133 identical, 2,569 differ in form) | Standardise, check, keep one |
| UTC timestamps | 102,224 | Convert to IST |
| City spellings | 102,359, in 9 variants | Map to 4 names |
| Test orders | 917 | Remove |
| Refund rows | 10,128 | Attach to the original order |
| Cancelled orders | 8,793 | Exclude from delivered metrics |
| Refund stamped 6 hours after its order | All refunds | Use the original order's time |

These counts overlap, because one row can have several issues. The log therefore also shows a step-by-step waterfall:

| Step | Rows left |
|---|---|
| Raw rows | 340,249 |
| After removing 3,702 duplicates | 336,547 |
| After removing 900 remaining test orders | 335,647 |
| After moving 10,005 refunds onto their orders | 325,642 |
| After excluding 8,661 cancelled orders | **316,981** |

### 5.3 Reconciliations

- The row waterfall adds up exactly.
- GMV by city, week and hour band each sum to total GMV.
- Allocated plus idle store cost equals ₹20,60,800.
- Refunds attached equal refunds removed as rows, in count and value.
- Group totals across `users` equal night orders in `orders`.

## 6. Technology and dependencies

Python 3.13.2 is already installed. Everything below goes into a project virtual environment (`.venv`), leaving the global install untouched. Versions are the latest published on 23 December 2026, except pyarrow. Their stated requirements are compatible, but this must be confirmed at install.

**Live app: `requirements.txt`**

| Package | Version | Why it is needed |
|---|---|---|
| streamlit | 1.69.0 | Dashboard, filters, chat interface and free public hosting |
| pandas | 3.1.2 | Core data handling |
| numpy | 2.5.5 | Numerical work underneath the metrics |
| plotly | 7.2.0 | Interactive charts with click selection for drill-down |
| pyarrow | 26.x | Reads Parquet. Streamlit 1.69.0 requires a version below 27 |

**Analysis and testing: `requirements-dev.txt`**

| Package | Version | Why it is needed |
|---|---|---|
| duckdb | 2.0.1 | Runs the 12 SQL answer queries |
| scipy | 1.18.1 | Welch, chi-square and proportion tests |
| statsmodels | 0.15.0 | Adjusted regression with robust errors, and Holm correction |
| jinja2 | latest 3.x | Fills report templates from output files |
| pytest | 9.2.0 | Tests |
| pytest-cov | 7.1.0 | Coverage |
| ruff | 0.17.8 | Linting and formatting |

**Optional:** `anthropic` 2.25.0, only if the AI version of the chat is approved (section 10).

**Considered and left out:** Prophet and scikit-learn (too heavy for 56 nights of data), LangChain (one model call does not need a framework), dbt and Docker (more to explain, no scoring benefit).

The PDF is printed by the Edge or Chrome browser already on this machine, so no PDF package is needed.

## 7. Requirements traceability

**M** = mandatory. **B** = bonus.

### 7.1 The 12 official questions (M3)

Each has a Python function in `answers.py` and a query in `sql/`. The reference values below are preliminary. Two separate implementations (pandas and SQL) agreed on every one. They become regression checks, not proof that the interpretation matches the answer key.

"Since launch" applies to every question except 1, 10 and 11.

| Q | Calculation | Query | Reference value |
|---|---|---|---|
| 1 | Clean delivered orders, 16 weeks | `q01.sql` | 316,981 |
| 2 | GMV minus refunds by city | `q02.sql` | Bengaluru ₹3,21,23,771.74; Mumbai ₹2,91,64,027.49; Gurugram ₹1,70,17,372.66; Hyderabad ₹1,68,15,852.52 |
| 3 | Night orders / all orders | `q03.sql` | 16.89% |
| 4 | GMV / orders | `q04.sql` | Night ₹475.08; day ₹575.30 |
| 5 | Delivered minutes <= promised minutes | `q05.sql` | Night 80.31%; day 66.58% |
| 6 | Contribution margin per order | `q06.sql` | Night -₹21.52; day ₹97.17 before store costs |
| 7 | Lowest margin per night order | `q07.sql` | Hyderabad, -₹52.14 (Gurugram -₹50.65) |
| 8 | Customers with 2+ night orders / with 1+ | `q08.sql` | 85.72% of 8,968 |
| 9 | Refund amount / GMV, by original order | `q09.sql` | Night 2.72%; day 1.81% |
| 10 | Raw rows minus distinct order IDs | `q10.sql` | 3,702 |
| 11 | Raw rows ending in `Z` | `q11.sql` | 102,224 |
| 12 | Night orders / all assigned users | `q12.sql` | Free 0.7467; control 0.6501; lift +14.85% |

**Acceptance for all 12**

- Python and SQL agree to within 0.000001.
- `answers.csv` lists the question as officially worded, the answer, unit, definition, query file and, for questions 6, 9 and 10, the alternative interpretation.
- The report and dashboard show the same rounded value.

### 7.2 Mandatory requirements

| ID | Component | Accepted when |
|---|---|---|
| M1 Data quality | `clean.py`, Data quality page | Every issue in 5.2 has a count, a fix and before/after rows; the waterfall adds up; the duplicate audit has 3,702 rows |
| M2 Unit economics | `metrics.py`, Unit economics page | Margin build-up from GMV to contribution is shown by city **and** hour band; bands plus idle cost equal the total; all three refund views are labelled |
| M3 12 questions | `answers.py`, `sql/`, Answers page | Section 7.1 passes |
| M4 Experiment | `experiment.py`, Experiment page | Randomisation checks, incidence, frequency, AOV and margin all have intervals; unadjusted and adjusted estimates sit side by side; weekly novelty is tested; the imbalance is disclosed |
| M5 Dashboard | `streamlit_app.py`, `app_pages/` | All six metrics respond to all four filters; drill-down works; it opens in a private window with no login |
| M6 CFO memo | `report.py` | One page: one decision, three pieces of evidence, the risks; every number traces to `outputs/` |
| M7 AI judgment | `docs/ai_log.md`, report section | States where AI helped, how it was checked, and one real mistake |

**M6:** the decision is written after the experiment tests run. The current hypothesis is to end free delivery, keep nights where volume can cover ₹2,300 a night, and pause or merge stores elsewhere. It may change.

**M7:** the log starts on day one so entries are real. Candidates so far:

- The AI first proposed the full-refund loss as the lead adjusted figure. Review corrected this, because the data does not prove that loss.
- The AI's first pass checked only group size, city and pre-launch order averages, which looked balanced. A wider check found the activity and tenure imbalance.

### 7.3 Bonuses

| ID | Component | Accepted when |
|---|---|---|
| B1 Daytime habit | `habit.py` | A randomised comparison is shown separately from the descriptive one, with intervals and a plain answer |
| B2 Forecast | `forecast.py` | 28 nightly forecasts with ranges, and a backtest against a simple baseline |
| B3 Ask the Data | `nightowl/chat/` | Passes the question set in 10.4 with no API key |

### 7.4 Mandatory and optional

| Mandatory | Bonus | Optional, only if time allows |
|---|---|---|
| M1 to M7, the 12 answers, tests, public repo, live link, report PDF | B1, B2, B3 with built-in rules | AI interpretation in the chat, break-even simulator, automated tests on GitHub |

If time runs short, cut from the right.

## 8. Dashboard

Hosted on Streamlit Community Cloud from the public repo.

### 8.1 Pages

| Page | Content |
|---|---|
| Overview | Six headline metrics, weekly trend, night and day comparison, the decision |
| Unit economics | Margin build-up, city and hour-band views, drill-down, refund and hour-split sensitivities |
| Experiment | Balance checks, effects with intervals, weekly lift, network scenario |
| 12 answers | The answer table with each query |
| Data quality | Issues, waterfall, duplicate audit |
| Forecast | Four-week outlook and backtest |
| Ask the Data | Chat |

```
+------------------------------------------------------------+
| City [All v]  Hour band [All v]  Week [9-16]  Group [All v]|
+---------+---------+--------+-----------+--------+----------+
| Orders  | GMV     | AOV    | Margin/   | Repeat | On-time  |
|         |         |        | order     | rate   | %        |
+---------+---------+--------+-----------+--------+----------+
| Weekly trend                | Margin by city  (click)      |
+-----------------------------+------------------------------+
| Drill-down:  City > Store > Night > Orders                 |
+------------------------------------------------------------+
```

### 8.2 Behaviour under filters

- **Rates are recalculated** from their numerator and denominator. Averages are never averaged.
- **Repeat rate** is customers with two or more orders in the selection, divided by customers with at least one. It falls as the week range narrows, and the page says so. The official 85.72% appears with night hours, weeks 9 to 16 and all groups selected.
- **Hour band selected:** store cost is labelled "allocated by order share". Idle cost stays on its own line.
- **Experiment group selected:** margin switches to **contribution before store costs**, with a note explaining why shared costs are not split.
- **Pre-launch weeks:** shown as day only, because there was no night service.
- **Day margin** always carries "before store costs".
- **Empty selection:** shows "no orders match", not zero or an error.

### 8.3 Performance and availability

- Hosting guarantees about 690 MB of memory. The app loads one compact orders table with only the columns it needs, cached once.
- **Apps sleep after 12 hours without visitors.** Any visitor can wake one with a button, but a reviewer might not expect that. We will open the link daily through the evaluation period and mention it in the README.

## 9. Bonus analyses

### 9.1 B1: do night users order more during the day?

1. **Randomised:** compare day orders per assigned user since launch between groups. This is the only causal evidence. It shows the effect of *offering free night delivery*, not of ordering at night.
2. **Descriptive:** compare the change in day orders before and after launch for night customers and others. Night customers chose themselves, so this may reflect who they are.

If the two disagree, the report leads with the first.

### 9.2 B2: four-week night demand forecast

- **Period:** 23 November to 20 December 2026, the 28 nights after the data ends.
- **Method:** recent average level multiplied by a day-of-week pattern, forecast separately for the two groups because their trends differ, then combined.
- **Why so simple:** there are 56 nights, which is too few for yearly seasonality or a complex model.
- **Backtest:** repeatedly forecast later weeks from earlier ones and compare with "same as last week". In a first test on total orders, the average error was 2.7% to 3.6%, against 3.8% to 4.7% for the baseline.
- **Ranges:** 80% and 95%, from backtest errors. They widen with distance and are approximate, since there are few test periods.
- **Scenarios:** current policy, and a fee for everyone based on control behaviour.
- **Limitations:** no customer in the data signed up after 3 August 2026, so growth from new customers is not modelled. Festivals and weather are not modelled either.
- **If the model does not beat the baseline**, we publish the baseline.

## 10. Ask the Data

### 10.1 Principle

The chat never writes or runs SQL and never calculates. It turns a question into a small, checked request, and `metrics.py` produces the number. The chat therefore cannot disagree with the dashboard.

```
question -> interpret -> query spec -> validate -> metrics.py -> answer + definition
                                          |
                                          +-> not supported: say so, suggest questions
```

### 10.2 Query spec

| Field | Allowed values |
|---|---|
| Metric | Orders, GMV, net GMV, AOV, margin per order, contribution per assigned user, night orders per assigned user, repeat rate, on-time %, refund rate, night share, incidence, duplicates removed, UTC rows |
| Group by | None, city, hour band, week, night/day, experiment group (up to two) |
| Filters | City, hour band, weeks, night/day, experiment group |
| Period | Since launch (default), all 16 weeks |

Anything outside these lists is rejected. Each answer shows the number, how the question was understood, the definition and the number of orders behind it.

### 10.3 Two ways to interpret a question

| | Built-in rules (default) | AI interpretation (optional) |
|---|---|---|
| How | Keywords and synonyms, plus suggested questions | One Claude call returning the same query spec through structured outputs |
| Needs a key or money | No | Yes |
| If it fails | Suggests supported questions | Falls back to the rules |

If AI interpretation is approved:

- **Model:** Claude Opus 5.6 by default, at low effort. It is priced at $4 per million input tokens and $20 per million output tokens. A cheaper model is possible if preferred. Opus 5.6 requires 30-day data retention by Anthropic.
- **Data sent:** only the question and the list of allowed fields. Never order or customer rows.
- **Key:** stored in Streamlit's secrets, never in the repo, with a monthly spending limit on the account.
- **Limits:** 300 characters per question, 10 questions per session, a short timeout.
- **Safety:** the reply passes the same validator, so a manipulative question can at worst produce a valid but irrelevant metric. Refused, cut-off or schema-failed replies are discarded and the rules take over.

### 10.4 Acceptance

A fixed set of 30 questions: the 12 official ones, 10 rephrasings, 4 the data cannot answer (such as "are days profitable after rent?") and 4 attempts to misuse it.

- All 12 official questions return the official answer.
- All 8 unanswerable or misuse questions are declined.
- At least 8 of 10 rephrasings are understood, and none returns a wrong metric without showing how it was interpreted.

## 11. Agent responsibilities

ECC agents help with the build. They are not part of the live product, and the chat is a single step, not an autonomous agent.

| Role | Responsible for | May not |
|---|---|---|
| **You** | Approving definitions, conclusions, the memo, installs and publishing | |
| Claude (main session) | Implementation, documents, daily explanation | Change an approved definition without asking |
| `ecc:planner` | Task plan after this design is approved | Write code |
| `ecc:tdd-guide` | Tests written before each module | Change reference values to make a test pass |
| `ecc:python-reviewer` | Review of each Python module | Merge its own changes |
| `ecc:database-reviewer` | Review of the 12 queries | Redefine a metric |
| `ecc:mle-reviewer` | Review of experiment and forecast method | Change the approved statistical plan |
| `ecc:security-reviewer` | Chat inputs, secrets, public repo check | Publish anything |
| `ecc:e2e-runner` | Checks on the live link | Submit the project |

Agent findings are checked against the data before being accepted. Anything they get wrong goes into the AI log.

## 12. Testing

| Level | What it checks |
|---|---|
| Unit | Each cleaning rule, metric and boundary, on a tiny hand-made dataset with answers worked out by hand |
| Cross-check | Python and SQL agree on all 12 questions |
| Reconciliation | Section 5.3 on the real data |
| Regression | Reference values in 7.1 on the real data |
| Statistics | No effect in simulated data gives about 5% false alarms; a planted effect is recovered |
| Dashboard | Streamlit's test tool loads every page; default figures match `answers.json`; filters change them correctly |
| Chat | The 30-question set |
| Live | Private window, every filter, every page |

The hand-made dataset includes cases the real data lacks: a store-night with no orders, a conflicting duplicate, an order at exactly 04:00:00, one at exactly 23 November 00:00:00, and a refund with no parent.

Target: at least 80% coverage of `nightowl/`. Simulations are kept small enough for the suite to finish in about a minute, or are split and run in parallel.

## 13. Delivery plan

The rules ask for commits across the five days. We commit real progress each day and never backdate.

| Date | Work | Done when |
|---|---|---|
| Wed 23 Dec | Design approval, repo and environment, cleaning | M1 passes |
| Thu 24 Dec | Model, metrics, 12 answers | M2 and M3 pass |
| Fri 25 Dec | Experiment, first dashboard deployed | M4 passes, link is live |
| Sat 26 Dec | Finish dashboard, B1 to B3, report draft | M5 passes, bonuses run |
| Sun 27 Dec | Memo, AI section, reviews, walkthrough practice | Submitted by early evening |

Deploying on Friday leaves time to fix hosting problems. Submitted links lock, so submission is the last step and is yours to make.

**Walkthrough preparation:** `docs/walkthrough.md` will explain each module in plain language, with practice questions on the three announced topics.

## 14. Risks

| Risk | Response |
|---|---|
| Our interpretation differs from the answer key | Show the official-definition answer first, with the alternative beside it for questions 6, 9 and 10 |
| Pre-launch imbalance biases the effect | Disclose it and show adjusted estimates beside unadjusted ones |
| Groups share stores and riders, so may affect each other | State it as a limitation; the data cannot rule it out |
| Free delivery's effect fades, so the eight-week average misleads | Report weekly lift beside the headline |
| New major package versions behave unexpectedly | Pin versions; the reference values catch changes |
| Live app is asleep or over its limits | Compact tables, daily visits, screenshots in the report |
| Scope is too large for the time | Cut optional items first, then bonuses, never mandatory work |
| Secrets reach the public repo | No key is needed by default; scan before every push |

## 15. Decisions needed from you

| # | Decision | Default if you agree |
|---|---|---|
| 1 | Approve this design | |
| 2 | Install the packages in section 6 into `.venv` | Yes, excluding `anthropic` |
| 3 | Initialise Git and create a public GitHub repo under your account | Local Git now; you create or authorise the public repo |
| 4 | Chat interpretation | Built-in rules only, no key or cost |
| 5 | Report format | PDF in the repo |
