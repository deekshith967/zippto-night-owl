# AI Judgment Log

How AI was used in this project, what it got wrong, and how each mistake was found. Only real events are listed.

## How AI is used

- **Lead developer:** Claude Opus 5.6 in Claude Code writes the code, SQL, tests and documents. The project owner approves every definition and every phase.
- **Reviewers:** separate AI agents (ECC) read the work and report problems. They do not edit files.
- **Rule for accepting anything:** a reviewer's claim counts only after a failing test, a query on the data or a direct look at the code confirms it.

AI reviewers share many of the same blind spots as the AI that wrote the code. So results also rest on evidence that is not AI opinion: a second calculation in SQL, totals worked out by hand, and business facts such as "no night orders existed before launch".

## Mistakes and gaps

| # | What the AI got wrong | How it was found | What changed |
|---|---|---|---|
| 1 | Proposed treating 100% of refund value as Zippto's loss in the main adjusted figure. The company earns a 22% share, so a full loss is not proven | The project owner challenged it | 22% is the main sensitivity view; 100% is a labelled conservative downside |
| 2 | First check of the experiment groups looked only at group size, city and average past orders, and looked fine | A wider check of more customer traits | Found small differences in earlier activity (86.8% against 85.8%) and tenure. Adjusted estimates will be shown beside unadjusted ones |
| 3 | Used a DuckDB call (`fetchone()` on a query result) that version 2.0 removed | The setup check failed with an error | Corrected; project code follows version 2.0 |
| 4 | The planned checks compared refund totals only. A refund attached to the wrong order would have passed | Both planning reviewers | Every column of every clean order is now compared with SQL, and each refund row is traced |
| 5 | The planned checks depended on fixed totals from the real file, so they could not be tested on small made-up data | Writing the tests | Checks compare against whatever raw file is supplied; fixed totals are an extra layer |
| 6 | The SQL "independent" recount trusted two Python rules: copies of an order must agree, and a refund must match its order. If either rule broke, SQL would not have noticed | Database reviewer, confirmed by failing tests | SQL now tests both rules itself (V10, V11) |
| 7 | Several saved columns had no check at all: ledger status and links, the duplicate audit, and the time zone flag | Python, database and code reviewers, confirmed by failing tests | All are now compared with the raw file (V2, V4, V12) |
| 8 | An error message said "no outputs were changed" in a case where they had been changed | Python and code reviewers, reproduced in a test | Message corrected; restoring old files now also covers Ctrl+C and partly failed restores |
| 9 | Two tests gave false comfort. One contained a line that could never fail; the other passed for the wrong reason | Python and code reviewers | Both rewritten |
| 10 | Tests covered 7 of the 13 fields that copies of an order must agree on | Code reviewer, who removed fields one at a time | All 13 are covered |
| 11 | After the first fixes, I reported that the tests noticed all 24 deliberate errors. The list was mine and too narrow: reviewers found changes that still slipped through, such as a shuffle check that never needed a shuffle | Test-design and code reviewers, who made their own changes | Each gap got its own test. A wider list of 80 changes, including theirs, is now fully noticed |
| 12 | Reported a count of "close pairs removed as duplicates" as evidence. The way it was built, it could only be zero | Test-design reviewer | Replaced with two counts that can fail and must add up to 202 |
| 13 | Left a planned item out of the M1 report: one table with the raw count and fix for every issue | Planner, comparing the report with the design | Table added and checked |
| 14 | The first draft of the M2 plan called Bengaluru "at or just below break-even" from its eight-week average. That hid a fall from +₹0.56 per order in the first four weeks to -₹4.28 in the last four | Statistics reviewer, confirmed by my own calculation | Weekly and half-period results added to the plan, and the wording changed |
| 15 | The same draft said the night loss comes "from volume, not from the orders themselves", and marked only some store-count scenarios as unrealistic | Statistics reviewer, confirmed | Night rider cost added as a second cause. Every profitable scenario now carries a warning |
| 16 | The first M2 review page overstated three things: that every figure had passed the checks, that the eight-week average hid changes in every city, and that low volume alone caused the loss | Code reviewer, confirmed against the tables | All three reworded. The page now says which figures were calculated twice, and names rider cost as a second cause |
| 17 | The first M2 checks compared costs but not the other order columns. A changed city or order value could have passed | Database reviewer, confirmed by failing tests | Every column is now checked |
| 18 | The test for resampling by week would also have passed a method that picks single nights | Statistics reviewer, who tried that method | Stronger test added |
| 19 | The first set of M2 tests noticed only 48 of 55 deliberate errors. One of the seven had not been applied properly; the other six were real gaps | My own scratch-copy test | Tests added. A wider list of 60 is now fully noticed |
| 20 | A test expected a night refund rate of 3.63% when a refund's own time is used, but got 3.71%. The test had included refunds of orders placed before launch | The test failed, and I recalculated the plan's number | The test was corrected. The plan's number was right and did not change |
| 21 | Told the statistics reviewer that one range target "might not" pass with some other random seeds. That was too mild: 14 of 60 fail | Statistics reviewer; I measured the same 14 of 60 | The M2 report gives the figure. The limit was not changed |
| 22 | Counted 8 UTC rows by hand in a small example for the M3 plan. There are 6 | I counted again before the plan was reviewed | The example was corrected |
| 23 | The M3 plan checked the calculations but not the finished answer file, and had no test for the wording of question 7. Its two examples would also have let several wrong methods pass | Test-design reviewer, before any code was written | A check on the finished file, tests for the wording, and a third example built so that common mistakes give a different number |
| 24 | The answer to question 6 read "Night -₹21.52; day ₹97.17 (before store costs)". A reader could think that the night figure also leaves out the store cost, which is the opposite of the truth | Code reviewer | Each figure now has its own label |
| 25 | The note to question 7 quoted a range straight from a saved M2 file, and no check compared it. With an edited file, the note could have said that Hyderabad is clearly worse | Python and security reviewers, confirmed by a failing test | The range is calculated again on every run and must match the saved one |
| 26 | Counted every deliberate error in the M3 `answers` command as noticed. One test always fails in a scratch copy, so any error there looked noticed | The Python reviewer named an untested rule that my list showed as noticed | Unchanged copies are now tested first, as a control. The corrected run notices 97 of 99. The other two cannot change a result on input the pipeline accepts |

Items 16 to 21 did not change any M2 number, and items 22 to 26 did not change any figure in the 12 answers. Items 4 to 12 were weaknesses in checking, not wrong results. The cleaned order file is byte-for-byte the same before and after the fixes for items 6 to 13.

## Where reviewer advice was not followed

- Dropping the row-order check (V7) from normal runs. It takes a few seconds and was part of the approved plan.
- Combining two functions so the raw file is read once instead of twice. The saving is a few seconds, and separate functions are easier to explain.
- Catching every unexpected error in the command. An unexpected error should be loud and show where it happened.
- Adding a second set of input checks inside the range calculation. Earlier checks already stop the run on bad input.
- Handling a city with no night orders or no night store. The run stops, which is safe, and the dataset is fixed.

## What is still uncertain

- All the AI agents worked from the same approved rules. A wrong rule might not be caught by any of them.
- The checks prove that the cleaning follows the rules. They do not prove that the raw data is true.
