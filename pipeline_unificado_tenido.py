"""
pipeline_unificado_tenido.py - VERSIÓN CORREGIDA
Usa los patrones de extracción probados de los scripts originales.
"""
import os
import re
import csv
import time
import requests
import PyPDF2
import pandas as pd
from datetime import datetime, timedelta
from requests.auth import HTTPBasicAuth
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from pathlib import Path

# ==========================================
# 1. CONFIGURACIÓN
# ==========================================
load_dotenv()
USUARIO = os.getenv('USUARIO')
PASSWORD = os.getenv('PASSWORD')

if not USUARIO or not PASSWORD:
    print("❌ ERROR: Faltan credenciales. Revisa tu archivo .env")
    exit(1)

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
print(f"🚀 PIPELINE UNIFICADO TENIDO (v2 - Patrones corregidos)")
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

def clean_text(text):
    """Limpia y normaliza el texto extraído del PDF"""
    replacements = {
        'Ã': 'A', '©': '', '®': '', '€': '', '': '',
        '\x00': '', '\x09': ' ', '\x0a': ' ', '\x0b': ' ',
        '\x0c': ' ', '\x0d': ' '
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = re.sub(r'\s+', ' ', text)
    return text

def detectar_maquina(texto):
    if re.search(r'TENIDO\s+TREN\s+01', texto, re.IGNORECASE):
        return 'TENIDO TREN 01'
    elif re.search(r'TENIDO\s+TREN\s+02', texto, re.IGNORECASE):
        return 'TENIDO TREN 02'
    return 'TENIDO TREN 02'

def asignar_turno_y_horario(item):
    turnos = {
        1: {'turno': 'Primer Turno', 'inicio': '06:01', 'fin': '14:00'},
        2: {'turno': 'Segundo Turno', 'inicio': '15:20', 'fin': '22:00'},
        3: {'turno': 'Tercer Turno', 'inicio': '22:00', 'fin': '02:45'},
        4: {'turno': 'Tercer Turno', 'inicio': '02:25', 'fin': '05:59'}
    }
    if item in turnos:
        return turnos[item]['turno'], turnos[item]['inicio'], turnos[item]['fin']
    else:
        if item % 3 == 1: return 'Primer Turno', '06:00', '14:00'
        elif item % 3 == 2: return 'Segundo Turno', '14:00', '22:00'
        else: return 'Tercer Turno', '22:00', '06:00'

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
        header_row = None
        for fila in filas:
            if fila.get('class') == ['list']:
                celdas = fila.find_all('td')
                if any(celda.find('span', class_='cabecera') for celda in celdas):
                    header_row = fila
                    break
        
        if not header_row:
            for fila in filas:
                texto = fila.get_text(strip=True)
                if 'ID' in texto and 'Codigo Produccion' in texto:
                    header_row = fila
                    break
        
        if not header_row: return []
        
        celdas_header = header_row.find_all('td')
        columnas = [' '.join(c.get_text(strip=True).split()) for c in celdas_header if c.get_text(strip=True)]
        
        datos = []
        start_index = filas.index(header_row) + 1
        for fila in filas[start_index:]:
            celdas = fila.find_all('td')
            if len(celdas) < 3: continue
            if not celdas[0].get_text(strip=True).isdigit(): continue
            registro = {'fecha': fecha}
            for i, celda in enumerate(celdas):
                if i < len(columnas):
                    registro[columnas[i]] = celda.get_text(strip=True)
            datos.append(registro)
        return datos
    except Exception as e:
        print(f"   ❌ Error CSV {fecha}: {e}")
        return []

# ==========================================
# 4. CONVERSIÓN DE PDFs A CSVs (PATRONES ORIGINALES)
# ==========================================
def extraer_y_guardar_produccion(pdf_path, fecha):
    """Usa el patrón EXACTO de cscript_produccion_pdf.py"""
    filas = []
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() or ''
        
        text = clean_text(text)
        maquina_actual = detectar_maquina(text)
        
        # Buscar sección TENIDO TREN 02
        tren02_pattern = r'TENIDO TREN 02\s+(.*?)(?=Resumen por Maquina|$)'
        tren02_match = re.search(tren02_pattern, text, re.DOTALL)
        if not tren02_match:
            content = text
        else:
            content = tren02_match.group(1)
        
        # Patrón ORIGINAL de cscript_produccion_pdf.py
        pattern = r'(\d{1,2})(\d{6})([A-ZÁÉÍÓÚÑ\s\.,]+?)\s+(INDIGO SOFT|INDIGO|SOFT|FARINA|FARINA RING)\s+(\d{6,7})\s+(\d+)'
        matches = re.findall(pattern, content, re.IGNORECASE)
        
        for match in matches:
            try:
                item = int(match[0])
                codigo = int(match[1])
                nombre_completo = match[2].strip().upper()
                estilo = match[3].strip()
                lote = int(match[4])
                produccion = int(match[5])
                
                # Limpiar nombre
                nombre_completo = re.sub(r'\s+', ' ', nombre_completo)
                if ',' not in nombre_completo:
                    parts = nombre_completo.split()
                    if len(parts) >= 2:
                        nombre_completo = f"{parts[-1].upper()}, {' '.join(parts[:-1]).upper()}"
                
                filas.append({
                    'item': item, 'codigo': codigo, 'persona': nombre_completo,
                    'estilo': estilo, 'lote': lote, 'produccion': produccion,
                    'maquina': maquina_actual
                })
            except:
                continue
        
        # Si no encontró con el patrón principal, intentar patrón simple
        if not filas:
            simple_pattern = r'(\d{1,2})(\d{6})([A-ZÁÉÍÓÚÑ\s\.,]+?)\s+(\d{6,7})\s+(\d+)'
            matches = re.findall(simple_pattern, content)
            for match in matches:
                try:
                    item = int(match[0])
                    codigo = int(match[1])
                    nombre_completo = match[2].strip()
                    lote = int(match[3])
                    produccion = int(match[4])
                    estilo_match = re.search(r'INDIGO SOFT|INDIGO|SOFT|FARINA', nombre_completo, re.IGNORECASE)
                    estilo = estilo_match.group(0).upper() if estilo_match else "INDIGO SOFT"
                    nombre_completo = re.sub(r'INDIGO SOFT|INDIGO|SOFT|FARINA', '', nombre_completo, flags=re.IGNORECASE)
                    nombre_completo = re.sub(r'\s+', ' ', nombre_completo).strip().upper()
                    
                    if ',' not in nombre_completo:
                        parts = nombre_completo.split()
                        if len(parts) >= 2:
                            nombre_completo = f"{parts[-1].upper()}, {' '.join(parts[:-1]).upper()}"
                    
                    filas.append({
                        'item': item, 'codigo': codigo, 'persona': nombre_completo,
                        'estilo': estilo, 'lote': lote, 'produccion': produccion,
                        'maquina': maquina_actual
                    })
                except:
                    continue
        
        # Reordenar por turno (Tercer noche, Primer, Segundo, Tercer día)
        orden_correcto = []
        for target_item in [4, 1, 2, 3]:
            for row in filas:
                if row['item'] == target_item:
                    orden_correcto.append(row)
                    break
        if len(orden_correcto) != len(filas):
            orden_correcto = filas
        
        # Generar CSV
        out = DATA_SALIDA / f'tenido_{fecha}.csv'
        cabecera = ['fecha', '#', 'ID', 'Nº', 'Maquina', 'Hora Inicio', 'Turno', 
                    'Persona', 'Estilo', 'Hilo', 'Lote', 'Lote 2', 'Nº Madeja',
                    'Metros a Teñir', 'Metros Producidos', 'fecha fin', 'fecha fin_hora']
        
        with open(out, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f, quoting=csv.QUOTE_ALL)
            w.writerow(cabecera)
            fecha_dt = datetime.strptime(fecha, "%Y%m%d")
            for idx, r in enumerate(orden_correcto, 1):
                turno, hora_inicio, hora_fin = asignar_turno_y_horario(r['item'])
                if 'Tercer' in turno and hora_fin < hora_inicio:
                    fecha_fin = (fecha_dt + timedelta(days=1)).strftime("%d/%m/%y")
                else:
                    fecha_fin = fecha_dt.strftime("%d/%m/%y")
                w.writerow([
                    fecha, idx, r['codigo'], '507221', r['maquina'], hora_inicio, turno,
                    r['persona'], r['estilo'], '346', r['lote'], '0', '12',
                    '16700', r['produccion'], fecha_fin, hora_fin
                ])
        print(f"  ✅ tenido_{fecha}.csv ({len(filas)} filas)")
    except Exception as e:
        print(f"  ❌ Error procesando {pdf_path.name}: {e}")

def extraer_y_guardar_tiempos(pdf_path, fecha):
    """Usa el patrón EXACTO de tscript_multiple_pdfs.py"""
    resultados = []
    try:
        with open(pdf_path, 'rb') as file:
            pdf_reader = PyPDF2.PdfReader(file)
            text = ""
            for page in pdf_reader.pages:
                text += page.extract_text() or ''
        
        maquina_actual = detectar_maquina(text)
        
        # Buscar sección TENIDO TREN 02
        tren02_pattern = r'TENIDO TREN 02\s+Item\s+Codigo\s+Causa\s+Horas\s+% Tiempo Perdido\s+(.*?)(?=TENIDO TREN 01|Resumen por Causa|$)'
        tren02_match = re.search(tren02_pattern, text, re.DOTALL)
        
        if tren02_match:
            content = tren02_match.group(0)
            content = content.replace('</table>', '').replace('<table>', '')
            
            # Patrón ORIGINAL de tscript_multiple_pdfs.py
            pattern = r'(\d+)\s+(\d+)\s+([A-ZÁÉÍÓÚÑ\s\.,\(\)\-]+?)\s+(\d+[.,]\d+)\s+(\d+[.,]\d+)'
            matches = re.findall(pattern, content)
            
            for match in matches:
                try:
                    resultados.append({
                        'fecha': fecha, 'maquina': maquina_actual,
                        'item': int(match[0]), 'codigo': int(match[1]),
                        'causa': match[2].strip(),
                        'hrs': float(match[3].replace(',', '.')),
                        'porcentaje': float(match[4].replace(',', '.'))
                    })
                except:
                    continue
        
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
    # ==========================================
    # GENERAR MANIFEST (NUEVO)
    # ==========================================
    print("\n" + "="*60)
    print("📝 Generando manifest.json...")
    print("="*60)

    import json
    manifest_path = DATA_SALIDA / "manifest.json"

    CLAVES_MAESTRAS = {
        "comentarios": "comentarios.csv",
        "config": "config.csv",
    }

    manifest = None
    if manifest_path.exists():
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception as e:
            print(f"  ⚠️ No se pudo leer manifest existente: {e}")

    if manifest is None:
        manifest = {"tenido": []}

    for clave, valor_default in CLAVES_MAESTRAS.items():
        if clave not in manifest or not manifest[clave]:
            manifest[clave] = valor_default
            print(f"  📝 {clave} restaurado a {valor_default}")

    if "tenido" not in manifest:
        manifest["tenido"] = []

    for csv_file in sorted(DATA_SALIDA.glob("tenido_*.csv")):
        nombre = csv_file.name
        if nombre not in manifest["tenido"]:
            manifest["tenido"].append(nombre)
            print(f"  📝 Agregado: {nombre}")

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"  ✅ manifest.json guardado ({len(manifest['tenido'])} archivos)")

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