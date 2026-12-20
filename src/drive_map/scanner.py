"""Fast recursive drive scanner using os.scandir with Windows junction/symlink handling."""

from __future__ import annotations

import logging
import os
import stat
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, List, Optional

from .config import ScannerConfig

_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400


@dataclass
class FileEntry:
    drive: str
    path: str
    rel_path: str
    name: str
    ext: str
    size_bytes: int
    modified_at: str


@dataclass
class DriveScanResult:
    drive: str
    drive_letter: str
    available: bool = True
    files: List[FileEntry] = field(default_factory=list)
    dir_count: int = 0
    total_size: int = 0
    error_count: int = 0
    duration_sec: float = 0.0
    error_message: str = ""


ProgressCallback = Callable[[str, int, int, str], None]


def _is_reparse_or_symlink(entry: os.DirEntry[str]) -> bool:
    try:
        if entry.is_symlink():
            return True
        st = entry.stat(follow_symlinks=False)
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs & _FILE_ATTRIBUTE_REPARSE_POINT:
            return True
        if stat.S_ISLNK(st.st_mode):
            return True
    except OSError:
        return True
    return False


def format_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{value:.2f} TB"


def scan_drive(
    drive_root: str,
    config: ScannerConfig,
    logger: logging.Logger,
    on_progress: Optional[ProgressCallback] = None,
) -> DriveScanResult:
    """Recursively scan a drive root and return DriveScanResult."""
    start = datetime.now()
    drive_norm = drive_root if drive_root.endswith("\\") else drive_root + "\\"
    drive_letter = drive_norm[0].upper()
    result = DriveScanResult(drive=drive_norm, drive_letter=drive_letter)

    if not os.path.exists(drive_norm):
        result.available = False
        result.error_message = f"Drive {drive_norm} is not accessible."
        logger.error(result.error_message)
        return result

    exclude_dirs = config.exclude_dirs_lower
    exclude_files = config.exclude_files_lower
    skip_symlinks = config.skip_symlinks

    stack: List[str] = [drive_norm]
    files = result.files
    prefix_len = len(drive_norm)
    last_report = 0

    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                entries = list(it)
        except OSError as exc:
            result.error_count += 1
            logger.warning("Skipped dir (access error): %s (%s)", current, exc)
            continue

        for entry in entries:
            name_lower = entry.name.lower()
            try:
                if skip_symlinks and _is_reparse_or_symlink(entry):
                    continue

                if entry.is_dir(follow_symlinks=False):
                    if name_lower in exclude_dirs:
                        continue
                    result.dir_count += 1
                    stack.append(entry.path)
                elif entry.is_file(follow_symlinks=False):
                    if name_lower in exclude_files:
                        continue
                    st = entry.stat(follow_symlinks=False)
                    mtime = datetime.fromtimestamp(st.st_mtime).strftime(
                        "%Y-%m-%d %H:%M:%S"
                    )
                    ext = os.path.splitext(entry.name)[1].lower()
                    rel = entry.path[prefix_len:]
                    files.append(
                        FileEntry(
                            drive=drive_letter,
                            path=entry.path,
                            rel_path=rel,
                            name=entry.name,
                            ext=ext,
                            size_bytes=st.st_size,
                            modified_at=mtime,
                        )
                    )
                    result.total_size += st.st_size
            except OSError as exc:
                result.error_count += 1
                logger.warning("Skipped item (access error): %s (%s)", entry.path, exc)
                continue

        if on_progress and (len(files) - last_report >= 500 or not stack):
            last_report = len(files)
            on_progress(drive_letter, len(files), result.dir_count, current)

    result.duration_sec = (datetime.now() - start).total_seconds()
    logger.info(
        "Scanned %s: %d files, %d dirs, %s, %d skipped errors (%.2fs)",
        drive_norm,
        len(result.files),
        result.dir_count,
        format_size(result.total_size),
        result.error_count,
        result.duration_sec,
    )
    return result
