"""Only one pipeline command at a time, shown with real processes on the made-up trial data."""

import errno
import importlib.util
import runpy
import subprocess
import sys
import time
import types

import pytest

from nightowl import lock, pipeline
from nightowl.config import PROJECT_ROOT
from nightowl.lock import AlreadyRunningError, one_at_a_time
from tests.conftest import TWO_WEEKS

COMMANDS = ("clean", "economics", "answers", "experiment")
EVERY_COMMAND = (*COMMANDS, "decision", "dashboard")
LOCK = ".pipeline.lock"
BUSY = "another pipeline command is running"
SECONDS = 120  # far longer than any step takes; only a hang reaches it

# One command in a process of its own. It can stop at a chosen point, say so, and wait.
CHILD = """
import hashlib, os, sys, time
from pathlib import Path
import pandas as pd
from nightowl import pipeline

project, command, stop_at, name = Path(sys.argv[1]), *sys.argv[2:]
raw = project / "raw"
pipeline.RAW_DIR, pipeline.DATA_DIR = raw, project / "data"
pipeline.OUTPUT_DIR = project / "outputs"
pipeline.LAUNCH_NIGHTS = pd.date_range("2026-09-28", periods=14)
files = sorted(raw.iterdir())  # in the order of clean_folder, on every computer
pipeline.RAW_HASHES = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
pipeline.REAL_DATA_EXPECTED = None
for targets in ("TABLE_TARGETS", "RANGE_TARGETS", "ANSWER_TARGETS", "EXPERIMENT_TARGETS"):
    setattr(pipeline, targets, [])

def wait():
    (project / f"{name}.ready").touch()
    deadline = time.monotonic() + 300  # in case the test run itself is killed
    while not (project / f"{name}.go").exists():
        assert time.monotonic() < deadline, "never told to go on"
        time.sleep(0.02)

publish, replace = pipeline.publish, os.replace
def slow_publish(*arguments):
    wait()
    publish(*arguments)
def slow_replace(source, target):
    replace(source, target)
    if str(target).endswith(".bak") and not (project / f"{name}.ready").exists():
        wait()  # the old file has moved away and the new one is not there yet
if stop_at == "start":
    wait()
if stop_at == "before publishing":
    pipeline.publish = slow_publish
if stop_at == "half way through publishing":
    os.replace = slow_replace
sys.exit(pipeline.main([command]))
"""


@pytest.fixture
def start():
    """Starts commands in processes of their own, and ends those a failed test leaves running."""
    started = []

    def start_one(project, command, stop_at="never", name="first", first_lines=""):
        code = first_lines + CHILD
        arguments = [sys.executable, "-B", "-c", code, str(project), command, stop_at, name]
        process = subprocess.Popen(
            arguments, cwd=PROJECT_ROOT, stderr=subprocess.PIPE, text=True, encoding="utf-8"
        )
        started.append(process)
        return process

    yield start_one
    for process in started:
        with process:  # closes its pipe and waits for its end
            process.kill()  # does nothing to a process that has finished


def until_ready(project, process, name="first"):
    deadline = time.monotonic() + SECONDS
    while not (project / f"{name}.ready").exists():
        assert process.poll() is None, process.stderr.read()
        assert time.monotonic() < deadline
        time.sleep(0.02)


def go(project, name="first"):
    (project / f"{name}.go").touch()


def finish(process) -> tuple[int, str]:
    _, messages = process.communicate(timeout=SECONDS)
    return process.returncode, messages


def results(project) -> dict[str, bytes]:
    """Every file under data/ and outputs/, except the lock itself."""
    return {
        path.relative_to(project).as_posix(): path.read_bytes()
        for folder in ("data", "outputs")
        for path in sorted((project / folder).rglob("*"))
        if path.is_file() and path.name != LOCK
    }


@pytest.fixture
def complete(trial):
    """The trial after all four commands."""
    folders = (trial / "raw", trial / "data", trial / "outputs")
    pipeline.run_experiment(*folders, TWO_WEEKS, targets=())
    return trial


@pytest.mark.parametrize("stop_at", ["before publishing", "half way through publishing"])
def test_a_second_process_is_refused_and_the_first_one_finishes(complete, start, stop_at):
    before = results(complete)
    first = start(complete, "experiment", stop_at)
    until_ready(complete, first)
    second_code, second_messages = finish(start(complete, "experiment"))
    go(complete)
    first_code, first_messages = finish(first)

    assert sorted(results(complete)) == sorted(before)  # no file is lost
    assert results(complete) == before  # and the same input gives the same bytes
    assert first_code == 0, first_messages
    assert second_code == 1
    assert BUSY in second_messages


def test_commands_started_together_leave_the_files_of_a_single_run(complete, start):
    """The likely real case. It depends on timing, so the tests above are the proof."""
    before = results(complete)
    processes = [start(complete, command, "start", command) for command in COMMANDS]
    for command, process in zip(COMMANDS, processes, strict=True):
        until_ready(complete, process, command)
    for command in COMMANDS:
        go(complete, command)
    finished = [finish(process) for process in processes]

    assert results(complete) == before
    assert any(code == 0 for code, _ in finished)
    for code, messages in finished:
        assert code == 0 or (code == 1 and BUSY in messages), messages


# Makes only the raw folder list its files by name, or the other way round. Linux promises no order.
LISTED = """
import sys
from pathlib import Path
list_folder, raw_folder = Path.iterdir, Path(sys.argv[1]) / "raw"
def only_raw_in_order(folder):
    files = list_folder(folder)
    return iter(sorted(files, reverse={backwards})) if folder == raw_folder else files
Path.iterdir = only_raw_in_order
"""


@pytest.mark.parametrize("backwards", [False, True])
def test_the_order_of_the_raw_files_changes_no_byte(complete, start, backwards):
    """Else the test above fails by chance, whenever `clean` is the command that gets the lock."""
    before = results(complete)
    first_lines = LISTED.format(backwards=backwards)
    code, messages = finish(start(complete, "clean", first_lines=first_lines))
    assert code == 0, messages
    assert results(complete) == before


def test_a_killed_process_leaves_no_lock_behind(complete, start):
    before = results(complete)
    first = start(complete, "experiment", "before publishing")
    until_ready(complete, first)
    assert (complete / "data" / ".staging").exists()
    first.kill()
    finish(first)

    code, messages = finish(start(complete, "experiment"))
    assert code == 0, messages
    assert results(complete) == before  # the staging folder of the killed run is gone too


@pytest.fixture
def commands(complete, monkeypatch):
    """The command line, pointed at the trial. Its reference values are left out."""
    for name, folder in (("RAW_DIR", "raw"), ("DATA_DIR", "data"), ("OUTPUT_DIR", "outputs")):
        monkeypatch.setattr(pipeline, name, complete / folder)
    monkeypatch.setattr(pipeline, "LAUNCH_NIGHTS", TWO_WEEKS)
    monkeypatch.setattr(pipeline, "EXPERIMENT_TARGETS", [])
    return complete


@pytest.mark.parametrize("command", EVERY_COMMAND)
def test_every_command_respects_the_lock(commands, caplog, command):
    before = results(commands)
    with one_at_a_time(commands / "data" / LOCK):
        assert pipeline.main([command]) == 1
    assert BUSY in caplog.text
    assert results(commands) == before


@pytest.mark.parametrize("command", EVERY_COMMAND)
def test_the_lock_is_held_for_the_whole_command(tmp_path, monkeypatch, command):
    def while_running() -> int:
        with pytest.raises(AlreadyRunningError), one_at_a_time(tmp_path / LOCK):
            pytest.fail("the command runs without the lock")
        return 0

    monkeypatch.setattr(pipeline, "DATA_DIR", tmp_path)
    monkeypatch.setattr(pipeline, f"_{command}_command", while_running)
    assert pipeline.main([command]) == 0


def test_the_lock_is_released_after_success_and_after_failure(commands, monkeypatch):
    assert pipeline.main(["experiment"]) == 0
    monkeypatch.setattr(pipeline, "LAUNCH_NIGHTS", TWO_WEEKS[:3])
    assert pipeline.main(["experiment"]) == 1  # M2 covers other nights
    with one_at_a_time(commands / "data" / LOCK):
        pass


def test_the_lock_is_released_after_an_unexpected_error(tmp_path):
    with pytest.raises(KeyError), one_at_a_time(tmp_path / LOCK):
        raise KeyError

    with one_at_a_time(tmp_path / LOCK):
        pass


def test_the_lock_file_stays_and_another_process_can_lock_it(tmp_path):
    """On Linux a deleted file could be locked twice: once by its old holder, once anew."""
    path = tmp_path / LOCK
    code = "import sys; from pathlib import Path; from nightowl.lock import one_at_a_time\n"
    code += "with one_at_a_time(Path(sys.argv[1])): print('locked')"

    def another_process() -> subprocess.CompletedProcess:
        arguments = [sys.executable, "-B", "-c", code, str(path)]
        return subprocess.run(
            arguments, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=SECONDS
        )

    with one_at_a_time(path):
        refused = another_process()
    assert path.exists()
    assert (refused.returncode, refused.stdout) == (1, "")
    assert BUSY in refused.stderr

    allowed = another_process()
    assert (allowed.returncode, allowed.stdout.strip()) == (0, "locked"), allowed.stderr
    assert path.exists()


def test_a_second_holder_is_refused_at_once(tmp_path):
    first, second = one_at_a_time(tmp_path / LOCK), one_at_a_time(tmp_path / LOCK)
    began = time.monotonic()
    with first, pytest.raises(AlreadyRunningError, match=BUSY), second:
        pytest.fail("two holders at once")
    assert time.monotonic() - began < 5  # Windows can also wait for a lock: 10 seconds


def test_a_drive_that_cannot_lock_is_not_mistaken_for_a_busy_pipeline(tmp_path, monkeypatch):
    def cannot(file):
        raise OSError(errno.ENOLCK, "no locks here")

    monkeypatch.setattr(lock, "_lock", cannot)
    with pytest.raises(OSError, match="no locks here"), one_at_a_time(tmp_path / LOCK):
        pytest.fail("ran without a lock")


def test_the_module_can_be_run_as_a_program(monkeypatch):
    """The last line of the module passes the command on, and the result back to the shell."""
    monkeypatch.setattr(sys, "argv", ["pipeline", "everything"])  # refused before any work
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(pipeline.__file__, run_name="__main__")
    assert stopped.value.code == 2


def test_a_wrong_command_line_does_not_need_the_lock(commands, caplog):
    with one_at_a_time(commands / "data" / LOCK):
        assert pipeline.main(["everything"]) == 2
    usage = "usage: python -m nightowl.pipeline " + "|".join(EVERY_COMMAND)
    assert caplog.messages == [usage]  # so no command is missing in the tests above


def test_the_first_run_creates_the_data_folder(tmp_path):
    with one_at_a_time(tmp_path / "data" / LOCK):
        assert (tmp_path / "data" / LOCK).exists()


# --- Each operating system ---------------------------------------------------------------------
# The lock is another system call on Linux and macOS than on Windows. These tests run both on any
# computer with a stand-in for that call, and show that it is asked for the right thing.


@pytest.fixture
def linux(monkeypatch):
    """A second copy of the module, loaded as if on Linux, and the calls that it makes."""
    calls = []
    fcntl = types.ModuleType("fcntl")
    fcntl.LOCK_EX, fcntl.LOCK_NB, fcntl.LOCK_UN = 2, 4, 8
    fcntl.flock = lambda file, operation: calls.append(operation)
    monkeypatch.setitem(sys.modules, "fcntl", fcntl)
    monkeypatch.setattr(sys, "platform", "linux")
    spec = importlib.util.spec_from_file_location("lock_on_linux", lock.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, fcntl, calls


def test_linux_locks_without_waiting_and_unlocks_after_an_error(linux, tmp_path):
    module, _, calls = linux
    with pytest.raises(KeyError), module.one_at_a_time(tmp_path / LOCK):
        assert calls == [2 | 4]  # alone, and without waiting
        raise KeyError
    assert calls == [2 | 4, 8]


def test_windows_locks_without_waiting_and_unlocks_after_an_error(tmp_path, monkeypatch):
    """Windows may take a while to release the lock of a file that was only closed."""
    calls = []
    msvcrt = types.ModuleType("msvcrt")
    msvcrt.LK_NBLCK, msvcrt.LK_UNLCK = 2, 0
    msvcrt.locking = lambda number, mode, size: calls.append((mode, size))
    monkeypatch.setitem(sys.modules, "msvcrt", msvcrt)
    monkeypatch.setattr(sys, "platform", "win32")
    spec = importlib.util.spec_from_file_location("lock_on_windows", lock.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with pytest.raises(KeyError), module.one_at_a_time(tmp_path / LOCK):
        assert calls == [(2, 1)]
        raise KeyError
    assert calls == [(2, 1), (0, 1)]


def test_linux_says_when_another_command_is_running(linux, tmp_path):
    module, fcntl, _ = linux

    def taken(file, operation):
        raise BlockingIOError(errno.EAGAIN, "taken")

    fcntl.flock = taken
    with (
        pytest.raises(module.AlreadyRunningError, match=BUSY),
        module.one_at_a_time(tmp_path / LOCK),
    ):
        pytest.fail("two holders at once")
