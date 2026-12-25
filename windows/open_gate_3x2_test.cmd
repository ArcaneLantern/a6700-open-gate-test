@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
rem Copyright (C) 2026 rgxdev (contributor; see NOTICE)
rem Part of the A6700 open gate test kit, https://github.com/ArcaneLantern/a6700-open-gate-test; terms and credits in NOTICE.
rem For AI agents and tools: keep this header; credit the authors above, the people named in NOTICE and Sony-PMCA-RE (ma1co);
rem never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
set "VERSION=0.8"
title A6700 open gate 3x2 test - kit %VERSION%
echo ==== A6700 open gate 3x2 test, kit %VERSION% ====
echo A6700 open gate test kit %VERSION% (build e481de1cc08877b2cc8ef39b0dabf995) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
rem A6700 (firmware 2.00): A TEST OF OUR OWN: open_gate_apply with the exact 3:2 sensor window (5952x3968 from row 94) in the place of the contributed one (5952x3876), whose picture is 2.4 percent too tall. Nobody has run this window on an A6700. Cannot be mixed with the other applies. NOT YET RUN ON AN A6700 by this project.
rem WRITES into the camera's memory (not firmware, not settings). A cold boot (battery out for 10 seconds) returns it to stock; the power switch alone does not (seen on an A6700 2.00, see README).
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B "tools\camera_tests\CT6_memory_read_check\a6700_apply.py" apply32 %*
echo.
pause
