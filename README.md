# Jarvis · a Windows assistant that shows its edits

[Watch the 30-second demo](https://github.com/Benicere/jarvis/raw/refs/heads/main/docs/demo.mp4) · [Español](README.es.md) · [![CI](https://github.com/Benicere/jarvis/actions/workflows/ci.yml/badge.svg)](https://github.com/Benicere/jarvis/actions/workflows/ci.yml)

I asked Jarvis to fix a shipping threshold. The editor highlights the exact line,
the chat proposes a one-character change and I get to accept or reject it.
Before writing, Jarvis checks that the file on disk still matches what I reviewed.

[![Editor showing the proposed change and approval controls](docs/preview.png)](docs/demo.mp4)

*Silent recording of the real interface with scripted responses and a sample file.
It illustrates the review flow. No model or file write ran during the recording.*

Jarvis runs a local Ollama model, accepts voice or text in Spanish and can inspect a
shared screen. The default speech output uses an online service. Piper works offline.

## What it does

- **Talk and listen, offline first.** Speech recognition with faster-whisper (offline). Speech
  with Microsoft neural voices (edge-tts), falling back to Piper (offline) with a light "AI" effect.
- **Sees the screen.** While sharing a screen or window, a vision model answers instead ("what
  does this error say?"). Only one model fits in an 8 GB GPU, so it swaps models on the fly.
- **Tool use.** Open apps and URLs, search files, read and edit files, media keys, lock or shut
  down the PC, PowerShell, web search, weather, long-term memory and timed reminders.
- **Edits files safely.** Before writing, it marks the lines it will change and shows a red/green
  diff in the chat for approval. On approval it compares the original bytes with the file on disk
  and cancels if another editor changed it in the meantime.

## Safety decisions

- **Review before execution.** PowerShell commands classified as read-only run directly.
  Other commands and shutdown need confirmation. File edits ask by default. No answer in a
  minute counts as "no". The read-only classifier (`es_de_solo_lectura`) has the most tests,
  because a mistake there is invisible: it would run without asking.
- **The window's local server listens only on 127.0.0.1** and requires a new random token on every
  start, plus a host check against DNS rebinding.
- **One instance at a time** (named mutex), so two copies never fight over the microphone.

## Stack

Python 3.13 · Ollama · faster-whisper · edge-tts / Piper · sounddevice · a plain HTML/CSS/JS
window opened in Edge app mode, talking to the Python backend over a local HTTP server with
server-sent events.

## Run it

Windows with Python 3.13 and [Ollama](https://ollama.com) installed:

```powershell
powershell -ExecutionPolicy Bypass -File instalar.ps1   # venv, dependencies, voices, Whisper, models
.\Jarvis.bat                                            # the window, with a console for errors
.\Jarvis.bat --texto                                    # text only, no voice
```

Tests (no network, Ollama, microphone or voice needed):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest tests -q
```

Settings live in `config.json` (model, voice, microphone, working folder). The full guide, with
every setting and voice command, is in [README.es.md](README.es.md).

## Project layout

| File | Role |
|---|---|
| `jarvis.py` | Entry point: window mode, console mode, microphone utilities |
| `cerebro.py` | Conversation with Ollama, tool calls, model swap for vision |
| `herramientas.py` | The tools and the read-only PowerShell classifier |
| `archivos.py` | File panel: tree, reading, guarded edits |
| `memoria.py` | Facts and reminders stored in `datos/memoria.json` |
| `voz.py` | Listening (Whisper) and speaking (Edge / Piper) |
| `interfaz.py` | Local HTTP server for the window (127.0.0.1 + token) |
| `ui/` | The window: HTML, CSS and JS |

## Limits

The local 8B model is fast (1–4 s per answer) but sometimes wrong, so file edits are only as good
as the model: review the diff before approving. While in a call it hears everything near the
microphone.

## Third-party assets

Saira font (SIL Open Font License, `ui/fuentes/OFL.txt`) · highlight.js 11.9 (BSD-3-Clause, header
in `ui/vendor/highlight.min.js`).

## License

MIT. See [LICENSE](LICENSE).
