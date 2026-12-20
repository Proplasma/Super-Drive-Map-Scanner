"""Windows Task Scheduler management (silent daily run at configured time)."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass

from .config import PROJECT_ROOT, ScannerConfig


@dataclass
class ScheduleResult:
    ok: bool
    message: str


def _run_ps(command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )


def install_task(cfg: ScannerConfig, logger: logging.Logger) -> ScheduleResult:
    pythonw = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        pythonw = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    main_py = PROJECT_ROOT / "main.py"

    # Escape single quotes for PowerShell
    pw_exe = str(pythonw).replace("'", "''")
    pw_main = str(main_py).replace("'", "''")
    pw_cwd = str(PROJECT_ROOT).replace("'", "''")
    pw_name = cfg.task_name.replace("'", "''")
    pw_time = cfg.schedule_time.replace("'", "''")

    ps_script = f"""
$action = New-ScheduledTaskAction -Execute '{pw_exe}' -Argument '"{pw_main}" --silent-sync' -WorkingDirectory '{pw_cwd}'
$trigger = New-ScheduledTaskTrigger -Daily -At '{pw_time}'
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName '{pw_name}' -Action $action -Trigger $trigger -Settings $settings -Description 'Super Drive Map Scanner daily silent sync' -Force | Out-Null
Write-Output 'OK'
"""
    res = _run_ps(ps_script)
    if res.returncode == 0:
        msg = f"Installed scheduled task '{cfg.task_name}' (daily at {cfg.schedule_time}, StartWhenAvailable, silent)."
        logger.info(msg)
        return ScheduleResult(ok=True, message=msg)
    msg = f"Failed to install task '{cfg.task_name}': {res.stderr.strip() or res.stdout.strip()}"
    logger.error(msg)
    return ScheduleResult(ok=False, message=msg)


def get_task_status(cfg: ScannerConfig) -> ScheduleResult:
    pw_name = cfg.task_name.replace("'", "''")
    ps_script = f"""
$t = Get-ScheduledTask -TaskName '{pw_name}' -ErrorAction SilentlyContinue
if (-not $t) {{ Write-Output 'NOT_INSTALLED'; exit 0 }}
$i = Get-ScheduledTaskInfo -TaskName '{pw_name}' -ErrorAction SilentlyContinue
Write-Output ("State=" + $t.State + " | NextRun=" + $i.NextRunTime + " | LastRun=" + $i.LastRunTime + " | LastResult=" + $i.LastTaskResult)
"""
    res = _run_ps(ps_script)
    out = res.stdout.strip()
    if out == "NOT_INSTALLED":
        return ScheduleResult(ok=False, message=f"Task '{cfg.task_name}' chưa được cài đặt.")
    if res.returncode == 0 and out:
        return ScheduleResult(ok=True, message=out)
    return ScheduleResult(
        ok=False,
        message=res.stderr.strip() or "Không kiểm tra được trạng thái Task Scheduler.",
    )


def remove_task(cfg: ScannerConfig, logger: logging.Logger) -> ScheduleResult:
    pw_name = cfg.task_name.replace("'", "''")
    ps_script = f"""
$t = Get-ScheduledTask -TaskName '{pw_name}' -ErrorAction SilentlyContinue
if (-not $t) {{ Write-Output 'NOT_FOUND'; exit 0 }}
Unregister-ScheduledTask -TaskName '{pw_name}' -Confirm:$false
Write-Output 'REMOVED'
"""
    res = _run_ps(ps_script)
    out = res.stdout.strip()
    if out == "REMOVED":
        msg = f"Removed scheduled task '{cfg.task_name}'."
        logger.info(msg)
        return ScheduleResult(ok=True, message=msg)
    if out == "NOT_FOUND":
        return ScheduleResult(ok=True, message=f"Task '{cfg.task_name}' không tồn tại.")
    msg = f"Failed to remove task: {res.stderr.strip() or out}"
    logger.error(msg)
    return ScheduleResult(ok=False, message=msg)
