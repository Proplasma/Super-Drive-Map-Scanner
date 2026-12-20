# Tasks: Super Drive Map Scanner

- [x] T001 Create project config, `.gitignore`, `requirements.txt`, `plan.md`, `tasks.md`
- [x] T002 Create `.venv` and install `rich`
- [x] T003 Implement `src/drive_map/config.py`, `logger.py`, `lock.py`
- [x] T004 Implement `src/drive_map/scanner.py` (recursive scan, exclusions, symlink/junction skip, error tolerance)
- [x] T005 Implement `src/drive_map/exporter.py` (UTF-8 BOM CSV, smart 500 KB Markdown splitter, `README.md` summary)
- [x] T006 Implement `src/drive_map/search.py` (fast CSV search with keyword & extension filter)
- [x] T007 Implement `src/drive_map/sync.py` (dedicated `output_repo/` git init/commit/push, skip empty commits)
- [x] T008 Implement `src/drive_map/scheduler.py` (Windows Task Scheduler install/status/remove at 21:00 silent)
- [x] T009 Implement `src/drive_map/cli.py` and `main.py` (interactive `rich` menu, progress bars, CLI flags)
- [x] T010 Create `SuperDriveMap.bat`, `QuickSync.bat`, `QuickSearch.bat`, and `README.md`
- [x] T011 Run end-to-end verification (`--scan-only` on `D:\` & `E:\`, search, UTF-8 BOM check, log check)
