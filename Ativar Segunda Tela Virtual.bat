@echo off
setlocal EnableDelayedExpansion
title Streampad - Ativar Segunda Tela Virtual no Windows

:: 1. Verifica se ja esta executando como Administrador
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo Solicitando permissao de Administrador...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

cls
echo =====================================================================
echo           Streampad - Ativar Segunda Tela Virtual (Estendida)
echo =====================================================================
echo.
echo Este utilitario ativa um monitor virtual no Windows para que o iPad
echo funcione como uma SEGUNDA TELA estendida real (onde voce pode arrastar
echo janelas e programas do computador para a tela do iPad).
echo.

set "PKG=%LOCALAPPDATA%\Microsoft\WinGet\Packages\VirtualDrivers.Virtual-Display-Driver_Microsoft.Winget.Source_8wekyb3d8bbwe"

:: Se o pacote do winget ainda nao existe, baixa pelo winget
if not exist "%PKG%\Dependencies\devcon.exe" (
    echo Baixando o pacote do driver pelo winget...
    winget install --id=VirtualDrivers.Virtual-Display-Driver -e --accept-source-agreements --accept-package-agreements
)

if not exist "%PKG%\Dependencies\devcon.exe" (
    echo.
    echo AVISO: Nao foi possivel encontrar os arquivos do driver no caminho:
    echo "%PKG%"
    echo Verifique sua conexao com a internet e execute novamente.
    echo.
    pause
    exit /b 1
)

echo [1/4] Configurando a pasta C:\VirtualDisplayDriver...
if not exist "C:\VirtualDisplayDriver" mkdir "C:\VirtualDisplayDriver"

:: Cria o vdd_settings.xml configurado com a resolucao nativa do iPad mini 2 (1024x768)
(
echo ^<?xml version='1.0' encoding='utf-8'?^>
echo ^<vdd_settings^>
echo     ^<monitors^>
echo         ^<count^>1^</count^>
echo     ^</monitors^>
echo     ^<gpu^>
echo         ^<friendlyname^>default^</friendlyname^>
echo     ^</gpu^>
echo     ^<global^>
echo         ^<g_refresh_rate^>60^</g_refresh_rate^>
echo     ^</global^>
echo     ^<resolutions^>
echo         ^<resolution^>
echo             ^<width^>1024^</width^>
echo             ^<height^>768^</height^>
echo             ^<refresh_rate^>60^</refresh_rate^>
echo         ^</resolution^>
echo         ^<resolution^>
echo             ^<width^>1920^</width^>
echo             ^<height^>1080^</height^>
echo             ^<refresh_rate^>60^</refresh_rate^>
echo         ^</resolution^>
echo     ^</resolutions^>
echo     ^<options^>
echo         ^<CustomEdid^>false^</CustomEdid^>
echo         ^<PreventSpoof^>false^</PreventSpoof^>
echo         ^<EdidCeaOverride^>false^</EdidCeaOverride^>
echo         ^<HardwareCursor^>true^</HardwareCursor^>
echo         ^<SDR10bit^>false^</SDR10bit^>
echo         ^<HDRPlus^>false^</HDRPlus^>
echo         ^<logging^>false^</logging^>
echo         ^<debuglogging^>false^</debuglogging^>
echo     ^</options^>
echo ^</vdd_settings^>
) > "C:\VirtualDisplayDriver\vdd_settings.xml"

echo.
echo [2/4] Copiando arquivos do driver...
copy /y "%PKG%\SignedDrivers\x86\VDD\*.*" "C:\VirtualDisplayDriver\" >nul
copy /y "%PKG%\Dependencies\devcon.exe" "C:\VirtualDisplayDriver\" >nul

echo.
echo [3/4] Instalando e registrando o dispositivo no Gerenciador do Windows...
cd /d "C:\VirtualDisplayDriver"
pnputil /add-driver "C:\VirtualDisplayDriver\MttVDD.inf" /install
"C:\VirtualDisplayDriver\devcon.exe" install "C:\VirtualDisplayDriver\MttVDD.inf" Root\MttVDD

echo.
echo [4/4] Verificando status do driver...
"C:\VirtualDisplayDriver\devcon.exe" status Root\MttVDD

echo.
echo Ativando o modo "Estender" no Windows (Win+P)...
powershell -NoProfile -Command "DisplaySwitch.exe /extend" >nul 2>&1

echo Abrindo as Configuracoes de Exibicao do Windows...
start ms-settings:display

echo.
echo =====================================================================
echo           SEGUNDA TELA VIRTUAL CONFIGURADA COM SUCESSO!
echo =====================================================================
echo.
echo 1. O Windows agora reconhece o Monitor 2 (resolucao 1024 x 768).
echo 2. Na janela de Configuracoes que abriu, confirme se as telas estao
echo    em "Estender estas telas".
echo 3. No seu iPad, abra a aba "Tela": ela mostrara a "Tela 2 (Segunda Tela)"!
echo 4. Agora basta arrastar qualquer janela (navegador, Spotify, etc.)
echo    alem da borda do seu monitor: ela aparecera na tela do iPad!
echo =====================================================================
echo.
pause
