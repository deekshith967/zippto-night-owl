"""Run the 12 official queries on the supplied files. Needs only Python and DuckDB.

python sql/run.py      every question
python sql/run.py 7    one question
"""

import sys
from pathlib import Path

import duckdb

SQL = Path(__file__).resolve().parent
RAW = SQL.parent / "data" / "raw"
FILES = (
    "orders.csv",
    "stores.csv",
    "experiment_assignment.csv",
    "cost_sheet.json",
    "cost_rider_by_hour.csv",
)
NUMBERS = [str(number) for number in range(1, 13)]


def main(arguments: list[str]) -> int:
    if len(arguments) > 1 or not set(arguments) <= set(NUMBERS):
        print("usage: python sql/run.py [1 to 12]", file=sys.stderr)
        return 2
    missing = [name for name in FILES if not (RAW / name).is_file()]
    if missing:
        print(f"missing in data/raw: {', '.join(missing)}", file=sys.stderr)
        return 1
    # An empty temp_directory stops DuckDB writing order rows to disk.
    with duckdb.connect(config={"temp_directory": ""}) as con:
        con.execute("SET VARIABLE raw_dir = ?", [RAW.as_posix()])
        try:
            con.execute((SQL / "tables.sql").read_text(encoding="utf-8"))
        except duckdb.Error as error:
            print(_without_rows(error), file=sys.stderr)
            return 1
        for number in arguments or NUMBERS:
            result = con.execute((SQL / f"q{int(number):02d}.sql").read_text(encoding="utf-8"))
            print(f"Question {number}")
            print(" | ".join(column[0] for column in result.description))
            for row in result.fetchall():
                print(" | ".join("" if value is None else str(value) for value in row))
            print()
    return 0


def _without_rows(error: duckdb.Error) -> str:
    """The rules that a file breaks. Any other message may quote a customer's order."""
    if "break a cleaning rule" in str(error):
        return str(error)
    return f"a supplied file cannot be read ({type(error).__name__})"


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
