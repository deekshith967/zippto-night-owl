"""Running the pipeline, and replacing its outputs safely."""

import hashlib
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from nightowl import pipeline
from nightowl.clean import CleaningError, clean_orders
from nightowl.config import ORDER_COLUMNS, PROJECT_ROOT
from nightowl.publish import NOTE_FILE
from tests.conftest import clean_folder, write_raw

OUTPUTS = [
    "processed/orders_clean.parquet",
    "audit/row_ledger.parquet",
    "audit/duplicate_audit.parquet",
    "audit/dq_summary.json",
]


def hashes(folder) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.iterdir())}


def contents(data_dir) -> dict[str, bytes]:
    return {name: (data_dir / name).read_bytes() for name in OUTPUTS}


@pytest.fixture
def data_dir(tmp_path):
    return tmp_path / "data"


def run(raw_dir, data_dir):
    return pipeline.run_cleaning(raw_dir, data_dir, hashes(raw_dir), expected=None)


def test_writes_all_outputs_and_leaves_raw_files_alone(raw_dir, data_dir):
    before = hashes(raw_dir)
    run(raw_dir, data_dir)
    assert hashes(raw_dir) == before
    assert len(pd.read_parquet(data_dir / OUTPUTS[0])) == 13
    assert len(pd.read_parquet(data_dir / OUTPUTS[1])) == 26
    assert len(pd.read_parquet(data_dir / OUTPUTS[2])) == 7
    assert not (data_dir / ".staging").exists()


@pytest.mark.parametrize("make", [run, clean_folder])
def test_the_order_of_the_files_in_a_folder_changes_nothing(raw_dir, tmp_path, monkeypatch, make):
    """Windows lists them by name, Linux in any order. The summary names every raw file."""
    list_folder = Path.iterdir
    by_name = sorted(raw_dir.iterdir())
    made = []
    for listed in (by_name, by_name[::-1]):

        def only_raw_in_this_order(folder, files=listed):
            return iter(files) if folder == raw_dir else list_folder(folder)

        monkeypatch.setattr(Path, "iterdir", only_raw_in_this_order)
        make(raw_dir, tmp_path / str(len(made)))
        made.append(contents(tmp_path / str(len(made))))
    assert made[0] == made[1]


def test_saved_tables_read_back_exactly_as_checked(raw_dir, data_dir, raw, stores):
    run(raw_dir, data_dir)
    result = clean_orders(raw, stores)
    tables = (result.orders, result.ledger, result.duplicate_audit)
    for name, table in zip(OUTPUTS[:3], tables, strict=True):
        pd.testing.assert_frame_equal(pd.read_parquet(data_dir / name), table)


def test_summary_has_counts_and_hashes_but_no_ids(raw_dir, data_dir):
    run(raw_dir, data_dir)
    text = (data_dir / OUTPUTS[3]).read_text(encoding="utf-8")
    summary = json.loads(text)
    assert summary["status"] == "passed"
    assert summary["rule_counts"]["clean_orders"] == 13
    for name in OUTPUTS[:3]:
        digest = hashlib.sha256((data_dir / name).read_bytes()).hexdigest()
        assert summary["output_sha256"][name] == digest
    for marker in ("O0000", "T0000", "C0000", "C_TEST_QA", "RBEN0", raw_dir.parent.name):
        assert marker not in text


def test_summary_explains_every_issue(raw_dir, data_dir):
    summary = run(raw_dir, data_dir)
    columns = ("rule", "raw_rows_affected", "rows_removed", "rows_left")
    assert [tuple(issue[c] for c in columns) for issue in summary["issues"]] == [
        ("R3", 6, 0, 26),
        ("R4", 8, 0, 26),
        ("R6", 7, 7, 19),
        ("R7", 2, 1, 18),
        ("R8", 2, 1, 17),
        ("R9", 2, 1, 16),
        ("R10", 3, 3, 13),
    ]
    assert all(issue["issue"] and issue["fix"] for issue in summary["issues"])
    assert summary["totals_paise"] == {
        "gmv": 234_605,
        "discount": 9_236,
        "delivery_fee": 15_000,
        "refund_amount": 6_040,
    }


def test_running_twice_gives_identical_files(raw_dir, data_dir):
    run(raw_dir, data_dir)
    first = contents(data_dir)
    run(raw_dir, data_dir)
    assert contents(data_dir) == first


def test_failed_check_leaves_earlier_outputs_untouched(raw_dir, data_dir, monkeypatch):
    run(raw_dir, data_dir)
    first = contents(data_dir)
    failing = pipeline.CheckResult("V1 forced failure", False, "0", "1")
    monkeypatch.setattr(pipeline, "run_checks", lambda *a, **k: [failing])
    with pytest.raises(pipeline.ChecksFailedError, match="V1 forced failure"):
        run(raw_dir, data_dir)
    assert contents(data_dir) == first


@pytest.mark.parametrize("fail_at", range(1, 5))
def test_failed_first_run_leaves_no_outputs(raw_dir, data_dir, monkeypatch, fail_at):
    real_replace, calls = os.replace, []

    def flaky(source, target):
        calls.append(source)
        if len(calls) == fail_at:
            raise PermissionError("file is open in another program")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(PermissionError):
        run(raw_dir, data_dir)
    assert not [name for name in OUTPUTS if (data_dir / name).exists()]


@pytest.mark.parametrize("stop_after", range(1, 5))
def test_interrupted_first_run_leaves_no_outputs(raw_dir, data_dir, monkeypatch, stop_after):
    real_replace, calls = os.replace, []

    def interrupted(source, target):
        calls.append(source)
        real_replace(source, target)
        if len(calls) == stop_after:
            raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run(raw_dir, data_dir)
    assert not [name for name in OUTPUTS if (data_dir / name).exists()]


@pytest.mark.parametrize("fail_at", range(1, 9))
def test_failure_during_replacement_restores_everything(
    raw_dir, data_dir, monkeypatch, stores, raw, fail_at
):
    run(raw_dir, data_dir)
    first = contents(data_dir)
    write_raw(raw_dir, raw.iloc[2:], stores)  # different input, so different outputs
    real_replace, calls = os.replace, []

    def flaky(source, target):
        calls.append(source)
        if len(calls) == fail_at:
            raise PermissionError("file is open in another program")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(PermissionError):
        run(raw_dir, data_dir)
    assert contents(data_dir) == first
    assert not list(data_dir.rglob("*.bak"))


@pytest.mark.parametrize("after_the_move", [False, True])
@pytest.mark.parametrize("stop_at", range(1, 9))
def test_interrupt_during_replacement_restores_everything(
    raw_dir, data_dir, monkeypatch, stores, raw, caplog, stop_at, after_the_move
):
    run(raw_dir, data_dir)
    first = contents(data_dir)
    write_raw(raw_dir, raw.iloc[2:], stores)
    real_replace, calls = os.replace, []

    def interrupted(source, target):
        calls.append(source)
        if len(calls) == stop_at and not after_the_move:
            raise KeyboardInterrupt
        real_replace(source, target)
        if len(calls) == stop_at:
            raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", interrupted)
    with pytest.raises(KeyboardInterrupt):
        run(raw_dir, data_dir)
    assert contents(data_dir) == first
    assert "could not restore" not in caplog.text


def test_failed_restore_is_reported_and_the_rest_still_restored(
    raw_dir, data_dir, monkeypatch, stores, raw, caplog
):
    run(raw_dir, data_dir)
    first = contents(data_dir)
    write_raw(raw_dir, raw.iloc[2:], stores)
    real_replace, calls = os.replace, []

    def flaky(source, target):
        calls.append(source)
        if len(calls) in (6, 7):  # publishing the audit, then restoring the orders
            raise PermissionError("file is open in another program")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(PermissionError):
        run(raw_dir, data_dir)
    assert "orders_clean.parquet.bak" in caplog.text
    assert (data_dir / (OUTPUTS[0] + ".bak")).read_bytes() == first[OUTPUTS[0]]
    for name in OUTPUTS[1:]:
        assert (data_dir / name).read_bytes() == first[name]


def test_backup_that_cannot_be_deleted_is_only_a_warning(raw_dir, data_dir, monkeypatch, caplog):
    run(raw_dir, data_dir)
    real_unlink = Path.unlink

    def locked(path, missing_ok=False):
        if path.suffix == ".bak" and path.exists():
            raise PermissionError("file is open in another program")
        real_unlink(path, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", locked)
    assert run(raw_dir, data_dir)["status"] == "passed"
    assert "orders_clean.parquet.bak" in caplog.text


def test_old_backups_are_removed_after_a_good_run(raw_dir, data_dir):
    run(raw_dir, data_dir)
    leftover = data_dir / (OUTPUTS[1] + ".bak")
    os.replace(data_dir / OUTPUTS[1], leftover)  # what a power cut could leave
    run(raw_dir, data_dir)
    assert not leftover.exists()


def test_raw_file_changed_during_the_run_stops(raw_dir, data_dir, monkeypatch):
    good = hashes(raw_dir)
    passing = [pipeline.CheckResult("V1 ok", True, "0", "0")]

    def tamper(*args, **kwargs):
        (raw_dir / "stores.csv").write_text("changed")
        return passing

    monkeypatch.setattr(pipeline, "run_checks", tamper)
    with pytest.raises(CleaningError) as error:
        pipeline.run_cleaning(raw_dir, data_dir, good, expected=None)
    assert error.value.rule == "R1"
    assert not (data_dir / OUTPUTS[0]).exists()


def test_old_backup_is_never_restored_over_a_good_file(raw_dir, data_dir, monkeypatch):
    run(raw_dir, data_dir)
    first = contents(data_dir)
    (data_dir / (OUTPUTS[0] + ".bak")).write_bytes(b"left by an older run")

    real_replace, calls = os.replace, []

    def first_move_fails(source, target):
        calls.append(source)
        if len(calls) == 1:
            raise PermissionError("file is open in another program")
        real_replace(source, target)

    monkeypatch.setattr(os, "replace", first_move_fails)
    with pytest.raises(PermissionError):
        run(raw_dir, data_dir)
    assert contents(data_dir) == first


def test_changed_raw_file_stops_before_cleaning(raw_dir, data_dir, monkeypatch):
    monkeypatch.setattr(pipeline, "clean_orders", lambda *a: pytest.fail("should not be reached"))
    with pytest.raises(CleaningError, match="R1"):
        pipeline.run_cleaning(raw_dir, data_dir, {"orders.csv": "0"}, expected=None)


def test_conflicting_duplicates_are_saved_then_cleared(raw_dir, data_dir, raw, stores):
    conflicts = data_dir / "audit" / "duplicate_conflicts.parquet"
    bad = raw.copy()
    bad.loc[1, "gmv"] = "100.01"
    write_raw(raw_dir, bad, stores)
    with pytest.raises(CleaningError):
        run(raw_dir, data_dir)
    assert len(pd.read_parquet(conflicts)) == 2
    assert not (data_dir / OUTPUTS[0]).exists()

    write_raw(raw_dir, raw, stores)
    run(raw_dir, data_dir)
    assert not conflicts.exists()


def test_command_line_exit_codes(raw_dir, data_dir, monkeypatch):
    monkeypatch.setattr(pipeline, "RAW_DIR", raw_dir)
    monkeypatch.setattr(pipeline, "DATA_DIR", data_dir)
    monkeypatch.setattr(pipeline, "RAW_HASHES", hashes(raw_dir))
    monkeypatch.setattr(pipeline, "REAL_DATA_EXPECTED", None)
    assert pipeline.main(["clean"]) == 0
    monkeypatch.setattr(pipeline, "RAW_HASHES", {"orders.csv": "0"})
    assert pipeline.main(["clean"]) == 1


def test_command_line_compares_the_plan_numbers(raw_dir, data_dir, monkeypatch):
    # The small dataset cannot match the real plan numbers, so the command must fail.
    monkeypatch.setattr(pipeline, "RAW_DIR", raw_dir)
    monkeypatch.setattr(pipeline, "DATA_DIR", data_dir)
    monkeypatch.setattr(pipeline, "RAW_HASHES", hashes(raw_dir))
    assert pipeline.main(["clean"]) == 1
    assert not (data_dir / OUTPUTS[0]).exists()


# --- What the console may say, and runs that stop half way -----------------------------------


@pytest.fixture
def command(raw_dir, data_dir, monkeypatch):
    """The clean command on the small data, as somebody types it."""
    monkeypatch.setattr(pipeline, "RAW_DIR", raw_dir)
    monkeypatch.setattr(pipeline, "DATA_DIR", data_dir)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", data_dir.parent / "outputs")
    monkeypatch.setattr(pipeline, "REAL_DATA_EXPECTED", None)

    def run_command():
        monkeypatch.setattr(pipeline, "RAW_HASHES", hashes(raw_dir))
        return pipeline.main(["clean"])

    return run_command


BROKEN = {
    "a quote that never ends": lambda lines: [
        *lines[:3],
        lines[3].replace(",", ',"', 1),
        *lines[4:],
    ],
    "a value too many": lambda lines: [*lines[:3], lines[3] + ",extra", *lines[4:]],
    "a row cut off": lambda lines: [*lines[:3], lines[3][:25], *lines[4:]],
    "no header": lambda lines: lines[1:],
    "bytes that are not text": lambda lines: [*lines[:3], lines[3] + "\udcff", *lines[4:]],
    "an amount in words": lambda lines: [*lines[:3], lines[3].replace(".00", ".x"), *lines[4:]],
    # Here DuckDB has stopped guessing the format, and its message quotes the whole line.
    "a quote far down": lambda lines: [*lines, *lines[1:] * 1_500, 'O0099999,"C000001', lines[1]],
    "a time that is no time": lambda lines: [*lines[:3], lines[3].replace(":", "."), *lines[4:]],
}


@pytest.mark.parametrize("damage", BROKEN)
def test_a_broken_order_file_never_puts_a_row_on_the_console(
    raw_dir, command, caplog, capfd, damage
):
    """Before, DuckDB's message was passed on, with the customer's whole row in it."""
    path = raw_dir / "orders.csv"
    lines = BROKEN[damage](path.read_text(encoding="utf-8").splitlines())
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", errors="surrogateescape")
    assert command() == 1
    written = caplog.text + "".join(capfd.readouterr())
    assert "clean stopped: " in written
    assert "Traceback" not in written
    values = {value.strip('"') for line in lines[:6] for value in line.split(",")}
    values -= set(ORDER_COLUMNS)
    assert not [value for value in values if len(value) > 6 and value in written]
    assert "O0099999" not in written


def test_a_command_stopped_by_the_user_says_so(command, monkeypatch, caplog):
    def stop(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(pipeline, "run_cleaning", stop)
    assert command() == 130
    assert "clean stopped by Ctrl+C" in caplog.text


def test_a_locked_file_is_named_without_its_folder(command, data_dir, monkeypatch, caplog):
    def locked(*_):
        raise PermissionError(13, "Permission denied", str(data_dir / OUTPUTS[0]))

    monkeypatch.setattr(pipeline, "run_cleaning", locked)
    assert command() == 1
    assert "clean stopped: Permission denied: orders_clean.parquet" in caplog.text
    assert str(data_dir) not in caplog.text


def test_a_read_only_lock_file_is_a_message_and_no_traceback(command, data_dir, caplog, capfd):
    assert command() == 0
    lock = data_dir / pipeline.LOCK_FILE
    lock.chmod(stat.S_IREAD)
    try:
        assert command() == 1
    finally:
        lock.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert f"clean stopped: Permission denied: {lock.name}" in caplog.text
    assert "Traceback" not in "".join(capfd.readouterr())


def test_a_read_only_output_stops_one_run_and_not_the_ones_after_it(command, data_dir, caplog):
    """Before, it became a read-only .bak that no later run could replace."""
    assert command() == 0
    first, output = contents(data_dir), data_dir / OUTPUTS[0]
    output.chmod(stat.S_IREAD)
    for _ in range(2):
        assert command() == 1
        assert "read-only: orders_clean.parquet" in caplog.text
        assert contents(data_dir) == first
    output.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert command() == 0
    assert not list(data_dir.rglob("*.bak"))


def test_read_only_conflicts_of_an_earlier_run_do_not_hide_the_reason(
    raw_dir, data_dir, raw, stores, command, caplog
):
    bad = raw.copy()
    bad.loc[1, "gmv"] = "100.01"
    write_raw(raw_dir, bad, stores)
    assert command() == 1
    (data_dir / "audit" / "duplicate_conflicts.parquet").chmod(stat.S_IREAD)
    caplog.clear()
    assert command() == 1
    assert "clean stopped: R6" in caplog.text


# Ends the process at once, without any cleaning up, when the third file is about to move.
KILLED = """
import hashlib, os, sys
from pathlib import Path
from nightowl import pipeline
pipeline.RAW_DIR, pipeline.DATA_DIR, pipeline.OUTPUT_DIR = map(Path, sys.argv[1:])
raw = pipeline.RAW_DIR
pipeline.RAW_HASHES = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in raw.iterdir()}
pipeline.REAL_DATA_EXPECTED = None
real, moves = os.replace, []
def replace(source, target):
    moves.append(target)
    if len(moves) == 4:
        os._exit(9)
    real(source, target)
os.replace = replace
pipeline.main(["clean"])
"""


def test_a_killed_command_is_undone_by_the_next_one(
    raw_dir, data_dir, raw, stores, command, caplog, monkeypatch
):
    assert command() == 0
    first = contents(data_dir)
    write_raw(raw_dir, raw.iloc[2:], stores)
    folders = [str(folder) for folder in (raw_dir, data_dir, data_dir.parent / "outputs")]
    child = [sys.executable, "-B", "-c", KILLED, *folders]
    ended = subprocess.run(child, cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert ended.returncode == 9, ended.stderr
    assert not (data_dir / OUTPUTS[1]).exists()  # half way: one new file, one missing
    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "run_cleaning", lambda *_: pytest.fail("stop here"))
        with pytest.raises(pytest.fail.Exception):
            command()
    assert "did not finish" in caplog.text
    assert contents(data_dir) == first
    assert not (data_dir / NOTE_FILE).exists()
    assert command() == 0
    assert contents(data_dir) != first
