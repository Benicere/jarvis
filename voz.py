"""Voz de Jarvis: la Boca (texto a voz) y el Oído (micrófono a texto, atento a la palabra clave)."""
import asyncio
import io
import queue
import re
import sys
import threading
import time
from collections import deque
from pathlib import Path

import numpy as np
import sounddevice as sd

from util import normalizar

FRECUENCIA = 16000
BLOQUE = 480  # 30 ms de audio
PASO_ENVOLVENTE = 0.04  # segundos por punto de la envolvente que anima la ventana

# Cómo suele transcribir Whisper la palabra clave cuando no la entiende bien.
VARIANTES_PALABRA = {
    "jarvis": ["jarvis", "yarvis", "jarbis", "yarbis", "charvis", "harvis", "llarvis", "sharvis", "shervis",
               "jervis", "yervis", "jarviz", "yarviz", "garvis", "farvis", "faris", "jarvi", "yarvi"],
}
# Frases que Whisper inventa con ruido de fondo.
ALUCINACIONES = ("amara.org", "subtitulos", "suscribete", "gracias por ver", "gracias por mirar", "nos vemos en el proximo")
PUNTUACION = " ,.;:!¡?¿-"


def preparar_para_voz(texto: str) -> str:
    texto = re.sub(r"https?://\S+", "", texto)
    texto = re.sub(r"[*_#`>|~]", "", texto)
    texto = texto.replace("°C", " grados").replace("°", " grados").replace("%", " por ciento")
    texto = texto.replace("km/h", " kilómetros por hora")
    texto = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", texto)
    return re.sub(r"\s+", " ", texto).strip()


def efecto_ia(audio: np.ndarray, frecuencia: int) -> np.ndarray:
    """Brillo metálico leve (la voz doblada a 9 ms) y un eco corto, para que suene a IA."""
    salida = np.concatenate([audio, np.zeros(int(0.2 * frecuencia), np.float32)])
    original = salida.copy()
    for ms, ganancia in ((9, 0.35), (47, 0.16), (101, 0.08), (163, 0.04)):
        retraso = int(ms / 1000 * frecuencia)
        salida[retraso:] += ganancia * original[:-retraso]
    return (salida * 0.9 / max(np.abs(salida).max(), 1e-6)).astype(np.float32)


def envolvente(audio: np.ndarray, frecuencia: int) -> list[float]:
    """Volumen de la voz cada PASO_ENVOLVENTE segundos, de 0 a 1, para que la ventana lo anime al ritmo del audio."""
    tramo = int(frecuencia * PASO_ENVOLVENTE)
    cantidad = len(audio) // tramo
    rms = np.sqrt((audio[:cantidad * tramo].reshape(cantidad, tramo) ** 2).mean(axis=1))
    return np.round(rms / max(float(rms.max(initial=0)), 1e-6), 3).tolist()


class Boca:
    """Texto a voz con Edge (online, voces neuronales de Microsoft) o Piper (offline, y respaldo si no hay internet)."""

    def __init__(self, config: dict, raiz: Path):
        self.motor = config.get("motor", "piper")
        self.edge_voz = config.get("edge_voz", "es-MX-JorgeNeural")
        self.tono = config.get("tono", "+0Hz")
        self.velocidad = float(config.get("velocidad", 1.0))
        self.efecto_ia = bool(config.get("efecto_ia", False))
        self.ruta_piper = raiz / config.get("piper_modelo", "voces/es_MX-ald-medium.onnx")
        self.hablando = threading.Event()
        self.silenciada = False
        self.al_reproducir = None  # recibe la envolvente de cada frase justo antes de que suene
        self._piper = None
        self._aviso_edge = False
        if self.motor == "piper":
            self._cargar_piper()

    def _cargar_piper(self):
        if self._piper is None:
            from piper import PiperVoice, SynthesisConfig
            self._piper = PiperVoice.load(self.ruta_piper)
            self._ajustes = SynthesisConfig(length_scale=self._piper.config.length_scale / self.velocidad)
        return self._piper

    def decir(self, texto: str) -> None:
        texto = preparar_para_voz(texto)
        if not texto or self.silenciada:
            return
        self.hablando.set()
        try:
            audio = None
            if self.motor == "edge":
                try:
                    audio, frecuencia = self._sintetizar_edge(texto)
                    self._aviso_edge = False
                except Exception as e:  # sin internet (u otra falla de Edge): sigue con la voz local
                    if not self._aviso_edge:  # un aviso por racha de fallas, para no llenar el log sin internet
                        print(f"Voz de Edge no disponible ({type(e).__name__}: {e}); uso Piper.", file=sys.stderr)
                        self._aviso_edge = True
            if audio is None:
                audio, frecuencia = self._sintetizar_piper(texto)
            if self.efecto_ia:
                audio = efecto_ia(audio, frecuencia)
            if self.silenciada:  # lo silenciaron mientras se generaba el audio
                return
            if self.al_reproducir:
                self.al_reproducir(envolvente(audio, frecuencia), PASO_ENVOLVENTE)
            sd.play(np.concatenate([audio, np.zeros(frecuencia // 5, np.float32)]), frecuencia)  # el silencio evita que se corte el final
            sd.wait()
        finally:
            self.hablando.clear()

    def callar(self) -> None:
        """Corta lo que está diciendo."""
        if self.hablando.is_set():
            sd.stop()

    def _sintetizar_piper(self, texto: str) -> tuple[np.ndarray, int]:
        voz = self._cargar_piper()
        audio = np.concatenate([trozo.audio_float_array for trozo in voz.synthesize(texto, self._ajustes)])
        return audio.astype(np.float32), voz.config.sample_rate

    def _sintetizar_edge(self, texto: str) -> tuple[np.ndarray, int]:
        import av
        import edge_tts
        comunicacion = dict(voice=self.edge_voz, rate=f"{round((self.velocidad - 1) * 100):+d}%", pitch=self.tono)

        async def bajar_mp3():
            partes = []
            async for mensaje in edge_tts.Communicate(texto, **comunicacion).stream():
                if mensaje["type"] == "audio":
                    partes.append(mensaje["data"])
            return b"".join(partes)

        for intento in range(3):
            try:
                mp3 = asyncio.run(bajar_mp3())
                break
            except edge_tts.exceptions.NoAudioReceived:  # el servicio falla de vez en cuando y anda al reintentar
                if intento == 2:
                    raise
                time.sleep(0.3)
        frecuencia = 24000
        with av.open(io.BytesIO(mp3)) as archivo:
            conversor = av.AudioResampler(format="flt", layout="mono", rate=frecuencia)
            cuadros = [c for cuadro in archivo.decode(audio=0) for c in conversor.resample(cuadro)]
            cuadros += conversor.resample(None)  # lo que quedó en el conversor
        return np.concatenate([c.to_ndarray().ravel() for c in cuadros]).astype(np.float32), frecuencia


def _api_mme() -> int | None:
    """MME es la API de audio de Windows que convierte sola a 16 kHz y no repite dispositivos."""
    return next((i for i, h in enumerate(sd.query_hostapis()) if h["name"] == "MME"), None)


def microfonos() -> list[tuple[int, str]]:
    mme = _api_mme()
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0 and mme in (None, d["hostapi"])]


def buscar_microfono(nombre: str | None) -> int | None:
    if not nombre:
        return None
    for i, nombre_completo in microfonos():
        if nombre.lower() in nombre_completo.lower():
            return i
    raise ValueError(f"no hay un micrófono que contenga '{nombre}' (mirá: Jarvis.bat --microfonos)")


def listar_microfonos() -> None:
    predeterminado = sd.default.device[0]
    for i, nombre in microfonos():
        print(f"{'*' if i == predeterminado else ' '} {nombre}")
    print('\n* = predeterminado. Para usar otro, poné parte del nombre en "oido" > "microfono" de config.json.')


def probar_microfono(config: dict) -> None:
    umbral = float(config.get("umbral", 0.01))
    print(f"Hablá y mirá el nivel. Umbral actual: {umbral}. Ctrl+C para terminar.\n")
    with sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32",
                        device=buscar_microfono(config.get("microfono"))) as entrada:
        while True:
            bloque, _ = entrada.read(BLOQUE * 5)
            nivel = float(np.sqrt(np.mean(bloque ** 2)))
            barra = "#" * min(50, int(nivel * 1000))
            print(f"\r{nivel:.4f} {'VOZ' if nivel > umbral else '   '} {barra:<50}", end="", flush=True)


class Oido:
    """Escucha el micrófono, corta frases por volumen y las transcribe con Whisper.
    Con `requiere_palabra` entrega a la cola solo lo que viene con la palabra clave, salvo durante una
    "ventana libre"; sin eso (la llamada de la ventana) entrega todo lo que se dice."""

    def __init__(self, config: dict, cola: queue.Queue, boca: Boca | None, avisar, requiere_palabra: bool = True):
        self.config = config
        self.requiere_palabra = requiere_palabra
        self.reportar = lambda tipo, valor: None  # ("nivel", volumen), ("transcribiendo", bool), ("listo", None)
        self.estado = "cargando"  # cargando, listo o error
        self.microfono = ""
        self.cola = cola
        self.boca = boca
        self.avisar = avisar
        self.palabra = config.get("palabra_clave", "jarvis")
        variantes = VARIANTES_PALABRA.get(normalizar(self.palabra), [normalizar(self.palabra)])
        self._patron = re.compile(r"\b(" + "|".join(map(re.escape, variantes)) + r")\b")
        self.umbral_min = float(config.get("umbral", 0.01))
        self.silencio_fin = float(config.get("silencio_fin", 0.8))
        self.activo = False
        self._entrada = None
        self._candado = threading.Lock()
        self._libre_hasta = 0.0
        self._sordo_hasta = 0.0
        self._sordo = False
        self._audio = queue.Queue()

    def escuchar_libre(self, segundos: float) -> None:
        """Durante unos segundos acepta lo que se diga aunque no empiece con la palabra clave."""
        self._libre_hasta = time.monotonic() + segundos

    def iniciar(self, activo: bool = True) -> None:
        """Carga Whisper de fondo. Con `activo` en False el micrófono queda cerrado hasta `activar(True)`."""
        self.activo = activo
        threading.Thread(target=self._correr, daemon=True, name="oido").start()

    def activar(self, activo: bool) -> None:
        """Abre o cierra el micrófono. Cerrado, Windows deja de mostrarlo en uso."""
        with self._candado:
            self.activo = activo
            if self._entrada is None:
                return  # todavía carga: _correr lo abre si hace falta
            if activo and not self._entrada.active:
                self._entrada.start()
            elif not activo and self._entrada.active:
                self._entrada.stop()
                self._audio.put(None)
                self.reportar("nivel", 0.0)

    def cambiar_microfono(self, nombre: str) -> None:
        if self.estado == "error":  # quizá falló por el micrófono: vuelve a arrancar con el nuevo
            self.config["microfono"] = nombre
            self.estado = "cargando"
            self.iniciar(self.activo)
            return
        with self._candado:
            nueva = self._abrir_entrada(nombre)  # si falla, sigue el anterior
            if self._entrada is not None:
                self._entrada.close()
                self._audio.put(None)
            self._entrada = nueva
            self.config["microfono"] = nombre
            if self.activo:
                self._entrada.start()

    def _abrir_entrada(self, nombre: str | None):
        entrada = sd.InputStream(samplerate=FRECUENCIA, channels=1, dtype="float32", blocksize=BLOQUE,
                                 device=buscar_microfono(nombre), callback=self._al_recibir_audio)
        self.microfono = sd.query_devices(entrada.device)["name"]
        return entrada

    def _correr(self) -> None:
        try:
            self._modelo = self._cargar_whisper()
            with self._candado:
                if self._entrada is None:  # si no lo abrió ya un cambio de micrófono
                    self._entrada = self._abrir_entrada(self.config.get("microfono"))
                if self.activo and not self._entrada.active:
                    self._entrada.start()
        except Exception as e:
            self.estado = "error"
            self.avisar(f"El oído no pudo arrancar ({e}). Podés seguir escribiendo.")
            return
        self.estado = "listo"
        if self.requiere_palabra:
            self.avisar(f"Oído listo ({self.microfono}). Decí \"{self.palabra.capitalize()}\" y lo que necesites.")
        self.reportar("listo", None)
        try:
            self._escuchar()
        except Exception as e:
            self.avisar(f"El oído se detuvo por un error: {e}")

    def _cargar_whisper(self):
        from faster_whisper import WhisperModel
        nombre = self.config.get("whisper_modelo", "small")
        if self.config.get("dispositivo", "cpu") == "cuda":
            try:
                modelo = WhisperModel(nombre, device="cuda", compute_type="float16")
                list(modelo.transcribe(np.zeros(FRECUENCIA, dtype=np.float32), language="es")[0])  # falla acá si faltan DLL de CUDA
                return modelo
            except Exception as e:
                self.avisar(f"Whisper no pudo usar la GPU ({e}); uso el procesador.")
        return WhisperModel(nombre, device="cpu", compute_type="int8")

    def _al_recibir_audio(self, datos, cuadros, tiempo, estado) -> None:
        ahora = time.monotonic()
        if not self.activo or (self.boca and self.boca.hablando.is_set()):
            self._sordo_hasta = ahora + 0.4  # y un ratito más, por el eco
        if ahora < self._sordo_hasta:
            if not self._sordo:
                self._sordo = True
                self._audio.put(None)  # avisa que se corta lo que se venía grabando
            return
        self._sordo = False
        self._audio.put(datos[:, 0].copy())

    def _escuchar(self) -> None:
        previo = deque(maxlen=10)  # 300 ms antes de que arranque la voz
        frase, en_frase, fuertes, silencio = [], False, 0, 0
        ruido = 0.003
        bloques_fin = int(self.silencio_fin * FRECUENCIA / BLOQUE)
        bloques_max = 20 * FRECUENCIA // BLOQUE
        pico, contados = 0.0, 0
        while True:
            bloque = self._audio.get()
            if bloque is None:
                frase, en_frase = [], False
                previo.clear()
                continue
            nivel = float(np.sqrt(np.mean(bloque ** 2)))
            pico, contados = max(pico, nivel), contados + 1
            if contados == 3:  # unas 10 veces por segundo
                self.reportar("nivel", round(pico, 4))
                pico, contados = 0.0, 0
            umbral = max(self.umbral_min, ruido * 3)
            if not en_frase:
                if nivel > umbral:
                    frase, en_frase, fuertes, silencio = [*previo, bloque], True, 1, 0
                else:
                    ruido = 0.95 * ruido + 0.05 * nivel
                    previo.append(bloque)
                continue
            frase.append(bloque)
            if nivel > umbral:
                fuertes, silencio = fuertes + 1, 0
            else:
                silencio += 1
            if silencio >= bloques_fin or len(frase) >= bloques_max:
                en_frase = False
                previo.clear()
                if fuertes * BLOQUE / FRECUENCIA >= 0.25:
                    self.reportar("transcribiendo", True)
                    try:
                        self._procesar(np.concatenate(frase))
                    except Exception as e:
                        self.avisar(f"No pude transcribir esa frase: {e}")
                    finally:
                        self.reportar("transcribiendo", False)

    def transcribir(self, audio: np.ndarray) -> str:
        segmentos, _ = self._modelo.transcribe(audio, language="es", beam_size=5, condition_on_previous_text=False,
                                               without_timestamps=True, hotwords=self.palabra.capitalize())
        return " ".join(s.text.strip() for s in segmentos if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0).strip()

    def _procesar(self, audio: np.ndarray) -> None:
        texto = self.transcribir(audio)
        normal = normalizar(texto)
        if not re.search(r"\w\w", normal) or any(a in normal for a in ALUCINACIONES):
            return
        libre = time.monotonic() < self._libre_hasta
        llamado = self._patron.search(normal)
        if llamado is None:
            if libre or not self.requiere_palabra:
                self._libre_hasta = 0.0
                self.cola.put(("voz", texto))
            return
        self._libre_hasta = 0.0
        despues = texto[llamado.end():].lstrip(PUNTUACION)
        antes = texto[:llamado.start()].strip(PUNTUACION)
        if re.search(r"\w", despues):
            self.cola.put(("voz", despues))
        elif not re.fullmatch(r"(oye|hey|ey|eh|che|hola|buenas|ok|okey|okay)?", normalizar(antes)):
            self.cola.put(("voz", antes))  # "gracias, Jarvis"
        else:
            self.cola.put(("llamado", ""))
