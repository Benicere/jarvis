"""Ventana de Jarvis: la página de la carpeta ui, abierta como app de Edge, que habla con Python por un servidor local.

Python -> ventana: Server-Sent Events en /eventos (un JSON por evento).
Ventana -> Python: POST a /enviar (lo que escribís), /accion (botones) y /pantalla (cuadros de la pantalla compartida).
Solo atiende a la ventana que abrió: exige el host 127.0.0.1 y un token nuevo en cada arranque.
"""
import json
import os
import queue
import secrets
import subprocess
import threading
import time
import webbrowser
from collections import deque
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

RAIZ = Path(__file__).resolve().parent
ARCHIVOS = {  # lo único que sirve el servidor
    "/": (RAIZ / "ui" / "index.html", "text/html; charset=utf-8"),
    "/hud.css": (RAIZ / "ui" / "hud.css", "text/css; charset=utf-8"),
    "/hud.js": (RAIZ / "ui" / "hud.js", "text/javascript; charset=utf-8"),
    "/fuentes/saira.woff2": (RAIZ / "ui" / "fuentes" / "saira.woff2", "font/woff2"),
    "/vendor/highlight.min.js": (RAIZ / "ui" / "vendor" / "highlight.min.js", "text/javascript; charset=utf-8"),
    "/favicon.ico": (RAIZ / "jarvis.ico", "image/x-icon"),
}
MAX_CUERPO = 8 * 1024 * 1024
ESPERA_CIERRE = 4  # segundos sin la ventana conectada para dar a Jarvis por cerrado (una recarga tarda menos)
# Se repiten si la ventana se recarga: los de la charla, todos; de los demás, el último de cada tipo.
DE_LA_CHARLA = {"mensaje", "herramienta", "resultado", "confirmar", "confirmado"}
FIJOS = {"info", "estado", "recordatorios", "memoria", "espacio", "archivo"}


def _buscar_navegador() -> str | None:
    for variable, ruta in (("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
                           ("ProgramFiles", "Microsoft/Edge/Application/msedge.exe"),
                           ("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
                           ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe")):
        candidato = Path(os.environ.get(variable, ""), ruta)
        if candidato.is_file():
            return str(candidato)
    return None


class Interfaz:
    """Lo mismo que muestra la Consola, pero en la ventana. Jarvis le habla con los mismos métodos."""

    def __init__(self, cola: queue.Queue, perfil: Path):
        self.cola = cola
        self.perfil = perfil  # perfil de Edge solo para esta ventana, así no se mezcla con tu navegador
        self.al_accionar = lambda accion, valor: None  # botones de la ventana; lo conecta Jarvis
        self.captura = None  # último JPEG de la pantalla compartida
        self._token = secrets.token_urlsafe(24)
        self._clientes: list[queue.Queue] = []
        self._fijos = {}  # último evento de cada tipo que describe un estado (info, estado, recordatorios...)
        self._charla = deque(maxlen=300)
        self._candado = threading.Lock()
        self._confirmaciones = 0
        self._hubo_ventana = False
        self._servidor = ThreadingHTTPServer(("127.0.0.1", 0), _Manejador)
        self._servidor.interfaz = self
        self.host = f"127.0.0.1:{self._servidor.server_port}"
        threading.Thread(target=self._servidor.serve_forever, daemon=True, name="interfaz").start()

    # --- Ventana

    def abrir(self) -> None:
        url = f"http://{self.host}/?t={self._token}"
        navegador = _buscar_navegador()
        if navegador is None:
            webbrowser.open(url)
            return
        self.perfil.mkdir(parents=True, exist_ok=True)
        subprocess.Popen([
            navegador, f"--app={url}", f"--user-data-dir={self.perfil}", "--window-size=1360,860",
            "--no-first-run", "--no-default-browser-check", "--hide-crash-restore-bubble", "--disable-background-mode",
            "--disable-features=Translate,msEdgeSidebarV2,msUndersideButton",
        ])

    def cerrar(self) -> None:
        """Le pide a la página que se cierre y espera que se desconecte. Al proceso de Edge no se lo puede
        esperar: el que se lanza le pasa la ventana a otro y termina enseguida."""
        self._emitir("cerrar")
        limite = time.monotonic() + 3
        while self._clientes and time.monotonic() < limite:
            time.sleep(0.1)

    # --- Lo que Jarvis muestra (los mismos métodos que la Consola)

    def mensaje(self, quien: str, texto: str) -> None:
        """quien: vos, jarvis, sistema o error."""
        self._emitir("mensaje", quien=quien, texto=texto)

    def herramienta(self, nombre: str, detalle: str) -> None:
        self._emitir("herramienta", nombre=nombre, detalle=detalle)

    def estado(self, clave: str) -> None:
        self._emitir("estado", clave=clave)

    def info(self, **datos) -> None:
        self._emitir("info", **datos)

    def recordatorios(self, lista: list[dict]) -> None:
        self._emitir("recordatorios", lista=lista)

    def memoria(self, hechos: list[dict]) -> None:
        self._emitir("memoria", hechos=hechos)

    def confirmacion(self, pregunta: str, detalle: str) -> int:
        with self._candado:
            self._confirmaciones += 1
            numero = self._confirmaciones
        self._emitir("confirmar", id=numero, pregunta=pregunta, detalle=detalle)
        return numero

    def confirmacion_resuelta(self, numero: int, respuesta: bool | None) -> None:
        self._emitir("confirmado", id=numero, respuesta=respuesta)

    def resultado(self, rutas: list[str]) -> None:
        self._emitir("resultado", rutas=rutas)

    def espacio(self, ruta: str, nombre: str) -> None:
        self._emitir("espacio", ruta=ruta, nombre=nombre)

    def carpeta(self, ruta: str, entradas: list[dict]) -> None:
        self._emitir("carpeta", ruta=ruta, entradas=entradas)

    def archivo(self, **datos) -> None:
        """ruta, nombre, texto (None si no se puede mostrar), error, origen (vos, jarvis o disco) y cambios."""
        self._emitir("archivo", **datos)

    def voz(self, envolvente: list[float], paso: float) -> None:
        self._emitir("voz", envolvente=envolvente, paso=paso)

    def mic(self, nivel: float) -> None:
        self._emitir("mic", nivel=nivel)

    # --- Reparto de eventos

    def _emitir(self, tipo: str, **datos) -> None:
        datos = {"tipo": tipo, "hora": datetime.now().strftime("%H:%M"), **datos}
        evento = json.dumps(datos, ensure_ascii=False)
        with self._candado:
            if tipo in DE_LA_CHARLA:
                self._charla.append(evento)
            elif tipo in FIJOS:
                self._fijos[tipo] = evento
            for cliente in self._clientes:
                cliente.put(evento)

    def _suscribir(self) -> queue.Queue:
        cliente = queue.Queue()
        with self._candado:
            cliente.put(json.dumps({"tipo": "inicio"}))  # la página limpia lo que tenía y se redibuja
            for evento in [*self._fijos.values(), *self._charla]:
                cliente.put(evento)
            cliente.put(json.dumps({"tipo": "al_dia"}))  # lo que llegue después es nuevo, no repetido
            self._clientes.append(cliente)
            self._hubo_ventana = True
        return cliente

    def _desuscribir(self, cliente: queue.Queue) -> None:
        with self._candado:
            self._clientes.remove(cliente)
            if not self._clientes:
                threading.Timer(ESPERA_CIERRE, self._quizas_cerrada).start()

    def _quizas_cerrada(self) -> None:
        with self._candado:
            if self._hubo_ventana and not self._clientes:
                self.cola.put(("salir", "ventana"))


class _Manejador(BaseHTTPRequestHandler):
    server: ThreadingHTTPServer

    def log_message(self, *args) -> None:
        pass

    @property
    def interfaz(self) -> Interfaz:
        return self.server.interfaz

    def _autorizado(self) -> bool:
        """El host evita que otra página llegue acá con un DNS trucho; el token, que le mande cosas a Jarvis."""
        token = self.headers.get("X-Jarvis") or parse_qs(urlsplit(self.path).query).get("t", [""])[0]
        return (self.headers.get("Host") == self.interfaz.host
                and secrets.compare_digest(token.encode(), self.interfaz._token.encode()))

    def _responder(self, codigo: int, cuerpo: bytes = b"", tipo: str = "text/plain; charset=utf-8") -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self) -> None:
        ruta = urlsplit(self.path).path
        if self.headers.get("Host") != self.interfaz.host:
            return self._responder(403)
        if ruta == "/eventos":
            return self._eventos() if self._autorizado() else self._responder(403)
        if ruta not in ARCHIVOS:
            return self._responder(404)
        archivo, tipo = ARCHIVOS[ruta]
        self._responder(200, archivo.read_bytes(), tipo)

    def do_POST(self) -> None:
        if not self._autorizado():
            return self._responder(403)
        largo = int(self.headers.get("Content-Length") or 0)
        if largo > MAX_CUERPO:
            return self._responder(413)
        cuerpo = self.rfile.read(largo)
        ruta = urlsplit(self.path).path
        interfaz = self.interfaz
        try:
            if ruta == "/pantalla":
                if cuerpo[:2] == b"\xff\xd8":  # JPEG
                    interfaz.captura = cuerpo
            elif ruta == "/enviar":
                texto = str(json.loads(cuerpo).get("texto", "")).strip()
                if texto:
                    interfaz.mensaje("vos", texto)
                    interfaz.cola.put(("teclado", texto))
            elif ruta == "/accion":
                datos = json.loads(cuerpo)
                interfaz.al_accionar(str(datos.get("accion")), datos.get("valor"))
            else:
                return self._responder(404)
        except Exception as e:  # un botón que falla no tiene que tirar el servidor
            interfaz.mensaje("error", f"No pude hacer eso: {e}")
            return self._responder(500)
        self._responder(204)

    def _eventos(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        cliente = self.interfaz._suscribir()
        try:
            while True:
                try:
                    evento = cliente.get(timeout=1)
                    self.wfile.write(f"data: {evento}\n\n".encode())
                except queue.Empty:
                    self.wfile.write(b": sigo\n\n")  # si la ventana se cerró, esto falla y se entera
                self.wfile.flush()
        except OSError:
            pass
        finally:
            self.interfaz._desuscribir(cliente)
