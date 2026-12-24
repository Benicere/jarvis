import pytest

from archivos import Archivos
from herramientas import Herramientas


def herramientas(tmp_path, confirmar):
    return Herramientas({}, None, confirmar, Archivos({"carpeta_trabajo": str(tmp_path)}))


@pytest.mark.parametrize("antes, durante", [
    (b"base\n", b"otra edicion\n"),
    (b"base\n", b"base\r\n"),
    (b"base\n", None),
    (None, b"archivo externo"),
])
def test_no_pisa_cambios_durante_confirmacion(tmp_path, antes, durante):
    ruta = tmp_path / "nota.txt"
    if antes is not None:
        ruta.write_bytes(antes)

    def confirmar(*_):
        if durante is None:
            ruta.unlink()
        else:
            ruta.write_bytes(durante)
        return True

    h = herramientas(tmp_path, confirmar)
    resultado = (h.crear_archivo(ruta.name, "nuevo") if antes is None
                 else h.editar_archivo(ruta.name, "base", "nuevo"))
    assert (ruta.read_bytes() if ruta.exists() else None) == durante
    assert "Guardado" not in resultado
    assert "propuesta" in resultado


@pytest.mark.parametrize("original", [b"caf\xe9\r\nbase", b"\xef\xbb\xbfcafe\nbase"])
def test_edicion_sin_conflicto_conserva_formato(tmp_path, original):
    ruta = tmp_path / "nota.txt"
    ruta.write_bytes(original)
    h = herramientas(tmp_path, lambda *_: True)
    assert "Guardado" in h.editar_archivo(ruta.name, "base", "nuevo")
    assert ruta.read_bytes() == original.replace(b"base", b"nuevo")


def test_ejecutar_permite_quitar_fragmento(tmp_path):
    ruta = tmp_path / "nota.txt"
    ruta.write_bytes(b"antes y despues")
    h = herramientas(tmp_path, lambda *_: True)
    h.ejecutar("editar_archivo", {"ruta": ruta.name, "buscar": " y despues", "reemplazar": ""})
    assert ruta.read_bytes() == b"antes"


def test_ejecutar_permite_crear_archivo_vacio(tmp_path):
    h = herramientas(tmp_path, lambda *_: True)
    respuesta = h.ejecutar("crear_archivo", {"ruta": "nuevo.txt", "contenido": ""})
    assert "Guardado" in respuesta
    assert (tmp_path / "nuevo.txt").read_bytes() == b""


def test_ejecutar_sigue_rechazando_busqueda_vacia(tmp_path):
    ruta = tmp_path / "nota.txt"
    ruta.write_bytes(b"base")
    h = herramientas(tmp_path, lambda *_: pytest.fail("No debe pedir confirmación"))
    respuesta = h.ejecutar("editar_archivo", {"ruta": ruta.name, "buscar": "", "reemplazar": "x"})
    assert "Argumentos inválidos" in respuesta
    assert ruta.read_bytes() == b"base"
