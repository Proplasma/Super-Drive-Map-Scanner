"""Interactive rich CMD UI and CLI entrypoint for Super Drive Map Scanner."""

from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from datetime import datetime
from typing import List, Optional

from rich import box
from rich.console import Console
from rich.markup import escape as rich_escape
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)
from rich.prompt import Prompt
from rich.table import Table

from . import __version__
from .config import CONFIG_PATH, LOGS_DIR, ScannerConfig, load_config, save_config
from .exporter import export_all
from .history import search_history
from .html_viewer import build_html_viewer, run_diagnostics
from .lock import ScanLockError, acquire_lock
from .logger import (
    ERRORS_LOG_FILE,
    load_last_status,
    save_last_status,
    setup_logger,
    tail_file,
)
from .scanner import DriveScanResult, format_size, scan_drive
from .scheduler import get_task_status, install_task, remove_task
from .search import search_indexes
from .sync import SyncResult, sync_output_repo

console = Console()


def _configure_utf8_console() -> None:
    if sys.stdout and hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if sys.stderr and hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def run_scan_pipeline(
    cfg: ScannerConfig,
    do_sync: bool = True,
    silent: bool = False,
) -> int:
    """Execute scan -> export -> optional git sync with locking and logging."""
    mode = "scheduled" if silent else "interactive"
    logger = setup_logger(retention_days=cfg.log_retention_days, mode=mode)
    started_at = datetime.now()
    logger.info(
        "Pipeline started (do_sync=%s, drives=%s)", do_sync, ", ".join(cfg.target_drives)
    )

    try:
        with acquire_lock():
            results: List[DriveScanResult] = []
            if silent:
                for drv in cfg.target_drives:
                    results.append(scan_drive(drv, cfg, logger))
                summary = export_all(results, cfg)
                logger.info(
                    "Exported %d map files and %d CSV index files.",
                    summary.map_files_count,
                    len(summary.index_files),
                )
                sync_res: Optional[SyncResult] = None
                if do_sync:
                    sync_res = sync_output_repo(cfg, results, logger)
                try:
                    vb = build_html_viewer(cfg)
                    logger.info("Updated HTML Explorer (%d files, %.2f MB).", vb.total_files, vb.data_size_mb)
                except Exception as exc:
                    logger.warning("Failed to update HTML Explorer: %s", exc)
            else:
                with Progress(
                    SpinnerColumn(),
                    TextColumn("[bold cyan]{task.description}"),
                    BarColumn(bar_width=28),
                    TextColumn("{task.fields[detail]}"),
                    TimeElapsedColumn(),
                    console=console,
                ) as progress:
                    overall = progress.add_task(
                        "Tiến trình tổng",
                        total=len(cfg.target_drives) + (2 if do_sync else 1),
                        detail="Đang khởi tạo...",
                    )
                    for drv in cfg.target_drives:
                        drv_label = drv.rstrip("\\")
                        drv_task = progress.add_task(
                            f"Quét {drv_label}",
                            total=None,
                            detail="0 file",
                        )

                        def _cb(
                            letter: str, n_files: int, n_dirs: int, cur_path: str
                        ) -> None:
                            short = cur_path if len(cur_path) <= 38 else "..." + cur_path[-35:]
                            progress.update(
                                drv_task,
                                detail=f"{n_files:,} file · {n_dirs:,} dir · {short}",
                            )

                        res = scan_drive(drv, cfg, logger, on_progress=_cb)
                        results.append(res)
                        if res.available:
                            progress.update(
                                drv_task,
                                total=1,
                                completed=1,
                                detail=f"[green]Xong[/] ({len(res.files):,} file · {format_size(res.total_size)})",
                            )
                        else:
                            progress.update(
                                drv_task,
                                total=1,
                                completed=1,
                                detail="[red]Không truy cập được[/]",
                            )
                        progress.advance(overall)

                    exp_task = progress.add_task(
                        "Xuất Map & CSV", total=None, detail="Đang ghi file..."
                    )
                    summary = export_all(results, cfg)
                    progress.update(
                        exp_task,
                        total=1,
                        completed=1,
                        detail=f"[green]{summary.map_files_count} .md · {len(summary.index_files)} .csv[/]",
                    )
                    progress.advance(overall)
                    logger.info(
                        "Exported %d map files and %d CSV index files.",
                        summary.map_files_count,
                        len(summary.index_files),
                    )

                    sync_res = None
                    if do_sync:
                        sync_task = progress.add_task(
                            "Đồng bộ GitHub", total=None, detail="Đang commit & push..."
                        )
                        sync_res = sync_output_repo(cfg, results, logger)
                        color = (
                            "green"
                            if sync_res.status in ("pushed", "no_changes")
                            else "yellow"
                            if sync_res.status == "no_remote"
                            else "red"
                        )
                        progress.update(
                            sync_task,
                            total=1,
                            completed=1,
                            detail=f"[{color}]{sync_res.status}[/]",
                        )
                        progress.advance(overall)
                    try:
                        vb = build_html_viewer(cfg)
                        logger.info("Updated HTML Explorer (%d files, %.2f MB).", vb.total_files, vb.data_size_mb)
                    except Exception as exc:
                        logger.warning("Failed to update HTML Explorer: %s", exc)
                    progress.update(overall, detail="[green]Hoàn tất![/]")

            duration = (datetime.now() - started_at).total_seconds()
            status_payload = {
                "last_run": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "mode": mode,
                "do_sync": do_sync,
                "duration_sec": round(duration, 2),
                "drives": [
                    {
                        "drive": r.drive,
                        "available": r.available,
                        "files": len(r.files),
                        "dirs": r.dir_count,
                        "size_bytes": r.total_size,
                        "size_human": format_size(r.total_size),
                        "errors": r.error_count,
                    }
                    for r in results
                ],
                "map_files": summary.map_files_count,
                "sync_status": sync_res.status if sync_res else "skipped",
                "sync_message": sync_res.message if sync_res else "Scan-only mode",
            }
            save_last_status(status_payload)
            logger.info("Pipeline completed in %.2fs", duration)

            if not silent:
                _render_scan_summary(results, summary.map_files_count, sync_res, duration)

            if sync_res and sync_res.status == "error":
                return 2
            return 0
    except ScanLockError as exc:
        logger.warning(str(exc))
        if not silent:
            console.print(f"[yellow]⚠ {exc}[/]")
        return 3
    except Exception as exc:
        logger.exception("Unhandled error in pipeline: %s", exc)
        if not silent:
            console.print(f"[red]✖ Lỗi hệ thống: {exc}[/]")
        return 1


def _render_scan_summary(
    results: List[DriveScanResult],
    map_files_count: int,
    sync_res: Optional[SyncResult],
    duration: float,
) -> None:
    table = Table(
        title="Tóm tắt kết quả quét",
        box=box.ROUNDED,
        header_style="bold cyan",
    )
    table.add_column("Ổ đĩa", style="bold")
    table.add_column("Trạng thái")
    table.add_column("Số file", justify="right")
    table.add_column("Thư mục", justify="right")
    table.add_column("Dung lượng", justify="right")
    table.add_column("Lỗi bỏ qua", justify="right")
    table.add_column("Thời gian", justify="right")

    for r in results:
        st = "[green]OK[/]" if r.available else "[red]Lỗi[/]"
        table.add_row(
            r.drive,
            st,
            f"{len(r.files):,}",
            f"{r.dir_count:,}",
            format_size(r.total_size),
            str(r.error_count),
            f"{r.duration_sec:.1f}s",
        )
    console.print(table)
    console.print(
        f"[bold]Tổng file bản đồ:[/] {map_files_count} · [bold]Tổng thời gian:[/] {duration:.1f}s"
    )
    if sync_res:
        color = (
            "green"
            if sync_res.status in ("pushed", "no_changes")
            else "yellow"
            if sync_res.status == "no_remote"
            else "red"
        )
        console.print(f"[bold]Đồng bộ GitHub:[/] [{color}]{sync_res.message}[/]")


def run_search_view(cfg: ScannerConfig, initial_query: Optional[str] = None) -> None:
    if initial_query:
        _display_search(initial_query, cfg)
        return

    console.print(
        Panel(
            "Gõ từ khóa tên file/đường dẫn, lọc đuôi bằng [cyan].pdf[/] hoặc [cyan]ext:.py[/].\n"
            "Nhấn [bold]Enter[/] trên dòng trống để quay lại.",
            title="Tìm kiếm nhanh trong CSV Index",
            border_style="cyan",
        )
    )
    while True:
        query = Prompt.ask("[bold cyan]Từ khóa[/]", default="").strip()
        if not query:
            break
        _display_search(query, cfg)


def _display_search(query: str, cfg: ScannerConfig) -> None:
    hits, total, elapsed = search_indexes(query, cfg)
    if total == 0:
        console.print(
            f"[yellow]Không tìm thấy kết quả cho '{query}' ({elapsed*1000:.0f} ms).[/]"
        )
        return

    table = Table(
        title=f"Kết quả cho '{query}' ({len(hits)}/{total:,} · {elapsed*1000:.0f} ms)",
        box=box.SIMPLE_HEAVY,
        header_style="bold green",
    )
    table.add_column("Ổ", width=3)
    table.add_column("Dung lượng", justify="right", width=11)
    table.add_column("Ngày sửa", width=10)
    table.add_column("Đường dẫn đầy đủ", overflow="fold")

    for h in hits:
        table.add_row(h.drive, format_size(h.size_bytes), h.modified_at[:10], h.path)
    console.print(table)
    if total > len(hits):
        console.print(
            f"[dim]...còn {total - len(hits):,} kết quả khác (tăng max_search_results trong config.json nếu cần).[/]"
        )


def show_status_and_logs(cfg: ScannerConfig) -> None:
    status = load_last_status()
    if status:
        lines = [
            f"[bold]Lần chạy gần nhất:[/] {status.get('last_run', '-')} ({status.get('mode', '-')})",
            f"[bold]Thời lượng:[/] {status.get('duration_sec', '-')}s",
            f"[bold]Trạng thái sync:[/] {status.get('sync_status', '-')} — {status.get('sync_message', '')}",
            f"[bold]Remote repo:[/] {cfg.remote_repo_url or '(chưa cấu hình trong config.json)'}",
            f"[bold]Thư mục output_repo:[/] {cfg.output_repo_path}",
            f"[bold]Số file bản đồ:[/] {status.get('map_files', '-')}",
        ]
        for d in status.get("drives", []):
            lines.append(
                f"  • {d['drive']} — {d['files']:,} file · {d['dirs']:,} dir · {d['size_human']} · lỗi bỏ qua: {d['errors']}"
            )
        console.print(Panel("\n".join(lines), title="Trạng thái hệ thống", border_style="green"))
    else:
        console.print("[yellow]Chưa có dữ liệu lần chạy nào.[/]")

    today_log = LOGS_DIR / f"{datetime.now().strftime('%Y-%m-%d')}.log"
    recent = tail_file(today_log, 12)
    if recent:
        console.print(Panel("\n".join(rich_escape(ln) for ln in recent), title=f"Log hôm nay ({today_log.name})", border_style="cyan"))

    err_recent = tail_file(ERRORS_LOG_FILE, 8)
    if err_recent:
        console.print(Panel("\n".join(rich_escape(ln) for ln in err_recent), title="errors.log gần đây", border_style="yellow"))
    else:
        console.print("[green]Không có cảnh báo/lỗi nào trong errors.log.[/]")

    checks = run_diagnostics(cfg)
    diag_lines = []
    for c in checks:
        icon = "[green]✔[/]" if c["level"] == "ok" else ("[yellow]⚠[/]" if c["level"] == "warn" else "[red]✖[/]")
        diag_lines.append(f"{icon} [bold]{c['title']}[/] — [dim]{c['detail']}[/]")
    console.print(Panel("\n".join(diag_lines), title="Chẩn đoán Scan / Upload", border_style="blue"))


def open_html_explorer(cfg: ScannerConfig, open_browser: bool = True) -> int:
    try:
        index_dir = cfg.output_repo_path / "index"
        if not index_dir.exists() or not any(index_dir.glob("*_index.csv")):
            console.print("[cyan]Chưa có dữ liệu bản đồ — tự động quét lần đầu...[/]")
            run_scan_pipeline(cfg, do_sync=False, silent=False)
        vb = build_html_viewer(cfg)
        console.print(
            f"[green]✔ Đã tạo HTML Explorer:[/] {vb.html_path} "
            f"([bold]{vb.total_files:,}[/] file · [bold]{vb.data_size_mb:.2f} MB[/])"
        )
        if open_browser:
            webbrowser.open(vb.html_path.as_uri())
        return 0
    except Exception as exc:
        console.print(f"[red]✖ Không tạo được HTML Explorer: {exc}[/]")
        return 1


def manage_schedule(cfg: ScannerConfig) -> None:
    logger = setup_logger(retention_days=cfg.log_retention_days, mode="interactive")
    st = get_task_status(cfg)
    console.print(
        Panel(
            f"[bold]Task:[/] {cfg.task_name}\n"
            f"[bold]Giờ chạy hàng ngày:[/] {cfg.schedule_time}\n"
            f"[bold]Trạng thái hiện tại:[/] {st.message}",
            title="Quản lý Windows Task Scheduler",
            border_style="magenta",
        )
    )
    choice = Prompt.ask(
        "Chọn thao tác [1] Cài/Cập nhật lịch  [2] Gỡ lịch  [3] Quay lại",
        choices=["1", "2", "3"],
        default="3",
    )
    if choice == "1":
        res = install_task(cfg, logger)
        console.print(f"[{'green' if res.ok else 'red'}]{res.message}[/]")
    elif choice == "2":
        res = remove_task(cfg, logger)
        console.print(f"[{'green' if res.ok else 'red'}]{res.message}[/]")


def configure_remote(cfg: ScannerConfig) -> None:
    cur = cfg.remote_repo_url or "(chưa đặt)"
    console.print(f"[bold]Remote repo hiện tại:[/] {cur}")
    url = Prompt.ask("Nhập URL Private Repo chứa bản đồ (Enter để giữ nguyên)", default="").strip()
    if url:
        cfg.remote_repo_url = url
        save_config(cfg, CONFIG_PATH)
        console.print(f"[green]Đã lưu remote_repo_url vào {CONFIG_PATH.name}.[/]")


def run_history_view(cfg: ScannerConfig, initial_query: Optional[str] = None) -> None:
    query = initial_query if initial_query is not None else Prompt.ask(
        "[bold cyan]Từ khóa lọc lịch sử[/] (Enter để xem tất cả thay đổi gần nhất)", default=""
    )
    snaps, events = search_history(cfg, query=query)
    if not snaps:
        console.print("[yellow]Chưa có mốc đồng bộ nào trong output_repo/.[/]")
        return
    if len(snaps) < 2:
        s = snaps[0]
        console.print(
            Panel(
                f"Mới chỉ có 1 mốc gốc: [bold]{s.date}[/] (`{s.short_hash}`)\n{s.message}\n\n"
                "Từ lần đồng bộ tiếp theo, hệ thống sẽ tự động hiển thị Added / Deleted / Modified / Moved tại đây.",
                title="Lịch sử thay đổi (Timeline)",
                border_style="cyan",
            )
        )
        return
    if not events:
        console.print(f"[yellow]Không tìm thấy thay đổi nào khớp '{query}'.[/]")
        return

    table = Table(
        title=f"Lịch sử thay đổi ({len(events)} sự kiện gần nhất)",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Thời gian", width=16)
    table.add_column("Loại", width=9)
    table.add_column("Đường dẫn (Cũ → Mới)", overflow="fold")
    table.add_column("Dung lượng", justify="right", width=14)
    color_map = {"added": "green", "deleted": "red", "modified": "yellow", "moved": "cyan"}
    for ev in events:
        c = color_map.get(ev.kind, "white")
        p_disp = f"{ev.old_path} → {ev.path}" if ev.kind == "moved" else ev.path
        sz_disp = f"{format_size(ev.old_size_bytes)} → {format_size(ev.size_bytes)}" if ev.kind == "modified" else format_size(ev.size_bytes)
        table.add_row(ev.snapshot_date, f"[{c}]{ev.kind.upper()}[/]", rich_escape(p_disp), sz_disp)
    console.print(table)


def interactive_menu(cfg: ScannerConfig) -> None:
    while True:
        console.print()
        console.print(
            Panel.fit(
                f"[bold cyan]SUPER DRIVE MAP SCANNER[/] [dim]v{__version__}[/]\n"
                f"Ổ quét: [bold]{', '.join(cfg.target_drives)}[/] · "
                f"Lịch: [bold]{cfg.schedule_time}[/] · "
                f"Remote: [bold]{'Đã cấu hình' if cfg.remote_repo_url else 'Chưa cấu hình'}[/]",
                border_style="cyan",
                box=box.DOUBLE,
            )
        )
        console.print("  [bold cyan]1.[/] Quét ổ đĩa & Đồng bộ lên GitHub")
        console.print("  [bold cyan]2.[/] Chỉ Quét & Cập nhật Map local")
        console.print("  [bold cyan]3.[/] Tìm kiếm nhanh file")
        console.print("  [bold cyan]4.[/] Xem Trạng thái & Log hệ thống")
        console.print("  [bold cyan]5.[/] Quản lý lịch tự động (Task Scheduler)")
        console.print("  [bold cyan]6.[/] Cấu hình URL GitHub Private Repo")
        console.print("  [bold cyan]7.[/] Mở giao diện HTML File Explorer (kiểu Windows)")
        console.print("  [bold cyan]8.[/] Xem & Tìm kiếm Lịch sử thay đổi (Timeline)")
        console.print("  [bold cyan]0.[/] Thoát")
        console.print()

        choice = Prompt.ask(
            "Chọn chức năng", choices=["0", "1", "2", "3", "4", "5", "6", "7", "8"], default="1"
        )
        if choice == "0":
            console.print("[dim]Tạm biệt![/]")
            break
        elif choice == "1":
            run_scan_pipeline(cfg, do_sync=True, silent=False)
        elif choice == "2":
            run_scan_pipeline(cfg, do_sync=False, silent=False)
        elif choice == "3":
            run_search_view(cfg)
        elif choice == "4":
            show_status_and_logs(cfg)
        elif choice == "5":
            manage_schedule(cfg)
        elif choice == "6":
            configure_remote(cfg)
        elif choice == "7":
            open_html_explorer(cfg, open_browser=True)
        elif choice == "8":
            run_history_view(cfg)


def main(argv: Optional[List[str]] = None) -> int:
    _configure_utf8_console()
    parser = argparse.ArgumentParser(description="Super Drive Map Scanner")
    parser.add_argument("--sync", action="store_true", help="Scan and sync to GitHub")
    parser.add_argument("--scan-only", action="store_true", help="Scan locally without pushing")
    parser.add_argument("--silent-sync", action="store_true", help="Headless scheduled scan and sync")
    parser.add_argument("--search", type=str, default=None, help="Search query in CSV indexes")
    parser.add_argument("--status", action="store_true", help="Show last status and recent logs")
    parser.add_argument("--schedule-install", action="store_true", help="Install daily scheduled task")
    parser.add_argument("--schedule-status", action="store_true", help="Check scheduled task status")
    parser.add_argument("--schedule-remove", action="store_true", help="Remove scheduled task")
    parser.add_argument("--html", action="store_true", help="Build and open Windows Explorer HTML viewer")
    parser.add_argument("--html-only", action="store_true", help="Build HTML viewer without opening browser")
    parser.add_argument("--history", action="store_true", help="Show recent timeline change history")
    parser.add_argument("--history-search", type=str, default=None, help="Search change history by keyword")
    args = parser.parse_args(argv)

    cfg = load_config()
    if args.silent_sync:
        return run_scan_pipeline(cfg, do_sync=True, silent=True)
    if args.sync:
        return run_scan_pipeline(cfg, do_sync=True, silent=False)
    if args.scan_only:
        return run_scan_pipeline(cfg, do_sync=False, silent=False)
    if args.search is not None:
        run_search_view(cfg, initial_query=args.search if args.search.strip() else None)
        return 0
    if args.status:
        show_status_and_logs(cfg)
        return 0
    if args.schedule_install:
        logger = setup_logger(retention_days=cfg.log_retention_days, mode="cli")
        res = install_task(cfg, logger)
        console.print(res.message)
        return 0 if res.ok else 1
    if args.schedule_status:
        res = get_task_status(cfg)
        console.print(res.message)
        return 0 if res.ok else 1
    if args.schedule_remove:
        logger = setup_logger(retention_days=cfg.log_retention_days, mode="cli")
        res = remove_task(cfg, logger)
        console.print(res.message)
        return 0 if res.ok else 1
    if args.html:
        return open_html_explorer(cfg, open_browser=True)
    if args.html_only:
        return open_html_explorer(cfg, open_browser=False)
    if args.history:
        run_history_view(cfg, initial_query="")
        return 0
    if args.history_search is not None:
        run_history_view(cfg, initial_query=args.history_search)
        return 0

    interactive_menu(cfg)
    return 0
