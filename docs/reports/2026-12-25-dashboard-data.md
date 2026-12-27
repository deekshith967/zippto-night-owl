# The Dashboard's Data

**Date:** 25 December 2026. **Dataset:** v1.1, raw files unchanged. **Status:** Stage 3, Phases 1, 2 and B. Three of the nine pages use this data: Overview, Explore and Data quality. Everything is local, and nothing has been published.

This describes the new file behind the filters, [dashboard.json](../../outputs/dashboard.json): what is in it, how each metric is calculated, what was checked, and what a reader could still learn about small groups.

To reproduce: `python -m nightowl.pipeline dashboard`, after `clean`, `economics`, `answers` and `experiment`.

## Two kinds of numbers

- **The 12 official answers are fixed.** They stay in `outputs/answers.json`. No filter changes them, and the Explore page does not read them.
- **The Explore numbers follow the filters.** They come from `outputs/dashboard.json`. The page opens on all cities, night, weeks 9 to 16 and everyone, where its numbers equal the official night answers. The repeat rate is the official one rounded to one decimal.

## The four filters

| Filter | Choices |
|---|---|
| City | All cities, Bengaluru, Mumbai, Gurugram, Hyderabad |
| Hours | All hours, night, day, each night hour (00 to 03), and four day bands (06-11, 12-16, 17-21, 22-23) |
| Weeks | Any first and last week from 1 to 16. Night delivery started in week 9 |
| Experiment group | Everyone, free delivery, ₹25 fee |

That makes 22,440 combinations. Nobody ordered from 04:00 to 05:59, so that band is not offered.

## Every metric: what is divided by what

Every top and bottom number uses only the orders that match **all four** filters. Totals are added up first and divided once. Percentages are never averaged.

| Metric | Top | Bottom |
|---|---|---|
| Orders | Delivered orders | None |
| GMV | Order value before discounts and refunds | None |
| Average order value | GMV | Orders |
| Direct contribution per order | 22% of (GMV minus discount), plus delivery fee, minus rider and packaging cost | Orders |
| Contribution per order after night store cost | Direct contribution minus night store cost | Orders |
| On-time % | Orders delivered within the promised minutes | Orders |
| Repeat rate | Customers with two or more orders that match the filters | Customers with at least one order that matches the filters |

**The repeat rate cannot be added up.** Somebody who orders once in week 9 and once in week 10 repeats in weeks 9 to 10, but in neither week alone. So each combination has its own count of customers.

### Which costs are included

| Hours | Group | What is shown |
|---|---|---|
| Night | Everyone | Direct contribution, and contribution after the ₹2,300 night store cost |
| One night hour | Everyone | The same, with a share of the store cost split by orders. **The split only reports the cost. Closing one hour would not save its share** |
| Day, or a day band | Everyone | Direct contribution only. **The day store cost is unknown, not zero** |
| All hours | Everyone | Direct contribution only, because the day part is unknown |
| Night, or one night hour | One group | Direct contribution only. Both groups use the same stores (D22) |
| Day, a day band, or all hours | One group | Direct contribution only, because the day store cost is unknown |

## Protecting small groups

The first plan was a minimum of 20 customers in each group. **That was not enough.** Every combination of city, hour, week and group has at least 20 customers, but in some of them only two had a discount. At night, GMV and contribution together give the discount away.

The rules are now:

1. **No refunds and no numbers of customers** in the file. Discounts are not listed either, but the checks treat them as published because at night they can be worked out.
2. **At least 20 customers in each group, and at least 5 behind each figure:** with a discount, with a late order, and with an order on time.
3. **One night hour of one experiment group is only shown for weeks 9 to 12, 13 to 16 or 9 to 16.** For other weeks the page says so and offers those choices.
4. **Stores are never split by hour.** A store, hour and week together can have as few as two customers in a group.
5. **A repeat rate needs 100 customers, with at least 10 who repeat and 10 who do not.** It has one decimal from 1,000 customers and is a whole percent below that. 263 of 13,620 rates are hidden, 37 of them only because they would give another hidden rate away.

### Attacks tried

The outsider in these tests has every results file and the source code.

| Attack | Result |
|---|---|
| Add and subtract the published night groups | Every group that can be worked out this way still has 20 customers, and 5 behind each figure |
| Find the range of values that a hidden night cell can have, from all the night tables | No cell with fewer than 5 customers behind a figure can be pinned down. Tried for orders, discounts and late orders |
| The same for one store, hour, week and group | Tried on 96 small cells: the range was at least 3.6 times the true value |
| Compare any shown repeat rate with that of any wider choice (about 2.7 million pairs) | No step can be proven to add fewer than 20 customers. No step adds fewer than 6 repeat customers in the first place |
| Work out a hidden rate from city, group, week and hour sums, and from the numbers of customers in other files | A reviewer tried 1.1 million such limits. None narrowed a hidden number below what the hiding rule itself says |

### What a reader can still learn

- **For at least 90 of those pairs, it can be proven that fewer than 20 repeat customers were added**, and for two of them fewer than 10. These are unnamed people of whom only "ordered twice or more" is known.
- **A hidden rate says something itself.** It usually means that fewer than 10 customers repeated.
- **Somebody who already knows most customers of a group** could learn about the rest. The rules do not cover that.
- **These rules make it hard to single out a customer. They are not a mathematical guarantee** such as differential privacy.

**Whether the competition allows publishing grouped results at all is still open (O4).** These checks do not answer that.

## Checks

| Check | Result |
|---|---|
| All 22,440 combinations against a separate count from single orders | 0 differences |
| Python against SQL, which starts from the raw files | 0 differences in 2,048 rows of totals, 13,620 pairs of customer counts and 13,620 rates |
| Added up again, against the approved M2, M3 and M4 results | Same |
| Checks inside the command | 47 of 47 pass. If one fails, nothing is written |
| Two runs | Identical files |
| All tests | 1,589 pass, 130 of them new. 99% of the code is covered |
| Planted errors | All 16 of ours are noticed. Of 17 by the Python reviewer, one was missed in the last round, and now has a test |

**Limits of these checks:**

- Python and SQL share the approved definitions, night dates and costs, and the number of customers from which a rate has one decimal. An error in one of those would be in both.
- The counts of cleaned rows come from M1 and are not calculated again here.
- The command cannot tell if a few more repeat rates are hidden than needed. A test on the real data fixes the number at 263.

## Independent reviews

Four AI reviewers worked separately and could not change any file. **They found no wrong number and nothing critical or high.** The first three also checked the fixes.

| Reviewer | Own work | Main findings |
|---|---|---|
| Python | Recalculated about 5,400 combinations, twice: 0 differences | The command passed when repeat rates were missing. A test could not tell which rate was looked up. The page gave a wrong reason for 37 hidden rates |
| SQL | Rebuilt every table of totals and 665 customer counts: 0 differences | The same gap with missing rates. The SQL would have been wrong for a customer who orders in two cities. There is none in the data |
| Disclosure | Attacked the file with its own code | Steps between repeat customers were not checked. One way to give a hidden rate back would not have been noticed. Neither happens in the data |
| Security | Tried damaged and hostile inputs on made-up data | Five low points: real figures in a test, missing checklist entries, two about shared code and one about the audit report |

All medium findings are fixed. While testing the fixes, we found and closed one more gap in the hiding rule: a city hidden to protect another one could have been worked out from its two groups. This did not happen in the data either.

Two low points of Phase 1 were left open: an unexpected error was shown in full, and a read-only `dashboard.json` blocked later runs. Both were fixed on 25 December, see [below](#fixes-after-the-audit).

## The nine pages

| Page | What it shows | Filters |
|---|---|---|
| Overview | The result of the first eight weeks and why, the result by city, hour and fee, and the experiment in short | None |
| Decision | The recommendation to the CFO, its conditions and its limits | None |
| Unit economics | From order value to contribution, night and day, and by city and hour | None |
| Cities and fee | What each city would have earned with free delivery and at ₹25, with ranges and both refund views | None |
| Experiment | Free delivery against ₹25: results, fade by week, who ordered, and limits | None |
| Explore | Every metric for any choice of filters, by week and side by side | City, hours, weeks, experiment group |
| Official answers | The 12 answers with definitions, numbers, SQL and a CSV file | None |
| Data quality | How the raw rows became the orders used, what was checked and found clean, and what the checks cannot show | None |
| AI judgment | How AI was used, who checked what, what it got wrong, and what it did not establish | None |

To open them: see the [README](../../README.md#open-the-dashboard).

To run the tests: install `requirements-dev.lock` as the [README](../../README.md#install) shows. This installs the exact packages that were tested, and pip checks the SHA-256 of each. It works with Python 3.13 on 64-bit Windows and Linux with an Intel or AMD processor. `.venv\Scripts\python -m pytest tests/test_app_pages.py` runs the tests of the pages, and `.venv\Scripts\python -m pytest` runs everything. Everything takes long, because it includes simulations and whole runs of the pipeline. The tests on the full data need the supplied files in `data/raw`, and are skipped without them. Use a Git clone: in a folder without Git, such as a downloaded ZIP file, four tests fail because they ask Git which result files it keeps.

**Checked:** a data reviewer worked out the Explore values for all 22,440 combinations again and found 0 differences. Tests open the pages without a browser, with every pair of filter values at least once. The look was checked in a real browser, on a desktop and a phone width, in light and dark mode. Latest full run on Windows, on 27 December 2026: 3,527 tests collected, 3,527 passed, 0 failed, 0 skipped, in 44 parts, in a new environment made from `requirements-dev.lock`. The full set was last run on Linux earlier the same day, when there were 3,325 tests, and all passed. Of the tests added since, those of the dashboard server were also run on Linux. The [development log](../../DEVELOPMENT_LOG.md) describes both.

**Known limits of the pages:**

- A repeat rate of exactly 86.0% is shown as 86%, like one that is rounded to a whole percent. The file does not say which of the two it is. The Explore page explains this.
- The question numbers in the summary table are not links.
- On a phone, the list of pages is behind the ">>" sign. That is how Streamlit works.
- Use with a screen reader was not tried. With a keyboard, only the menu was tried. The charts have a text with every value.
- No automatic test uses a real browser. The first slider for weeks broke only there, and was found by hand.
- An empty file can still be sent to the server by a program on this computer. Any file with content is refused.
- One software package, Pillow, has a known vulnerability without a fixed release, and Python has several. The [release checklist](../release_checklist.md#6-software) describes them.
- On a phone, Streamlit marks up the list of pages in a way that some screen readers may read badly, and wide tables can be moved sideways by touch but not with a keyboard. Neither can be changed here.

## To approve new results

The app shows only the ten result files that were approved. Their SHA-256 values stand in `nightowl/approved.py`. A file that was changed, is missing or was added stops the app, even if somebody has also changed the manifest. Only line ends of Windows make no difference, because Git may write them. Four names are ignored, because no page reads them: the local review page `m2_review.html`, and `desktop.ini`, `Thumbs.db` and `.DS_Store`, which Windows and macOS add.

**A refusal is not a reason to change the values.** First find out what changed. `.venv\Scripts\python -m nightowl.approved` compares the files and changes nothing. If nobody meant to change the results, get the approved files back from Git.

If the results are meant to change, for example after a new decision or a correction in the code:

1. The owner approves the reason first, as a decision in `DECISIONS.md`. Copy the ten old files to a place outside the project.
2. The commands compare their results with numbers written in the code (`nightowl/targets.py` and `ExpectedCounts` in `nightowl/config.py`), and stop without writing anything if one differs. Work out the new values without the pipeline, for example with SQL. The owner approves them, and only then are they corrected there. If a calculation changes, the matching query in `sql/` or `sql/checks/` must change too, because the commands compare Python with SQL.
3. Run the six commands of the pipeline in order. Then run `sql/run.py` and compare its 12 answers with `outputs/answers.csv` by hand: it only prints them.
4. Compare the new files with the old ones. Every difference must follow from the reason. A change in the calculating code or a query always changes `manifest.json`, even if no number changes. `dashboard.json` is one long line: write both versions with one value per line first (`.venv\Scripts\python -m json.tool old.json old.txt`), and then use `git diff --no-index old.txt new.txt`.
5. The owner approves the new files.
6. Run `.venv\Scripts\python -m nightowl.approved`. For each file that was meant to change, copy the new value into `nightowl/approved.py` by hand. No program does this, and none may.
7. Correct the sentences of the pages and the expected values in `tests/` that the new numbers make wrong, and run all tests. If this needs a change in calculating code, start again at step 3.
8. Commit the results, the values and the decision together.

The app compares the files when it reads them: at the start, and after one of the ten or a query has changed. A file that is added while the app runs is noticed at the next reading. No page reads such a file.

Somebody who can change the code can also change these values. The history in Git shows it.

## Fixes after the audit

An audit of this dashboard found several problems. The five in this table were approved for fixing before more pages are built, and are fixed. No official answer and no M1 to M4 result changed.

Left open at that time: a recommendation, a projection for one fee, and rider cost and waived fees under "Why nights lose money". The six pages added later the same day cover them. Still open: the repeat rate of question 8 also counts two orders in one night, and there is no README yet.

| Problem | Cause | Now |
|---|---|---|
| The Overview gave the gain in orders for eight weeks and hid that it faded | The page only used the totals | Both pages say that the gain fell from 36.6% in week 9 to about 0% in week 16, with ranges |
| No page said that the two groups already differed before the launch (p = 0.001) | It stood only in the M4 readout | Both pages say so, and that it does not prove a faulty split |
| Results from different cost sheets could appear side by side. On made-up data, one page said ₹5.75 and another ₹49.50 | Each file was checked alone | `outputs/manifest.json` records what every result was made from. Commands and app stop at a mix, an edited file or numbers that contradict each other |
| A read-only result file blocked every run after the next | The old version could not be deleted | The run stops before anything moves, and works again when the file can be changed |
| `clean` could print a customer's order row if `orders.csv` was damaged | It passed on the database's own message | All six commands show only the project's own messages, or the type of error |

**Evidence:** all 2,082 tests pass and cover every line of code. All 77 planted errors in the new code are noticed. A new run of all six commands from the supplied files gives 16 results identical to the approved ones. Three AI reviewers checked the work without having written it. Two of them also checked the corrections.

**What the app checks before it shows a number:** the origin and content of each file, every row and column that must be there, possible values, the 12 answers against their own numbers, numbers that stand in more than one file, and whether the fixed sentences still fit.

**What it cannot do:** since 26 December, any change to an approved file is refused (see [above](#to-approve-new-results)). So the limits below about numbers matter when new results are approved, and not afterwards.

- The manifest finds accidents, not forgery. Without the approved values, somebody who edits a result and also writes its new hash into the manifest could change a few figures, such as a repeat rate.
- If only the cleaning code changes and `clean` is not run again, the later results are recorded as made by the new code. `dq_summary.json` does not say which code made it, and that file is an approved M1 output.
- If a run is killed and newer result files are then copied in by hand, the next command puts the older set back.
- With other data, all six commands can pass and the app can still refuse, because a sentence on a page no longer fits. A few checks of the ranges use approximations that hold for these results. With other data, they could refuse a correct one.
- The app cannot work a 95% range out from single orders again. It checks that the value stands in the middle and that the width fits the standard error beside it. For the main results it also checks that the p-value fits. No standard error is saved for the cities, so their ranges are compared with each other and with that of the experiment: one that is about a fifth too wide or too narrow is noticed. Numbers that are all wrong in the same way would pass. The ends of the weekly gain in percent are only checked roughly: an error of a full point is noticed, a smaller one may not be. (Until 26 December this said that the width cannot be checked. That was wrong.)
- A repeat rate that is off by a few points can pass. The app can only compare a rate with those of the two groups, and about 4% of the shown rates have no such pair. Tests compare all rates with the supplied files.
- The numbers by hour of the day are compared with a second result file only for weeks 9 to 16 together, because no file has the earlier weeks.
- Columns that no page shows are not all checked by the app. They are checked when the commands make them.
- The ranges of the four measures and of the 16 weekly differences are not widened for looking at several at once. The page says so for the four measures.
