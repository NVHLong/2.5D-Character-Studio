@echo off
setlocal
cd /d "%~dp0"
set "GODOT_BIN=%GODOT_EXE%"
if not defined GODOT_BIN if exist "D:\Godot_v4.7.2-stable_win64_console.exe" set "GODOT_BIN=D:\Godot_v4.7.2-stable_win64_console.exe"
if not defined GODOT_BIN set "GODOT_BIN=godot"
"%GODOT_BIN%" --path "%~dp0godot" --resolution 1280x720 res://studio/studio.tscn -- --root "%~dp0." %*
set "rc=%errorlevel%"
if not "%rc%"=="0" echo ERROR - Studio exited with code %rc%.
if not defined SCAN_NO_PAUSE pause
exit /b %rc%
