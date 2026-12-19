import os
import json
import gzip
import datetime
import urllib.request
from zoneinfo import ZoneInfo
import xml.sax.saxutils as saxutils

tz = ZoneInfo("America/Santiago")
ahora = datetime.datetime.now(tz)
inicio_dia = ahora.replace(hour=0, minute=0, second=0, microsecond=0)

TOTAL_DIAS = 14

def a_minutos(hora_str):
    partes = hora_str.split(":")
    return int(partes[0]) * 60 + (int(partes[1]) if len(partes) > 1 else 0)

# Cargar canales propios
with open("canales.json", "r", encoding="utf-8") as f:
    canales_propios = json.load(f)

# Cargar canales externos (si existe externos.json)
canales_externos = []
if os.path.exists("externos.json"):
    with open("externos.json", "r", encoding="utf-8") as f:
        canales_externos = json.load(f)

lineas = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<tv generator-info-name="EPG-Personal-Auto">'
]

# 1. Escribir lista de todos los canales (propios + externos)
for canal in canales_propios + canales_externos:
    cid = saxutils.escape(canal["id"])
    nombre = saxutils.escape(canal["nombre"])
    lineas.append(f'  <channel id="{cid}">')
    lineas.append(f'    <display-name lang="es">{nombre}</display-name>')
    lineas.append('  </channel>')

# 2. Generar programación para canales propios (14 días)
for dia in range(TOTAL_DIAS):
    fecha_base = inicio_dia + datetime.timedelta(days=dia)
    
    for canal in canales_propios:
        cid = saxutils.escape(canal["id"])
        programas = canal["programas"]
        paso_canal_horas = canal.get("duracion_bloque", 1)
        
        if len(programas[0]) >= 4:
            for item in programas:
                h_inicio_str, h_fin_str, titulo, desc = item[:4]
                modo_tramo = item[4] if len(item) >= 5 else paso_canal_horas
                
                m_ini = a_minutos(h_inicio_str)
                m_fin = a_minutos(h_fin_str)
                if m_fin <= m_ini:
                    m_fin += 24 * 60
                
                titulo_esc = saxutils.escape(titulo)
                desc_esc = saxutils.escape(desc)
                paso_min = (m_fin - m_ini) if modo_tramo == "unico" else int(round(float(modo_tramo) * 60))
                
                for m in range(m_ini, m_fin, paso_min):
                    fin_sub = min(m + paso_min, m_fin)
                    str_inicio = (fecha_base + datetime.timedelta(minutes=m)).strftime("%Y%m%d%H%M%S %z")
                    str_fin = (fecha_base + datetime.timedelta(minutes=fin_sub)).strftime("%Y%m%d%H%M%S %z")
                    
                    lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
                    lineas.append(f'    <title lang="es">{titulo_esc}</title>')
                    lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                    lineas.append('  </programme>')
        else:
            paso_min = (24 * 60) if paso_canal_horas == "unico" else int(round(float(paso_canal_horas) * 60))
            for idx, m in enumerate(range(0, 24 * 60, paso_min)):
                fin_sub = min(m + paso_min, 24 * 60)
                titulo, desc = programas[idx % len(programas)]
                titulo_esc = saxutils.escape(titulo)
                desc_esc = saxutils.escape(desc)
                str_inicio = (fecha_base + datetime.timedelta(minutes=m)).strftime("%Y%m%d%H%M%S %z")
                str_fin = (fecha_base + datetime.timedelta(minutes=fin_sub)).strftime("%Y%m%d%H%M%S %z")
                
                lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
                lineas.append(f'    <title lang="es">{titulo_esc}</title>')
                lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                lineas.append('  </programme>')

# 3. Descargar y convertir programación de canales externos (JSON UTC -> Hora Chile)
for ext in canales_externos:
    cid = saxutils.escape(ext["id"])
    url = ext["url"]
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=20) as resp:
            datos = json.loads(resp.read().decode('utf-8'))
            
        for prog in datos.get("programmes", []):
            # Convertir hora ISO UTC (+00:00) a hora oficial de Chile
            dt_ini = datetime.datetime.fromisoformat(prog["start"]).astimezone(tz)
            dt_fin = datetime.datetime.fromisoformat(prog["stop"]).astimezone(tz)
            
            str_inicio = dt_ini.strftime("%Y%m%d%H%M%S %z")
            str_fin = dt_fin.strftime("%Y%m%d%H%M%S %z")
            
            titulo_esc = saxutils.escape(prog.get("title") or "Sin título")
            lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
            lineas.append(f'    <title lang="es">{titulo_esc}</title>')
            
            if prog.get("subtitle"):
                sub_esc = saxutils.escape(prog["subtitle"])
                lineas.append(f'    <sub-title lang="es">{sub_esc}</sub-title>')
                
            if prog.get("desc"):
                desc_esc = saxutils.escape(prog["desc"])
                lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                
            if prog.get("category"):
                cat_esc = saxutils.escape(prog["category"])
                lineas.append(f'    <category lang="es">{cat_esc}</category>')
                
            if prog.get("icon"):
                icon_esc = saxutils.escape(prog["icon"])
                lineas.append(f'    <icon src="{icon_esc}" />')
                
            lineas.append('  </programme>')
        print(f"OK externo: {ext['nombre']}")
    except Exception as e:
        print(f"Error descargando {ext['nombre']}: {e}")

lineas.append('</tv>')
contenido_xml = "\n".join(lineas)

with open("guia.xml", "w", encoding="utf-8") as f:
    f.write(contenido_xml)

with gzip.open("guia.xml.gz", "wt", encoding="utf-8") as f:
    f.write(contenido_xml)

print("EPG completa generada con éxito.")
