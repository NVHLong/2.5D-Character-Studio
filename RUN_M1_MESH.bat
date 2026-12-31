@echo off
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
".venv\Scripts\python.exe" -X utf8 -m scripts.m1_mesh --view %*
set "rc=%errorlevel%"
if not "%rc%"=="0" echo ERROR - check runs\m1-04 and the message above.
if not defined SCAN_NO_PAUSE pause
exit /b %rc%
