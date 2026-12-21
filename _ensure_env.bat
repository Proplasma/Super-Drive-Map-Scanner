@echo off
REM Shared environment bootstrapper: creates .venv and installs requirements on first run.
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import rich" >nul 2>nul
    if not errorlevel 1 exit /b 0
)

echo [Setup] Lan chay dau tien - dang tu dong cai dat moi truong Python...

set "SYS_PY="
where python >nul 2>nul
if not errorlevel 1 (
    set "SYS_PY=python"
) else (
    where py >nul 2>nul
    if not errorlevel 1 (
        set "SYS_PY=py -3"
    )
)

if "%SYS_PY%"=="" (
    echo [Loi] Khong tim thay Python 3.9+ tren may.
    echo Hay cai Python tu https://www.python.org/downloads/ (tich chon "Add Python to PATH")
    echo hoac chay: winget install Python.Python.3.11
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [Setup] Dang tao .venv...
    %SYS_PY% -m venv .venv
    if errorlevel 1 (
        echo [Loi] Khong tao duoc .venv.
        exit /b 1
    )
)

echo [Setup] Dang cai dat thu vien tu requirements.txt...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [Loi] Khong cai dat duoc thu vien (kiem tra ket noi mang).
    exit /b 1
)

echo [Setup] Hoan tat cai dat moi truong!
exit /b 0
