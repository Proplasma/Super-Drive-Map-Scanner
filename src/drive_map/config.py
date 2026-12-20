"""Configuration loader and saver for Super Drive Map Scanner."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = PROJECT_ROOT / "config.json"
LOGS_DIR = PROJECT_ROOT / "logs"


@dataclass
class ScannerConfig:
    target_drives: List[str] = field(default_factory=lambda: ["D:\\", "E:\\"])
    exclude_dirs: List[str] = field(
        default_factory=lambda: [
            ".git",
            "node_modules",
            ".venv",
            "__pycache__",
            "$RECYCLE.BIN",
            "System Volume Information",
        ]
    )
    exclude_files: List[str] = field(
        default_factory=lambda: ["desktop.ini", "Thumbs.db", ".DS_Store"]
    )
    skip_symlinks: bool = True
    md_max_kb: int = 500
    log_retention_days: int = 30
    schedule_time: str = "21:00"
    task_name: str = "SuperDriveMapScanner"
    output_repo_dir: str = "output_repo"
    remote_repo_url: str = ""
    max_search_results: int = 50

    @property
    def output_repo_path(self) -> Path:
        p = Path(self.output_repo_dir)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def exclude_dirs_lower(self) -> set[str]:
        return {d.lower() for d in self.exclude_dirs}

    @property
    def exclude_files_lower(self) -> set[str]:
        return {f.lower() for f in self.exclude_files}


def load_config(path: Path = CONFIG_PATH) -> ScannerConfig:
    if not path.exists():
        cfg = ScannerConfig()
        save_config(cfg, path)
        return cfg
    raw = json.loads(path.read_text(encoding="utf-8"))
    valid_fields = ScannerConfig.__dataclass_fields__.keys()
    filtered = {k: v for k, v in raw.items() if k in valid_fields}
    return ScannerConfig(**filtered)


def save_config(cfg: ScannerConfig, path: Path = CONFIG_PATH) -> None:
    path.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
