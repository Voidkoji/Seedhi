@echo off
setlocal
cd /d "%~dp0"
title Seedhi
where py.exe >nul 2>nul
if not errorlevel 1 goto use_py
where python.exe >nul 2>nul
if not errorlevel 1 goto use_python
echo Python 3.11 or newer is needed. Install it from python.org, then reopen this file.
pause
exit /b 1
:use_py
py.exe -3 -I backend\main.py --open
goto finished
:use_python
python.exe -I backend\main.py --open
:finished
if errorlevel 1 pause
