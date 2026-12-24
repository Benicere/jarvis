"""Memoria permanente de Jarvis: datos sobre el usuario y recordatorios, guardados en un JSON."""
import json
import threading
import uuid
from datetime import datetime
from pathlib import Path


class Memoria:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self._lock = threading.Lock()
        self._datos = {"hechos": [], "recordatorios": []}
        if ruta.exists():
            try:
                self._datos.update(json.loads(ruta.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                ruta.replace(ruta.with_suffix(".danada.json"))  # se aparta para no pisarla

        # Los botones identifican una sola entrada, incluso en memorias antiguas.
        cambios = False
        for lista in self._datos["hechos"], self._datos["recordatorios"]:
            vistos = set()
            for item in lista:
                if not item.get("id") or item["id"] in vistos:
                    item["id"] = uuid.uuid4().hex
                    cambios = True
                vistos.add(item["id"])
        if cambios:
            self._guardar()

    def _guardar(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = self.ruta.with_suffix(".tmp")
        temporal.write_text(json.dumps(self._datos, ensure_ascii=False, indent=2), encoding="utf-8")
        temporal.replace(self.ruta)

    def _quitar(self, lista: str, ids: set[str]) -> list[dict]:
        with self._lock:
            quitados = [item for item in self._datos[lista] if item["id"] in ids]
            if quitados:
                self._datos[lista] = [item for item in self._datos[lista] if item["id"] not in ids]
                self._guardar()
            return quitados

    # --- Datos sobre el usuario

    def hechos(self) -> list[str]:
        with self._lock:
            return [h["texto"] for h in self._datos["hechos"]]

    def hechos_panel(self) -> list[dict]:
        with self._lock:
            return [{"id": h["id"], "texto": h["texto"]} for h in self._datos["hechos"]]

    def recordar(self, texto: str) -> None:
        with self._lock:
            self._datos["hechos"].append({"id": uuid.uuid4().hex, "texto": texto,
                                           "fecha": datetime.now().isoformat(timespec="minutes")})
            self._guardar()

    def quitar_hechos(self, ids: set[str]) -> list[dict]:
        return self._quitar("hechos", ids)

    # --- Recordatorios

    def agregar_recordatorio(self, mensaje: str, cuando: datetime) -> dict:
        recordatorio = {"id": uuid.uuid4().hex[:4], "mensaje": mensaje, "cuando": cuando.isoformat(timespec="seconds")}
        with self._lock:
            if any(r["id"] == recordatorio["id"] for r in self._datos["recordatorios"]):
                recordatorio["id"] = uuid.uuid4().hex
            self._datos["recordatorios"].append(recordatorio)
            self._guardar()
        return recordatorio

    def recordatorios(self) -> list[dict]:
        with self._lock:
            return sorted(self._datos["recordatorios"], key=lambda r: r["cuando"])

    def quitar_recordatorios(self, ids: set[str]) -> list[dict]:
        return self._quitar("recordatorios", ids)

    def vencidos(self) -> list[dict]:
        """Saca y devuelve los recordatorios cuya hora ya llegó."""
        ahora = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            vencidos = [r for r in self._datos["recordatorios"] if r["cuando"] <= ahora]
            if vencidos:
                self._datos["recordatorios"] = [r for r in self._datos["recordatorios"] if r["cuando"] > ahora]
                self._guardar()
        return vencidos
