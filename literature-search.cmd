@echo off
setlocal
title Literature Search
rem Runs src\interface\server.py in this window; closing the application's window stops it.
set "PY=%BIB_PYTHON%"
if not defined PY where python >nul 2>&1 && set "PY=python"
if not defined PY where py >nul 2>&1 && set "PY=py"
if not defined PY (
  echo Python was not found on this computer.
  pause
  exit /b 1
)
"%PY%" -c "import sqlite3, sys; sys.exit(sys.version_info < (3, 11) or sqlite3.sqlite_version_info < (3, 43))" || (
  echo Literature Search needs Python 3.11 with SQLite 3.43, or later.
  pause
  exit /b 1
)
where pdftotext >nul 2>&1 || (
  echo Poppler was not found on this computer: pdftotext, pdfinfo and pdftoppm must be in the PATH.
  pause
  exit /b 1
)
cd /d "%~dp0"
"%PY%" -X utf8 -B "%~dp0src\interface\server.py" %*
if errorlevel 1 pause
endlocal
