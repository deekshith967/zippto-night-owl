"""The decision command: what it writes, and what it leaves alone when it fails."""

import dataclasses
import json
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

from nightowl import fee_decision, fee_decision_checks, pipeline
from nightowl.config import LAUNCH_NIGHTS, PROJECT_ROOT
from nightowl.economics_checks import ID_PATTERN, check_no_ids
from nightowl.experiment import ASSUMPTIONS
from nightowl.fee_decision import CHANGE, CITY_ASSUMPTION, CITY_NOTE, FEES_NOTE, POST_HOC
from nightowl.fee_decision_checks import FEWEST_FOR_SQL
from nightowl.targets import FEE_TARGETS, FEE_TARGETS_BEFORE, Target
from tests.conftest import (
    EXAMPLE_ORDERS_CSV,
    _read,
    added_files,
    clean_folder,
    sign,
    write_answer_files,
    write_costs,
    write_customers,
    write_raw,
)

FILE = "fee_decision.json"
CITIES = ("Bengaluru", "Gurugram", "Hyderabad", "Mumbai")
USERS = 1_800  # more than 200 of each group in each city, so SQL covers every range
ROWS = {
    **{"city_results": 36, "city_mix": 8, "network": 2},
    **{"fees": 2, "order_margin": 1, "over_time": 44},
}
COLUMNS = {
    "city_results": "view scenario city basis city_users group_users night_orders "
    "contribution_per_user contribution night_store_cost result low high widened_low "
    "widened_high conclusion assumptions",
    "city_mix": "scenario city city_users users_at_group_mix users_more contribution_per_user "
    "city_mix_term",
    "network": "scenario sum_of_cities network_projection difference city_mix_term unexplained "
    "assumptions",
    "fees": "experiment_group assigned_fee night_orders at_assigned_fee",
    "order_margin": "status free_orders control_orders free_value control_value difference "
    "standard_error degrees_of_freedom low high reading",
    "over_time": "measure period status free_users free_total free_value free_low free_high "
    "control_users control_total control_value control_low control_high difference "
    "standard_error degrees_of_freedom low high reading",
}


def made_up_orders(free: set[str]) -> pd.DataFrame:
    """Eight weeks of night orders by users who stay in their own city. Seeded, so repeatable."""
    rng = np.random.default_rng(7)
    lines = [EXAMPLE_ORDERS_CSV.splitlines()[0]]
    for user in range(USERS):
        customer, city = f"C{user:06d}", CITIES[user % 4]
        store, rider = f"S{city[:3].upper()}00", f"R{city[:3].upper()}001"
        for _ in range(rng.poisson(1.5)):
            number = len(lines)
            day = LAUNCH_NIGHTS[rng.integers(len(LAUNCH_NIGHTS))]
            at_night = rng.random() < 0.7
            hour = rng.integers(0, 4) if at_night else 12
            fee = (0.0 if customer in free else 25.0) if at_night else 15.0
            lines.append(
                f"O{number:07d},{customer},{store},{rider},{city},{day:%Y-%m-%d} {hour:02d}:"
                f"{number % 60:02d}:{number // 60 % 60:02d},app,DELIVERED,"
                f"{rng.integers(100, 900)}.00,0.0,{fee},,15,9.0,False"
            )
    first = lines[1].split(",")
    refund = [first[0] + "-R", *first[1:5], "2026-11-22 23:00:00", "app", "REFUNDED", "-50.00"]
    lines.append(",".join([*refund, "0.0", "0.0", "", "15", "", "False"]))
    return _read("\n".join(lines) + "\n")


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    """Made-up data after the clean, economics, answers and experiment commands."""
    project = tmp_path_factory.mktemp("decision")
    customers = [f"C{user:06d}" for user in range(USERS)]
    chosen = np.random.default_rng(1).permutation(USERS)[: USERS // 2]
    free = {customers[user] for user in chosen}
    stores = ["store_id,city,night_enabled", *(f"S{c[:3].upper()}00,{c},True" for c in CITIES)]
    raw_dir = write_raw(project / "raw", made_up_orders(free), _read("\n".join(stores) + "\n"))
    write_answer_files(write_costs(raw_dir), customers, free)
    write_customers(raw_dir, {c: (CITIES[n % 4], 60 + n % 200) for n, c in enumerate(customers)})
    clean_folder(raw_dir, project / "data")
    folders = (raw_dir, project / "data", project / "outputs")
    for command in (pipeline.run_economics, pipeline.run_answers, pipeline.run_experiment):
        command(*folders, LAUNCH_NIGHTS, ())
    return project


@pytest.fixture
def project(source, tmp_path):
    return shutil.copytree(source, tmp_path / "decision")


def run(project, targets=()):
    folders = (project / "raw", project / "data", project / "outputs")
    return pipeline.run_fee_decision(*folders, LAUNCH_NIGHTS, targets)


def every_file(project) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(project.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def finished(source, tmp_path_factory):
    project = shutil.copytree(source, tmp_path_factory.mktemp("finished") / "decision")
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
    assert {check.check.split()[0] for check in checks} == {"F1", "F2", "F3", "F4", "F5", "F6"}


def test_tables_columns_and_rows_are_fixed(report):
    """A user-level table, or a column nobody approved, would fail here."""
    assert {name: len(rows) for name, rows in report["tables"].items()} == ROWS
    for name, rows in report["tables"].items():
        assert all(list(row) == COLUMNS[name].split() for row in rows), name
    assert report["status"] == "passed" and report["city_statements"] == 8
    assert report["checks"][-1]["check"] == f"F6 IDs in {FILE}"


def test_sql_covered_every_range_here(report):
    projected = [r for r in report["tables"]["city_results"] if r["basis"] == "projection"]
    assert min(row["group_users"] for row in projected) >= FEWEST_FOR_SQL
    assert all(row["widened_low"] is not None for row in projected)


def test_fixed_sentences_reach_the_file(report):
    notes = [report[name] for name in ("city_note", "over_time_note", "fees_note")]
    assert notes == [CITY_NOTE, POST_HOC, FEES_NOTE]
    assert "delivered" in FEES_NOTE
    assert {r["assumptions"] for r in report["tables"]["network"]} == {ASSUMPTIONS}
    for row in report["tables"]["city_results"]:
        expected = f"{ASSUMPTIONS} {CITY_ASSUMPTION}" if row["basis"] == "projection" else None
        assert row["assumptions"] == expected


def test_no_ids_and_no_invalid_numbers(finished):
    text = (finished[0] / "outputs" / FILE).read_text(encoding="utf-8")
    assert all(check.passed for check in check_no_ids({FILE: text}))
    assert "NaN" not in text and "Infinity" not in text


def test_running_twice_gives_an_identical_file(project, finished):
    run(project)
    first = (project / "outputs" / FILE).read_bytes()
    run(project)
    assert (project / "outputs" / FILE).read_bytes() == first
    assert first == (finished[0] / "outputs" / FILE).read_bytes()


# --- Nothing may be written unless everything passes ------------------------------------


def assert_stops(project, message, error=pipeline.ChecksFailedError, targets=()):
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


def test_missed_reference_value_stops(project):
    wrong = Target("fees", {"experiment_group": "control"}, "assigned_fee", 26, 0)
    assert_stops(project, "F7 fees control assigned_fee", targets=[wrong])


def test_missing_experiment_names_the_command(project):
    (project / "outputs" / "experiment.json").unlink()
    assert_stops(project, "nightowl.pipeline experiment$", pipeline.ModelError)


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.update(status="failed"),
        lambda r: r.update(input_sha256="0" * 64),
        lambda r: r["nights"].update(last="2026-11-21"),
        lambda r: r.pop("tables"),
        lambda r: r["tables"].pop("projection"),
        lambda r: r["tables"].update(novelty=[]),
    ],
)
def test_unusable_experiment_stops(project, change):
    change_report(project, "experiment.json", change)
    assert_stops(project, "nightowl.pipeline experiment$", pipeline.ModelError)


@pytest.mark.parametrize(
    ("place", "column", "message"),
    [
        ("unit_economics night_by_city 0", "margin", "F2 city_results official"),
        ("unit_economics night_by_city 3", "margin_after_22pct_refunds", "F2 .*after 22%.*Mumbai"),
        ("unit_economics night_by_city 0", "store_cost", "F2 .*night_store_cost"),
        ("unit_economics night_total 0", "store_cost", "F2 store cost of the cities"),
        ("experiment projection 0", "network_result", "F3 network"),
        ("experiment projection 1", "network_result", "F3 network"),
        ("experiment effects 0", "difference", "F4 over_time"),
        ("experiment weekly 0", "low", "F4 over_time .*week 9 low"),
        ("experiment weekly 7", "high", "F4 over_time .*week 16 high"),
        ("experiment novelty 0", "high", "F4 over_time .*change"),
        ("experiment novelty 0", "free_early_per_user", "F4 over_time .*weeks 9 to 12 free_value"),
        ("experiment novelty 0", "control_late_per_user", "F4 .*weeks 13 to 16 control_value"),
        ("experiment groups 0", "highest_night_fee", "F4 free_delivery: highest fee"),
        ("experiment groups 1", "lowest_night_fee", "F4 fees control assigned_fee"),
    ],
)
def test_changed_earlier_figure_stops(project, place, column, message):
    """Two paise or more is noticed: the figures must rest on the approved results."""
    file, table, row = place.split()

    def two_paise_more(report):
        report["tables"][table][int(row)][column] += 0.02

    change_report(project, f"{file}.json", two_paise_more)
    assert_stops(project, message)


def test_changed_contribution_total_stops(project):
    """M4's totals by group give the margin of an order."""

    def one_rupee_more(report):
        for row in report["tables"]["effects"]:
            if row["metric"] == "night_contribution_per_user":
                row["free_numerator"] += 1

    change_report(project, "experiment.json", one_rupee_more)
    assert_stops(project, "F4 order_margin free_value")


@pytest.mark.parametrize(
    "file", ["raw/customers.csv", "raw/orders.csv", "data/processed/orders_clean.parquet"]
)
def test_changed_input_stops(project, file):
    with (project / file).open("ab") as handle:
        handle.write(b"\n")
    assert_stops(project, "changed", Exception)


def test_disagreement_with_sql_stops(project, monkeypatch):
    real = pipeline.sql_tables

    def one_paisa_more(*arguments):
        found = real(*arguments)
        cities = found["city_results"]
        return {**found, "city_results": cities.assign(result=cities["result"] + 0.01)}

    monkeypatch.setattr(pipeline, "sql_tables", one_paisa_more)
    assert_stops(project, "F5 city_results")


@pytest.mark.parametrize(
    ("limit", "value", "message"),
    [
        ("FEWEST_FOR_SQL", 5_000, "F5 smallest group behind a range"),
        ("CITY_STATEMENTS", 10, "F5 official statements about cities"),
    ],
)
def test_ranges_that_are_not_covered_stop(project, monkeypatch, limit, value, message):
    """SQL must check every range, and the ranges must be widened for every statement."""
    monkeypatch.setattr(fee_decision_checks, limit, value)
    assert_stops(project, message)


def test_a_gap_the_city_mix_does_not_explain_stops(project, monkeypatch):
    """The gap is measured on its own. It is never set to the city-mix term."""
    real = fee_decision._city_mix

    def one_rupee_more(users):
        mix = real(users)
        return mix.assign(city_mix_term=mix["city_mix_term"] + 1)

    monkeypatch.setattr(fee_decision, "_city_mix", one_rupee_more)
    assert_stops(project, "F3 everyone pays ₹25: gap left after the city mix.*got -4.0000")


def test_id_in_a_table_or_a_check_stops(project, monkeypatch):
    real_tables, real_checks = pipeline.calculate_fee_decision, pipeline.compare_with_sql

    def in_a_table(*arguments):
        found = real_tables(*arguments)
        return {**found, "over_time": found["over_time"].assign(status="C000001")}

    def in_a_check(*arguments):
        found = real_checks(*arguments)
        return [dataclasses.replace(found[0], actual="C000001"), *found[1:]]

    with monkeypatch.context() as patch:
        patch.setattr(pipeline, "calculate_fee_decision", in_a_table)
        assert_stops(project, f"F6 IDs in {FILE}")
    monkeypatch.setattr(pipeline, "compare_with_sql", in_a_check)
    assert_stops(project, f"F6 IDs in {FILE}")


# --- Command line, reference values and Git ------------------------------------------------


def test_command_applies_the_reference_values(project, monkeypatch, caplog):
    for name, folder in (("RAW_DIR", "raw"), ("DATA_DIR", "data"), ("OUTPUT_DIR", "outputs")):
        monkeypatch.setattr(pipeline, name, project / folder)
    assert pipeline.main(["decision"]) == 1  # the reference values belong to the real data
    assert "decision stopped: F7" in caplog.text
    assert not ID_PATTERN.search(caplog.text)
    assert not (project / "outputs" / FILE).exists()
    monkeypatch.setattr(pipeline, "FEE_TARGETS", [])
    assert pipeline.main(["decision"]) == 0


def test_reference_values_cover_the_decision():
    values = {(t.table, *t.where.values(), t.column): t.value for t in FEE_TARGETS}
    assert len(values) == len(FEE_TARGETS) == len(FEE_TARGETS_BEFORE) + 24
    assert values["city_results", "official", "everyone pays ₹25", "Bengaluru", "result"] == 75_430
    assert values["network", "everyone free", "city_mix_term"] == -79.27
    per_user = "night contribution per user, before store cost"
    assert values["over_time", per_user, CHANGE, "difference"] == -2.0796


def test_git_keeps_the_grouped_results():
    command = ["git", "check-ignore", "-q", "--no-index", f"outputs/{FILE}"]
    assert subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode == 1
