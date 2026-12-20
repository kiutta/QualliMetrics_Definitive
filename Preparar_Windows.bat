@echo off
setlocal
cd /d "%~dp0"
chcp 65001 > nul

if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=venv\Scripts\python.exe"
    goto install
)

set "PYTHON_EXE="
where py > nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
    if not errorlevel 1 set "PYTHON_EXE=py -3"
)

if not defined PYTHON_EXE (
    for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
        if exist "%%~fD\python.exe" (
            "%%~fD\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
            if not errorlevel 1 set "PYTHON_EXE=%%~fD\python.exe"
        )
    )
)

if not defined PYTHON_EXE (
    for /d %%D in ("%ProgramFiles%\Python3*") do (
        if exist "%%~fD\python.exe" (
            "%%~fD\python.exe" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"
            if not errorlevel 1 set "PYTHON_EXE=%%~fD\python.exe"
        )
    )
)

if not defined PYTHON_EXE (
    where winget > nul 2>&1
    if errorlevel 1 goto no_installer

    echo Python 3.14 não encontrado. Instalando pelo WinGet...
    winget install --id Python.Python.3.14 --exact --scope user --accept-source-agreements --accept-package-agreements
    if errorlevel 1 goto python_install_failed

    set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
    if not exist "%LOCALAPPDATA%\Programs\Python\Python314\python.exe" goto python_path_missing
)

if exist "venv\pyvenv.cfg" (
    echo Removendo ambiente virtual criado em outro sistema operacional...
    rmdir /s /q "venv"
)

if "%PYTHON_EXE%"=="py -3" (
    py -3 -m venv "venv"
) else (
    "%PYTHON_EXE%" -m venv "venv"
)
if errorlevel 1 goto venv_failed
set "PYTHON_EXE=venv\Scripts\python.exe"

:install
"%PYTHON_EXE%" -m pip install --upgrade pip
if errorlevel 1 goto dependencies_failed
"%PYTHON_EXE%" -m pip install -r requirements.txt
if errorlevel 1 goto dependencies_failed

echo.
echo QualliMetrics preparado para Windows.
echo Agora execute Abrir_QualliMetrics.bat.
pause
exit /b 0

:no_installer
echo Python 3.10 ou superior não foi encontrado e o WinGet não está disponível.
echo Instale o Python manualmente em https://www.python.org/downloads/windows/ e execute este arquivo novamente.
pause
exit /b 1

:python_install_failed
echo Não foi possível instalar o Python pelo WinGet. Confira a conexão e tente novamente.
pause
exit /b 1

:python_path_missing
echo O WinGet terminou, mas o executável do Python não foi encontrado no caminho esperado.
echo Feche esta janela, abra outra e execute Preparar_Windows.bat novamente.
pause
exit /b 1

:venv_failed
echo Não foi possível criar o ambiente virtual do QualliMetrics.
pause
exit /b 1

:dependencies_failed
echo Falha ao instalar as dependências. Confira sua conexão com a internet e tente novamente.
pause
exit /b 1
