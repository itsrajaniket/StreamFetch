@echo off
title Build StreamFetch EXE
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo .venv not found. Creating...
    python -m venv .venv
    .venv\Scripts\pip install -r requirements-dev.txt
)
echo Building StreamFetch Windows executable...
.venv\Scripts\pyinstaller --noconfirm --clean --windowed --name "StreamFetch" ^
    --collect-all customtkinter ^
    --collect-submodules yt_dlp ^
    --hidden-import=PIL._tkinter_finder ^
    main.py
echo.
echo Build complete! Output folder: dist\StreamFetch\StreamFetch.exe
pause
