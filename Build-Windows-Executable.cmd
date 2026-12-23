@echo off
setlocal
cd /d "%~dp0"
where py.exe >nul 2>&1 || (echo Python launcher is required to build this executable. & pause & exit /b 1)
py -3 -c "import tkinter" || (echo Python Tkinter is required. & pause & exit /b 1)
if not exist ".buildenv\Scripts\python.exe" py -3 -m venv .buildenv || (pause & exit /b 1)
.buildenv\Scripts\python.exe -m PyInstaller --version >nul 2>&1
if errorlevel 1 (
 echo This optional build downloads the official PyInstaller package into a local build environment only.
 choice /M "Install PyInstaller 6.22.3 from PyPI to build the EXE"
 if errorlevel 2 exit /b 1
 .buildenv\Scripts\python.exe -m pip install pyinstaller==6.22.3 || (pause & exit /b 1)
)
.buildenv\Scripts\python.exe -m unittest -q test_portdesk.py test_portdesk_gui.py || (pause & exit /b 1)
.buildenv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --noupx --name Paraibis-Port-Desk portdesk_gui.py || (pause & exit /b 1)
echo Build complete: dist\Paraibis-Port-Desk.exe. Test it before replacing your working launcher.
pause
