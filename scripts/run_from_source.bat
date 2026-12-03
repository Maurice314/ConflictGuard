@echo off
rem Runs Conflict Guard straight from the source code (for development).
cd /d "%~dp0.."
set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
set "PYVER="
if not exist "%PY%" (set "PY=py" & set "PYVER=-3.14")
if not exist .venv (
    "%PY%" %PYVER% -m venv .venv || (echo Python 3.14 is needed. & pause & exit /b 1)
    .venv\Scripts\python.exe -m pip install --disable-pip-version-check --quiet -r requirements-dev.txt
)
start "" .venv\Scripts\pythonw.exe -m conflictguard
