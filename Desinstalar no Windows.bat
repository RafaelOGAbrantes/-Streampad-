@echo off
title Streampad - Desinstalar
set "DEST=%LOCALAPPDATA%\Streampad"
set "PID="
if exist "%DEST%\server.pid" set /p PID=<"%DEST%\server.pid"
if defined PID taskkill /PID %PID% /F >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Streampad.vbs" >nul 2>nul
del "%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\IpadRock.vbs" >nul 2>nul
timeout /t 1 >nul
rmdir /s /q "%DEST%"
if exist "%LOCALAPPDATA%\IpadRock" rmdir /s /q "%LOCALAPPDATA%\IpadRock"
echo Streampad removido.
pause
