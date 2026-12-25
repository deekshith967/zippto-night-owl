"""Results are replaced all together or not at all, also if the run is killed half way."""

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from nightowl import publish as module
from nightowl.config import PROJECT_ROOT
from nightowl.publish import NOTE_FILE, PublishError, backup_of, delete, publish, recover

NAMES = ("data/orders.parquet", "outputs/answers.json", "outputs/new.json")  # the last is new
MOVES = 5  # two files move away, three move in

# Runs in a process of its own, which ends at once after a number of moves: no error, no cleanup.
KILLED = """
import os, sys
from pathlib import Path
from nightowl.publish import NOTE_FILE, publish
from tests.test_publish import places
project, moves = Path(sys.argv[1]), int(sys.argv[2])
real, made = os.replace, []
def replace(source, target):
    if len(made) == moves:
        os._exit(9)
    real(source, target)
    made.append(target)
real_unlink = Path.unlink
def unlink(path, missing_ok=False):
    if path.name == NOTE_FILE:
        os._exit(9)
    real_unlink(path, missing_ok=missing_ok)
os.replace, Path.unlink = replace, unlink
publish(project / "data" / ".staging", places(project))
"""


def places(project):
    return {Path(name).name: project / name for name in NAMES}


@pytest.fixture
def project(tmp_path):
    for name in NAMES[:2]:
        write(tmp_path / name, "old")
    stage(tmp_path)
    return tmp_path


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def stage(project):
    for name in NAMES:
        write(project / "data" / ".staging" / Path(name).name, "new")


def run(project):
    publish(project / "data" / ".staging", places(project))


def found(project) -> dict[str, str]:
    """Every file outside the staging folder."""
    files = (path for path in project.rglob("*") if path.is_file())
    return {
        path.relative_to(project).as_posix(): path.read_text(encoding="utf-8")
        for path in files
        if ".staging" not in path.parts
    }


OLD = dict.fromkeys(NAMES[:2], "old")
NEW = dict.fromkeys(NAMES, "new")


def stop_replace(monkeypatch, stops, error=PermissionError, after=False):
    """os.replace, except that the calls with these numbers fail."""
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(source)
        stop = len(calls) in stops
        if stop and not after:
            raise error("stopped")
        real(source, target)
        if stop:
            raise error("stopped")

    monkeypatch.setattr(os, "replace", replace)


# --- A run that ends -----------------------------------------------------------------------


def test_every_file_is_replaced_and_nothing_is_left_behind(project):
    run(project)
    assert found(project) == NEW


@pytest.mark.parametrize("after", [False, True])
@pytest.mark.parametrize("error", [PermissionError, KeyboardInterrupt])
@pytest.mark.parametrize("stop", range(1, MOVES + 1))
def test_a_run_that_stops_puts_everything_back(project, monkeypatch, stop, error, after):
    stop_replace(monkeypatch, {stop}, error, after)
    with pytest.raises(error):
        run(project)
    assert found(project) == OLD


def test_the_note_is_on_the_drive_before_the_first_file_moves(project, monkeypatch):
    seen = []
    real = os.replace

    def replace(source, target):
        seen.append(json.loads((project / "data" / NOTE_FILE).read_text(encoding="utf-8")))
        real(source, target)

    monkeypatch.setattr(os, "replace", replace)
    run(project)
    assert seen == [{"orders.parquet": True, "answers.json": True, "new.json": False}] * MOVES


# --- A run that is killed ------------------------------------------------------------------


@pytest.mark.parametrize("moves", range(MOVES + 1))
def test_a_killed_run_is_undone_at_the_next_start(project, caplog, moves):
    """A real process that is ended. moves == 5: all files moved, but the note is still there."""
    child = [sys.executable, "-B", "-c", KILLED, str(project), str(moves)]
    ended = subprocess.run(child, cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert ended.returncode == 9, ended.stderr
    assert (project / "data" / NOTE_FILE).exists()
    recover(project / "data", places(project))
    assert found(project) == OLD
    assert "did not finish" in caplog.text
    stage(project)
    run(project)
    assert found(project) == NEW


@pytest.mark.parametrize("second", [1, 2])
@pytest.mark.parametrize("stop", range(2, MOVES + 1))
def test_ctrl_c_twice_is_undone_at_the_next_start(project, monkeypatch, stop, second):
    """The second Ctrl+C stops the undoing itself."""
    with monkeypatch.context() as patch:
        stop_replace(patch, {stop, stop + second}, KeyboardInterrupt)
        with pytest.raises(KeyboardInterrupt):
            run(project)
    recover(project / "data", places(project))
    assert found(project) == OLD


def test_a_run_killed_after_the_last_step_only_leaves_old_backups(project, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(module, "delete", lambda path: pytest.fail("killed here"))
        patch.setattr(module, "_settle_old_backup", lambda target: None)
        with pytest.raises(pytest.fail.Exception):
            run(project)
    assert len(found(project)) == 5
    recover(project / "data", places(project))
    assert found(project) == NEW


def test_a_new_run_does_not_start_on_top_of_a_stopped_one(project):
    write(project / "data" / NOTE_FILE, "{}")
    before = found(project)
    with pytest.raises(PublishError, match="did not finish"):
        run(project)
    assert found(project) == before


def test_nothing_to_recover_changes_nothing(project):
    recover(project / "data", places(project))
    assert found(project) == OLD


def test_a_file_that_is_still_open_can_be_put_back_later(project, monkeypatch, caplog):
    with monkeypatch.context() as patch:
        stop_replace(patch, {4, 5})
        with pytest.raises(PermissionError):
            run(project)
        assert "could not restore orders.parquet" in caplog.text
    with monkeypatch.context() as patch:
        stop_replace(patch, {1})
        with pytest.raises(PublishError, match="could not be put back"):
            recover(project / "data", places(project))
    recover(project / "data", places(project))
    assert found(project) == OLD


# --- The note itself -----------------------------------------------------------------------


@pytest.mark.parametrize("text", ["", '{"orders.parq'])
def test_a_note_cut_off_half_way_means_that_nothing_moved(project, text):
    write(project / "data" / NOTE_FILE, text)
    recover(project / "data", places(project))
    assert found(project) == OLD


@pytest.mark.parametrize("text", ["[]", '{"../secrets.txt": false}', '{"orders.parquet'])
def test_a_note_that_cannot_be_used_stops_and_changes_nothing(project, text):
    """With a backup present, a damaged note could mean anything."""
    write(project / "data" / NOTE_FILE, text)
    write(backup_of(project / NAMES[0]), "older")
    before = found(project)
    with pytest.raises(PublishError, match="cannot be used"):
        recover(project / "data", places(project))
    assert found(project) == before


# --- Read-only files and old backups -------------------------------------------------------


def test_new_files_are_on_the_drive_before_the_first_one_moves(project, monkeypatch):
    """Otherwise a power cut could leave an empty result, and the old one would be gone."""
    steps, real_sync, real_move = [], os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda file: (steps.append("sync"), real_sync(file)))
    monkeypatch.setattr(os, "replace", lambda a, b: (steps.append("move"), real_move(a, b)))
    run(project)
    assert steps == ["sync"] * (len(NAMES) + 1) + ["move"] * MOVES  # one more for the note


def protect(path):
    path.chmod(stat.S_IREAD)


@pytest.mark.parametrize("name", NAMES[:2])
def test_a_read_only_result_stops_before_anything_moves(project, name):
    """Before, it was moved to a read-only .bak, which blocked every later run."""
    protect(project / name)
    with pytest.raises(PublishError, match=f"read-only: {Path(name).name}"):
        run(project)
    assert found(project) == OLD
    (project / name).chmod(stat.S_IREAD | stat.S_IWRITE)
    run(project)
    assert found(project) == NEW


def test_a_read_only_backup_of_an_earlier_version_blocks_nothing(project):
    backup = backup_of(project / NAMES[1])
    write(backup, "older")
    protect(backup)
    run(project)
    assert found(project) == NEW


def test_a_backup_without_its_file_is_the_only_copy_and_goes_back(project):
    os.replace(project / NAMES[1], backup_of(project / NAMES[1]))
    recover(project / "data", places(project))
    assert found(project) == OLD


def test_a_backup_that_is_open_stops_before_anything_moves(project, monkeypatch):
    write(backup_of(project / NAMES[1]), "older")
    before = found(project)
    monkeypatch.setattr(module, "delete", lambda path: not path.exists())
    with pytest.raises(PublishError, match="answers.json.bak is in the way"):
        run(project)
    assert found(project) == before


def test_delete_also_removes_a_read_only_file_and_ignores_a_missing_one(tmp_path):
    write(tmp_path / "old", "text")
    protect(tmp_path / "old")
    assert delete(tmp_path / "old")
    assert delete(tmp_path / "old")
    assert not (tmp_path / "old").exists()
