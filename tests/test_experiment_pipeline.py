"""The experiment command: what it writes, and what it leaves alone when it fails."""

import dataclasses
import json
import shutil
import subprocess

import duckdb
import pandas as pd
import pytest

from nightowl import pipeline
from nightowl.config import PROJECT_ROOT
from nightowl.economics_checks import ID_PATTERN, check_no_ids
from nightowl.experiment import ASSUMPTIONS, NO_FADE
from nightowl.targets import EFFECT_TARGETS, EXPERIMENT_TARGETS, Target
from tests.conftest import TWO_WEEKS, added_files, sign

FILE = "experiment.json"
COLUMNS = {
    "groups": "experiment_group users night_orders night_customers night_contribution "
    "all_contribution lowest_night_fee highest_night_fee",
    "balance": "variable test free control difference standardised_difference standard_error low "
    "high statistic df_terms df_residual p_value",
    "effects": "metric role causal free_numerator free_denominator free_value control_numerator "
    "control_denominator control_value difference standard_error degrees_of_freedom low high "
    "interval_method lift_pct lift_low lift_high lift_method test p_value adjusted_difference "
    "adjusted_standard_error adjusted_low adjusted_high adjusted_p adjusted_method bootstrap_low "
    "bootstrap_high methods_disagree holm_p conclusion",
    "weekly": "week free_orders control_orders free_per_user control_per_user difference "
    "standard_error degrees_of_freedom low high lift_pct lift_low lift_high",
    "novelty": "free_early_per_user control_early_per_user free_late_per_user "
    "control_late_per_user difference standard_error degrees_of_freedom low high p_value "
    "conclusion sentence early_lift_pct late_lift_pct lift_change lift_change_low "
    "lift_change_high",
    "economics": "free_contribution_per_order control_contribution_per_order from_extra_orders "
    "from_each_order total_effect break_even_lift_pct observed_lift_pct money_result",
    "projection": "experiment_group network_users night_contribution_per_user "
    "network_contribution night_store_cost network_result low high assumptions",
}
ROWS = {
    **{"groups": 2, "balance": 12, "effects": 9, "weekly": 8},
    **{"novelty": 1, "economics": 1, "projection": 2},
}


COMMANDS = {
    "clean": "run_cleaning",
    "economics": "run_economics",
    "answers": "run_answers",
    "experiment": "run_experiment",
    "decision": "run_fee_decision",
    "dashboard": "run_dashboard",
}


def run(project, targets=()):
    folders = (project / "raw", project / "data", project / "outputs")
    return pipeline.run_experiment(*folders, TWO_WEEKS, targets)


def every_file(project) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(project.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def finished(trial_source, tmp_path_factory):
    project = shutil.copytree(trial_source, tmp_path_factory.mktemp("finished") / "trial")
    before = every_file(project)
    checks = run(project)
    return project, before, checks


@pytest.fixture(scope="module")
def report(finished):
    return json.loads((finished[0] / "outputs" / FILE).read_text(encoding="utf-8"))


def test_writes_one_file_and_changes_nothing_else(finished):
    project, before, checks = finished
    assert added_files(project, before, every_file(project)) == {f"outputs/{FILE}"}
    assert all(check.passed for check in checks)
    assert {check.check.split()[0] for check in checks} == {"E1", "E2", "E3", "E4", "E5", "E6"}


def test_cleaning_recorded_the_hash_of_the_customer_file(finished):
    """Otherwise a changed customers.csv would not be noticed."""
    summary = json.loads((finished[0] / "data/audit/dq_summary.json").read_text(encoding="utf-8"))
    assert "customers.csv" in summary["raw_sha256"]


def test_tables_columns_and_rows_are_fixed(report):
    """A user-level table, or a column nobody approved, would fail here."""
    assert set(report) == {"status", "input_sha256", "nights", "draws", "seed", "tables", "checks"}
    assert {name: len(rows) for name, rows in report["tables"].items()} == ROWS
    for name, rows in report["tables"].items():
        assert all(list(row) == COLUMNS[name].split() for row in rows), name
    assert (report["status"], report["draws"], report["seed"]) == ("passed", 5000, 20260928)
    assert report["checks"]


def test_fixed_sentences_reach_the_file(report):
    tables = report["tables"]
    assert [row["assumptions"] for row in tables["projection"]] == [ASSUMPTIONS] * 2
    assert tables["novelty"][0]["conclusion"] == "not shown"
    assert tables["novelty"][0]["sentence"] == NO_FADE
    for name in set(tables) - {"projection"}:
        assert "network" not in json.dumps(tables[name])


def test_no_ids_and_no_invalid_numbers(finished):
    text = (finished[0] / "outputs" / FILE).read_text(encoding="utf-8")
    assert all(check.passed for check in check_no_ids({FILE: text}))
    assert "NaN" not in text and "Infinity" not in text


def test_running_twice_gives_an_identical_file(trial):
    run(trial)
    first = every_file(trial)
    run(trial)
    assert every_file(trial) == first


# --- Nothing may be written unless everything passes ------------------------------------


def assert_stops(project, message, error=Exception, targets=()):
    (project / "outputs" / FILE).write_text("old", encoding="utf-8")
    before = every_file(project)
    with pytest.raises(error, match=message) as stopped:
        run(project, targets)
    assert every_file(project) == before
    assert not ID_PATTERN.search(str(stopped.value))


def change_report(project, file, change):
    path = project / "outputs" / file
    report = json.loads(path.read_text(encoding="utf-8"))
    change(report)
    path.write_text(json.dumps(report), encoding="utf-8")
    sign(project / "outputs")  # so that the checks of the content are reached


def test_missed_reference_value_stops(trial):
    wrong = Target("groups", {"experiment_group": "control"}, "users", 31, 0)
    assert_stops(trial, "E7 groups control users", pipeline.ChecksFailedError, [wrong])


@pytest.mark.parametrize(
    ("file", "command"),
    [("unit_economics.json", "economics"), ("eda.json", "economics"), ("answers.json", "answers")],
)
def test_missing_earlier_output_names_the_right_command(trial, file, command):
    (trial / "outputs" / file).unlink()
    assert_stops(trial, f"nightowl.pipeline {command}$", pipeline.ModelError)


@pytest.mark.parametrize(
    ("file", "change", "command"),
    [
        ("answers.json", lambda r: r.update(status="failed"), "answers"),
        ("answers.json", lambda r: r.update(input_sha256="0" * 64), "answers"),
        ("answers.json", lambda r: r.pop("answers"), "answers"),
        ("answers.json", lambda r: r["answers"].pop(), "answers"),
        ("answers.json", lambda r: r["answers"][11].pop("results"), "answers"),
        ("unit_economics.json", lambda r: r.update(status="failed"), "economics"),
        ("unit_economics.json", lambda r: r.update(input_sha256="0" * 64), "economics"),
        ("unit_economics.json", lambda r: r["nights"].update(last="2026-10-10"), "economics"),
        ("unit_economics.json", lambda r: r["tables"].pop("night_by_week"), "economics"),
        ("unit_economics.json", lambda r: r["tables"].update(cancellations=[]), "economics"),
    ],
)
def test_unusable_earlier_output_stops(trial, file, change, command):
    change_report(trial, file, change)
    assert_stops(trial, f"nightowl.pipeline {command}$", pipeline.ModelError)


@pytest.mark.parametrize(
    ("file", "change", "message"),
    [
        (
            "unit_economics.json",
            lambda r: r["tables"]["night_total"][0].update(direct_contribution=1.0),
            "E3 users night_contribution",
        ),
        (
            "unit_economics.json",
            lambda r: r["tables"]["night_total"][0].update(store_cost=1.0),
            "E5 projection",
        ),
        (
            "answers.json",
            lambda r: r["answers"][11]["results"][0].update(lift_pct=1.0),
            "E3 figures that differ from question 12",
        ),
    ],
)
def test_changed_earlier_figure_stops(trial, file, change, message):
    change_report(trial, file, change)
    assert_stops(trial, message, pipeline.ChecksFailedError)


@pytest.mark.parametrize(
    "file", ["raw/customers.csv", "raw/experiment_assignment.csv", "data/audit/row_ledger.parquet"]
)
def test_changed_input_stops(trial, file):
    with (trial / file).open("ab") as handle:
        handle.write(b"\n")
    assert_stops(trial, "changed")


def test_disagreement_with_sql_stops_without_naming_anyone(trial, monkeypatch):
    real = pipeline.sql_results

    def one_more_order(*arguments):
        results = real(*arguments)
        users = results["users"]
        return {**results, "users": users.assign(night_orders=users["night_orders"] + 1)}

    monkeypatch.setattr(pipeline, "sql_results", one_more_order)
    assert_stops(trial, "60 in night_orders", pipeline.ChecksFailedError)


def test_id_in_a_table_stops(trial, monkeypatch):
    real = pipeline.calculate_experiment

    def with_id(*arguments, **options):
        tables = real(*arguments, **options)
        return {**tables, "novelty": tables["novelty"].assign(sentence="C000001")}

    monkeypatch.setattr(pipeline, "calculate_experiment", with_id)
    assert_stops(trial, "E6 IDs in experiment.json", pipeline.ChecksFailedError)


def test_id_in_the_list_of_checks_stops(trial, monkeypatch):
    """The checks join the file last, after the first search for IDs."""
    real = pipeline.compare_tables

    def with_id(*arguments):
        checks = real(*arguments)
        return [dataclasses.replace(checks[0], actual="C000001"), *checks[1:]]

    monkeypatch.setattr(pipeline, "compare_tables", with_id)
    assert_stops(trial, "E6 IDs in experiment.json", pipeline.ChecksFailedError)


def test_input_changed_during_the_run_stops(trial, monkeypatch):
    real = pipeline.sql_results

    def tamper(*arguments):
        found = real(*arguments)
        with (trial / "raw" / "customers.csv").open("ab") as handle:
            handle.write(b"\n")
        return found

    monkeypatch.setattr(pipeline, "sql_results", tamper)
    with pytest.raises(pipeline.CleaningError):
        run(trial)
    assert not (trial / "outputs" / FILE).exists()
    assert not (trial / "data" / ".staging").exists()


def test_the_file_states_the_draws_and_seed_that_were_used(trial, monkeypatch):
    real, used = pipeline.calculate_experiment, []

    def spy(*arguments, draws, seed):
        used.extend([draws, seed])
        return real(*arguments, draws=draws, seed=seed)

    monkeypatch.setattr(pipeline, "calculate_experiment", spy)
    run(trial)
    report = json.loads((trial / "outputs" / FILE).read_text(encoding="utf-8"))
    assert used == [report["draws"], report["seed"]] == [5_000, 20260928]


@pytest.mark.parametrize(
    "error",
    [
        duckdb.InvalidInputException("CSV Error\nOriginal Line: C000001,Mumbai,2025-01-01"),
        pd.errors.MergeError("Merge keys are not unique\nDuplicates in right:\n C000001"),
        ValueError("could not convert string to float: 'C000001'"),
        ValueError("time data 25-01-01 Mumbai does not match"),  # no ID, but still from a row
        KeyError("C000001,Mumbai"),  # a kind of error that nobody expected
        OSError("Error reading 'C000001,Mumbai'"),
        OSError(5, "Error", b"C000001,Mumbai"),  # the filter itself failed on this one
        pipeline.ModelError("a message of ours that quotes C000001,Mumbai"),
    ],
)
@pytest.mark.parametrize("command", COMMANDS)
def test_library_errors_never_reach_the_log_with_a_row(
    tmp_path, monkeypatch, caplog, capfd, command, error
):
    """Libraries quote the row they failed on. Only the kind of error and its place are logged."""

    def fail(*_):
        raise error

    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path / "outputs")
    monkeypatch.setattr(pipeline, COMMANDS[command], fail)
    assert pipeline.main([command]) == 1
    assert f"{command} stopped: {type(error).__name__} in test_experiment_" in caplog.text
    assert "Traceback" not in "".join(capfd.readouterr())
    assert not ID_PATTERN.search(caplog.text)
    assert "Mumbai" not in caplog.text


# --- Command line, reference values and Git ------------------------------------------------


def test_command_applies_the_reference_values(trial, monkeypatch, caplog):
    for name, folder in (("RAW_DIR", "raw"), ("DATA_DIR", "data"), ("OUTPUT_DIR", "outputs")):
        monkeypatch.setattr(pipeline, name, trial / folder)
    monkeypatch.setattr(pipeline, "LAUNCH_NIGHTS", TWO_WEEKS)
    assert pipeline.main(["experiment"]) == 1  # the plan's numbers belong to the real data
    assert "experiment stopped: E7" in caplog.text
    assert not ID_PATTERN.search(caplog.text)
    assert not (trial / "outputs" / FILE).exists()
    monkeypatch.setattr(pipeline, "EXPERIMENT_TARGETS", [])
    assert pipeline.main(["experiment"]) == 0


def test_reference_values_cover_the_plan():
    """Group sizes, the fee, Part 3 of the plan, question 12 and the store cost."""
    values = {(t.table, *t.where.values(), t.column): t.value for t in EXPERIMENT_TARGETS}
    assert values["groups", "free_delivery", "users"] == 21_098
    assert values["groups", "control", "highest_night_fee"] == 25
    assert values["balance", "joint test, HC2 robust", "statistic"] == 3.7456
    assert values["effects", "night_orders_per_user", "lift_pct"] == 14.85
    assert values["projection", "control", "night_store_cost"] == 2_060_800


def test_effects_recorded_after_the_first_run_are_guarded_too():
    values = {(t.table, *t.where.values(), t.column): t.value for t in EFFECT_TARGETS}
    assert all(target in EXPERIMENT_TARGETS for target in EFFECT_TARGETS)
    assert len(values) == len(EFFECT_TARGETS) == 51
    assert {t.table for t in EFFECT_TARGETS} == {
        *("effects", "weekly", "novelty", "economics", "projection"),
    }
    assert values["effects", "night_contribution_per_user", "difference"] == -12.4774
    assert values["novelty", "difference"] == 0.0477


def test_git_keeps_the_grouped_results():
    command = ["git", "check-ignore", "-q", "--no-index", f"outputs/{FILE}"]
    assert subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode == 1
