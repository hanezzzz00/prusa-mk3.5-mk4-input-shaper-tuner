@echo off
rem Spusti aplikaci ze zdrojaku (bez sestaveni .exe). Python prostredi je mimo tuto slozku (LOCALAPPDATA).
setlocal
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set "VENV=%LOCALAPPDATA%\InputShaperTuner\buildenv"
if not exist "%VENV%\Scripts\python.exe" (
  where py >nul 2>nul && (py -3 -m venv "%VENV%") || (python -m venv "%VENV%")
)
if not exist "%VENV%\Scripts\python.exe" goto nopython
call "%VENV%\Scripts\activate.bat"
python -c "import PySide6, numpy, scipy, matplotlib, reportlab, serial" 2>nul || python -m pip install -r requirements.txt
start "" pythonw run_app.py
exit /b 0

:nopython
echo Python nenalezen. Nainstaluj ho z https://www.python.org/downloads/ a zaskrtni "Add python.exe to PATH".
pause
exit /b 1
