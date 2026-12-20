@echo off
setlocal
cd /d "%~dp0"
chcp 65001 > nul

if not exist "venv\Scripts\python.exe" (
    echo Preparando o QualliMetrics para este computador...
    call "Preparar_Windows.bat"
    if errorlevel 1 exit /b 1
)

"venv\Scripts\python.exe" Launch.py
if errorlevel 1 pause
