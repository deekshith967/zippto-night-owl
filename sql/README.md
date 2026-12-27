# The 12 queries

Each question has one query: `q01.sql` for question 1, up to `q12.sql` for question 12. They need only the files supplied with the competition. No file made by our Python code is used.

## Run them

1. Put the nine supplied files (dataset v1.1) in `data/raw/`, in the project folder. They are not in this repository.
2. Install Python 3.13 and the packages of `requirements-dev.lock`, as the [main README](../README.md#install) shows. They include DuckDB 2.0.1, and pip checks the SHA-256 of every file. Then use the `python` of that environment, for example `.venv\Scripts\python` on Windows.
3. In the project folder, run all 12, or one:

```
python sql/run.py
python sql/run.py 7
```

All 12 take a few seconds. Question 10 should show 340,249 raw rows. If it does not, the file is not the one we used.

## Run a query by hand

Open a new DuckDB 2.0.1 connection in the project folder, not one to a database of your own. Run `sql/tables.sql` first and then the query. The order of the queries does not matter, and none depends on another. From Python:

```python
import duckdb

con = duckdb.connect()
con.execute(open("sql/tables.sql", encoding="utf-8").read())
print(con.execute(open("sql/q07.sql", encoding="utf-8").read()).df())  # .df() needs pandas
```

## What each file does

| File | Purpose |
|---|---|
| `tables.sql` | Reads the supplied files, cleans the orders and stops if a file breaks a rule |
| `q01.sql` to `q12.sql` | One query for each question. Questions 1, 10 and 11 count the raw rows. The others read the clean orders |
| `run.py` | Runs `tables.sql`, then the queries, and prints the results |
| `checks/` | Second calculations that test our Python code. The 12 answers do not need them |

## How the orders are cleaned

| Rule | What `tables.sql` does |
|---|---|
| R3 | Turns times that end in Z from UTC into IST |
| R4 | Gives each city one name |
| R5 | Turns text into numbers |
| R6 | Keeps one row for each order |
| R7, R9 | Leaves out test and cancelled orders |
| R8 | Puts each refund on its order, as a positive amount. It counts at the time of its order |
| R10 | Keeps orders from 3 August to 22 November 2026 (IST) |

If a value fits no rule, or `orders.csv` has other columns, `tables.sql` stops and names the rule. It does not guess, and it does not make the clean orders.

## Limits

- **If `tables.sql` gives an error, stop there.** Questions 2 to 9 and 12 cannot run then, but questions 1, 10 and 11 read the raw rows and still could.
- **Use a new connection.** `tables.sql` makes 11 temporary tables and replaces temporary tables of the same names. It leaves saved tables alone. After an error, though, a query or the rest of `tables.sql` could read a saved table of yours that has the same name, and undoing a transaction (`ROLLBACK`) brings back the tables of the run before.
- **The SQL does not check that the files are the original ones.** Our Python code does, by their SHA-256 values. It also looks for night orders before the service began, and for one order under two IDs. There are none in the supplied files.
- **Spaces around a city name are removed, but not tabs.** A tab would stop the run. The supplied files have none.
- **Costs are read with four decimals.** A finer cost, or a rider hour such as 22.6, would be rounded without a message. The supplied costs have at most two decimals and whole hours.
- **At least one store must be open at night.** With none, question 7 would have no rows.

The answers with their queries are in [answers_with_queries.md](../outputs/answers_with_queries.md), and every number beside its Python value is in [reconciliation.md](../outputs/reconciliation.md).
