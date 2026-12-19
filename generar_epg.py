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

TOTAL_HORAS = 14 * 24

lineas = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<tv generator-info-name="EPG-Personal-Auto">'
]

for canal in canales:
    cid = saxutils.escape(canal["id"])
    nombre = saxutils.escape(canal["nombre"])
    lineas.append(f'  <channel id="{cid}">')
    lineas.append(f'    <display-name lang="es">{nombre}</display-name>')
    lineas.append('  </channel>')

for hora_offset in range(TOTAL_HORAS):
    inicio_bloque = inicio_dia + datetime.timedelta(hours=hora_offset)
    fin_bloque = inicio_bloque + datetime.timedelta(hours=1)
    
    str_inicio = inicio_bloque.strftime("%Y%m%d%H%M%S %z")
    str_fin = fin_bloque.strftime("%Y%m%d%H%M%S %z")
    
    for canal in canales:
        cid = saxutils.escape(canal["id"])
        programas = canal["programas"]
        titulo, desc = programas[hora_offset % len(programas)]
        
        titulo_esc = saxutils.escape(titulo)
        desc_esc = saxutils.escape(desc)
        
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

print(f"EPG generada con éxito: {len(canales)} canales por 14 días.")
