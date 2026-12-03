@echo off
setlocal
rem Copies the built app to your apps folder and adds Start menu and desktop
rem shortcuts. No administrator rights needed. Run scripts\build.bat first.
cd /d "%~dp0.."
set "APPDIR=%LOCALAPPDATA%\Programs\Conflict Guard"
if not exist "dist\Conflict Guard\Conflict Guard.exe" (
    echo Build the app first with scripts\build.bat
    pause & exit /b 1
)
if exist "%APPDIR%" rmdir /s /q "%APPDIR%"
xcopy "dist\Conflict Guard" "%APPDIR%\" /e /i /q /y >nul || (echo Copy failed. & pause & exit /b 1)
powershell -NoProfile -Command ^
  "$s = New-Object -ComObject WScript.Shell; $exe = Join-Path $env:LOCALAPPDATA 'Programs\Conflict Guard\Conflict Guard.exe';" ^
  "foreach ($p in @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))) {" ^
  "  $l = $s.CreateShortcut((Join-Path $p 'Conflict Guard.lnk')); $l.TargetPath = $exe; $l.WorkingDirectory = Split-Path $exe;" ^
  "  $l.IconLocation = $exe + ',0'; $l.Description = 'Conflict Guard'; $l.Save() }"
echo Installed. Conflict Guard is on your desktop and in the Start menu.
start "" "%APPDIR%\Conflict Guard.exe"
timeout /t 4 >nul
