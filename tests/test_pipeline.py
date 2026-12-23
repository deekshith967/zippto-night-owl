"""Running the pipeline, and replacing its outputs safely."""

import hashlib
import json
import os
from pathlib import Path

import pandas as pd
import pytest

from nightowl import pipeline
from nightowl.clean import CleaningError, clean_orders
from tests.conftest import write_raw

OUTPUTS = [
    "processed/orders_clean.parquet",
    "audit/row_ledger.parquet",
    "audit/duplicate_audit.parquet",
    "audit/dq_summary.json",
]


def hashes(folder) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}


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

    monkeypatch.setattr(pipeline.os, "replace", flaky)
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

    monkeypatch.setattr(pipeline.os, "replace", interrupted)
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

    monkeypatch.setattr(pipeline.os, "replace", flaky)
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

    monkeypatch.setattr(pipeline.os, "replace", interrupted)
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

    monkeypatch.setattr(pipeline.os, "replace", flaky)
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

    monkeypatch.setattr(pipeline.os, "replace", first_move_fails)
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
