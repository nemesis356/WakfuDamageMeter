@echo off
cd /d "%~dp0"
title Forja - Wakfu Damage Meter

:: Verifica arquivos obrigatorios antes de iniciar
if not exist "Wakfu Damage Meter.py" (
    echo [ERRO] Arquivo "Wakfu Damage Meter.py" nao encontrado nesta pasta.
    pause
    exit /b 1
)
if not exist "modo_monoconta.py" (
    echo [ERRO] Arquivo "modo_monoconta.py" nao encontrado nesta pasta.
    pause
    exit /b 1
)
if not exist "janela_configuracoes.py" (
    echo [ERRO] Arquivo "janela_configuracoes.py" nao encontrado nesta pasta.
    pause
    exit /b 1
)
if not exist "janela_atualizacao.py" (
    echo [ERRO] Arquivo "janela_atualizacao.py" nao encontrado nesta pasta.
    pause
    exit /b 1
)
if not exist "historico_combates.py" (
    echo [ERRO] Arquivo "historico_combates.py" nao encontrado nesta pasta.
    pause
    exit /b 1
)
if not exist "dashboard_combates.py" (
    echo [ERRO] Arquivo "dashboard_combates.py" nao encontrado nesta pasta.
    pause
    exit /b 1
)

:: Extrai automaticamente a versao (APP_VERSION) de dentro do arquivo Python
for /f "tokens=2 delims==" %%I in ('findstr /B "APP_VERSION" "Wakfu Damage Meter.py"') do set "RAW_VER=%%~I"
set "RAW_VER=%RAW_VER: =%"
set "RAW_VER=%RAW_VER:"=%"
set "VERSAO=v%RAW_VER%"

echo ===================================================
echo   FORJA - WAKFU DAMAGE METER (%VERSAO%)
echo ===================================================
echo.

echo [0/3] Limpando versoes antigas na pasta dist...
if exist "dist\Wakfu Damage Meter" rmdir /S /Q "dist\Wakfu Damage Meter"
if exist "dist\Wakfu Damage Meter_*.zip" del /Q "dist\Wakfu Damage Meter_*.zip"

echo [1/3] Forjando o aplicativo executavel...
python -m PyInstaller --noconfirm --clean --onedir --windowed --paths "." --hidden-import modo_monoconta --hidden-import janela_configuracoes --hidden-import janela_atualizacao --hidden-import historico_combates --hidden-import dashboard_combates --hidden-import PIL.ImageFilter --hidden-import PIL.ImageFont --add-data "icone.ico;." --icon="icone.ico" "Wakfu Damage Meter.py"
if errorlevel 1 (
    echo.
    echo [ERRO] Falha na compilacao do PyInstaller. Verifique as mensagens acima.
    pause
    exit /b 1
)

echo.
echo [2/3] Copiando avatares, icones do Modo Monoconta e configuracoes...
if exist "avatares" (
    xcopy /E /I /Y "avatares\*" "dist\Wakfu Damage Meter\avatares\" > NUL
)
if exist "icones_magias" (
    xcopy /E /I /Y "icones_magias\*" "dist\Wakfu Damage Meter\icones_magias\" > NUL
) else (
    echo [AVISO] Pasta "icones_magias" nao encontrada! O Modo Monoconta ficara sem icones locais.
)
if exist "skill_icons.json" (
    copy /Y "skill_icons.json" "dist\Wakfu Damage Meter\" > NUL
) else (
    echo [AVISO] Arquivo "skill_icons.json" nao encontrado! O Modo Monoconta usara o mapa padrao.
)
if exist "icone.ico" (
    copy /Y "icone.ico" "dist\Wakfu Damage Meter\" > NUL
)

echo.
echo [3/3] Compactando a versao final (Wakfu Damage Meter_%VERSAO%.zip)...
powershell -NoProfile -Command "Compress-Archive -Path 'dist\Wakfu Damage Meter' -DestinationPath 'dist\Wakfu Damage Meter_%VERSAO%.zip' -Force"
if errorlevel 1 (
    echo.
    echo [ERRO] Falha ao compactar o arquivo ZIP final.
    pause
    exit /b 1
)

echo.
echo Forja concluida com sucesso! Apenas "Wakfu Damage Meter_%VERSAO%.zip" esta na pasta dist.
pause