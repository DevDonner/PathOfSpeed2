@echo off
rem PathOfSpeed2 launcher: installs requirements on first run, then starts the overlay.
cd /d "%~dp0"
python -c "import PySide6, yaml" 2>nul || python -m pip install -r requirements.txt
python -m overlay %*
if errorlevel 1 pause
