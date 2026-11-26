@echo off
title Pipeline Tenido - Automatizacion Completa
color 0A
echo ============================================================
echo  INICIANDO PROCESO AUTOMATICO (EXTRACCION + CONVERSION + GIT)
echo ============================================================
echo.

echo [PASO 1/3] Ejecutando extraccion y conversion de datos...
python pipeline_unificado_tenido.py

if errorlevel 1 (
    echo.
    echo ERROR: El script de Python fallo. No se hara el push a Git.
    pause
    exit /b 1
)

echo.
echo [PASO 2/3] Preparando solo la carpeta 'data' para Git...
git add data/

echo.
echo [PASO 3/3] Sincronizando y subiendo a GitHub (Netlify se actualizara)...

git commit -m "Actualizacion automatica %date% %time%"
git pull --rebase origin main
git push origin main

if errorlevel 1 (
    echo.
    echo ERROR: Fallo la sincronizacion. Revisa tu conexion o token de GitHub.
) else (
    echo.
    echo ============================================================
    echo  EXITO TOTAL! Datos en GitHub y Netlify actualizandose.
    echo ============================================================
)

echo.
echo Presiona cualquier tecla para salir.
pause >nul