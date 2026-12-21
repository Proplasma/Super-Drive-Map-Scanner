# Implementation Plan: Timeline & Change History

- **New module**: `src/drive_map/history.py`
  - Reads commit history directly from `output_repo/.git` via `git log` and `git show <hash>:index/<csv>` (read-only, never touches working tree).
  - Diff classifier computes exact counts for `added`, `deleted`, `modified`, `moved` (pairing same `(name.lower(), size_bytes)` with `size_bytes > 0`).
  - Exports compact timeline payload embedded in `viewer/tree_data.js` (`DATA.history`).
  - Provides `search_history()` for CLI queries across recent commits.
- **HTML Explorer (`src/drive_map/html_viewer.py`)**:
  - Adds **`🕒 History`** button to command bar.
  - Adds snapshot selector list, filter chips (`All / Added / Deleted / Modified / Moved`), live search box, and copyable path table.
- **CLI (`src/drive_map/cli.py`)**:
  - Adds menu option `8. Lịch sử thay đổi (Timeline / History)`.
  - Adds `--history` and `--history-search <query>` flags.
