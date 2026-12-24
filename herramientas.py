"""Herramientas que Jarvis puede usar: abrir cosas, buscar archivos, multimedia, energía,
comandos de PowerShell, internet, memoria y recordatorios."""
import ctypes
import difflib
import inspect
import json
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from collections import deque
from datetime import date, datetime, timedelta
from html.parser import HTMLParser

from archivos import Archivos, VersionTexto, leer_version
from util import normalizar

AGENTE_WEB = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
PREFIJO_PS = "[Console]::OutputEncoding = [Text.Encoding]::UTF8; $ProgressPreference = 'SilentlyContinue'; "

CARPETAS_ESPECIALES = {
    "descargas": "shell:Downloads", "documentos": "shell:Personal", "escritorio": "shell:Desktop",
    "imagenes": "shell:My Pictures", "fotos": "shell:My Pictures", "musica": "shell:My Music",
    "videos": "shell:My Video", "papelera": "shell:RecycleBinFolder", "este equipo": "shell:MyComputerFolder",
    "mi pc": "shell:MyComputerFolder", "explorador": "shell:MyComputerFolder",
}
# Por si Windows tiene las apps con nombre en inglés.
ALIAS_APPS = {
    "configuracion": "settings", "ajustes": "settings", "calculadora": "calculator", "vscode": "visual studio code",
    "vs code": "visual studio code", "explorador de archivos": "file explorer", "camara": "camera", "reloj": "clock",
    "alarmas": "clock", "tienda": "microsoft store", "correo": "outlook", "consola": "terminal", "recortes": "snipping tool",
}
SITIOS = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "whatsapp": "https://web.whatsapp.com", "netflix": "https://www.netflix.com", "github": "https://github.com",
    "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai", "mercadolibre": "https://www.mercadolibre.com.ar",
}
# Teclas virtuales de Windows; cada toque de volumen mueve 2%.
TECLAS_MULTIMEDIA = {
    "subir_volumen": 0xAF, "bajar_volumen": 0xAE, "silenciar": 0xAD,
    "pausar_reanudar": 0xB3, "siguiente": 0xB0, "anterior": 0xB1,
}
# Abrir uno de estos es ejecutar código: se pide confirmación.
EXTENSIONES_EJECUTABLES = {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
                           ".msi", ".scr", ".com", ".reg", ".hta", ".cpl", ".jar"}
OMITIR_CARPETAS = {
    "appdata", "node_modules", "__pycache__", "venv", "site-packages", "windows", "program files",
    "program files (x86)", "programdata", "system volume information",
}
DIAS_RELATIVOS = {"hoy": 0, "manana": 1, "pasado manana": 2}
DIAS_SEMANA = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
# Códigos del tiempo de Open-Meteo (estándar WMO).
CLIMA_WMO = {
    0: "despejado", 1: "mayormente despejado", 2: "parcialmente nublado", 3: "nublado", 45: "niebla", 48: "niebla",
    51: "llovizna leve", 53: "llovizna", 55: "llovizna intensa", 56: "llovizna helada", 57: "llovizna helada",
    61: "lluvia leve", 63: "lluvia", 65: "lluvia fuerte", 66: "lluvia helada", 67: "lluvia helada",
    71: "nevada leve", 73: "nevada", 75: "nevada fuerte", 77: "aguanieve", 80: "chaparrones leves", 81: "chaparrones",
    82: "chaparrones fuertes", 85: "nevadas", 86: "nevadas fuertes", 95: "tormenta", 96: "tormenta con granizo",
    99: "tormenta con granizo",
}

_ES_URI = re.compile(r"^[a-z][\w+.-]+:", re.I)  # http:, ms-settings:, spotify:... (no "C:")
_ES_DOMINIO = re.compile(r"^(www\.)?[\w-]+(\.[\w-]+)*\.(com|net|org|ar|io|ai|dev|app|edu|gov|tv|me|co|es|info|gg)(/\S*)?$", re.I)

# Para decidir si un comando de PowerShell se corre sin preguntar.
_VERBOS_LECTURA = ("get-", "test-", "measure-", "select-", "where-", "sort-", "group-", "compare-",
                   "convertto-", "resolve-", "format-table", "format-list", "format-wide", "out-string", "write-output")
_COMANDOS_LECTURA = {"dir", "ls", "gci", "gc", "cat", "type", "pwd", "echo", "ipconfig", "ping", "systeminfo",
                     "tasklist", "whoami", "hostname", "nslookup", "netstat", "tracert", "ft", "fl",
                     "select", "sort", "where", "measure"}
_CLAVES_PROPIEDAD = {"n", "e", "l", "name", "label", "expression"}  # de @{n='GB'; e={...}}
# Empiezan con un verbo de lectura pero cambian cosas: Test-ComputerSecureChannel -Repair rehace la cuenta
# del equipo en el dominio y Get-LapsDiagnostics -ResetPassword cambia la clave del administrador (y escribe
# archivos). PowerShell acepta el parámetro abreviado (-R), así que se excluye el comando entero.
_COMANDOS_QUE_MODIFICAN = {"test-computersecurechannel", "get-lapsdiagnostics"}
# ipconfig /release, /renew, /flushdns, /registerdns cambian la red: solo pasan estos modificadores.
_ARGUMENTOS_IPCONFIG = {"/all", "/allcompartments", "/displaydns", "/?"}
# Acceso a un miembro: .Nombre, .'Nombre', ."Nombre", .$variable o .(expresión). PowerShell acepta las cuatro.
_MIEMBRO = r"\.(?:\w+|'[^']*'|\"[^\"]*\"|\$\w+|\([^()]*\))"
_CONSTRUCCIONES_RIESGOSAS = re.compile(
    r"[>`&]|\$\(|::"  # redirección, escape, operador de llamada, subexpresión, métodos estáticos
    # Llamar un método ($_.Kill(), $_.'Kill'(), $_.$m()) o asignar una propiedad ($archivo.IsReadOnly = $true
    # cambia el archivo en el acto).
    rf"|{_MIEMBRO}\s*(?:\(|[-+*/%?]?\??=|\+\+|--)|(?:\+\+|--)\s*\$"
    # Asignar una variable con unidad: $function:x / $alias:x redefinen un comando que después pasa por
    # "de lectura" (whoami, Get-Date...), y $env:PATH cambia qué programa corre.
    r"|\$\w+:\w+\s*[-+*/%?]?\??="
)
# Un número en lugar de un comando es una expresión (1..10, 1MB, 1/1MB). Si le sigue una letra, PowerShell lo
# busca como programa: "7z x archivo" corre 7z.exe.
_NUMERO = re.compile(r"[\d.]+(?:[kmgtp]b|[dl])?(?:[-,+*/%].*)?")


def es_de_solo_lectura(comando: str) -> bool:
    """Heurística conservadora: True solo si cada parte del comando arranca con un comando de consulta."""
    comando = re.sub(r"\[math\]::\w+", "", comando, flags=re.I)  # [math]::Round(...) es solo cuentas
    if _CONSTRUCCIONES_RIESGOSAS.search(comando):
        return False
    # Una ruta de red (\\servidor\x, o //servidor/x, que Windows trata igual) hace que Windows le
    # mande al servidor el hash NTLM de la cuenta: leerla filtra credenciales aunque solo "consulte".
    if "\\\\" in comando or "//" in comando:
        return False
    # \r también separa instrucciones en PowerShell, no solo \n.
    for parte in re.split(r"[|;{}()=\r\n]", comando):
        palabra, _, resto = parte.strip().partition(" ")
        palabra = palabra.lower()
        if palabra and palabra[0] in "0123456789" and not _NUMERO.fullmatch(palabra):
            return False  # 7z, 1.exe: un programa, no un número
        if not palabra or palabra[0] in "$'\"-@0123456789,[" or palabra in _CLAVES_PROPIEDAD:
            continue  # expresión, texto o parámetro, no un comando
        if palabra in _COMANDOS_QUE_MODIFICAN:
            return False
        if palabra not in _COMANDOS_LECTURA and not palabra.startswith(_VERBOS_LECTURA):
            return False
        if palabra == "ipconfig" and not set(resto.lower().replace("-", "/").split()) <= _ARGUMENTOS_IPCONFIG:
            return False
    return True


def _herramienta(nombre, descripcion, propiedades=None, requeridas=()):
    return {"type": "function", "function": {
        "name": nombre, "description": descripcion,
        "parameters": {"type": "object", "properties": propiedades or {}, "required": list(requeridas)},
    }}


def _texto(descripcion):
    return {"type": "string", "description": descripcion}


DEFINICIONES = [
    _herramienta("abrir", "Abre en la PC un programa, una carpeta, un archivo, una página web o una sección de Configuración. "
                          "Solo abre: no sirve para borrar, mover ni cambiar nada.",
                 {"objetivo": _texto("Nombre del programa ('spotify', 'chrome', 'calculadora'), carpeta ('descargas'), "
                                     "ruta completa de archivo, URL ('https://...') o URI ('ms-settings:sound')")}, ["objetivo"]),
    _herramienta("buscar_archivos", "Busca archivos o carpetas en la PC por nombre y devuelve sus rutas.",
                 {"nombre": _texto("Palabras del nombre, ej. 'informe final' o '.pdf'"),
                  "carpeta": _texto("Dónde buscar, ej. 'D:\\' o una carpeta. Si no se pasa, busca en las carpetas "
                                    "habituales del usuario")}, ["nombre"]),
    _herramienta("multimedia", "Controla el volumen y la reproducción de música o video.",
                 {"accion": {"type": "string", "enum": [*TECLAS_MULTIMEDIA, "fijar_volumen"]},
                  "cantidad": {"type": "integer", "description": "Para subir/bajar: puntos de volumen (por defecto 10). "
                                                                 "Para fijar_volumen: el nivel de 0 a 100."}}, ["accion"]),
    _herramienta("energia", "Bloquea, suspende, reinicia o apaga la PC, o cancela un apagado programado.",
                 {"accion": {"type": "string", "enum": ["bloquear", "suspender", "reiniciar", "apagar", "cancelar_apagado"]}},
                 ["accion"]),
    _herramienta("ejecutar_powershell", "Ejecuta un comando de PowerShell y devuelve la salida. Sirve para consultar el sistema "
                                        "(procesos, disco, red, batería, hardware), borrar/mover/copiar/renombrar archivos "
                                        "(ej. Remove-Item -Recurse 'C:\\ruta\\carpeta') o tareas que otras herramientas no cubren. "
                                        "Convertí los tamaños en el mismo comando, ej. "
                                        "Get-PSDrive C | Select-Object @{n='LibreGB';e={[math]::Round($_.Free/1GB,1)}}. "
                                        "Si el comando cambia algo, se le pide confirmación al usuario.",
                 {"comando": _texto("Comando de Windows PowerShell 5.1")}, ["comando"]),
    _herramienta("buscar_web", "Busca en internet. Usala para cualquier dato actual o que no sepas con seguridad.",
                 {"consulta": _texto("Qué buscar")}, ["consulta"]),
    _herramienta("leer_pagina", "Lee el texto de una página web, por ejemplo un resultado de buscar_web.",
                 {"url": _texto("URL completa")}, ["url"]),
    _herramienta("leer_archivo", "Lee un archivo de texto (código, notas, configuración) y lo muestra en el panel de "
                 "archivos. Devuelve las líneas numeradas.",
                 {"ruta": _texto("Ruta del archivo (relativa a la carpeta de trabajo o completa)"),
                  "desde_linea": {"type": "integer", "description": "Para archivos largos: desde qué línea seguir"}},
                 ["ruta"]),
    _herramienta("editar_archivo", "Cambia un fragmento de un archivo de texto: reemplaza `buscar` por `reemplazar`. "
                 "Leé el archivo antes; `buscar` tiene que estar copiado tal cual (sin los números de línea) y aparecer "
                 "una sola vez. El usuario ve el cambio y lo confirma.",
                 {"ruta": _texto("Ruta del archivo"), "buscar": _texto("Texto exacto a cambiar"),
                  "reemplazar": _texto("Texto nuevo")}, ["ruta", "buscar", "reemplazar"]),
    _herramienta("crear_archivo", "Crea un archivo de texto con el contenido dado (si existe, lo reemplaza entero). "
                 "El usuario lo confirma.",
                 {"ruta": _texto("Ruta del archivo"), "contenido": _texto("Contenido completo")}, ["ruta", "contenido"]),
    _herramienta("clima", "Clima actual y pronóstico de tres días de una ciudad.",
                 {"ciudad": _texto("Ciudad, ej. 'Buenos Aires'")}, ["ciudad"]),
    _herramienta("recordar", "Guarda en la memoria permanente un dato sobre el usuario (nombre, gustos, gente, datos importantes).",
                 {"dato": _texto("El dato en una oración, ej. 'Su perro se llama Toby'")}, ["dato"]),
    _herramienta("olvidar", "Borra de la memoria permanente los datos que contengan un texto.",
                 {"texto": _texto("Parte del dato a borrar")}, ["texto"]),
    _herramienta("crear_recordatorio", "Programa un recordatorio que vas a decir en voz alta. Usá en_minutos para tiempos "
                                       "relativos ('en media hora') o hora (y opcionalmente dia) para un momento exacto.",
                 {"mensaje": _texto("Qué recordar"),
                  "en_minutos": {"type": "number", "description": "Dentro de cuántos minutos ('en media hora' = 30)"},
                  "hora": _texto("Hora exacta en formato 24 h, ej. '09:00' o '18:30'"),
                  "dia": _texto("Con hora: 'hoy', 'mañana', 'pasado mañana', un día de la semana ('viernes') o una fecha "
                                "AAAA-MM-DD. Si no se pasa, es hoy (o mañana si esa hora ya pasó)")}, ["mensaje"]),
    _herramienta("ver_recordatorios", "Lista los recordatorios pendientes."),
    _herramienta("cancelar_recordatorio", "Cancela recordatorios por id o por parte del mensaje.",
                 {"id_o_texto": _texto("Id o parte del mensaje")}, ["id_o_texto"]),
]
_NOMBRES = {d["function"]["name"] for d in DEFINICIONES}


def _powershell(comando: str, timeout: int = 60) -> tuple[int, str]:
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PREFIJO_PS + comando],
                       capture_output=True, timeout=timeout, creationflags=subprocess.CREATE_NO_WINDOW)
    return r.returncode, (r.stdout + r.stderr).decode("utf-8", errors="replace").strip()


def _descargar(url: str, timeout: int = 15) -> str:
    pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE_WEB, "Accept-Language": "es-AR,es;q=0.9"})
    with urllib.request.urlopen(pedido, timeout=timeout) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", errors="replace")


def _recortar(texto: str, largo: int) -> str:
    return texto if len(texto) <= largo else texto[:largo] + "\n[...recortado]"


class _ExtractorTexto(HTMLParser):
    OCULTAS = {"script", "style", "noscript", "svg", "head", "nav", "footer"}

    def __init__(self):
        super().__init__()
        self.partes, self._ocultas = [], 0

    def handle_starttag(self, tag, attrs):
        self._ocultas += tag in self.OCULTAS

    def handle_endtag(self, tag):
        if tag in self.OCULTAS and self._ocultas:
            self._ocultas -= 1

    def handle_data(self, data):
        if not self._ocultas and data.strip():
            self.partes.append(data.strip())


class Herramientas:
    def __init__(self, config: dict, memoria, confirmar, archivos: Archivos | None = None):
        """`confirmar(pregunta, detalle)` le pregunta al usuario y devuelve True si acepta."""
        self.memoria = memoria
        self.confirmar = confirmar
        self.archivos = archivos or Archivos(config)
        self.confirmar_ediciones = config.get("confirmar_ediciones", True)
        carpetas = (os.path.expanduser(c) for c in config.get("carpetas_busqueda", ["~"]))
        self.carpetas = [c for c in dict.fromkeys(carpetas) if os.path.isdir(c)]
        self._apps = None

    def ejecutar(self, nombre: str, argumentos) -> str:
        if nombre not in _NOMBRES:
            return f"No existe la herramienta '{nombre}'."
        if isinstance(argumentos, str):
            try:
                argumentos = json.loads(argumentos or "{}")
            except json.JSONDecodeError:
                argumentos = {}
        funcion = getattr(self, nombre)
        validos = inspect.signature(funcion).parameters
        admite_vacio = {("editar_archivo", "reemplazar"), ("crear_archivo", "contenido")}
        argumentos = {k: v for k, v in (argumentos or {}).items()
                      if k in validos and v is not None and (v != "" or (nombre, k) in admite_vacio)}
        try:
            return str(funcion(**argumentos))
        except TypeError as e:
            return f"Argumentos inválidos para {nombre}: {e}"
        except Exception as e:
            return f"Error en {nombre}: {e}"

    # --- PC

    def precargar(self) -> None:
        """Lista las apps del menú Inicio de antemano (tarda un par de segundos)."""
        self._buscar_app("")

    def _buscar_app(self, nombre: str, difuso: bool = False) -> dict | None:
        if self._apps is None:
            _, salida = _powershell("Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress", timeout=30)
            try:
                apps = json.loads(salida)
            except json.JSONDecodeError:
                apps = []
            self._apps = [apps] if isinstance(apps, dict) else apps
        consulta = normalizar(nombre).strip()
        if not consulta:
            return None
        consultas = [consulta] + ([ALIAS_APPS[consulta]] if consulta in ALIAS_APPS else [])
        if difuso:
            por_nombre = {normalizar(a["Name"]): a for a in self._apps}
            for c in consultas:
                parecidas = difflib.get_close_matches(c, por_nombre, n=1, cutoff=0.75)
                if parecidas:
                    return por_nombre[parecidas[0]]
            return None
        for c in consultas:
            candidatas = [a for a in self._apps
                          if all(p in normalizar(a["Name"]) for p in c.split())
                          and ("desinstal" in c or not re.search(r"desinstal|uninstall", normalizar(a["Name"])))]
            if candidatas:
                return min(candidatas, key=lambda a: len(a["Name"]))
        return None

    def abrir(self, objetivo: str) -> str:
        objetivo = objetivo.strip().strip('"')
        clave = normalizar(objetivo)
        if clave in CARPETAS_ESPECIALES:
            subprocess.Popen(["explorer.exe", CARPETAS_ESPECIALES[clave]])
            return f"Abrí {objetivo}."
        ruta = os.path.expandvars(os.path.expanduser(objetivo))
        if os.path.exists(ruta):
            if (os.path.splitext(ruta)[1].lower() in EXTENSIONES_EJECUTABLES
                    and not self.confirmar(f"¿Ejecuto {os.path.basename(ruta)}?", f"Programa: {ruta}")):
                return "El usuario no autorizó ejecutarlo."
            os.startfile(ruta)
            return f"Abrí {ruta}."
        if clave.startswith("file:"):
            return "Para archivos pasá la ruta directa, no una URI file:."
        if _ES_URI.match(objetivo) or _ES_DOMINIO.match(objetivo):
            uri = objetivo if _ES_URI.match(objetivo) else "https://" + objetivo
            if uri.startswith("http"):
                webbrowser.open(uri)
            else:
                os.startfile(uri)
            return f"Abrí {uri}."
        app = self._buscar_app(objetivo)
        if app is None and clave in SITIOS:
            webbrowser.open(SITIOS[clave])
            return f"Abrí {SITIOS[clave]} en el navegador."
        app = app or self._buscar_app(objetivo, difuso=True)
        if app:
            subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{app['AppID']}"])
            return f"Abrí {app['Name']}."
        ejecutable = shutil.which(objetivo)
        if ejecutable:
            subprocess.Popen([ejecutable], creationflags=subprocess.CREATE_NEW_CONSOLE)
            return f"Abrí {ejecutable}."
        return f"No encontré un programa, carpeta o archivo llamado '{objetivo}'. Si es un archivo, buscalo con buscar_archivos."

    def buscar_archivos(self, nombre: str, carpeta: str = None) -> str:
        palabras = re.sub(r'[\\/*?"<>|]', " ", normalizar(nombre)).split()
        if not palabras:
            return "Falta el nombre a buscar."
        if carpeta:
            carpeta = os.path.expanduser(carpeta.strip())
            if re.fullmatch(r"[a-zA-Z]:", carpeta):
                carpeta += "\\"  # "D:" solo sería la carpeta actual de esa unidad
            if not os.path.isdir(carpeta):
                return f"No existe la carpeta {carpeta}."
        raices = [carpeta] if carpeta else self.carpetas
        encontrados, limite = [], time.monotonic() + 10
        # Recorre por niveles: lo que está cerca de la superficie aparece primero,
        # aunque haya carpetas gigantes más abajo.
        pendientes = deque(raices)
        while pendientes and len(encontrados) < 20 and time.monotonic() < limite:
            try:
                with os.scandir(pendientes.popleft()) as entradas:
                    for e in entradas:
                        if all(p in normalizar(e.name) for p in palabras):
                            encontrados.append(e.path)
                        if (e.is_dir(follow_symlinks=False) and not e.is_junction()
                                and not e.name.startswith((".", "$")) and e.name.lower() not in OMITIR_CARPETAS):
                            pendientes.append(e.path)
            except OSError:
                continue
        if not encontrados:
            return f"No encontré nada con '{nombre}' en {', '.join(raices)}."
        nota = "\n(Búsqueda cortada: puede haber más.)" if pendientes else ""
        return f"Encontré {len(encontrados)}:\n" + "\n".join(encontrados) + nota

    def multimedia(self, accion: str, cantidad: int = 10) -> str:
        def tocar(tecla, veces=1):
            for _ in range(veces):
                ctypes.windll.user32.keybd_event(tecla, 0, 0, 0)
                ctypes.windll.user32.keybd_event(tecla, 0, 2, 0)  # 2 = soltar la tecla

        cantidad = max(0, min(int(cantidad), 100))
        if accion == "fijar_volumen":
            tocar(TECLAS_MULTIMEDIA["bajar_volumen"], 50)
            tocar(TECLAS_MULTIMEDIA["subir_volumen"], cantidad // 2)
            return f"Volumen en {cantidad // 2 * 2}%."
        if accion not in TECLAS_MULTIMEDIA:
            return f"Acción desconocida: {accion}."
        tocar(TECLAS_MULTIMEDIA[accion], max(1, cantidad // 2) if accion.endswith("volumen") else 1)
        return "Hecho."

    def energia(self, accion: str) -> str:
        if accion == "bloquear":
            ctypes.windll.user32.LockWorkStation()
            return "PC bloqueada."
        if accion == "cancelar_apagado":
            subprocess.run(["shutdown", "/a"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            return "Cancelé el apagado o reinicio programado."
        verbos = {"suspender": "suspenda", "reiniciar": "reinicie", "apagar": "apague"}
        if accion not in verbos:
            return f"Acción desconocida: {accion}."
        if not self.confirmar(f"¿Confirmás que {verbos[accion]} la PC?", ""):
            return "El usuario canceló."
        if accion == "suspender":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return "Suspendiendo."
        subprocess.run(["shutdown", "/s" if accion == "apagar" else "/r", "/t", "60"], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
        return f"La PC se va a {accion} en 60 segundos (se puede cancelar)."

    def ejecutar_powershell(self, comando: str) -> str:
        if not es_de_solo_lectura(comando) and not self.confirmar("¿Ejecuto este comando?", f"PowerShell: {comando}"):
            return "El usuario no autorizó el comando; no se ejecutó."
        try:
            codigo, salida = _powershell(comando)
        except subprocess.TimeoutExpired:
            return "El comando tardó más de 60 segundos y lo corté."
        return _recortar(salida or "(sin salida)", 3000) + (f"\n(código de salida {codigo})" if codigo else "")

    # --- Internet

    def buscar_web(self, consulta: str) -> str:
        from ddgs import DDGS  # tarda en importar: solo cuando hace falta
        resultados = DDGS().text(consulta, region="ar-es", max_results=5)
        if not resultados:
            return "Sin resultados."
        return "\n\n".join(f"{r.get('title', '')}\n{r.get('body', '')}\n{r.get('href', '')}" for r in resultados)

    # --- Archivos de texto (se ven en el panel de archivos de la ventana)

    def leer_archivo(self, ruta: str, desde_linea: int = 1) -> str:
        texto, error = self.archivos.abrir(ruta, origen="jarvis")
        if texto is None:
            return error
        lineas, salida, largo = texto.split("\n"), [], 0
        for i in range(max(1, int(desde_linea)) - 1, len(lineas)):
            linea = f"{i + 1}: {lineas[i]}"
            if largo + len(linea) > 8000:  # el contexto del modelo es chico
                salida.append(f"(Sigue en la línea {i + 1}: pedila con desde_linea.)")
                break
            salida.append(linea)
            largo += len(linea) + 1
        return "\n".join(salida) or "(El archivo está vacío.)"

    def editar_archivo(self, ruta: str, buscar: str, reemplazar: str) -> str:
        destino = self.archivos.resolver(ruta)
        base, error = leer_version(destino)
        if base is None:
            return error
        texto = base.texto
        buscar, reemplazar = buscar.replace("\r\n", "\n"), reemplazar.replace("\r\n", "\n")
        veces = texto.count(buscar) if buscar else 0
        if veces == 0:
            return ("No encontré ese fragmento exacto en el archivo. Leelo con leer_archivo y copiá el texto tal cual, "
                    "sin los números de línea.")
        if veces > 1:
            return f"Ese fragmento aparece {veces} veces; sumá líneas de alrededor para que sea único."
        return self._guardar(destino, base, texto.replace(buscar, reemplazar, 1))

    def crear_archivo(self, ruta: str, contenido: str) -> str:
        destino = self.archivos.resolver(ruta)
        anterior = None
        if destino.exists():
            anterior, _ = leer_version(destino)
            if anterior is None:
                return f"{destino} ya existe y no es un archivo de texto; no lo piso."
        return self._guardar(destino, anterior, contenido.replace("\r\n", "\n"))

    def _guardar(self, destino, base: VersionTexto | None, nuevo: str) -> str:
        """Muestra el cambio, lo hace confirmar y lo guarda. `anterior` en None: el archivo es nuevo."""
        anterior = base.texto if base else None
        if anterior == nuevo:
            return "No hay nada que cambiar: el archivo ya dice eso."
        if anterior is not None:  # mientras decidís, el panel marca las líneas que van a cambiar
            pares = difflib.SequenceMatcher(None, anterior.split("\n"), nuevo.split("\n"), autojunk=False).get_opcodes()
            self.archivos.abrir(destino, origen="propuesta",
                                marcas=[[i1, i2] for operacion, i1, i2, _, _ in pares if operacion != "equal"])
        diferencias = "\n".join(difflib.unified_diff((anterior or "").split("\n"), nuevo.split("\n"),
                                                     "antes", "después", n=2, lineterm=""))
        pregunta = f"¿Creo {destino.name}?" if anterior is None else f"¿Aplico este cambio en {destino.name}?"
        if self.confirmar_ediciones and not self.confirmar(pregunta, _recortar(diferencias, 4000)):
            if anterior is not None:
                self.archivos.abrir(destino)  # saca las marcas del cambio que no se hizo
            return "El usuario no autorizó el cambio; el archivo quedó como estaba."
        try:
            if not self.archivos.escribir(destino, nuevo, base):
                self.archivos.abrir(destino, origen="disco")
                return f"{destino} cambió en disco. No guardé nada. Volvé a leerlo y rehacé la propuesta."
        except OSError as e:
            return f"No pude guardar {destino}: {e}"
        return f"Guardado: {destino}."

    def leer_pagina(self, url: str) -> str:
        extractor = _ExtractorTexto()
        extractor.feed(_descargar(url))
        return _recortar(" ".join(extractor.partes), 5000) or "La página no tiene texto legible."

    def clima(self, ciudad: str) -> str:
        busqueda = urllib.parse.urlencode({"name": ciudad, "count": 1, "language": "es"})
        lugares = json.loads(_descargar(f"https://geocoding-api.open-meteo.com/v1/search?{busqueda}")).get("results")
        if not lugares:
            return f"No encontré la ciudad '{ciudad}'."
        lugar = lugares[0]
        parametros = urllib.parse.urlencode({
            "latitude": lugar["latitude"], "longitude": lugar["longitude"], "timezone": "auto", "forecast_days": 3,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        })
        datos = json.loads(_descargar(f"https://api.open-meteo.com/v1/forecast?{parametros}"))
        a, d = datos["current"], datos["daily"]
        lineas = [f"Ahora en {lugar['name']} ({lugar.get('country', '')}): {CLIMA_WMO.get(a['weather_code'], '?')}, "
                  f"{a['temperature_2m']:.0f}°C (sensación {a['apparent_temperature']:.0f}°C), "
                  f"humedad {a['relative_humidity_2m']}%, viento {a['wind_speed_10m']:.0f} km/h."]
        for i, fecha in enumerate(d["time"]):
            lineas.append(f"{fecha}: {CLIMA_WMO.get(d['weather_code'][i], '?')}, mínima {d['temperature_2m_min'][i]:.0f}°C, "
                          f"máxima {d['temperature_2m_max'][i]:.0f}°C, probabilidad de lluvia {d['precipitation_probability_max'][i]}%.")
        return "\n".join(lineas)

    # --- Memoria y recordatorios

    def recordar(self, dato: str) -> str:
        self.memoria.recordar(dato)
        return "Guardado en la memoria."

    def olvidar(self, texto: str) -> str:
        clave = texto.strip().lower()
        items = [h for h in self.memoria.hechos_panel() if clave and clave in h["texto"].lower()]
        if not items:
            return "No había nada con ese texto."
        if not self._confirmar_varios(items, "texto", "recuerdos"):
            return "No borré ningún recuerdo."
        borrados = self.memoria.quitar_hechos({h["id"] for h in items})
        return "Borré: " + "; ".join(h["texto"] for h in borrados) if borrados else "Ya no estaban."

    def _confirmar_varios(self, items: list[dict], campo: str, nombre: str) -> bool:
        # No mantener el candado mientras el usuario decide. Solo se quitan los IDs mostrados.
        return len(items) == 1 or self.confirmar(
            f"¿Quito estos {len(items)} {nombre}?", "\n".join(item[campo] for item in items)
        )

    def crear_recordatorio(self, mensaje: str, en_minutos: float = None, hora: str = None, dia: str = None) -> str:
        ahora = datetime.now()
        if en_minutos is not None:
            cuando = ahora + timedelta(minutes=float(en_minutos))
        elif hora:
            partes = re.match(r"\s*(\d{1,2})(?:\s*[:.h]\s*(\d{2}))?", str(hora))
            if not partes:
                return f"No entiendo la hora '{hora}'; usá HH:MM."
            cuando = ahora.replace(hour=int(partes[1]), minute=int(partes[2] or 0), second=0, microsecond=0)
            clave = re.sub(r"^(el|este|el proximo|proximo)\s+", "", normalizar(dia or "hoy").strip())
            if clave in DIAS_RELATIVOS:
                cuando += timedelta(days=DIAS_RELATIVOS[clave])
                if clave == "hoy" and cuando <= ahora:
                    cuando += timedelta(days=1)
            elif clave in DIAS_SEMANA:
                cuando += timedelta(days=(DIAS_SEMANA[clave] - ahora.weekday()) % 7)
                if cuando <= ahora:
                    cuando += timedelta(days=7)
            else:
                cuando = datetime.combine(date.fromisoformat(clave), cuando.time())
        else:
            return "Falta en_minutos u hora."
        if cuando <= ahora:
            return f"Ese momento ({cuando:%d/%m %H:%M}) ya pasó."
        r = self.memoria.agregar_recordatorio(mensaje, cuando)
        return f"Recordatorio {r['id']} para el {cuando:%d/%m a las %H:%M}."

    def ver_recordatorios(self) -> str:
        pendientes = self.memoria.recordatorios()
        if not pendientes:
            return "No hay recordatorios pendientes."
        return "\n".join(f"{r['id']}: {r['cuando'].replace('T', ' ')[:16]} - {r['mensaje']}" for r in pendientes)

    def cancelar_recordatorio(self, id_o_texto: str) -> str:
        clave = id_o_texto.strip().lower()
        pendientes = self.memoria.recordatorios()
        items = [r for r in pendientes if r["id"] == clave]
        if not items:
            items = [r for r in pendientes if clave and clave in r["mensaje"].lower()]
        if not items:
            return "No encontré ese recordatorio."
        if not self._confirmar_varios(items, "mensaje", "recordatorios"):
            return "No cancelé ningún recordatorio."
        cancelados = self.memoria.quitar_recordatorios({r["id"] for r in items})
        return "Cancelé: " + "; ".join(r["mensaje"] for r in cancelados) if cancelados else "Ya no estaban."
