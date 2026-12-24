# Jarvis — guía para Claude

> **Para:** IA y mantenedor · **Clase:** VIVO · **Revisado:** 14/12/2026
> Este archivo **apunta, no copia**. Las reglas universales están en [engineering-principles](https://github.com/Benicere/engineering-principles)
> (`00_RULES.md` + `10_python_bot_cli.md`); la documentación sigue `50_DOCUMENTATION.md`. Acá va solo
> lo propio.

## Qué es

Asistente personal por voz y texto que corre en la PC con un modelo local de Ollama: una ventana
con llamada (micrófono y pantalla compartida), chat y panel de archivos. Uso y configuración:
[README.md](README.md).

## Arquetipo y excepciones

- **Arquetipo:** 10 (`standards/10_python_bot_cli.md`) · **Tipo de proyecto (50 §4):** Lab /
  herramienta personal.
- **Elecciones distintas del default del arquetipo** (regla 17):
  - `requirements.txt` + `.venv` (Python 3.13) armados por `instalar.ps1`, en vez de uv y
    `pyproject.toml`. La única dependencia de dev es pytest, en `requirements-dev.txt`, y el
    instalador además baja la voz de Piper, Whisper y los modelos de Ollama.
  - Un solo `config.json`, en vez de config en capas: no hay infraestructura ni secretos, solo
    preferencias de un usuario.
  - Registro con `print`: abierto sin consola (`pythonw`), stdout y stderr van a
    `datos\jarvis.log`. No usa `logging`.
  - Tiene interfaz web (`ui/`), que el arquetipo marca como N/A. Es la ventana de la herramienta,
    servida solo en 127.0.0.1, no un sitio.
- **Excepciones:**

| Regla | Qué no se cumple | Motivo |
|---|---|---|
| 7 (todo borde con esquema) | `config.json` se lee con `.get` y valores por defecto, sin esquema. Los argumentos que pide el modelo se filtran contra la firma de cada herramienta (`Herramientas.ejecutar`), no con Pydantic. | La config la escribe el único usuario y cada campo tiene un default seguro. Un argumento inválido no rompe nada: vuelve al modelo como texto de error y el modelo reintenta. |
| 8 (ningún error tragado) | Cinco `except <excepción concreta>: pass`: `archivos.py` (`UnicodeDecodeError`, prueba la codificación siguiente), `cerebro.py` ×2 (`OSError` mientras espera que arranque Ollama, y al precalentar: si falla, la primera respuesta real muestra el error), `interfaz.py` (`OSError` cuando se cierra la ventana y se corta el stream) y `jarvis.py` (`KeyboardInterrupt`, Ctrl+C). | Son casos normales, no errores. Ninguno es `except:` ni `except Exception: pass`. |
| 9 (tests) | La suite (`tests/`) cubre solo `es_de_solo_lectura` (`herramientas.py`), que decide qué PowerShell corre sin pedir confirmación. Voz, oído, ventana y el resto de las herramientas no tienen tests. | Herramienta personal: lo demás se verifica usándolo. La heurística sí tiene tests porque un error ahí no se ve al usarla: ejecuta sin preguntar. |
| 13 (inglés en el código) | Código, comentarios y mensajes en español. | Herramienta personal en español: la interfaz, los comandos de voz y el modelo hablan español. |
| 21 (UTC con zona) | `memoria.json` (hechos y recordatorios) y la hora del prompt usan hora local sin zona (`datetime.now()`). | Un usuario, una PC: los recordatorios se piden y se disparan en hora local, y el archivo lo escribe y lo lee el mismo programa. Argentina no tiene horario de verano, así que no hay hora repetida ni salteada. |

## Stack y comandos

Python 3.13, Ollama (charla y visión), faster-whisper (oído), edge-tts / Piper (voz), ventana HTML
abierta en modo app de Edge (o Chrome si no hay Edge), con perfil propio en `datos\ventana\`.

```powershell
.\Jarvis.bat                    # la ventana, con consola atrás para ver errores
.\Jarvis.bat --microfonos       # prueba rápida de que el entorno arranca
powershell -ExecutionPolicy Bypass -File instalar.ps1   # rearmar .venv, voces y modelos
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt   # pytest, una vez
.\.venv\Scripts\python.exe -m pytest tests -q                       # tests (ver tests\README.md)
```

`instalar.ps1` crea el acceso directo del Escritorio.

## Reglas duras de este proyecto

- **Lo que cambia algo pide confirmación.** PowerShell que no es de solo lectura, editar o crear
  archivos, apagar la PC: todo pasa por `confirmar`, y sin respuesta en un minuto cuenta como "no".
  Una herramienta nueva que actúe sobre la PC no se saltea ese paso.
- **El servidor de la ventana solo escucha en 127.0.0.1 y pide una clave nueva en cada arranque.**
  Cualquier otro programa de la PC podría hablarle si no.
- **Un solo modelo en la GPU a la vez** (8 GB): `precalentar` descarga el otro. No cargar dos.
- **Una sola instancia** (mutex `Local\Jarvis-asistente`): dos Jarvis pelearían por el micrófono.

## Datos personales de terceros

En la llamada, Whisper transcribe todo lo que escucha cerca del micrófono, también a otras
personas. Esas transcripciones quedan solo en el historial en memoria (`Cerebro.historial`): no se
guardan en disco y `/nuevo` las borra. `memoria.json` guarda solo lo que el usuario pide recordar.
Con `voz.motor = edge`, el texto de cada respuesta se manda a Microsoft para sintetizarlo.

## Cuando cambiás algo, actualizá

| Cambió | Actualizar |
|---|---|
| herramienta, botón, comando del chat o campo de `config.json` | `README.md` (tablas) |
| dependencia | `requirements.txt` (y `instalar.ps1` si baja algo aparte) |
| `es_de_solo_lectura` o sus constantes (`herramientas.py`) | `tests/test_herramientas.py`: un caso por agujero cerrado o consulta nueva que deba pasar, y correr la suite |
| una excepción de arriba deja de valer | la tabla de excepciones |

## Qué entra en este archivo y qué no

Entra: arquetipo, excepciones, reglas propias, punteros. **No entra**: estado, bitácora, lo que ya
explica el README.
