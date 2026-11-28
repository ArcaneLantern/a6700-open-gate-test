@echo off
rem Creates windows\.venv with the two packages the launchers need (pyusb, pycryptodomex). Needs Python 3.10 or later (py launcher).
cd /d "%~dp0"
py -3 -m venv --clear .venv || (echo Python 3 not found: install it from python.org, with the py launcher. & pause & exit /b 1)
".venv\Scripts\python.exe" -m pip install --require-hashes --only-binary=:all: -r requirements.txt || (echo Installing the packages failed: nothing was changed outside windows\.venv. & pause & exit /b 1)
echo.
echo Done. Also needed once: the libusb-win32 driver for the camera (Zadig), see README.md.
pause
