"""Git synchronization helper for the dedicated private data repository (output_repo/)."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List

from .config import ScannerConfig
from .scanner import DriveScanResult


@dataclass
class SyncResult:
    status: str  # "pushed" | "no_changes" | "no_remote" | "error"
    message: str


def _run_git(args: List[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
    )


def ensure_output_repo(cfg: ScannerConfig, logger: logging.Logger) -> Path:
    repo = cfg.output_repo_path
    repo.mkdir(parents=True, exist_ok=True)
    if not (repo / ".git").exists():
        res = _run_git(["init", "-b", "main"], repo)
        if res.returncode != 0:
            res = _run_git(["init"], repo)
        logger.info("Initialized git data repo at %s", repo)

    if cfg.remote_repo_url.strip():
        cur = _run_git(["remote", "get-url", "origin"], repo)
        if cur.returncode != 0:
            _run_git(["remote", "add", "origin", cfg.remote_repo_url.strip()], repo)
            logger.info("Added origin remote: %s", cfg.remote_repo_url.strip())
        elif cur.stdout.strip() != cfg.remote_repo_url.strip():
            _run_git(["remote", "set-url", "origin", cfg.remote_repo_url.strip()], repo)
            logger.info("Updated origin remote: %s", cfg.remote_repo_url.strip())
    return repo


def sync_output_repo(
    cfg: ScannerConfig,
    results: List[DriveScanResult],
    logger: logging.Logger,
) -> SyncResult:
    """Commit only when changes exist and push to the dedicated private remote."""
    try:
        repo = ensure_output_repo(cfg, logger)

        # Stage all generated map files
        add_res = _run_git(["add", "-A"], repo)
        if add_res.returncode != 0:
            msg = f"git add failed: {add_res.stderr.strip()}"
            logger.error(msg)
            return SyncResult(status="error", message=msg)

        status_res = _run_git(["status", "--porcelain"], repo)
        if not status_res.stdout.strip():
            msg = "No map changes detected — skipped empty commit."
            logger.info(msg)
            return SyncResult(status="no_changes", message=msg)

        parts = [
            f"{r.drive_letter}: {len(r.files):,} files"
            for r in results
            if r.available
        ]
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        commit_msg = f"chore(map): sync {stamp} ({', '.join(parts)})"

        commit_res = _run_git(["commit", "-m", commit_msg], repo)
        if commit_res.returncode != 0:
            msg = f"git commit failed: {commit_res.stderr.strip() or commit_res.stdout.strip()}"
            logger.error(msg)
            return SyncResult(status="error", message=msg)

        remote_check = _run_git(["remote", "get-url", "origin"], repo)
        if remote_check.returncode != 0 or not remote_check.stdout.strip():
            msg = (
                "Committed locally, but no GitHub remote_repo_url is configured in config.json."
            )
            logger.warning(msg)
            return SyncResult(status="no_remote", message=msg)

        branch_res = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], repo)
        branch = branch_res.stdout.strip() or "main"

        push_res = _run_git(["push", "-u", "origin", branch], repo)
        if push_res.returncode != 0:
            msg = f"Committed locally, but git push failed: {push_res.stderr.strip() or push_res.stdout.strip()}"
            logger.error(msg)
            return SyncResult(status="error", message=msg)

        msg = f"Synced and pushed to origin/{branch}: {commit_msg}"
        logger.info(msg)
        return SyncResult(status="pushed", message=msg)
    except subprocess.TimeoutExpired:
        msg = "git operation timed out (check network/auth)."
        logger.error(msg)
        return SyncResult(status="error", message=msg)
    except OSError as exc:
        msg = f"git error: {exc}"
        logger.error(msg)
        return SyncResult(status="error", message=msg)
