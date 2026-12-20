"""Daily rotating logger, error log aggregator, and last-run status helper."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

from .config import LOGS_DIR

STATUS_FILE = LOGS_DIR / "last_status.json"
ERRORS_LOG_FILE = LOGS_DIR / "errors.log"
_DAILY_LOG_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\.log$")


def cleanup_old_logs(retention_days: int = 30, logs_dir: Path = LOGS_DIR) -> int:
    """Remove daily YYYY-MM-DD.log files older than retention_days."""
    if not logs_dir.exists():
        return 0
    cutoff = datetime.now() - timedelta(days=max(1, retention_days))
    removed = 0
    for item in logs_dir.iterdir():
        if not item.is_file() or not _DAILY_LOG_RE.match(item.name):
            continue
        try:
            file_date = datetime.strptime(item.stem, "%Y-%m-%d")
            if file_date < cutoff.replace(hour=0, minute=0, second=0, microsecond=0):
                item.unlink(missing_ok=True)
                removed += 1
        except (ValueError, OSError):
            continue
    return removed


def setup_logger(retention_days: int = 30, mode: str = "interactive") -> logging.Logger:
    """Configure daily file logger and errors.log handler."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    cleanup_old_logs(retention_days, LOGS_DIR)

    logger = logging.getLogger("drive_map")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False

    today = datetime.now().strftime("%Y-%m-%d")
    daily_file = LOGS_DIR / f"{today}.log"

    fmt = logging.Formatter(
        fmt=f"%(asctime)s | %(levelname)-7s | [{mode}] | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    daily_handler = logging.FileHandler(daily_file, encoding="utf-8")
    daily_handler.setLevel(logging.INFO)
    daily_handler.setFormatter(fmt)
    logger.addHandler(daily_handler)

    err_handler = logging.FileHandler(ERRORS_LOG_FILE, encoding="utf-8")
    err_handler.setLevel(logging.WARNING)
    err_handler.setFormatter(fmt)
    logger.addHandler(err_handler)

    return logger


def save_last_status(data: Dict[str, Any]) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_last_status() -> Dict[str, Any]:
    if not STATUS_FILE.exists():
        return {}
    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def tail_file(path: Path, lines: int = 20) -> List[str]:
    if not path.exists():
        return []
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
        return content[-lines:]
    except OSError:
        return []
