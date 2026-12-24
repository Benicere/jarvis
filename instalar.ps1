# Instala Jarvis: entorno de Python, dependencias, voz, reconocimiento de voz, modelo de Ollama
# y acceso directo en el escritorio. Se puede volver a correr sin problema: saltea lo que ya está.
# Uso: powershell -ExecutionPolicy Bypass -File instalar.ps1

Set-Location $PSScriptRoot
$py = ".venv\Scripts\python.exe"

function Paso($descripcion, [scriptblock]$accion) {
    Write-Host "-> $descripcion" -ForegroundColor Cyan
    & $accion
    if ($LASTEXITCODE) {
        Write-Host "Falló: $descripcion" -ForegroundColor Red
        exit 1
    }
}

if (-not (Test-Path $py)) {
    Paso "Creando el entorno de Python 3.13" { py -3.13 -m venv .venv }
}
Paso "Instalando dependencias" {
    & $py -m pip install --quiet --upgrade pip
    & $py -m pip install --quiet -r requirements.txt
}

$config = Get-Content config.json -Raw -Encoding UTF8 | ConvertFrom-Json
if (-not (Test-Path $config.voz.piper_modelo)) {
    $voz = [IO.Path]::GetFileNameWithoutExtension($config.voz.piper_modelo)
    Paso "Bajando la voz $voz" { & $py -m piper.download_voices --data-dir voces $voz }
}
$whisper = $config.oido.whisper_modelo
Paso "Bajando el reconocimiento de voz (Whisper $whisper)" {
    & $py -c "from faster_whisper import WhisperModel; WhisperModel('$whisper', device='cpu', compute_type='int8')"
}
$modelos = ollama list
foreach ($modelo in @($config.modelo, $config.modelo_vision) | Where-Object { $_ }) {
    if (-not ($modelos | Select-String -SimpleMatch $modelo)) {
        Paso "Bajando el modelo $modelo (puede tardar)" { ollama pull $modelo }
    }
}

Paso "Creando el acceso directo en el escritorio" {
    # pythonw abre solo la ventana de Jarvis, sin una consola atrás
    $atajo = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "Jarvis.lnk"))
    $atajo.TargetPath = Join-Path $PSScriptRoot ".venv\Scripts\pythonw.exe"
    $atajo.Arguments = "jarvis.py"
    $atajo.WorkingDirectory = $PSScriptRoot
    $atajo.IconLocation = Join-Path $PSScriptRoot "jarvis.ico"
    $atajo.Description = "Jarvis, tu asistente personal"
    $atajo.Save()
}
Write-Host "Listo. Abrí Jarvis con el acceso directo del escritorio." -ForegroundColor Green
