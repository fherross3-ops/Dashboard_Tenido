@echo off
title Pipeline Tenido - Automatizacion Segura
color 0A
echo ============================================================
echo  INICIANDO PROCESO AUTOMATICO TENIDO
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
echo [PASO 2/3] Preparando SOLO la carpeta 'data' para Git...
REM IMPORTANTE: Solo agregamos data/, NUNCA usamos "git add ."
git add data/

echo.
echo [PASO 3/3] Sincronizando y subiendo a GitHub...

REM Verificar si hay cambios reales
git diff --cached --quiet
if errorlevel 1 (
    echo Cambios detectados. Preparando commit...
    
    REM Fecha y hora para el mensaje
    for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /value') do set datetime=%%I
    set commit_msg="Actualizacion automatica Tenido: %datetime:~0,4%-%datetime:~4,2%-%datetime:~6,2% %datetime:~8,2%:%datetime:~10,2%"
    
    git commit -m %commit_msg%
    
    echo.
    echo Sincronizando con GitHub...
    git pull --rebase origin main
    git push origin main
    
    if errorlevel 1 (
        echo.
        echo ERROR: Fallo el push. Revisa tu conexion o token.
    ) else (
        echo.
        echo ============================================================
        echo  EXITO TOTAL! Datos en GitHub y Netlify actualizandose.
        echo ============================================================
    )
) else (
    echo.
    echo No hay cambios nuevos en los CSVs. No se requiere subir nada.
    echo ============================================================
)

echo.
echo Presiona cualquier tecla para salir.
pause >nul