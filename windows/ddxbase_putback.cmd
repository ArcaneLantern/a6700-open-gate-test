@echo off
rem A6700 (firmware 2.00): put back ddxcopy_a6700_v1 and ddxbase_a6700_v1 (Z17 unhook 0x8c3c64, Y17 zero cave, E17 unhook 0x8c45e0, D17 zero cave). OFFLINE-EMULATED ONLY — NOT YET RUN ON PHYSICAL HARDWARE.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" ddxbase-putback %*
echo.
pause
