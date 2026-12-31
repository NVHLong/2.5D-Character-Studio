@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -X utf8 -m scripts.validate_m1 --all %*
set "rc=%errorlevel%"
if not "%rc%"=="0" echo ERROR - M1 validation failed; check runs\m1-05 and the message above.
if not defined SCAN_NO_PAUSE pause
exit /b %rc%
