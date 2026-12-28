@echo off
setlocal
cd /d "%~dp0Game" || goto fail
Check-LAN.exe || goto fail
if /i "%~1"=="--check" (
    "..\Official\HiganRTool.exe" --help || goto fail
    exit /b 0
)
if not exist "th09.exe" (
    echo Copy Touhou 9 v1.50a into the Game folder first.
    goto fail
)
set "GAME=%CD%\th09.exe"
cd /d "%~dp0Official" || goto fail
HiganRTool.exe --game "%GAME%" || goto fail
exit /b 0
:fail
echo See README-XP-LAN.txt
if /i not "%~1"=="--check" pause
exit /b 1
