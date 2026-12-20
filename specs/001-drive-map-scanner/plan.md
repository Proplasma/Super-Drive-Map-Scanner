# Implementation Plan: Super Drive Map Scanner

**Spec**: [spec.md](file:///D:/01_Projects/Bots_Automation/Window-Local-Tools/Super-Drive-Map-Scanner/specs/001-drive-map-scanner/spec.md)
**Location**: `D:\01_Projects\Bots_Automation\Window-Local-Tools\Super-Drive-Map-Scanner`

## Architecture & Tech Stack
- **Runtime**: Python 3.11 inside dedicated `.venv`
- **UI**: `rich` (interactive CMD menu, live progress bars, colored tables)
- **Scanner**: `os.scandir` recursive traversal with NTFS symlink/junction skip and safe error handling
- **Output (`output_repo/`)**: Separate Git repo containing only `README.md`, `maps/`, and `index/` (CSV `utf-8-sig` with BOM)
- **Markdown Splitting**: Per top-level folder; splits into 2nd-level subfolders when > `500 KB`; chunks `_partN.md` if a 2nd-level folder still exceeds `500 KB`
- **Logging (`logs/`)**: Local-only (`.gitignore`), daily `YYYY-MM-DD.log` + `errors.log` + `last_status.json`, 30-day auto-rotation
- **Locking**: `logs/scanner.lock` prevents overlapping runs
- **Scheduling**: Windows Task Scheduler (`SuperDriveMapScanner`), daily at `21:00`, `StartWhenAvailable`, silent via `pythonw.exe`
- **Launchers**: `SuperDriveMap.bat`, `QuickSync.bat`, `QuickSearch.bat`
