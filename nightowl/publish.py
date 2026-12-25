"""Replaces result files all together or not at all, also if the run is stopped half way.

Before the first file moves, a note in data/ lists the files that are about to change. It is
deleted when the last one is in place. So if the note is still there at the next start, that
run never finished, and its old files are put back. Old versions wait beside the new ones as
*.bak and are deleted at the end.
"""

import json
import logging
import os
import stat
from pathlib import Path

NOTE_FILE = ".publishing.json"

log = logging.getLogger("nightowl")


class PublishError(Exception):
    """The files could not be replaced safely. The message names files and says what to do."""


def publish(staging: Path, targets: dict[str, Path]) -> None:
    """Move every file of the staging folder to its target, or leave all targets as they were."""
    note = staging.parent / NOTE_FILE
    if note.exists():
        raise PublishError("an earlier run did not finish; start again with the same command")
    _stop_if_read_only(targets)
    for target in targets.values():
        target.parent.mkdir(parents=True, exist_ok=True)
        _settle_old_backup(target)
    was_there = {name: target.exists() for name, target in targets.items()}
    for name in targets:
        _write_through(staging / name)
    _write_note(note, was_there)
    try:
        for name, target in targets.items():
            if was_there[name]:
                os.replace(target, backup_of(target))
            os.replace(staging / name, target)
        note.unlink()
    except BaseException:  # includes Ctrl+C
        # Without the note every new file is in place, and there is nothing to undo.
        if note.exists():
            _put_back(note, was_there, targets)
        raise
    for target in targets.values():
        delete(backup_of(target))


def recover(data_dir: Path, places: dict[str, Path]) -> None:
    """Finish what a run that was killed left behind. `places` holds every file it can replace."""
    note = data_dir / NOTE_FILE
    if note.exists():
        was_there = _read_note(note, places)
        log.warning("an earlier run did not finish: its old files are put back")
        if not _put_back(note, was_there, places):
            raise PublishError(
                "the files of an earlier run could not be put back; close the programs that have "
                "them open, then run this again"
            )
    for target in places.values():
        _settle_old_backup(target)


def backup_of(target: Path) -> Path:
    return target.with_name(target.name + ".bak")


def delete(path: Path) -> bool:
    """Delete a file of ours, also a read-only one. If it cannot be deleted, only warn."""
    try:
        if path.exists():
            path.chmod(stat.S_IWRITE | stat.S_IREAD)  # Windows deletes no read-only file
        path.unlink(missing_ok=True)
    except OSError:
        log.warning("could not delete %s", path.name)
        return False
    return True


def _stop_if_read_only(targets: dict[str, Path]) -> None:
    """Somebody protected the file on purpose, so ask instead of replacing it."""
    names = [
        target.name
        for target in targets.values()
        if target.exists() and not target.stat().st_mode & stat.S_IWRITE
    ]
    if names:
        raise PublishError(
            f"nothing was replaced, because these files are read-only: {', '.join(names)}. "
            "Allow changes to them, or move them away, then run this again"
        )


def _settle_old_backup(target: Path) -> None:
    """A backup without its file is the only copy left, so it goes back. Any other is old."""
    backup = backup_of(target)
    if backup.exists() and not target.exists():
        os.replace(backup, target)
    elif not delete(backup):
        raise PublishError(f"{backup.name} is in the way; close the program that has it open")


def _write_through(path: Path) -> None:
    """Make sure that the new file is on the drive, so a power cut cannot leave an empty one."""
    with path.open("r+b") as file:
        os.fsync(file.fileno())


def _write_note(note: Path, was_there: dict[str, bool]) -> None:
    with note.open("w", encoding="utf-8") as file:
        json.dump(was_there, file)
        file.flush()
        os.fsync(file.fileno())  # on the drive before the first file moves


def _read_note(note: Path, places: dict[str, Path]) -> dict[str, bool]:
    """The files a stopped run was replacing. A note cut off half way means that none moved."""
    try:
        was_there = json.loads(note.read_text(encoding="utf-8"))
        if isinstance(was_there, dict) and set(was_there) <= set(places):
            return was_there
    except ValueError:
        if not any(backup_of(target).exists() for target in places.values()):
            return {}
    raise PublishError(
        f"{note.name} in the data folder cannot be used. Look at the *.bak files in data and "
        "outputs, keep the right version of each file, then delete the note"
    )


def _put_back(note: Path, was_there: dict[str, bool], targets: dict[str, Path]) -> bool:
    """Undo a replacement that stopped. It can be stopped and started again at any point.

    The note goes last, so it stays as long as one file still has to be put back.
    """
    complete = True
    for name, existed in was_there.items():
        target, backup = targets[name], backup_of(targets[name])
        try:
            if backup.exists():
                os.replace(backup, target)
            elif not existed:
                target.unlink(missing_ok=True)
        except OSError:
            complete = False
            log.error("could not restore %s: the old version is in %s", target.name, backup.name)
    if complete:
        note.unlink(missing_ok=True)
    return complete
