# M2 Plan: Exploratory Analysis and Unit Economics

**Status:** approved and carried out on 23 December 2026, with the four decisions in Part 12. Results are in the [M2 report](../reports/2026-12-23-m2-unit-economics.md).

**Goal:** show where night orders make or lose money, by city and hour, with every rupee traceable to the cleaned orders and the cost files.

**Method:** Python calculates the results. Separate SQL calculates them again. Files are written only if both agree and every check passes, as in M1.

**Spec:** [design document](../design/2026-12-23-night-owl-design.md), sections 3.2 to 3.6 and 7.2, and [DECISIONS.md](../../DECISIONS.md). **Input:** the approved [M1 result](../reports/2026-12-23-m1-data-quality.md).

**In scope:** order economics, store-night costs, the margin build-up, refund views, break-even volumes, uncertainty ranges, and exploratory tables and charts.

**Out of scope:** the 12-answer table and its query files (M3), any comparison of the experiment groups (M4), the dashboard (M5), forecasts and chat. M2 calculates the figures that questions 1 to 7 and 9 need, so M3 only has to present them.

---

## Part 1. What the first look at the data shows

These figures come from read-only queries, done in both SQL and pandas. They are targets for the code, not final results.

1. **No city makes money at night over the eight weeks, but the gaps are large.** Bengaluru is close to break-even at -₹1.77 per order. Mumbai loses ₹9.41. Hyderabad and Gurugram lose about ₹50.
2. **Bengaluru is getting worse.** It made ₹0.56 per order in the first four weeks and lost ₹4.28 in the last four. Orders per store fell from 46.7 to 43.3 a night between the same periods, while earnings per order held steady. No other city shows a clear trend.
3. **Orders cover their own costs, but too few reach each store to pay the ₹2,300.** Each night order earns about ₹49 before the store cost, and this barely changes by city. A store needs about 47 orders a night. Hyderabad gets 23. Low volume explains the gap between cities. Higher rider cost also matters: ₹58.00 at night against ₹34.81 by day adds up to ₹6.80 lakh, more than the whole night loss of ₹6.32 lakh.
4. **Later hours are weaker, but the official method hides it.** When the store cost is shared by order, every hour looks about the same (-₹21 to -₹22). When it is shared equally across the four hours, midnight earns ₹6.90 per order and 3 AM loses ₹124.64.
5. **Night orders look more punctual, but they are slower.** On-time is 80.31% at night and 66.58% by day. Night orders are promised in 15 minutes and day orders in 10. The actual averages are 12.5 and 9.1 minutes.
6. **"Hyderabad is the worst city" is the official answer, but the gap is within normal variation.** It trails Gurugram by ₹1.49 per order, with a range from -₹6.12 to +₹3.19. Decisions should treat the two alike.

## Part 2. Definitions

Times are IST and use the order's own time. "Since launch" is 28 September to 22 November 2026: 56 nights. Week 1 starts on Monday 3 August, so night delivery covers weeks 9 to 16.

| Measure | Definition |
|---|---|
| Night | 00:00:00 to 03:59:59. Everything else is day |
| Hour bands | `00`, `01`, `02`, `03`, `04-05`, `06-11`, `12-16`, `17-21`, `22-23` |
| Net revenue | 22% × (GMV − discount) + delivery fee |
| Direct contribution | Net revenue − rider cost for the order's hour − ₹7 packaging |
| Store cost | ₹2,300 for each night-enabled store on each night, with or without orders: 16 × 56 = 896 store-nights, ₹20,60,800 |
| **Contribution margin (official)** | Direct contribution − store cost |
| Day margin | Direct contribution only, always labelled "before store costs" |
| Margin per order | Total margin ÷ total orders |
| Net GMV | GMV − refunds |
| Refund rate | Refund value ÷ GMV, by the original order's hour |
| On-time | Delivered minutes ≤ promised minutes |
| Break-even orders per store per night | ₹2,300 ÷ direct contribution per night order. If that contribution is zero or negative, or there are no orders, the result is "cannot be calculated" |

**Rules that prevent common mistakes**

- **Ratios are always total ÷ total.** Averaging the 896 store-night averages gives -₹31.58 instead of the correct -₹21.52, because small nights would count as much as busy ones.
- **Refunds do not change the official margin.** The cost sheet does not deduct them. Two extra views do: 22% of refund value (main) and 100% (cautious downside, not a proven loss).
- **Night and day margins are not like for like,** because the data has no day store cost. The fair comparison is direct contribution: ₹48.71 at night, ₹97.17 by day.
- **Nothing is rounded until it is displayed.**
- **An empty group shows "no orders",** never zero.

### How the ₹2,300 is shared across hours

| View | Method | Use |
|---|---|---|
| Official | Split across that store-night's orders | Follows the cost sheet: "spread over that store-night's orders" |
| Equal hours | ₹575 for each of the four hours on every store-night, even an hour with no orders | Sensitivity, shown beside it |

In the official view, a store-night with no orders keeps its ₹2,300 on a separate "idle" line. Hour tables include that line, so they add up to the city total. The equal-hours view needs no idle line. No empty store-nights exist in this data, but the rule is tested. Neither view proves that closing earlier would save money, because the ₹2,300 is given as one cost for the whole night.

## Part 3. Numbers the code must reproduce

If a result differs, I stop, find the cause and report it. The target is not edited to make a check pass.

**Orders since launch:** 173,726, of which 29,343 are night (16.89%) and 144,383 are day.

**From GMV to margin**

| | Night total | Per night order | Per day order |
|---|---|---|---|
| GMV | ₹1,39,40,154 | ₹475.08 | ₹575.30 |
| Discount | ₹3,18,079 | ₹10.84 | ₹11.73 |
| 22% margin on goods | ₹29,96,857 | ₹102.13 | ₹123.99 |
| + Delivery fee | ₹3,39,725 | ₹11.58 | ₹15.00 |
| − Rider | ₹17,01,894 | ₹58.00 | ₹34.81 |
| − Packaging | ₹2,05,401 | ₹7.00 | ₹7.00 |
| **= Direct contribution** | **₹14,29,287** | **₹48.71** | **₹97.17** |
| − Night store cost | ₹20,60,800 | ₹70.23 | not provided |
| **= Contribution margin** | **-₹6,31,513** | **-₹21.52** | |
| After 22% of refunds | -₹7,14,893 | -₹24.36 | |
| After 100% of refunds | -₹10,10,512 | -₹34.44 | |

**By city, night orders**

| City | Orders | Direct per order | Margin per order | 95% range | After 22% / 100% refunds | Orders per store-night | Break-even |
|---|---|---|---|---|---|---|---|
| Bengaluru | 10,070 | ₹49.39 | -₹1.77 | -3.41 to -0.13 | -4.69 / -15.06 | 45.0 | 46.6 |
| Mumbai | 8,973 | ₹48.01 | -₹9.41 | -11.09 to -7.81 | -12.34 / -22.73 | 40.1 | 47.9 |
| Gurugram | 5,239 | ₹47.68 | -₹50.65 | -53.05 to -48.25 | -53.49 / -63.53 | 23.4 | 48.2 |
| Hyderabad | 5,061 | ₹49.65 | -₹52.14 | -56.28 to -47.98 | -54.67 / -63.64 | 22.6 | 46.3 |

**By city, first and last four weeks, and by week**

| City | Weeks 9-12 | 95% range | Weeks 13-16 | 95% range | Range of the change |
|---|---|---|---|---|---|
| Bengaluru | ₹0.56 | -1.89 to 2.99 | -₹4.28 | -6.06 to -2.64 | -7.86 to -1.90 |
| Mumbai | -₹9.93 | -12.07 to -7.97 | -₹8.87 | -11.60 to -6.41 | -2.31 to 4.35 |
| Gurugram | -₹48.95 | -52.60 to -45.54 | -₹52.43 | -55.65 to -49.25 | -8.17 to 1.37 |
| Hyderabad | -₹50.60 | -56.77 to -44.75 | -₹53.79 | -59.32 to -48.11 | -11.23 to 5.28 |

| Margin per order, week | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---|---|---|---|---|---|---|---|
| Bengaluru | 2.80 | 1.02 | 0.64 | -2.55 | -5.28 | -3.51 | -7.82 | -0.67 |
| Mumbai | -8.43 | -10.69 | -9.53 | -11.27 | -11.28 | -7.23 | -8.52 | -8.59 |
| Gurugram | -55.43 | -43.57 | -44.57 | -52.80 | -53.53 | -51.58 | -48.58 | -56.32 |
| Hyderabad | -47.08 | -48.15 | -50.45 | -57.41 | -51.50 | -50.27 | -53.61 | -60.16 |

**By hour, night orders**

| Hour | Orders | Direct per order | Margin, official | Margin, equal hours |
|---|---|---|---|---|
| 00 | 12,281 | ₹48.85 | -₹21.24 | ₹6.90 |
| 01 | 8,796 | ₹48.20 | -₹21.84 | -₹10.38 |
| 02 | 5,303 | ₹48.93 | -₹21.55 | -₹48.22 |
| 03 | 2,963 | ₹49.24 | -₹21.68 | -₹124.64 |

**Other targets**

| Item | Value |
|---|---|
| Net GMV since launch | Bengaluru ₹3,21,23,771.74; Mumbai ₹2,91,64,027.49; Gurugram ₹1,70,17,372.66; Hyderabad ₹1,68,15,852.52 |
| Hyderabad minus Gurugram, margin per order | -₹1.49; range by night -6.12 to 3.19, by week -4.40 to 1.97 |
| Bengaluru, range by week | -₹4.13 to 0.37 |
| On-time | Night 23,566 of 29,343 (80.31%), day 96,136 of 1,44,383 (66.58%) |
| Average delivery minutes | Night 12.51, day 9.12 |
| Cancelled orders since launch | Night 1,253 (4.10%), day 3,684 (2.49%) |
| Refund rate | Night 2.72%, day 1.81% |
| Refund value since launch | Night ₹3,78,998.28, day ₹15,03,782.75 |
| Store-nights that covered their ₹2,300 | Bengaluru 98 of 224, Mumbai 42, Hyderabad 1, Gurugram 0 |
| Orders in one store-night | Fewest withheld, most 66, median 31 |

## Part 4. Exploratory analysis

Each item answers a question that a decision depends on. E7 needs cancelled orders, which the cleaned file leaves out: they come from the raw rows that the M1 ledger marks `cancelled`, standardised with the M1 functions. That already excludes second copies and test orders. Every chart sits beside its table and says how many orders it uses.

| # | Question | What to show | Trap to avoid |
|---|---|---|---|
| E1 | When do people order at night? | Orders by hour, weekday and week | Night orders fell from 3,946 in week 9 to 3,538 in week 16 while day orders were flat. Describe the fall here; its cause belongs to the experiment (M4) |
| E2 | Are night baskets different? | Mean and median order value, night and day, by city | A few large orders lift the mean. The medians are ₹429 and ₹520 |
| E3 | Is night service better? | On-time %, actual minutes, and share delivered within 10 and within 15 minutes | On-time % compares different promises. Within 10 minutes: night 28.35%, day 66.58% |
| E4 | Where do refunds happen? | Refund rate by city and hour | Using the refund's own time gives 3.63% for night instead of 2.72% |
| E5 | What do discounts cost? | Promo use, average discount, effect of the ₹75 cap | `NIGHT15` and `SAVE15` are both 15% up to ₹75, so describe them together |
| E6 | Do a few customers drive nights? | Orders per night customer; share from the top 10% | Totals only. No customer IDs in any output |
| E7 | Do more night orders get cancelled? | Cancellations as a share of delivered and cancelled orders, night and day | 4.10% at night, 2.49% by day. The files give no cost for a cancelled order, so margins may be slightly flattering |
| E8 | Which stores lose most? | Margin and orders per night for the 16 stores | One store is above break-even by only ₹637 over 56 nights. That is not a proven profit |
| E9 | Is the night margin changing? | Margin, orders per store-night and direct contribution per order, by city and week | The eight-week average hides the fall in Bengaluru |

**No significance tests here.** Customers chose when to order, and cities differ in many ways, so these comparisons describe and do not prove causes.

## Part 5. Uncertainty

**Method:** pick 56 nights at random, with repeats, from the 56 observed; recalculate the city margins; repeat 10,000 times; report the middle 95%. The seed is fixed so results repeat exactly.

- **Whole nights are picked, not single orders.** All stores on one night share the same weather and events, so treating orders as independent could make the ranges too narrow.
- **Second check:** repeat with whole weeks. For Bengaluru this gives -₹4.13 to +₹0.37, which includes zero. With only eight weeks, this range is probably still too narrow.
- **City differences** are calculated within each resample, so both cities are compared on the same nights.
- **Trend.** Resampling treats all 56 nights as interchangeable. In Bengaluru they are not, so its eight-week range does not describe the latest month. Each city is therefore also shown for its first and last four weeks.
- **Wording for Bengaluru:** "Close to break-even over eight weeks, but losing about ₹4 per order in the last four weeks." The split into halves was chosen after seeing the data, and the last week was better (-₹0.67), so the report will say that the fall needs watching and is not certain to continue.

**What the ranges do not cover:** trends, wrong cost assumptions, future changes in demand, or the effect of any decision.

## Part 6. Break-even and store count

Break-even orders come straight from the data. The table below is a **scenario**, not a finding: it asks what margin per order would be if the same orders were served from fewer stores.

| City | Orders per night | 4 stores (today) | 3 stores | 2 stores |
|---|---|---|---|---|
| Bengaluru | 179.8 | -₹1.77 | ₹11.02 | ₹23.81 |
| Mumbai | 160.2 | -₹9.41 | ₹4.95 | ₹19.30 |
| Gurugram | 93.6 | -₹50.65 | -₹26.07 | -₹1.49 |
| Hyderabad | 90.4 | -₹52.14 | -₹26.69 | -₹1.24 |

It assumes no orders are lost, delivery stays as fast, rider cost does not rise, and a closed store saves its full ₹2,300. The data tests none of these.

**Every profitable cell needs stores to be busier than almost any seen so far.** 95% of store-nights had 52 orders or fewer, and the busiest had 66. A cell is marked **"rarely or never seen"** when its average orders per store-night is above 52:

| City | 3 stores, average each | 2 stores, average each |
|---|---|---|
| Bengaluru | 59.9, marked | 89.9, marked |
| Mumbai | 53.4, marked | 80.1, marked |
| Gurugram | 31.2 | 46.8 |
| Hyderabad | 30.1 | 45.2 |

With three stores, Bengaluru would average more than 66 orders per store on 6 of the 56 nights.

Its use is to show the size of the volume problem and to suggest a trial, not to recommend closures.

## Part 7. Checks before anything is saved

| # | Check | Expected |
|---|---|---|
| U1 | The cleaned file and the row ledger match the hashes in the M1 summary, and the raw hashes match | A stale or changed input stops the run |
| U2 | Adding costs neither drops nor repeats an order | 316,981 rows in and out |
| U3 | Every order has one rider cost and one hour band | 0 missing; the cost file has hours 0 to 23 once each |
| U4 | No night order at a store that is not night-enabled, or before launch | 0 |
| U5 | The store-night table is complete | 896 rows, each store and night once |
| U6 | The steps from GMV to margin add up in every row of every table | Within ₹0.01 |
| U7 | City, hour, city × hour, week, city × week and store tables each add up to the same totals, with the idle line included | Orders exact; money within ₹0.01 |
| U8 | Shared plus idle store cost equals the full cost | ₹20,60,800, and ₹5,15,200 for each city |
| U9 | Python and SQL agree in every cell of the tables named in U7, and on refund views, break-even, on-time and cancellations | Orders exact; totals within ₹0.01; per-order figures within ₹0.000001 |
| U10 | No refund is lost or counted twice | ₹18,82,781.03 since launch |
| U11 | No missing, infinite or impossible values | Percentages from 0 to 100 |
| U12 | No order or customer IDs in any output meant for sharing | 0 |
| U13 | Every target in Part 3 is reproduced | All match. Ranges within ₹0.25, because they depend on random draws |
| U14 | Cancelled orders match the M1 summary | 8,661 over 16 weeks |

**How SQL stays independent:** it uses exact decimals and not floating point, builds the 896 store-nights from a generated calendar, reads the cost files itself, and calculates city margin from totals without sharing the cost to orders first. Both start from the same cleaned file, which M1 has already checked against the raw data.

**Not recalculated in SQL:** the uncertainty ranges, medians and customer shares. Tests with known answers cover those.

**What agreement cannot show:** that a definition is right. That is why the definitions needed the owner's approval.

## Part 8. Files

| File | Purpose |
|---|---|
| `nightowl/model.py` | Reads costs, checks the input, adds costs to each order, builds the store-night table |
| `nightowl/metrics.py` | The only place where measures are defined. The dashboard and chat will use it later |
| `nightowl/unit_economics.py` | Margin build-up, refund views, hour views, break-even, store scenario |
| `nightowl/uncertainty.py` | The resampling in Part 5 |
| `nightowl/eda.py` | Tables E1 to E9 |
| `nightowl/charts.py` | Charts for the review page |
| `nightowl/economics_checks.py` | Checks U1 to U14 |
| `nightowl/pipeline.py` (changed) | Adds the `economics` command. The safe file replacement from M1 is reused, with the file list passed in |
| `sql/checks/unit_economics.sql` | The second calculation |
| `tests/conftest.py` (extended), `tests/test_model.py`, `test_metrics.py`, `test_unit_economics.py`, `test_uncertainty.py`, `test_eda.py`, `test_economics_checks.py` | Tests |

| Output | Contents | In Git |
|---|---|---|
| `data/processed/orders_model.parquet` | One row per order with its costs | No |
| `data/processed/store_nights.parquet` | 896 store-nights: orders, direct contribution, store, shared and idle cost | No |
| `outputs/unit_economics.json`, `outputs/eda.json` | Grouped results only | Yes, local |
| `outputs/m2_review.html` | Charts and tables for your review | No; it can be rebuilt |

**Added while building,** to keep the other files short: `nightowl/targets.py` (the numbers in Part 3), `nightowl/review.py` and `nightowl/templates/review.html` (the review page), `tests/test_review.py` and `tests/test_economics_pipeline.py`.

No new packages are needed. Nothing is published. The design also places the `users` table and the experiment group in `model.py`; both wait for M4.

## Part 9. Tasks

Each task starts with tests that fail, then code that makes them pass.

### Hand-worked example used by the tests

Two nights (28 and 29 September). Store A in Bengaluru and store B in Hyderabad open at night; store C in Bengaluru does not.

| Order | Store | Time | GMV | Discount | Fee | Refund | Net revenue | Rider | Direct |
|---|---|---|---|---|---|---|---|---|---|
| 1 | A | 28 Sep 00:00:00 | 500 | 0 | 25 | 0 | 135.00 | 58 | **70.00** |
| 2 | A | 28 Sep 03:59:59 | 400 | 50 | 0 | 100 | 77.00 | 58 | **12.00** |
| 3 | B | 29 Sep 01:30:00 | 300 | 0 | 25 | 0 | 91.00 | 58 | **26.00** |
| 4 | C | 28 Sep 04:00:00 | 600 | 0 | 15 | 0 | 147.00 | 42 | **98.00** |
| 5 | A | 28 Sep 22:00:00 | 1000 | 75 | 15 | 0 | 218.50 | 42 | **169.50** |
| 6 | A | 27 Sep 23:59:59 | 800 | 0 | 15 | 0 | 191.00 | 42 | 142.00, before launch |

| Result | By hand |
|---|---|
| Night orders, share since launch | 3 of 5 = 60% |
| Night direct contribution | 70 + 12 + 26 = 108 |
| Store cost | 2 stores × 2 nights × 2,300 = 9,200 |
| Night margin; per order | 108 − 9,200 = -9,092; -3,030.6667 |
| Shared cost; idle cost | 4,600; 4,600 (A on the 29th, B on the 28th) |
| Cost carried by orders 1, 2, 3 | 1,150; 1,150; 2,300 |
| Bengaluru; Hyderabad margin per order | (82 − 4,600) ÷ 2 = -2,259; 26 − 4,600 = -4,574 |
| Night margin after 22%; 100% of refunds | -9,114; -9,192 |
| Night order value; refund rate | 1,200 ÷ 3 = 400; 100 ÷ 1,200 = 8.33% |
| Day direct contribution per order | (98 + 169.50) ÷ 2 = 133.75 |
| Net GMV since launch | Bengaluru 2,400; Hyderabad 300 |

**By hour**

| Hour | Official view | Equal hours (4 store-nights × ₹575 = 2,300 per hour) |
|---|---|---|
| 00 | 70 − 1,150 = -1,080 | 70 − 2,300 = -2,230 |
| 01 | 26 − 2,300 = -2,274 | 26 − 2,300 = -2,274 |
| 02 | No orders, no cost | No orders: -2,300 |
| 03 | 12 − 1,150 = -1,138 | 12 − 2,300 = -2,288 |
| Idle line | -4,600 | Not used |
| **Total** | **-9,092** | **-9,092** |

**Extra details for the service, promo, customer and cancellation tests**

| Order | Customer | Promised / actual minutes | Promo | Refund recorded at |
|---|---|---|---|---|
| 1 | K1 | 15 / 9 | none | |
| 2 | K1 | 15 / 15 | NIGHT15 | 28 Sep 09:59:59 |
| 3 | K2 | 15 / 18 | none | |
| 4 | K3 | 10 / 10 | none | |
| 5 | K1 | 10 / 16 | SAVE15, at the ₹75 cap | |
| 6 | K4 | 10 / 9 | none | |
| 7, cancelled | K2 | 15 / none | none | |

Order 7 is for store A on 29 September at 02:00. The raw rows hold it twice, the second time in UTC as 28 September 20:30. Order 2's ₹50 discount is simply given: the 15% rule would make it ₹60, so tests must read the discount column and never recalculate it from the promo code.

| Result | By hand |
|---|---|
| On-time, night; day | 2 of 3 = 66.67%; 1 of 2 = 50% |
| Average minutes, night; day | 42 ÷ 3 = 14; 26 ÷ 2 = 13 |
| Within 10; within 15 minutes, night | 1 of 3; 2 of 3 |
| Median order value, night; day | 400; 800 |
| Night refund rate if the refund's own time were wrongly used | 0% instead of 8.33% |
| Orders with a promo, night; day | 1 of 3; 1 of 2 |
| Night customers; orders each | 2; 1.5 |
| Cancelled, night; day | 1 of 4 = 25%; 0 of 2 = 0%. Store A's 29 September stays idle |
| Break-even orders, all; Bengaluru; Hyderabad | 2,300 ÷ 36 = 63.89; 2,300 ÷ 41 = 56.10; 2,300 ÷ 26 = 88.46 |
| Bengaluru margin per order if it had two stores | (82 − 9,200) ÷ 2 = -4,559 |
| Store-nights that covered ₹2,300 | 0 of 4 |

### Task 1: Costs and order economics (`model.py`)

**Produces:** `read_costs(raw_dir: Path) -> Costs`; `load_clean_orders(raw_dir: Path, data_dir: Path) -> DataFrame`; `load_cancelled_orders(raw_dir: Path, data_dir: Path) -> DataFrame`; `add_economics(orders, costs) -> DataFrame`; `build_store_nights(orders, stores, costs, nights) -> DataFrame`

- [x] Test the example's net revenue and direct contribution for all six orders.
- [x] Test the edges: 00:00:00, 03:59:59, 04:00:00, 22:00:00, and the last second before launch.
- [x] Test that these stop the run: a missing or repeated hour in the cost file, a missing or negative cost, a changed cleaned file, a night order at store C, an unknown store.
- [x] Test that each order gets its own hour's rider cost, using a cost file where all 24 hours differ. In the real file hours 0 to 3 all cost ₹58, which would hide a mistake.
- [x] Test that the cancelled order is found once, at 02:00 IST, although the raw rows hold it twice.
- [x] Test the two idle store-nights, and that shared plus idle cost is 9,200.
- [x] Implement, then run on the real data: 896 store-nights, ₹20,60,800.

### Task 2: Measures and the margin build-up (`metrics.py`, `unit_economics.py`)

**Produces:** `summarise(orders, by: list[str]) -> DataFrame` (totals first, then ratios); `margin_build_up(orders, store_nights, by)`; `refund_views(...)`; `hour_views(...)`; `break_even(...)`; `store_scenario(...)`

- [x] Test every margin, refund, hour, break-even and store-count result in the hand-worked tables.
- [x] Test the combined city × hour table: Bengaluru 00 = -1,080, 03 = -1,138, idle -2,300; Hyderabad 01 = -2,274, idle -2,300.
- [x] Test break-even with zero, negative and no contribution: "cannot be calculated", never infinity or a negative count.
- [x] Test that a group with no orders returns "no orders", and that a store cost with no orders still appears in the city total.
- [x] Test that total ÷ total is used, with unequal store-nights where averaging averages gives another answer.
- [x] Test that delivered exactly at the promised minute counts as on time.
- [x] Implement, then compare with Part 3.

### Task 3: Second calculation and checks (`unit_economics.sql`, `economics_checks.py`)

- [x] For each of U1 to U11 and U14, damage a correct result and expect that check, by name, to fail. Include one changed cell in each column, a missing store-night, a repeated order, a stale input and a swapped pair of cities with unchanged totals.
- [x] Implement, then run on the real data and compare with Part 3, except the ranges. U12 and the rest of U13 follow in Task 5, when their inputs exist.

### Task 4: Uncertainty (`uncertainty.py`)

- [x] Test that identical nights give a range of zero width, and that the same seed gives the same answer.
- [x] Test that store cost stays fixed in every resample: 4 stores × 56 nights in each city.
- [x] Test that both cities use the same nights: when two cities rise and fall together every night, the range of their difference has zero width.
- [x] Test that whole nights are picked, not orders or store-nights: with a strong effect shared by all stores on a night, the range must be close to the one worked out by formula, and clearly wider than picking store-nights.
- [x] Test that the weekly version picks blocks of seven nights in a row.
- [x] Test on simulated data with a known margin that 92% to 97% of ranges contain it. Keep this under a minute.
- [x] Implement, then compare every range in Part 3: by night, by week, first and last four weeks, and Hyderabad minus Gurugram. Each end must match within ₹0.25.

### Task 5: Exploratory tables, charts and review page (`eda.py`, `charts.py`)

- [x] Test each table on the hand-worked example, including the two delivery-time thresholds, the refund-time trap and the cancelled order.
- [x] Test that no output contains an order or customer ID (U12). Complete U13 with the ranges.
- [x] Implement. Look at every chart in a browser for readable labels, honest axes and matching numbers.

### Task 6: Run, review and accept

- [x] Run the whole suite, `ruff`, coverage (at least 80%), and both pipeline commands twice. Outputs must be identical and raw hashes unchanged.
- [x] Break a scratch copy of the code on purpose and confirm the tests notice.
- [x] Complete the reviews in Part 10, fix confirmed findings and run everything again.
- [x] Write the M2 report, and add any real AI mistakes to the AI log.
- [x] Commit locally only if every critical check passes. Then stop for your approval.

## Part 10. Independent reviews

Claude Opus 5.6 writes and integrates everything. ECC agents only read and report. Each finding is confirmed before it is accepted, and the outcome is recorded. If an agent does not run, the report will say so.

**Already done, on the first draft of this plan.** All three agents ran and changed nothing.

| Agent | Result | Main corrections |
|---|---|---|
| `ecc:mle-reviewer` | Recalculated the city, hour and refund targets and the ranges: all match. 1 high, 3 medium, 3 low | High: the Bengaluru average hid a decline. Medium: "the loss comes from volume" was too strong; the store-count warning was too weak; Task 4 tests could pass a wrong method |
| `ecc:planner` | 5 medium, 6 low | Source for cancelled orders, order of the checks, targets for on-time, a combined city × hour table, missing details in the example |
| `ecc:tdd-guide` | Recalculated the original example: no wrong numbers. 3 medium, 1 low | Idle cost in hour tables, source for cancelled orders, break-even that cannot be calculated |

I checked each finding against the data or the plan text. All were right, and all are corrected above. The statistics and test design reviewers then checked the corrected plan: every finding is settled, and the two wording errors and one small detail they added are fixed too.

**During M2.** All five agents ran and changed nothing. Each finding and what was done about it is in the [M2 report](../reports/2026-12-23-m2-unit-economics.md).

| When | Agent | Question it must answer | Findings |
|---|---|---|---|
| After Tasks 1 to 3 | `ecc:database-reviewer` | Can it reproduce Part 3 with its own SQL? Could a check pass on a wrong result? | 2 medium, 5 low |
| After Tasks 1 to 4 | `ecc:python-reviewer` | Are the calculations, joins and rounding right? | 3 low |
| After Task 4 | `ecc:mle-reviewer` | Does the code do what Part 5 says? | 3 medium, 2 low |
| After Task 5 | `ecc:code-reviewer` | Does everything match this plan, and does each sentence match the numbers? | 3 medium, 8 low |
| Before commit | `ecc:security-reviewer` | Do any outputs reveal customers or row-level data? | 1 medium, 1 low |
| After fixes | Whoever raised a high or medium finding | Is it really settled? | Settled, except one accepted limit on a range target |

## Part 11. Limits to state in the report

- Day store cost is not in the data, so full day profit is unknown.
- The ₹2,300 is one figure for every store. Real costs probably differ.
- What happened to refunded goods, and the cost of cancelled orders, are unknown.
- 54% of night orders had free delivery because of the experiment. The night margin is therefore for this mix, not for either policy alone. M4 separates them.
- Eight weeks cannot show seasonal effects.

## Part 12. Approved decisions

These are recorded as D15 to D18 in [DECISIONS.md](../../DECISIONS.md).

| # | Decision | Reason |
|---|---|---|
| 1 | The definitions in Part 2 are approved as written | They follow the cost sheet and earlier decisions |
| 2 | Actual delivery minutes are shown beside the official on-time figures, with the share delivered within 10 and within 15 minutes | Otherwise a reader may conclude that nights are faster |
| 3 | The store-count scenario in Part 6 is included, labelled as hypothetical, with every assumption and warning visible | It shows the CFO that fewer stores would reduce losses, but would bring a profit only in Bengaluru and Mumbai, and only if each store became busier than almost any seen so far |
| 4 | Bengaluru is described as "Close to break-even over eight weeks, but losing about ₹4 per order in the last four weeks." The text beside it says that the trend is uncertain and the final week improved | The average alone would look better than recent weeks |
