@echo off
cd /d "%~dp0"
where py.exe >nul 2>&1
if not errorlevel 1 (
  py -3 "%~dp0portdesk.py"
) else (
  where python.exe >nul 2>&1
  if errorlevel 1 (
    echo Python 3 not found. Install Python 3.10+ through your trusted Windows installation method.
    pause
    exit /b 2
  )
  python "%~dp0portdesk.py"
)
if errorlevel 1 pause
