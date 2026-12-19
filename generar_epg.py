import json
import gzip
import datetime
from zoneinfo import ZoneInfo
import xml.sax.saxutils as saxutils

with open("canales.json", "r", encoding="utf-8") as f:
    canales = json.load(f)

tz = ZoneInfo("America/Santiago")
ahora = datetime.datetime.now(tz)
inicio_dia = ahora.replace(hour=0, minute=0, second=0, microsecond=0)

TOTAL_DIAS = 14

def a_minutos(hora_str):
    partes = hora_str.split(":")
    return int(partes[0]) * 60 + (int(partes[1]) if len(partes) > 1 else 0)

lineas = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<tv generator-info-name="EPG-Personal-Auto">'
]

# 1. Escribir lista de canales
for canal in canales:
    cid = saxutils.escape(canal["id"])
    nombre = saxutils.escape(canal["nombre"])
    lineas.append(f'  <channel id="{cid}">')
    lineas.append(f'    <display-name lang="es">{nombre}</display-name>')
    lineas.append('  </channel>')

# 2. Generar programación por cada uno de los 14 días
for dia in range(TOTAL_DIAS):
    fecha_base = inicio_dia + datetime.timedelta(days=dia)
    
    for canal in canales:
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
                
                # Convierte horas a minutos (ej: 0.5 -> 30 min, 1 -> 60 min, "unico" -> todo el tramo)
                paso_min = (m_fin - m_ini) if modo_tramo == "unico" else int(round(float(modo_tramo) * 60))
                
                for m in range(m_ini, m_fin, paso_min):
                    fin_sub = min(m + paso_min, m_fin)
                    inicio_bloque = fecha_base + datetime.timedelta(minutes=m)
                    fin_bloque = fecha_base + datetime.timedelta(minutes=fin_sub)
                    
                    str_inicio = inicio_bloque.strftime("%Y%m%d%H%M%S %z")
                    str_fin = fin_bloque.strftime("%Y%m%d%H%M%S %z")
                    
                    lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
                    lineas.append(f'    <title lang="es">{titulo_esc}</title>')
                    lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                    lineas.append('  </programme>')
        else:
            paso_min = (24 * 60) if paso_canal_horas == "unico" else int(round(float(paso_canal_horas) * 60))
            for idx, m in enumerate(range(0, 24 * 60, paso_min)):
                fin_sub = min(m + paso_min, 24 * 60)
                inicio_bloque = fecha_base + datetime.timedelta(minutes=m)
                fin_bloque = fecha_base + datetime.timedelta(minutes=fin_sub)
                
                titulo, desc = programas[idx % len(programas)]
                titulo_esc = saxutils.escape(titulo)
                desc_esc = saxutils.escape(desc)
                
                str_inicio = inicio_bloque.strftime("%Y%m%d%H%M%S %z")
                str_fin = fin_bloque.strftime("%Y%m%d%H%M%S %z")
                
                lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
                lineas.append(f'    <title lang="es">{titulo_esc}</title>')
                lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                lineas.append('  </programme>')

lineas.append('</tv>')
contenido_xml = "\n".join(lineas)

with open("guia.xml", "w", encoding="utf-8") as f:
    f.write(contenido_xml)

with gzip.open("guia.xml.gz", "wt", encoding="utf-8") as f:
    f.write(contenido_xml)

print(f"EPG generada con éxito: {len(canales)} canales por {TOTAL_DIAS} días.")

