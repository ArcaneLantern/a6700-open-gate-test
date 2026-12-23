@echo off
rem A6700 (firmware 2.00): put back the 5.76K state.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
rem Its last step (UC16) looks at one setting that the camera SAVES, which the 5.76K step of kits before 0.7 left at 3, and puts it back to 0 (README, The saved 5.7K setting).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" putback57 %*
echo.
pause
