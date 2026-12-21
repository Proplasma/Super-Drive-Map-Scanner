"""Read-only Git history & change classifier for output_repo/ CSV snapshots."""

from __future__ import annotations

import csv
import io
import subprocess
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Tuple

from .config import ScannerConfig


@dataclass
class SnapshotInfo:
    commit: str
    short_hash: str
    date: str
    message: str


@dataclass
class ChangeEvent:
    kind: str  # "added" | "deleted" | "modified" | "moved"
    path: str
    name: str
    size_bytes: int
    modified_at: str
    old_path: str = ""
    old_size_bytes: int = 0
    snapshot_date: str = ""
    snapshot_hash: str = ""


@dataclass
class SnapshotDiff:
    snapshot: SnapshotInfo
    prev_snapshot: Optional[SnapshotInfo]
    counts: Dict[str, int] = field(
        default_factory=lambda: {"added": 0, "deleted": 0, "modified": 0, "moved": 0}
    )
    events: List[ChangeEvent] = field(default_factory=list)
    truncated: bool = False
    is_baseline: bool = False


def _git_cmd(repo: Path, args: List[str], timeout: int = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def list_snapshots(repo: Path, limit: int = 30) -> List[SnapshotInfo]:
    """List recent commits from output_repo (newest first)."""
    if not (repo / ".git").exists():
        return []
    res = _git_cmd(repo, ["log", f"-n{limit}", "--format=%H|%ad|%s", "--date=format:%Y-%m-%d %H:%M"])
    if res.returncode != 0 or not res.stdout.strip():
        return []
    items: List[SnapshotInfo] = []
    for line in res.stdout.splitlines():
        parts = line.split("|", 2)
        if len(parts) < 3:
            continue
        commit, date_s, msg = parts
        items.append(
            SnapshotInfo(
                commit=commit.strip(),
                short_hash=commit.strip()[:7],
                date=date_s.strip(),
                message=msg.strip(),
            )
        )
    return items


def _read_commit_index(repo: Path, commit: str) -> Dict[str, Tuple[str, int, str]]:
    """Return map: full_path -> (name, size_bytes, modified_at) for all index/*_index.csv in commit."""
    ls_res = _git_cmd(repo, ["ls-tree", "--name-only", commit, "index/"])
    if ls_res.returncode != 0:
        return {}
    records: Dict[str, Tuple[str, int, str]] = {}
    for rel_path in ls_res.stdout.splitlines():
        rel_path = rel_path.strip()
        if not rel_path.endswith("_index.csv"):
            continue
        show_res = subprocess.run(
            ["git", "-C", str(repo), "show", f"{commit}:{rel_path}"],
            capture_output=True,
            timeout=60,
        )
        if show_res.returncode != 0:
            continue
        text = show_res.stdout.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            path_val = row.get("path") or ""
            if not path_val:
                continue
            name_val = row.get("name") or path_val.rsplit("\\", 1)[-1]
            try:
                size_b = int(row.get("size_bytes") or 0)
            except ValueError:
                size_b = 0
            mtime = (row.get("modified_at") or "")[:16]
            records[path_val] = (name_val, size_b, mtime)
    return records


def diff_commit_maps(
    old_map: Dict[str, Tuple[str, int, str]],
    new_map: Dict[str, Tuple[str, int, str]],
    snapshot: SnapshotInfo,
    prev_snapshot: Optional[SnapshotInfo],
    max_events: int = 300,
) -> SnapshotDiff:
    """Compare two index maps and classify added, deleted, modified, moved."""
    old_paths = set(old_map.keys())
    new_paths = set(new_map.keys())

    raw_deleted = old_paths - new_paths
    raw_added = new_paths - old_paths
    common = old_paths & new_paths

    all_events: List[ChangeEvent] = []
    counts = {"added": 0, "deleted": 0, "modified": 0, "moved": 0}

    # Index deleted non-empty files by (name_lower, size_bytes) to detect moves
    del_by_sig: Dict[Tuple[str, int], Deque[str]] = defaultdict(deque)
    for p in sorted(raw_deleted):
        name, size_b, _ = old_map[p]
        if size_b > 0:
            del_by_sig[(name.lower(), size_b)].append(p)

    matched_deleted: set[str] = set()
    matched_added: set[str] = set()

    for new_p in sorted(raw_added):
        name, size_b, mtime = new_map[new_p]
        if size_b > 0:
            sig = (name.lower(), size_b)
            if del_by_sig.get(sig):
                old_p = del_by_sig[sig].popleft()
                matched_deleted.add(old_p)
                matched_added.add(new_p)
                counts["moved"] += 1
                all_events.append(
                    ChangeEvent(
                        kind="moved",
                        path=new_p,
                        old_path=old_p,
                        name=name,
                        size_bytes=size_b,
                        old_size_bytes=size_b,
                        modified_at=mtime,
                        snapshot_date=snapshot.date,
                        snapshot_hash=snapshot.short_hash,
                    )
                )

    for p in sorted(raw_added - matched_added):
        name, size_b, mtime = new_map[p]
        counts["added"] += 1
        all_events.append(
            ChangeEvent(
                kind="added",
                path=p,
                name=name,
                size_bytes=size_b,
                modified_at=mtime,
                snapshot_date=snapshot.date,
                snapshot_hash=snapshot.short_hash,
            )
        )

    for p in sorted(raw_deleted - matched_deleted):
        name, size_b, mtime = old_map[p]
        counts["deleted"] += 1
        all_events.append(
            ChangeEvent(
                kind="deleted",
                path=p,
                name=name,
                size_bytes=size_b,
                old_size_bytes=size_b,
                modified_at=mtime,
                snapshot_date=snapshot.date,
                snapshot_hash=snapshot.short_hash,
            )
        )

    for p in sorted(common):
        old_name, old_size, old_mtime = old_map[p]
        new_name, new_size, new_mtime = new_map[p]
        if old_size != new_size or old_mtime != new_mtime:
            counts["modified"] += 1
            all_events.append(
                ChangeEvent(
                    kind="modified",
                    path=p,
                    name=new_name,
                    size_bytes=new_size,
                    old_size_bytes=old_size,
                    modified_at=new_mtime,
                    snapshot_date=snapshot.date,
                    snapshot_hash=snapshot.short_hash,
                )
            )

    truncated = len(all_events) > max_events if max_events > 0 else False
    events = all_events[:max_events] if (max_events > 0 and truncated) else all_events

    return SnapshotDiff(
        snapshot=snapshot,
        prev_snapshot=prev_snapshot,
        counts=counts,
        events=events,
        truncated=truncated,
        is_baseline=False,
    )


def build_history_payload(
    cfg: ScannerConfig,
    max_commits: int = 20,
    max_events_per_commit: int = 300,
) -> List[Dict[str, Any]]:
    """Build JSON-serializable timeline diffs for the HTML Explorer."""
    repo = cfg.output_repo_path
    snaps = list_snapshots(repo, limit=max_commits)
    if not snaps:
        return []

    cache: Dict[str, Dict[str, Tuple[str, int, str]]] = {}

    def get_map(commit: str) -> Dict[str, Tuple[str, int, str]]:
        if commit not in cache:
            cache[commit] = _read_commit_index(repo, commit)
        return cache[commit]

    payload: List[Dict[str, Any]] = []
    for idx, snap in enumerate(snaps):
        if idx + 1 >= len(snaps):
            # Oldest commit in range -> baseline snapshot
            payload.append(
                {
                    "hash": snap.short_hash,
                    "date": snap.date,
                    "message": snap.message,
                    "is_baseline": True,
                    "counts": {"added": 0, "deleted": 0, "modified": 0, "moved": 0},
                    "truncated": False,
                    "events": [],
                }
            )
            continue

        prev = snaps[idx + 1]
        diff = diff_commit_maps(
            get_map(prev.commit),
            get_map(snap.commit),
            snap,
            prev,
            max_events=max_events_per_commit,
        )
        payload.append(
            {
                "hash": snap.short_hash,
                "date": snap.date,
                "message": snap.message,
                "prev_hash": prev.short_hash,
                "prev_date": prev.date,
                "is_baseline": False,
                "counts": diff.counts,
                "truncated": diff.truncated,
                "events": [
                    [
                        e.kind,
                        e.path,
                        e.old_path,
                        e.size_bytes,
                        e.old_size_bytes,
                        e.modified_at,
                    ]
                    for e in diff.events
                ],
            }
        )
    return payload


def search_history(
    cfg: ScannerConfig,
    query: str = "",
    max_commits: int = 15,
    max_results: int = 100,
) -> Tuple[List[SnapshotInfo], List[ChangeEvent]]:
    """Search recent commit diffs for a keyword (empty query returns latest changes)."""
    repo = cfg.output_repo_path
    snaps = list_snapshots(repo, limit=max_commits)
    if len(snaps) < 2:
        return snaps, []

    kw = query.strip().lower()
    matched: List[ChangeEvent] = []
    cache: Dict[str, Dict[str, Tuple[str, int, str]]] = {}

    def get_map(commit: str) -> Dict[str, Tuple[str, int, str]]:
        if commit not in cache:
            cache[commit] = _read_commit_index(repo, commit)
        return cache[commit]

    for idx in range(len(snaps) - 1):
        snap = snaps[idx]
        prev = snaps[idx + 1]
        diff = diff_commit_maps(
            get_map(prev.commit),
            get_map(snap.commit),
            snap,
            prev,
            max_events=0,
        )
        for ev in diff.events:
            if kw:
                hay = f"{ev.path} {ev.old_path} {ev.kind}".lower()
                if kw not in hay:
                    continue
            matched.append(ev)
            if len(matched) >= max_results:
                return snaps, matched
    return snaps, matched
