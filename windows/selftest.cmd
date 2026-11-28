@echo off
rem Every offline check of this kit: self-tests, a dry run of every step against a simulated camera, the APK check.
rem READ-ONLY and OFFLINE: needs no camera, sends nothing to any device.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\selftest_all.py"
set rc=%errorlevel%
echo.
pause
exit /b %rc%
