"""The dashboard command and its privacy checks, on made-up data."""

import dataclasses
import itertools
import json
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

from nightowl import dashboard_data, disclosure, pipeline
from nightowl.config import LAUNCH_NIGHTS, PROJECT_ROOT
from nightowl.dashboard import (
    ALL_CITIES,
    CITIES,
    DAY_HOURS,
    EVERYONE,
    HOURS,
    NIGHT,
    NIGHT_HOURS,
    Choice,
    explore,
    read_tables,
)
from nightowl.dashboard_data import CHOICE_KEYS, HOURS_IN, hidden_rates, repeat_rates
from nightowl.economics_checks import ID_PATTERN
from nightowl.model import EXPERIMENT_GROUPS, ModelError
from nightowl.targets import DASHBOARD_TARGETS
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

FILE = "dashboard.json"
USERS = 3_000
FREE = {f"C{user:06d}" for user in range(USERS) if user // 4 % 2}
FIRST_DAY = pd.Timestamp("2026-08-03")


def made_up_orders() -> pd.DataFrame:
    """Every city, hour band, week and group with enough customers. Seeded, so repeatable."""
    rng = np.random.default_rng(11)
    lines = [EXAMPLE_ORDERS_CSV.splitlines()[0]]
    start = {**{b: int(b) for b in NIGHT_HOURS}, "06-11": 9, "12-16": 13, "17-21": 18, "22-23": 22}
    for city, band, week in itertools.product(range(4), (*NIGHT_HOURS, *DAY_HOURS), range(16)):
        night = band in NIGHT_HOURS
        if night and week < 8:
            continue
        for group in (0, 1):
            # One customer in 36 orders in every city.
            near = (u for u in range(USERS) if u % 4 == city or u % 36 == 0)
            pool = [u for u in near if u // 4 % 2 == group]
            for user in rng.choice(pool, 40 if night else 60, replace=False):
                number = len(lines)
                name, day = CITIES[city], FIRST_DAY + pd.Timedelta(days=week * 7 + number % 7)
                fee = (0.0 if group else 25.0) if night else 15.0
                lines.append(
                    f"O{number:07d},C{user:06d},S{name[:3].upper()}00,R{name[:3].upper()}001,"
                    f"{name},{day:%Y-%m-%d} {start[band]:02d}:{number % 60:02d}:"
                    f"{number // 60 % 60:02d},app,DELIVERED,{rng.integers(100, 900)}.00,"
                    f"{(number % 3 > 0) * 10.0},{fee},,15,{15.0 if number % 2 else 16.0},False"
                )
    first = lines[1].split(",")
    refund = [first[0] + "-R", *first[1:5], "2026-11-22 23:00:00", "app", "REFUNDED", "-50.00"]
    lines.append(",".join([*refund, "0.0", "0.0", "", "15", "", "False"]))
    return _read("\n".join(lines) + "\n")


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    """Made-up data after the four commands that come before this one."""
    project = tmp_path_factory.mktemp("dashboard")
    customers = [f"C{user:06d}" for user in range(USERS)]
    stores = ["store_id,city,night_enabled", *(f"S{c[:3].upper()}00,{c},True" for c in CITIES)]
    raw_dir = write_raw(project / "raw", made_up_orders(), _read("\n".join(stores) + "\n"))
    write_answer_files(write_costs(raw_dir), customers, FREE)
    write_customers(raw_dir, {c: (CITIES[n % 4], 60 + n % 200) for n, c in enumerate(customers)})
    clean_folder(raw_dir, project / "data")
    folders = (raw_dir, project / "data", project / "outputs")
    for command in (pipeline.run_economics, pipeline.run_answers, pipeline.run_experiment):
        command(*folders, LAUNCH_NIGHTS, ())
    return project


@pytest.fixture
def project(source, tmp_path):
    return shutil.copytree(source, tmp_path / "dashboard")


def run(project, targets=()):
    folders = (project / "raw", project / "data", project / "outputs")
    return pipeline.run_dashboard(*folders, LAUNCH_NIGHTS, targets)


def every_file(project) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in sorted(project.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def finished(source, tmp_path_factory):
    project = shutil.copytree(source, tmp_path_factory.mktemp("finished") / "dashboard")
    before = every_file(project)
    return project, before, run(project)


@pytest.fixture(scope="module")
def orders(source):
    inputs = pipeline.load_inputs(source / "raw", source / "data", LAUNCH_NIGHTS)
    return dashboard_data.dashboard_orders(inputs.economics.orders, inputs.groups)


@pytest.fixture(scope="module")
def counts(orders):
    return dashboard_data.repeat_counts(orders)


# --- What the command writes ---------------------------------------------------------------


def test_writes_one_file_and_changes_nothing_else(finished):
    project, before, checks = finished
    assert added_files(project, before, every_file(project)) == {f"outputs/{FILE}"}
    assert all(check.passed for check in checks)
    labels = {check.check.split()[0] for check in checks}
    assert labels == {"D1", "D2", "D3", "D4", "D5", "P1", "P2", "P3", "P4"}


def test_running_twice_gives_an_identical_file(project, finished):
    run(project)
    first = (project / "outputs" / FILE).read_bytes()
    assert first == (finished[0] / "outputs" / FILE).read_bytes()


def test_no_ids_customer_numbers_refunds_or_discounts(finished):
    text = (finished[0] / "outputs" / FILE).read_text(encoding="utf-8")
    assert not ID_PATTERN.search(text)
    assert "NaN" not in text and "Infinity" not in text
    columns = {c for t in json.loads(text)["tables"].values() for c in t["columns"]}
    assert not {c for c in columns if "customer" in c or "refund" in c or "discount" in c}


def test_the_app_can_read_the_file(finished, orders):
    tables = read_tables(json.loads((finished[0] / "outputs" / FILE).read_bytes()))
    night = orders[orders["period"] == NIGHT]
    found = explore(tables, Choice())
    assert found.orders == len(night)
    assert found.gmv == pytest.approx(night["gmv"].sum(), abs=0.005)
    cost = 4 * 56 * 2300
    margin = (night["direct_contribution"].sum() - cost) / len(night)
    assert found.margin_per_order == pytest.approx(margin, abs=1e-6)


def test_git_would_keep_the_file():
    command = ["git", "check-ignore", "-q", "--no-index", f"outputs/{FILE}"]
    assert subprocess.run(command, cwd=PROJECT_ROOT, check=False).returncode == 1


# --- Nothing may be written unless everything passes ---------------------------------------


def assert_stops(project, message, error=pipeline.ChecksFailedError, targets=()):
    (project / "outputs" / FILE).write_text("old", encoding="utf-8")
    before = every_file(project)
    with pytest.raises(error, match=message) as stopped:
        run(project, targets)
    assert every_file(project) == before
    assert not ID_PATTERN.search(str(stopped.value))


@pytest.mark.parametrize(
    ("file", "place", "column", "message"),
    [
        ("unit_economics", "night_by_city_hour", "store_cost", "D2 night_hours .*city_hour"),
        ("unit_economics", "night_by_city_week", "gmv", "D2 night_groups .*city_week"),
        ("unit_economics", "night_by_store", "on_time_orders", "D2 stores"),
        ("unit_economics", "night_by_store", "store_cost", "D2 store_costs"),
        ("unit_economics", "all_orders_by_city_band", "orders", "D2 day and night"),
        ("experiment", "groups", "night_orders", "D2 night orders of each group"),
        ("experiment", "weekly", "free_orders", "D2 weekly orders, free"),
    ],
)
def test_a_changed_saved_result_stops(project, file, place, column, message):
    path = project / "outputs" / f"{file}.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report["tables"][place][1][column] += 1
    path.write_text(json.dumps(report), encoding="utf-8")
    sign(project / "outputs")  # so that the checks of the content are reached
    assert_stops(project, message)


# The answer is shown with one decimal, so a change of 0.2 must be noticed too.
@pytest.mark.parametrize("change", [3, 0.2])
def test_a_changed_official_answer_stops(project, change):
    path = project / "outputs" / "answers.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    report["answers"][7]["results"][0]["repeat_rate_pct"] += change
    path.write_text(json.dumps(report), encoding="utf-8")
    sign(project / "outputs")  # so that the checks of the content are reached
    assert_stops(project, "D2 repeat rate .* question 8")


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("day_hours", "direct_contribution"),
        ("night_hours", "store_cost"),
        ("night_groups", "on_time_orders"),
        ("night_blocks", "gmv"),
        ("stores", "orders"),
        ("store_costs", "store_cost"),
        ("repeat_counts", "customers"),
        ("repeat_counts", "repeat_customers"),
    ],
)
def test_a_difference_from_sql_stops(project, monkeypatch, table, column):
    real = pipeline.dashboard_sql_tables

    def changed(*arguments):
        found = real(*arguments)
        wrong = found[table].copy()
        wrong[column] = wrong[column].astype(float)
        wrong.loc[wrong.index[-1], column] += 1
        # The last row in SQL's order may be a choice that is not published, so change them all
        # in the table of counts.
        if table == "repeat_counts":
            wrong[column] += 1
        return {**found, table: wrong}

    monkeypatch.setattr(pipeline, "dashboard_sql_tables", changed)
    assert_stops(project, f"D3 {table}: .*different: {column}")


@pytest.mark.parametrize("function", ["repeat_counts", "repeat_rates"])
def test_a_choice_that_python_forgot_stops(project, monkeypatch, function):
    real = getattr(pipeline, function)

    def without_one_city(*arguments):
        found = real(*arguments)
        return found[(found["city"] != "Hyderabad") | (found["hours"] == NIGHT)]

    monkeypatch.setattr(pipeline, function, without_one_city)
    assert_stops(project, "D3 repeat_rates: .* rows")


def test_a_changed_rate_stops(project, monkeypatch):
    real = pipeline.repeat_rates

    def changed(counts):
        rates = real(counts)
        place = rates[(rates["hours"] == "day") & rates["repeat_rate_pct"].notna()].index[0]
        rates.loc[place, "repeat_rate_pct"] += 0.1
        return rates

    monkeypatch.setattr(pipeline, "repeat_rates", changed)
    assert_stops(project, "D3 repeat_rates: .*different: repeat_rate_pct")


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("build_tables", lambda t: {**t, "stores": t["stores"].assign(customers=5)}, "D3 stores"),
        ("build_tables", lambda t: {**t, "users": t["stores"]}, "D4 columns .*users"),
        ("build_tables", lambda t: {**t, "stores": t["stores"].assign(period="C000001")}, "D"),
    ],
)
def test_a_table_or_column_nobody_approved_stops(project, monkeypatch, name, change, message):
    real = getattr(pipeline, name)
    monkeypatch.setattr(pipeline, name, lambda *arguments: change(real(*arguments)))
    (project / "outputs" / FILE).write_text("old", encoding="utf-8")
    with pytest.raises(pipeline.ChecksFailedError, match=message):
        run(project)
    assert (project / "outputs" / FILE).read_text(encoding="utf-8") == "old"


def test_an_id_in_a_check_stops(project, monkeypatch):
    real = pipeline.check_shape

    def with_id(tables):
        found = real(tables)
        return [dataclasses.replace(found[0], actual="C000001"), *found[1:]]

    monkeypatch.setattr(pipeline, "check_shape", with_id)
    assert_stops(project, f"D5 IDs in {FILE}")


@pytest.mark.parametrize("limit", ["FEWEST_CUSTOMERS", "FEWEST_BEHIND_A_FIGURE"])
def test_groups_that_are_too_small_stop_the_command(project, monkeypatch, limit):
    monkeypatch.setattr(disclosure, limit, 200)
    assert_stops(project, "P1 .*P2")


def test_command_applies_the_reference_values(project, monkeypatch, caplog):
    for name, folder in (("RAW_DIR", "raw"), ("DATA_DIR", "data"), ("OUTPUT_DIR", "outputs")):
        monkeypatch.setattr(pipeline, name, project / folder)
    assert pipeline.main(["dashboard"]) == 1  # the reference values belong to the real data
    assert "dashboard stopped: D6" in caplog.text
    assert not ID_PATTERN.search(caplog.text)
    assert not (project / "outputs" / FILE).exists()
    assert len(DASHBOARD_TARGETS) == 3


# --- Inputs --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("column", "value", "message"),
    [("hour_band", "04-05", "no choice for them"), ("city", "Pune", "does not know")],
)
def test_orders_that_no_filter_could_reach_stop(orders, column, value, message):
    groups = orders[["customer_id", "experiment_group"]].drop_duplicates()
    changed = orders.drop(columns=["experiment_group", "first_week", "last_week"]).copy()
    changed.loc[changed.index[0], column] = value
    with pytest.raises(ModelError, match=message):
        dashboard_data.dashboard_orders(changed, groups)


# --- Repeat rates --------------------------------------------------------------------------


def test_repeat_customers_match_a_plain_count(orders, counts):
    """A second count, one choice at a time: customers of the selection, then their orders."""
    cities = orders.groupby("customer_id")["city"].nunique()
    assert (cities > 1).any()  # someone who orders in two cities is a customer of both
    for row in counts.sample(150, random_state=3).to_dict("records"):
        chosen = orders[orders["week"].between(row["first_week"], row["last_week"])]
        chosen = chosen[chosen["hour_band"].isin(HOURS_IN.get(row["hours"], (row["hours"],)))]
        if row["city"] != ALL_CITIES:
            chosen = chosen[chosen["city"] == row["city"]]
        if row["experiment_group"] != EVERYONE:
            chosen = chosen[chosen["experiment_group"] == row["experiment_group"]]
        by_customer = chosen["customer_id"].value_counts()
        assert row["customers"] == len(by_customer)
        assert row["repeat_customers"] == (by_customer >= 2).sum()


def test_repeat_rate_is_not_an_average_of_weeks(orders, counts):
    """Someone who orders once in each of two weeks repeats in the two weeks, and in neither."""
    where = (counts["hours"] == NIGHT) & (counts["city"] == ALL_CITIES)
    night = counts[where & (counts["experiment_group"] == EVERYONE)]
    rate = night.assign(rate=night["repeat_customers"] / night["customers"]).set_index(
        ["first_week", "last_week"]
    )["rate"]
    weeks = [rate[week, week] for week in range(9, 17)]
    assert rate[9, 16] > 2 * max(weeks)


def small_counts(rows: list[tuple]) -> pd.DataFrame:
    """Rows of one choice of hours and weeks: city, group, customers, repeat customers."""
    return pd.DataFrame(
        [(NIGHT, city, group, 9, 16, *numbers) for city, group, *numbers in rows],
        columns=[*CHOICE_KEYS, "customers", "repeat_customers"],
    )


@pytest.mark.parametrize(
    ("customers", "repeat", "rate"),
    [
        (100, 10, 10.0),
        (99, 50, None),
        (100, 9, None),
        (100, 91, None),
        (200, 25, 13.0),  # 12.5% is rounded up
        (999, 333, 33.0),
        (1_000, 333, 33.3),
        (2_000, 333, 16.7),  # 16.65%
        (8_000, 6_857, 85.7),
    ],
)
def test_rounding_and_smallest_groups(customers, repeat, rate):
    found = repeat_rates(small_counts([(ALL_CITIES, EVERYONE, customers, repeat)]))
    value = found["repeat_rate_pct"].iloc[0]
    assert (None if pd.isna(value) else value) == rate


def test_a_hidden_group_takes_the_other_group_with_it():
    rows = [("Mumbai", EVERYONE, 290, 90), ("Mumbai", "control", 200, 85)]
    counts = small_counts([*rows, ("Mumbai", "free_delivery", 90, 5)])
    # Everyone stays: with both groups hidden, it does not give either of them away.
    others = [(city, EVERYONE, 500, 100) for city in ("Gurugram", "Hyderabad", "Bengaluru")]
    counts = pd.concat([counts, small_counts(others)], ignore_index=True)
    assert hidden_rates(counts).tolist() == [False, True, True, False, False, False]


def test_a_city_hidden_alone_takes_the_smallest_city_with_it():
    counts = small_counts(
        [
            (ALL_CITIES, EVERYONE, 1_550, 400),
            ("Mumbai", EVERYONE, 700, 200),
            ("Bengaluru", EVERYONE, 500, 100),
            ("Gurugram", EVERYONE, 300, 92),
            ("Hyderabad", EVERYONE, 50, 8),
        ]
    )
    assert hidden_rates(counts).tolist() == [False, False, False, True, True]


def test_a_city_hidden_for_another_takes_its_groups_with_it():
    """Gurugram is only hidden to protect Hyderabad. Its two groups would give it back."""
    rows = [(ALL_CITIES, EVERYONE, 1_550, 400), ("Mumbai", EVERYONE, 700, 200)]
    rows += [("Bengaluru", EVERYONE, 500, 100), ("Gurugram", EVERYONE, 300, 92)]
    rows += [("Hyderabad", EVERYONE, 50, 8)]
    rows += [("Gurugram", group, 150, 46) for group in EXPERIMENT_GROUPS]
    # Then each group has one hidden city, which takes the next one with it.
    rows += [("Mumbai", group, 350, 100) for group in EXPERIMENT_GROUPS]
    counts = small_counts(rows)
    hidden = counts[hidden_rates(counts)]
    assert set(zip(hidden["city"], hidden["experiment_group"], strict=True)) == {
        ("Hyderabad", EVERYONE),
        ("Gurugram", EVERYONE),
        *itertools.product(("Gurugram", "Mumbai"), EXPERIMENT_GROUPS),
    }


def test_hiding_carries_on_until_nothing_stands_alone():
    """One small group hides its partner, and each of the two then needs a second city."""
    rows = [(ALL_CITIES, group, 2_000, 500) for group in EXPERIMENT_GROUPS]
    rows += [(c, g, 400 + 10 * n, 100) for n, c in enumerate(CITIES) for g in EXPERIMENT_GROUPS]
    counts = small_counts(rows)
    counts.loc[len(rows) - 1, ["customers", "repeat_customers"]] = (60, 9)
    hidden = counts[hidden_rates(counts)]
    assert set(zip(hidden["city"], hidden["experiment_group"], strict=True)) == {
        (city, group) for city in (CITIES[0], CITIES[3]) for group in EXPERIMENT_GROUPS
    }


# --- The privacy checks must notice what they are for ----------------------------------------


def failed(checks) -> list[str]:
    return [check.check for check in checks if not check.passed]


def test_privacy_checks_pass_on_the_made_up_data(orders, counts):
    checks = disclosure.check_disclosure(orders, counts, repeat_rates(counts))
    assert failed(checks) == []


def test_few_customers_in_one_store_week_are_noticed(orders):
    place = (orders["city"] == "Mumbai") & (orders["week"] == 9) & (orders["period"] == NIGHT)
    place &= orders["experiment_group"] == "control"
    keep = orders[place].index[:19]
    fewer = orders.drop(orders[place].index.difference(keep))
    assert "P1 stores: groups of fewer than 20 customers" in failed(disclosure.check_groups(fewer))


def test_many_orders_of_few_customers_are_still_few(orders):
    place = (orders["city"] == "Mumbai") & (orders["hour_band"] == "12-16") & (orders["week"] == 3)
    place &= orders["experiment_group"] == "control"
    changed = orders.copy()
    changed.loc[place, "customer_id"] = "someone"
    assert "P1 day_hours: groups of fewer than 20 customers" in failed(
        disclosure.check_groups(changed)
    )


@pytest.mark.parametrize(
    ("column", "value"), [("discount", 0.0), ("on_time", True), ("on_time", False)]
)
def test_a_figure_from_few_customers_is_noticed(orders, column, value):
    """20 customers are not enough if only a few of them have a discount or a late order."""
    place = (orders["city"] == "Mumbai") & (orders["hour_band"] == "02")
    place &= (orders["first_week"] == 9) & (orders["experiment_group"] == "control")
    changed = orders.copy()
    changed.loc[changed[place].index[4:], column] = value
    if column == "on_time":
        changed.loc[changed[place].index[:4], column] = not value
    found = failed(disclosure.check_groups(changed))
    assert "P1 night_blocks: groups with a figure from fewer than 5" in found
    assert "P1 night_blocks: groups of fewer than 20 customers" not in found


def published_rows() -> np.ndarray:
    """The three published night tables of one city and block, as sums over its 32 cells."""
    cells = list(itertools.product(range(4), range(4), range(2)))
    pairs = [(0, 1), (1, 2), (0, 2)]
    return np.array(
        [
            [float(tuple(cell[axis] for axis in pair) == wanted) for cell in cells]
            for pair in pairs
            for wanted in sorted({tuple(cell[axis] for axis in pair) for cell in cells})
        ]
    )


def can_be_worked_out(sums: np.ndarray) -> np.ndarray:
    """Which rows are a combination of the published sums. Plain linear algebra."""
    rows = published_rows()
    projection = rows.T @ np.linalg.pinv(rows.T)
    return np.abs(sums @ projection - sums).max(axis=1) < 1e-9


def test_every_listed_sum_can_really_be_worked_out():
    listed = disclosure.derivable_groups().astype(float)
    assert can_be_worked_out(listed).all()
    assert len(np.unique(listed, axis=0)) == len(listed)


def test_no_small_sum_is_missing_from_the_list():
    """Every sum of up to 4 cells or within two hours, and random others, by linear algebra."""
    listed = {tuple(row) for row in disclosure.derivable_groups().astype(int).tolist()}
    small = np.zeros((41_448, 32))
    chosen = [c for size in (1, 2, 3, 4) for c in itertools.combinations(range(32), size)]
    assert len(chosen) == len(small)
    for row, cells in enumerate(chosen):
        small[row, list(cells)] = 1
    rng = np.random.default_rng(5)
    larger = (rng.random((40_000, 32)) < rng.random((40_000, 1))).astype(float)
    two_hours = np.zeros((2**16, 32))
    two_hours[:, :16] = (np.arange(2**16)[:, None] >> np.arange(16)) & 1
    for sums in (small, two_hours, larger):
        for row in sums[can_be_worked_out(sums)].astype(int):
            pairs = row.reshape(16, 2)
            one_sided = np.where(pairs.sum(axis=1, keepdims=True) == 2, 0, pairs)
            # Without the cells that are in for both groups, it is on the list, or it is only
            # whole rows of the published table of hours and weeks.
            assert not one_sided.any() or tuple(one_sided.ravel()) in listed


def test_one_cell_of_four_filters_cannot_be_worked_out():
    assert not can_be_worked_out(np.eye(32)).any()


def only_worked_out(orders, first: int) -> pd.Series:
    """Three weeks of one hour and group, plus one week of the other hours and group."""
    hour, week, free = (orders[c] for c in ("hour_band", "week", "experiment_group"))
    in_sum = ((hour == "00") & week.between(first + 1, first + 3) & (free == "free_delivery")) | (
        (hour != "00") & (week == first) & (free == "control")
    )
    return (orders["period"] == NIGHT) & (orders["city"] == "Mumbai") & in_sum


@pytest.mark.parametrize("first", [9, 13])
def test_small_group_that_can_only_be_worked_out_is_noticed(orders, first):
    place = only_worked_out(orders, first)
    changed = orders.copy()
    changed.loc[place, "customer_id"] = "someone"
    found = failed(disclosure.check_derived_groups(changed))
    assert found == [
        "P2 night groups that can be worked out, below 20",
        "P2 the same, with a figure from fewer than 5",
    ]


@pytest.mark.parametrize("first", [9, 13])
@pytest.mark.parametrize(
    ("column", "value"), [("discount", 0.0), ("on_time", True), ("on_time", False)]
)
def test_a_figure_that_can_only_be_worked_out_is_noticed(orders, first, column, value):
    """Enough customers, but only four of them have a discount, or were late, or on time."""
    place = only_worked_out(orders, first)
    changed = orders.copy()
    changed.loc[changed[place].index[4:], column] = value
    if column == "on_time":
        changed.loc[changed[place].index[:4], column] = not value
    assert failed(disclosure.check_derived_groups(changed)) == [
        "P2 the same, with a figure from fewer than 5"
    ]


@pytest.mark.parametrize(
    ("customers", "repeat", "few"),
    [(99, 50, True), (100, 9, True), (100, 91, True), (100, 10, False), (100, 90, False)],
)
def test_a_shown_rate_needs_enough_customers_on_each_side(customers, repeat, few):
    counted = small_counts([(ALL_CITIES, EVERYONE, customers, repeat)])
    rates = counted[CHOICE_KEYS].assign(repeat_rate_pct=50.0)
    found = failed(disclosure.check_rates(counted, rates))
    assert ("P3 rates that rest on too few customers" in found) == few


@pytest.mark.parametrize(("what", "fewest"), [("customers", 20), ("repeat_customers", 5)])
@pytest.mark.parametrize("more", [1, 4])
def test_a_step_of_one_customer_is_noticed(orders, counts, monkeypatch, what, fewest, more):
    same = counts.assign(customers=5_000, repeat_customers=2_000)
    rates = repeat_rates(same)
    monkeypatch.setattr(
        disclosure,
        "possible_counts",
        lambda row: {
            f"{end}_{name}": row[name]
            for name in ("customers", "repeat_customers")
            for end in ("fewest", "most")
        },
    )
    assert failed(disclosure.check_steps(orders, same, rates)) == []
    wide = (same["hours"] == NIGHT) & (same["city"] == "Mumbai") & (same["first_week"] == 9)
    wide &= (same["last_week"] == 16) & (same["experiment_group"] == EVERYONE)
    assert wide.sum() == 1
    larger = same.assign(**{what: same[what] + more * wide})
    assert failed(disclosure.check_steps(orders, larger, rates)) == [
        f"P4 steps that add provably fewer than {fewest} {what.replace('_', ' ')}"
    ]


def test_unhidden_rate_is_noticed(counts):
    rates = repeat_rates(counts)
    shown = rates.assign(repeat_rate_pct=rates["repeat_rate_pct"].fillna(50.0))
    assert rates["repeat_rate_pct"].isna().any()
    assert failed(disclosure.check_rates(counts, shown)) == [
        "P3 rates that rest on too few customers"
    ]


@pytest.mark.parametrize(("column", "name"), [("experiment_group", "groups"), ("city", "cities")])
def test_rate_hidden_without_a_partner_is_noticed(counts, column, name):
    enough = counts.assign(customers=5_000, repeat_customers=2_000)
    rates = repeat_rates(enough)
    one = (rates["hours"] == "all hours") & (rates["first_week"] == 1) & (rates["last_week"] == 16)
    one &= (rates["city"] == "Mumbai") & (rates["experiment_group"] == "control")
    rates.loc[one, "repeat_rate_pct"] = None
    found = failed(disclosure.check_rates(enough, rates))
    assert any(name in check for check in found) and len(found) == 3


def test_a_total_hidden_beside_its_parts_is_noticed(counts):
    """Both groups shown, and only everyone hidden: the two groups give everyone back."""
    enough = counts.assign(customers=5_000, repeat_customers=2_000)
    rates = repeat_rates(enough)
    one = (rates["hours"] == "all hours") & (rates["first_week"] == 1) & (rates["last_week"] == 16)
    one &= (rates["city"] == "Mumbai") & (rates["experiment_group"] == EVERYONE)
    rates.loc[one, "repeat_rate_pct"] = None
    found = failed(disclosure.check_rates(enough, rates))
    assert "P3 experiment groups: one hidden rate beside its sum" in found


def test_a_rate_hidden_without_a_reason_is_noticed(counts):
    enough = counts.assign(customers=5_000, repeat_customers=2_000)
    rates = repeat_rates(enough).assign(repeat_rate_pct=float("nan"))
    assert failed(disclosure.check_rates(enough, rates)) == ["P3 rates hidden without a reason"]


def test_limits_on_customers_include_the_true_numbers(orders, counts):
    rates = repeat_rates(counts).dropna()
    table = counts.merge(rates, on=CHOICE_KEYS)
    table = table.merge(disclosure._order_counts(orders), on=CHOICE_KEYS)
    for row in table.sample(400, random_state=1).to_dict("records"):
        limits = disclosure.possible_counts(row)
        for what in ("customers", "repeat_customers"):
            assert limits[f"fewest_{what}"] <= row[what] <= limits[f"most_{what}"]


def test_wider_choices_are_all_choices_that_contain_another():
    """Compared with sets of single cells: hour band, city, group and week."""
    cells = {}
    for place in itertools.product(
        range(len(HOURS)), range(5), range(3), range(len(disclosure.RANGES))
    ):
        hours, city, group, weeks = place
        cells[place] = (
            frozenset(HOURS_IN.get(HOURS[hours], (HOURS[hours],))),
            frozenset(CITIES if city == 0 else CITIES[city - 1 : city]),
            frozenset(EXPERIMENT_GROUPS if group == 0 else EXPERIMENT_GROUPS[group - 1 : group]),
            frozenset(range(disclosure.RANGES[weeks][0], disclosure.RANGES[weeks][1] + 1)),
        )
    listed = {
        (wide[:3], narrow[:3]): set(zip(wide[3].tolist(), narrow[3].tolist(), strict=True))
        for wide, narrow in disclosure._wider_choices()
    }
    rng = np.random.default_rng(2)
    places = list(cells)
    for first, second in rng.integers(len(places), size=(30_000, 2)):
        wide, narrow = places[first], places[second]
        contained = all(b <= a for a, b in zip(cells[wide], cells[narrow], strict=True))
        assert contained == ((wide[3], narrow[3]) in listed.get((wide[:3], narrow[:3]), ()))


@pytest.mark.parametrize(("what", "fewest"), [("customers", 20), ("repeat_customers", 5)])
def test_a_small_step_that_can_be_worked_out_is_noticed(orders, counts, monkeypatch, what, fewest):
    """If the numbers behind the rates were known exactly, small steps would show."""
    rates = repeat_rates(counts)
    assert failed(disclosure.check_steps(orders, counts, rates)) == []

    def exact(row):
        return {
            f"{end}_{name}": row[name] if name == what else {"fewest": 0, "most": 1e9}[end]
            for name in ("customers", "repeat_customers")
            for end in ("fewest", "most")
        }

    monkeypatch.setattr(disclosure, "possible_counts", exact)
    name = what.replace("_", " ")
    assert failed(disclosure.check_steps(orders, counts, rates)) == [
        f"P4 steps that add provably fewer than {fewest} {name}"
    ]


def test_every_choice_has_an_answer_or_a_reason(finished):
    tables = read_tables(json.loads((finished[0] / "outputs" / FILE).read_bytes()))
    for hours, city, group in itertools.product(
        HOURS, (ALL_CITIES, "Mumbai"), (EVERYONE, "control")
    ):
        for first, last in ((1, 16), (9, 16), (9, 12), (10, 11), (1, 1)):
            found = explore(tables, Choice(city, hours, first, last, group))
            assert (found.status == "shown") == (found.orders is not None)
