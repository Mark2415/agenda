@echo off
rem The virtual environment lives outside OneDrive so its many files are not synced.
setlocal
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\agenda\venv"
if not exist "%VENV%\Scripts\python.exe" (
    python -m venv "%VENV%" || goto :fail
)
"%VENV%\Scripts\python.exe" -m pip install -q -r requirements.txt || goto :fail
if /i "%~1"=="demo" (
    "%VENV%\Scripts\python.exe" -m database.seed_demo || goto :fail
    pause
)
rem localhost: only this computer can open the app.
"%VENV%\Scripts\python.exe" -m streamlit run app.py --server.address localhost
exit /b
:fail
echo Gagal. Baca pesan error di atas.
pause
exit /b 1
