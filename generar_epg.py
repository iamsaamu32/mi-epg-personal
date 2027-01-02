import os
import re
import json
import gzip
import datetime
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
import xml.sax.saxutils as saxutils
from langdetect import detect, LangDetectException
from deep_translator import GoogleTranslator

tz = ZoneInfo("America/Santiago")
ahora = datetime.datetime.now(tz)
inicio_dia = ahora.replace(hour=0, minute=0, second=0, microsecond=0)

TOTAL_DIAS = 14
ARCHIVO_CACHE = "cache_traducciones.json"

# Cargar o inicializar caché de traducciones
cache_trad = {}
if os.path.exists(ARCHIVO_CACHE):
    try:
        with open(ARCHIVO_CACHE, "r", encoding="utf-8") as f:
            cache_trad = json.load(f)
    except Exception:
        cache_trad = {}

traductor = GoogleTranslator(source="auto", target="es")
cache_modificado = False

def traducir_texto(texto, lang_xml=None):
    global cache_modificado
    if not texto or len(texto.strip()) < 4:
        return texto
    texto_limpio = texto.strip()
    if lang_xml and lang_xml.lower().startswith("es"):
        return texto_limpio
    if texto_limpio in cache_trad:
        return cache_trad[texto_limpio]
    try:
        if not lang_xml or not lang_xml.lower().startswith("en"):
            if detect(texto_limpio) == "es":
                return texto_limpio
    except LangDetectException:
        return texto_limpio
    try:
        traducido = traductor.translate(texto_limpio)
        if traducido:
            cache_trad[texto_limpio] = traducido
            cache_modificado = True
            return traducido
    except Exception as e:
        print(f"Aviso traducción omitida: {e}")
    return texto_limpio

def extraer_codigo_episodio(prog_elem):
    for ep in prog_elem.findall("episode-num"):
        sistema = ep.get("system", "")
        valor = (ep.text or "").strip()
        if sistema == "xmltv_ns" and "." in valor:
            partes = valor.split(".")
            temp = int(partes[0]) + 1 if partes[0].isdigit() else None
            episodio = int(partes[1]) + 1 if len(partes) > 1 and partes[1].isdigit() else None
            if temp and episodio:
                return f"T{temp:02d}E{episodio:02d}"
        elif sistema == "onscreen" and valor:
            match = re.search(r"[ST]?(\d+)[Ex](\d+)", valor, re.IGNORECASE)
            if match:
                t, e = int(match.group(1)), int(match.group(2))
                return f"T{t:02d}E{e:02d}"
    return ""

def construir_titulo(titulo, subtitulo="", codigo_ep=""):
    titulo_final = (titulo or "").strip()
    subtitulo = (subtitulo or "").strip()
    codigo_ep = (codigo_ep or "").strip()
    if subtitulo and subtitulo.lower() not in titulo_final.lower():
        titulo_final = f"{titulo_final}: {subtitulo}"
    if codigo_ep:
        titulo_final = f"{titulo_final} • {codigo_ep}"
    return titulo_final

def convertir_fecha_xmltv(fecha_str, tz_forzada=None):
    fecha_str = fecha_str.strip()
    dt_base = datetime.datetime.strptime(fecha_str[:14], "%Y%m%d%H%M%S")
    if tz_forzada:
        dt_origen = dt_base.replace(tzinfo=ZoneInfo(tz_forzada))
    else:
        if len(fecha_str) > 14:
            dt_origen = datetime.datetime.strptime(fecha_str, "%Y%m%d%H%M%S %z")
        else:
            dt_origen = dt_base.replace(tzinfo=datetime.timezone.utc)
    return dt_origen.astimezone(tz).strftime("%Y%m%d%H%M%S %z")

def a_minutos(hora_str):
    partes = hora_str.split(":")
    return int(partes[0]) * 60 + (int(partes[1]) if len(partes) > 1 else 0)

# Cargar canales propios
with open("canales.json", "r", encoding="utf-8") as f:
    canales_propios = json.load(f)

# Cargar canales externos JSON (si existe externos.json)
canales_externos = []
if os.path.exists("externos.json"):
    with open("externos.json", "r", encoding="utf-8") as f:
        canales_externos = json.load(f)

# Cargar fuentes XML/XML.GZ externas (si existe xml_externos.json)
fuentes_xml = []
if os.path.exists("xml_externos.json"):
    with open("xml_externos.json", "r", encoding="utf-8") as f:
        fuentes_xml = json.load(f)

lineas = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<tv generator-info-name="EPG-Personal-Auto">'
]

# 1. Escribir lista de todos los canales (propios + JSON externos + XML externos)
todos_los_canales = []
for c in canales_propios + canales_externos:
    todos_los_canales.append((c["id"], c["nombre"]))

for fuente in fuentes_xml:
    for orig_id, info in fuente.get("canales", {}).items():
        todos_los_canales.append((info["nuevo_id"], info.get("nombre", info["nuevo_id"])))

for cid_raw, nombre_raw in todos_los_canales:
    cid = saxutils.escape(cid_raw)
    nombre = saxutils.escape(nombre_raw)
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
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'es-CL,es;q=0.9,en;q=0.8',
            'Referer': 'https://40mediagroup.com',
            'Origin': 'https://40mediagroup.com'
        }
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=25) as resp:
            datos = json.loads(resp.read().decode('utf-8'))
            
        # Soporta {"programmes": [...]}, {"programs": [...]} o lista directa [...]
        if isinstance(datos, list):
            lista_progs = datos
        else:
            lista_progs = datos.get("programmes") or datos.get("programs") or []
            
        contador = 0
        for prog in lista_progs:
            inicio_raw = prog.get("start")
            fin_raw = prog.get("stop") or prog.get("end")
            if not inicio_raw or not fin_raw:
                continue
                
            # Soporta formato ISO con 'Z' o '+00:00'
            dt_ini = datetime.datetime.fromisoformat(inicio_raw.replace("Z", "+00:00")).astimezone(tz)
            dt_fin = datetime.datetime.fromisoformat(fin_raw.replace("Z", "+00:00")).astimezone(tz)
            
            str_inicio = dt_ini.strftime("%Y%m%d%H%M00 %z")
            str_fin = dt_fin.strftime("%Y%m%d%H%M00 %z")
            
            titulo_esc = saxutils.escape(str(prog.get("title") or prog.get("name") or "Sin título"))
            lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{cid}">')
            lineas.append(f'    <title lang="es">{titulo_esc}</title>')
            
            if prog.get("subtitle"):
                sub_esc = saxutils.escape(str(prog["subtitle"]))
                lineas.append(f'    <sub-title lang="es">{sub_esc}</sub-title>')
                
            if prog.get("desc") or prog.get("description"):
                desc_esc = saxutils.escape(str(prog.get("desc") or prog.get("description")))
                lineas.append(f'    <desc lang="es">{desc_esc}</desc>')
                
            if prog.get("category"):
                cat_esc = saxutils.escape(str(prog["category"]))
                lineas.append(f'    <category lang="es">{cat_esc}</category>')
                
            if prog.get("icon"):
                icon_esc = saxutils.escape(str(prog["icon"]))
                lineas.append(f'    <icon src="{icon_esc}" />')
                
            lineas.append('  </programme>')
            contador += 1
        print(f"OK externo: {ext['nombre']} ({contador} programas agregados)")
    except Exception as e:
        print(f"Error descargando {ext['nombre']}: {e}")

# 4. Descargar y procesar fuentes XML / XML.GZ externas (México, Chile, etc.)
for fuente in fuentes_xml:
    nombre_f = fuente.get("nombre_fuente", "Fuente XML")
    url = fuente["url"]
    tz_forzada = fuente.get("tz_forzada")
    mapa_canales = fuente.get("canales", {})
    
    if not mapa_canales:
        continue

    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=45) as resp:
            contenido_bytes = resp.read()
            
        if contenido_bytes[:2] == b'\x1f\x8b' or url.endswith(".gz"):
            xml_bytes = gzip.decompress(contenido_bytes)
        else:
            xml_bytes = contenido_bytes
            
        root = ET.fromstring(xml_bytes)
        contador = 0
        
        for prog in root.findall("programme"):
            orig_channel = prog.get("channel")
            if orig_channel not in mapa_canales:
                continue
                
            cfg_canal = mapa_canales[orig_channel]
            nuevo_cid = saxutils.escape(cfg_canal["nuevo_id"])
            debe_traducir = cfg_canal.get("traducir", False)
            
            start_raw = prog.get("start")
            stop_raw = prog.get("stop")
            if not start_raw or not stop_raw:
                continue
                
            str_inicio = convertir_fecha_xmltv(start_raw, tz_forzada)
            str_fin = convertir_fecha_xmltv(stop_raw, tz_forzada)
            
            title_el = prog.find("title")
            sub_el = prog.find("sub-title")
            desc_el = prog.find("desc")
            cat_el = prog.find("category")
            
            titulo_txt = (title_el.text or "Sin título") if title_el is not None else "Sin título"
            sub_txt = (sub_el.text or "") if sub_el is not None else ""
            desc_txt = (desc_el.text or "") if desc_el is not None else ""
            cat_txt = (cat_el.text or "") if cat_el is not None else ""
            
            if debe_traducir:
                titulo_txt = traducir_texto(titulo_txt, title_el.get("lang") if title_el is not None else None)
                sub_txt = traducir_texto(sub_txt, sub_el.get("lang") if sub_el is not None else None)
                desc_txt = traducir_texto(desc_txt, desc_el.get("lang") if desc_el is not None else None)
                
            codigo_ep = extraer_codigo_episodio(prog)
            titulo_final = construir_titulo(titulo_txt, sub_txt, codigo_ep)
            
            lineas.append(f'  <programme start="{str_inicio}" stop="{str_fin}" channel="{nuevo_cid}">')
            lineas.append(f'    <title lang="es">{saxutils.escape(titulo_final)}</title>')
            
            if desc_txt:
                lineas.append(f'    <desc lang="es">{saxutils.escape(desc_txt)}</desc>')
            if cat_txt:
                lineas.append(f'    <category lang="es">{saxutils.escape(cat_txt)}</category>')
                
            lineas.append('  </programme>')
            contador += 1
            
        print(f"OK XML externo: {nombre_f} ({contador} programas agregados)")
    except Exception as e:
        print(f"Error procesando fuente XML {nombre_f}: {e}")

lineas.append('</tv>')
contenido_xml = "\n".join(lineas)

with open("guia.xml", "w", encoding="utf-8") as f:
    f.write(contenido_xml)

with gzip.open("guia.xml.gz", "wt", encoding="utf-8") as f:
    f.write(contenido_xml)

if cache_modificado:
    with open(ARCHIVO_CACHE, "w", encoding="utf-8") as f:
        json.dump(cache_trad, f, ensure_ascii=False, indent=2)

print("EPG completa generada con éxito.")
