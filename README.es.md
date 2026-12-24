# Jarvis · asistente de voz para Windows

[Ver demo de 30 segundos](https://github.com/Benicere/jarvis/raw/refs/heads/main/docs/demo.mp4) · [English](README.md) · [![CI](https://github.com/Benicere/jarvis/actions/workflows/ci.yml/badge.svg)](https://github.com/Benicere/jarvis/actions/workflows/ci.yml)

¿Un pedido de $50.000 exactos tiene envío gratis? Jarvis marca la condición en el
editor y te muestra el cambio de `>` a `>=` en el chat. Podés aceptarlo o rechazarlo.
Antes de escribir, comprueba que el archivo siga igual que cuando lo revisaste.

[![Cambio propuesto y botones para aceptarlo o rechazarlo](docs/preview.png)](docs/demo.mp4)

*Grabación sin audio de la interfaz real. Las respuestas y el archivo son de ejemplo.
Durante la grabación no se ejecutó el modelo ni se modificó un archivo real.*

- **Cerebro:** un modelo local de Ollama. Mientras compartís pantalla responde otro modelo, con visión.
- **Oído:** Whisper, offline.
- **Voz:** Jorge, una voz neuronal de Microsoft (online), más grave y con un leve efecto de IA. Sin internet usa Piper (offline) con el mismo efecto.

## Abrirlo

- Acceso directo **Jarvis** del escritorio: abre la ventana sola. Cerrar la ventana apaga Jarvis.
- `Jarvis.bat`: lo mismo, pero con una consola atrás donde se ven los errores.
- `Jarvis.bat --consola`: la versión de terminal, que se activa cuando decís "Jarvis".
- `Jarvis.bat --texto`: sin voz ni micrófono.
- `Jarvis.bat --microfonos`: lista los micrófonos.
- `Jarvis.bat --probar-microfono`: muestra el volumen en vivo para ajustar el `umbral`.

Si borrás la carpeta `.venv` o lo pasás a otra PC: `powershell -ExecutionPolicy Bypass -File instalar.ps1`.

## La ventana

**Llamada.** Tocá *Unirse a la llamada* (suena un aviso al entrar y otro al salir) y hablale normalmente, sin decir "Jarvis": todo lo que digas le llega. Dentro de la llamada te contesta en voz alta; fuera, solo por chat. Los botones de abajo hacen lo siguiente:

| Botón | Qué hace |
|---|---|
| Micrófono | Lo silencia o lo activa (Ctrl+Shift+M). Silenciado, Windows deja de mostrarlo en uso. |
| Compartir pantalla | Elegís una pantalla o una ventana y Jarvis la ve cada vez que le hablás o le escribís ("¿qué dice este error?"). |
| Ensordecer | Jarvis deja de hablar y corta lo que estaba diciendo (Ctrl+Shift+D). |
| Colgar | Salís de la llamada y se cierra el micrófono. |

**Archivos.** Funciona como el explorador de VS Code:
- A la izquierda, las carpetas de tu carpeta de trabajo; con el ícono de carpeta elegís otra.
- A la derecha, el archivo que abras, con colores. Si lo cambiás en VS Code u otro programa, se actualiza solo y las líneas cambiadas quedan en dorado. *Abrir en VS Code* lo abre ahí.

Cuando Jarvis lee o edita un archivo, la ventana pasa sola a Archivos para que lo veas trabajar:
- Antes de editar, marca en rojo las líneas que va a cambiar y en el chat te muestra el cambio (lo que se va, en rojo; lo que entra, en verde) para que lo apruebes.
- Al aprobarlo, Jarvis compara los bytes originales con el archivo en disco. Si cambió o desapareció, cancela la edición. Pedile que vuelva a leer el archivo y prepare otra propuesta. Si la ruta era nueva, solo crea el archivo si sigue libre.
- Cuando guarda, las líneas nuevas aparecen marcadas en cian. Podés borrar un fragmento reemplazándolo por texto vacío o crear un archivo de cero bytes. El fragmento que buscás tiene que ser no vacío y aparecer una sola vez.

**Chat.** Escribile cuando quieras, estés o no en la llamada. Cuando usa una herramienta aparece una línea con el ícono de un rayo. Si busca archivos, los que encuentra aparecen debajo y con un clic los abrís en el panel. Si va a hacer algo delicado, aparece una tarjeta con *Sí, hacelo* y *No*; también podés contestar hablando.

**Columna izquierda.** La × quita únicamente el recuerdo o recordatorio de esa fila, incluso si hay dos con el mismo texto. Cada entrada tiene un identificador estable. Al cargar una memoria anterior, Jarvis asigna y guarda los identificadores faltantes. En el ícono de ajustes, abajo, elegís el micrófono.

Si pedís por voz o chat que olvide algo o cancele un recordatorio y el texto coincide con varias entradas, Jarvis pide confirmación. Solo se borran las coincidencias que te mostró. Para cancelar un recordatorio por ID, tiene prioridad la coincidencia exacta.

Comandos para el chat: `/nuevo` (charla nueva), `/memoria`, `/voz`, `/oido`, `/salir` o "chau".

## Qué puede hacer

| Herramienta | Ejemplos |
|---|---|
| Abrir | "abrí Chrome", "abrí descargas", "abrí youtube.com" |
| Buscar archivos | "buscá el archivo del informe final", "buscá en el disco D los .gguf" |
| Leer y editar archivos | "leé saludo.py", "en config.js cambiá el puerto a 8080", "creá notas.txt con la lista de compras" |
| Multimedia | "subí el volumen", "poné el volumen al 30", "pausá la música", "siguiente tema" |
| Energía | "bloqueá la compu", "apagá la PC" (pide confirmación, apaga en 60 s) |
| PowerShell | "¿cuánta RAM libre tengo?", "borrá la carpeta pruebas del escritorio" |
| Internet | "¿cuánto está el dólar?", "¿quién ganó anoche?", "clima en Córdoba" |
| Memoria | "recordá que prefiero respuestas cortas" (queda en `datos/memoria.json`) |
| Recordatorios | "recordame en 20 minutos sacar la pizza", "avisame mañana a las 9 que tengo dentista" |
| Tu pantalla | Compartiendo pantalla: "¿qué error me sale?", "resumime esta página" |

**Seguridad:**
- Los comandos de PowerShell que solo consultan se ejecutan directo. Cualquier otro (borrar, mover, instalar, cerrar procesos...) te pide confirmación, igual que editar o crear archivos. Si no contestás en un minuto, cuenta como "no".
- La ventana se comunica con Jarvis por un servidor local que solo atiende a esa ventana: solo escucha en 127.0.0.1 y pide una clave nueva en cada arranque.

## Configuración (`config.json`)

| Campo | Para qué |
|---|---|
| `como_llamarte` | Tu nombre en la ventana y cómo te llama (vacío = "Vos") |
| `modelo` | Modelo de Ollama para la charla. Tiene que soportar herramientas (*tools*) |
| `modelo_vision` | Modelo que contesta mientras compartís pantalla. Tiene que soportar visión y herramientas |
| `pensar` | `true` razona antes de responder: algo más acertado, pero de 3 a 5 veces más lento |
| `contexto` | Tokens de memoria de la charla (8192). Más alto recuerda más, pero el modelo con visión deja de entrar entero en una GPU de 8 GB |
| `carpeta_trabajo` | La carpeta del panel de archivos (también se cambia desde la ventana) |
| `confirmar_ediciones` | `true`: Jarvis te muestra cada cambio en un archivo y espera tu "sí" antes de guardarlo |
| `voz.motor` | `edge` (online, voces neuronales de Microsoft; le manda el texto de las respuestas a Microsoft) o `piper` (100% offline) |
| `voz.edge_voz` | `es-MX-JorgeNeural`, `es-AR-TomasNeural` (argentino), `es-UY-MateoNeural`, `en-US-AndrewMultilingualNeural` (español con dejo extranjero)... |
| `voz.tono` | Más grave o más agudo, ej. `-10Hz` o `+5Hz` (solo con Edge) |
| `voz.velocidad` | 1.0 normal, 0.94 un poco más pausado, 1.2 más rápido |
| `voz.efecto_ia` | `true` agrega el brillo metálico y el eco corto |
| `voz.piper_modelo` | Voz offline y de respaldo: `voces/es_MX-ald-medium.onnx` (latino) o `voces/es_ES-davefx-medium.onnx` (España) |
| `oido.microfono` | Parte del nombre del micrófono (vacío = el predeterminado de Windows). Se cambia también desde los ajustes de la ventana |
| `oido.whisper_modelo` | `small` (rápido) o `medium` (entiende mejor, unos 3 s por frase) |
| `oido.umbral` | Volumen mínimo para considerar que hablás. Subilo si reacciona al ruido y bajalo si no te escucha |
| `oido.ventana_seguimiento` | En `--consola`: segundos para seguir hablando sin decir "Jarvis" |
| `carpetas_busqueda` | Dónde busca archivos |

## Pruebas y datos locales

La [guía de pruebas](tests/README.md) explica cómo verificar las ediciones y los borrados con datos temporales. `datos/` (memoria, registro y perfil de la ventana) y `voces/` no se versionan: `instalar.ps1` baja las voces. Para trasladar tu instalación, conservá una copia privada de `config.json` y `datos/`.

## Límites

- El modelo 8b local es rápido (1 a 4 s por respuesta), pero a veces se equivoca. Por ejemplo, no siempre guarda tu nombre si se lo decís al pasar (para eso está `como_llamarte`), y cuando busca archivos no siempre te dice qué encontró (por eso aparecen en el chat). `qwen3.5:9b` charla bastante mejor, pero no es abliterated: si lo querés, ponelo en `modelo`.
- Los cambios en archivos son tan buenos como el modelo: revisalos antes de aprobarlos.
- La comprobación previa al guardado no bloquea otros editores. Todavía puede haber una escritura simultánea en el breve intervalo entre comparar y escribir.
- En la GPU de 8 GB entra un solo modelo a la vez. Al empezar a compartir pantalla, Jarvis cambia al modelo con visión: la primera respuesta tarda unos 30 s y las siguientes unos 5 s. Al dejar de compartir vuelve al modelo de siempre.
- En la llamada escucha todo lo que se dice cerca del micrófono. Si hay otra gente hablando o la tele prendida, silencialo.

## Licencia

MIT. Ver [LICENSE](LICENSE).
