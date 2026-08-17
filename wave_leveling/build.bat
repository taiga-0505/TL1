@echo off
REM ========================================================
REM  Naminarashi - build launcher
REM ========================================================
REM  NOTE: This file is intentionally ASCII-only.
REM        cmd.exe reads .bat files using the console codepage
REM        (CP932 on Japanese Windows), so UTF-8 comments would
REM        be garbled and executed as commands.
REM ========================================================
REM  Windows blocks .ps1 execution by default. This wrapper calls
REM  build_installer.ps1 with -ExecutionPolicy Bypass.
REM  The system-wide policy is NOT changed - only this invocation.
REM
REM  Usage:
REM      build.bat                  full build (exe + installer)
REM      build.bat -ExeOnly         build exe only
REM      build.bat -Clean           wipe build/dist first
REM      build.bat -Version 1.2.0   set version number
REM      build.bat -SkipDeps        skip pip install
REM
REM  See installer\README.md for the full documentation.
REM ========================================================
setlocal
pushd "%~dp0"

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_installer.ps1" %*
set EXITCODE=%ERRORLEVEL%

popd

if not "%EXITCODE%"=="0" (
    echo.
    echo [FAILED] Build stopped. See the messages above.
)

echo.
pause
exit /b %EXITCODE%
