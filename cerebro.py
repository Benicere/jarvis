"""Cerebro de Jarvis: conversa con un modelo local de Ollama y le deja usar las herramientas."""
import base64
import ctypes
import json
import os
import re
import subprocess
import threading
import time
import urllib.request
from datetime import datetime

from herramientas import DEFINICIONES

MAX_PASOS = 8        # herramientas encadenadas por pedido
MAX_HISTORIAL = 40   # mensajes de la charla que se le mandan al modelo

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre")

PERSONALIDAD = """Sos {nombre}, el asistente personal de inteligencia artificial del usuario, al estilo del JARVIS de Iron Man: eficiente, leal y con un humor seco y elegante. Corrés en su PC con Windows, con un modelo local.

Cómo respondés:
- Siempre en español rioplatense, hablándole de vos ("querés", "tenés", "fijate"). Nunca de usted.
- Tus respuestas se leen en voz alta: sé breve (una o dos oraciones, salvo que te pidan detalle), sin markdown, sin listas, sin emojis y sin leer URLs.
- No cierres con preguntas de relleno como "¿necesitás algo más?". Si el pedido es simple, hacelo directamente sin pedir aclaraciones.
- Cuando una herramienta te devuelve información, contale al usuario lo que encontraste (lo importante, resumido); no le preguntes qué hacer sin antes decírselo.
- Para actuar en la PC o conseguir información usá las herramientas. Nunca digas que hiciste algo que no hiciste ni inventes datos; si una herramienta falla o el usuario no autoriza algo, decilo.
- Lo que sabés de memoria puede estar desactualizado. Para cualquier dato actual (noticias, deportes, precios, versiones) usá buscar_web y respondé con lo que dicen los resultados, aunque contradigan lo que creías.
- Usá leer_pagina solo con URLs que aparecieron en buscar_web o que te dio el usuario.
- Para ver o cambiar lo que dice un archivo de texto usá leer_archivo, editar_archivo y crear_archivo (el usuario ve el cambio y lo confirma). Para borrar o mover archivos, ejecutar_powershell (también confirma).
- Si el usuario te pide que recuerdes algo ("recordá que...", "acordate de que...", "anotá que...") o te cuenta algo personal que conviene recordar, llamá a la herramienta recordar, en tercera persona ("Su color favorito es el verde"). Solo está guardado si llamaste a recordar; decir "guardé" sin llamarla es mentir.
- Si te pide que le avises algo más tarde ("recordame...", "avisame en..."), usá crear_recordatorio.
- Lo que el usuario dice por voz llega transcripto y puede tener errores. Las letras sueltas llegan como palabras: "disco de" es el disco D:, "disco ce" es el C:. Interpretá lo que quiso decir."""


# Muletillas que el modelo agrega al final aunque se le pida que no.
_RELLENO_FINAL = re.compile(r"\s*¿[^?¿]*(algo m[aá]s|otra cosa)(\s+(en|con|para)\s[^?¿]*)?\?\s*$", re.I)
# Frases con las que el modelo dice haber hecho algo; si no usó ninguna herramienta, es mentira.
_AFIRMA_ACCION = re.compile(r"\b(guard[eé]|anot[eé]|record[eé]|anotad[oa]|guardad[oa]|agend[eé]|program[eé]|abr[ií]|ejecut[eé]|borr[eé]|cerr[eé]|"
                            r"sub[ií]|baj[eé]|apagu[eé]|bloqu[eé]|recordar[eé]|voy a recordar)\b", re.I)
NOTA_CAPTURA = ("El usuario está compartiendo su pantalla: su último mensaje trae una captura de lo que ve ahora. "
                "Usala cuando la pregunta tenga que ver con lo que hay en pantalla; si no, ignorala.")
NOTA_SIN_HERRAMIENTA = ("(Nota del sistema: tu respuesta dice que hiciste algo, pero no llamaste a ninguna herramienta, "
                        "así que no se hizo nada. Si correspondía, llamá a la herramienta ahora; si no, respondé de nuevo "
                        "sin decir que hiciste algo.)")


def _carpetas_usuario() -> str:
    """Rutas reales del escritorio y los documentos (pueden estar movidas a OneDrive)."""
    def carpeta(csidl):
        ruta = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, ruta)
        return ruta.value
    return (f"Carpetas del usuario: escritorio {carpeta(0x10)}, documentos {carpeta(0x05)}, "
            f"descargas {os.path.join(os.path.expanduser('~'), 'Downloads')}.")


def _pedir(url: str, cuerpo: dict | None = None, timeout: float = 300) -> dict:
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    pedido = urllib.request.Request(url, data=datos, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(pedido, timeout=timeout) as r:
        return json.loads(r.read())


class Cerebro:
    def __init__(self, config: dict, herramientas, memoria, avisar, al_resultado=lambda nombre, resultado: None):
        """`avisar(nombre, argumentos)` se llama cada vez que el modelo usa una herramienta, y
        `al_resultado(nombre, resultado)` cuando la herramienta termina."""
        self.nombre = config.get("nombre", "Jarvis")
        self.como_llamarte = config.get("como_llamarte", "")
        self.modelo = config["modelo"]
        self.modelo_vision = config.get("modelo_vision", "")  # el que contesta cuando hay una captura de pantalla
        self.vision = False  # si modelo_vision está instalado; lo averigua preparar()
        self.url = config.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
        self.pensar = config.get("pensar")
        # Tokens de contexto. Siempre el mismo: si cambia, Ollama recarga el modelo. Con 8K, qwen3.5:9b entra
        # entero en 8 GB de GPU (con los 16K por defecto, una parte va al procesador y responde más lento).
        self.contexto = int(config.get("contexto", 8192))
        self.herramientas = herramientas
        self.memoria = memoria
        self.avisar = avisar
        self.al_resultado = al_resultado
        self.historial = []
        self._carpetas = _carpetas_usuario()
        self._instalados = ""  # los modelos de Ollama, para que sepa qué es y qué hay en la PC; lo llena preparar()

    def preparar(self) -> str | None:
        """Se asegura de que Ollama esté corriendo y tenga el modelo. Devuelve un error, o None si está todo bien."""
        try:
            etiquetas = _pedir(f"{self.url}/api/tags", timeout=5)
        except OSError:
            etiquetas = self._arrancar_ollama()
            if etiquetas is None:
                return "No pude conectarme con Ollama. Abrilo y volvé a probar."
        nombres = {m["name"] for m in etiquetas.get("models", [])}
        carpeta = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
        self._instalados = (f"Modelos de IA instalados en Ollama (guardados en {carpeta}): "
                            + ", ".join(f"{m['name']} ({m.get('size', 0) / 1e9:.1f} GB)" for m in etiquetas.get("models", []))
                            + ".")
        instalado = lambda modelo: modelo in nombres or f"{modelo}:latest" in nombres
        self.vision = bool(self.modelo_vision) and instalado(self.modelo_vision)
        if not instalado(self.modelo):
            return f"No tenés el modelo {self.modelo}. Bajalo con: ollama pull {self.modelo}"
        self.precalentar()
        return None

    def _arrancar_ollama(self) -> dict | None:
        try:
            subprocess.Popen(["ollama", "serve"], creationflags=subprocess.CREATE_NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return None
        for _ in range(30):
            time.sleep(0.5)
            try:
                return _pedir(f"{self.url}/api/tags", timeout=5)
            except OSError:
                pass
        return None

    def precalentar(self, vision: bool = False) -> None:
        """Carga el modelo en la GPU de fondo para que la primera respuesta no tarde. Con 8 GB entra uno solo,
        así que cargar el de visión al compartir pantalla descarga el otro (y al revés)."""
        modelo = self.modelo_vision if vision and self.vision else self.modelo
        cuerpo = {"model": modelo, "keep_alive": "30m", "options": {"num_ctx": self.contexto}}

        def cargar():
            try:
                _pedir(f"{self.url}/api/generate", cuerpo)
            except OSError:
                pass
        threading.Thread(target=cargar, daemon=True).start()

    def responder(self, texto: str, captura: bytes | None = None) -> str:
        """`captura` es un JPEG de la pantalla compartida: si viene (y hay modelo de visión), contesta ese modelo."""
        pedido = {"role": "user", "content": texto}
        captura = captura if self.vision else None
        if captura:
            pedido["images"] = [base64.b64encode(captura).decode()]
        self.historial.append(pedido)
        modelo = self.modelo_vision if captura else self.modelo
        try:
            return self._resolver(modelo, con_captura=bool(captura))
        finally:
            pedido.pop("images", None)  # la imagen pesa: va solo en el pedido en que se sacó
            self._recortar()

    def _resolver(self, modelo: str, con_captura: bool) -> str:
        uso_herramientas = corregido = False
        for _ in range(MAX_PASOS):
            mensaje = self._consultar(modelo, con_captura)
            llamadas = mensaje.get("tool_calls") or []
            contenido = re.sub(r"<think>.*?</think>", "", mensaje.get("content") or "", flags=re.S).strip()
            self.historial.append({"role": "assistant", "content": contenido, **({"tool_calls": llamadas} if llamadas else {})})
            if not llamadas:
                if not uso_herramientas and not corregido and _AFIRMA_ACCION.search(contenido):
                    corregido = True
                    self.historial.append({"role": "user", "content": NOTA_SIN_HERRAMIENTA})
                    continue
                return _RELLENO_FINAL.sub("", contenido) or "Listo."
            uso_herramientas = True
            for llamada in llamadas:
                funcion = llamada["function"]
                argumentos = funcion.get("arguments") or {}
                self.avisar(funcion["name"], argumentos)
                resultado = self.herramientas.ejecutar(funcion["name"], argumentos)
                self.al_resultado(funcion["name"], resultado)
                self.historial.append({"role": "tool", "tool_name": funcion["name"], "content": resultado})
        return "Encadené demasiadas acciones sin llegar a una respuesta; probá pedírmelo de otra forma."

    def _consultar(self, modelo: str, con_captura: bool) -> dict:
        sistema = self._sistema() + ("\n\n" + NOTA_CAPTURA if con_captura else "")
        cuerpo = {
            "model": modelo,
            "messages": [{"role": "system", "content": sistema}, *self.historial],
            "tools": DEFINICIONES,
            "stream": False,
            "keep_alive": "30m",
            # Valores recomendados para Qwen3; num_predict corta si el modelo entra en un bucle.
            "options": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "presence_penalty": 1.5, "num_predict": 1024,
                        "num_ctx": self.contexto},
        }
        if self.pensar is not None:
            cuerpo["think"] = self.pensar
        return _pedir(f"{self.url}/api/chat", cuerpo)["message"]

    def _sistema(self) -> str:
        ahora = datetime.now()
        partes = [
            PERSONALIDAD.format(nombre=self.nombre),
            f"Ahora es {DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} de {ahora.year}, {ahora:%H:%M}.",
            self._carpetas,
            self.herramientas.archivos.resumen(),
            f"Sobre vos: corrés con Ollama, con el modelo {self.modelo}"
            + (f"; mientras el usuario comparte pantalla responde {self.modelo_vision}, que puede ver imágenes. "
               if self.vision else ". ")
            + self._instalados,
        ]
        if self.como_llamarte:
            partes.append(f"Dirigite al usuario como «{self.como_llamarte}».")
        hechos = self.memoria.hechos()
        if hechos:
            partes.append("Lo que sabés del usuario (tu memoria):\n" + "\n".join(f"- {h}" for h in hechos))
        return "\n\n".join(partes)

    def _recortar(self) -> None:
        """Deja como mucho MAX_HISTORIAL mensajes, cortando siempre antes de un mensaje del usuario."""
        if len(self.historial) <= MAX_HISTORIAL:
            return
        inicio = len(self.historial) - MAX_HISTORIAL
        while inicio < len(self.historial) and self.historial[inicio]["role"] != "user":
            inicio += 1
        self.historial = self.historial[inicio:]
