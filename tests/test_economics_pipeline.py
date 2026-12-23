"""The economics command: what it writes, and what it leaves alone when it fails."""

import json
import os
import re
import shutil

import pandas as pd
import pytest

from nightowl import pipeline
from nightowl.economics_checks import check_no_ids
from nightowl.review import text_without_library
from nightowl.targets import Target
from tests.conftest import TWO_WEEKS

DATA_FILES = ("processed/orders_model.parquet", "processed/store_nights.parquet")
SHARED_FILES = ("unit_economics.json", "eda.json", "m2_review.html")


def paths(project):
    return [
        *(project / "data" / name for name in DATA_FILES),
        *(project / "outputs" / name for name in SHARED_FILES),
    ]


def run(project, targets=()):
    folders = (project / "raw", project / "data", project / "outputs")
    return pipeline.run_economics(*folders, TWO_WEEKS, targets)


def every_file(project) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(project.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def finished(two_weeks_source, tmp_path_factory):
    """One good run, for the tests that only read its files."""
    project = tmp_path_factory.mktemp("finished") / "project"
    shutil.copytree(two_weeks_source, project)
    before = every_file(project)
    checks = run(project)
    return project, before, checks


def test_writes_five_files_and_changes_nothing_else(finished):
    project, before, checks = finished
    after = every_file(project)
    assert {k: after[k] for k in before} == before
    assert set(after) - set(before) == {str(path) for path in paths(project)}
    assert all(check.passed for check in checks)
    assert {"U1", "U9", "U12", "U14"} <= {check.check.split()[0] for check in checks}


def test_tables_hold_every_order_and_store_night(finished):
    project, _, _ = finished
    orders = pd.read_parquet(paths(project)[0])
    store_nights = pd.read_parquet(paths(project)[1])
    clean = pd.read_parquet(project / "data" / "processed" / "orders_clean.parquet")
    pd.testing.assert_frame_equal(orders[clean.columns], clean)
    assert len(store_nights) == 3 * 14
    assert orders["store_cost"].sum() == pytest.approx(3 * 14 * 2300)


def test_json_has_the_tables_and_no_ids(finished):
    project, _, _ = finished
    texts = {
        name: (project / "outputs" / name).read_text(encoding="utf-8") for name in SHARED_FILES
    }
    economics, exploratory = (json.loads(texts[name]) for name in SHARED_FILES[:2])
    assert {"night_total", "night_by_city", "ranges", "halves"} <= set(economics["tables"])
    assert {"baskets", "service", "night_customers"} <= set(exploratory["tables"])
    assert economics["nights"] == {"first": "2026-09-28", "last": "2026-10-11"}
    assert economics["tables"]["night_total"][0]["store_cost"] == 3 * 14 * 2300
    # An hour with no orders has no ratio: null, never NaN or 0.
    empty = [r for r in economics["tables"]["night_by_hour"] if r["orders"] == 0]
    assert empty and all(row["margin_per_order"] is None for row in empty)
    assert {"U1", "U9", "U12"} <= {c["check"].split()[0] for c in economics["checks"]}
    assert "NaN" not in texts[SHARED_FILES[0]]
    cleaned = {name: text_without_library(text) for name, text in texts.items()}
    assert all(check.passed for check in check_no_ids(cleaned))


def test_cancelled_orders_before_launch_and_test_orders_do_not_count(finished):
    project, _, _ = finished
    text = (project / "outputs" / SHARED_FILES[0]).read_text(encoding="utf-8")
    rows = json.loads(text)["tables"]["cancellations"]
    assert [row["cancelled_orders"] for row in rows] == [0, 0]


def test_running_twice_gives_identical_files(two_weeks):
    run(two_weeks)
    first = every_file(two_weeks)
    run(two_weeks)
    assert every_file(two_weeks) == first


# --- Nothing may be written unless everything passes ------------------------------


def test_missed_target_stops(two_weeks):
    before = every_file(two_weeks)
    wrong = Target("night_total", {}, "orders", 1, 0)
    with pytest.raises(pipeline.ChecksFailedError, match="U13 night_total orders"):
        run(two_weeks, [wrong])
    assert every_file(two_weeks) == before


def test_failed_check_stops(two_weeks, monkeypatch):
    before = every_file(two_weeks)
    real = pipeline.calculate

    def one_rupee_out(*arguments):
        result = real(*arguments)
        result.tables["night_total"]["margin"] += 1
        return result

    monkeypatch.setattr(pipeline, "calculate", one_rupee_out)
    with pytest.raises(pipeline.ChecksFailedError, match="U6.*U9"):
        run(two_weeks)
    assert every_file(two_weeks) == before


def test_id_in_an_output_stops(two_weeks, monkeypatch):
    before = every_file(two_weeks)
    monkeypatch.setattr(pipeline, "review_page", lambda tables: "<p>C000001</p>")
    with pytest.raises(pipeline.ChecksFailedError, match="U12 IDs in m2_review.html"):
        run(two_weeks)
    assert every_file(two_weeks) == before


@pytest.mark.parametrize("file", ["raw/stores.csv", "data/processed/orders_clean.parquet"])
def test_changed_input_stops(two_weeks, file):
    with (two_weeks / file).open("ab") as handle:
        handle.write(b"\n")
    before = every_file(two_weeks)
    with pytest.raises(Exception, match="changed|hash|match"):
        run(two_weeks)
    assert every_file(two_weeks) == before


def test_input_changed_during_the_run_stops(two_weeks, monkeypatch):
    real = pipeline.review_page

    def tamper(tables):
        with (two_weeks / "raw" / "orders.csv").open("ab") as handle:
            handle.write(b"\n")
        return real(tables)

    monkeypatch.setattr(pipeline, "review_page", tamper)
    with pytest.raises(pipeline.CleaningError):
        run(two_weeks)
    assert not any(path.exists() for path in paths(two_weeks))
    assert not (two_weeks / "data" / ".staging").exists()


@pytest.mark.parametrize("stop_at", [1, 3, 5])
@pytest.mark.parametrize("error", [PermissionError, KeyboardInterrupt])
def test_failed_first_run_leaves_no_outputs(two_weeks, monkeypatch, stop_at, error):
    before = every_file(two_weeks)
    monkeypatch.setattr(pipeline.os, "replace", stops_at(stop_at, error))
    with pytest.raises(error):
        run(two_weeks)
    assert every_file(two_weeks) == before


@pytest.mark.parametrize("stop_at", [1, 2, 6, 9, 10])
def test_failed_replacement_puts_every_old_file_back(two_weeks, monkeypatch, stop_at):
    for path in paths(two_weeks):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("old", encoding="utf-8")
    before = every_file(two_weeks)
    monkeypatch.setattr(pipeline.os, "replace", stops_at(stop_at, PermissionError))
    with pytest.raises(PermissionError):
        run(two_weeks)
    assert every_file(two_weeks) == before


def stops_at(count, error):
    """os.replace, except that call number `count` fails."""
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(source)
        if len(calls) == count:
            raise error("stopped")
        real(source, target)

    return replace


# --- Command line -----------------------------------------------------------------


def test_command_line_exit_codes(two_weeks, monkeypatch, caplog):
    for name, folder in (("RAW_DIR", "raw"), ("DATA_DIR", "data"), ("OUTPUT_DIR", "outputs")):
        monkeypatch.setattr(pipeline, name, two_weeks / folder)
    monkeypatch.setattr(pipeline, "LAUNCH_NIGHTS", TWO_WEEKS)
    assert pipeline.main(["economics"]) == 1  # the plan's numbers belong to the real data
    assert re.search("economics stopped: U13", caplog.text)
    monkeypatch.setattr(pipeline, "TABLE_TARGETS", [])
    monkeypatch.setattr(pipeline, "RANGE_TARGETS", [])
    assert pipeline.main(["economics"]) == 0
    (two_weeks / "data" / "audit" / "dq_summary.json").unlink()
    assert pipeline.main(["economics"]) == 1
    assert pipeline.main(["clean", "economics"]) == 2
