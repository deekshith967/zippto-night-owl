# M4 Readout: Free Against Paid Night Delivery

**Date:** 24 December 2026. **Dataset:** v1.1, raw files unchanged. **Period:** 28 September to 22 November 2026, 56 nights.

**Answer:** over the eight weeks, free delivery raised night orders by **0.097 per user** (95% interval 0.067 to 0.126), a lift of **14.9%** (10.2% to 19.7%). It lowered night contribution, which is what night orders earn before store costs, by **₹12.48 per user** (₹10.80 to ₹14.16), or 31%. "Raised" and "lowered" rest on two assumptions: that the two groups did not affect each other, and that a small imbalance between them before launch is harmless.

- **Statistically,** both changes are larger than chance alone would explain.
- **For the business,** the extra orders did not pay for the lost fee. An average night order earned ₹37.26 with free delivery and ₹61.99 with the ₹25 fee, before store costs.
- **The gain in orders shrank.** It was 22.4% in the first four weeks and 7.5% in the last four.

**What was tested.** All 42,000 users could order at night. They were split at random into two groups of almost equal size: one paid ₹0 for night delivery, the other ₹25. So this measures the **price** of night delivery. It does not show whether launching night delivery was a good idea.

To reproduce, run in this order: `python -m nightowl.pipeline clean`, then `economics`, `answers` and `experiment`. The method was fixed in the approved [plan](../plans/2026-12-23-m4-experiment-analysis-plan.md) before the first real run. Every result is in [experiment.json](../../outputs/experiment.json).

**How to read the figures.** A 95% interval is the range of values that fit the data. Intervals made this way hold the true value about 95 times in 100. A p-value is how often chance alone would give a gap at least this large if there were no real difference. Below 0.05 is the usual bar.

## The groups before launch

| | Free delivery | Control (₹25) | Difference (95% interval) | Standardised difference | p |
|---|---:|---:|---|---:|---:|
| Users | 21,098 | 20,902 | | | 0.339 |
| City mix | | | | at most 0.013 | 0.492 |
| Days since sign-up | 253.62 | 256.57 | -2.95 (-5.16 to -0.74) | -0.026 | 0.009 |
| Had ordered before launch | 86.82% | 85.77% | +1.05 points (0.39 to 1.71) | +0.031 | 0.002 |
| Orders before launch, per user | 3.408 | 3.414 | -0.007 (-0.065 to 0.052) | -0.002 | 0.826 |
| Order value before launch, per user | ₹1,961.78 | ₹1,972.91 | -₹11.13 (-46.19 to 23.93) | -0.006 | 0.534 |

A standardised difference divides the gap by the usual spread between users. Below 0.1 is commonly treated as small. All of these are well below it.

**Taken together, the groups are not quite as alike as a fair draw usually makes them.** One joint test asks whether city, days since sign-up and earlier orders predict the group. The reported version (HC2 robust) allows some users to vary more than others. The classic one does not:

| Joint test | F | Degrees of freedom | p |
|---|---:|---|---:|
| HC2 robust (the one we report) | 3.7456 | 6 and 41,993 | 0.0009953664 |
| Classic F (beside it, on the same data) | 3.7446 | 6 and 41,993 | 0.0009978675 |

A fair draw would give a joint gap at least this large about once in 1,000 times. This is an observed imbalance. It does not prove that randomisation failed, and the test cannot tell an unlikely draw from a small flaw in how users were assigned. The gaps are small, and adjusting for them hardly changes any result below.

## The effects

Every difference is free delivery minus control, over the eight weeks. Contribution is before store costs. The first three rows count every assigned user, and users who never ordered count as zero. Orders are never treated as independent units. The unadjusted estimate leads. The adjusted one allows for city, days since sign-up and orders before launch.

| Metric | Role | Free | Control | Difference (95% interval) | Adjusted (95% interval) | p |
|---|---|---:|---:|---|---|---:|
| Night orders per user | **Primary** | 0.7467 | 0.6501 | +0.0966 (0.0670 to 0.1262) | +0.0969 (0.0673 to 0.1266) | < 0.001 |
| Ordered at night at least once | Secondary | 21.53% | 21.18% | +0.35 points (-0.43 to 1.14) | +0.35 points (-0.43 to 1.14) | 0.755* |
| Night contribution per user | Secondary | ₹27.82 | ₹40.30 | -₹12.48 (-14.16 to -10.80) | -₹12.49 (-14.17 to -10.81) | < 0.001* |
| Average night order value | Secondary, descriptive | ₹475.54 | ₹474.54 | +₹0.99 (-4.21 to 6.19) | +₹1.14 (-4.06 to 6.34) | 0.755* |
| Night orders per night customer | Descriptive | 3.469 | 3.070 | +0.398 (0.328 to 0.467) | | |

All p-values are for the unadjusted estimate. \* Raised by Holm's method, because testing three secondary metrics gives chance more openings. Before that, they were 0.377 for ordering at least once and 0.708 for order value. The method gives both 0.755. The primary metric is tested first, on its own.

- **Night orders per user.** Free delivery raised night orders per user by 0.0966 (95% interval 0.0670 to 0.1262).
- **Ordered at night at least once.** The data do not show an effect. They fit anything from a fall of 0.43 points to a rise of 1.14 points.
- **Night contribution per user.** Free delivery lowered it by ₹12.48 (95% interval ₹10.80 to ₹14.16). In percent: 31.0% (27.5% to 34.1%).
- **Average night order value.** Among those who ordered, the data do not show a difference.
- **Night orders per night customer.** Among those who ordered, orders per customer were higher by 0.398 (0.328 to 0.467).

The last two compare people who chose to order at night. The fee may change who that is, so they describe the two sets of customers and do not measure an effect of the fee.

**Average order value has two intervals.** The main one, from a regression that groups each user's orders, is -₹4.21 to ₹6.19. The one beside it, from resampling users, is -₹4.21 to ₹6.27. Both include zero.

### Supporting figures

These are estimates, not tests.

| Per user | Estimated difference (95% interval) | Adjusted (95% interval) |
|---|---|---|
| Contribution from all orders, day and night | -₹7.47 (-13.77 to -1.16) | -₹7.12 (-12.30 to -1.95) |
| Night contribution, if Zippto also loses 22% of refund value | -₹12.73 (-14.35 to -11.12) | -₹12.75 (-14.36 to -11.14) |
| Night contribution, if Zippto loses all refund value | -₹13.64 (-15.38 to -11.90) | -₹13.66 (-15.40 to -11.91) |
| Night orders placed, cancelled ones included | +0.103 (0.072 to 0.134) | +0.103 (0.073 to 0.134) |

- **Contribution from all orders agrees** with night contribution: both are below zero.
- Its estimate is smaller, which leaves room for a partial offset by day. The difference between the two is the effect on day contribution. That belongs to a separate question, whether night delivery builds a daytime habit, and is not tested here.
- Neither refunds nor cancelled orders change the picture.

## Week by week

| Week | From | Free, orders per user | Control, orders per user | Estimated difference (95% interval) | Lift (95% interval) |
|---:|---|---:|---:|---|---|
| 9 | 28 Sep | 0.1084 | 0.0794 | +0.029 (0.022 to 0.036) | 36.6% (26.9 to 46.8) |
| 10 | 5 Oct | 0.1003 | 0.0789 | +0.021 (0.015 to 0.028) | 27.2% (18.1 to 37.0) |
| 11 | 12 Oct | 0.0954 | 0.0851 | +0.010 (0.004 to 0.017) | 12.0% (4.2 to 20.6) |
| 12 | 19 Oct | 0.0904 | 0.0790 | +0.011 (0.005 to 0.018) | 14.4% (6.2 to 22.9) |
| 13 | 26 Oct | 0.0883 | 0.0801 | +0.008 (0.002 to 0.014) | 10.2% (2.5 to 18.4) |
| 14 | 2 Nov | 0.0917 | 0.0815 | +0.010 (0.004 to 0.017) | 12.5% (4.3 to 20.7) |
| 15 | 9 Nov | 0.0880 | 0.0819 | +0.006 (-0.0003 to 0.0125) | 7.5% (-0.4 to 16.1) |
| 16 | 16 Nov | 0.0842 | 0.0843 | 0.000 (-0.006 to 0.006) | 0.0% (-7.5 to 7.8) |

The weekly figures show the pattern. They are estimates, not eight tests.

**The one planned test of a fade.** The effect shrank by 0.0477 orders per user between the two halves (0.0317 to 0.0637), p < 0.001.

- The lift fell by 14.9 points (9.5 to 20.4), from 22.4% to 7.5%. This supporting figure agrees with the test.
- So the eight-week lift of 14.9% is an average of a stronger start and a weaker end.
- Eight weeks cannot show where the effect settles. Week 16 alone does not prove that it has gone.

## What it means for the business

**Where the ₹12.48 comes from**

| Per user | Change |
|---|---:|
| Extra orders, at what a control order earns | +₹5.99 |
| Less earned on every free-delivery order | -₹18.46 |
| **Total** (parts are rounded) | **-₹12.48** |

**Break-even.** Free delivery would have needed a lift of about 66% to earn as much per user as the ₹25 fee. The observed lift was 14.9%. The 66% is indicative: it assumes that each order keeps earning what it earned here, and it has no interval of its own.

**Do day orders make up for it?** Not on these figures. The estimated difference in contribution from all orders, day and night, is also below zero: -₹7.47 per user (-13.77 to -1.16). This is an estimate, not a test.

### If the whole network had one fee

> Projection, not a measured effect. It assumes no interference between the groups, enough store and rider capacity for the orders, and unchanged fixed costs.

| If all 42,000 users had paid | Night result over the eight weeks, after ₹20,60,800 of store costs | 95% interval |
|---|---:|---|
| ₹0 | -₹8,92,316 | -₹9,34,815 to -₹8,49,817 |
| ₹25 | -₹3,68,266 | -₹4,24,491 to -₹3,12,040 |

- The gap between the two lines is ₹5,24,050 (₹4,53,572 to ₹5,94,529). It is the effect per user × 42,000, and carries the same assumptions. Do not judge it by whether the two intervals in the table overlap.
- The intervals cover chance only, not the risk that an assumption is wrong.
- In this projection, the night service loses money under either fee.

## Could this experiment be wrong?

Yes. These are the main ways.

1. **The groups may have affected each other.** They shared stores and riders. If extra free orders slowed deliveries for control users, control users may have ordered less, and the true lift would be smaller. That would not rescue free delivery: control contribution would be too low as well, so the true money loss would be larger. Other links could work the other way. This design cannot test it.
2. **The groups were slightly different before launch** (p = 0.001). Adjusting for what we can see changes the main effect from 0.0966 to 0.0969. A difference in something we cannot see would remain.
3. **It may not last.** The effect shrank, everyone was assigned on one day, and all nights fall in the same eight weeks. Nothing here shows habit, other seasons or the long run. If the gain in orders kept shrinking while the fee stayed waived, the loss per user would grow. That is reasoning, not a measured result.
4. **Only two prices were tested.** The data say nothing about ₹10 or ₹15.
5. **"Ordered at least once" stands in for conversion.** There is no data on visits.
6. **"Not shown" does not mean zero.** A true change in ordering at least once would have to be 1.1 to 1.3 points for us to find it 8 times in 10. A smaller one could easily be missed.
7. **Money figures follow the approved rules:** a 22% margin, ₹7 of packaging and the given rider costs. If those are wrong, so is the contribution.

## What was known before the plan

**This is not a pre-registration.** The average night orders of each group, the 14.85% lift and the weekly lifts had been seen before the plan was written. The owner approved the plan and its wording rules, and the code was finished and reviewed, before any interval or test of an effect was calculated on the real data. AI reviewers had read earlier versions of the plan, not the final corrected one. The method did not change after the first real run.

The intervals are ordinary 95% intervals. They are not widened for the number of figures shown. Results by city were left out on purpose, because four more comparisons would need their own correction.

## Evidence

| Check | Result |
|---|---|
| Checks on every run | 121 of 121: 2 on the inputs and assignment, 19 against M2 and question 12, 9 Python against SQL, 1 search for IDs, 90 reference values |
| Python against SQL | 1,134,000 values in the user table and 260 in the group tables, 0 differ. The largest gap is 0.00000003 |
| Separate recalculation from the raw files | 233 figures compared, 0 differ |
| Automated tests | 1,120 pass, 9 of them simulations, with 99% of the code covered. M4 added 291 |
| All four commands, run twice | Identical files. Raw files and every M1 to M3 output unchanged |

- **What SQL does not cover.** SQL rebuilds the user table, averages, differences, unadjusted Welch standard errors, weekly orders, the economics and the projection. It does not calculate interval ends, p-values, regressions or resampling, or the conclusions that rest on them, such as "raised". **So the headline interval has no SQL check on each run.** The recalculation and the tests cover it.
- **The recalculation.** A separate script, sharing no code with the project, read the raw files and cleaned the orders. It then worked out the balance table, both joint tests, the effects with their intervals and p-values, the adjusted estimates, the weekly differences, the fade, the economics and the projection. All matched. It also resampled with another seed and method. All 40 interval ends, weekly lifts included, came within 2.7% of the interval's width. The script is not kept, because it handles user-level rows.
- **Reference values.** The effects were added to `nightowl/targets.py` after the first run. They guard against later changes and are not evidence that the first run was right.

### Do the methods work when the truth is known?

Tested on made-up data: 2,000 datasets for each row, except the last, which used 320. The order value row has 21,000 users in each group. The others have 1,500, far fewer than the real experiment.

| Question | Result |
|---|---|
| With no effect, how often does a 5% test fire? | Night orders 5.5%, ordered at least once 5.7%, contribution 5.0%, order value 5.5%, fade 4.9% |
| With no effect, how often is any of the four planned claims made? | 4.9% |
| How often does a 95% interval hold the true order value difference? | Regression 95.8%, resampling 95.6%. Treating orders as independent: 86.1% |
| The same for a true 15% lift | 95.5% |
| Planted effect of 0.10 orders per user, with city mixes made very different. What do we find on average? | Unadjusted -0.03, adjusted 0.10 |

No interval was empty in the datasets behind the order value and lift rows. In a separate set of 320 datasets with only 25 users in each group, about 5 of whom order, the regression left 17 intervals empty and resampling left 299. Empty intervals count as misses there, giving 85.6% and 5.9%. The real data is far from that case: 8,968 users ordered at night.

### Independent reviews

Claude Opus 5.6 wrote and corrected everything. The reviewers are separate AI agents that only read and reported. The first six reviewed the code **before** it was run on the real data. Two more reviewed this readout and the late changes, and the last one reviewed the lock described below.

| Reviewer | Critical | High | Medium | Low |
|---|---:|---:|---:|---:|
| Statistics | 0 | 0 | 1 | 4 |
| Tests | 0 | 4 | 4 | 7 |
| Python | 0 | 0 | 1 | 7 |
| Database | 0 | 0 | 0 | 3 |
| Integration | 0 | 0 | 1 | 3 |
| Security | 0 | 0 | 1 | 4 |
| Readout: statistics | 0 | 1 | 4 | 8 |
| Readout: documents | 0 | 0 | 2 | 6 |
| Lock: Python | 0 | 0 | 2 | 3 |

- **No reviewer found a wrong figure.** The code reviewers who recalculated results did so on made-up data. The two readout reviewers compared it with the results file.
- **The four high findings on the code** were tests too weak to notice certain errors in figures that only Python calculates. New tests recalculate each of those figures separately, and they passed on the unchanged code.
- **The high finding on the readout** was a sentence that said "night orders" where it meant "night contribution". It is corrected, as are the other findings on the readout.
- **The medium findings on the code** were missing tests on the real data, weak tests, and error messages from a library that could have put a row in the log. All are fixed.
- **The lock.** An audit before the commit showed that two commands running at the same time could delete each other's files. Now only one can run: a second one stops at once with a message. Tests with real processes cover this. The review found no fault in the lock itself. Its two medium findings were about the tests. Both are fixed, and the same reviewer confirmed the fixes by breaking the lock in five ways.
- **Deliberate errors.** 141 were planted in scratch copies. The tests of 24 December noticed 136. Since a test was added for the fifth survivor, they notice 137, and four survive.
- **A later review, 27 December.** A separate reviewer planted 19 other errors, to check the tests of this experiment. The four test files under review noticed 13, and another test file noticed one more. A fifteenth, a new command listed first, is noticed since a test was corrected. Four are left:
  - The rule that calls a result "unsettled" if the raw and the adjusted effect have opposite signs could be given the wrong number, and no test that was run noticed. This is a real gap in the tests. It does not change a result in this report, because the two have the same sign for every metric that has both.
  - Three small changes to a label that is missing only where there is no lift, and to the two limits below which a spread counts as zero.

**The four that survive from the first set.** None can change a reported result.

| Planted error | Why it cannot change a result |
|---|---|
| `inference.py`: skip the guard for "nobody or everybody ordered" in the unadjusted p-value | The library then returns "missing" by itself, as the guard does. In the real data 8,968 of 42,000 users ordered |
| `experiment.sql`: keep test orders | None of the 917 test rows belongs to a customer in the experiment, and SQL only checks the results |
| `experiment.sql`: calculate a lift when the control average is negative | The lowest real control average is 0.21, and SQL only checks the results |
| `pipeline.py`: leave out the first of two searches for IDs | The second search covers the complete file and stops the run before anything is written |

**Missed at first, noticed since tests were added.** These five are among the 137.

| Planted error | What notices it now |
|---|---|
| `experiment_checks.py`: skip the comparison of row counts | A test of the exact message. The run already stopped without it, with a less clear message |
| `inference.py`: allow a clustered regression with as many rows as coefficients (two versions) | A test with exactly that many rows |
| `lock.py`: wait 10 seconds for the lock instead of refusing at once | A test that the refusal is immediate |
| `lock.py`: do not release the lock explicitly | Two tests, one for Windows and one for Linux. The code releases the lock itself when a command ends, also after an error, and only then closes the file. It does not rely on the closing, because Windows may take a while to release a lock that way |
