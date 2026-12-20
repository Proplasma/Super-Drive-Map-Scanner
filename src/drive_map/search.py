"""Ultra-fast local search across exported UTF-8 BOM CSV indexes."""

from __future__ import annotations

import csv
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from .config import ScannerConfig


@dataclass
class SearchHit:
    drive: str
    path: str
    name: str
    ext: str
    size_bytes: int
    modified_at: str


def parse_query(raw_query: str) -> Tuple[List[str], Optional[str]]:
    """Split query into lowercase keywords and optional extension filter (ext:.pdf)."""
    tokens = raw_query.strip().split()
    keywords: List[str] = []
    ext_filter: Optional[str] = None
    for tok in tokens:
        low = tok.lower()
        if low.startswith("ext:"):
            val = low[4:].strip()
            if val:
                ext_filter = val if val.startswith(".") else "." + val
        elif len(low) >= 2 and low.startswith(".") and "/" not in low and "\\" not in low:
            ext_filter = low
        else:
            keywords.append(low)
    return keywords, ext_filter


def search_indexes(
    raw_query: str,
    config: ScannerConfig,
    limit: Optional[int] = None,
) -> Tuple[List[SearchHit], int, float]:
    """Search all CSV indexes and return (top_hits, total_matches, elapsed_sec)."""
    start = time.perf_counter()
    index_dir: Path = config.output_repo_path / "index"
    if not index_dir.exists():
        return [], 0, 0.0

    keywords, ext_filter = parse_query(raw_query)
    if not keywords and not ext_filter:
        return [], 0, 0.0

    max_results = limit if limit is not None else config.max_search_results
    hits: List[SearchHit] = []
    total = 0

    for csv_path in sorted(index_dir.glob("*_index.csv")):
        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as fp:
                reader = csv.DictReader(fp)
                for row in reader:
                    ext_val = (row.get("ext") or "").lower()
                    if ext_filter and ext_val != ext_filter:
                        continue
                    path_val = row.get("path") or ""
                    path_low = path_val.lower()
                    if keywords and not all(kw in path_low for kw in keywords):
                        continue
                    total += 1
                    if len(hits) < max_results:
                        try:
                            size_b = int(row.get("size_bytes") or 0)
                        except ValueError:
                            size_b = 0
                        hits.append(
                            SearchHit(
                                drive=row.get("drive") or "",
                                path=path_val,
                                name=row.get("name") or "",
                                ext=ext_val,
                                size_bytes=size_b,
                                modified_at=row.get("modified_at") or "",
                            )
                        )
        except OSError:
            continue

    elapsed = time.perf_counter() - start
    return hits, total, elapsed
