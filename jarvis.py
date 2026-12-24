"""Jarvis: asistente personal por voz y texto que corre en tu PC con un modelo local de Ollama.

    Jarvis.bat                      abre la ventana: llamada (micrófono y pantalla) + chat
    Jarvis.bat --consola            en la terminal, atento a la palabra "Jarvis"
    Jarvis.bat --texto              sin voz ni micrófono
    Jarvis.bat --microfonos         lista los micrófonos
    Jarvis.bat --probar-microfono   muestra el volumen para calibrar el "umbral"
"""
import argparse
import ctypes
import json
import os
import queue
import random
import re
import sys
import threading
import time
import traceback
import urllib.error
import webbrowser
import winsound
from pathlib import Path

from archivos import Archivos
from cerebro import Cerebro
from herramientas import Herramientas
from memoria import Memoria
from util import normalizar

RAIZ = Path(__file__).resolve().parent

CIAN, GRIS, AMARILLO, ROJO, FIN = "\033[96m", "\033[90m", "\033[93m", "\033[91m", "\033[0m"
PROMPT = "> "

SALIDAS = {"/salir", "salir", "chau", "adios", "chau jarvis", "adios jarvis", "apagate", "desconectate", "hasta luego"}
AFIRMATIVO = re.compile(r"\W*(si|dale|ok|okey|okay|confirmo|confirmado|hacelo|adelante|de una|claro|obvio|yes|s)\b")
SALUDOS = ("A su servicio. ¿En qué te ayudo?", "Sistemas en línea. ¿Qué necesitás?", "Todo listo por acá. ¿Qué hacemos?")
LLEGADAS = ("Acá estoy.", "Te escucho.", "Conectado. Decime.")
DESPEDIDAS = ("Hasta luego.", "Me desconecto. Cualquier cosa, acá estoy.", "Apagando sistemas. Nos vemos.")
AYUDA = ("Comandos: /nuevo (empieza una charla nueva), /memoria (lo que sé de vos), "
         "/voz (silencia o activa mi voz), /oido (pausa o activa el micrófono), /salir")
# Estados que no dependen de lo que esté haciendo Jarvis, sino de la llamada y el micrófono.
ESTADOS_BASE = {"inactivo", "escuchando", "mic_apagado", "sin_mic", "transcribiendo"}


class Consola:
    """Salida por la terminal (--consola). Tiene los mismos métodos que la ventana (interfaz.Interfaz)."""
    captura = None  # en la consola no se comparte pantalla

    def __init__(self, nombre: str):
        self.nombre = nombre
        self._candado = threading.Lock()

    def _linea(self, texto: str, color: str = "") -> None:
        """Imprime una línea y vuelve a dibujar el prompt, aunque se llame desde otro hilo."""
        with self._candado:
            sys.stdout.write(f"\r\033[K{color}{texto}{FIN}\n{PROMPT}")
            sys.stdout.flush()

    def mensaje(self, quien: str, texto: str) -> None:
        if quien == "jarvis":
            self._linea(f"{self.nombre}: {texto}", CIAN)
        elif quien == "vos":
            self._linea(f"Vos: {texto}")
        else:
            self._linea(texto, ROJO if quien == "error" else GRIS)

    def herramienta(self, nombre: str, detalle: str) -> None:
        self._linea(f"  ↳ {nombre}({detalle})", GRIS)

    def estado(self, clave: str) -> None:
        if clave == "pensando":  # pasajero: la próxima línea lo pisa
            with self._candado:
                sys.stdout.write(f"\r\033[K{GRIS}pensando...{FIN}")
                sys.stdout.flush()

    def confirmacion(self, pregunta: str, detalle: str) -> int:
        if detalle:
            self._linea(detalle, AMARILLO)
        self.mensaje("jarvis", pregunta)
        self._linea("(sí / no)", AMARILLO)
        return 0

    def confirmacion_resuelta(self, numero: int, respuesta: bool | None) -> None:
        if respuesta is None:
            self._linea("Sin respuesta: lo tomo como un no.", GRIS)

    def _nada(self, *args, **kwargs) -> None:
        pass

    info = recordatorios = memoria = voz = mic = cerrar = espacio = carpeta = archivo = resultado = _nada


class Jarvis:
    def __init__(self, config: dict, pantalla, cola: queue.Queue, solo_texto: bool, consola: bool):
        self.config = config
        self.nombre = config.get("nombre", "Jarvis")
        self.pantalla = pantalla
        self.cola = cola  # (fuente, texto) de teclado, voz, botones y recordatorios
        self.consola = consola
        self.memoria = Memoria(RAIZ / "datos" / "memoria.json")
        self.archivos = Archivos(config, pantalla, self._guardar_config)
        self.herramientas = Herramientas(config, self.memoria, self.confirmar, self.archivos)
        self.cerebro = Cerebro(config, self.herramientas, self.memoria, self._aviso_herramienta,
                               self._resultado_herramienta)
        conf_voz, conf_oido = config.get("voz", {}), config.get("oido", {})
        self.ventana = float(conf_oido.get("ventana_seguimiento", 8))
        self.en_llamada = consola  # en la consola habla y escucha siempre (con la palabra clave)
        self.silenciado = False  # tu micrófono, como en Discord: se puede silenciar antes de entrar
        self.compartiendo = False
        self._estado = "iniciando"
        self._candado = threading.Lock()
        self._paneles = {}  # lo último que se mandó de recordatorios y memoria
        self._microfonos = []
        self.boca = self.oido = None
        if not solo_texto and conf_voz.get("activa", True):
            try:
                from voz import Boca
                self.boca = Boca(conf_voz, RAIZ)
                self.boca.al_reproducir = pantalla.voz
            except Exception as e:
                pantalla.mensaje("error", f"No pude cargar la voz ({e}); sigo solo con texto.")
        if not solo_texto and conf_oido.get("activo", True):
            from voz import Oido, microfonos
            self.oido = Oido(conf_oido, cola, self.boca, self._aviso_oido, requiere_palabra=consola)
            self.oido.reportar = self._reporte_oido
            self._microfonos = [nombre for _, nombre in microfonos() if "Sound Mapper" not in nombre]
        pantalla.al_accionar = self.accionar

    # --- Hablar, escuchar y mostrar

    def decir(self, texto: str, siempre: bool = False) -> None:
        """Lo muestra y, si estás en la llamada (o con `siempre`), lo dice en voz alta."""
        self.pantalla.mensaje("jarvis", texto)
        self._hablar(texto, siempre)
        self._poner_estado(self._estado_base())

    def _hablar(self, texto: str, siempre: bool = False) -> None:
        if self.boca and not self.boca.silenciada and (self.en_llamada or siempre):
            self._poner_estado("hablando")
            try:
                self.boca.decir(texto)
            except Exception as e:
                self.pantalla.mensaje("error", f"Falló la voz: {e}")

    def confirmar(self, pregunta: str, detalle: str = "") -> bool:
        numero = self.pantalla.confirmacion(pregunta, detalle)
        self._hablar(pregunta)
        self._poner_estado("confirmando")
        if self.oido:
            self.oido.escuchar_libre(60)
        respuesta = self._esperar_respuesta(60)  # un minuto: a veces hay que leer un cambio antes de decidir
        aceptado = respuesta is not None and bool(AFIRMATIVO.match(normalizar(respuesta)))
        self.pantalla.confirmacion_resuelta(numero, None if respuesta is None else aceptado)
        self._poner_estado("pensando")
        return aceptado

    def _esperar_respuesta(self, segundos: float) -> str | None:
        """Espera lo próximo que diga, escriba o toque el usuario; lo demás que llegue queda en la cola."""
        limite, apartados = time.monotonic() + segundos, []
        try:
            while (resto := limite - time.monotonic()) > 0:
                try:
                    fuente, texto = self.cola.get(timeout=resto)
                except queue.Empty:
                    break
                if fuente in ("teclado", "voz", "confirmacion"):
                    if fuente == "voz":
                        self.pantalla.mensaje("vos", texto)
                    return texto
                apartados.append((fuente, texto))
            return None
        finally:
            for evento in apartados:
                self.cola.put(evento)

    def _estado_base(self) -> str:
        if not self.en_llamada:
            return "inactivo"
        if not self.oido:
            return "sin_mic"
        return "mic_apagado" if self.silenciado else "escuchando"

    def _aplicar_microfono(self) -> None:
        if self.oido:
            self.oido.activar(self.en_llamada and not self.silenciado)

    def _poner_estado(self, clave: str) -> None:
        with self._candado:
            self._estado = clave
            self.pantalla.estado(clave)

    def _publicar_info(self) -> None:
        oido = self.oido
        self.pantalla.info(
            nombre=self.nombre, usuario=self.cerebro.como_llamarte, modelo=self.cerebro.modelo,
            vision=self.cerebro.vision, modelo_vision=self.cerebro.modelo_vision,
            voz=self.boca is not None, sordo=bool(self.boca and self.boca.silenciada),
            oido=oido.estado if oido else "no", mic=bool(oido) and not self.silenciado,
            microfono=oido.microfono if oido else "", microfonos=self._microfonos,
            umbral=oido.umbral_min if oido else 0.01, en_llamada=self.en_llamada, compartiendo=self.compartiendo)

    def _sincronizar_paneles(self) -> None:
        for tipo, datos in (("recordatorios", self.memoria.recordatorios()), ("memoria", self.memoria.hechos_panel())):
            if self._paneles.get(tipo) != datos:
                self._paneles[tipo] = datos
                getattr(self.pantalla, tipo)(datos)

    def _aviso_herramienta(self, nombre: str, argumentos) -> None:
        if not isinstance(argumentos, dict):
            detalle = str(argumentos)
        elif "ruta" in argumentos:  # las de archivos: el contenido se ve en el panel
            detalle = str(argumentos["ruta"])
        else:
            detalle = ", ".join(str(v) for v in argumentos.values())
        self.pantalla.herramienta(nombre, detalle)

    def _resultado_herramienta(self, nombre: str, resultado: str) -> None:
        """Lo que encuentra buscar_archivos aparece en el chat para abrirlo con un clic (el modelo no siempre lo dice)."""
        if nombre == "buscar_archivos" and resultado.startswith("Encontré"):
            self.pantalla.resultado([r for r in resultado.split("\n")[1:] if not r.startswith("(")])

    def _guardar_config(self) -> None:
        (RAIZ / "config.json").write_text(json.dumps(self.config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def _aviso_oido(self, texto: str) -> None:
        self.pantalla.mensaje("sistema", texto)
        self._publicar_info()

    def _reporte_oido(self, tipo: str, valor) -> None:
        if tipo == "nivel":
            self.pantalla.mic(valor)
        elif tipo == "listo":
            self._publicar_info()
        elif tipo == "transcribiendo":
            with self._candado:
                if valor and self._estado == "escuchando":
                    self._estado = "transcribiendo"
                elif not valor and self._estado == "transcribiendo":
                    self._estado = self._estado_base()
                else:
                    return
                self.pantalla.estado(self._estado)

    # --- Botones de la ventana (corren en el hilo del servidor: lo que tarda va por la cola)

    def accionar(self, accion: str, valor) -> None:
        if self._accion_archivos(accion, valor):
            return
        if accion == "llamada":
            self.en_llamada = bool(valor)
            self._aplicar_microfono()
            if self.en_llamada:
                self.cola.put(("unido", ""))
            elif self.boca:
                self.boca.callar()
        elif accion == "mic" and self.oido:
            self.silenciado = not valor
            self._aplicar_microfono()
        elif accion == "sordo" and self.boca:
            self.boca.silenciada = bool(valor)
            if self.boca.silenciada:
                self.boca.callar()
        elif accion == "compartir":
            self.compartiendo = bool(valor)
            if not self.compartiendo:
                self.pantalla.captura = None
            elif not self.cerebro.vision:
                modelo = self.cerebro.modelo_vision or "qwen3.5:9b"
                self.pantalla.mensaje("error", f"Para ver tu pantalla necesito un modelo con visión. "
                                               f"Bajalo con «ollama pull {modelo}» y reiniciame.")
            self.cerebro.precalentar(vision=self.compartiendo)
        elif accion == "confirmar":
            self.cola.put(("confirmacion", "si" if valor else "no"))
        elif accion == "nuevo":
            self.cola.put(("comando", "/nuevo"))
        elif accion == "olvidar":
            self.memoria.quitar_hechos({str(valor)})
        elif accion == "cancelar_recordatorio":
            self.memoria.quitar_recordatorios({str(valor)})
        elif accion == "microfono" and self.oido:
            self.oido.cambiar_microfono(str(valor))
            self._guardar_config()
        elif accion == "abrir_enlace" and re.match(r"https?://", str(valor)):
            webbrowser.open(str(valor))  # en tu navegador de siempre, no en la ventana de Jarvis
        else:
            return
        self._publicar_info()
        self._sincronizar_paneles()
        with self._candado:
            if self._estado in ESTADOS_BASE:
                self._estado = self._estado_base()
                self.pantalla.estado(self._estado)

    def _accion_archivos(self, accion: str, valor) -> bool:
        """Botones del panel de archivos. Devuelve False si la acción no es de acá."""
        archivos = self.archivos
        if accion == "listar":
            archivos.listar(str(valor))
        elif accion == "plegar":
            archivos.plegar(str(valor))
        elif accion == "abrir_archivo":
            archivos.abrir(str(valor))
        elif accion == "abrir_ruta":  # un resultado de búsqueda: si es carpeta, pasa a ser la de trabajo
            if os.path.isdir(str(valor)):
                archivos.cambiar_raiz(str(valor))
            else:
                archivos.abrir(str(valor))
        elif accion == "elegir_carpeta":
            threading.Thread(target=archivos.elegir_raiz, daemon=True).start()
        elif accion == "vscode":
            archivos.abrir_en_vscode()
        else:
            return False
        return True

    # --- Hilos de fondo

    def _leer_teclado(self) -> None:
        while True:
            try:
                linea = input(PROMPT)
            except (EOFError, KeyboardInterrupt):
                self.cola.put(("salir", ""))
                return
            if linea.strip():
                self.cola.put(("teclado", linea.strip()))

    def _vigilar(self) -> None:
        """Avisa los recordatorios vencidos y mantiene al día los paneles de la ventana."""
        while True:
            for recordatorio in self.memoria.vencidos():
                self.cola.put(("recordatorio", recordatorio["mensaje"]))
            self._sincronizar_paneles()
            time.sleep(2)

    # --- Bucle principal

    def correr(self) -> None:
        if self.consola:
            voz = self.boca.motor if self.boca else "apagada"
            oido = "activado" if self.oido else "apagado"
            print(f"\n{CIAN}  J.A.R.V.I.S.{FIN}{GRIS}  ·  modelo {self.cerebro.modelo}  ·  voz {voz}  ·  oído {oido}{FIN}")
            print(f"{GRIS}  Escribí o hablá. {AYUDA}{FIN}\n")
        self._poner_estado("iniciando")
        self._publicar_info()
        error = self.cerebro.preparar()
        if error:
            self.pantalla.mensaje("error", error)
        tareas = [self.herramientas.precargar, self._vigilar] + ([self._leer_teclado] if self.consola else [])
        for tarea in tareas:
            threading.Thread(target=tarea, daemon=True).start()
        if not self.consola:
            self.archivos.iniciar()
        if self.oido:
            self.oido.iniciar(activo=self.en_llamada)  # en la ventana, el micrófono se abre al unirte a la llamada
        self._publicar_info()
        self.decir(random.choice(SALUDOS))

        cerrada = False
        while True:
            try:
                fuente, texto = self.cola.get(timeout=0.5)  # con timeout para que Ctrl+C funcione
            except queue.Empty:
                continue
            if fuente == "salir":
                cerrada = texto == "ventana"
                break
            if fuente == "recordatorio":
                winsound.MessageBeep()
                self.decir(f"Recordatorio: {texto}", siempre=True)
                continue
            if fuente == "llamado":
                self.decir(random.choice(("¿Sí?", "Te escucho.", "Decime.")))
                self.oido.escuchar_libre(self.ventana)
                continue
            if fuente == "unido":
                self._hablar(random.choice(LLEGADAS))
                self._poner_estado(self._estado_base())
                continue
            if fuente == "comando":
                self._comando(texto)
                continue
            if fuente == "confirmacion":
                continue  # un botón de una confirmación que ya venció
            if fuente == "voz":
                self.pantalla.mensaje("vos", texto)
            clave = re.sub(r"[^\w\s/]", "", normalizar(texto)).strip()
            if clave in SALIDAS:
                break
            if clave.startswith("/"):
                self._comando(clave)
                continue
            self._conversar(texto, fuente)
        if not cerrada:
            self.decir(random.choice(DESPEDIDAS))

    def _conversar(self, texto: str, fuente: str) -> None:
        self._poner_estado("pensando")
        captura = self.pantalla.captura if self.compartiendo else None
        try:
            respuesta = self.cerebro.responder(texto, captura)
        except urllib.error.HTTPError as e:
            self.pantalla.mensaje("error", f"Ollama respondió {e.code}: {e.read().decode(errors='replace')}")
            respuesta = "El modelo devolvió un error. Te dejé el detalle en pantalla."
        except OSError as e:
            self.pantalla.mensaje("error", f"Error de conexión: {e}")
            respuesta = "No logro comunicarme con Ollama. Fijate que esté abierto."
        self._sincronizar_paneles()  # por si creó un recordatorio o guardó algo
        self.decir(respuesta)
        if self.oido and fuente == "voz":
            self.oido.escuchar_libre(self.ventana)  # para seguir la charla sin repetir "Jarvis"

    def _comando(self, clave: str) -> None:
        if clave == "/nuevo":
            self.cerebro.historial.clear()
            self.pantalla.mensaje("sistema", "Charla nueva: olvidé esta conversación (la memoria permanente sigue).")
        elif clave == "/memoria":
            hechos = self.memoria.hechos()
            self.pantalla.mensaje("sistema", "\n".join(f"- {h}" for h in hechos) if hechos else
                                  "Todavía no guardé nada sobre vos.")
        elif clave == "/voz" and self.boca:
            self.accionar("sordo", not self.boca.silenciada)
            self.pantalla.mensaje("sistema", "Voz silenciada." if self.boca.silenciada else "Voz activada.")
        elif clave == "/oido" and self.oido:
            self.accionar("mic", self.silenciado)
            self.pantalla.mensaje("sistema", "Micrófono en pausa." if self.silenciado else "Micrófono activado.")
        else:
            self.pantalla.mensaje("sistema", AYUDA)


_unico = None  # mientras exista, Windows sabe que Jarvis ya está abierto


def _ya_abierto() -> bool:
    global _unico
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _unico = kernel32.CreateMutexW(None, False, "Local\\Jarvis-asistente")
    return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS


def _cartel(texto: str) -> None:
    """Para avisar algo cuando no hay consola (abierto desde el acceso directo)."""
    ctypes.windll.user32.MessageBoxW(None, texto, "Jarvis", 0x40)


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis, tu asistente personal.")
    parser.add_argument("--consola", action="store_true", help="en la terminal, atento a la palabra clave")
    parser.add_argument("--texto", action="store_true", help="solo texto, sin voz ni micrófono")
    parser.add_argument("--microfonos", action="store_true", help="lista los micrófonos")
    parser.add_argument("--probar-microfono", action="store_true", help="muestra el volumen para calibrar el umbral")
    args = parser.parse_args()
    terminal = args.consola or args.microfonos or args.probar_microfono
    if sys.stdout is None:  # abierto con pythonw, sin consola: lo que se imprima va a un registro
        (RAIZ / "datos").mkdir(exist_ok=True)
        sys.stdout = sys.stderr = open(RAIZ / "datos" / "jarvis.log", "a", encoding="utf-8", buffering=1)
    elif terminal:
        os.system("")  # activa los colores en la consola de Windows
    pantalla = None
    try:
        config = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
        if args.microfonos:
            from voz import listar_microfonos
            listar_microfonos()
        elif args.probar_microfono:
            from voz import probar_microfono
            probar_microfono(config.get("oido", {}))
        elif _ya_abierto():
            if args.consola:
                print("Jarvis ya está abierto.")
            else:
                _cartel("Jarvis ya está abierto.")
        else:
            cola = queue.Queue()
            if args.consola:
                pantalla = Consola(config.get("nombre", "Jarvis"))
            else:
                from interfaz import Interfaz
                pantalla = Interfaz(cola, RAIZ / "datos" / "ventana")
                pantalla.abrir()
            Jarvis(config, pantalla, cola, args.texto, args.consola).correr()
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
        if not terminal:
            _cartel(f"Jarvis se cerró por un error:\n\n{traceback.format_exc(limit=2)}\nEl detalle completo está en "
                    f"datos\\jarvis.log si lo abriste desde el acceso directo.")
    if pantalla:
        pantalla.cerrar()
    if terminal:
        print(FIN)
    sys.stdout.flush()
    os._exit(0)  # el hilo del teclado queda bloqueado en input(); se corta acá


if __name__ == "__main__":
    main()
