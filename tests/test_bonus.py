"""Bonuses 1 and 2: the calculations on made-up data, and the saved results against the approved."""

import json
import re
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest
import streamlit as st

from nightowl import bonus, forecast, habit, manifest
from nightowl import dashboard_bonus as words
from nightowl.config import DATA_DIR, OUTPUT_DIR, PROJECT_ROOT, RAW_DIR
from nightowl.inference import holm
from tests.test_app_pages import start

WEEK = np.array([10.0, 10, 10, 10, 10, 20, 20])

# --- Forecast ------------------------------------------------------------------------------------


def test_the_method_is_the_last_14_nights_times_the_weekday():
    history = np.concatenate([WEEK, 2 * WEEK, 4 * WEEK])
    found = forecast.level_and_weekday(history, 14)
    level = (2 * WEEK + 4 * WEEK).mean() / 2
    assert found == pytest.approx(np.tile(level * WEEK / WEEK.mean(), 2))


def test_the_baseline_repeats_the_last_week():
    history = np.concatenate([WEEK, 2 * WEEK])
    assert forecast.same_as_last_week(history, 10).tolist() == np.resize(2 * WEEK, 10).tolist()


def test_a_broken_week_is_refused():
    with pytest.raises(ValueError, match="whole weeks"):
        forecast.same_as_last_week(np.ones(8), 7)


def test_the_backtest_never_sees_the_nights_that_it_forecasts():
    """Whatever happens after the start of a forecast must not change it."""
    calm = np.tile(WEEK, 8)
    wild = calm.copy()
    wild[7 * 5 :] *= 9
    tests = [forecast.backtest([series]) for series in (calm, wild)]
    early = [table[table["origin"] <= 5].drop(columns="actual") for table in tests]
    pd.testing.assert_frame_equal(*early)
    assert not tests[0].equals(tests[1])


def test_the_backtest_covers_each_start_and_distance_once():
    tests = forecast.backtest([np.tile(WEEK, 8), np.tile(WEEK, 8)])
    nights = tests.groupby(["origin", "horizon"]).size()
    assert (nights == 7).all()
    assert nights.groupby("origin").size().to_dict() == {3: 4, 4: 4, 5: 3, 6: 2, 7: 1}
    assert (tests["actual"] == 2 * np.tile(WEEK, 14)).all()
    scored = forecast.scores(tests)
    assert scored["test_weeks"].tolist() == [5, 4, 3, 2, 14]
    assert scored.filter(like="error").to_numpy() == pytest.approx(0)


def test_the_errors_are_shares_of_the_orders():
    tests = pd.DataFrame(
        {"origin": 3, "horizon": 1, "actual": [100.0, 100], "method": [110.0, 90], "baseline": 120}
    )
    overall = forecast.scores(tests).iloc[-1]
    assert overall["method_night_error_pct"] == pytest.approx(10)
    assert overall["method_week_error_pct"] == pytest.approx(0)
    assert overall["baseline_week_bias_pct"] == pytest.approx(20)


@pytest.mark.parametrize(
    ("night", "week", "expected"),
    [(4, 2, "method"), (4, 3, "baseline"), (5, 2, "baseline"), (6, 4, "baseline")],
)
def test_the_method_must_win_by_night_and_by_week(night, week, expected):
    scored = pd.DataFrame(
        {
            "horizon": pd.array([None], dtype="Int64"),
            "method_night_error_pct": [night],
            "method_week_error_pct": [week],
            "baseline_night_error_pct": [5],
            "baseline_week_error_pct": [3],
        }
    )
    assert forecast.chosen(scored) == expected


def test_ranges_widen_with_distance_and_never_go_below_zero():
    found = forecast.with_ranges(np.full(28, 100.0), 0.05, 0.05, 5)
    width = (found["high_95"] - found["low_95"]).groupby(found["horizon"]).first()
    assert width.is_monotonic_increasing and width.is_unique
    assert (found["high_95"] > found["high_80"]).all() and (found["low_95"] < found["low_80"]).all()
    assert (forecast.with_ranges(np.full(7, 100.0), 3, 0, 5)["low_95"] == 0).all()
    # 2.5706 is Student's t for 95% and five degrees of freedom.
    assert found["high_95"].iloc[0] == pytest.approx(100 * (1 + 2.5706 * 0.05 * 2**0.5), abs=1e-3)


def test_the_spread_is_found_again():
    tests = pd.DataFrame(
        {
            "origin": np.repeat([3, 4], 14),
            "horizon": np.tile(np.repeat([1, 2], 7), 2),
            "method": 100.0,
        }
    )
    tests["actual"] = 100 * (1 + 0.1 * np.sqrt(tests["horizon"]))
    assert forecast.spread(tests, "method") == pytest.approx((0.1, 0, 2))


# --- Habit ----------------------------------------------------------------------------------------


def made_up_users(effect: float) -> pd.DataFrame:
    rng = np.random.default_rng(1)
    n = 4_000
    before = rng.poisson(3, n)
    free = rng.integers(0, 2, n)
    late = rng.poisson(1.5 + effect * free)
    return pd.DataFrame(
        {
            "free": free,
            "city": rng.choice(["Bengaluru", "Mumbai"], n),
            "tenure_days": rng.integers(60, 400, n),
            "pre_orders": before,
            "any_pre_order": (before > 0).astype(int),
            "day_orders_early": 1,
            "day_orders_late": late,
            "day_orders": 1 + late,
            "day_contribution": 90.0 * (1 + late),
            "any_night_order": rng.integers(0, 2, n),
            "night_early": rng.integers(0, 2, n),
        }
    ).assign(change=lambda table: table["day_orders"] - table["pre_orders"])


def test_the_randomised_comparison_finds_an_effect_that_is_there_and_none_that_is_not():
    for effect in (0.0, 0.5):
        row = habit.randomised(made_up_users(effect)).set_index("outcome").loc["day_orders"]
        for prefix in ("", "adjusted_"):
            assert row[f"{prefix}low"] <= effect <= row[f"{prefix}high"]
            assert (row[f"{prefix}low"] > 0) == (effect > 0)
        assert row["difference"] == pytest.approx(row["free"] - row["control"])


def test_day_and_night_orders_are_split_into_the_two_halves():
    users = pd.DataFrame(
        {
            "customer_id": ["a", "b"],
            "experiment_group": ["free_delivery", "control"],
            "day_orders": [2, 0],
            "pre_orders": [1, 1],
        }
    )
    orders = pd.DataFrame(
        {
            "customer_id": ["a", "a", "a", "b", "b"],
            "period": ["day", "day", "day", "night", "night"],
            "week": [8, 12, 13, 12, 13],
        }
    )
    found = habit.add_day_weeks(users, orders)
    assert found["day_orders_early"].tolist() == [1, 0]
    assert found["day_orders_late"].tolist() == [1, 0]
    assert found["night_early"].tolist() == [0, 1]
    assert found["change"].tolist() == [1, -1] and found["free"].tolist() == [1, 0]


# --- The saved results ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def saved():
    return bonus.load(bonus.BONUS_DIR)


@pytest.fixture(scope="module")
def approved():
    report = json.loads((OUTPUT_DIR / "dashboard.json").read_bytes())
    return {name: pd.DataFrame(**table) for name, table in report["tables"].items()}


def test_the_forecast_starts_from_the_approved_night_orders(saved, approved):
    history = saved["forecast"]["history"]
    assert history["night"].iloc[[0, -1]].tolist() == ["2026-09-28", "2026-11-22"]
    weekly = history["orders"].to_numpy().reshape(8, 7).sum(axis=1).tolist()
    nights = approved["night_hours"]
    assert weekly == nights.groupby("week")["orders"].sum().loc[9:16].tolist()
    control = approved["night_groups"].query("experiment_group == 'control' and week >= 13")
    pays = saved["forecast"]["totals"].set_index("scenario").loc["everyone_pays"]
    assert pays["last_four_weeks"] == pytest.approx(control["orders"].sum() * 42_000 / 20_902)


def test_the_day_orders_per_user_are_the_approved_ones(saved, approved):
    day = approved["day_hours"]
    users = {"free": ("free_delivery", 21_098), "control": ("control", 20_902)}
    rows = saved["habit"]["randomised"].set_index("outcome")
    weeks = {"day_orders": (9, 16), "day_orders_early": (9, 12), "day_orders_late": (13, 16)}
    for column, (group, count) in users.items():
        mine = day[day["experiment_group"] == group]
        for outcome, span in weeks.items():
            orders = mine.loc[mine["week"].between(*span), "orders"].sum()
            assert rows.loc[outcome, column] == pytest.approx(orders / count, abs=1e-5)
        money = mine.loc[mine["week"] >= 9, "direct_contribution"].sum()
        assert rows.loc["day_contribution", column] == pytest.approx(money / count, abs=1e-3)


def test_the_forecast_adds_up_and_is_the_last_week_repeated(saved):
    tables = saved["forecast"]
    nights = tables["nights"].groupby("scenario")["orders"].sum()
    totals = tables["totals"].set_index("scenario")
    assert nights.to_dict() == pytest.approx(totals["orders"].to_dict(), abs=0.01)
    assert totals["used"].to_dict() == {"both_fees": "baseline", "everyone_pays": "method"}
    last_week = tables["history"]["orders"].iloc[-7:].tolist()
    now = tables["nights"].query("scenario == 'both_fees'")
    assert now["orders"].tolist() == last_week * 4
    assert now["night"].iloc[[0, -1]].tolist() == ["2026-11-23", "2026-12-20"]


def test_the_sentences_fit_the_results(saved):
    rows = saved["habit"]["randomised"].set_index("outcome")
    assert not (rows["low"] > 0).any() and (rows["low"] < 0).all()
    clear = rows.index[rows["adjusted_low"] > 0].tolist()
    assert clear == ["day_orders_late", "day_contribution"]  # “two of the four rows”
    assert min(holm(rows["adjusted_p_value"].tolist())) > 0.05  # “neither stays clear”
    for name in ("descriptive", "followed"):
        row = saved["habit"][name].iloc[0]
        assert row["low"] < 0 < row["high"]
    assert words.forecast_short(saved["forecast"]).startswith("About 14,200 night orders")


def test_the_file_does_not_give_away_the_number_of_night_customers(saved):
    """Exact averages of both parts and of the whole would. Two decimals do not."""
    row = saved["habit"]["descriptive"].iloc[0]
    for name in ("night_before", "night_after", "other_before", "other_after"):
        assert row[name] == round(row[name], 2)


def test_the_bonuses_leave_the_fingerprint_of_the_approved_calculation_alone():
    """Else every new run of the pipeline would give a manifest that nobody approved."""
    entries = json.loads((OUTPUT_DIR / manifest.MANIFEST_FILE).read_bytes())["files"].values()
    now = manifest.origin({"a": "b"}, {"c": "d"})["code"]
    assert {entry["made_from"]["code"] for entry in entries} == {now}
    names = ("ask", "bonus", "dashboard_bonus", "forecast", "habit")
    for path in manifest.CODE_DIR.glob("*.py"):
        if path.name not in manifest.NO_CALCULATION:
            code = path.read_text("utf-8")
            imported = re.findall(r"^\s*(?:from|import) (.+)", code, re.MULTILINE)
            assert not set(re.findall(r"\w+", " ".join(imported))) & set(names)


def test_a_changed_file_is_refused_and_the_other_pages_stay(tmp_path, monkeypatch):
    for name in bonus.SAVED:
        (tmp_path / name).write_bytes((bonus.BONUS_DIR / name).read_bytes())
    monkeypatch.setattr(bonus, "BONUS_DIR", tmp_path)
    st.cache_resource.clear()
    path = tmp_path / "habit.json"
    path.write_text(path.read_text("utf-8").replace("3.45", "4.45"), "utf-8", newline="\n")
    for page in ("habit", "forecast"):
        app = start(f"app_pages/{page}.py")
        assert not app.exception and len(app.error) == 1 and not app.table
    assert not start().error and not start("app_pages/ask.py").error
    st.cache_resource.clear()


def test_nothing_is_written_if_an_id_is_in_a_result(tmp_path):
    table = pd.DataFrame({"who": ["C999999"]})
    with pytest.raises(ValueError, match="holds an ID"):
        bonus.write({"habit": {"x": table}}, tmp_path / "bonus", "0")
    assert not (tmp_path / "bonus").exists()


@pytest.mark.real_data
@pytest.mark.skipif(
    not ((RAW_DIR / "orders.csv").exists() and (DATA_DIR / "processed").exists()),
    reason="the supplied files are missing",
)
def test_a_new_calculation_gives_the_saved_files(tmp_path):
    source = json.loads((OUTPUT_DIR / "dashboard.json").read_bytes())["input_sha256"]
    assert bonus.write(bonus.calculate(), tmp_path / "bonus", source) == bonus.SAVED


def test_the_command_says_whether_the_files_are_the_reviewed_ones(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bonus, "BONUS_DIR", tmp_path / "bonus")
    monkeypatch.setattr(bonus, "calculate", lambda: {"habit": {"x": pd.DataFrame({"n": [1]})}})
    assert bonus.main() == 0
    assert "NEW" in capsys.readouterr().out


def test_nights_outside_the_period_are_not_dropped_silently():
    orders = pd.DataFrame(
        {
            "customer_id": ["a", "a"],
            "period": ["night", "night"],
            "order_time_ist": pd.to_datetime(["2026-10-01 01:00", "2026-10-03 01:00"]),
        }
    )
    groups = pd.DataFrame({"customer_id": ["a"], "experiment_group": ["control"]})
    days = pd.date_range("2026-10-01", periods=3)
    assert forecast.nightly(orders, groups, days)["control"].tolist() == [1, 0, 1]
    with pytest.raises(ValueError, match="outside"):
        forecast.nightly(orders, groups, days[:2])


def test_every_page_runs_with_the_packages_of_the_host_alone():
    """The host has only requirements.lock. Its Python stops here at every other package."""
    code = """
import re, sys
from pathlib import Path

def names(file):
    found = re.findall(r"^([\\w.-]+)==", Path(file).read_text(encoding="utf-8"), re.M)
    return {name.lower().replace("-", "_") for name in found}

absent = names("requirements-dev.lock") - names("requirements.lock")
assert {"scipy", "duckdb"} <= absent
sys.modules.update(dict.fromkeys(absent))  # None: an import of it fails
from streamlit.testing.v1 import AppTest
main = Path("streamlit_app.py").resolve()
pages = re.findall(r'"(app_pages/\\w+\\.py)"', main.read_text("utf-8"))
shown = 0
for page in pages:
    app = AppTest.from_file(str(main), default_timeout=60).run()
    app = app if page.endswith("overview.py") else app.switch_page(page).run()
    assert not app.exception and not app.error, page
    shown += len(app.title) == 1
print("pages shown:", shown)
"""
    done = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", "-c", code],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    assert "pages shown: 12" in done.stdout, done.stderr[-600:]
