"""Panel de archivos de la ventana, como el explorador de VS Code: una carpeta de trabajo, el archivo abierto
(que se actualiza solo cuando cambia en el disco) y los archivos que Jarvis lee o edita."""
import codecs
import difflib
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 500_000  # más grande no se muestra ni se edita
OCULTAS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".mypy_cache", ".pytest_cache", ".next", ".idea"}


@dataclass(frozen=True)
class VersionTexto:
    datos: bytes
    texto: str
    codificacion: str


def leer_version(ruta: Path) -> tuple[VersionTexto | None, str]:
    """La propuesta y la comprobación al guardar parten de una misma lectura."""
    try:
        if ruta.stat().st_size > MAX_BYTES:
            return None, f"{ruta.name} es demasiado grande para abrirlo acá."
        datos = ruta.read_bytes()
    except OSError as e:
        return None, f"No pude abrir {ruta}: {e.strerror or e}."
    if b"\0" in datos[:8000]:
        return None, f"{ruta.name} no es un archivo de texto."
    utf = "utf-8-sig" if datos.startswith(codecs.BOM_UTF8) else "utf-8"
    for codificacion in (utf, "cp1252"):
        try:
            texto = datos.decode(codificacion).replace("\r\n", "\n")
            return VersionTexto(datos, texto, codificacion), ""
        except UnicodeDecodeError:
            pass
    return None, f"No reconozco la codificación de {ruta.name}."


def leer_texto(ruta: Path) -> tuple[str | None, str]:
    version, error = leer_version(ruta)
    return (version.texto if version is not None else None), error


def lineas_cambiadas(antes: str, despues: str) -> list[list[int]]:
    """Rangos [desde, hasta) de líneas de `despues` nuevas o cambiadas; un rango vacío marca dónde se borró algo."""
    pares = difflib.SequenceMatcher(None, antes.split("\n"), despues.split("\n"), autojunk=False).get_opcodes()
    return [[j1, j2] for operacion, _, _, j1, j2 in pares if operacion != "equal"]


class Archivos:
    def __init__(self, config: dict, pantalla=None, guardar_config=lambda: None):
        self.config = config
        self.pantalla = pantalla
        self.guardar_config = guardar_config
        raiz = Path(os.path.expanduser(config.get("carpeta_trabajo") or "~"))
        self.raiz = raiz if raiz.is_dir() else Path.home()
        self.abierto: Path | None = None
        self._texto = ""  # lo último que se mostró del abierto, para marcar qué cambió
        self._mtime = 0.0
        self._carpetas: dict[Path, float] = {}  # carpetas desplegadas en la ventana y su fecha de cambio
        self._candado = threading.Lock()

    def _mostrar(self, tipo: str, **datos) -> None:
        if self.pantalla:
            getattr(self.pantalla, tipo)(**datos)

    def iniciar(self) -> None:
        self._mostrar("espacio", ruta=str(self.raiz), nombre=self.raiz.name or str(self.raiz))
        threading.Thread(target=self._vigilar, daemon=True, name="archivos").start()

    def resumen(self) -> str:
        """Para las instrucciones del modelo."""
        texto = f"Panel de archivos: la carpeta de trabajo es {self.raiz} (las rutas relativas son desde ahí)"
        if self.abierto:
            texto += f"; el usuario tiene abierto {self.abierto} (si habla de «este archivo», es ese)"
        return texto + "."

    def resolver(self, ruta) -> Path:
        ruta = Path(os.path.expandvars(os.path.expanduser(str(ruta).strip().strip('"'))))
        return ruta if ruta.is_absolute() else self.raiz / ruta

    # --- Explorador

    def listar(self, carpeta: str) -> None:
        carpeta = Path(carpeta)
        try:
            with os.scandir(carpeta) as entradas:
                lista = [{"nombre": e.name, "ruta": e.path, "carpeta": e.is_dir()}
                         for e in entradas if e.name not in OCULTAS]
            mtime = carpeta.stat().st_mtime
        except OSError:
            lista, mtime = [], 0.0
        lista.sort(key=lambda e: (not e["carpeta"], e["nombre"].lower()))
        with self._candado:
            self._carpetas[carpeta] = mtime
        self._mostrar("carpeta", ruta=str(carpeta), entradas=lista)

    def plegar(self, carpeta: str) -> None:
        with self._candado:
            self._carpetas.pop(Path(carpeta), None)

    def cambiar_raiz(self, carpeta) -> None:
        carpeta = Path(carpeta)
        if not carpeta.is_dir():
            return
        self.raiz = carpeta
        with self._candado:
            self._carpetas.clear()
        self.config["carpeta_trabajo"] = str(carpeta)
        self.guardar_config()
        self._mostrar("espacio", ruta=str(carpeta), nombre=carpeta.name or str(carpeta))

    def elegir_raiz(self) -> None:
        """Selector de carpetas de Windows. Espera al usuario: llamarlo en un hilo aparte."""
        import tkinter
        from tkinter import filedialog
        ventana = tkinter.Tk()
        ventana.withdraw()
        ventana.attributes("-topmost", True)  # si no, puede quedar detrás de la ventana de Jarvis
        carpeta = filedialog.askdirectory(parent=ventana, initialdir=str(self.raiz), title="Carpeta de trabajo de Jarvis")
        ventana.destroy()
        if carpeta:
            self.cambiar_raiz(carpeta)

    def abrir_en_vscode(self) -> None:
        objetivo = str(self.abierto or self.raiz)
        code = shutil.which("code")
        if code:
            subprocess.Popen([code, str(self.raiz), "-g", objetivo], creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.startfile(objetivo)

    # --- Archivo abierto

    def abrir(self, ruta, origen: str = "vos", anterior: str | None = None,
              marcas: list[list[int]] | None = None) -> tuple[str | None, str]:
        """Lo muestra en el panel. `origen`: vos, jarvis (lo leyó o editó), propuesta (Jarvis quiere cambiar las
        líneas de `marcas`) o disco (cambió por fuera). Con `anterior` se marcan las líneas que cambiaron."""
        ruta = self.resolver(ruta)
        texto, error = leer_texto(ruta)
        try:
            mtime = ruta.stat().st_mtime
        except OSError:
            mtime = 0.0
        with self._candado:
            self.abierto, self._texto, self._mtime = ruta, texto or "", mtime
        cambios = marcas or []
        if anterior is not None and texto is not None:
            cambios = lineas_cambiadas(anterior, texto)
        self._mostrar("archivo", ruta=str(ruta), nombre=ruta.name, texto=texto, error=error, origen=origen,
                      cambios=cambios)
        return texto, error

    def escribir(self, ruta: Path, texto: str, base: VersionTexto | None) -> bool:
        """Devuelve False si la versión que se confirmó ya no es la del disco."""
        if base is None:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            try:
                with ruta.open("xb") as f:
                    f.write(texto.encode("utf-8"))
            except FileExistsError:
                return False
        else:
            if b"\r\n" in base.datos:
                texto = texto.replace("\n", "\r\n")
            nuevo = texto.encode(base.codificacion)
            try:
                with ruta.open("r+b") as f:
                    if f.read(len(base.datos) + 1) != base.datos:
                        return False
                    # Otro editor aún podría escribir entre esta comparación y la escritura.
                    f.seek(0)
                    f.write(nuevo)
                    f.truncate()
            except FileNotFoundError:
                return False
        self.abrir(ruta, origen="jarvis", anterior=base.texto if base else "")
        return True

    def _vigilar(self) -> None:
        """Una vez por segundo: si el archivo abierto o una carpeta desplegada cambió en el disco, lo actualiza."""
        while True:
            time.sleep(1)
            with self._candado:
                ruta, visto, anterior = self.abierto, self._mtime, self._texto
                carpetas = dict(self._carpetas)
            if ruta and _fecha(ruta) != visto:
                self.abrir(ruta, origen="disco", anterior=anterior)
            for carpeta, vista in carpetas.items():
                if _fecha(carpeta) != vista:
                    self.listar(str(carpeta))


def _fecha(ruta: Path) -> float:
    try:
        return ruta.stat().st_mtime
    except OSError:
        return 0.0
