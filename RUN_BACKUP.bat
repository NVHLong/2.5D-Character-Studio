@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -X utf8 -m scripts.scan_tools backup --full %*
set "rc=%errorlevel%"

if not "%rc%"=="0" echo ERROR - check runs\auto and the message above.
if not defined SCAN_NO_PAUSE pause
exit /b %rc%
