@echo off
title Streampad - Desativar Segunda Tela Virtual
net session >nul 2>&1
if %errorlevel% neq 0 (
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

if exist "C:\VirtualDisplayDriver\devcon.exe" (
    "C:\VirtualDisplayDriver\devcon.exe" remove Root\MttVDD
    echo Segunda tela virtual desativada.
) else (
    echo O driver nao esta instalado.
)
pause
