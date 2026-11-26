"""
pipeline_unificado_tenido.py
Un solo clic para: Extraer de SISGO + Convertir PDFs a CSVs en la carpeta data/
APP-TENIDO
"""
import os
import re
import csv
import time
import requests
import pdfplumber
from datetime import datetime, timedelta
from requests.auth import HTTPBasicAuth
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from pathlib import Path

# ==========================================
# 1. CONFIGURACIÓN Y FECHAS AUTOMÁTICAS
# ==========================================
load_dotenv()
USUARIO = os.getenv('USUARIO')
PASSWORD = os.getenv('PASSWORD')

if not USUARIO or not PASSWORD:
    print("❌ ERROR: Faltan credenciales. Revisa tu archivo .env")
    exit(1)

# Fechas dinámicas: Primer día del mes actual hasta AYER
hoy = datetime.now()
ayer = hoy - timedelta(days=1)
inicio_mes = ayer.replace(day=1)

FECHA_INICIO = inicio_mes.strftime("%Y%m%d")
FECHA_FIN = ayer.strftime("%Y%m%d")

BASE_URL = "http://172.30.1.13/SISGO/produccion"
TENIDO_URL = f"{BASE_URL}/tenido.php"
DATA_RAW = Path("data/raw")
DATA_SALIDA = Path("data")
DATA_SALIDA.mkdir(exist_ok=True)

CARPETA_RAW_ACTUAL = DATA_RAW / f"tenido_completo_{FECHA_INICIO}_{FECHA_FIN}"
CARPETA_RAW_ACTUAL.mkdir(parents=True, exist_ok=True)

auth = HTTPBasicAuth(USUARIO, PASSWORD)
session = requests.Session()

print("="*60)
print(f"🚀 PIPELINE UNIFICADO TENIDO")
print(f"📅 Rango automático: {FECHA_INICIO} al {FECHA_FIN}")
print(f"📁 Destino CSV finales: {DATA_SALIDA.resolve()}")
print("="*60)

# ==========================================
# 2. FUNCIONES AUXILIARES
# ==========================================
def generar_fechas(inicio, fin):
    inicio_dt = datetime.strptime(inicio, "%Y%m%d")
    fin_dt = datetime.strptime(fin, "%Y%m%d")
    fechas = []
    current = inicio_dt
    while current <= fin_dt:
        fechas.append(current.strftime("%Y%m%d"))
        current += timedelta(days=1)
    return fechas

def limpiar(valor):
    return str(valor).replace('\n', ' ').strip() if valor is not None else ''

def detectar_maquina(texto):
    """Detecta si es TREN 01 o TREN 02"""
    if re.search(r'TENIDO\s+TREN\s+01', texto, re.IGNORECASE):
        return 'TENIDO TREN 01'
    elif re.search(r'TENIDO\s+TREN\s+02', texto, re.IGNORECASE):
        return 'TENIDO TREN 02'
    return 'TENIDO TREN 02'  # Por defecto

def asignar_turno_y_horario(item):
    """Asigna turno y horario basado en el Item"""
    turnos = {
        1: {'turno': 'Primer Turno', 'inicio': '06:01', 'fin': '14:00'},
        2: {'turno': 'Segundo Turno', 'inicio': '15:20', 'fin': '22:00'},
        3: {'turno': 'Tercer Turno', 'inicio': '22:00', 'fin': '02:45'},
        4: {'turno': 'Tercer Turno', 'inicio': '02:25', 'fin': '05:59'}
    }
    if item in turnos:
        return turnos[item]['turno'], turnos[item]['inicio'], turnos[item]['fin']
    else:
        if item % 3 == 1:
            return 'Primer Turno', '06:00', '14:00'
        elif item % 3 == 2:
            return 'Segundo Turno', '14:00', '22:00'
        else:
            return 'Tercer Turno', '22:00', '06:00'

# ==========================================
# 3. EXTRACCIÓN DE DATOS DE SISGO
# ==========================================
def descargar_pdf(fecha, tipo_informe):
    urls = {
        'produccion': f"{BASE_URL}/tenido_informe_produccion.php?fecha={fecha}",
        'tiempos_perdidos': f"{BASE_URL}/tenido_informe_tiempos_perdidos.php?fecha={fecha}",
        'inventario': f"{BASE_URL}/tenido_informe_inventario.php?fecha={fecha}"
    }
    try:
        response = session.get(urls[tipo_informe], auth=auth, timeout=30)
        if response.status_code == 200 and response.content[:4] == b'%PDF':
            return response.content
    except:
        pass
    return None

def extraer_tenido_csv(fecha):
    url = f"{TENIDO_URL}?fecha={fecha}"
    try:
        response = session.get(url, auth=auth, timeout=30)
        response.encoding = 'windows-1252'
        if response.status_code != 200: return []
        
        soup = BeautifulSoup(response.text, 'html.parser')
        tabla = soup.find('table', {'bgcolor': '#0066CC'})
        if not tabla: return []
        
        filas = tabla.find_all('tr')
        header_index = -1
        for idx, fila in enumerate(filas):
            if '#' in fila.get_text(strip=True) and 'ID' in fila.get_text(strip=True):
                header_index = idx
                break
        
        if header_index == -1: return []
        
        columnas = [celda.get_text(strip=True) for celda in filas[header_index].find_all('td') if celda.get_text(strip=True)]
        datos = []
        for fila in filas[header_index + 1:]:
            celdas = fila.find_all('td')
            if len(celdas) >= 10 and celdas[0].get_text(strip=True).isdigit():
                registro = {'fecha': fecha}
                for i, nombre in enumerate(columnas):
                    registro[nombre] = celdas[i].get_text(strip=True) if i < len(celdas) else ''
                datos.append(registro)
        return datos
    except Exception as e:
        print(f"   ❌ Error CSV {fecha}: {e}")
        return []

# ==========================================
# 4. CONVERSIÓN DE PDFs A CSVs
# ==========================================
def extraer_y_guardar_produccion(pdf_path, fecha):
    """Extrae datos de producción del PDF y genera CSV"""
    filas = []
    maquina_actual = None
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for pagina in pdf.pages:
                texto = pagina.extract_text() or ''
                maq = detectar_maquina(texto)
                if maq: maquina_actual = maq
                
                for tabla in (pagina.extract_tables() or []):
                    if not tabla or len(tabla) < 2: continue
                    cabecera = ' '.join(limpiar(c).lower() for c in (tabla[0] or []))
                    if 'codigo' not in cabecera: continue
                    
                    for fila in tabla[1:]:
                        if not fila or len(fila) < 8 or not limpiar(fila[0]).isdigit(): continue
                        item = int(limpiar(fila[0]))
                        filas.append({
                            'item': item,
                            'id': limpiar(fila[1]),
                            'persona': limpiar(fila[2]),
                            'estilo': limpiar(fila[3]),
                            'lote': limpiar(fila[5]) if len(fila) > 5 else '',
                            'produccion': limpiar(fila[7]) if len(fila) > 7 else '0',
                            'maquina': maquina_actual or 'TENIDO TREN 02',
                        })
        
        # Generar CSV con formato esperado por el dashboard
        out = DATA_SALIDA / f'tenido_{fecha}.csv'
        cabecera = ['fecha', '#', 'ID', 'Nº', 'Maquina', 'Hora Inicio', 'Turno', 
                    'Persona', 'Estilo', 'Hilo', 'Lote', 'Lote 2', 'Nº Madeja',
                    'Metros a Teñir', 'Metros Producidos', 'fecha fin', 'fecha fin_hora']
        
        with open(out, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, quoting=csv.QUOTE_ALL)
            w.writerow(cabecera)
            
            fecha_dt = datetime.strptime(fecha, "%Y%m%d")
            for idx, r in enumerate(filas, 1):
                turno, hora_inicio, hora_fin = asignar_turno_y_horario(r['item'])
                
                # Calcular fecha fin
                if 'Tercer' in turno and hora_fin < hora_inicio:
                    fecha_fin_dt = fecha_dt + timedelta(days=1)
                    fecha_fin = fecha_fin_dt.strftime("%d/%m/%y")
                else:
                    fecha_fin = fecha_dt.strftime("%d/%m/%y")
                
                w.writerow([
                    fecha, idx, r['id'], '507221', r['maquina'], hora_inicio, turno,
                    r['persona'], r['estilo'], '346', r['lote'], '0', '12',
                    '16700', r['produccion'], fecha_fin, hora_fin
                ])
        
        print(f"  ✅ tenido_{fecha}.csv ({len(filas)} filas)")
    except Exception as e:
        print(f"  ❌ Error procesando {pdf_path.name}: {e}")

def extraer_y_guardar_tiempos(pdf_path, fecha):
    """Extrae tiempos perdidos del PDF y genera CSV"""
    resultados = []
    maquina_actual = None
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for pagina in pdf.pages:
                texto = pagina.extract_text() or ''
                maq = detectar_maquina(texto)
                if maq:
                    maquina_actual = maq
                
                for linea in texto.split('\n'):
                    linea_limpia = linea.strip()
                    maq = detectar_maquina(linea_limpia)
                    if maq: 
                        maquina_actual = maq
                        continue
                    
                    m = re.match(r'^\s*(\d+)\s+(\d+)\s+([A-Za-zÁÉÍÓÚáéíóúñÑüÜ().,\s\-]+?)\s+([\d.,]+)\s+([\d.,]+)\s*$', linea_limpia)
                    if m and maquina_actual:
                        resultados.append({
                            'fecha': fecha, 'maquina': maquina_actual, 'item': m.group(1),
                            'codigo': m.group(2), 'causa': m.group(3).strip(),
                            'hrs': m.group(4).replace(',', '.'), 'porcentaje': m.group(5).replace(',', '.')
                        })
        
        out = DATA_SALIDA / f'tiempos_perdidos_{fecha}.csv'
        with open(out, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['Fecha', 'Maquina', 'Item', 'Codigo', 'Causa', 'Horas', '% Tiempo Perdido'])
            for r in resultados:
                w.writerow([r['fecha'], r['maquina'], r['item'], r['codigo'], r['causa'], r['hrs'], r['porcentaje']])
        print(f"  ✅ tiempos_perdidos_{fecha}.csv ({len(resultados)} filas)")
    except Exception as e:
        print(f"  ❌ Error procesando {pdf_path.name}: {e}")

# ==========================================
# 5. EJECUCIÓN DEL PIPELINE
# ==========================================
def main():
    print("\n📥 PASO 1: Descargando datos de SISGO...")
    fechas = generar_fechas(FECHA_INICIO, FECHA_FIN)
    
    print("  • Descargando CSV crudo consolidado...")
    todos_datos = []
    for fecha in fechas:
        datos = extraer_tenido_csv(fecha)
        todos_datos.extend(datos)
        time.sleep(0.3)
    
    if todos_datos:
        columnas_csv = ['fecha'] + [col for col in todos_datos[0].keys() if col != 'fecha']
        nombre_csv_crudo = CARPETA_RAW_ACTUAL / f'tenido_{FECHA_INICIO}_{FECHA_FIN}.csv'
        with open(nombre_csv_crudo, 'w', newline='', encoding='utf-8-sig') as archivo:
            writer = csv.DictWriter(archivo, fieldnames=columnas_csv, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(todos_datos)
        print(f"  ✅ CSV crudo guardado en: {nombre_csv_crudo}")

    print("  • Descargando PDFs...")
    informes = ['produccion', 'tiempos_perdidos', 'inventario']
    for tipo in informes:
        carpeta_pdf = CARPETA_RAW_ACTUAL / f"pdfs_{tipo}"
        carpeta_pdf.mkdir(exist_ok=True)
        for fecha in fechas:
            pdf_data = descargar_pdf(fecha, tipo)
            if pdf_data:
                with open(carpeta_pdf / f'{tipo}_{fecha}.pdf', 'wb') as f:
                    f.write(pdf_data)
            time.sleep(0.3)
    print("  ✅ Descarga de PDFs completada.")

    print("\n⚙️ PASO 2: Convirtiendo PDFs a CSVs finales...")
    carpeta_prod = CARPETA_RAW_ACTUAL / "pdfs_produccion"
    for pdf in sorted(carpeta_prod.glob('produccion_*.pdf')):
        fecha = re.search(r'(\d{8})', pdf.name).group(1)
        print(f"  📄 Procesando {pdf.name}...")
        extraer_y_guardar_produccion(pdf, fecha)

    carpeta_tiempos = CARPETA_RAW_ACTUAL / "pdfs_tiempos_perdidos"
    for pdf in sorted(carpeta_tiempos.glob('tiempos_perdidos_*.pdf')):
        fecha = re.search(r'(\d{8})', pdf.name).group(1)
        print(f"  📄 Procesando {pdf.name}...")
        extraer_y_guardar_tiempos(pdf, fecha)

    print("\n" + "="*60)
    print("✨ ¡PROCESO COMPLETADO CON ÉXITO!")
    print(f"📁 Los archivos CSV finales están listos en: {DATA_SALIDA.resolve()}")
    print("="*60)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Proceso interrumpido por el usuario.")
    except Exception as e:
        print(f"\n\n❌ ERROR CRÍTICO: {e}")