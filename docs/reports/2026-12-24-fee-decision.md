# Free or ₹25, City by City

**Date:** 24 December 2026. **Dataset:** v1.1, raw files unchanged. **Period:** 28 September to 22 November 2026, 56 nights.

This adds to the [M4 readout](2026-12-24-m4-experiment-readout.md), which gives the result for all cities together. It does not change any figure there.

**Answer:**

- **Free night delivery loses money in every city.** This holds in all three ways we count refunds.
- **With the ₹25 fee, Bengaluru is the only city where we can say that night orders would have covered the cost of the night stores**, with about ₹75,000 left over the eight weeks. That is before refunds. If Zippto lost all refund value, Bengaluru would lose about ₹55,000.
- **For Mumbai at ₹25 we cannot tell.** Gurugram and Hyderabad lose money.
- **Free delivery brought in fewer extra orders over time, and cost more per user.** Compared with the ₹25 fee, it earned ₹5.20 less per user in the first four weeks and ₹7.28 less in the last four. This comparison was chosen after seeing the results.

The city results are projections, not measured effects. They describe these eight weeks and are not a forecast.

To reproduce: `python -m nightowl.pipeline decision`, after `clean`, `economics`, `answers` and `experiment`. The results are in [fee_decision.json](../../outputs/fee_decision.json), and the ranges for all cities together in [experiment.json](../../outputs/experiment.json). The few figures marked † are in neither. A test on the real data (`test_how_fragile_bengaluru_is`) works them out again.

**How to read the figures.**

- **Contribution** is what night orders earn before the cost of the night stores: a 22% margin on the goods, plus the delivery fee, minus the rider and ₹7 of packaging.
- **The range** beside a figure shows which true values would fit the data. If it includes zero, we say "cannot tell".
- **Points** are percentage points: from 7% to 8% is one point.
- **Post hoc** means chosen after the results had been seen. Such figures describe what happened and prove less than a planned test.

## Which fee works in which city?

Each figure is the result after the cost of the night stores. "Today" is what happened, with about half of the users on each fee. The two projections give every user of a city the average contribution of the users there who had that fee.

| City | Today | If everyone pays ₹25 (widened range) | | If everyone is free (widened range) | |
|---|---:|---|---|---|---|
| Bengaluru | -₹17,816 | **+₹75,430** (29,383 to 1,21,478) | earns money | -₹1,09,314 (-1,43,947 to -74,680) | loses money |
| Mumbai | -₹84,422 | -₹6,086 (-49,088 to 36,917) | **cannot tell** | -₹1,61,126 (-1,93,378 to -1,28,874) | loses money |
| Gurugram | -₹2,65,380 | -₹2,26,502 (-2,59,065 to -1,93,940) | loses money | -₹3,04,977 (-3,30,788 to -2,79,166) | loses money |
| Hyderabad | -₹2,63,896 | -₹2,10,871 (-2,44,460 to -1,77,282) | loses money | -₹3,16,978 (-3,41,741 to -2,92,216) | loses money |

**Why the ranges are widened.** Four cities at two fees make eight statements, and each one is a chance to be wrong. The ranges are widened so that all eight hold together at least about 95 times in 100 (Bonferroni's method).

**"Earns money" means only that night orders covered the cost of the night stores.** Company costs such as marketing, support and technology are not in the data, so it does not mean that Bengaluru is profitable.

### It depends on refunds

The official result does not deduct refunds, because the data do not say who bears them. These are the two approved sensitivities, for everyone paying ₹25. The first assumes that Zippto loses only its own 22% margin on the refunded goods. The ranges are widened in the same way:

| City | Official | Zippto loses 22% of refund value | Zippto loses all refund value |
|---|---|---|---|
| Bengaluru | +₹75,430, earns money | +₹46,640 (2,373 to 90,907), earns money | -₹55,433 (-1,01,828 to -9,037), **loses money** |
| Mumbai | -₹6,086, cannot tell | -₹30,530 (-71,870 to 10,809), cannot tell | -₹1,17,197 (-1,59,002 to -75,393), loses money |
| Gurugram | -₹2,26,502, loses money | -₹2,40,784 (-2,71,907 to -2,09,662), loses money | -₹2,91,421 (-3,25,608 to -2,57,233), loses money |
| Hyderabad | -₹2,10,871, loses money | -₹2,21,347 (-2,54,070 to -1,88,624), loses money | -₹2,58,490 (-2,91,726 to -2,25,254), loses money |

With free delivery, all four cities lose money in all three views. The two refund columns are not among the eight statements above.

**How fragile is Bengaluru's result?** Changing one thing at a time:

| | From here we cannot tell† | Here the result itself is zero† |
|---|---:|---:|
| Share of refund value that Zippto loses | 24% | 58% |
| Margin on goods, falling from 22% | 21.3% | 20.3% |
| Cost of the night stores | 6% higher | 15% higher |

Bigger changes of each kind turn the answer into "loses money". For example, if Zippto loses more than about 93% of refund value, the whole range is below zero and Bengaluru loses money.†

### Why do the cities differ?

Mostly because of how many users share a store. Contribution per user is nearly the same everywhere.

| City | Users | Night stores | Users per store | Contribution per user at ₹25 | Needed per user to cover the stores |
|---|---:|---:|---:|---:|---:|
| Bengaluru | 14,374 | 4 | 3,594 | ₹41.09 | ₹35.84 |
| Mumbai | 12,641 | 4 | 3,160 | ₹40.27 | ₹40.76 |
| Gurugram | 7,527 | 4 | 1,882 | ₹38.35 | ₹68.45 |
| Hyderabad | 7,458 | 4 | 1,865 | ₹40.81 | ₹69.08 |

"Needed" is the store cost divided by the users. Gurugram and Hyderabad have about half as many users for each store. Neither of the two fees closes that gap.

## Do the cities add up to the network figure?

Not exactly, and the difference is explained in full.

| | Four cities added up | Network projection (M4) | Difference |
|---|---:|---:|---:|
| Everyone pays ₹25 | -₹3,68,028.92 | -₹3,68,265.53 | **+₹236.61** |
| Everyone free | -₹8,92,395.04 | -₹8,92,315.77 | **-₹79.27** |

**The reason.** The network projection multiplies a group's average by all 42,000 users, so it counts the cities in the mix of that group. The city projections use the true mix of all users. The random draw made the two mixes slightly different.

The gaps are tiny beside the uncertainty. The 95% ranges of the network projections are -₹4,24,491 to -₹3,12,040 at ₹25 and -₹9,34,815 to -₹8,49,817 when free.

For one group, let *N* be all users, *N(c)* the users of city *c*, *m* the users in the group, *m(c)* those of them in city *c*, and *y(c)* their average contribution. Then:

- Cities added up: Σ *N(c)* × *y(c)* − store cost
- Network: *N* × Σ (*m(c)* / *m*) × *y(c)* − store cost
- Difference: Σ [*N(c)* − *N* × *m(c)* / *m*] × *y(c)*

The part in square brackets is how many more users a city has than the group's mix implies:

| Everyone pays ₹25 | Users | Users at the group's mix | More | × contribution per user | = Term |
|---|---:|---:|---:|---:|---:|
| Bengaluru | 14,374 | 14,304.76 | +69.24 | ₹41.09 | +₹2,845.27 |
| Mumbai | 12,641 | 12,566.64 | +74.36 | ₹40.27 | +₹2,994.66 |
| Gurugram | 7,527 | 7,631.61 | -104.61 | ₹38.35 | -₹4,012.47 |
| Hyderabad | 7,458 | 7,496.99 | -38.99 | ₹40.81 | -₹1,590.85 |
| **Total** | 42,000 | 42,000 | 0 | | **+₹236.61** |

| Everyone free | Users | Users at the group's mix | More | × contribution per user | = Term |
|---|---:|---:|---:|---:|---:|
| Bengaluru | 14,374 | 14,442.60 | -68.60 | ₹28.24 | -₹1,937.13 |
| Mumbai | 12,641 | 12,714.66 | -73.66 | ₹28.01 | -₹2,063.35 |
| Gurugram | 7,527 | 7,423.36 | +103.64 | ₹27.93 | +₹2,894.65 |
| Hyderabad | 7,458 | 7,419.38 | +38.62 | ₹26.58 | +₹1,026.56 |
| **Total** | 42,000 | 42,000 | 0 | | **-₹79.27** |

The total is small because contribution per user is similar in every city, so the pluses and minuses nearly cancel. Nothing is adjusted to make the totals agree. The difference and the terms are calculated separately, and the run stops if more than one paisa is left over.

## How did the effect move over the eight weeks?

> Descriptive and post hoc. These figures were chosen after the results had been seen. The ranges are ordinary 95% ranges, not widened for the number of figures, and they are not tests. The one planned test of a fade, on night orders, is in the M4 readout.

### Conversion

There is no data on visits, so "conversion" here means ordering at night. It can be counted in two ways, which answer different questions:

- **In the week:** the share of all users who ordered in that week. Someone who orders in three weeks is counted in each of them.
- **So far:** the share who had ordered at least once by the end of that week. It can only rise.

| Week | In the week: free | ₹25 | Difference in points (95% range) | So far: free | ₹25 | Difference in points (95% range) |
|---:|---:|---:|---|---:|---:|---|
| 9 | 8.57% | 6.61% | +1.96 (1.46 to 2.47) | 8.57% | 6.61% | +1.96 (1.46 to 2.47) |
| 10 | 8.14% | 6.75% | +1.40 (0.90 to 1.90) | 13.61% | 11.30% | +2.32 (1.69 to 2.95) |
| 11 | 7.67% | 7.09% | +0.58 (0.08 to 1.08) | 16.73% | 14.81% | +1.92 (1.22 to 2.62) |
| 12 | 7.48% | 6.75% | +0.74 (0.25 to 1.23) | 18.61% | 17.08% | +1.53 (0.80 to 2.26) |
| 13 | 7.31% | 6.78% | +0.53 (0.04 to 1.02) | 19.75% | 18.81% | +0.93 (0.18 to 1.69) |
| 14 | 7.54% | 6.89% | +0.65 (0.16 to 1.15) | 20.57% | 19.93% | +0.64 (-0.13 to 1.41), cannot tell |
| 15 | 7.19% | 6.77% | +0.42 (-0.07 to 0.91), cannot tell | 21.18% | 20.69% | +0.49 (-0.29 to 1.26), cannot tell |
| 16 | 6.92% | 7.17% | -0.24 (-0.73 to 0.25), cannot tell | 21.53% | 21.18% | +0.35 (-0.43 to 1.14), cannot tell |

| Ordered at least once in | Free | ₹25 | Difference in points (95% range) |
|---|---:|---:|---|
| Weeks 9 to 12 | 18.61% | 17.08% | +1.53 (0.80 to 2.26) |
| Weeks 13 to 16 | 17.60% | 17.34% | +0.26 (-0.47 to 0.99), cannot tell |
| Change between the halves | -1.01 (-1.36 to -0.66) | +0.26 (-0.12 to 0.64), cannot tell | -1.27 (-1.79 to -0.75) |

- **Free delivery's lead in first orders shrank.** It was 2.32 points after two weeks and 0.35 after eight. That would fit free delivery bringing some first orders forward. It does not prove it.
- **"Cannot tell" in week 16 does not mean that the effect is zero.** The data fit anything from 0.73 points fewer to 0.25 points more.
- **Eight weeks do not show a lasting habit,** nor do they rule one out.

### Money

Contribution per assigned user, before the cost of the night stores. Users who never ordered count as zero.

| Week | Free | ₹25 | Difference (95% range) |
|---:|---:|---:|---|
| 9 | ₹3.97 | ₹4.74 | -₹0.77 (-1.20 to -0.33) |
| 10 | ₹3.84 | ₹5.01 | -₹1.18 (-1.61 to -0.74) |
| 11 | ₹3.51 | ₹5.26 | -₹1.76 (-2.19 to -1.33) |
| 12 | ₹3.37 | ₹4.87 | -₹1.50 (-1.92 to -1.08) |
| 13 | ₹3.31 | ₹4.96 | -₹1.65 (-2.08 to -1.22) |
| 14 | ₹3.47 | ₹5.10 | -₹1.63 (-2.06 to -1.20) |
| 15 | ₹3.22 | ₹5.05 | -₹1.83 (-2.25 to -1.41) |
| 16 | ₹3.14 | ₹5.31 | -₹2.17 (-2.59 to -1.74) |
| **Weeks 9 to 12** | ₹14.68 | ₹19.88 | -₹5.20 (-6.22 to -4.18) |
| **Weeks 13 to 16** | ₹13.14 | ₹20.42 | -₹7.28 (-8.29 to -6.27) |
| **All eight weeks** | ₹27.82 | ₹40.30 | -₹12.48 (-14.16 to -10.80) |
| **Change between the halves** | -₹1.54 (-2.28 to -0.80) | +₹0.54 (-0.32 to 1.40), cannot tell | -₹2.08 (-3.22 to -0.94) |

**The loss per user grew as the extra orders shrank.** The fee is waived on every order, and fewer extra orders came in to make up for it. Free-delivery users ordered less in the second half: 0.352 orders per user, down from 0.395 (change of -0.054 to -0.031). For users who paid ₹25, we cannot tell whether orders changed (-0.006 to +0.016).

### What one night order earns

| | Free | ₹25 | Difference (95% range) |
|---|---:|---:|---|
| Contribution per night order | ₹37.26 | ₹61.99 | -₹24.73 (-25.87 to -23.59) |

Most of this gap is the ₹25 fee itself. It compares the orders of people who chose to order, so it describes the orders and does not measure an effect of the fee.

**The ₹2,300 nightly cost of a store is not in this table or in the ones on conversion and money.** Both groups used the same stores on the same nights. Splitting the cost between them would need an invented rule, and the answer would depend on that rule.

## Did each group pay the fee it was given?

| Group | Fee given | Delivered night orders | At that fee |
|---|---:|---:|---:|
| Free delivery | ₹0 | 15,754 | 15,754 |
| Control | ₹25 | 13,589 | 13,589 |

All did. So did all 1,253 cancelled night orders. A test on the real data checks them.

## What could be wrong

1. **The projections assume that nothing else changes.** Stores and riders can handle the orders, the store cost stays the same, the two groups did not affect each other, and users keep ordering in their own city, as all did here. The users of a city who had a fee stand for all of its users.
2. **The ranges cover one kind of chance only:** which users happened to get each fee. They do not cover another season, a new competitor or a wrong cost.
3. **The groups were not perfectly alike in Bengaluru.** Before launch, 85.0% of its ₹25 users had ordered, against 86.9% of its free users.† The projection does not adjust for this.
4. **Mumbai is not "at break-even".** Its result at ₹25 is close to zero, but anything from a loss of ₹49,000 to a gain of ₹37,000 fits the data.
5. **Do not compare the two fees by whether their ranges overlap.** The effect of the fee is tested in the M4 readout, for all cities together. City by city it is not tested here.
6. **Only ₹0 and ₹25 were tried.** The data say nothing about other fees.

## Evidence

| Check | Result |
|---|---|
| Checks on every run of `decision` | 159 of 159: the input files, 37 against M2, 67 against M4, 8 of Python against SQL, 45 reference values and a search for IDs |
| Python against SQL | 1,073 numbers compared, 0 differ. The largest gap is ₹0.0000000009 |
| Automated tests | 1,459 pass, 9 of them simulations, with 99% of the code covered and all of the new code. This stage added 155 |
| All five commands, run twice | Identical files. Raw files, `experiment.json`, the 12 answers and every other earlier output unchanged |
| Deliberate errors | 76 planted in scratch copies. The tests notice 75, one of them only on the real data. The last cannot change a result |

- **The SQL is a separate calculation,** in `sql/checks/fee_decision.sql`. It starts from the supplied files and reaches each figure another way. For example, it gets each average and range from sums and sums of squares, and the city mix from the other group's users. It also calculates the ranges, which the M4 SQL does not.
- **What Python and SQL share** is the supplied data, the approved definitions and costs, and the statistical method. An error in those would show in both.
- **Reference values.** Some were found by an audit with its own scripts before this code existed. The others were recorded after the first run. Those guard against later changes and are not evidence that the first run was right.

### Independent reviews

Claude Opus 5.6 wrote and corrected everything. The reviewers are separate AI agents that only read and reported. The statistics and SQL reviewers recalculated the results with their own scripts, and every figure matched.

| Reviewer | Critical | High | Medium | Low |
|---|---:|---:|---:|---:|
| Statistics | 0 | 1 | 5 | 3 |
| SQL | 0 | 0 | 1 | 7 |
| Python | 0 | 0 | 1 | 8 |
| Statistics, on the fixes and this report | 0 | 0 | 5 | 7 |
| SQL, on the fixes | 0 | 0 | 0 | 3 |
| Python, on the fixes | 0 | 0 | 0 | 1 |
| Code and documents, on everything | 0 | 1 | 5 | 8 |

- **No reviewer found a wrong figure in the results.** Two figures in the first draft of this report were wrongly rounded, and are corrected.
- **The first high finding** was that Bengaluru's gain must never be stated without its conditions. It now stands beside both refund views.
- **The second** was a false sentence in the first draft of this report about how much refund loss Bengaluru can bear. It is corrected, and a test works out each limit.
- **All medium findings are fixed,** except one that was a choice: the effect of the fee is not tested city by city, because the experiment was planned without those comparisons. The statistics reviewer accepted this.
- **Low findings left as they are:** a damaged M4 results file stops the run with a technical error and not a clear message, and the weeks of each half are listed in two places, which a check compares.
