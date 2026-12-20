"""Exports scan results to UTF-8 BOM CSV indexes and smartly-split Markdown trees."""

from __future__ import annotations

import csv
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import quote

from .config import ScannerConfig
from .scanner import DriveScanResult, FileEntry, format_size


@dataclass
class ExportSummary:
    index_files: List[Path]
    map_files_count: int
    readme_path: Path


def _safe_slug(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().rstrip(".")
    return cleaned or "_unnamed"


def _url_path(rel_posix: str) -> str:
    return "/".join(quote(part) for part in rel_posix.split("/"))


def _render_tree_lines(entries: List[FileEntry], strip_parts: int) -> List[str]:
    """Render entries as an indented Markdown tree list (clean and searchable on GitHub)."""
    tree: dict = {}
    for entry in entries:
        parts = entry.rel_path.split("\\")[strip_parts:]
        node = tree
        for folder in parts[:-1]:
            node = node.setdefault(folder, {})
        node.setdefault("__files__", []).append(entry)

    lines: List[str] = []

    def walk(node: dict, depth: int) -> None:
        indent = "  " * depth
        folders = sorted(k for k in node.keys() if k != "__files__")
        for folder in folders:
            lines.append(f"{indent}- **{folder}/**")
            walk(node[folder], depth + 1)
        for f in sorted(node.get("__files__", []), key=lambda x: x.name.lower()):
            lines.append(
                f"{indent}- `{f.name}` ({format_size(f.size_bytes)} · {f.modified_at[:10]})"
            )

    walk(tree, 0)
    return lines


def _write_chunked_markdown(
    target_dir: Path,
    base_name: str,
    title: str,
    entries: List[FileEntry],
    strip_parts: int,
    max_bytes: int,
) -> List[Tuple[str, int, int]]:
    """Write entries as one or more Markdown files under target_dir.

    Returns list of (filename, file_count, total_bytes).
    """
    total_size = sum(e.size_bytes for e in entries)
    header = (
        f"# {title}\n\n"
        f"- **Tổng file:** {len(entries):,}\n"
        f"- **Tổng dung lượng:** {format_size(total_size)}\n\n"
    )
    body_lines = _render_tree_lines(entries, strip_parts=strip_parts)
    full_content = header + "\n".join(body_lines) + "\n"

    if len(full_content.encode("utf-8")) <= max_bytes:
        filename = f"{base_name}.md"
        (target_dir / filename).write_text(full_content, encoding="utf-8")
        return [(filename, len(entries), total_size)]

    # Fallback chunking when even a single 2nd-level folder exceeds max_bytes
    chunks: List[List[str]] = []
    cur: List[str] = []
    cur_bytes = len(header.encode("utf-8")) + 256
    for line in body_lines:
        lb = len(line.encode("utf-8")) + 1
        if cur and cur_bytes + lb > max_bytes:
            chunks.append(cur)
            cur = []
            cur_bytes = len(header.encode("utf-8")) + 256
        cur.append(line)
        cur_bytes += lb
    if cur:
        chunks.append(cur)

    written: List[Tuple[str, int, int]] = []
    for idx, chunk_lines in enumerate(chunks, start=1):
        filename = f"{base_name}_part{idx}.md"
        part_header = (
            f"# {title} (Part {idx}/{len(chunks)})\n\n"
            f"- **Tổng file nhánh:** {len(entries):,}\n"
            f"- **Tổng dung lượng nhánh:** {format_size(total_size)}\n\n"
        )
        (target_dir / filename).write_text(
            part_header + "\n".join(chunk_lines) + "\n", encoding="utf-8"
        )
        written.append((filename, len(entries), total_size))
    return written


def export_all(results: List[DriveScanResult], config: ScannerConfig) -> ExportSummary:
    """Export CSV indexes, split Markdown maps, and README summary to output_repo."""
    out_root = config.output_repo_path
    index_dir = out_root / "index"
    maps_dir = out_root / "maps"
    max_bytes = max(64, config.md_max_kb) * 1024

    out_root.mkdir(parents=True, exist_ok=True)
    index_dir.mkdir(parents=True, exist_ok=True)
    maps_dir.mkdir(parents=True, exist_ok=True)

    # Clear maps/ only for available drives so missing drives keep their previous map safely
    index_files: List[Path] = []
    map_files_count = 0
    drive_sections: List[str] = []
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    grand_files = 0
    grand_dirs = 0
    grand_size = 0
    grand_errors = 0

    for res in results:
        if not res.available:
            drive_sections.append(
                f"## Ổ `{res.drive}` (Không truy cập được)\n\n"
                f"> {res.error_message} — giữ nguyên bản đồ cũ nếu có.\n"
            )
            continue

        grand_files += len(res.files)
        grand_dirs += res.dir_count
        grand_size += res.total_size
        grand_errors += res.error_count

        # 1. Write UTF-8 with BOM CSV index
        csv_path = index_dir / f"{res.drive_letter}_index.csv"
        with csv_path.open("w", encoding="utf-8-sig", newline="") as fp:
            writer = csv.writer(fp)
            writer.writerow(
                ["drive", "path", "name", "ext", "size_bytes", "modified_at"]
            )
            for f in sorted(res.files, key=lambda x: x.path.lower()):
                writer.writerow(
                    [f.drive, f.path, f.name, f.ext, f.size_bytes, f.modified_at]
                )
        index_files.append(csv_path)

        # 2. Rebuild maps/<drive_letter>/
        drive_map_dir = maps_dir / res.drive_letter
        if drive_map_dir.exists():
            shutil.rmtree(drive_map_dir, ignore_errors=True)
        drive_map_dir.mkdir(parents=True, exist_ok=True)

        # Group by top-level folder (or root files)
        by_top: Dict[str, List[FileEntry]] = defaultdict(list)
        root_files: List[FileEntry] = []
        for f in res.files:
            parts = f.rel_path.split("\\")
            if len(parts) == 1:
                root_files.append(f)
            else:
                by_top[parts[0]].append(f)

        table_rows: List[str] = []

        if root_files:
            written = _write_chunked_markdown(
                drive_map_dir,
                "_root_files",
                f"{res.drive} (Root files)",
                root_files,
                strip_parts=0,
                max_bytes=max_bytes,
            )
            map_files_count += len(written)
            rel_link = _url_path(f"maps/{res.drive_letter}/{written[0][0]}")
            table_rows.append(
                f"| [`(root files)`]({rel_link}) | {len(root_files):,} | {format_size(sum(x.size_bytes for x in root_files))} | 1 file |"
            )

        for top_name in sorted(by_top.keys(), key=lambda s: s.lower()):
            entries = by_top[top_name]
            top_size = sum(e.size_bytes for e in entries)
            slug = _safe_slug(top_name)

            # Check if top-level Markdown fits under max_bytes
            header = (
                f"# {res.drive}{top_name}\n\n"
                f"- **Tổng file:** {len(entries):,}\n"
                f"- **Tổng dung lượng:** {format_size(top_size)}\n\n"
            )
            tree_lines = _render_tree_lines(entries, strip_parts=1)
            full_text = header + "\n".join(tree_lines) + "\n"

            if len(full_text.encode("utf-8")) <= max_bytes:
                filename = f"{slug}.md"
                (drive_map_dir / filename).write_text(full_text, encoding="utf-8")
                map_files_count += 1
                rel_link = _url_path(f"maps/{res.drive_letter}/{filename}")
                table_rows.append(
                    f"| [`{top_name}/`]({rel_link}) | {len(entries):,} | {format_size(top_size)} | 1 file |"
                )
            else:
                # Split by 2nd-level subfolder
                sub_dir = drive_map_dir / slug
                sub_dir.mkdir(parents=True, exist_ok=True)
                by_sub: Dict[str, List[FileEntry]] = defaultdict(list)
                direct_files: List[FileEntry] = []
                for e in entries:
                    parts = e.rel_path.split("\\")
                    if len(parts) == 2:
                        direct_files.append(e)
                    else:
                        by_sub[parts[1]].append(e)

                sub_rows: List[str] = []
                sub_file_count = 0

                if direct_files:
                    written = _write_chunked_markdown(
                        sub_dir,
                        "_root_files",
                        f"{res.drive}{top_name} (Direct files)",
                        direct_files,
                        strip_parts=1,
                        max_bytes=max_bytes,
                    )
                    sub_file_count += len(written)
                    for wf, wc, ws in written:
                        sub_rows.append(
                            f"| [`{wf}`]({_url_path(wf)}) | {wc:,} | {format_size(ws)} |"
                        )

                for sub_name in sorted(by_sub.keys(), key=lambda s: s.lower()):
                    sub_entries = by_sub[sub_name]
                    sub_slug = _safe_slug(sub_name)
                    written = _write_chunked_markdown(
                        sub_dir,
                        sub_slug,
                        f"{res.drive}{top_name}\\{sub_name}",
                        sub_entries,
                        strip_parts=2,
                        max_bytes=max_bytes,
                    )
                    sub_file_count += len(written)
                    if len(written) == 1:
                        wf, wc, ws = written[0]
                        sub_rows.append(
                            f"| [`{sub_name}/`]({_url_path(wf)}) | {wc:,} | {format_size(ws)} |"
                        )
                    else:
                        links = ", ".join(
                            f"[p{i}]({_url_path(wf)})"
                            for i, (wf, _, _) in enumerate(written, start=1)
                        )
                        sub_rows.append(
                            f"| `{sub_name}/` ({links}) | {len(sub_entries):,} | {format_size(sum(x.size_bytes for x in sub_entries))} |"
                        )

                sub_readme = (
                    f"# {res.drive}{top_name}\n\n"
                    f"- **Tổng file:** {len(entries):,}\n"
                    f"- **Tổng dung lượng:** {format_size(top_size)}\n"
                    f"- **Số file bản đồ đã tách:** {sub_file_count}\n\n"
                    f"| Thư mục con | Số file | Dung lượng |\n"
                    f"| :--- | ---: | ---: |\n"
                    + "\n".join(sub_rows)
                    + "\n"
                )
                (sub_dir / "README.md").write_text(sub_readme, encoding="utf-8")
                map_files_count += sub_file_count + 1
                rel_link = _url_path(f"maps/{res.drive_letter}/{slug}/README.md")
                table_rows.append(
                    f"| [`{top_name}/`]({rel_link}) | {len(entries):,} | {format_size(top_size)} | {sub_file_count} files (tách cấp 2) |"
                )

        csv_link = _url_path(f"index/{res.drive_letter}_index.csv")
        drive_sections.append(
            f"## Ổ `{res.drive}`\n\n"
            f"- **File:** {len(res.files):,} · **Thư mục:** {res.dir_count:,} · "
            f"**Dung lượng:** {format_size(res.total_size)} · "
            f"**Lỗi bỏ qua:** {res.error_count} · "
            f"**Chỉ mục CSV:** [`{res.drive_letter}_index.csv`]({csv_link})\n\n"
            f"| Thư mục gốc | Số file | Dung lượng | Bản đồ |\n"
            f"| :--- | ---: | ---: | :--- |\n"
            + ("\n".join(table_rows) if table_rows else "| *(Trống)* | 0 | 0 B | - |")
            + "\n"
        )

    readme_path = out_root / "README.md"
    readme_text = (
        f"# Super Drive Map\n\n"
        f"> Bản đồ lưu trữ tự động tạo bởi **Super Drive Map Scanner**.\n\n"
        f"- **Cập nhật gần nhất:** `{now_str}`\n"
        f"- **Tổng file:** {grand_files:,}\n"
        f"- **Tổng thư mục:** {grand_dirs:,}\n"
        f"- **Tổng dung lượng:** {format_size(grand_size)}\n"
        f"- **Mục bỏ qua do lỗi truy cập:** {grand_errors}\n\n"
        + "\n".join(drive_sections)
    )
    readme_path.write_text(readme_text, encoding="utf-8")

    return ExportSummary(
        index_files=index_files,
        map_files_count=map_files_count,
        readme_path=readme_path,
    )
