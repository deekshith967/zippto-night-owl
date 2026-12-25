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
| 27 | The first draft of the M4 plan had wording rules that would have called a difference in order value causal, although only people who chose to order have one | Planning reviewers | The wording now depends on each metric's role, and the code applies it |
| 28 | The same draft would have called the money result "not settled" unless contribution from all orders was also significant. That figure is so noisy that this was likely whatever the truth | Planning reviewer; I confirmed it from the size of effect each figure can detect | Night contribution decides. All orders can only overturn it |
| 29 | The M4 plan said that the 0.8-point limit for choosing the order value interval was fixed before the simulation. It was not | The project owner | The order of events was corrected in the plan and in `validation/`. No method or result changed |
| 30 | The first M4 tests barely checked the figures that only Python calculates: weekly intervals, the change in lift, adjusted estimates. An error there could have passed | Test-design reviewer, who planted errors | A separate recalculation of every such figure was added. It passed on the unchanged code |
| 31 | If a database or merge step failed, the library's own error text could have put a customer's row in the log | Security reviewer | Such text is replaced by the type of error, with a test |
| 32 | An order cancelled after the last night would be counted by Python but not by SQL | My own made-up example | The run stops if it happens. The real data has none |
| 33 | One full test run silently did not start, because I gave my script a relative path | I noticed that its output was missing | Run again with a full path. It passed |
| 34 | Recorded two reference values from figures that were already rounded, so each was wrong in the fourth decimal | The run stopped at the check on reference values | Recorded again from the unrounded figures, all 51 compared with the first run |
| 35 | The first draft of the M4 readout said that every simulation used 2,000 datasets, and gave one average as 3.468 | I read the simulation code again, and a script compared each number in the readout with the results file | The last simulation row used 320. The average is 3.469 |
| 36 | The readout said that the figure for all orders agreed with "night orders: both are below zero". Night orders went up. The sentence meant night contribution | Statistics reviewer | Corrected |
| 37 | The readout said that a separate script had recalculated "the joint tests". It had done one of the two, and had left out the balance table and the weekly lift intervals | Statistics reviewer; I read the script to confirm it | The script was extended to cover all of them and run again: 233 figures, none different |
| 38 | A rerun of the simulations seemed to match the saved figures. The script had failed, and the file had been compared with its own copy | I read the script's log before relying on it | Run again properly. Every figure was the same |
| 39 | Two commands running at the same time could delete each other's files. In one case `experiment.json` was lost although a command reported success. I had only noted that commands must run one at a time | The project owner asked; I reproduced it with real processes | A lock now allows one command at a time, with tests that use real processes |
| 40 | Nothing tested a clustered regression with exactly as many rows as coefficients. Without its guard the run would crash | I checked the planted errors that the tests had missed | A test was added. The real data has 29,343 orders and 8 coefficients |
| 41 | My first tests of the lock did not prove that it covers reading as well as writing, and a failed test could have left processes running | Python reviewer, who moved the lock in a scratch copy | A test for each command, and a time limit for the processes. A second review showed that they could still outlive a failed test by minutes, so the tests now end them |
| 42 | My audit report listed one planted error both as missed and as caught | The project owner | The readout now lists the five that survive apart from the four noticed since tests were added |
| 43 | Nine of the 12 queries could not run from the repository, because they needed a file that Python makes and Git ignores. The M3 report named the shared cleaning as a limit, but not that a judge could not run them | My own audit, by running them in a folder with only the raw files | `sql/tables.sql` cleans the raw files itself. Each query is tested alone, from the raw files |
| 44 | In the first version of that SQL, a session with DuckDB's calendar set to another system moved dates. A program that carried on after a stop could also still use the clean orders | Database reviewer, who reproduced both | The settings are fixed at the start, and no clean orders are made after a stop. Both have tests |
| 45 | The script that runs the queries could print a customer's row if the order file was damaged | Data reviewer, with a damaged copy | It shows only the names of broken rules or the type of error, with tests |
| 46 | My check that SQL and Python clean the orders alike rounded Python's amounts first, so it missed a difference of ₹0.004 | Data reviewer | It no longer rounds. A test changes one value in each column |
| 47 | Nine of 64 errors planted in the 12 queries were not noticed by the tests. For example, question 11 could have counted orders and not rows | Test reviewer | Tests added for six. The other three cannot change a result while the cleaning rules hold |
| 48 | My fix for item 44 could delete a table with the same name in somebody's own database, and a reused session could still work with old rows if a file was missing | Database reviewer, on checking the fix | Only the temporary tables are cleared, and all of them. Both cases have tests |
| 49 | After item 48 was fixed, old night dates could still survive in a reused session, and a saved table called `rules_kept` could stand in for the rule check | A second database reviewer | Both fixed, with tests. A rarer case with a saved `rule_breaks` table is a stated limit |
| 50 | The M4 readout said that the night service "loses money under either fee". That is true for the four cities together. It hid that Bengaluru would have covered its night stores at ₹25 | My own audit, by working out each city | A separate report by city. The approved readout was left as it is |
| 51 | The audit then gave Bengaluru's gain without saying that it turns into a loss if Zippto bears all refunds | Adding the approved refund views. The statistics reviewer of the city results rated giving the gain without these conditions as high | The gain is always shown beside both refund views, with what "earns money" leaves out |
| 52 | The first tests of the city results missed 8 of 63 planted errors, such as using the ordinary range and not the widened one to decide a word | I planted the errors | Tests added. One is still not noticed, because it cannot change a result |
| 53 | The new SQL file said that it uses exact decimals until the group sums. For two of its tables that was not true | Database reviewer | The SQL now does it up to each user's sum, and says so. No figure changed |
| 54 | For small groups, the check of Python against SQL left out the ranges and still said "same" | Python reviewer, who changed those ranges and saw it pass | The command now stops if a group is too small, and the check says what it left out. The real groups were never small |
| 55 | My first draft of the city report said that Bengaluru's range includes zero if Zippto loses 24% of refund value "or more". Above about 93% the whole range is below zero, as the report's own table showed | The statistics and code reviewers, each with their own calculation | Corrected. A test now works out each limit |
| 56 | The same draft gave limits that no file or test in the repository could reproduce, and rounded two figures from already rounded ones | Code and statistics reviewers | The test above. Every number in the report was then compared with the results files |
| 57 | I proposed 20 customers as the smallest group for the dashboard. Every cell had that many, but in some only two had a discount, which could be worked out | My own study, after the owner said that 20 is not proof of privacy | At least 5 customers behind each figure, and one night hour of one group only for four weeks together |
| 58 | My check of Python against SQL only compared the filter combinations that Python had. A missing one was not noticed | The Python and SQL reviewers, each by removing some | SQL now says which combinations there must be |
| 59 | The new SQL counted repeat customers of a city wrongly if somebody orders in two cities. Nobody in the data does | SQL reviewer, with a made-up customer | Fixed, with such customers in the tests |
| 60 | My privacy check compared customers but not repeat customers, and only neighbouring choices | Disclosure reviewer | It now compares every choice with every wider one, for both |
| 61 | The hiding rule could hide a city to protect another one, and leave its two groups shown, which give it back. It did not happen in the data | A stricter check that I added after item 60, on made-up data | Both groups are now hidden too |
| 62 | The page would have said "too few customers" for 37 rates that are only hidden to protect another group | Python reviewer | The sentence now gives the right reason |
| 63 | My week slider turned into a single week after the second change of a filter | Trying the page in a real browser. The tests without a browser did not show it | Fixed. The tests cannot see it, so it is a limit in the report |
| 64 | The page for question 8 showed how many customers are behind the repeat rate, which our own rule forbids | Privacy reviewer | The two numbers are no longer sent to the browser |
| 65 | For one night hour of one group, the page advised choosing other weeks. No choice of weeks could have helped | Usability reviewer | A reason of its own |
| 66 | Day hours of one group said "Not split", as if the day store cost were known | Code and data reviewers | "Unknown", in 8,160 of the 22,440 combinations. No number changed |
| 67 | My settings file said that nothing can be uploaded. Streamlit accepts files even if no page asks for one | Privacy reviewer, by uploading one | Files with content are refused |
| 68 | I compared only the answers in the download with the approved ones. My first fix could be bypassed too | Privacy reviewer, twice | The download is written from the checked answers |
| 69 | All lines were covered by tests, and I had caught 16 of my own 16 planted errors. In three rounds the reviewer then got 21 of 27 past the tests, such as swapped headings for night and day | Test reviewer | The full text of two pages and all supporting numbers are now compared with a fixed text |
| 70 | I almost reported 74 of 74 planted errors as caught. One of my new tests was wrong and failed on everything | A copy without any error, which I had added as a control | Test corrected, and the whole round repeated |
| 71 | The Overview began with "Not yet", which promises an improvement that the weeks do not show. It also gave weekly repeat rates of about 17% to 21% above the 85.72%, without saying why they differ | Test reviewer, reading the page as a visitor | It says "No" now, and the difference is explained |

Items 16 to 21 did not change any M2 number, and items 22 to 26 did not change any figure in the 12 answers. Items 27 to 42 did not change any M4 result, and items 43 to 49 did not change any of the 12 answers. Items 57 to 71 changed no published number, and none has been committed or published. Items 51 to 56 were found before the owner's review of the city results. Fixing them changed no result in the output file. Items 4 to 12 were weaknesses in checking, not wrong results. The cleaned order file is byte-for-byte the same before and after the fixes for items 6 to 13.

## Where reviewer advice was not followed

- Dropping the row-order check (V7) from normal runs. It takes a few seconds and was part of the approved plan.
- Combining two functions so the raw file is read once instead of twice. The saving is a few seconds, and separate functions are easier to explain.
- Catching every unexpected error in the command. An unexpected error should be loud and show where it happened.
- Adding a second set of input checks inside the range calculation. Earlier checks already stop the run on bad input.
- Handling a city with no night orders or no night store. The run stops, which is safe, and the dataset is fixed.
- Catching the error when the lock file cannot be opened. It stops the run and says why, as other unexpected errors do.
- Keeping the script that recalculated the experiment. It handles user-level rows, so the readout describes its method instead.

## What is still uncertain

- All the AI agents worked from the same approved rules. A wrong rule might not be caught by any of them.
- The checks prove that the cleaning follows the rules. They do not prove that the raw data is true.
