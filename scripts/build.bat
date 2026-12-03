@echo off
setlocal
rem ------------------------------------------------------------------
rem  Builds Conflict Guard.exe (and the installer if Inno Setup is installed)
rem  using pinned tools in an isolated virtual environment.
rem  Run from anywhere:  scripts\build.bat
rem ------------------------------------------------------------------
title Building Conflict Guard
cd /d "%~dp0.."

set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
set "PYVER="
if exist "%PY%" goto havepython
where py >nul 2>nul || goto nopython
set "PY=py"
set "PYVER=-3.14"
goto havepython
:nopython
echo Python 3.14 wasn't found. Install it from python.org, then run this again.
pause
exit /b 1
:havepython

rem Deterministic settings so the same source gives the same files.
set PYTHONHASHSEED=0
set SOURCE_DATE_EPOCH=1796256000
set PYTHONDONTWRITEBYTECODE=1

echo [1/6] Creating a clean build environment...
if exist .venv-build rmdir /s /q .venv-build
"%PY%" %PYVER% -m venv .venv-build || goto failed
set "VPY=.venv-build\Scripts\python.exe"

echo [2/6] Installing pinned build tools...
"%VPY%" -m pip install --disable-pip-version-check --quiet -r requirements-build.txt pytest==9.1.1 || goto failed
"%VPY%" -m pip freeze > requirements-lock.txt

echo [3/6] Running the tests...
"%VPY%" -m pytest -q > build_log.txt 2>&1 || (echo Tests failed. See build_log.txt. & goto failed)

echo [4/6] Building Conflict Guard.exe...
"%VPY%" -m PyInstaller --clean --noconfirm --distpath dist --workpath build packaging\conflictguard.spec >> build_log.txt 2>&1 || goto failed

echo [5/6] Building the installer (if Inno Setup is installed)...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" (
    "%ISCC%" /Q packaging\installer.iss >> build_log.txt 2>&1 || goto failed
) else (
    echo      Inno Setup not found: skipping the installer. The app itself is in dist\Conflict Guard.
)

echo [6/6] Writing checksums...
powershell -NoProfile -Command "Get-ChildItem dist -Recurse -File -Include *.exe | Get-FileHash -Algorithm SHA256 | ForEach-Object { $_.Hash.ToLower() + '  ' + (Resolve-Path -Relative $_.Path) } | Set-Content -Encoding ascii SHA256SUMS.txt"

echo.
echo Done.
echo   App:        dist\Conflict Guard\Conflict Guard.exe
if exist dist\installer echo   Installer:  dist\installer
echo   Checksums:  SHA256SUMS.txt
echo   Exact tool versions used: requirements-lock.txt
echo.
echo To install it for yourself without an installer, run scripts\install_local.bat
pause
exit /b 0

:failed
echo.
echo The build failed. Details are in build_log.txt.
pause
exit /b 1
