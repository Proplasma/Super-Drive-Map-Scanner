"""Generates an offline Windows 11 File Explorer-style HTML viewer & log inspector."""

from __future__ import annotations

import csv
import json
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from .config import LOGS_DIR, PROJECT_ROOT, ScannerConfig
from .history import build_history_payload
from .logger import ERRORS_LOG_FILE, load_last_status, tail_file

VIEWER_DIR = PROJECT_ROOT / "viewer"


@dataclass
class ViewerBuildResult:
    html_path: Path
    data_path: Path
    total_files: int
    data_size_mb: float
    diagnostics: List[Dict[str, str]]


def _build_drive_tree(csv_path: Path, drive_letter: str) -> Dict[str, Any]:
    """Read a UTF-8 BOM CSV index and build a compact nested tree dictionary."""
    # Internal mutable node: {"n": name, "s": total_size, "m": latest_mtime, "d": {name: node}, "f": [[name, size, mtime], ...], "fc": file_count}
    root: Dict[str, Any] = {
        "n": f"{drive_letter}:\\",
        "s": 0,
        "m": "",
        "d": {},
        "f": [],
        "fc": 0,
    }

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            path_str = row.get("path") or ""
            if len(path_str) < 4:
                continue
            rel = path_str[3:] if path_str[1:3] == ":\\" else path_str
            parts = rel.split("\\")
            file_name = parts[-1]
            try:
                size_b = int(row.get("size_bytes") or 0)
            except ValueError:
                size_b = 0
            mtime = (row.get("modified_at") or "")[:16]  # YYYY-MM-DD HH:MM

            cur = root
            cur["s"] += size_b
            cur["fc"] += 1
            if mtime > cur["m"]:
                cur["m"] = mtime

            for folder in parts[:-1]:
                nxt = cur["d"].get(folder)
                if nxt is None:
                    nxt = {"n": folder, "s": 0, "m": "", "d": {}, "f": [], "fc": 0}
                    cur["d"][folder] = nxt
                cur = nxt
                cur["s"] += size_b
                cur["fc"] += 1
                if mtime > cur["m"]:
                    cur["m"] = mtime

            cur["f"].append([file_name, size_b, mtime])

    return root


def _compact_node(node: Dict[str, Any]) -> List[Any]:
    """Convert mutable dict node to compact array: [name, size, mtime, file_count, dirs[], files[]]."""
    sorted_dirs = [
        _compact_node(node["d"][k]) for k in sorted(node["d"].keys(), key=str.lower)
    ]
    sorted_files = sorted(node["f"], key=lambda x: x[0].lower())
    return [node["n"], node["s"], node["m"], node["fc"], sorted_dirs, sorted_files]


def run_diagnostics(cfg: ScannerConfig) -> List[Dict[str, str]]:
    """Inspect scan/upload health, CSV sizes, git status, and errors.log."""
    checks: List[Dict[str, str]] = []
    out_repo = cfg.output_repo_path
    index_dir = out_repo / "index"

    # 1. CSV size checks against GitHub limits (50 MB warn, 100 MB hard limit)
    if index_dir.exists():
        for csv_path in sorted(index_dir.glob("*_index.csv")):
            mb = csv_path.stat().st_size / (1024 * 1024)
            if mb >= 90:
                checks.append(
                    {
                        "level": "error",
                        "title": f"CSV {csv_path.name} sắp chạm giới hạn GitHub 100 MB",
                        "detail": f"Dung lượng hiện tại: {mb:.2f} MB. Nên nén .zip hoặc loại trừ thêm thư mục lớn.",
                    }
                )
            elif mb >= 40:
                checks.append(
                    {
                        "level": "warn",
                        "title": f"CSV {csv_path.name} đang khá lớn ({mb:.2f} MB)",
                        "detail": "GitHub bắt đầu cảnh báo khi file vượt 50 MB (giới hạn cứng 100 MB).",
                    }
                )
            else:
                checks.append(
                    {
                        "level": "ok",
                        "title": f"CSV {csv_path.name} bình thường ({mb:.2f} MB)",
                        "detail": "Nằm xa ngưỡng cảnh báo 50 MB của GitHub.",
                    }
                )
    else:
        checks.append(
            {
                "level": "warn",
                "title": "Chưa tìm thấy file chỉ mục CSV",
                "detail": f"Không thấy dữ liệu trong {index_dir}. Hãy chạy Quét trước.",
            }
        )

    # 2. Check last_status.json
    status = load_last_status()
    if not status:
        checks.append(
            {
                "level": "warn",
                "title": "Chưa có last_status.json",
                "detail": "Hệ thống chưa ghi nhận lần chạy nào.",
            }
        )
    else:
        sync_st = status.get("sync_status", "")
        if sync_st in ("pushed", "no_changes"):
            checks.append(
                {
                    "level": "ok",
                    "title": f"Trạng thái Upload/Sync gần nhất: {sync_st}",
                    "detail": status.get("sync_message", ""),
                }
            )
        elif sync_st in ("no_remote", "skipped"):
            checks.append(
                {
                    "level": "warn",
                    "title": f"Trạng thái Upload/Sync gần nhất: {sync_st}",
                    "detail": status.get("sync_message", ""),
                }
            )
        else:
            checks.append(
                {
                    "level": "error",
                    "title": f"Lỗi Upload/Sync gần nhất: {sync_st}",
                    "detail": status.get("sync_message", ""),
                }
            )
        for d in status.get("drives", []):
            if not d.get("available"):
                checks.append(
                    {
                        "level": "error",
                        "title": f"Ổ {d.get('drive')} không truy cập được ở lần quét cuối",
                        "detail": "Kiểm tra kết nối ổ đĩa.",
                    }
                )
            elif d.get("errors", 0) > 0:
                checks.append(
                    {
                        "level": "warn",
                        "title": f"Ổ {d.get('drive')} có {d.get('errors')} mục bị bỏ qua do lỗi truy cập",
                        "detail": "Xem chi tiết trong errors.log.",
                    }
                )
            else:
                checks.append(
                    {
                        "level": "ok",
                        "title": f"Ổ {d.get('drive')} quét sạch (0 lỗi)",
                        "detail": f"{d.get('files', 0):,} file · {d.get('dirs', 0):,} thư mục · {d.get('size_human', '')}",
                    }
                )

    # 3. Check output_repo git remote & uncommitted changes
    if (out_repo / ".git").exists():
        try:
            rem = subprocess.run(
                ["git", "-C", str(out_repo), "remote", "get-url", "origin"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if rem.returncode == 0 and rem.stdout.strip():
                checks.append(
                    {
                        "level": "ok",
                        "title": "Remote repo dữ liệu đã kết nối",
                        "detail": rem.stdout.strip(),
                    }
                )
            else:
                checks.append(
                    {
                        "level": "warn",
                        "title": "Repo dữ liệu chưa có remote origin",
                        "detail": "Cấu hình remote_repo_url trong config.json để tự đồng bộ.",
                    }
                )
            st = subprocess.run(
                ["git", "-C", str(out_repo), "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if st.stdout.strip():
                checks.append(
                    {
                        "level": "warn",
                        "title": "output_repo có thay đổi chưa commit",
                        "detail": "Chạy QuickSync.bat để đồng bộ lên GitHub.",
                    }
                )
        except Exception as exc:
            checks.append(
                {
                    "level": "warn",
                    "title": "Không kiểm tra được git của output_repo",
                    "detail": str(exc),
                }
            )

    # 4. Check errors.log count
    err_lines = tail_file(ERRORS_LOG_FILE, 50)
    if err_lines:
        error_only = [ln for ln in err_lines if "| ERROR" in ln]
        checks.append(
            {
                "level": "error" if error_only else "warn",
                "title": f"errors.log đang có {len(err_lines)} dòng ({len(error_only)} ERROR)",
                "detail": err_lines[-1],
            }
        )
    else:
        checks.append(
            {
                "level": "ok",
                "title": "errors.log trống",
                "detail": "Không có lỗi hoặc cảnh báo nào được ghi nhận.",
            }
        )

    return checks


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Super Drive Map Explorer</title>
<style>
  :root {
    --bg-app: #f3f3f3;
    --bg-surface: #ffffff;
    --bg-toolbar: #f9f9f9;
    --bg-hover: rgba(0, 0, 0, 0.045);
    --bg-selected: #cce8ff;
    --bg-selected-border: #99d1ff;
    --border: #e5e5e5;
    --text: #1b1b1b;
    --text-muted: #616161;
    --accent: #0067c0;
    --accent-hover: #005a9e;
    --ok: #107c10;
    --warn: #b86b00;
    --err: #c42b1c;
    --shadow: 0 2px 10px rgba(0,0,0,0.08);
    --font: "Segoe UI Variable", "Segoe UI", system-ui, -apple-system, sans-serif;
  }
  [data-theme="dark"] {
    --bg-app: #202020;
    --bg-surface: #191919;
    --bg-toolbar: #2b2b2b;
    --bg-hover: rgba(255, 255, 255, 0.06);
    --bg-selected: #2d4c68;
    --bg-selected-border: #4f86b5;
    --border: #3a3a3a;
    --text: #f5f5f5;
    --text-muted: #a6a6a6;
    --accent: #60cdff;
    --accent-hover: #7ad7ff;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; height: 100%; font-family: var(--font); font-size: 13px; color: var(--text); background: var(--bg-app); overflow: hidden; }
  .app { display: flex; flex-direction: column; height: 100vh; }

  /* Title / Tab bar */
  .titlebar { display: flex; align-items: flex-end; gap: 6px; padding: 6px 12px 0; background: var(--bg-app); border-bottom: 1px solid var(--border); user-select: none; }
  .tab { display: inline-flex; align-items: center; gap: 8px; padding: 7px 14px; border-radius: 8px 8px 0 0; background: var(--bg-toolbar); border: 1px solid var(--border); border-bottom: none; font-weight: 600; font-size: 12px; }
  .tab-sub { color: var(--text-muted); font-weight: 400; font-size: 11px; margin-left: auto; padding-bottom: 8px; }

  /* Command bar */
  .cmdbar { display: flex; align-items: center; gap: 4px; padding: 6px 10px; background: var(--bg-toolbar); border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  .btn { display: inline-flex; align-items: center; gap: 6px; padding: 5px 10px; border: 1px solid transparent; border-radius: 5px; background: transparent; color: var(--text); font-family: inherit; font-size: 12.5px; cursor: pointer; }
  .btn:hover:not(:disabled) { background: var(--bg-hover); }
  .btn:disabled { opacity: 0.4; cursor: default; }
  .btn.active { background: var(--bg-selected); border-color: var(--bg-selected-border); }
  .sep { width: 1px; height: 20px; background: var(--border); margin: 0 4px; }
  .badge-err { background: var(--err); color: #fff; font-size: 10px; padding: 1px 6px; border-radius: 10px; font-weight: 600; }
  .badge-warn { background: var(--warn); color: #fff; font-size: 10px; padding: 1px 6px; border-radius: 10px; font-weight: 600; }

  /* Address & Search row */
  .navbar { display: flex; align-items: center; gap: 8px; padding: 6px 10px; background: var(--bg-surface); border-bottom: 1px solid var(--border); }
  .nav-btns { display: flex; gap: 2px; }
  .nav-icon-btn { width: 28px; height: 28px; border: 1px solid transparent; border-radius: 5px; background: transparent; color: var(--text); cursor: pointer; display: grid; place-items: center; font-size: 14px; }
  .nav-icon-btn:hover:not(:disabled) { background: var(--bg-hover); }
  .nav-icon-btn:disabled { opacity: 0.35; cursor: default; }
  .address-box { flex: 1; display: flex; align-items: center; gap: 2px; height: 32px; padding: 0 8px; border: 1px solid var(--border); border-radius: 6px; background: var(--bg-toolbar); overflow-x: auto; white-space: nowrap; }
  .crumb { padding: 3px 6px; border-radius: 4px; cursor: pointer; font-size: 12.5px; }
  .crumb:hover { background: var(--bg-hover); }
  .crumb-sep { color: var(--text-muted); font-size: 11px; user-select: none; }
  .search-box { width: 280px; display: flex; align-items: center; height: 32px; padding: 0 8px; border: 1px solid var(--border); border-radius: 6px; background: var(--bg-toolbar); }
  .search-box input { flex: 1; border: none; outline: none; background: transparent; color: var(--text); font-family: inherit; font-size: 12.5px; }
  .search-clear { border: none; background: transparent; color: var(--text-muted); cursor: pointer; font-size: 14px; display: none; }

  /* Main split */
  .main { flex: 1; display: flex; min-height: 0; }
  .sidebar { width: 250px; min-width: 170px; max-width: 420px; background: var(--bg-surface); border-right: 1px solid var(--border); overflow: auto; padding: 6px 4px; }
  .tree-row { display: flex; align-items: center; gap: 4px; padding: 4px 8px; border-radius: 5px; cursor: pointer; white-space: nowrap; font-size: 12.5px; user-select: none; }
  .tree-row:hover { background: var(--bg-hover); }
  .tree-row.selected { background: var(--bg-selected); }
  .tree-twisty { width: 14px; text-align: center; color: var(--text-muted); font-size: 10px; flex-shrink: 0; }
  .tree-label { overflow: hidden; text-overflow: ellipsis; }

  .content { flex: 1; background: var(--bg-surface); overflow: auto; position: relative; }
  table.details { width: 100%; border-collapse: collapse; table-layout: fixed; }
  table.details thead th { position: sticky; top: 0; z-index: 2; background: var(--bg-surface); border-bottom: 1px solid var(--border); text-align: left; padding: 7px 10px; font-weight: 500; color: var(--text-muted); font-size: 12px; cursor: pointer; user-select: none; }
  table.details thead th:hover { background: var(--bg-hover); color: var(--text); }
  table.details tbody tr { cursor: default; user-select: none; }
  table.details tbody tr:hover { background: var(--bg-hover); }
  table.details tbody tr.selected { background: var(--bg-selected); outline: 1px solid var(--bg-selected-border); outline-offset: -1px; }
  table.details tbody td { padding: 5px 10px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12.5px; }
  .name-cell { display: flex; align-items: center; gap: 8px; }
  .ico { width: 18px; height: 18px; flex-shrink: 0; display: inline-flex; align-items: center; justify-content: center; }

  /* Icons view */
  .icons-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(110px, 1fr)); gap: 6px; padding: 12px; }
  .icon-card { display: flex; flex-direction: column; align-items: center; padding: 10px 6px; border-radius: 6px; cursor: default; text-align: center; user-select: none; border: 1px solid transparent; }
  .icon-card:hover { background: var(--bg-hover); }
  .icon-card.selected { background: var(--bg-selected); border-color: var(--bg-selected-border); }
  .icon-card .ico { width: 42px; height: 42px; margin-bottom: 6px; }
  .icon-card .lbl { font-size: 12px; word-break: break-word; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }

  /* This PC Home View */
  .home-wrap { padding: 18px 22px; }
  .home-title { font-size: 15px; font-weight: 600; margin: 0 0 12px; display: flex; align-items: center; gap: 8px; }
  .drive-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(290px, 1fr)); gap: 12px; }
  .drive-card { display: flex; align-items: center; gap: 14px; padding: 14px 16px; border-radius: 8px; border: 1px solid var(--border); background: var(--bg-toolbar); cursor: pointer; }
  .drive-card:hover { background: var(--bg-hover); border-color: var(--accent); }
  .drive-meta { font-size: 12px; color: var(--text-muted); margin-top: 4px; }
  .drive-bar { width: 100%; height: 8px; background: var(--border); border-radius: 4px; overflow: hidden; margin-top: 8px; }
  .drive-bar > div { height: 100%; background: var(--accent); }

  /* Logs Panel */
  .logs-panel { padding: 16px 20px; }
  .diag-list { display: grid; gap: 8px; margin-bottom: 18px; }
  .diag-item { padding: 10px 12px; border-radius: 6px; border: 1px solid var(--border); border-left-width: 4px; background: var(--bg-toolbar); }
  .diag-item.ok { border-left-color: var(--ok); }
  .diag-item.warn { border-left-color: var(--warn); }
  .diag-item.error { border-left-color: var(--err); }
  .diag-title { font-weight: 600; font-size: 12.5px; }
  .diag-detail { font-size: 12px; color: var(--text-muted); margin-top: 2px; word-break: break-all; }
  pre.log-box { background: var(--bg-toolbar); border: 1px solid var(--border); border-radius: 6px; padding: 10px 12px; font-family: Consolas, "Cascadia Mono", monospace; font-size: 11.5px; overflow: auto; max-height: 280px; white-space: pre-wrap; margin: 6px 0 16px; }

  /* History / Timeline panel */
  .hist-panel { padding: 16px 20px; }
  .hist-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 12px; }
  .hist-select { height: 30px; padding: 0 8px; border: 1px solid var(--border); border-radius: 6px; background: var(--bg-toolbar); color: var(--text); font-family: inherit; font-size: 12.5px; max-width: 380px; }
  .hist-input { height: 30px; padding: 0 10px; border: 1px solid var(--border); border-radius: 6px; background: var(--bg-toolbar); color: var(--text); font-family: inherit; font-size: 12.5px; min-width: 220px; flex: 1; max-width: 340px; }
  .chip { padding: 4px 10px; border-radius: 14px; border: 1px solid var(--border); background: var(--bg-toolbar); color: var(--text); font-size: 12px; cursor: pointer; }
  .chip:hover { background: var(--bg-hover); }
  .chip.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .pill { display: inline-block; padding: 2px 7px; border-radius: 10px; font-size: 11px; font-weight: 600; color: #fff; }
  .pill.added { background: #107c10; }
  .pill.deleted { background: #c42b1c; }
  .pill.modified { background: #b86b00; }
  .pill.moved { background: #0067c0; }
  .hist-cards { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px; font-size: 12px; }
  .hist-copy { padding: 2px 7px; border: 1px solid var(--border); border-radius: 4px; background: var(--bg-toolbar); color: var(--text); cursor: pointer; font-size: 11px; }
  .hist-copy:hover { background: var(--bg-hover); }

  /* Status bar */
  .statusbar { display: flex; align-items: center; gap: 14px; padding: 4px 12px; background: var(--bg-toolbar); border-top: 1px solid var(--border); font-size: 12px; color: var(--text-muted); user-select: none; }
  .statusbar .right { margin-left: auto; max-width: 48%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  /* Toast */
  .toast { position: fixed; bottom: 38px; right: 18px; background: #1b1b1b; color: #fff; padding: 8px 14px; border-radius: 6px; font-size: 12.5px; box-shadow: var(--shadow); opacity: 0; pointer-events: none; transition: opacity 0.2s; z-index: 20; }
  .toast.show { opacity: 1; }
  .empty { padding: 36px; text-align: center; color: var(--text-muted); }
</style>
</head>
<body>
<div class="app">
  <div class="titlebar">
    <div class="tab" id="tabTitle">📁 This PC — Super Drive Map Explorer</div>
    <div class="tab-sub" id="genStamp"></div>
  </div>

  <div class="cmdbar">
    <button class="btn" id="btnCopy" disabled title="Copy full Windows path">📋 Copy Path</button>
    <button class="btn" id="btnOpenParent" disabled title="Open containing folder">📂 Open Folder</button>
    <div class="sep"></div>
    <button class="btn active" id="btnViewDetails">☰ Details</button>
    <button class="btn" id="btnViewIcons">⊞ Icons</button>
    <div class="sep"></div>
    <button class="btn" id="btnHistory">🕒 History</button>
    <button class="btn" id="btnLogs">🩺 Logs &amp; Diagnostics <span id="diagBadge"></span></button>
    <div class="sep"></div>
    <button class="btn" id="btnTheme">🌙 Dark</button>
  </div>

  <div class="navbar">
    <div class="nav-btns">
      <button class="nav-icon-btn" id="btnBack" title="Back">←</button>
      <button class="nav-icon-btn" id="btnFwd" title="Forward">→</button>
      <button class="nav-icon-btn" id="btnUp" title="Up">↑</button>
    </div>
    <div class="address-box" id="breadcrumbs"></div>
    <div class="search-box">
      <input type="text" id="searchInput" placeholder="Search D:\ &amp; E:\ (vd: .pdf, ZFold3)" />
      <button class="search-clear" id="searchClear" title="Clear">×</button>
    </div>
  </div>

  <div class="main">
    <aside class="sidebar" id="sidebar"></aside>
    <section class="content" id="content"></section>
  </div>

  <div class="statusbar">
    <span id="statusCount">0 items</span>
    <span id="statusSelected"></span>
    <span class="right" id="statusRight"></span>
  </div>
</div>
<div class="toast" id="toast"></div>

<script src="tree_data.js"></script>
<script>
(() => {
  const DATA = window.DRIVE_MAP_DATA;
  if (!DATA) {
    document.getElementById("content").innerHTML = '<div class="empty">Không tải được <b>tree_data.js</b>. Hãy chạy lại <code>OpenExplorer.bat</code>.</div>';
    return;
  }

  // Node format: [name, size, mtime, fileCount, dirs[], files[]]
  // File format: [name, size, mtime]
  const drives = DATA.drives || [];
  const state = {
    mode: "home", // "home" | "folder" | "search" | "logs"
    driveIdx: -1,
    pathSegs: [],
    history: [{ mode: "home", driveIdx: -1, pathSegs: [] }],
    histPos: 0,
    selected: null,
    sortCol: "name",
    sortAsc: true,
    view: "details",
    expanded: new Set(),
    searchQuery: "",
    searchResults: [],
    searchTotal: 0,
    histSnapIdx: 0, // -1 = all snapshots, 0..N = specific commit
    histKind: "all",
    histQuery: "",
  };

  const SVG = {
    folder: `<svg viewBox="0 0 24 24" width="100%" height="100%"><path fill="#F4B400" d="M2 6a2 2 0 0 1 2-2h5l2 2h9a2 2 0 0 1 2 2v1H2V6z"/><path fill="#FDD663" d="M2 8h20v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V8z"/></svg>`,
    drive: `<svg viewBox="0 0 24 24" width="100%" height="100%"><rect x="2" y="6" width="20" height="12" rx="2" fill="#6b7280"/><rect x="4" y="8" width="16" height="6" rx="1" fill="#d1d5db"/><circle cx="17.5" cy="15.5" r="1.2" fill="#22c55e"/></svg>`,
    code: `<svg viewBox="0 0 24 24" width="100%" height="100%"><rect x="3" y="2" width="18" height="20" rx="2" fill="#2563eb"/><path d="M9 10l-2.5 2L9 14M15 10l2.5 2L15 14M13 8l-2 8" stroke="#fff" stroke-width="1.8" fill="none" stroke-linecap="round"/></svg>`,
    img: `<svg viewBox="0 0 24 24" width="100%" height="100%"><rect x="3" y="4" width="18" height="16" rx="2" fill="#0d9488"/><circle cx="8.5" cy="9" r="1.8" fill="#fef08a"/><path d="M4 18l5-5 4 4 3-3 4 4H4z" fill="#99f6e4"/></svg>`,
    media: `<svg viewBox="0 0 24 24" width="100%" height="100%"><rect x="3" y="4" width="18" height="16" rx="2" fill="#7c3aed"/><polygon points="10,8 16,12 10,16" fill="#fff"/></svg>`,
    zip: `<svg viewBox="0 0 24 24" width="100%" height="100%"><rect x="3" y="3" width="18" height="18" rx="2" fill="#d97706"/><path d="M11 3h2v3h-2zm0 4h2v3h-2zm0 4h2v3h-2z" fill="#fef3c7"/></svg>`,
    doc: `<svg viewBox="0 0 24 24" width="100%" height="100%"><rect x="4" y="2" width="16" height="20" rx="2" fill="#dc2626"/><path d="M8 9h8M8 13h8M8 17h5" stroke="#fff" stroke-width="1.8" stroke-linecap="round"/></svg>`,
    file: `<svg viewBox="0 0 24 24" width="100%" height="100%"><path fill="#94a3b8" d="M5 2h9l5 5v15H5V2z"/><path fill="#cbd5e1" d="M14 2v5h5z"/></svg>`,
  };

  function esc(s) {
    return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;").replace(/'/g,"&#39;");
  }
  function fmtSize(b) {
    const u = ["B","KB","MB","GB","TB"];
    let v = Number(b || 0), i = 0;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return i === 0 ? `${v} B` : `${v.toFixed(2)} ${u[i]}`;
  }
  function getExt(name) {
    const i = name.lastIndexOf(".");
    return i > 0 ? name.slice(i).toLowerCase() : "";
  }
  function getIcon(name, isDir) {
    if (isDir) return SVG.folder;
    const e = getExt(name);
    if ([".py",".js",".ts",".json",".html",".css",".ps1",".bat",".sh",".cs",".cpp",".java",".md",".yml",".yaml",".xml"].includes(e)) return SVG.code;
    if ([".png",".jpg",".jpeg",".gif",".webp",".bmp",".svg",".ico"].includes(e)) return SVG.img;
    if ([".mp4",".mkv",".avi",".mov",".mp3",".wav",".flac",".m4a"].includes(e)) return SVG.media;
    if ([".zip",".rar",".7z",".tar",".gz",".md5",".iso",".img"].includes(e)) return SVG.zip;
    if ([".pdf",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".csv",".txt"].includes(e)) return SVG.doc;
    return SVG.file;
  }
  function toast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.classList.remove("show"), 1800);
  }
  function getNode(driveIdx, pathSegs) {
    let cur = drives[driveIdx];
    if (!cur) return null;
    for (const seg of pathSegs) {
      const next = cur[4].find(d => d[0] === seg);
      if (!next) return null;
      cur = next;
    }
    return cur;
  }
  function fullPath(driveIdx, pathSegs, fileName) {
    const base = drives[driveIdx][0]; // e.g. "D:\\"
    const parts = fileName ? [...pathSegs, fileName] : pathSegs;
    return base + parts.join("\\");
  }

  function pushHist(entry) {
    state.history = state.history.slice(0, state.histPos + 1);
    state.history.push(entry);
    state.histPos = state.history.length - 1;
  }
  function navigateFolder(driveIdx, pathSegs, addHist = true) {
    state.mode = "folder";
    state.driveIdx = driveIdx;
    state.pathSegs = [...pathSegs];
    state.selected = null;
    state.expanded.add(`${driveIdx}|`);
    let acc = [];
    for (const s of pathSegs) { acc.push(s); state.expanded.add(`${driveIdx}|${acc.join("\\")}`); }
    if (addHist) pushHist({ mode: "folder", driveIdx, pathSegs: [...pathSegs] });
    render();
  }
  function navigateHome(addHist = true) {
    state.mode = "home";
    state.driveIdx = -1;
    state.pathSegs = [];
    state.selected = null;
    if (addHist) pushHist({ mode: "home", driveIdx: -1, pathSegs: [] });
    render();
  }
  function navigateLogs() {
    state.mode = "logs";
    state.selected = null;
    pushHist({ mode: "logs", driveIdx: -1, pathSegs: [] });
    render();
  }
  function navigateHistory() {
    state.mode = "history";
    state.selected = null;
    pushHist({ mode: "history", driveIdx: -1, pathSegs: [] });
    render();
  }

  function runSearch(q) {
    const raw = q.trim();
    document.getElementById("searchClear").style.display = raw ? "block" : "none";
    if (!raw) {
      state.searchQuery = "";
      if (state.driveIdx >= 0) navigateFolder(state.driveIdx, state.pathSegs, false);
      else navigateHome(false);
      return;
    }
    const t0 = performance.now();
    const tokens = raw.toLowerCase().split(/\s+/).filter(Boolean);
    const kws = [];
    let extFilter = "";
    for (const tk of tokens) {
      if (tk.startsWith("ext:")) extFilter = tk.slice(4).startsWith(".") ? tk.slice(4) : "." + tk.slice(4);
      else if (tk.startsWith(".") && tk.length >= 2) extFilter = tk;
      else kws.push(tk);
    }
    const hits = [];
    let total = 0;
    const LIMIT = 500;
    function walk(node, driveIdx, segs) {
      for (const f of node[5]) {
        const name = f[0];
        if (extFilter && getExt(name) !== extFilter) continue;
        const fp = fullPath(driveIdx, segs, name);
        const low = fp.toLowerCase();
        if (kws.length && !kws.every(k => low.includes(k))) continue;
        total++;
        if (hits.length < LIMIT) hits.push({ name, isDir: false, size: f[1], mtime: f[2], path: fp, driveIdx, segs: [...segs] });
      }
      for (const d of node[4]) {
        segs.push(d[0]);
        walk(d, driveIdx, segs);
        segs.pop();
      }
    }
    for (let i = 0; i < drives.length; i++) walk(drives[i], i, []);
    state.mode = "search";
    state.searchQuery = raw;
    state.searchResults = hits;
    state.searchTotal = total;
    state.selected = null;
    state.searchMs = Math.round(performance.now() - t0);
    render();
  }

  function renderSidebar() {
    const sb = document.getElementById("sidebar");
    let html = `<div class="tree-row ${state.mode === "home" ? "selected" : ""}" data-act="home"><span class="tree-twisty"></span><span class="ico">${SVG.drive}</span><span class="tree-label"><b>This PC</b></span></div>`;
    function renderNode(node, driveIdx, segs, depth) {
      const key = `${driveIdx}|${segs.join("\\")}`;
      const isExp = state.expanded.has(key);
      const isSel = state.mode === "folder" && state.driveIdx === driveIdx && state.pathSegs.join("\\") === segs.join("\\");
      const hasSub = node[4].length > 0;
      const pad = 10 + depth * 14;
      const label = segs.length === 0 ? `${node[0]} (${fmtSize(node[1])})` : node[0];
      html += `<div class="tree-row ${isSel ? "selected" : ""}" style="padding-left:${pad}px" data-act="tree" data-d="${driveIdx}" data-p="${esc(segs.join("\\"))}">` +
              `<span class="tree-twisty" data-act="toggle" data-k="${esc(key)}">${hasSub ? (isExp ? "▾" : "▸") : ""}</span>` +
              `<span class="ico">${segs.length === 0 ? SVG.drive : SVG.folder}</span>` +
              `<span class="tree-label">${esc(label)}</span></div>`;
      if (isExp && hasSub) {
        for (const child of node[4]) {
          segs.push(child[0]);
          renderNode(child, driveIdx, segs, depth + 1);
          segs.pop();
        }
      }
    }
    drives.forEach((d, idx) => renderNode(d, idx, [], 1));
    sb.innerHTML = html;
  }

  function renderBreadcrumbs() {
    const bc = document.getElementById("breadcrumbs");
    let html = `<span class="crumb" data-act="home">This PC</span>`;
    if (state.mode === "folder" && state.driveIdx >= 0) {
      html += `<span class="crumb-sep">›</span><span class="crumb" data-act="nav" data-d="${state.driveIdx}" data-p="">${esc(drives[state.driveIdx][0])}</span>`;
      const acc = [];
      for (const seg of state.pathSegs) {
        acc.push(seg);
        html += `<span class="crumb-sep">›</span><span class="crumb" data-act="nav" data-d="${state.driveIdx}" data-p="${esc(acc.join("\\"))}">${esc(seg)}</span>`;
      }
    } else if (state.mode === "search") {
      html += `<span class="crumb-sep">›</span><span class="crumb">Search: ${esc(state.searchQuery)}</span>`;
    } else if (state.mode === "logs") {
      html += `<span class="crumb-sep">›</span><span class="crumb">Logs &amp; Diagnostics</span>`;
    } else if (state.mode === "history") {
      html += `<span class="crumb-sep">›</span><span class="crumb">History &amp; Timeline</span>`;
    }
    bc.innerHTML = html;
  }

  function sortItems(items) {
    const dir = state.sortAsc ? 1 : -1;
    return items.slice().sort((a, b) => {
      if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
      if (state.sortCol === "size") return (a.size - b.size) * dir;
      if (state.sortCol === "mtime") return a.mtime.localeCompare(b.mtime) * dir;
      if (state.sortCol === "type") return (a.type || "").localeCompare(b.type || "") * dir;
      return a.name.localeCompare(b.name, undefined, { sensitivity: "base" }) * dir;
    });
  }

  function renderItems(items) {
    const content = document.getElementById("content");
    if (!items.length) {
      content.innerHTML = `<div class="empty">Thư mục trống hoặc không có kết quả phù hợp.</div>`;
      return;
    }
    if (state.view === "icons") {
      let html = `<div class="icons-grid">`;
      items.forEach((it, idx) => {
        const sel = state.selected && state.selected.path === it.path ? "selected" : "";
        html += `<div class="icon-card ${sel}" data-idx="${idx}" title="${esc(it.path)}"><span class="ico">${getIcon(it.name, it.isDir)}</span><span class="lbl">${esc(it.name)}</span></div>`;
      });
      html += `</div>`;
      content.innerHTML = html;
    } else {
      const arrow = col => state.sortCol === col ? (state.sortAsc ? " ▲" : " ▼") : "";
      let html = `<table class="details"><thead><tr>` +
        `<th data-sort="name" style="width:${state.mode === 'search' ? '40%' : '52%'}">Name${arrow("name")}</th>` +
        (state.mode === "search" ? `<th style="width:28%">Folder</th>` : "") +
        `<th data-sort="mtime" style="width:16%">Date modified${arrow("mtime")}</th>` +
        `<th data-sort="type" style="width:14%">Type${arrow("type")}</th>` +
        `<th data-sort="size" style="width:12%;text-align:right">Size${arrow("size")}</th>` +
        `</tr></thead><tbody>`;
      items.forEach((it, idx) => {
        const sel = state.selected && state.selected.path === it.path ? "selected" : "";
        html += `<tr class="${sel}" data-idx="${idx}" title="${esc(it.path)}">` +
          `<td><div class="name-cell"><span class="ico">${getIcon(it.name, it.isDir)}</span><span>${esc(it.name)}</span></div></td>` +
          (state.mode === "search" ? `<td style="color:var(--text-muted)">${esc(fullPath(it.driveIdx, it.segs))}</td>` : "") +
          `<td>${esc(it.mtime)}</td>` +
          `<td>${esc(it.type)}</td>` +
          `<td style="text-align:right">${fmtSize(it.size)}</td></tr>`;
      });
      html += `</tbody></table>`;
      content.innerHTML = html;
    }
    window._curItems = items;
  }

  function renderHome() {
    const content = document.getElementById("content");
    const maxS = Math.max(1, ...drives.map(d => d[1]));
    let html = `<div class="home-wrap"><div class="home-title">Devices and drives (${drives.length})</div><div class="drive-grid">`;
    drives.forEach((d, idx) => {
      const pct = Math.min(100, Math.round((d[1] / maxS) * 100));
      html += `<div class="drive-card" data-act="nav" data-d="${idx}" data-p="">` +
        `<div class="ico" style="width:46px;height:46px">${SVG.drive}</div>` +
        `<div style="flex:1"><b>Local Disk (${esc(d[0].slice(0,2))})</b>` +
        `<div class="drive-meta">${d[3].toLocaleString()} file · ${fmtSize(d[1])} · cập nhật ${esc(d[2].slice(0,10))}</div>` +
        `<div class="drive-bar"><div style="width:${pct}%"></div></div></div></div>`;
    });
    html += `</div></div>`;
    content.innerHTML = html;
    document.getElementById("statusCount").textContent = `${drives.length} drives`;
    document.getElementById("statusRight").textContent = `Tổng ${drives.reduce((a,b)=>a+b[3],0).toLocaleString()} file`;
  }

  function renderLogs() {
    const content = document.getElementById("content");
    const diags = DATA.diagnostics || [];
    const todayLog = (DATA.today_log || []).join("\n") || "(Trống)";
    const errLog = (DATA.errors_log || []).join("\n") || "(Không có lỗi/cảnh báo)";
    let html = `<div class="logs-panel"><h3 style="margin-top:0">Kiểm tra sức khỏe &amp; chẩn đoán Scan/Upload</h3><div class="diag-list">`;
    for (const c of diags) {
      html += `<div class="diag-item ${esc(c.level)}"><div class="diag-title">${esc(c.title)}</div><div class="diag-detail">${esc(c.detail)}</div></div>`;
    }
    html += `</div><h3>errors.log gần đây</h3><pre class="log-box">${esc(errLog)}</pre>`;
    html += `<h3>Nhật ký hôm nay (${esc(DATA.today_log_name || "")})</h3><pre class="log-box">${esc(todayLog)}</pre></div>`;
    content.innerHTML = html;
    document.getElementById("statusCount").textContent = `${diags.length} diagnostic checks`;
    document.getElementById("statusRight").textContent = DATA.generated_at || "";
  }

  function renderHistory() {
    const content = document.getElementById("content");
    const snaps = DATA.history || [];
    if (!snaps.length) {
      content.innerHTML = `<div class="empty">Chưa có lịch sử commit nào trong <code>output_repo/</code>. Hãy chạy đồng bộ ít nhất 1 lần.</div>`;
      return;
    }

    const opts = [`<option value="-1" ${state.histSnapIdx === -1 ? "selected" : ""}>Tất cả mốc (${snaps.length})</option>`];
    snaps.forEach((s, i) => {
      const label = s.is_baseline
        ? `${s.date} · ${s.hash} (Mốc gốc)`
        : `${s.date} · ${s.hash} (+${s.counts.added} -${s.counts.deleted} ~${s.counts.modified} ⇄${s.counts.moved})`;
      opts.push(`<option value="${i}" ${state.histSnapIdx === i ? "selected" : ""}>${esc(label)}</option>`);
    });

    const selectedSnaps = state.histSnapIdx === -1 ? snaps : [snaps[state.histSnapIdx] || snaps[0]];
    const kw = state.histQuery.trim().toLowerCase();
    const rows = [];
    const totals = { added: 0, deleted: 0, modified: 0, moved: 0 };
    let anyTruncated = false;

    for (const s of selectedSnaps) {
      totals.added += s.counts.added || 0;
      totals.deleted += s.counts.deleted || 0;
      totals.modified += s.counts.modified || 0;
      totals.moved += s.counts.moved || 0;
      if (s.truncated) anyTruncated = true;
      for (const ev of (s.events || [])) {
        // [kind, path, old_path, size_bytes, old_size_bytes, mtime]
        const [kind, p, oldP, sz, oldSz, mt] = ev;
        if (state.histKind !== "all" && kind !== state.histKind) continue;
        if (kw && !`${p} ${oldP} ${kind}`.toLowerCase().includes(kw)) continue;
        rows.push({ date: s.date, hash: s.hash, kind, path: p, oldPath: oldP, size: sz, oldSize: oldSz, mtime: mt });
      }
    }

    let html = `<div class="hist-panel">
      <h3 style="margin-top:0">Lịch sử thay đổi theo thời gian (Timeline)</h3>
      <div class="hist-toolbar">
        <select class="hist-select" id="histSnapSel">${opts.join("")}</select>
        <input class="hist-input" id="histSearch" placeholder="Lọc file/thư mục trong lịch sử..." value="${esc(state.histQuery)}" />
      </div>
      <div class="hist-cards">
        <button class="chip ${state.histKind==='all'?'active':''}" data-hk="all">Tất cả</button>
        <button class="chip ${state.histKind==='added'?'active':''}" data-hk="added">Added: ${totals.added.toLocaleString()}</button>
        <button class="chip ${state.histKind==='deleted'?'active':''}" data-hk="deleted">Deleted: ${totals.deleted.toLocaleString()}</button>
        <button class="chip ${state.histKind==='modified'?'active':''}" data-hk="modified">Modified: ${totals.modified.toLocaleString()}</button>
        <button class="chip ${state.histKind==='moved'?'active':''}" data-hk="moved">Moved: ${totals.moved.toLocaleString()}</button>
      </div>`;

    if (selectedSnaps.length === 1 && selectedSnaps[0].is_baseline) {
      html += `<div class="diag-item ok"><div class="diag-title">Mốc gốc ban đầu (${esc(selectedSnaps[0].date)} · ${esc(selectedSnaps[0].hash)})</div><div class="diag-detail">${esc(selectedSnaps[0].message)} — Từ lần đồng bộ tiếp theo, hệ thống sẽ tự động liệt kê mọi thay đổi Thêm / Xóa / Sửa / Di chuyển tại đây.</div></div>`;
    } else if (!rows.length) {
      html += `<div class="empty">Không có sự kiện thay đổi nào khớp bộ lọc hiện tại.</div>`;
    } else {
      html += `<table class="details"><thead><tr>
        <th style="width:13%">Thời gian</th>
        <th style="width:10%">Loại</th>
        <th style="width:55%">Đường dẫn (Cũ → Mới)</th>
        <th style="width:14%;text-align:right">Dung lượng</th>
        <th style="width:8%;text-align:right">Copy</th>
      </tr></thead><tbody>`;
      for (const r of rows.slice(0, 500)) {
        const pathDisp = r.kind === "moved" ? `${esc(r.oldPath)} → ${esc(r.path)}` : esc(r.path);
        const szDisp = r.kind === "modified" ? `${fmtSize(r.oldSize)} → ${fmtSize(r.size)}` : fmtSize(r.size);
        html += `<tr>
          <td>${esc(r.date)}</td>
          <td><span class="pill ${esc(r.kind)}">${esc(r.kind.toUpperCase())}</span></td>
          <td title="${esc(r.path)}">${pathDisp}</td>
          <td style="text-align:right">${szDisp}</td>
          <td style="text-align:right"><button class="hist-copy" data-cp="${esc(r.path)}">Copy</button></td>
        </tr>`;
      }
      html += `</tbody></table>`;
      if (anyTruncated || rows.length > 500) {
        html += `<div class="diag-detail" style="margin-top:8px">Lưu ý: đang hiển thị tối đa ${Math.min(rows.length, 500)} sự kiện gần nhất để giữ tốc độ mượt (tổng số đếm phía trên vẫn chính xác 100%).</div>`;
      }
    }
    html += `</div>`;
    content.innerHTML = html;

    document.getElementById("histSnapSel").onchange = e => { state.histSnapIdx = Number(e.target.value); renderHistory(); };
    const hInput = document.getElementById("histSearch");
    hInput.oninput = e => { state.histQuery = e.target.value; renderHistory(); const el = document.getElementById("histSearch"); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } };
    content.querySelectorAll(".chip[data-hk]").forEach(btn => {
      btn.onclick = () => { state.histKind = btn.dataset.hk; renderHistory(); };
    });
    content.querySelectorAll(".hist-copy[data-cp]").forEach(btn => {
      btn.onclick = () => { navigator.clipboard?.writeText(btn.dataset.cp).catch(()=>{}); toast("Đã copy: " + btn.dataset.cp); };
    });

    document.getElementById("statusCount").textContent = `${rows.length.toLocaleString()} change events`;
    document.getElementById("statusRight").textContent = `${snaps.length} snapshots`;
  }

  function render() {
    document.getElementById("genStamp").textContent = `Snapshot: ${DATA.generated_at || ""}`;
    document.getElementById("btnBack").disabled = state.histPos <= 0;
    document.getElementById("btnFwd").disabled = state.histPos >= state.history.length - 1;
    document.getElementById("btnUp").disabled = state.mode !== "folder";
    document.getElementById("btnViewDetails").classList.toggle("active", state.view === "details");
    document.getElementById("btnViewIcons").classList.toggle("active", state.view === "icons");
    document.getElementById("btnHistory").classList.toggle("active", state.mode === "history");
    document.getElementById("btnLogs").classList.toggle("active", state.mode === "logs");
    document.getElementById("btnCopy").disabled = !state.selected;
    document.getElementById("btnOpenParent").disabled = !state.selected || state.mode !== "search";

    const errCount = (DATA.diagnostics || []).filter(d => d.level === "error").length;
    const warnCount = (DATA.diagnostics || []).filter(d => d.level === "warn").length;
    document.getElementById("diagBadge").innerHTML = errCount ? `<span class="badge-err">${errCount}</span>` : (warnCount ? `<span class="badge-warn">${warnCount}</span>` : "");

    const titleMap = {
      home: "📁 This PC — Super Drive Map Explorer",
      logs: "🩺 Logs & Diagnostics",
      history: "🕒 History & Timeline",
      search: `🔍 Search: ${state.searchQuery}`,
      folder: `📁 ${state.pathSegs.length ? state.pathSegs[state.pathSegs.length - 1] : drives[state.driveIdx]?.[0] || ""}`,
    };
    document.getElementById("tabTitle").textContent = titleMap[state.mode];

    renderSidebar();
    renderBreadcrumbs();

    if (state.mode === "home") renderHome();
    else if (state.mode === "logs") renderLogs();
    else if (state.mode === "history") renderHistory();
    else if (state.mode === "search") {
      const items = sortItems(state.searchResults.map(h => ({ ...h, type: getExt(h.name) ? `${getExt(h.name).slice(1).toUpperCase()} File` : "File" })));
      renderItems(items);
      document.getElementById("statusCount").textContent = `${items.length}/${state.searchTotal.toLocaleString()} kết quả (${state.searchMs} ms)`;
      document.getElementById("statusRight").textContent = state.selected ? state.selected.path : "";
    } else {
      const node = getNode(state.driveIdx, state.pathSegs);
      if (!node) { navigateHome(false); return; }
      const rawItems = [
        ...node[4].map(d => ({ name: d[0], isDir: true, size: d[1], mtime: d[2], type: `File folder (${d[3].toLocaleString()})`, path: fullPath(state.driveIdx, [...state.pathSegs, d[0]]), driveIdx: state.driveIdx, segs: [...state.pathSegs, d[0]] })),
        ...node[5].map(f => ({ name: f[0], isDir: false, size: f[1], mtime: f[2], type: getExt(f[0]) ? `${getExt(f[0]).slice(1).toUpperCase()} File` : "File", path: fullPath(state.driveIdx, state.pathSegs, f[0]), driveIdx: state.driveIdx, segs: [...state.pathSegs] })),
      ];
      const items = sortItems(rawItems);
      renderItems(items);
      document.getElementById("statusCount").textContent = `${items.length.toLocaleString()} items`;
      document.getElementById("statusRight").textContent = state.selected ? state.selected.path : `${node[3].toLocaleString()} files · ${fmtSize(node[1])}`;
    }
    document.getElementById("statusSelected").textContent = state.selected ? `1 selected (${fmtSize(state.selected.size)})` : "";
  }

  // Events
  document.getElementById("sidebar").addEventListener("click", e => {
    const toggle = e.target.closest("[data-act='toggle']");
    if (toggle) {
      e.stopPropagation();
      const k = toggle.dataset.k;
      if (state.expanded.has(k)) state.expanded.delete(k); else state.expanded.add(k);
      renderSidebar();
      return;
    }
    const row = e.target.closest("[data-act]");
    if (!row) return;
    if (row.dataset.act === "home") navigateHome();
    else if (row.dataset.act === "tree") {
      const p = row.dataset.p ? row.dataset.p.split("\\") : [];
      navigateFolder(Number(row.dataset.d), p);
    }
  });

  document.getElementById("breadcrumbs").addEventListener("click", e => {
    const el = e.target.closest("[data-act]");
    if (!el) return;
    if (el.dataset.act === "home") navigateHome();
    else navigateFolder(Number(el.dataset.d), el.dataset.p ? el.dataset.p.split("\\") : []);
  });

  const contentEl = document.getElementById("content");
  contentEl.addEventListener("click", e => {
    const th = e.target.closest("th[data-sort]");
    if (th) {
      const col = th.dataset.sort;
      if (state.sortCol === col) state.sortAsc = !state.sortAsc; else { state.sortCol = col; state.sortAsc = true; }
      render();
      return;
    }
    const card = e.target.closest(".drive-card[data-act='nav']");
    if (card) { navigateFolder(Number(card.dataset.d), []); return; }
    const row = e.target.closest("[data-idx]");
    if (row && window._curItems) {
      state.selected = window._curItems[Number(row.dataset.idx)];
      render();
    }
  });
  contentEl.addEventListener("dblclick", e => {
    const row = e.target.closest("[data-idx]");
    if (!row || !window._curItems) return;
    const it = window._curItems[Number(row.dataset.idx)];
    if (it.isDir) navigateFolder(it.driveIdx, it.segs);
    else {
      navigator.clipboard?.writeText(it.path).catch(()=>{});
      toast("Đã copy đường dẫn: " + it.path);
    }
  });

  document.getElementById("btnBack").onclick = () => { if (state.histPos > 0) { state.histPos--; const h = state.history[state.histPos]; state.mode = h.mode; state.driveIdx = h.driveIdx; state.pathSegs = [...h.pathSegs]; state.selected = null; render(); } };
  document.getElementById("btnFwd").onclick = () => { if (state.histPos < state.history.length - 1) { state.histPos++; const h = state.history[state.histPos]; state.mode = h.mode; state.driveIdx = h.driveIdx; state.pathSegs = [...h.pathSegs]; state.selected = null; render(); } };
  document.getElementById("btnUp").onclick = () => { if (state.mode === "folder") { if (state.pathSegs.length) navigateFolder(state.driveIdx, state.pathSegs.slice(0, -1)); else navigateHome(); } };
  document.getElementById("btnCopy").onclick = () => { if (!state.selected) return; navigator.clipboard?.writeText(state.selected.path).catch(()=>{}); toast("Đã copy: " + state.selected.path); };
  document.getElementById("btnOpenParent").onclick = () => { if (state.selected && state.mode === "search") { document.getElementById("searchInput").value = ""; navigateFolder(state.selected.driveIdx, state.selected.segs); } };
  document.getElementById("btnViewDetails").onclick = () => { state.view = "details"; render(); };
  document.getElementById("btnViewIcons").onclick = () => { state.view = "icons"; render(); };
  document.getElementById("btnHistory").onclick = () => { if (state.mode === "history") navigateHome(); else navigateHistory(); };
  document.getElementById("btnLogs").onclick = () => { if (state.mode === "logs") navigateHome(); else navigateLogs(); };
  document.getElementById("btnTheme").onclick = () => {
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    if (dark) { document.documentElement.removeAttribute("data-theme"); document.getElementById("btnTheme").textContent = "🌙 Dark"; }
    else { document.documentElement.setAttribute("data-theme", "dark"); document.getElementById("btnTheme").textContent = "☀️ Light"; }
  };

  let searchTimer;
  document.getElementById("searchInput").addEventListener("input", e => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => runSearch(e.target.value), 180);
  });
  document.getElementById("searchClear").onclick = () => { document.getElementById("searchInput").value = ""; runSearch(""); };

  render();
})();
</script>
</body>
</html>
"""


def build_html_viewer(cfg: ScannerConfig) -> ViewerBuildResult:
    """Build viewer/tree_data.js and viewer/index.html from exported CSV indexes & logs."""
    VIEWER_DIR.mkdir(parents=True, exist_ok=True)
    index_dir = cfg.output_repo_path / "index"

    compact_drives: List[List[Any]] = []
    total_files = 0
    if index_dir.exists():
        for csv_path in sorted(index_dir.glob("*_index.csv")):
            drive_letter = csv_path.stem.split("_")[0].upper()
            tree = _build_drive_tree(csv_path, drive_letter)
            total_files += tree["fc"]
            compact_drives.append(_compact_node(tree))

    today_name = f"{datetime.now().strftime('%Y-%m-%d')}.log"
    diagnostics = run_diagnostics(cfg)
    history_payload = build_history_payload(cfg)
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "drives": compact_drives,
        "diagnostics": diagnostics,
        "history": history_payload,
        "today_log_name": today_name,
        "today_log": tail_file(LOGS_DIR / today_name, 150),
        "errors_log": tail_file(ERRORS_LOG_FILE, 150),
    }

    data_path = VIEWER_DIR / "tree_data.js"
    data_text = "window.DRIVE_MAP_DATA = " + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    ) + ";\n"
    data_path.write_text(data_text, encoding="utf-8")

    html_path = VIEWER_DIR / "index.html"
    html_path.write_text(_HTML_TEMPLATE, encoding="utf-8")

    return ViewerBuildResult(
        html_path=html_path,
        data_path=data_path,
        total_files=total_files,
        data_size_mb=data_path.stat().st_size / (1024 * 1024),
        diagnostics=diagnostics,
    )
