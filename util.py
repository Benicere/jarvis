"""Funciones chicas que usan varios módulos."""
import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, con el mismo largo que el original (sirve para ubicar coincidencias)."""
    return "".join(unicodedata.normalize("NFD", c)[0].lower()[0] for c in texto)
