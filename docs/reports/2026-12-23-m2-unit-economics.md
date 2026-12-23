# M2 Report: Exploratory Analysis and Unit Economics

**Date:** 23 December 2026. **Dataset:** v1.1, raw files unchanged. **Period:** 28 September to 22 November 2026, 56 nights since launch.

**Result:** the night service lost **₹6,31,513**, or **₹21.52 per order**. Every target number in the approved [plan](../plans/2026-12-23-m2-unit-economics-plan.md) was reproduced, and all 246 checks pass.

To reproduce: `python -m nightowl.pipeline clean`, then `python -m nightowl.pipeline economics`

Definitions are in Part 2 of the plan and were approved as D15 to D18. "Night" means midnight to 03:59 IST.

## From order value to margin

There were 29,343 night orders and 1,44,383 day orders.

| | Night total | Per night order | Per day order |
|---|---|---|---|
| Order value (GMV) | ₹1,39,40,154 | ₹475.08 | ₹575.30 |
| 22% margin on goods, after discounts | ₹29,96,857 | ₹102.13 | ₹123.99 |
| + Delivery fee | ₹3,39,725 | ₹11.58 | ₹15.00 |
| − Rider | ₹17,01,894 | ₹58.00 | ₹34.81 |
| − Packaging | ₹2,05,401 | ₹7.00 | ₹7.00 |
| **= Direct contribution** | **₹14,29,287** | **₹48.71** | **₹97.17** |
| − Night store cost, ₹2,300 × 896 | ₹20,60,800 | ₹70.23 | not in the data |
| **= Contribution margin** | **-₹6,31,513** | **-₹21.52** | |
| If Zippto also loses 22% of refund value | -₹7,14,893 | -₹24.36 | |
| If Zippto loses all refund value (downside) | -₹10,10,512 | -₹34.44 | |

Night orders pay for themselves but not for the open store. Two things drive the loss: too few orders in each store, and a rider cost ₹23.19 per order higher than by day.

## By city

| City | Night orders | Margin per order | 95% range | Orders per store per night | Needed to break even | Nights a store covered its cost |
|---|---|---|---|---|---|---|
| Bengaluru | 10,070 | -₹1.77 | -3.39 to -0.14 | 45.0 | 46.6 | 98 of 224 |
| Mumbai | 8,973 | -₹9.41 | -11.12 to -7.79 | 40.1 | 47.9 | 42 of 224 |
| Gurugram | 5,239 | -₹50.65 | -53.07 to -48.22 | 23.4 | 48.2 | 0 of 224 |
| Hyderabad | 5,061 | -₹52.14 | -56.27 to -47.92 | 22.6 | 46.3 | 1 of 224 |

- **Hyderabad has the lowest margin, but it is not clearly worse than Gurugram.** The difference is ₹1.49 per order, with a range from -₹6.14 to +₹3.16.
- **Bengaluru: Close to break-even over eight weeks, but losing about ₹4 per order in the last four weeks.** It went from +₹0.56 to -₹4.28 per order. The range for that change, -₹7.82 to -₹1.85, leaves out zero. The trend is still uncertain: the split into halves was chosen after seeing the data, and the final week improved to -₹0.67. Resampling whole weeks gives an eight-week range of -₹4.19 to +₹0.39, which includes zero and is probably still too narrow.
- No other city shows a clear change between the two halves.

## By hour

| Hour | Orders | Direct contribution per order | Margin, official | Margin, store cost split equally by hour |
|---|---|---|---|---|
| 00 | 12,281 | ₹48.85 | -₹21.24 | ₹6.90 |
| 01 | 8,796 | ₹48.20 | -₹21.84 | -₹10.38 |
| 02 | 5,303 | ₹48.93 | -₹21.55 | -₹48.22 |
| 03 | 2,963 | ₹49.24 | -₹21.68 | -₹124.64 |

The official method shares the store cost by order, so every hour looks alike. The equal split shows that the later hours have too few orders. It does not say what closing at 02:00 would save, because the data does not show whether the ₹2,300 would fall.

## Other findings

| Question | Answer |
|---|---|
| Is night delivery better? | On-time is 80.31% at night and 66.58% by day, but the promises differ: 15 and 10 minutes. The average is 12.5 minutes at night and 9.1 by day. Within 10 minutes: 28.35% and 66.58%. Within 15 minutes: 80.31% and 96.79% |
| Are night baskets smaller? | Yes. The median is ₹429 at night and ₹520 by day |
| Are refunds higher? | Yes. 2.72% of order value at night, 1.81% by day |
| Are more orders cancelled? | Yes. 4.10% at night, 2.49% by day |
| Do a few customers drive nights? | No. 8,968 customers placed 3.3 orders each on average. The top 10% placed 20.4% |
| Are night orders growing? | No. 3,946 in the first week after launch and 3,538 in the eighth. Day orders were flat. The cause belongs to the experiment (M4) |
| Which stores make money? | One of 16, by ₹637 over 56 nights. That is not proof of a profitable store |

## Store-count scenario (hypothetical)

This is what margin per order would be if the same orders came from fewer stores. It is not a forecast or a recommendation to close stores.

| City | 4 stores (today) | 3 stores | 2 stores |
|---|---|---|---|
| Bengaluru | -₹1.77 | ₹11.02 (rarely or never seen) | ₹23.81 (rarely or never seen) |
| Mumbai | -₹9.41 | ₹4.95 (rarely or never seen) | ₹19.30 (rarely or never seen) |
| Gurugram | -₹50.65 | -₹26.07 | -₹1.49 |
| Hyderabad | -₹52.14 | -₹26.69 | -₹1.24 |

**Assumptions, none of them tested by the data:** no orders are lost, delivery stays as fast, rider cost does not rise, and a closed store saves its full ₹2,300.

**Warning:** every profitable cell needs an average of more than 52 orders per store per night. 95% of store-nights had 52 or fewer, and the busiest had 66.

## Evidence

| Check | Result |
|---|---|
| Checks on the real data | 246 of 246: 39 on inputs, totals and the second calculation, 204 plan targets, 3 searches for order or customer IDs |
| Plan targets | 157 fixed numbers match to the precision given in the plan. 47 range ends match within the agreed ₹0.25; the largest gap is ₹0.16 |
| Second calculation in SQL | Every cell of 14 tables agrees |
| Exploratory tables | A separate one-off SQL calculation agrees on all 462 cells. It is not part of the pipeline |
| Automated tests | 539 pass, with 99% of the code covered |
| Deliberate errors in a scratch copy | 60 of 60 noticed. The first run noticed 48 of 55, which led to new tests |
| Same input, run twice | Identical files |
| Raw files and cleaned orders | Unchanged |
| Charts | Looked at in a browser on a desktop screen. The weekly chart is cramped on a phone |

**The ranges depend on random draws,** so they differ slightly from the plan's. The seed is fixed, so reruns give the same numbers. One target is close to the limit: the plan has 5.28 for the high end of Hyderabad's change, and the value averages about 5.1 to 5.2 over many draws. The fixed seed passes, but **14 of 60 other seeds failed a range check, all on Hyderabad's half-period figures.** No conclusion changes, because that range includes zero by a wide margin. The exact ends of the ranges are therefore **not** stable across seeds, and should be read as approximate. I did not change the target or the limit. A change would be the owner's decision.

**Why it happens** (looked into after M2 was accepted, with 200 further seeds, for the first- and last-four-week figures only): two things add up.

- **Random noise.** Hyderabad's change is the widest range, and with 10,000 draws its ends move by about ₹0.11 to ₹0.12 from one seed to the next. That is nearly twice as much as for Gurugram, and nearly three times as much as for Bengaluru and Mumbai.
- **An off-centre target.** The plan's 5.28 came from one such run. With 200,000 draws the value settles at about 5.16, so the target sits ₹0.12 too high and uses up half of the limit.

In that test the high end missed the limit for 10% of seeds and the low end for 4%. No other city's figures missed it. With 200,000 draws the ends move by about ₹0.03, and none of 12 seeds missed. More draws would therefore cure it without a wider limit, but that changes an approved setting, so it is left to the owner.

## Independent reviews

Claude Opus 5.6 wrote and corrected everything. The reviewers are separate AI agents that only read and reported. I confirmed each finding before accepting it.

| Reviewer | When | Critical or high | Medium | Low |
|---|---|---|---|---|
| Database | After the calculations and checks | 0 | 2 | 5 |
| Python | After the calculations and ranges | 0 | 0 | 3 |
| Statistics | After the ranges | 0 | 3 | 2 |
| Code | After the charts and page | 0 | 3 | 8 |
| Security | Before the commit | 0 | 1 | 1 |

The database reviewer reproduced Part 3 of the plan with its own SQL from the raw files. The statistics reviewer ran its own 200,000 draws and came within ₹0.17 of every range. No reviewer found a wrong result.

| Finding | Raised by | Severity | Outcome |
|---|---|---|---|
| A changed order column, such as city or order value, could pass the checks | Database | Medium | Every column is now checked |
| Store cost could be labelled shared or idle on the wrong night and pass | Database | Medium | Now checked for each store-night |
| The test for resampling by week was too weak to catch a wrong method | Statistics | Medium | Stronger test added |
| Saved ranges were not compared with the plan | Statistics | Medium | Now a check (U13) and a test on the real data |
| The ₹0.25 limit passes for Hyderabad only with some seeds | Statistics | Medium | Not changed. Explained above |
| The page said "every figure passed the checks", which was too strong for the exploratory tables | Code | Medium | Reworded |
| The page said the eight-week figures hide changes in every city. Only Bengaluru's change is clear | Code | Medium | Reworded |
| The page blamed the loss on low volume alone | Code | Medium | Rider cost added as a second cause |
| The release checklist did not list the new files that hold draft answers | Security | Medium | Added |
| Rounding could decide wrongly when a store earned exactly ₹2,300 | Python | Low | Fixed and tested |
| Some fields of cancelled orders were not checked | Database | Low | Every field is now checked |
| An ID beside an underscore or an escaped line break could be missed by the ID search | Database, security | Low | Fixed and tested |
| A city with no orders or no night store stops the run | Database | Low | Left. Stopping is safe, and the dataset is fixed |
| An extra night added to both calculations would agree with itself | Database | Low | Left. The plan targets catch it |
| The range code does not reject bad input itself | Statistics | Low | Left. An earlier check stops the run first |
| Labels, wording, a missing column and small gaps in tests | All except security | Low | Fixed |

**Closing check.** The database, statistics and code reviewers looked again at their findings. All are settled except the two statistics points marked as not changed or left above, which that reviewer accepts as limits. They found nothing new above low severity. Their four new wording points about the review page are fixed. The security reviewer checked the updated release checklist and asked for one more row, which is added.

## Files not listed in the plan

The plan's scope did not change, but five extra files keep the others short: `nightowl/targets.py` (the plan's numbers), `nightowl/review.py` and `nightowl/templates/review.html` (the review page), `tests/test_review.py` and `tests/test_economics_pipeline.py`.

## Limits

- Day store cost is not in the data, so full day profit is unknown.
- The ₹2,300 is one figure for every store. Real costs probably differ.
- What happened to refunded goods, and the cost of cancelled orders, are unknown.
- 54% of night orders had free delivery because of the experiment. The night margin is for this mix, not for either policy alone. M4 separates them.
- Eight weeks cannot show seasonal effects.
- Comparisons between cities, hours, and day and night describe what happened. They do not prove causes.
- The ranges do not cover trends, wrong cost assumptions or future changes in demand.
- SQL and Python follow the same approved definitions, so agreement does not prove the definitions are right.
