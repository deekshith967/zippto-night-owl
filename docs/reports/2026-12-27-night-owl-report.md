# Zippto Night Owl: Does Night Delivery Pay?

**India AI Open, Round 2, Data Analyst (Build).** Report of 27 December 2026. Dataset v1.1.

## Summary

Zippto delivers groceries in ten minutes. On 28 September 2026 it began delivering from midnight to 4 AM in four cities, and waived the ₹25 night delivery fee for a random half of its users. The CFO thinks nights burn cash. Growth says they build a habit.

**The CFO is right about the first eight weeks, and Growth's claim is not shown.**

- **Nights lost ₹6,31,513,** or ₹21.52 per order. An order earns ₹48.71 before store costs, but the night store costs ₹70.23 per order.
- **Free delivery made it worse.** It caused 14.9% more night orders per user, but ₹12.48 less contribution per user, before store costs. The extra orders also faded: from 36.6% in the first week to about 0% in the last.
- **Cities differ.** With the ₹25 fee, Bengaluru is projected to cover its night stores, before refunds. For Mumbai we cannot tell. Gurugram and Hyderabad would still lose money.

**We recommend** ending free night delivery and charging ₹25. Keep Bengaluru on conditions, run a limited trial in Mumbai, and do not continue as now in Gurugram and Hyderabad.

**How sure we are.** Only the effect of the fee comes from a randomised experiment. We call it causal on two conditions: the two groups did not affect each other, and their small differences before launch did no harm. The losses are observed. The city results at ₹25 are projections. Nothing here shows what launching night delivery itself changed, because the launch was not randomised.

**Words used.** *Night* is 00:00 to 03:59 Indian time (IST). *Contribution* is 22% of the order value after discounts, plus the delivery fee, minus the rider and ₹7 of packaging. *Margin* is contribution minus the night store cost of ₹2,300 per store and night. A *95% range* holds the values that fit the data. If it includes zero, we cannot tell.

## 1. Data quality (M1)

The raw file has 3,40,249 rows. After cleaning, **3,16,981 delivered orders** remain, worth ₹17,96,31,206.20. Every raw row is accounted for.

| Issue | Rows affected | Fix | Rows removed | Rows left |
|---|---:|---|---:|---:|
| Raw file | | | | 3,40,249 |
| Time recorded in UTC | 1,02,224 | Converted to IST | 0 | 3,40,249 |
| City spelled another way (9 spellings) | 1,02,359 | Mapped to four names | 0 | 3,40,249 |
| Order recorded twice | 3,702 | Kept one copy | 3,702 | 3,36,547 |
| Test order | 917 | Removed | 900 | 3,35,647 |
| Refund on its own negative row | 10,128 | Attached to its order | 10,005 | 3,25,642 |
| Cancelled order | 8,793 | Excluded | 8,661 | **3,16,981** |

One row can have several issues, so "removed" can be smaller than "affected".

**The time zone matters most for a midnight question.** Without the conversion, 3,413 orders would fall in the night hours before night delivery existed. After it, none do. Of the 10,128 refund rows, 123 were second copies. Counting them would have overstated refunds by ₹40,235.69.

## 2. Unit economics (M2)

**Are night orders margin-positive?** Before store costs, yes. After them, no.

| Average order since launch | Night | Day |
|---|---:|---:|
| Order value (GMV) | ₹475.08 | ₹575.30 |
| − Discount | ₹10.84 | ₹11.73 |
| = Net revenue after discounts | ₹464.24 | ₹563.57 |
| 22% margin on it | ₹102.13 | ₹123.99 |
| + Delivery fee | ₹11.58 | ₹15.00 |
| − Rider | ₹58.00 | ₹34.81 |
| − Packaging | ₹7.00 | ₹7.00 |
| **= Contribution before store costs** | **₹48.71** | **₹97.17** |
| − Night store, ₹2,300 per store and night | ₹70.23 | not in the data |
| **= Margin after store costs** | **-₹21.52** | |

![What an average night order earns and costs](images/2026-12-27-order-build-up.svg)

*Average night order, 28 September to 22 November 2026, both fees in use. Observed.*

Two things drive the loss: too few orders for each open store, and a rider who costs ₹23.19 more per order than by day. A day order earns ₹97.17, but the data has no day store cost, so the two are not like for like.

![Margin per night order by city](images/2026-12-27-city-margin.svg)

*Margin per night order after store costs, with 95% ranges. Observed.*

Hyderabad has the lowest figure, but it is **not proven to be worse than Gurugram**: the gap is ₹1.49 per order, with a range from -₹6.14 to +₹3.16.

Margin per night order by city and hour:

| City | 00:00 to 00:59 | 01:00 to 01:59 | 02:00 to 02:59 | 03:00 to 03:59 |
|---|---:|---:|---:|---:|
| Bengaluru | -₹1.42 | -₹2.66 | -₹1.03 | -₹1.88 |
| Mumbai | -₹9.23 | -₹9.40 | -₹10.43 | -₹8.35 |
| Gurugram | -₹51.21 | -₹50.70 | -₹50.17 | -₹49.27 |
| Hyderabad | -₹52.16 | -₹52.90 | -₹50.72 | -₹52.47 |

The hours look alike because the one nightly store bill is shared out by orders. Closing a single hour would not by itself save its share.

**Refunds are not deducted,** because the data does not say who bears them. If Zippto also loses its 22% margin on refunded goods, the night margin is -₹24.36 per order. If it loses all refund value, it is -₹34.44.

## 3. The 12 questions (M3)

All but questions 1, 10 and 11 cover orders since launch. Each query is a file in `sql/` and runs from the supplied files alone. The answers beside the full text of their queries are in `outputs/answers_with_queries.md`.

| # | Question | Answer | Query |
|---:|---|---|---|
| 1 | Delivered orders after cleaning, 16 weeks | 3,16,981 | `q01.sql` |
| 2 | Net GMV by city, ranked | Bengaluru ₹3,21,23,771.74; Mumbai ₹2,91,64,027.49; Gurugram ₹1,70,17,372.66; Hyderabad ₹1,68,15,852.52 | `q02.sql` |
| 3 | Night share of orders | 16.89% | `q03.sql` |
| 4 | Average order value | Night ₹475.08; day ₹575.30 | `q04.sql` |
| 5 | On-time deliveries | Night 80.31%; day 66.58%. The promise differs: 15 minutes at night, 10 by day | `q05.sql` |
| 6 | Contribution margin per order | Night -₹21.52 after night store cost; day ₹97.17 before store costs | `q06.sql` |
| 7 | City with the most negative night margin | Hyderabad, -₹52.14 per order. Not proven worse than Gurugram | `q07.sql` |
| 8 | Night repeat rate | 85.72% | `q08.sql` |
| 9 | Refund rate, by value | Night 2.72%; day 1.81% | `q09.sql` |
| 10 | Duplicate rows removed | 3,702 | `q10.sql` |
| 11 | Raw rows stamped in UTC | 1,02,224 | `q11.sql` |
| 12 | Night orders per assigned user | Free 0.7467; ₹25 0.6501; lift +14.85% | `q12.sql` |

Python and SQL calculate each answer separately and agree on all 12. The organisers' own solution is not public, so we have not compared our answers with it.

## 4. The experiment (M4)

**Design.** All 42,000 users could order at night. A random half (21,098) paid nothing for night delivery, and the others (20,902) paid ₹25. So the experiment measures the **price** of night delivery, not the launch. We count every assigned user, also those who never ordered.

**Were the groups alike?** Nearly. Group sizes, city mix, and orders and order value before launch are close. The free group had joined 2.95 days later on average, and 1.05 points more of its users had ordered before. Taken together, a gap this large would come up by chance about once in 1,000 fair draws (p = 0.001). The gaps are small, and adjusting for them hardly changes the results: the main effect goes from +0.0966 to +0.0969 orders per user.

| Measure | Free | ₹25 | Difference (95% range) | p | Reading |
|---|---:|---:|---|---:|---|
| Frequency: night orders per user | 0.7467 | 0.6501 | +0.0966 (0.0670 to 0.1262) | < 0.001 | Causal: raised by 14.9% (10.2% to 19.7%) |
| Conversion: ordered at night at least once | 21.5% | 21.2% | +0.35 points (-0.43 to 1.14) | 0.755 | No effect shown |
| Average night order value | ₹475.54 | ₹474.54 | +₹0.99 (-₹4.21 to ₹6.19) | 0.755 | No difference shown. Compares only those who ordered |
| Night contribution per user, before store costs | ₹27.82 | ₹40.30 | -₹12.48 (-₹14.16 to -₹10.80) | < 0.001 | Causal: lowered by 31.0% |

The p-values of the last three are raised for testing three measures (Holm's method). "Conversion" means ordering at least once, because the data has no visits. "Causal" rests on the two conditions named in the summary.

**Why more orders earned less.** The extra orders added ₹5.99 per user, but free delivery earned less on every order and took away ₹18.46. Free delivery would have needed about 66% more orders to earn as much as the fee. This figure is indicative.

**The novelty effect.** The gain fell from 22.4% in the first four weeks to 7.5% in the last four. The planned test of this fade is clear (p < 0.001). The weekly figures had been seen before that test was written down, so it is not a pre-registration.

![Extra night orders per user with free delivery, by week](images/2026-12-27-weekly-lift.svg)

*Lift in night orders per user, free against ₹25, with 95% ranges. Week 9 is the first week after launch.*

The last week does not prove that the gain is gone: anything from -7.5% to +7.8% fits the data.

**Does it build a habit?** The data does not show it, and does not rule it out. The repeat rate of 85.72% counts any second night order within eight weeks, with or without the free fee. That is not a long-term habit.

**Could the experiment be wrong?** Yes. Both groups shared stores and riders, so one may have affected the other. The small differences before launch may hide others we cannot see. Only two fees were tried, in one season.

## 5. City by city at ₹25

![Projected eight-week result of each city at ₹25](images/2026-12-27-city-at-25.svg)

*Result after store costs over the eight weeks, if everyone had paid ₹25. Projected, before refunds. The ranges are widened so that all statements about cities hold together.*

| City | If everyone pays ₹25 (widened range) | If everyone is free (widened range) |
|---|---|---|
| Bengaluru | +₹75,430 (₹29,383 to ₹1,21,478) | -₹1,09,314 (-₹1,43,947 to -₹74,680) |
| Mumbai | -₹6,086 (-₹49,088 to ₹36,917) | -₹1,61,126 (-₹1,93,378 to -₹1,28,874) |
| Gurugram | -₹2,26,502 (-₹2,59,065 to -₹1,93,940) | -₹3,04,977 (-₹3,30,788 to -₹2,79,166) |
| Hyderabad | -₹2,10,871 (-₹2,44,460 to -₹1,77,282) | -₹3,16,978 (-₹3,41,741 to -₹2,92,216) |

These are **projections, not measured effects**. The experiment did not test the fee in each city. They assume that the two groups did not affect each other, that the users of a city who paid ₹25 stand for all its users, that stores and riders can cope, and that costs stay the same. For all cities together, the projection is -₹3,68,266 at ₹25 and -₹8,92,316 if delivery is free.

**Bengaluru's gain is fragile.** It is +₹75,430 before refunds, +₹46,640 if Zippto loses 22% of refund value, and -₹55,433 if it loses all. The main reason why cities differ is the number of users for each store: about 3,600 in Bengaluru, and about 1,900 in Gurugram and Hyderabad.

## 6. The dashboard (M5)

A Streamlit app with twelve pages. It reads only grouped results and holds no customer or order rows.

| Page | What it answers |
|---|---|
| Overview | Do nights pay, and why not? |
| Decision | What we recommend, on which conditions, and what would change it |
| Unit economics | How an order becomes a margin, step by step |
| Cities and fee | Each city today, at ₹25 and free |
| Experiment | Free against ₹25, week by week |
| Explore | Orders, GMV, average order value, margin per order, repeat rate and on-time %. Filters for city, hour band, week and experiment group, with drill-down to a store |
| Official answers | The 12 answers with their queries, and a file to download |
| Data quality | What was wrong with the data and how it was fixed |
| AI judgment | Where AI helped, who checked it, and where it was wrong |
| Bonus: Day habit, Forecast, Ask the data | See section 9 |

Small groups are hidden, and so is any figure that would give a hidden one back. The app stops if a result file differs from the approved version.

## 7. Recommendation to the CFO (M6)

The full text is the one-page CFO memo. It is the last page of the PDF of this report, and a file of its own: `docs/reports/2026-12-27-cfo-memo.pdf`.

**Decision:** end free night delivery and charge ₹25. Then decide city by city.

| City | Action | Why |
|---|---|---|
| Bengaluru | Keep nights at ₹25, on conditions | We can say that it would cover its night stores only while Zippto loses less than about 24% of refund value. Up to about 58% the projection itself is still a gain |
| Mumbai | Limited trial at ₹25, with length and stop level agreed first | The projection's 95% range includes both a gain and a loss |
| Gurugram, Hyderabad | Do not continue as now | Neither fee covers the night stores. A pause pays only if it avoids more than about ₹1,289 and ₹1,359 per store and night, before refunds and if none of the orders move to the day |

**The conditions for Bengaluru:** the refund share stays below about 24%, and four-week contribution stays above an agreed stop level. Nights there become a trial if the refund share is higher, if the goods margin is about 21.3% or less, or if a store costs about 6% more (about 1% if 22% of refund value is lost). If the projection turns into a loss, do not continue as now.

**Three pieces of evidence:** free delivery cost ₹12.48 of contribution per user, before store costs (causal). Nights lose ₹21.52 per order (observed). The loss runs from ₹1.77 per order in Bengaluru to ₹52.14 in Hyderabad (observed).

**Main risks:** who bears refunds, and which store costs can really be avoided, are not in the data. In its last four weeks Bengaluru lost ₹4.28 per order with both fees in use. That trend is uncertain: its final week improved to -₹0.67. A pause may lose customers.

**First steps:** charge the fee. Finance confirms the refund share and the avoidable store cost. Stop levels are agreed before the Mumbai trial. Each open city is reviewed every four weeks.

## 8. AI judgment (M7)

The full text is in `docs/reports/2026-12-27-ai-judgment.md`, and every recorded mistake is in `docs/ai_log.md`.

**Where AI helped.** An AI, Claude Opus 5.6 in Claude Code, proposed the definitions, wrote the code, SQL, tests and texts, and drafted the recommendation. The project owner approved the definitions and the phases.

**How it was checked.** Python and SQL calculate the results separately. A further script, also written by the AI, worked out 233 experiment figures from the raw files, and none differed. It handled user-level rows and was not kept, so nobody can run it again. The 3,713 automated tests pass. Other AI agents reviewed the work and planted errors to test the tests. These reviewers are not human and share many blind spots with the AI that wrote the code.

**Where it was wrong.** The AI wrote that nights lose money "under either fee". That is true for the four cities together, but it hid that Bengaluru could cover its night stores at ₹25. The AI's own audit found this when it worked out each city. Its first correction left out that the gain depends on refunds. A separate report by city now gives the full picture, and the gain is always shown with its conditions. The first report still has the sentence, which is correct for all cities together. **The lesson:** a correct total can still hide the answer that matters.

## 9. Bonus analyses

These came after the main analysis. They change none of its results.

**Do night users order more during the day? The data does not show it.** Users with free nights placed 3.45 day orders in weeks 9 to 16, and those who paid ₹25 placed 3.42. The difference is +0.03 per user (95% range -0.03 to +0.09). This comparison is randomised, but it compares free with paid nights, not nights with none. Night customers, who chose to order at night, went from 3.45 to 3.44 day orders, and the others from 3.40 to 3.44 (observed). After adjusting for earlier differences, two side measures just exclude zero. Corrected for looking at four measures, neither stays clear.

**Four-week forecast: about 14,200 night orders** from 23 November to 20 December 2026, with a 95% range of 12,700 to 15,600. The last four weeks had 14,280. We tested two ways on 14 overlapping test weeks inside the data:

| Average error | By night | By week |
|---|--:|--:|
| Our way: 14-night level × weekday | 4.0% | 3.0% |
| Simple: last week repeated | 4.7% | 2.6% |

Ours had to win on both, so we show the simple one. The forecast itself is not scored, because the data ends on 22 November. It leaves out growth, festivals and weather.

**Ask the data** is a chat page. Fixed rules turn a question into a figure that the dashboard already has. It uses no AI and writes no SQL. If it does not understand a word, it gives no figure and names the word.

## 10. Limits

- **The rules may be wrong.** The 22% goods margin and ₹2,300 per store and night come from the cost sheet. They were not measured.
- **Eight weeks are short.** Other seasons, other fees and competitors are not covered.
- **Full profit is unknown.** Day store costs and company costs are not in the data.
- **The ranges cover chance only,** not the risk that an assumption is wrong.
- **Nobody recalculated every number by hand.** The checks above are programs and AI reviewers.

## 11. Where to find the evidence

| What | Where in the repository |
|---|---|
| Answers and queries | `outputs/answers.csv`, `outputs/answers_with_queries.md`, `sql/` |
| Full reports on M1 to M4 and the cities | `docs/reports/` |
| Bonus results | `bonus/` |
| Decisions and definitions | `DECISIONS.md` |
| How to install, run and test | `README.md` |

The repository holds no raw data and no customer or order records.
