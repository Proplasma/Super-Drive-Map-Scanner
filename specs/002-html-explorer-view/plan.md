# Implementation Plan: Windows File Explorer HTML Viewer

- **Module**: `src/drive_map/html_viewer.py`
  - Reads `output_repo/index/*_index.csv` (or in-memory scan results), `logs/last_status.json`, today's `logs/YYYY-MM-DD.log`, `logs/errors.log`, and runs lightweight diagnostics (CSV size warning, pending git changes/unpushed commits check).
  - Serializes a compact nested array tree into `viewer/tree_data.js` (`window.DRIVE_MAP_DATA = ...`) — zero CORS issues under `file://`.
  - Writes standalone `viewer/index.html` mimicking Windows 11 File Explorer (Fluent light/dark themes, SVG icons, command bar, breadcrumb bar, left collapsible tree, sortable Details/Icons pane, live global search, copy path, Logs & Diagnostics drawer).
- **Integration**:
  - `cli.py`: Auto-generate `viewer/` after scan pipeline; add menu item `7. Mở giao diện HTML File Explorer`; add `--html` and `--html-only` flags.
  - `OpenExplorer.bat`: Generates `viewer/` if missing and launches `viewer/index.html` in the default browser.
  - `.gitignore`: Add `viewer/`.
