# Tests

> **Para:** quien mantiene · **Clase:** VIVO · **Revisado:** 19/12/2026
> **Responde:** ¿cómo se corren los tests, qué no tocan y qué archivo cubre qué módulo?

## Cómo correrlos

Desde la carpeta que contiene `jarvis\`, con el `.venv` de Jarvis (pytest está en
`requirements-dev.txt`; se instala con `jarvis\.venv\Scripts\python.exe -m pip install -r jarvis\requirements-dev.txt`):

```powershell
jarvis\.venv\Scripts\python.exe -m pytest jarvis\tests -q                          # todos
jarvis\.venv\Scripts\python.exe -m pytest jarvis\tests\test_herramientas.py -v     # un archivo
jarvis\.venv\Scripts\python.exe -m pytest jarvis\tests -k ipconfig                 # filtrar por palabra
```

La lista de tests sale de `pytest jarvis\tests --collect-only -q`. `jarvis\pytest.ini` agrega la
carpeta `jarvis\` al path para que los tests importen los módulos sueltos (`herramientas`, etc.).

## Qué no tocan

- **No ejecutan PowerShell.** Los comandos, también los peligrosos (`Remove-Item`, `ipconfig /release`...),
  se pasan como texto a `es_de_solo_lectura`, que solo los analiza.
- Las pruebas se ejecutan sin red, Ollama, micrófono ni voz. Las ediciones y la memoria usan archivos temporales de pytest.

## Fixtures y datos

Las pruebas de edición simulan una confirmación mientras otro editor modifica, crea o elimina un archivo en `tmp_path`. Las de memoria usan un JSON temporal y simulan el panel. No inicies la aplicación con tu memoria real para ejecutar estas pruebas.

## Archivo → módulo que cubre

| Archivo | Módulo |
|---|---|
| `test_herramientas.py` | `herramientas.py`: solo `es_de_solo_lectura`, la regla que decide qué PowerShell corre sin pedir confirmación |
| `test_ediciones.py` | C01 y C07 · Conflictos al guardar, conservación de formato, reemplazo vacío y archivos de cero bytes |
| `test_memoria.py` | C02 · Identificadores persistentes, selección de una fila y confirmación de coincidencias múltiples |
