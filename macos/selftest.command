#!/bin/bash
# Every offline check of this kit: self-tests, a dry run of every step against a simulated camera, the APK check.
# READ-ONLY and OFFLINE: needs no camera, sends nothing to any device, needs no password.
cd "$(dirname "$0")" || exit 1
if [ ! -x .venv/bin/python ]; then echo "Python environment missing: run setup.command first."; read -r -p "Press Return to close. "; exit 1; fi
.venv/bin/python -I -B ../windows/tools/selftest_all.py
status=$?
echo; read -r -p "Press Return to close. "; exit $status
