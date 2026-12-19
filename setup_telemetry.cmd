@echo off
rem ==============================================================
rem Telemetría SimplePlanes 2 → Arduino (ejecución desde CMD)
rem --------------------------------------------------------------
rem CONFIGURACIÓN -------------------------------------------------
rem Cambia estos valores sólo si tu entorno es distinto.
rem ==============================================================
set "GAME_ROOT=C:\SteamLibrary\steamapps\common\SimplePlanes 2"
set "MANAGED_DIR=%GAME_ROOT%\SimplePlanes 2_Data\Managed"
set "BUILD_DIR=%GAME_ROOT%\NethLogger"
set "PLUGIN_DST=%GAME_ROOT%\BepInEx\plugins"
set "SERIAL_PORT=COM25"
set "BAUDRATE=115200"

rem --------------------------------------------------------------
rem 1) Verificar que la carpeta Managed exista y contenga UnityEngine.dll
rem --------------------------------------------------------------
if not exist "%MANAGED_DIR%" (
    echo [ERROR] Carpeta Managed no encontrada: "%MANAGED_DIR%"
    exit /b 1
)
if not exist "%MANAGED_DIR%\UnityEngine.dll" (
    echo [ERROR] UnityEngine.dll no está en "%MANAGED_DIR%"
    exit /b 1
)
echo [OK] Managed encontrado.

rem --------------------------------------------------------------
rem 2) Sincronizar BepInEx (copia solo si falta)
rem --------------------------------------------------------------
if not exist "%GAME_ROOT%\BepInEx" (
    xcopy /E /I /Y "%~dp0BepInEx" "%GAME_ROOT%\BepInEx" >nul
    echo [OK] BepInEx copiado.
) else (
    echo [SKIP] BepInEx ya está presente.
)

copy /Y "%~dp0winhttp.dll" "%GAME_ROOT%\winhttp.dll" >nul
copy /Y "%~dp0doorstop_config.ini" "%GAME_ROOT%\doorstop_config.ini" >nul
echo [OK] winhttp.dll y doorstop_config.ini sincronizados.

rem --------------------------------------------------------------
rem 3) Preparar carpeta de compilación
rem --------------------------------------------------------------
if not exist "%BUILD_DIR%" (
    md "%BUILD_DIR%"
    echo [OK] Creada carpeta %BUILD_DIR%
)

copy /Y "%~dp0NethTelemetry.cs" "%BUILD_DIR%\NethTelemetry.cs"
copy /Y "%~dp0bridge.py" "%BUILD_DIR%\bridge.py"
echo [OK] Fuentes copiadas a %BUILD_DIR%

rem --------------------------------------------------------------
rem 4) Compilar el plugin con csc.exe
rem --------------------------------------------------------------
rem Buscar csc.exe (normalmente en C:\Windows\Microsoft.NET\Framework\<versión>\csc.exe)
for /f "delims=" %%P in ('where csc.exe 2^>nul') do set "CSC=%%P"
if "%CSC%"=="" (
    echo [ERROR] csc.exe no encontrado en el PATH. Instala el .NET Framework SDK.
    exit /b 1
)

set "SRC=%BUILD_DIR%\NethTelemetry.cs"
set "OUT=%BUILD_DIR%\NethTelemetry.dll"
set "REFS=%MANAGED_DIR%\UnityEngine.dll;%MANAGED_DIR%\Assembly-CSharp.dll;%GAME_ROOT%\BepInEx\core\BepInEx.dll"

"%CSC%" /target:library /optimize /out:"%OUT%" /reference:"%REFS%" "%SRC%"
if errorlevel 1 (
    echo [ERROR] Compilación falló.
    exit /b 1
)
echo [OK] Plugin compilado.

rem --------------------------------------------------------------
rem 5) Copiar DLL a la carpeta plugins
rem --------------------------------------------------------------
if not exist "%PLUGIN_DST%" md "%PLUGIN_DST%"
copy /Y "%OUT%" "%PLUGIN_DST%\NethTelemetry.dll"
echo [OK] DLL copiada a %PLUGIN_DST%

rem --------------------------------------------------------------
rem 6) Lanzar bridge.py (usa el puerto serie configurado)
rem --------------------------------------------------------------
rem Reemplazar la constante SERIAL_PORT dentro de bridge.py
powershell -NoProfile -Command ^
    "(Get-Content \"%BUILD_DIR%\bridge.py\") -replace 'SERIAL_PORT = \"COM3\"', 'SERIAL_PORT = \"%SERIAL_PORT%\"' | Set-Content \"%BUILD_DIR%\bridge.py\""

rem Ejecutar el bridge en una ventana independiente
start "" python "%BUILD_DIR%\bridge.py"
echo [OK] bridge.py lanzado (cierra su ventana para detenerlo).

rem --------------------------------------------------------------
rem 7) Mensaje final
rem --------------------------------------------------------------
echo.
echo ==============================================================
echo   TODO LISTO
echo   • Plugin NethTelemetry.dll está en %PLUGIN_DST%
echo   • BepInEx está listo en la raíz del juego
echo   • bridge.py escucha UDP 127.0.0.1:5555 y envía a %SERIAL_PORT%
echo   • Sube el sketch NethTelemetry.ino a tu Arduino Pro Micro
echo ==============================================================
pause