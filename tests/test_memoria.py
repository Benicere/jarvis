import json
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from herramientas import Herramientas
from jarvis import Jarvis
from memoria import Memoria


@pytest.fixture
def memoria(tmp_path):
    return Memoria(tmp_path / "memoria.json")


@pytest.mark.parametrize("otro", ["Python y SQL", "Python"])
def test_boton_quita_solo_el_recuerdo_elegido_y_migra_ids(tmp_path, otro):
    ruta = tmp_path / "memoria.json"
    ruta.write_text(json.dumps({"hechos": [{"texto": "Python"}, {"texto": otro}]}), encoding="utf-8")
    m = Memoria(ruta)
    panel = MagicMock(memoria=m)
    panel._paneles = {}
    panel._accion_archivos.return_value = False
    Jarvis._sincronizar_paneles(panel)
    primero, segundo = panel.pantalla.memoria.call_args.args[0]
    assert isinstance(primero, dict) and isinstance(segundo, dict)
    assert primero["id"] != segundo["id"]
    assert Memoria(ruta).hechos_panel() == [primero, segundo]
    Jarvis.accionar(panel, "olvidar", primero["id"])
    assert Memoria(ruta).hechos_panel() == [segundo]
    assert m.hechos() == [otro]


def test_olvidar_multiple_pide_confirmacion_y_respeta_cancelacion(memoria):
    memoria.recordar("Python")
    memoria.recordar("Python y SQL")
    preguntas = []
    h = Herramientas({}, memoria, lambda pregunta, detalle: preguntas.append(detalle))
    h.olvidar("Python")
    assert memoria.hechos() == ["Python", "Python y SQL"]
    assert len(preguntas) == 1 and "Python y SQL" in preguntas[0]


def test_confirmacion_solo_borra_las_coincidencias_mostradas(memoria):
    memoria.recordar("Python")
    memoria.recordar("Python y SQL")

    def confirmar(*_):
        memoria.recordar("Python nuevo")
        return True

    Herramientas({}, memoria, confirmar).olvidar("Python")
    assert memoria.hechos() == ["Python nuevo"]


def test_cancelar_por_id_no_busca_el_id_en_otros_mensajes(memoria):
    r = memoria.agregar_recordatorio("Primero", datetime.now())
    otro = memoria.agregar_recordatorio("Nota " + r["id"], datetime.now())
    Herramientas({}, memoria, lambda *_: False).cancelar_recordatorio(r["id"])
    assert memoria.recordatorios() == [otro]


def test_cancelar_varios_recordatorios_requiere_confirmacion(memoria):
    for nombre in ("Turno uno", "Turno dos"):
        memoria.agregar_recordatorio(nombre, datetime.now())
    h = Herramientas({}, memoria, lambda *_: False)
    h.cancelar_recordatorio("turno")
    assert len(memoria.recordatorios()) == 2
    h.confirmar = lambda *_: True
    h.cancelar_recordatorio("turno")
    assert memoria.recordatorios() == []
