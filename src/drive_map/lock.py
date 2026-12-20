"""Simple PID-based lock file to prevent overlapping scanner runs."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import LOGS_DIR

LOCK_FILE = LOGS_DIR / "scanner.lock"


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


class ScanLockError(RuntimeError):
    """Raised when another scan/sync process already holds the lock."""


@contextmanager
def acquire_lock(lock_path: Path = LOCK_FILE) -> Iterator[None]:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if lock_path.exists():
        try:
            old_pid = int(lock_path.read_text(encoding="utf-8").strip())
        except (ValueError, OSError):
            old_pid = -1
        if _pid_is_alive(old_pid):
            raise ScanLockError(
                f"Another scan/sync session is already running (PID {old_pid})."
            )
        lock_path.unlink(missing_ok=True)

    lock_path.write_text(str(os.getpid()), encoding="utf-8")
    try:
        yield
    finally:
        lock_path.unlink(missing_ok=True)
