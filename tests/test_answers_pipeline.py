"""The answers command: what it writes, and what it leaves alone when it fails."""

import dataclasses
import json
import shutil
import subprocess

import pandas as pd
import pytest

from nightowl import answer_checks, pipeline
from nightowl.answers import read_questions
from nightowl.config import PROJECT_ROOT, SQL_DIR
from nightowl.economics_checks import check_no_ids
from nightowl.targets import ANSWER_TARGETS, Target
from tests.conftest import TWO_WEEKS

FILES = ("answers.csv", "answers.json", "reconciliation.md", "answers_with_queries.md")


def run(project, targets=()):
    folders = (project / "raw", project / "data", project / "outputs")
    return pipeline.run_answers(*folders, TWO_WEEKS, targets)


def every_file(project) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(project.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def with_m2(two_weeks_source, tmp_path_factory):
    """Two weeks of orders after the clean and economics commands. Never change it."""
    project = tmp_path_factory.mktemp("with_m2") / "project"
    shutil.copytree(two_weeks_source, project)
    pipeline.run_economics(
        project / "raw", project / "data", project / "outputs", TWO_WEEKS, targets=()
    )
    return project


@pytest.fixture
def project(with_m2, tmp_path):
    """A copy that a test may change."""
    return shutil.copytree(with_m2, tmp_path / "project")


@pytest.fixture(scope="module")
def finished(with_m2, tmp_path_factory):
    folder = shutil.copytree(with_m2, tmp_path_factory.mktemp("finished") / "project")
    before = every_file(folder)
    checks = run(folder)
    return folder, before, checks


def test_writes_four_files_and_changes_nothing_else(finished):
    project, before, checks = finished
    after = every_file(project)
    assert {name: after[name] for name in before} == before
    assert set(after) - set(before) == {str(project / "outputs" / name) for name in FILES}
    assert all(check.passed for check in checks)
    assert {check.check.split()[0] for check in checks} == {"A1", "A2", "A3", "A5", "A6"}


def test_csv_holds_twelve_answers_with_the_official_wording(finished):
    project, _, _ = finished
    path = project / "outputs" / "answers.csv"
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")  # so that Excel shows the rupee sign
    table = pd.read_csv(path, encoding="utf-8-sig")
    assert table["question_number"].tolist() == list(range(1, 13))
    assert table["question"].tolist() == list(read_questions(project / "raw").values())


def test_json_keeps_unrounded_values(finished):
    project, _, _ = finished
    text = (project / "outputs" / "answers.json").read_text(encoding="utf-8")
    report = json.loads(text)
    assert [answer["query_file"] for answer in report["answers"]] == [
        f"sql/q{n:02d}.sql" for n in range(1, 13)
    ]
    share = report["answers"][2]["results"][0]
    unrounded = 100 * share["night_orders"] / share["all_orders"]
    assert share["night_share_pct"] == pytest.approx(unrounded, rel=1e-12)
    assert "NaN" not in text
    names = {check["check"].split()[0] for check in report["checks"]}
    assert names == {"A1", "A2", "A3", "A5", "A6"}


def test_no_ids_in_any_file(finished):
    project, _, _ = finished
    texts = {name: (project / "outputs" / name).read_text(encoding="utf-8") for name in FILES}
    assert all(check.passed for check in check_no_ids(texts))


def test_running_twice_gives_identical_files(project):
    run(project)
    first = every_file(project)
    run(project)
    assert every_file(project) == first


# --- Nothing may be written unless everything passes ------------------------------------


def assert_stops(project, message, error=Exception, targets=()):
    before = every_file(project)
    with pytest.raises(error, match=message):
        run(project, targets)
    assert every_file(project) == before


def test_missed_reference_value_stops(project):
    wrong = Target("q01", {}, "delivered_orders", 1, 0)
    assert_stops(project, "A4 q01 delivered_orders", pipeline.ChecksFailedError, [wrong])


def test_disagreement_with_sql_stops(project, monkeypatch):
    real = pipeline.run_queries

    def one_more_order(*arguments):
        results = real(*arguments)
        return {**results, "q01": results["q01"] + 1}

    monkeypatch.setattr(pipeline, "run_queries", one_more_order)
    assert_stops(project, "A2 q01", pipeline.ChecksFailedError)


@pytest.mark.parametrize("order_id", ["order_id", "'O9999999'"], ids=["row twice", "new order"])
def test_orders_cleaned_differently_in_sql_stop(project, monkeypatch, order_id):
    """The answers come from another connection and still agree, so only this check can stop."""
    real = pipeline.check_cleaning
    script = (SQL_DIR / "tables.sql").read_text(encoding="utf-8")
    folder = project / "sql"
    folder.mkdir()
    extra = f"""INSERT INTO clean_orders
        SELECT * REPLACE ({order_id} AS order_id) FROM clean_orders LIMIT 1;"""
    (folder / "tables.sql").write_text(script + extra, encoding="utf-8")

    def with_one_more(*arguments):
        with monkeypatch.context() as patch:
            patch.setattr(answer_checks, "SQL_DIR", folder)
            return real(*arguments)

    monkeypatch.setattr(pipeline, "check_cleaning", with_one_more)
    assert_stops(project, "A2 orders cleaned", pipeline.ChecksFailedError)


def test_missing_m2_output_stops(project):
    (project / "outputs" / "unit_economics.json").unlink()
    assert_stops(project, "nightowl.pipeline economics", pipeline.ModelError)


def test_m2_output_from_other_orders_stops(project):
    path = project / "outputs" / "unit_economics.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**report, "input_sha256": "0" * 64}), encoding="utf-8")
    assert_stops(project, "nightowl.pipeline economics", pipeline.ModelError)


def change_report(project, file, change):
    path = project / "outputs" / file
    report = json.loads(path.read_text(encoding="utf-8"))
    change(report)
    path.write_text(json.dumps(report), encoding="utf-8")


@pytest.mark.parametrize(
    ("file", "change"),
    [
        ("unit_economics.json", lambda r: r["nights"].update(last="2026-10-10")),
        ("unit_economics.json", lambda r: r.update(status="failed")),
        ("unit_economics.json", lambda r: r["tables"].pop("ranges")),
        ("unit_economics.json", lambda r: r["tables"].update(period=[])),
        ("unit_economics.json", lambda r: r.pop("costs")),
        ("eda.json", lambda r: r.update(status="failed")),
        ("eda.json", lambda r: r["tables"].update(night_customers=[])),
    ],
    ids=[
        "other nights",
        "failed",
        "no ranges",
        "empty table",
        "no costs",
        "failed eda",
        "empty eda table",
    ],
)
def test_unusable_m2_output_stops(project, file, change):
    change_report(project, file, change)
    assert_stops(project, "nightowl.pipeline economics", pipeline.ModelError)


def test_changed_range_stops(project):
    """Question 7 quotes a range, so an edited one must not reach the answer table."""
    change_report(
        project, "unit_economics.json", lambda r: r["tables"]["ranges"][0].update(low=999.0)
    )
    assert_stops(project, "A3 ranges", pipeline.ChecksFailedError)


@pytest.mark.parametrize("file", ["unit_economics.json", "eda.json"])
def test_changed_m2_figure_stops(project, file):
    path = project / "outputs" / file
    report = json.loads(path.read_text(encoding="utf-8"))
    if file == "eda.json":
        report["tables"]["night_customers"][0]["customers"] += 1
    else:
        report["tables"]["night_total"][0]["margin_per_order"] += 0.001
    path.write_text(json.dumps(report), encoding="utf-8")
    assert_stops(project, "A3 q0[68]", pipeline.ChecksFailedError)


@pytest.mark.parametrize(
    "file", ["raw/experiment_assignment.csv", "raw/questions.md", "data/audit/row_ledger.parquet"]
)
def test_changed_input_stops(project, file):
    with (project / file).open("ab") as handle:
        handle.write(b"\n")
    assert_stops(project, "changed")


def test_id_in_an_output_stops(project, monkeypatch):
    monkeypatch.setattr(pipeline, "reconciliation", lambda *arguments: "C000001")
    assert_stops(project, "A5 IDs in reconciliation.md", pipeline.ChecksFailedError)


def test_id_in_the_list_of_checks_stops(project, monkeypatch):
    """The checks join answers.json last, after the first search for IDs."""
    real = pipeline.compare

    def with_id(*arguments):
        checks, comparisons = real(*arguments)
        return [dataclasses.replace(checks[0], actual="C000001"), *checks[1:]], comparisons

    monkeypatch.setattr(pipeline, "compare", with_id)
    assert_stops(project, "A5 IDs in answers.json", pipeline.ChecksFailedError)


def test_input_changed_during_the_run_stops(project, monkeypatch):
    real = pipeline.reconciliation

    def tamper(*arguments):
        with (project / "raw" / "orders.csv").open("ab") as handle:
            handle.write(b"\n")
        return real(*arguments)

    monkeypatch.setattr(pipeline, "reconciliation", tamper)
    with pytest.raises(pipeline.CleaningError):
        run(project)
    assert not any((project / "outputs" / name).exists() for name in FILES)
    assert not (project / "data" / ".staging").exists()


def test_failed_replacement_puts_every_old_file_back(project, monkeypatch):
    for name in FILES:
        (project / "outputs" / name).write_text("old", encoding="utf-8")
    real, calls = pipeline.os.replace, []

    def replace(source, target):
        calls.append(source)
        if len(calls) == 4:
            raise PermissionError("stopped")
        real(source, target)

    monkeypatch.setattr(pipeline.os, "replace", replace)
    assert_stops(project, "stopped", PermissionError)


# --- Command line and Git -------------------------------------------------------------------


def test_command_applies_the_reference_values(project, monkeypatch, caplog):
    for name, folder in (("RAW_DIR", "raw"), ("DATA_DIR", "data"), ("OUTPUT_DIR", "outputs")):
        monkeypatch.setattr(pipeline, name, project / folder)
    monkeypatch.setattr(pipeline, "LAUNCH_NIGHTS", TWO_WEEKS)
    assert pipeline.main(["answers"]) == 1  # the design's numbers belong to the real data
    assert "answers stopped: A4" in caplog.text
    monkeypatch.setattr(pipeline, "ANSWER_TARGETS", [])
    assert pipeline.main(["answers"]) == 0


def test_every_question_has_a_reference_value():
    assert {target.table for target in ANSWER_TARGETS} == {f"q{n:02d}" for n in range(1, 13)}


def test_git_keeps_the_answers_and_no_other_csv():
    def ignored(name):
        command = ["git", "check-ignore", "-q", "--no-index", name]
        return subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode == 0

    assert not any(ignored(f"outputs/{name}") for name in FILES)
    assert ignored("outputs/orders.csv") and ignored("answers.csv")
