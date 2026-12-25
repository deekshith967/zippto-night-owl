"""The manifest: which results belong together, and which command must run again."""

import json
import shutil

import pytest

from nightowl import manifest, pipeline
from nightowl.config import OUTPUT_DIR, RAW_HASHES
from nightowl.manifest import NO_CALCULATION, content_hash, differences, origin, read, with_entries
from nightowl.model import ModelError
from tests.conftest import TWO_WEEKS, clean_folder

RAW = {"orders.csv": "1", "cost_sheet.json": "2"}
NIGHTS = {"first": "2026-09-28", "last": "2026-10-11"}


def folders(project):
    return project / "raw", project / "data", project / "outputs"


def change_costs(project):
    """Another cost sheet with the same orders, as if it was supplied again."""
    path = project / "raw" / "cost_sheet.json"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    clean_folder(project / "raw", project / "data")


@pytest.fixture
def code(tmp_path, monkeypatch):
    """A copy of the code that a test may change."""
    copy = shutil.copytree(
        manifest.CODE_DIR, tmp_path / "nightowl", ignore=shutil.ignore_patterns("__pycache__")
    )
    monkeypatch.setattr(manifest, "CODE_DIR", copy)
    return copy


# --- Mixed runs stop the pipeline ----------------------------------------------------------


def test_a_changed_cost_sheet_needs_every_command_again(trial):
    """The audit found this case: old and new costs side by side, with no error anywhere."""
    pipeline.run_experiment(*folders(trial), TWO_WEEKS, ())
    change_costs(trial)
    advice = r"was made from other supplied files \(cost_sheet.json\); run:"
    with pytest.raises(ModelError, match=f"unit_economics.json {advice} .*economics"):
        pipeline.run_answers(*folders(trial), TWO_WEEKS, ())
    pipeline.run_economics(*folders(trial), TWO_WEEKS, ())
    with pytest.raises(ModelError, match=f"answers.json {advice} .*answers"):
        pipeline.run_experiment(*folders(trial), TWO_WEEKS, ())
    pipeline.run_answers(*folders(trial), TWO_WEEKS, ())
    for command in (pipeline.run_fee_decision, pipeline.run_dashboard):
        with pytest.raises(ModelError, match=f"experiment.json {advice} .*experiment"):
            command(*folders(trial), TWO_WEEKS, ())
    assert not (trial / "outputs" / "dashboard.json").exists()


def test_changed_code_needs_every_command_again(trial, code):
    with (code / "metrics.py").open("a", encoding="utf-8") as file:
        file.write("# another calculation\n")
    with pytest.raises(ModelError, match="unit_economics.json was made from other code; run:"):
        pipeline.run_answers(*folders(trial), TWO_WEEKS, ())


@pytest.mark.parametrize("damage", ["missing", "no entry", "not JSON"])
def test_a_result_without_an_entry_stops_the_next_command(trial, damage):
    """So results made before there was a manifest are not used either."""
    path = trial / "outputs" / "manifest.json"
    content = json.loads(path.read_text(encoding="utf-8"))
    del content["files"]["answers.json"]
    path.unlink()
    if damage != "missing":
        path.write_text(json.dumps(content) if damage == "no entry" else "{", encoding="utf-8")
    name = "answers.json" if damage == "no entry" else "unit_economics.json"
    with pytest.raises(ModelError, match=f"{name} is not in manifest.json; run:"):
        pipeline.run_experiment(*folders(trial), TWO_WEEKS, ())


@pytest.mark.parametrize(
    ("name", "command"),
    [
        ("unit_economics.json", pipeline.run_answers),
        ("eda.json", pipeline.run_answers),
        ("answers.json", pipeline.run_experiment),
        ("experiment.json", pipeline.run_fee_decision),
        ("experiment.json", pipeline.run_dashboard),
        ("answers.json", pipeline.run_dashboard),
    ],
)
def test_a_result_edited_by_hand_stops_the_next_command(trial, name, command):
    """Also an old version from Git that was put back: its hash is not the one in the manifest."""
    pipeline.run_experiment(*folders(trial), TWO_WEEKS, ())
    path = trial / "outputs" / name
    path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ModelError, match=f"{name} has changed since the pipeline wrote it; run:"):
        command(*folders(trial), TWO_WEEKS, ())


def test_the_manifest_describes_the_files_on_the_drive(trial):
    entries = read(trial / "outputs")
    assert set(entries) == {
        *("unit_economics.json", "eda.json", "m2_review.html", "answers.csv", "answers.json"),
        *("reconciliation.md", "answers_with_queries.md"),
    }
    for name, entry in entries.items():
        assert entry["sha256"] == content_hash((trial / "outputs" / name).read_bytes())
    assert len({json.dumps(entry["made_from"]) for entry in entries.values()}) == 1


# --- What counts as the same origin --------------------------------------------------------


def test_only_calculating_code_changes_the_origin(code):
    before = origin(RAW, NIGHTS)
    for name in NO_CALCULATION:
        assert (code / name).exists()
        (code / name).write_text("changed", encoding="utf-8")
    assert origin(RAW, NIGHTS) == before
    (code / "clean.py").write_text("changed", encoding="utf-8")
    assert differences(origin(RAW, NIGHTS), before) == "code"


def test_line_ends_of_windows_change_nothing(code):
    before = origin(RAW, NIGHTS)
    text = (code / "clean.py").read_bytes().replace(b"\r\n", b"\n")
    (code / "clean.py").write_bytes(text.replace(b"\n", b"\r\n"))
    assert origin(RAW, NIGHTS) == before


def test_a_changed_query_changes_the_origin(tmp_path, monkeypatch):
    before = origin(RAW, NIGHTS)
    sql = shutil.copytree(manifest.SQL_DIR, tmp_path / "sql")
    monkeypatch.setattr(manifest, "SQL_DIR", sql)
    assert origin(RAW, NIGHTS) == before
    with (sql / "q07.sql").open("a", encoding="utf-8") as file:
        file.write("-- changed\n")
    assert differences(origin(RAW, NIGHTS), before) == "code, queries"


def test_differences_name_the_changed_supplied_files():
    one = origin(RAW, NIGHTS)
    two = origin({**RAW, "cost_sheet.json": "3", "stores.csv": "4"}, {**NIGHTS, "last": "x"})
    assert differences(one, one) == ""
    assert differences(one, two) == "supplied files (cost_sheet.json, stores.csv), nights"


# --- Reading and writing -------------------------------------------------------------------


def test_new_entries_join_the_old_ones(tmp_path):
    one, two = origin(RAW, NIGHTS), origin({**RAW, "stores.csv": "4"}, NIGHTS)
    for files, made_from in (({"a": b"1", "b": b"2"}, one), ({"b": b"3"}, two)):
        text = with_entries(tmp_path, files, made_from)
        (tmp_path / "manifest.json").write_text(text, encoding="utf-8")
    entries = read(tmp_path)
    assert {name: entry["made_from"] for name, entry in entries.items()} == {"a": one, "b": two}
    assert entries["b"]["sha256"] == content_hash(b"3")


@pytest.mark.parametrize(
    "damage",
    [
        {"files": []},
        {"files": {"a": None}},
        {"files": {"a": {"sha256": "1"}}},
        {"files": {"a": {"sha256": 1, "made_from": origin(RAW, NIGHTS)}}},
        {"files": {"a": {"sha256": "1", "made_from": {}}}},
        {"files": {"a": {"sha256": "1", "made_from": {**origin(RAW, NIGHTS), "code": ""}}}},
        {"files": {"a": {"sha256": "1", "made_from": {**origin(RAW, NIGHTS), "raw_files": "1"}}}},
        [],
        None,
    ],
)
def test_a_damaged_manifest_counts_as_no_manifest(tmp_path, damage):
    (tmp_path / "manifest.json").write_text(json.dumps(damage), encoding="utf-8")
    assert read(tmp_path) == {}


# --- The approved results ------------------------------------------------------------------


@pytest.mark.skipif(
    not (OUTPUT_DIR / "dashboard.json").exists(), reason="outputs/dashboard.json is missing"
)
def test_the_saved_results_are_made_by_the_code_of_today():
    """After any change of a calculation, a query or a supplied file: run all six commands."""
    entries = read(OUTPUT_DIR)
    assert set(entries) == set(pipeline.RESULT_FILES) - {"manifest.json"}
    today = origin(RAW_HASHES, {"first": "2026-09-28", "last": "2026-11-22"})
    assert {differences(entry["made_from"], today) for entry in entries.values()} == {""}
    for name, entry in entries.items():
        path = OUTPUT_DIR / name
        # The M2 review page is not in Git, so a fresh copy of the project does not have it.
        if path.exists() or name != pipeline.REVIEW_FILE:
            assert entry["sha256"] == content_hash(path.read_bytes())
