@echo off
rem Builds a standalone dist\Ultima4SaveEditor.exe (no Python needed to run it).
rem Run this on Windows with Python 3.9+ installed.
setlocal
cd /d "%~dp0.."
py -3 -m pip install --user --upgrade pyinstaller PySide6 || goto fail
py -3 -m PyInstaller --noconfirm --clean --onefile --windowed --name Ultima4SaveEditor u4editor.py || goto fail
echo.
echo Done: dist\Ultima4SaveEditor.exe  - copy it anywhere, e.g. in your save folder (the cloud_saves folder).
pause
exit /b 0
:fail
echo Build failed.
pause
exit /b 1
