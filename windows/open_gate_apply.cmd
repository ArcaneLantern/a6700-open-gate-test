@echo off
rem A6700 (firmware 2.00): apply the open-gate state: a 3840x2560 file of the 5952x3876 sensor window in XAVC HS 4K and XAVC S 4K (24p, 25p on PAL), MP4 headers at 3840x2560, and the rear screen at 3:2 (five steps after the read-only check, all in ONE USB session). NOT YET RUN ON AN A6700 by this project (a contributed port; its author reports that it works).
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" apply %*
echo.
pause
