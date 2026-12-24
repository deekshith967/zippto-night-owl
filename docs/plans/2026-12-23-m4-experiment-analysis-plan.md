# M4 Plan: The Experiment

**Status:** written 23 December 2026, revised 24 December at the owner's request (end of Part 16), and approved by the owner on 24 December (D19). Results are in the [readout](../reports/2026-12-24-m4-experiment-readout.md).

**Goal:** measure what free night delivery did to customers' orders and to contribution, compared with the ₹25 fee, and say how sure we can be.

**Method:** section 3.7 of the [design](../design/2026-12-23-night-owl-design.md), approved on 23 December. Part 12 lists every addition to it. Python calculates; SQL rebuilds the user table and the group figures separately.

**In scope:** randomisation checks, effects with intervals and tests, weekly effects and novelty, the economics of the fee, one network projection (a what-if that assumes no interference between groups, enough store and rider capacity, and unchanged fixed costs), and a written readout.

**Out of scope:** dashboard (M5), memo (M6), the daytime habit test B1, forecast B2, results by city, publication. M1 to M3 results do not change.

## Part 1. The question

| | |
|---|---|
| Free delivery | 21,098 users who paid ₹0 for night delivery |
| Control | 20,902 users who paid ₹25 |
| Same for both | ₹15 by day, the same stores, and the choice to order at night |
| Period | 28 September to 22 November 2026: 56 nights, weeks 9 to 16 |
| Unit | The assigned user. Never the order |

The experiment tests **the price of night delivery**. Everyone could order at night, so it says nothing about whether launching night delivery was a good idea.

**What had been seen when this plan was written.** Group averages for night orders, the 14.85% lift and weekly lifts were already known. No interval or test of a treatment effect had been calculated. For this plan only three things were examined: data from before launch, totals of both groups together, and randomly shuffled groups. The revision of 24 December used data from before launch, already known totals of both groups together, and made-up data. The readout will say this is **not a pre-registration**.

## Part 2. What each metric means

Every effect is *free delivery minus control*. "Assigned users" means all 42,000, including those who never ordered. All outcomes run from launch to the end of the data.

| Metric | Role | Estimand | Divided by | How to read it |
|---|---|---|---|---|
| Night orders per user (frequency) | **Primary** | Average change in night orders per user from being offered free delivery | Assigned users | Causal |
| Ordered at night at least once (incidence) | Secondary | Change in the share of users who ever order at night | Assigned users | Causal. Stands in for "conversion", because there is no visit data |
| Night contribution per user, before store costs | Secondary | Change in rupees earned per user from night orders | Assigned users | Causal. The business result |
| GMV per night order (AOV) | Secondary | Difference in order value among orders that were placed | Night orders | **Descriptive.** The fee may change who orders, so the two sets of orders are not alike |
| Night orders per night customer | Descriptive | Difference among those who ordered | Night customers | Descriptive, same reason |
| Contribution per user from all orders, day and night | Supporting | Change in total rupees earned per user | Assigned users | Causal. Catches orders that only moved from day to night |
| Night contribution per user after 22% and after 100% of refunds | Supporting | The business result if refunds are counted | Assigned users | Causal. The two refund views from M2 |
| Night orders placed per user, cancelled ones included | Supporting | The primary effect if cancelled orders were kept | Assigned users | Causal. Shows whether leaving out cancelled orders changes the answer |

Night, contribution and the refund views are defined exactly as in M2. The ₹2,300 store cost is not split between the groups: both used the same stores on the same nights, so it cancels out.

**Missing data and exclusions**

- `customers.csv` and `experiment_assignment.csv` each list the same 42,000 customers once, with no blank cell. No user is left out.
- Everyone was assigned on 28 September and had signed up by 3 August, so all have a full eight weeks of history.
- A user with no orders counts as 0, not as missing. 5,756 users had no order before launch.
- Orders follow the M1 rules: cancelled orders, test orders and second copies are out. Cancellation happens after assignment, so the row for orders placed shows whether this choice matters. Cancelled orders *per user* would not: more orders bring more cancellations, even at the same rate.
- No outlier is trimmed. The most night orders by one user is withheld.

## Part 3. Were the groups alike before launch?

| Check | Method |
|---|---|
| Group sizes | Chi-square test against an equal split |
| City mix | Chi-square test, and a standardised difference for each city |
| Tenure, orders, GMV, and any order at all, all before launch | Standardised difference and Welch test |
| Everything together | Regression of the group on all baseline variables of Part 5, then one joint test of all of them. The HC2 robust version is the one we report, with the classic F test beside it |

Standardised difference = difference in means ÷ √(average of the two variances). The numeric rows also get the Welch interval of the difference. Below 0.1 is commonly treated as small. It is reported beside the p-value, because with 42,000 users even a trivial gap can be significant.

Pre-launch figures, already calculated:

| | Free | Control | Standardised difference | p |
|---|---:|---:|---:|---:|
| Users | 21,098 | 20,902 | | 0.339 |
| City mix | | | | 0.492 |
| Tenure at launch, days | 253.62 | 256.57 | -0.026 | 0.009 |
| Any pre-launch order | 86.82% | 85.77% | +0.031 | 0.002 |
| Pre-launch orders per user | 3.408 | 3.414 | -0.002 | 0.826 |
| Pre-launch GMV per user | ₹1,961.78 | ₹1,972.91 | -0.006 | 0.534 |
| All together, HC2 robust joint test | | | | **0.001** |

**The joint test in full**

| | HC2 robust joint test (reported) | Classic F test (beside it) |
|---|---|---|
| Statistic | F = 3.7456 | F = 3.7446 |
| Degrees of freedom | 6 and 41,993 | 6 and 41,993 |
| p-value, unrounded | 0.0009953664 | 0.0009978675 |
| Spread of the errors | May differ from user to user | Assumed equal for all users |

- **Degrees of freedom:** 6 is the number of baseline terms tested: three for the four cities, then tenure, pre-launch orders, and any pre-launch order. 41,993 is 42,000 users minus 7 coefficients.
- **They are two different tests.** Both ask whether the baseline variables, taken together, predict the group. The HC2 version is a Wald test that uses the robust errors of Part 5; the classic one compares explained with unexplained variation. They nearly agree because the groups are almost the same size, which keeps the spread almost equal. They use the same data, so the second does not confirm the first.
- **"Unrounded" does not mean an exact test.** Both p-values come from the F distribution, a very good approximation at this size.
- Each statistic was calculated with statsmodels and again from the matrix formula. They matched.
- The signal comes mainly from any pre-launch order and tenure. A wider version tried while preparing this plan, adding pre-launch GMV and orders in the last four weeks before launch, gave p = 0.0004. The version above is the one we report, because it uses exactly the variables of the adjusted model.

**What p = 0.001 means.** It shows that we observed a baseline imbalance: a fair draw would give a joint gap at least this large only about once in 1,000 times. **It does not prove that randomisation failed.** Unlikely draws do happen, and the test cannot tell one from a small flaw in how users were assigned. Nor does it say that the gaps are large: the baseline variables explain only 0.05% of who was in which group.

**How we will report this.** The readout gives both versions of the test with the statistic, degrees of freedom and p-value, and the meaning above. The imbalance is disclosed in the readout, the dashboard and the memo. Two facts limit the harm: pre-launch orders and GMV per user are almost equal, and all the baseline variables together explain about 0.02% of the variation in night orders. The adjusted estimate shows how much the gaps matter. A flaw in something we cannot see would remain.

## Part 4. Estimates, intervals and tests

| Metric | Unadjusted effect and 95% interval | % lift and 95% interval | Test |
|---|---|---|---|
| Night orders per user | Difference in means, Welch | Bootstrap | Welch |
| Incidence | Difference in shares, Welch | Bootstrap | Two-proportion z |
| Contribution per user, all versions | Difference in means, Welch | Bootstrap | Welch, for the secondary metric only |
| AOV | Difference, **regression of order GMV on group, errors clustered by user (primary)**. Bootstrap interval beside it | Bootstrap | The same clustered regression |
| Orders per night customer | Difference, bootstrap | Bootstrap | None |
| Night orders placed per user | Difference in means, Welch | Bootstrap | None |

**Why these**

- **Welch** compares two averages without assuming equal spread. Each user is one observation, which matches how users were assigned. With about 21,000 users a side, the average is close to normal even though most users have 0 orders.
- **Bootstrap** suits a ratio, such as a % lift. It draws 21,098 free users and 20,902 control users with repeats, 5,000 times, and takes the middle 95%. A user's orders always move together. The seed is fixed, free delivery is drawn first, and users are sorted by ID beforehand, so the order of a file cannot change the result. Every measure uses the same draws.
- **Clustering by user** is needed for AOV, because one user's orders are not independent.

**Which interval leads for AOV: the user-clustered regression.** Both methods estimate the same difference in GMV per night order. They get its uncertainty in different ways, so they need not agree. Both were tested on **made-up data**, where the true answer is known: order values skewed to the right, orders per user very unequal, a user's orders alike, and frequent users spending more. **Where the settings come from:** no real data is read. A, B and D use round numbers chosen by hand to resemble combined totals of both groups: 21,000 users a side, 21% of them ordering, about 3 orders each, and order values that vary by about half of their average. C, E and F are invented stress tests, except that C uses the experiment's real group sizes. The money scale is arbitrary and cannot change coverage. The assumed likeness of a user's orders is deliberately strong. Before launch, clustering made no difference to the standard error, so the last column shows what clustering protects against, not what to expect here.

Each case was repeated 3,008 times, each time on a new, independent made-up dataset. Inside each repetition the bootstrap used 999 resamples of that dataset's users; the real run uses 5,000. Coverage is the share of the 3,008 repetitions whose interval held the true difference. Each cell shows two separate runs, seed 2026 then seed 4711:

| Made-up case | Clustered covers the truth | Bootstrap covers the truth | Orders treated as independent |
|---|---:|---:|---:|
| A. Realistic, no difference | 95.2%, 94.5% | 95.0%, 94.4% | 85.1%, 84.4% |
| B. Realistic, AOV 3% lower in free | 94.9%, 95.1% | 94.4%, 94.8% | 85.1%, 84.7% |
| C. Full size, very skewed, a few users with up to 60 orders | 95.2%, 95.0% | 95.0%, 94.6% | 46.4%, 45.3% |
| D. As A, but 300 users a side | 95.2%, 94.9% | 94.7%, 94.7% | 85.7%, 85.6% |
| E. As C, but 300 users a side | 94.4%, 92.5% | 93.1%, 91.1% | 46.6%, 46.2% |
| F. As C, but 300 free and 1,500 control users | 88.2%, 88.4% | 87.1%, 87.4% | 45.2%, 44.1% |

The target is 95%. For a single figure, about 0.8 points either way is chance. No interval was undefined in any repetition.

**Evidence.** The [script](../../validation/aov_cases.py) for all six cases and its [results](../../validation/aov_cases.json) are kept in `validation/`, with every seed and setting.

**How this differs from the first simulation.** The method was chosen from a first simulation whose cases A, B and D used the combined count of real users at each number of night orders. Those counts are not kept in the project, so A, B and D were made again with the round settings above. The first simulation gave, for the same two seeds, A 95.7% and 94.9% (clustered), 95.5% and 94.5% (bootstrap); B 94.6% and 95.4%, 94.6% and 95.2%. C, E and F gave the same figures both times.

**What this evidence is.** It is a sensitivity and reproducibility check of a choice already made. It is not independent confirmation, and the rule was not pre-registered. The order of events:

1. **Before the first simulation,** a qualitative rule was written: take the method closer to 95% in the realistic cases (A and B); if the two are "within simulation error of each other", take the clustered regression, because Holm's p-value comes from it. No number was set. The only record of this is a comment in the first script, which is not in the project.
2. **The first simulation** (seed 2026) was run, and the clustered regression was chosen. Seed 4711 was run later, during the ECC review.
3. **After those results had been seen,** "within simulation error" was given a number: less than 0.8 points apart in A and in B, on both seeds. The 0.8 is roughly how far one coverage figure moves by chance over 3,008 repetitions, but it was not specified in advance.
4. **A, B and D were then made again** with round settings, also picked after the first results, and the same seeds, to check the choice.

**Case E falls short of 95%.** Its two runs differed by more than chance usually gives, so eight more seeds were run. Over all ten (30,080 repetitions) the regression covered the truth 93.1% of the time and the bootstrap 91.9%. The first run's 94.4% was on the lucky side. With few customers and extreme skew, both methods fall short. No interval was undefined in any repetition. The ten-seed run has its own [script](../../validation/aov_case_e.py) and [results](../../validation/aov_case_e.json). Its settings are invented and its money scale is an arbitrary 500. An earlier version used ₹475.08, the real average order value of both groups together; changing it left every count the same.

- **The choice.** The user-clustered regression is the proposed primary interval. In the recreated A and B, the two methods' coverage was at most 0.43 points apart on either seed (13 repetitions of 3,008), so the simulation gives no reason to change it. Where only one method held the truth, it was the regression 64 times and the bootstrap 32 times, out of 12,032 repetitions; this is reported, not used to choose. What decides is that the regression also gives the p-value that Holm needs, so AOV's main interval and p-value agree before Holm's correction: p is below 0.05 exactly when the interval excludes zero. After it, the interval can exclude zero while the result is not confirmed (Part 7).
- **Why they differ.** The bootstrap's interval can be lopsided when values are skewed, while the regression's is symmetric. With few users who ordered (case E), the bootstrap was about 4% narrower and covered less. The regression's small-sample correction explains only part of that.
- **How much they differ.** With the 999 draws used in these runs, the larger gap at either end was typically 2.3% of the width in A and B, and 4.4% in E, where one run in 12 passed 10%. In A and B they disagreed about whether zero was inside in fewer than 1 run in 100. All of this is for 999 draws. The effect of using more draws on the gap has not been established by a saved, reproducible experiment, so the plan makes no claim about it.
- **On the real data,** both are shown, the regression decides the conclusion, and nothing is adjusted to bring them together. If exactly one of the two excludes zero, `methods_disagree` is set, and the readout, dashboard and memo add: "AOV is borderline: the two methods disagree."
- **Neither method is safe with few customers, extreme skew and unequal groups** (case F). Our groups are almost equal, and 8,968 users ordered at night.

**Small-sample details.** Welch uses its own degrees of freedom. Regressions use t rather than normal intervals (`use_t=True`; the statsmodels default is normal). Clustered errors keep the standard small-sample correction. A group's own average, used in the projection, gets a one-sample t interval.

**When a figure is left empty.** A % lift needs a control value above zero: with -55 in control and 25 in free, the formula gives -146% for what is a gain. So the lift is empty if the control value is zero or less, and its interval is empty if that happens in any draw. For AOV and orders per night customer, the difference is empty if a group has no orders, and the bootstrap interval is empty if any draw has none. The clustered AOV interval is empty if a group has fewer than two users who ordered. An adjusted estimate, and both joint tests, are empty if the baseline variables repeat each other. statsmodels returns numbers in these cases, so `regress` and `joint_test` check first. They return empty results if baseline variables repeat each other, a group has fewer than two clusters, or a standard error is not finite. The run does not stop for this, because small examples need it, but a real-data test requires every figure to be present.

**Several tests.** The primary metric is tested first, at 5%. The three secondary metrics count as confirmed only if the primary is significant, and then with Holm's correction. Together this keeps the chance of any false claim at 5%. Supporting figures, weekly figures and orders per night customer get intervals but no claim of significance. AOV is read as descriptive but, as a secondary metric, takes part in Holm. Intervals are ordinary 95% intervals, not widened for several tests, and the readout says so.

**Smallest effect we could reliably detect** (80% power, 5% test), from the spread of both groups together:

| Night orders per user | Incidence | Contribution per user | AOV | Fade in orders (Part 6) |
|---:|---:|---:|---:|---:|
| 0.042 (6.1%) | 1.1 points (5.2%) | ₹2.40 (7.1%) | ₹7.4 (1.6%) | 0.023 per user |

At Holm's strictest step the three secondary figures become 1.3 points, ₹2.8 and ₹8.6.

**False alarms.** With the real outcomes and groups shuffled at random 40,000 times, a 5% test fired 5.1% of the time for the primary metric, 5.0% for incidence, 5.1% for contribution and 5.0% for the fade. The methods suit this data.

## Part 5. Adjusted estimates

```
outcome = a + effect * free + city + tenure + pre-launch orders + any pre-launch order + error
```

- Ordinary least squares, one row for each user. City is a category; Bengaluru is the base.
- Standard errors are HC2, which allow uneven spread. With no baseline variables, HC2 gives exactly the Welch standard error, so the two columns are comparable. This was checked, and will be a test.
- AOV uses one row for each night order, with errors clustered by user, the same method as its unadjusted interval. It stays descriptive.
- Every metric in Part 2 gets an adjusted estimate except orders per night customer, which is context only.
- **Only facts fixed before launch may enter.** Day orders since launch, delivery times or order values could themselves be changed by the fee, so adjusting for them would hide part of the effect. The list of variables is one constant in the code, and a test proves that orders after launch cannot change them.
- Pre-launch GMV is checked for balance but stays out of the model, as approved, because it repeats pre-launch orders.

**Which one leads.** The unadjusted estimate leads, with the adjusted one beside it. We expect them to be close, and little gain in precision, because the baseline explains so little. If they differ in sign, or only one interval includes zero, the readout calls that metric unsettled.

## Part 6. Weekly effects and novelty

**Each week, 9 to 16:** night orders per assigned user in each group, the difference (Welch), and the lift (bootstrap). These eight intervals show the pattern. No single week is called significant.

**One planned test of a fade.** For each user, take orders in weeks 9 to 12 minus orders in weeks 13 to 16, then compare the groups with Welch. Above zero means that the effect shrank.

**Beside it, supporting only:** the % lift in weeks 9 to 12 minus the % lift in weeks 13 to 16, with a bootstrap interval. The planned test in orders per user leads. If the two disagree, the readout says so. Night orders fell overall, from 3,946 in week 9 to 3,538 in week 16. If the % lift held steady, the difference in orders would still shrink a little.

**How strong this test is.** It can reliably detect a fade of 0.023 orders per user, or 6.6 points of lift. The known gap between the groups averages 0.048 orders per user in each half. So only a fade of about half or more would be found reliably. A fade of a third would be missed about half the time. Eight weeks cannot show habit.

**Wording if the test is not significant.** Exactly this sentence, with the interval beside it:

> No fade was shown by this test.

It is never turned into "there was no novelty effect", or "the effect is lasting". The test can miss a real fade, so a result that is not significant is not evidence that there was none.

## Part 7. What it means for the business

**1. Where the change in contribution comes from.** This is arithmetic on the group averages:

```
extra orders = (free orders per user - control orders per user) * control contribution per order
each order   = free orders per user * (free contribution per order - control contribution per order)
total        = extra orders + each order = the effect on contribution per user
```

**2. Break-even lift:** the lift at which free delivery would have earned as much per user as control.

```
break-even lift = control contribution per order / free contribution per order - 1
```

It assumes contribution per order stays as observed. It is empty if an order in either group earns nothing or loses money. The observed lift is shown beside it.

**3. Network projection.** A what-if, not a result of the experiment. These assumptions stand directly beside the figures wherever they appear:

> "Projection, not a measured effect. It assumes no interference between the groups, enough store and rider capacity for the orders, and unchanged fixed costs."

```
night contribution per assigned user * 42,000 - 20,60,800
```

One line for each group, over the eight weeks, with the 95% interval of the group's own average. That interval covers chance only, not the risk that an assumption is wrong.

| | Causal treatment effect | Network projection |
|---|---|---|
| Question | What did free delivery change, per assigned user? | What might the whole network have earned from night orders if all 42,000 users had one fee? |
| Comes from | Comparing the two randomised groups | Multiplying one group's average by 42,000, then taking off ₹20,60,800 |
| No interference between groups | Needed | Needed |
| Enough store and rider capacity | Not needed: both groups were served as things were | **Needed:** if everyone had free delivery there would be a different number of orders to serve |
| Unchanged fixed costs | Not needed: they cancel out | **Needed** |
| Where it is shown | The table of effects | Its own table, never among the effects |

The two projection intervals must not be compared by overlap. The gap between the two lines is the effect per user × 42,000, with the effect's own interval scaled the same way. That scaled figure is also a projection and carries the same assumptions.

**Where it may appear:** `experiment.json`, the readout, and later the dashboard and the memo. The sentence is one constant in the code and is stored in every projection row, so the figures cannot be read without it. In a chart it goes in the subtitle, not in a tooltip or footnote. If there is no room for the sentence, the projection is left out.

The break-even lift is indicative, because it has no interval. The interval on contribution per user carries the uncertainty.

**Statistical and business significance are separate questions.** A lift can be real and still lose money. The readout answers each in its own sentence.

**What decides the money sentence.** Night contribution per user, tested as a secondary metric. Contribution from all orders is then used as a cross-check:

- If its interval lies wholly on the **opposite** side of zero, the overall result is "not settled", and no recommendation rests on the night figure alone.
- If its interval includes zero, the readout adds: "the figure for all orders is too imprecise to confirm or rule out an offset by day".
- If it agrees, the readout says so.

All orders vary much more than night orders. From both groups together, the smallest effect we could reliably detect there is ₹9.0 per user (about ₹7.4 when adjusted, because history before launch does predict day orders), against ₹2.40 at night. Demanding that both be significant would have made "not settled" the likely answer whatever the truth.

**Wording fixed before the results.** It depends on the metric's role, not only on its interval.

| Role | Interval excludes zero | Interval includes zero |
|---|---|---|
| Primary | "Free delivery raised/lowered X by A (95% interval B to C)" | "The data do not show an effect. They fit anything from B to C" |
| Secondary, causal | The same, if the primary is significant **and** Holm agrees. Otherwise "suggestive, not confirmed" | The same as above |
| Supporting, and each week | "Estimated difference A (B to C). Not a test" | The same |
| Descriptive, including AOV | "Among those who ordered, X was higher/lower by A (B to C)". For AOV, add "not confirmed" unless the primary is significant **and** Holm agrees | "Among those who ordered, the data do not show a difference" |
| Planned fade test | "The effect shrank/grew by A orders per user between the two halves (B to C)" | "No fade was shown by this test." |

The network projection has no row here, because it is not a finding. It is introduced with "if all 42,000 users had paid ₹0 (or ₹25)", never with "raised" or "lowered".

- The code applies this table and stores the result as a `conclusion` for each metric and for the fade test: raised or lowered (causal), higher or lower (descriptive), shrank or grew (fade), not shown, suggestive (an interval that excludes zero but is not confirmed, AOV included), unsettled, or estimate only. The outcome of the money rule is stored as `money_result`: agrees, too imprecise, or not settled. The readout, dashboard and memo use it, so they cannot disagree.
- Nothing is ever described as "no effect".
- If the adjusted estimate disagrees (Part 5), "unsettled" replaces the sentence in this table.
- The first paragraph of the readout names the two assumptions behind "raised" and "lowered": that the groups did not affect each other, and that the small baseline imbalance is harmless.

## Part 8. Files

| File | Purpose |
|---|---|
| `nightowl/inference.py` (new) | Statistics only. Knows nothing about orders or files |
| `nightowl/experiment.py` (new) | Builds one row per user, then the result tables |
| `nightowl/experiment_checks.py` (new) | Checks E1 to E7 |
| `sql/checks/experiment.sql` (new) | The user table and group figures again, in SQL |
| `nightowl/metrics.py` (added to) | What is divided by what for each experiment metric, so that measures stay defined in one place |
| `nightowl/pipeline.py` (added to) | The `experiment` command |
| `nightowl/targets.py` (added to) | `EXPERIMENT_TARGETS` |
| `nightowl/answer_checks.py` (small change) | The lines that open DuckDB and load `tables.sql` become a function, used by both. The 12 answers do not change |
| `tests/test_inference.py`, `test_experiment.py`, `test_experiment_checks.py`, `test_experiment_pipeline.py` (new) | Tests |
| `tests/conftest.py`, `test_real_data.py` (added to) | `customers.csv` for the examples; the real run |

```python
# inference.py: arrays and tables in, numbers out
Estimate(difference, standard_error, degrees_of_freedom, low, high, p_value)  # any may be missing
welch(free, control) -> Estimate
mean_interval(values) -> tuple[float, float]
regress(table, outcome, treatment, covariates, cluster=None) -> Estimate      # HC2 (df_resid), or clustered (df_resid_inference: users who ordered - 1)
JointTest(statistic, df_terms, df_residual, p_value)                          # any may be missing
joint_test(table, treatment, covariates, robust) -> JointTest                 # HC2 Wald, or classic F
two_proportion_p(free_count, free_users, control_count, control_users) -> float
chi_square_p(counts, expected=None) -> float
standardised_difference(free, control) -> float
resample_totals(values, draws, rng) -> np.ndarray                             # draws x measures
RatioIntervals(difference_low, difference_high, lift_low, lift_high)          # any may be missing
ratio_intervals(free_num, free_den, control_num, control_den) -> RatioIntervals   # one measure, one value per draw
lift_change_interval(free_draws, control_draws, early, late) -> tuple[float, float]   # early lift minus late lift, draw by draw
holm(p_values) -> list[float]

# experiment.py
COVARIATES = ("city", "tenure_days", "pre_orders", "any_pre_order")
METRICS = (Metric(name, role, causal, method, test, adjusted), ...)   # one line per row of Part 2; ratios come from metrics.py
read_customers(raw_dir) -> pd.DataFrame       # both customer files, with the assignment date
build_users(inputs: Inputs, customers) -> pd.DataFrame
calculate_experiment(users, night_orders, total_store_cost, draws=DRAWS, seed=SEED) -> dict[str, pd.DataFrame]
```

- In `METRICS`, `method` is the interval of the difference: welch, clustered or bootstrap. A metric that is not causal takes the descriptive wording. Holm uses `role`.
- One loop over `METRICS` fills the effects table, as `QUESTIONS` does for the 12 answers. Each other output table has its own short function.
- `resample_totals` gets one table with every measure and week as a column. It counts how often each user was drawn and multiplies. That took 1.5 seconds; picking rows directly took about 11.
- `total_store_cost` is ₹20,60,800, read from M2's night total.
- `_write_answers` in the pipeline becomes a general text writer, used by both commands. `answers.csv` keeps its byte order mark. `_read_report` takes the advice text as an optional argument that defaults to `RUN_ECONOMICS`, so a missing `answers.json` names the right command, while `_read_economics` and its messages stay as they are.
- `build_users` also holds day orders per user. They are checked in E3 and E4 but not reported: the test belongs to B1.

`load_inputs` from M3 already gives the raw rows, groups, orders with costs, and cancelled orders. The cancelled table has no customer, so `build_users` looks it up in the raw rows by order ID, one row for each ID. `model.py` stays as it is. Night orders and lift reuse `metrics.per`.

The shared SQL function keeps today's settings: no temporary files on disk, UTC, the four variables, then `tables.sql`. It is a context manager, so the connection closes even if loading fails, and a test checks that. `run_queries` keeps its name and signature. The other two DuckDB connections (M1 and M2) stay as they are. `experiment.sql` reads `customers.csv` itself, so `tables.sql` does not change either.

> **Changed on 24 December 2026, after M4:** there are now three variables, because `tables.sql` cleans the supplied files itself and no longer reads Python's cleaned file. No M4 result changed. See [DECISIONS.md](../../DECISIONS.md).

**Output:** `outputs/experiment.json`, with grouped figures only, unrounded, the input hash, seed, number of draws and every check.

| Table | One row for each |
|---|---|
| `groups` | Group: users, night orders, night customers, contribution, lowest and highest night fee paid |
| `balance` | Baseline variable or test. Two rows for the joint test, HC2 and classic, each with its statistic, both degrees of freedom and p |
| `effects` | Metric in Part 2: role, causal or descriptive, both group values, denominators, difference, lift, intervals and the method behind each, p, Holm p, and the adjusted difference, interval and p. AOV also has its bootstrap interval. `conclusion` and `methods_disagree` |
| `weekly` | Week 9 to 16 |
| `novelty` | The planned test with its `conclusion` and its sentence, and the change in % lift |
| `economics` | One row: Part 7, items 1 and 2, and `money_result` |
| `projection` | Group, with the assumptions sentence of Part 7 in every row |

**The user table is never saved.** It exists only in memory. The command may create or change one file, `outputs/experiment.json`, whose tables, columns and row counts are fixed in a test. M5 needs grouped totals by experiment group and city, hour or week for its filters. It will build them from `load_inputs`; M4 does not. The smallest group behind any figure is one city in one arm, about 3,700 users.

**Written readout:** `docs/reports/2026-12-24-m4-experiment-readout.md`. It leads with the answer, then the groups, the effects, novelty, the economics, "how this could be wrong", and the disclosure from Part 1.

## Part 9. Checks before anything is written

| # | Check | Passes when |
|---|---|---|
| E1 | Inputs | Raw files and clean orders match the M1 summary. `unit_economics.json` passed, and has the same orders hash and the same 56 nights. `answers.json` passed, and has the same orders hash |
| E2 | Assignment | The two customer files list the same customers once each; all assigned on launch day; all signed up earlier; known cities only |
| E3 | User table | One row per assigned user, nothing missing. Its totals equal M2's night orders, GMV, contribution, refunds, weekly orders, day contribution and cancelled night orders, and both groups' figures in question 12 |
| E4 | Python and SQL, user by user | **Every column** of the user table. Same users; text and counts equal; money within 1 paisa. Only the number of differences is reported, never an ID |
| E5 | Python and SQL, group figures | Counts equal; everything else within 0.000001. Covers every number in the output that is not on the "Python only" list below |
| E6 | IDs | None in the output, searched again after the checks are added |
| E7 | Reference values | Group sizes 21,098 and 20,902; night fee ₹0 and ₹25 on every order; the figures in Part 3; question 12; store cost ₹20,60,800 |

A failed check stops the run and leaves the old file in place, as in M1 to M3.

**What SQL covers.** `experiment.sql` has its own rules for time, night, launch date, week, costs, refunds, cancellation, tenure and city. It adds each source up to one row per customer before joining, keeps users without orders, and counts their orders as 0.

**What SQL does not cover** ("Python only"): interval ends, p-values, the chi-square and joint tests, Holm, the regressions and the bootstrap. DuckDB has no functions for them. The fixed projection sentence is not compared either. So **the headline interval has no SQL check**, only its two parts: the difference and its standard error. For AOV, SQL checks the difference; its clustered standard error has no SQL check. The rest is tested by hand-worked numbers, a second formula, simulation and the separate recalculation below.

Both languages start from the same cleaned orders, so a cleaning mistake would pass E4 and E5. M1's own SQL recount covers that.

> **Changed on 24 December 2026, after M4:** SQL now cleans the orders itself, so this limit no longer holds for the comparison with SQL.

**The comparison is new code.** The M2 helper `cell_differences` must not be used here: it allows ₹0.01 on any column it does not recognise as a ratio, so it would accept a standard error of 0.015 for 0.007, and it prints row labels, which would be customer IDs. E5 follows the M3 rule: counts equal, everything else 0.000001.

**Reference values are passed in**, as in M3, so the command can also run on made-up data. Its tests use a new fixture: the two-week example with some orders before launch, and some users with no night orders. New fixtures are added; existing ones stay unchanged. **The fixture writes `customers.csv` before it runs the M1 cleaning pipeline**, because cleaning records the hash of every raw file it is given and later commands check those hashes. A test confirms that `customers.csv` is in the cleaning summary's list of raw hashes.

**Effect sizes are not in E7 yet**, because they have not been calculated. After the results pass every check, a separate script, sharing no code with the project, calculates the headline figures and their intervals again. It reads the raw files in place, prints totals only and writes no user rows. The readout describes its method, because the script itself is not kept. Only then are they added as reference values, marked "recorded after the first run". The docstring of `targets.py`, which says that all its numbers were calculated before the code existed, is updated to name these exceptions. These reference values guard against later changes and are not evidence that the first run was right.

## Part 10. Results worked out by hand

**Statistics**

| Case | By hand |
|---|---|
| Welch: free 0, 2, 4; control 0, 0, 3 | Difference 1; standard error √(4/3 + 3/3) = 1.5275; 3.92 degrees of freedom; interval -3.2754 to 5.2754; p = 0.5491 |
| Same data, HC2 regression without covariates | Standard error 1.5275 |
| Same data, standardised difference | 1 ÷ √3.5 = 0.5345 |
| Welch, uneven groups: free 0, 2, 4; control 0, 0, 3, 1, 1 | Difference 1; standard error 1.2780 (equal-variance formula: 1.1155); 2.93 degrees of freedom; interval -3.1251 to 5.1251; p = 0.4923 |
| Two proportions: 2 of 3 and 1 of 3 | z = 0.8165; p = 0.4142 |
| Holm: 0.01, 0.04, 0.03 | 0.03, 0.06, 0.06 |
| AOV, clustered. Free: one user with orders of 100 and 200, one with 300. Control: one user with 100, one with 100 and 250 | Averages 200 and 150, difference 50; standard error √((20,000/9 + 5,000/9) × 4/3 × 5/4) = 68.0414; 3 degrees of freedom; interval -166.5380 to 266.5380; p = 0.5157 |
| Joint test: group on city, with free users 1 of 4 in A, 2 of 3 in B and 4 of 5 in C | HC2: F = 1.5 on 2 and 9, p = 0.2740. Classic: F = 1.4211 on 2 and 9, p = 0.2908 |
| Regression: free in cities A, A, B; control in A, B, B; outcome = 2 for free + 10 for city B | Unadjusted -1.3333; adjusted exactly 2 |

**Example C from the M3 plan**, with tenure added. Free: customers 1, 4, 6. Control: 2, 3, 5, 7.

| Customer | 1 | 4 | 6 | 2 | 3 | 5 | 7 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Tenure, days | 60 | 80 | 100 | 60 | 70 | 70 | 60 |
| Pre-launch orders | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| Night orders | 2 | 1 | 0 | 1 | 1 | 1 | 0 |
| Night contribution | 44 | 32 | 0 | 143 | 82 | -5 | 0 |
| All contribution | 44 | 32 | 0 | 168 | 145 | 191 | 0 |

| Measure | Free | Control | Difference |
|---|---:|---:|---:|
| Night orders per user | 1 | 0.75 | 0.25; standard error √(1/3 + 0.25/4) = 0.6292; lift 33.33% |
| Incidence | 2/3 | 3/4 | -0.0833 |
| Night contribution per user | 25.33 | 55 | -29.67 |
| After 25% of refunds; after 100% | 25.33; 25.33 | 27.50; -55 | -2.17; 80.33, with an empty lift |
| All contribution per user | 25.33 | 126 | -100.67 |
| GMV per night order | 153.33 | 346.67 | -193.33 |
| Night orders per night customer | 1.5 | 1 | 0.5 |
| Tenure | 80 | 65 | 15 |

- **AOV, clustered:** difference -193.33; standard error 167.27; 4 degrees of freedom; interval -657.74 to 271.08; p = 0.3121. The bootstrap interval is empty. A test checks that the effects table stores these as AOV's main interval and p-value.
- **Extra orders** 0.25 × 73.33 = 18.33; **each order** 1 × (25.33 − 73.33) = -48; total -29.67.
- **Break-even lift** 73.33 ÷ 25.33 − 1 = 189.47%.
- **Projection** (7 users, ₹900 store cost; assumes no interference between the groups, enough store and rider capacity, and unchanged fixed costs): free 177.33 − 900 = -722.67; control 385 − 900 = -515. Intervals: free -1,118.18 to -327.16; control -1,305.18 to 275.18.
- **Adjusted estimates** are empty: only customer 1 ordered before launch, so two baseline variables are identical.
- All night orders fall in week 9, so weeks 10 to 16 have an empty lift, not zero.

In **Example A**, customer 2 has one cancelled night order. Night orders placed per user: free 2 ÷ 2 = 1, control 2 ÷ 3 = 0.6667.

**Example D: weeks, the fade, and cancelled orders.** Free: F1 to F3. Control: K1 to K5. Delivered night orders unless noted.

| Customer | Orders (IST) |
|---|---|
| F1 | 28 Sep 00:00:00; 25 Oct 03:59:59 |
| F2 | 5 Oct 00:00:00; 26 Oct 00:00:00 |
| F3 | 27 Sep 23:59:59, before launch |
| K1 | 22 Nov 03:59:59 |
| K2 | 12 Oct 03:00; 2 Nov 01:00 |
| K3 | Cancelled 1 Oct 01:00, and a second copy of it recorded in UTC |
| K4 | Cancelled 27 Sep 01:00, before launch |
| K5 | Cancelled 1 Oct 12:00, by day |

| Week | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Free, per user | 1/3 | 1/3 | 0 | 1/3 | 1/3 | 0 | 0 | 0 |
| Control, per user | 0 | 0 | 1/5 | 0 | 0 | 1/5 | 0 | 1/5 |
| Lift | empty | empty | -100% | empty | empty | -100% | empty | -100% |

| Measure | By hand |
|---|---|
| Night orders per user | 1.3333 and 0.6; difference 0.7333; standard error 0.7775; 3.47 degrees of freedom; interval -1.5604 to 3.0271; p = 0.4064; lift 122.22% |
| Fade: early minus late orders | Free 2, 0, 0; control -1, 0, 0, 0, 0. Effect 0.8667; standard error 0.6960; interval -1.7246 to 3.4580; p = 0.3222 |
| Change in % lift | 400% − (-16.67%) = 416.67 points |
| Night orders placed per user | 1.3333 and 0.8 |

## Part 11. Tests

Written first, and seen to fail before the code exists.

- **By hand:** every number in Part 10, in Python, and in SQL where SQL covers it.
- **Second formula:** HC2 and clustered errors, and both joint tests, written out with NumPy, including the small-sample correction, match what `regress` and `joint_test` return on random data: standard error, statistic, degrees of freedom and p.
- **Zero-order cases in every bootstrap coverage simulation:**
  - If a group has no orders, or any bootstrap draw has none, the interval is empty, as in Part 4. No draw is skipped, redrawn or replaced.
  - That dataset stays in the denominator and counts as **not** covering the truth. The number of empty intervals is reported for each method, beside the coverage.
  - In the full-size simulation that number must be 0. Otherwise the test fails, whatever the coverage.
  - A separate small, sparse simulation, where empty intervals do occur, proves that they are counted and not dropped.
  - In the lift comparison above, no draw may leave the control group with zero orders. If one does, the interval is empty and the test fails.
- **Joint test rows:** the HC2 and classic results sit in the correctly labelled rows of `balance`, with the right number of terms.
- **Second method for the bootstrap:** on the two-week example and on the real data, the lift interval for night orders matches a log-ratio formula. Each end is within 10% of the interval's width. A shifted or widened interval fails.
- **AOV intervals:** 2,000 made-up datasets like case B in Part 4, 999 draws each, fixed seed, run through the project's own functions. Each method must cover the truth 93.5% to 96.5% of the time, and treating orders as independent must fall below 90%. This catches clustering or resampling by order. Small errors in the correction or degrees of freedom are caught by Part 10. **No test requires the two to agree.** On the real data both intervals are shown; their gap is not judged.
- **Fixed sentences:** a fade interval that includes zero gives exactly "No fade was shown by this test." Every projection row carries the assumptions sentence, and the effects table contains no projection.
- **Conclusions:** every cell of the wording table in Part 7, the money rule in all its cases, and an adjusted estimate that disagrees. `methods_disagree` in both directions: only the regression excludes zero, and only the bootstrap does. A fade interval wholly above zero gives "shrank", and one wholly below gives "grew".
- **No effect:** in simulated data with many zeros, a 5% test fires between 3.5% and 6.5% of the time (2,000 runs), and the 95% interval covers the truth between 93.5% and 96.5% of the time. Seeds are fixed. The bootstrap has its own smaller test.
- **Planted effect:** a known lift, a known fade, and an effect hidden by a city imbalance are recovered.
- **Independence:** giving every user's orders as separate rows must not shrink the AOV error. A test repeats each order ten times. Apart from the known small-sample correction, the clustered error must stay the same, while an ordinary error would shrink to about a third.
- **Unit:** users who never ordered stay in every denominator. Removing them changes the answer, and a test catches it.
- **Baseline only:** changing any order after launch leaves every covariate unchanged. An order at 27 September 23:59:59 counts as before launch, and one at 28 September 00:00:00 does not.
- **Weeks:** the last night order of week 12 (25 October 03:59:59) and the first of week 13 (26 October 00:00:00); the eight weeks add up to the total.
- **Tests in sequence:** a primary result that is not significant blocks every secondary claim. Holm ignores order and never exceeds 1. Exactly three metrics have a Holm p-value.
- **Empty cases:** the rules in Part 4; a break-even lift when a free order earns nothing or loses money. Two groups with no spread give no p-value, not zero. A group with fewer than two users stops the run.
- **Wrong inputs:** a customer missing from either file, listed twice, assigned on another day, signed up after launch, in an unknown city, or with a blank or malformed date. Each stops the run with an error that names the problem but no customer.
- **Checks:** E3, change each total it compares; E4 and E5, change each column in turn; E1, change each hash, status and the nights; E6, put an ID in the text; E7, change a reference value, and confirm that the real command uses the reference values. E3 has nothing to compare tenure, city or pre-launch columns with, so E4 covers those.
- **Privacy:** change one user's row, and no ID may appear in the check, the error or the log. The command writes only `experiment.json` and leaves nothing new under `data/`. The shared SQL function writes no temporary files. Tests on real data compare totals or counts of differences, never user rows, because a failing test prints what it compares.
- **SQL edges:** a user without orders, a customer with several refunds and cancelled orders (nothing may be counted twice), and a group without orders gives an empty value, not infinity.
- **Files:** a failed check, an old M2 or M3 output, or an ID in the text leaves the old file untouched. Two runs give identical files. Row order in the inputs does not change the result.
- **Real data:** all checks pass, every figure is present, and 2,000 shuffles with a fixed seed give 3.5% to 6.5% false alarms.
- **Deliberate errors** in a scratch copy without `data/` or `.git`, run on the made-up examples and deleted afterwards, with unchanged copies as controls, such as: orders used as the unit, order counts divided by night customers, a post-launch covariate, groups swapped, equal-variance errors, and the store cost charged to users.

**Speed:** the 5,000 resamples took 1.5 seconds in a trial. Simulations run in parallel parts beside the existing suite.

## Part 12. Additions to the approved design

These need the owner's approval. None changes the primary metric, the three secondary metrics, or the main methods, with one exception: number 11 changes which AOV interval leads.

| # | Addition | Why |
|---|---|---|
| 1 | Contribution from **all** orders, as a supporting metric | Night contribution alone would miss orders that only moved from day to night. Day orders themselves stay in B1 |
| 2 | Secondary metrics are confirmed only if the primary is significant | Holm on its own does not cover the primary test |
| 3 | A joint balance test, HC2 robust with the classic F beside it | It gives a stronger warning (p = 0.001) than the single tests did, and hiding it would be wrong |
| 4 | Night orders placed, cancelled ones included | Shows whether leaving them out changes the answer |
| 5 | HC2 named as the robust error | The design did not name one |
| 6 | Change in % lift, beside the planned fade test | Night orders fell for everyone, which affects the difference in orders |
| 7 | Where the change comes from, and the break-even lift | Connects the statistics to the decision |
| 8 | A figure is left empty where it has no meaning | A lift over a negative control value would have the wrong sign |
| 9 | The money rule: night contribution decides, all orders cross-check it | The design did not say which figure decides |
| 10 | The two refund views of M2, by group | Shows whether refunds change the business result |
| 11 | AOV's p-value **and its primary interval** from a regression clustered by user. The bootstrap interval is shown beside it | Holm needs a p-value; the design gave AOV only a bootstrap interval. On realistic made-up data the two methods did about equally well, which is a sensitivity check, not independent confirmation (Part 4). One method for both keeps them consistent before Holm's correction |
| 12 | The user table is not saved | Less row-level data on disk. The design listed it as a table |

## Part 13. Order of work

Each step starts with its tests, and ends with the full earlier suite passing.

0. Record hashes of every M1 to M3 output, including those under `data/`. At the end, rerun the three old commands and compare. Any difference stops the work.
1. `inference.py`.
2. Example files, `read_customers` and `build_users`.
3. `calculate_experiment`: groups, balance and effects, then weekly and novelty, then economics and projection.
4. The shared SQL function in `answer_checks.py`, then `experiment.sql` and checks E1 to E5.
5. The `experiment` command, E6 and E7, and the output file, all on made-up data.
6. Simulations and deliberate errors.
7. Read-only reviews of the code. Fix findings.
8. **First run on the real data.** Independent recalculation, then record the reference values. If the method has to change after this point, repeat the recalculation and say so in the readout.
9. Readout, AI log and development log. Record the plan's approval in `DECISIONS.md`, including that the clustered regression replaces line 164 of the design for AOV. Search the readout and the other new documents for IDs. Read-only review of the readout.
10. Release checklist: add `experiment.json`, the readout, **this plan** (it quotes question 12 and weekly orders), the new targets and tests, the method files, and the four files in `validation/`. Correct the lines that still say M3 is not committed.
11. **Stop for the owner's review. Commit only after approval.**

The methods are finished and reviewed **before** the first real run, so they cannot be shaped by the results.

**If time runs short.** The design gives M4 until Friday 25 December, when the first dashboard should also go live. Cut in this order: bootstrap lift intervals for supporting metrics; change in % lift; orders placed per user. Never cut: balance and its disclosure, the four main metrics, the adjusted estimates, weekly effects and the fade test, the user-level SQL check, or the separate recalculation.

Steps 1 and 2 do not depend on each other. Everything else runs in this order, with one author.

## Part 14. Acceptance

- [ ] Balance is reported with standardised differences, tests and intervals. Incidence, frequency, AOV and contribution have intervals, unadjusted and adjusted side by side. *(Design 7.2)*
- [ ] The fade is tested and the imbalance is disclosed. *(Design 7.2)*
- [ ] The joint test is reported with its statistic, degrees of freedom and p-value. Both AOV intervals are shown, with the primary one named. The projection never appears without its assumptions. A fade test that is not significant is reported only as "No fade was shown by this test."
- [ ] E1 to E7 pass. No approved M1 to M3 output changes by a single byte.
- [ ] Every existing test passes. Coverage of at least 80%. Ruff is clean.
- [ ] All four commands run twice with identical outputs, and the raw files are unchanged.
- [ ] No raw data, user-level row or ID in Git or in the output.
- [ ] The readout answers "could this experiment be wrong?" in plain words.

## Part 15. Risks and limits

| Risk or limit | What we do |
|---|---|
| The groups differ slightly at baseline (HC2 joint test, F = 3.75 on 6 and 41,993 degrees of freedom, p = 0.001). This is an observed imbalance, not proof that randomisation failed | Disclose it, adjust, and show both estimates |
| Results were partly seen before this plan | Disclose it. Roles, tests and wording are fixed here |
| **Groups may affect each other.** They share stores and riders, so extra free orders could slow control deliveries | Cannot be tested with this design. Stated as an assumption |
| All users were assigned on one day and share the same nights | The effect belongs to these eight weeks, not to other seasons |
| Eight weeks, and a fade test that can miss a real fade | No claim about habit or long-run effects, and never a claim that there was no novelty effect |
| The network projection could be mistaken for a result | Its three assumptions stand beside it everywhere: no interference between groups, enough store and rider capacity, unchanged fixed costs |
| No visit data | "Conversion" means ordering at night at least once |
| The fee was only ₹0 or ₹25 | Nothing can be said about ₹10 or ₹15 |
| AOV compares people who chose to order | Called descriptive everywhere |
| Results by city would be tempting for the memo | Left out. Four more comparisons would need their own correction. If the memo needs them, they are added later and labelled exploratory |

**B1 will overlap.** Contribution from all orders minus night contribution is the effect on day contribution, which is close to B1's randomised answer. The readout says so and leaves the test to B1.

**Still open:** publishing terms (O4), smallest safe group size (O5), and whether every page needs the imbalance note or only the experiment page (M5).

No outside research was used for this plan. The methods are standard, and the statsmodels documentation was checked for HC2 and multiple-test support. The research stage in `RESEARCH_AND_ARCHITECTURE.md` still needs approval.

## Part 16. Reviews of this plan

**First review, 23 December.** Seven ECC reviewers read the first version of this plan, read-only. Four were stopped by a usage limit and then finished on that day's corrected version. None calculated a real treatment effect. I checked every high finding, and every number I adopted, before changing the plan.

| Reviewer | High | Medium | Low | Main result |
|---|---:|---:|---:|---|
| `ecc:mle-reviewer` (statistics) | 1 | 2 | 3 | Methods sound. Every figure in Part 3 recalculated and matched |
| `ecc:tdd-guide` (tests) | 3 | 6 | 2 | Every number in Part 10 correct. Example D is theirs |
| `ecc:python-reviewer` (architecture) | 2 | 5 | 2 | Several tables could not have been built from the first signatures |
| `ecc:planner` (scope, order) | 1 | 5 | 4 | Brief fully covered. Money rule and order of work were wrong |
| `ecc:database-reviewer` (SQL) | 0 | 4 | 5 | Approach sound. Coverage and limits were vague |
| `ecc:security-reviewer` (exposure) | 0 | 2 | 6 | No small group or single user exposed |
| `ecc:code-reviewer` (integration) | 0 | 2 | 4 | Both small changes to M3 code are safe |

**High findings**

| Finding | Resolution |
|---|---|
| Wording rules contradicted Parts 2 and 4: a significant AOV would have been called causal, and supporting figures would have had claims | Rules now depend on the metric's role, and the code applies them |
| Contribution from all orders is too noisy for the money rule, so "not settled" was likely whatever the truth | Confirmed: ₹9.0 against ₹2.40. Night contribution decides; all orders can only overturn it |
| Stopping on an undefined resample would have stopped every small example (two reviewers) | The figure is left empty instead. Real data must have every figure |
| The command could not pass on made-up data | Reference values are passed in. The bootstrap comparison became a test |
| The week-boundary test used a daytime order, so it tested nothing | Night times: 25 October 03:59:59 and 26 October 00:00:00 |
| Nothing pinned the weekly figures or the fade | Example D |

**Main medium findings, all adopted:** a % lift over a negative control value has the wrong sign; `cell_differences` would accept wrong standard errors and print customer IDs; cancelled orders have no customer in the M2 table; cancelled orders per user would rise with order volume alone; E1 and the columns of E3 to E5 were not defined; `use_t` and the joint test were not named; the methods were to be tested and reviewed only after the first real run; metrics were defined outside `metrics.py`; the release checklist lacked M4 files.

**Disagreements, and how they were settled**

| Question | Views | Decision |
|---|---|---|
| Cancelled orders | Statistics: compare the rate. Scope: cut the rate and keep orders placed per user | Orders placed per user. It is a fair randomised comparison and answers the same question. The rate is dropped |
| When is the money result unsettled? | Integration: if only one of the two intervals excludes zero. Scope: only if all orders point clearly the other way | Scope. The first rule fails because of the noise shown above |
| Second method for the bootstrap | Architecture and integration: define it for small groups. Scope: make it a test | A test. It checks the method, not each run. For AOV this was replaced on 24 December (below) |
| Is anything unnecessary? | Integration: nothing. Scope: trim | Trimmed: fee per extra order and the cancelled share. The rest is in the cut order in Part 13 |
| Keep the recalculation script? | SQL: keep it somewhere durable. Security: keep row-level work out of the project | It is not kept. The readout describes its method, and the reference values stay in `targets.py` |

**Not adopted:** weekly orders before launch by group (statistics, optional). The reviewer looked and found the groups close. It would add eight more comparisons.

**Revision of 24 December, asked for by the owner**

| Point | Change |
|---|---|
| Baseline joint test | Statistic, degrees of freedom and unrounded p-value recorded for the HC2 and the classic test. What p = 0.001 does and does not show |
| AOV uncertainty | Both intervals tested on made-up data. The clustered regression leads. The test that required the two to agree within 10% is gone |
| Network projection | The assumptions stand beside it everywhere, and it is set apart from the causal effect |
| Novelty wording | One fixed sentence when the test is not significant |

**ECC review of that revision, 24 December.** Four ECC reviewers independently read the plan as it stood after the revision above, and **before** the corrections below. They were read-only. The table describes that earlier text.

| Reviewer | High | Medium | Low | Main result |
|---|---:|---:|---:|---|
| `ecc:mle-reviewer` (statistics) | 0 | 3 | 7 | Joint test reproduced exactly. The clustered AOV interval is valid for the descriptive comparison |
| `ecc:tdd-guide` (tests) | 2 | 8 | 2 | Coverage table matches its evidence. Swapped AOV intervals would have passed every test planned at that point |
| `ecc:python-reviewer` (Python) | 1 | 6 | 2 | `Metric` could not choose the interval method or the wording |
| `ecc:code-reviewer` (integration) | 0 | 5 | 6 | Both changes to M3 helpers are narrow and safe, with the default argument and the closed connection |

**Not verified by them:** that the qualitative rule for choosing the AOV interval was written before the first simulation (only a comment in that script says so); the detectable effects, the shuffle results and the 0.02% in Part 3, which need orders after launch; and that M3 outputs stay identical, which step 0 will show.

**After that review**

| Step | Who |
|---|---|
| Proposed 16 corrections based on the reviewers' findings | Claude, as lead |
| Approved them, and asked for a more cautious number 5: no claim about the effect of more bootstrap draws | Owner |
| Applied them, and compared the text with the findings | Claude, as lead |
| Asked for three more clarifications: keep the case E script, make the fixture and zero-order rules explicit, and correct this record | Owner |
| Applied those | Claude, as lead |
| Asked for reproducible evidence for cases A and B without real order counts, and an accurate description of the ₹475.08 money scale | Owner |
| Made A, B and D again with round settings, kept all six cases in `validation/`, and replaced the money scale | Claude, as lead |
| Found that the plan and script wrongly described the 0.8-point limit as fixed before the runs | Owner |
| Corrected the order of events in Part 4 and in `validation/`. No method or result changed | Claude, as lead |

**No ECC reviewer has read or verified the corrected plan.** Their results cover the earlier text only.
