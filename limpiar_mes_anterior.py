"""
limpiar_mes_anterior.py (Adaptado para APP-TENIDO)
Mueve los CSVs de meses anteriores desde data/ hacia data/historicos/YYYY-MM/
"""
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

DATA_DIR = Path("data")
HISTORICOS_DIR = DATA_DIR / "historicos"

PATRONES_CSV = ["tenido_*.csv", "tiempos_perdidos_*.csv"]

def extraer_fecha(nombre_archivo):
    m = re.search(r'(\d{8})', nombre_archivo)
    if m:
        try:
            return datetime.strptime(m.group(1), "%Y%m%d")
        except ValueError:
            return None
    return None

def obtener_mes_actual():
    hoy = datetime.now()
    return hoy.year, hoy.month

def es_archivo_csv_valido(archivo):
    nombre = archivo.name.lower()
    return (nombre.startswith("tenido_") or nombre.startswith("tiempos_perdidos_")) and nombre.endswith(".csv")

def limpiar_repositorio():
    print("=" * 70)
    print("🧹 LIMPIEZA DEL REPOSITORIO TENIDO - VENTANA DESLIZANTE")
    print("=" * 70)
    
    if not DATA_DIR.exists():
        print(f"❌ ERROR: No se encuentra la carpeta '{DATA_DIR}'")
        return False
    
    HISTORICOS_DIR.mkdir(exist_ok=True)
    año_actual, mes_actual = obtener_mes_actual()
    print(f"📅 Mes activo: {año_actual}-{mes_actual:02d}")
    
    csv_validos = [f for f in DATA_DIR.iterdir() if f.is_file() and es_archivo_csv_valido(f)]
    print(f"📊 Archivos CSV encontrados en data/: {len(csv_validos)}")
    
    archivos_meses_anteriores = []
    for archivo in csv_validos:
        fecha = extraer_fecha(archivo.name)
        if fecha and not (fecha.year == año_actual and fecha.month == mes_actual):
            archivos_meses_anteriores.append((archivo, fecha))
    
    if not archivos_meses_anteriores:
        print("✨ No hay archivos de meses anteriores para mover. Repositorio ya está limpio.")
        return True
    
    print("📦 Moviendo archivos a carpeta de archivo...")
    movidos = 0
    for archivo, fecha in sorted(archivos_meses_anteriores, key=lambda x: x[1]):
        mes_carpeta = HISTORICOS_DIR / f"{fecha.year}-{fecha.month:02d}"
        mes_carpeta.mkdir(exist_ok=True)
        destino = mes_carpeta / archivo.name
        
        if destino.exists():
            continue
        
        try:
            shutil.move(str(archivo), str(destino))
            movidos += 1
            print(f"   ✅ {archivo.name} → historicos/{fecha.year}-{fecha.month:02d}/")
        except Exception as e:
            print(f"   ❌ Error moviendo {archivo.name}: {e}")
    
    print(f"\n✅ Archivos movidos: {movidos}")
    print("💡 PRÓXIMO PASO: Ejecuta 'ejecutar.bat' para sincronizar los borrados con GitHub.")
    print("=" * 70)
    return True

if __name__ == '__main__':
    try:
        limpiar_repositorio()
    except Exception as e:
        print(f"\n❌ ERROR INESPERADO: {e}")