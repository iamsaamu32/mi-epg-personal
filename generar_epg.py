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
        # Por defecto divide en 1 hora, salvo que el canal indique otro valor (ej: 6)
        paso = canal.get("duracion_bloque", 1)
        
        # Modo 1: Franjas horarias reales ["00:00", "06:00", "Título", "Desc"]
        if len(programas[0]) == 4:
            for h_inicio_str, h_fin_str, titulo, desc in programas:
                h_ini = int(h_inicio_str.split(":")[0])
                h_fin = int(h_fin_str.split(":")[0])
                if h_fin <= h_ini:
                    h_fin += 24
                
                titulo_esc = saxutils.escape(titulo)
                desc_esc = saxutils.escape(desc)
                
                for h in range(h_ini, h_fin, paso):
                    fin_sub = min(h + paso, h_fin)
                    inicio_bloque = fecha_base + datetime.timedelta(hours=h)
                    fin_bloque = fecha_base + datetime.timedelta(hours=fin_sub)
                    
                    str_inicio = inicio_bloque.strftime("%Y%m%d%H%M%S %z")
                    str_fin = fin_bloque.strftime("%Y%m%d%H%M%S %z")
                    
                    lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
                    lineas.append(f'    <title lang="es">{titulo_esc}</title>')
                    lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                    lineas.append('  </programme>')
        else:
            # Modo 2: Rotación circular simple cada 'paso' horas
            for idx, h in enumerate(range(0, 24, paso)):
                fin_sub = min(h + paso, 24)
                inicio_bloque = fecha_base + datetime.timedelta(hours=h)
                fin_bloque = fecha_base + datetime.timedelta(hours=fin_sub)
                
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

