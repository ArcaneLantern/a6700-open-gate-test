@echo off
rem Creates windows\.venv with the two packages the launchers need (pyusb, pycryptodomex). Needs Python 3.10 or later (py launcher).
cd /d "%~dp0"
py -3 -m venv --clear .venv || (rmdir /s /q .venv 2>nul & echo Python 3 not found: install it from python.org, with the py launcher. & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --require-hashes --only-binary=:all: -r requirements.txt || (rmdir /s /q .venv & echo Installing the packages failed: windows\.venv was removed, nothing else was changed. & pause & exit /b 1)
echo.
echo Done. Also needed once: the libusb-win32 driver for the camera (Zadig), see README.md.
pause
