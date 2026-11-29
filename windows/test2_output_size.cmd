@echo off
rem A6700 (firmware 2.00): DIAGNOSTIC 2, NOT A STATE TO SHOOT WITH AND NOT MEANT TO RECORD (for open gate itself run open_gate_apply): diagnostic 1 plus the output size 3840x2560 (L13 + L5 + L16), WITHOUT the encoder step, then one read-only session. Expected, and the correct result: a steady picture, and a recording that STOPS BY ITSELF AFTER ABOUT A SECOND (the encoder is still set for 2,160 rows). A tester's A6700 gave this result on 2026-11-27.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" test2 --movie-check %*
echo.
pause
