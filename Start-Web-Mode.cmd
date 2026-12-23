@echo off
cd /d "%~dp0"
py -3 portdesk_web.py %*
if errorlevel 1 pause
