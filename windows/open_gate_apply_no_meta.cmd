@echo off
rem A6700 (firmware 2.00): apply the open-gate state with the encoder step without the MP4 header sizes: the files' MP4 headers keep saying 3840x2160.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" apply --no-meta %*
echo.
pause
