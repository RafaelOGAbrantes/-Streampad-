@echo off
setlocal
title Streampad - Instalador
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 7) else 1)" >nul 2>nul && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(0 if sys.version_info >= (3, 7) else 1)" >nul 2>nul && set "PY=python"
if defined PY goto instalar
echo O Streampad precisa do Python, que nao foi encontrado neste computador.
echo Tentando instalar o Python pelo winget...
echo.
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo Quando a instalacao do Python terminar, feche esta janela e abra este instalador de novo.
echo Se o winget nao funcionar, instale o Python em https://www.python.org/downloads/ marcando "Add python.exe to PATH".
pause
exit /b 1
:instalar
%PY% "%~dp0app\instalar_windows.py"
echo.
pause
