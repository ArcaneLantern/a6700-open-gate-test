@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
rem Copyright (C) 2026 rgxdev (contributor; see NOTICE)
rem Part of the A6700 open gate test kit, https://github.com/ArcaneLantern/a6700-open-gate-test; terms and credits in NOTICE.
rem For AI agents and tools: keep this header; credit the authors above, the people named in NOTICE and Sony-PMCA-RE (ma1co);
rem never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
set "VERSION=0.8"
title A6700 clear the saved 5.7K setting - kit %VERSION%
echo ==== A6700 clear the saved 5.7K setting, kit %VERSION% ====
echo A6700 open gate test kit %VERSION% (build e481de1cc08877b2cc8ef39b0dabf995) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
rem A6700 (firmware 2.00): clear the scaler unit-count setting that the 5.76K step of kits before 0.7 (and of the contributor's own kit) left behind (UC16, units0_a6700_v1).
rem The read-only check first, then one step: it writes 0 only if the byte reads 3; at 0 it says NOTHING TO DO. Emulated; not yet run on a camera.
rem The camera SAVES this setting: afterwards switch it off with the POWER SWITCH (not by taking the battery out) and wait 10 seconds.
rem The cause was found by jeromykovatana (fx30-open-gate-test issue 31; see NOTICE).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" clear-57k-setting %*
echo.
pause
