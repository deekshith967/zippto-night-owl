"""A lock that lets only one pipeline command run at a time.

All commands share one staging folder and replace the same files, so two at once could
delete each other's work. The operating system holds the lock, not the file: it lets go
when the process ends, however it ends. So a crash never leaves the pipeline locked, and
the file that stays behind means nothing by itself.
"""

import errno
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

# Somebody else has the lock: Windows says EACCES, Linux and macOS say EAGAIN.
TAKEN = {errno.EACCES, errno.EAGAIN}


class AlreadyRunningError(Exception):
    """Another pipeline command holds the lock."""


@contextmanager
def one_at_a_time(path: Path) -> Iterator[None]:
    """Hold the lock at `path` for as long as the block runs. Never waits for it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as file:
        try:
            _lock(file)
        except OSError as error:
            if error.errno not in TAKEN:
                raise  # this drive cannot lock files: stop, rather than run unprotected
            raise AlreadyRunningError(
                "another pipeline command is running; wait until it ends, then run this again"
            ) from error
        try:
            yield
        finally:
            _unlock(file)


def _lock(file: BinaryIO) -> None:
    if sys.platform == "win32":
        file.seek(0)  # Windows locks from the current position: here, the first byte
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(file: BinaryIO) -> None:
    if sys.platform == "win32":
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(file, fcntl.LOCK_UN)
