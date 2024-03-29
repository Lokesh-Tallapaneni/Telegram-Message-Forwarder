"""Stops two copies of the app from sharing one Telegram session."""

import sys
from pathlib import Path


class AlreadyRunning(Exception):
    pass


def acquire(path: Path):
    """Lock the file until the returned handle is closed or the app exits."""
    handle = open(path, "a+b")  # noqa: SIM115 - stays open as long as the lock is held
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        raise AlreadyRunning from None
    return handle
