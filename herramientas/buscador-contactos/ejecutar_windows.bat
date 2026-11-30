@echo off
chcp 65001 >nul
title Pentagono - Buscador de contactos
cd /d "%~dp0"
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% --version >nul 2>nul || (
  echo No encontre Python en esta computadora.
  echo Instalelo desde https://www.python.org/downloads/ y marque "Add Python to PATH".
  pause & exit /b 1
)
:menu
echo.
echo  ===== Pentagono - Buscador de contactos =====
echo   1. Revisar los sitios de semillas.csv
echo   2. Buscar oficinas en el mapa (OpenStreetMap)
echo   3. Unir todos los CSV en base_final.csv
echo   4. Salir
set /p op=Elija una opcion (1-4): 
if "%op%"=="1" %PY% pentagono_contactos.py web --semillas semillas.csv --salida contactos_web.csv & goto menu
if "%op%"=="2" goto mapa
if "%op%"=="3" %PY% pentagono_contactos.py unir contactos_*.csv --salida base_final.csv & goto menu
if "%op%"=="4" exit /b 0
goto menu
:mapa
set /p ciudad=Ciudad (por ejemplo Valparaiso, Concepcion, Guayaquil, Manta): 
set /p pais=Pais (CL o EC): 
%PY% pentagono_contactos.py mapa --ciudad "%ciudad%" --pais %pais% --salida "contactos_mapa_%ciudad%.csv"
goto menu
