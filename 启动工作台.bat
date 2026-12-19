@echo off
chcp 65001 >nul
setlocal
set "APP_DIR=%~dp0"
set "PY="

if exist "%APP_DIR%runtime\python\python.exe" set "PY=%APP_DIR%runtime\python\python.exe"
if not defined PY if exist "%APP_DIR%.venv\Scripts\python.exe" set "PY=%APP_DIR%.venv\Scripts\python.exe"
if not defined PY set "PY=python"

if not defined RESEARCH_OPENCODE if exist "%APP_DIR%bin\opencode.exe" set "RESEARCH_OPENCODE=%APP_DIR%bin\opencode.exe"

cd /d "%APP_DIR%"
"%PY%" "%APP_DIR%scripts\desktop.py" %*
endlocal
