@echo off
cd /d "%~dp0"
where pyw.exe >nul 2>&1
if not errorlevel 1 (start "" pyw.exe -3 "%~dp0portdesk_gui.py" & exit /b)
py -3 "%~dp0portdesk_gui.py"
if errorlevel 1 pause
