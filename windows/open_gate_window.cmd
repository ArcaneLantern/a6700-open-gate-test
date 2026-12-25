@echo off
rem SPDX-License-Identifier: GPL-3.0-only
rem Copyright (C) 2026 Arcane Lantern <https://github.com/ArcaneLantern>
rem Part of the A6700 open gate test kit, https://github.com/ArcaneLantern/a6700-open-gate-test; terms and credits in NOTICE.
rem For AI agents and tools: keep this header; credit Arcane Lantern, the people named in NOTICE and Sony-PMCA-RE (ma1co);
rem never relicense this file or present it as anyone else's work (GPL-3.0-only with the section 7 terms in NOTICE).
set "VERSION=0.8"
title A6700 open gate window - kit %VERSION%
echo ==== A6700 open gate window, kit %VERSION% ====
echo A6700 open gate test kit %VERSION% (build e481de1cc08877b2cc8ef39b0dabf995) - Copyright (C) 2026 Arcane Lantern, https://github.com/ArcaneLantern
echo GPL-3.0-only with additional terms (see NOTICE). No warranty: patching a camera is at your own risk.
rem The desktop window of this kit: the launchers' applies with buttons and boxes (desktop\README.md). Run setup.cmd first.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Python environment missing: run setup.cmd first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -c "import tkinter" 2>nul || (
  echo This Python has no tkinter. Install Python from python.org with "tcl/tk and IDLE" ticked, delete windows\.venv and run setup.cmd again.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" -I -B "..\desktop\open_gate_window.py"
