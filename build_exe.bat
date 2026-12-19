@echo off
rem Sestavi InputShaperTuner.exe (Windows 10/11, potrebuje Python 3.11+ z python.org).
rem Python, venv a docasne soubory sestaveni jsou mimo tuto slozku (LOCALAPPDATA a TEMP),
rem hotove exe se ulozi o slozku vys (vedle slozky app).
setlocal
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set "VENV=%LOCALAPPDATA%\InputShaperTuner\buildenv"
set "WORK=%TEMP%\ist_work"
set "OUT=%~dp0.."
if not exist "%VENV%\Scripts\python.exe" (
  where py >nul 2>nul && (py -3 -m venv "%VENV%") || (python -m venv "%VENV%")
)
if not exist "%VENV%\Scripts\python.exe" goto nopython
call "%VENV%\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name InputShaperTuner ^
  --workpath "%WORK%\build" --specpath "%WORK%" --distpath "%OUT%" ^
  --icon "%~dp0tuner\assets\icon.ico" ^
  --add-data "%~dp0sim_data;sim_data" --add-data "%~dp0tuner\assets;tuner\assets" ^
  --collect-data reportlab --hidden-import serial.tools.list_ports ^
  run_app.py
if errorlevel 1 goto failed
rmdir /s /q "%WORK%" 2>nul
echo.
echo Hotovo: %OUT%\InputShaperTuner.exe
pause
exit /b 0

:nopython
echo Python nenalezen. Nainstaluj ho z https://www.python.org/downloads/ a zaskrtni "Add python.exe to PATH".
pause
exit /b 1

:failed
pause
exit /b 1
