<#
.SYNOPSIS
    CLI de administración de Apofis: opera el server por SSH desde tu PC (issue #10).

.DESCRIPTION
    Lee la configuración de ~/.apofis.json (plantilla: scripts/apofis.config.example.json).
    Los comandos se ejecutan en la PC del server, dentro de la carpeta del repo.
    Funciona en Windows PowerShell 5.1 y en PowerShell 7.

.EXAMPLE
    apofis start
    Enciende la PC si hace falta (Wake-on-LAN), levanta el stack y espera a que Paper esté listo.

.EXAMPLE
    apofis stop -ApagarPC
    Avisa en el chat, hace un backup final, apaga el server y después la PC.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0, Mandatory = $true)]
    [ValidateSet('start', 'stop', 'status', 'console', 'logs', 'backup', 'wake')]
    [string] $Comando,

    # stop: segundos de aviso en el chat antes de apagar (0 = sin aviso)
    [int] $Aviso = 30,

    # stop: apaga también la PC del server
    [switch] $ApagarPC
)

$ErrorActionPreference = 'Stop'

$rutaConfig = Join-Path $HOME '.apofis.json'
if (-not (Test-Path $rutaConfig)) {
    throw "No existe $rutaConfig. Copia scripts/apofis.config.example.json a esa ruta y ajusta los valores."
}
$config = Get-Content -Raw -Encoding UTF8 $rutaConfig | ConvertFrom-Json
foreach ($campo in 'Host', 'Usuario', 'RutaRepo') {
    if (-not $config.$campo) { throw "Falta el campo '$campo' en $rutaConfig." }
}
$puerto = 22
if ($config.Puerto) { $puerto = [int] $config.Puerto }
$broadcast = '255.255.255.255'
if ($config.Broadcast) { $broadcast = $config.Broadcast }
$destino = "$($config.Usuario)@$($config.Host)"

function Invoke-Remoto {
    # Ejecuta un comando de bash en la carpeta del repo, en la PC del server.
    # El código de salida queda en $LASTEXITCODE.
    param(
        [Parameter(Mandatory = $true)] [string] $Bash,
        [switch] $Interactivo
    )
    $opciones = @('-p', $puerto)
    if ($Interactivo) { $opciones += '-t' } else { $opciones += @('-o', 'BatchMode=yes') }
    & ssh @opciones $destino "cd '$($config.RutaRepo)' && $Bash"
}

function Test-Ssh {
    # $true si la PC del server responde por SSH
    $ErrorActionPreference = 'Continue'
    & ssh -p $puerto -o BatchMode=yes -o ConnectTimeout=5 $destino true 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Send-WakeOnLan {
    # Envía el "paquete mágico" de Wake-on-LAN: 6 bytes 0xFF y la MAC repetida 16 veces
    param(
        [Parameter(Mandatory = $true)] [string] $Mac,
        [string] $Direccion = '255.255.255.255'
    )
    $bytesMac = $Mac -split '[:-]' | ForEach-Object { [Convert]::ToByte($_, 16) }
    if (@($bytesMac).Count -ne 6) { throw "MAC no válida: $Mac" }
    [byte[]] $paquete = @([byte] 0xFF) * 6 + @($bytesMac) * 16
    $udp = New-Object System.Net.Sockets.UdpClient
    try {
        $udp.EnableBroadcast = $true
        [void] $udp.Send($paquete, $paquete.Length, $Direccion, 9)
    } finally {
        $udp.Close()
    }
}

function Wait-Servidor {
    # Espera a que el server responda por RCON. $true si lo hace antes del límite
    param([int] $Segundos = 300)
    $limite = (Get-Date).AddSeconds($Segundos)
    while ((Get-Date) -lt $limite) {
        Invoke-Remoto 'docker compose exec -T mc rcon-cli minecraft:list >/dev/null 2>&1'
        if ($LASTEXITCODE -eq 0) { return $true }
        Start-Sleep -Seconds 5
    }
    return $false
}

function Show-Estado {
    # Un solo viaje por SSH: el script se envía en base64 para no depender de comillas ni saltos de línea
    $script = @'
id=$(docker compose ps -q mc 2>/dev/null)
if [ -z "$id" ]; then echo "Estado:    apagado"; exit 0; fi
limpiar() { sed -E 's/\x1b\[[0-9;]*m//g; s/§.//g'; }
echo "Estado:    $(docker inspect -f '{{.State.Status}}{{if .State.Health}} ({{.State.Health.Status}}){{end}}' "$id")"
echo "Jugadores: $(docker compose exec -T mc rcon-cli minecraft:list 2>/dev/null | limpiar | head -1)"
echo "TPS:       $(docker compose exec -T mc rcon-cli tps 2>/dev/null | limpiar | head -1)"
echo "RAM:       $(docker stats --no-stream --format '{{.MemUsage}}' "$id")"
echo "Mundo:     $(du -shc data/world data/world_nether data/world_the_end 2>/dev/null | tail -1 | cut -f1)"
echo "Disco:     $(df -h . | awk 'NR==2 {print $4 " libres de " $2}')"
ultimo=$(ls -t backups/*.tar.* 2>/dev/null | grep -v latest | head -1)
echo "Backup:    ${ultimo:-ninguno}"
echo "Túnel:     $(docker compose ps -a --format '{{.State}}' tunnel 2>/dev/null | head -1)"
'@
    $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes(($script -replace "`r", '')))
    Invoke-Remoto "echo $b64 | base64 -d | bash"
}

switch ($Comando) {
    'wake' {
        if (-not $config.Mac) { throw "Falta el campo 'Mac' en $rutaConfig para usar Wake-on-LAN." }
        Send-WakeOnLan -Mac $config.Mac -Direccion $broadcast
        Write-Host 'Paquete de Wake-on-LAN enviado.' -ForegroundColor Green
    }
    'start' {
        if (-not (Test-Ssh)) {
            if (-not $config.Mac) {
                throw 'La PC del server no responde por SSH y no hay MAC configurada para despertarla.'
            }
            Write-Host 'La PC no responde: enviando Wake-on-LAN...' -ForegroundColor Yellow
            Send-WakeOnLan -Mac $config.Mac -Direccion $broadcast
            $limite = (Get-Date).AddMinutes(3)
            while (-not (Test-Ssh)) {
                if ((Get-Date) -gt $limite) { throw 'La PC no respondió por SSH en 3 minutos.' }
                Start-Sleep -Seconds 5
            }
        }
        Write-Host 'Levantando el stack...'
        Invoke-Remoto 'docker compose up -d'
        if ($LASTEXITCODE -ne 0) {
            throw 'docker compose up falló. ¿Falta secrets/playit_secret_key? Ver docs/PLAYIT.md.'
        }
        Write-Host 'Esperando a que Paper esté listo...'
        if (-not (Wait-Servidor)) { throw 'El server no respondió en 5 minutos. Revisa: apofis logs' }
        Write-Host 'Apofis en línea.' -ForegroundColor Green
        Show-Estado
    }
    'stop' {
        if ($Aviso -gt 0) {
            Invoke-Remoto "docker compose exec -T mc rcon-cli 'minecraft:say El server se apagará en $Aviso segundos' >/dev/null"
            Write-Host "Aviso enviado al chat; esperando $Aviso s..."
            Start-Sleep -Seconds $Aviso
        }
        Write-Host 'Backup final...'
        Invoke-Remoto 'docker compose exec -T backup backup now'
        if ($LASTEXITCODE -ne 0) {
            Write-Warning 'El backup final falló; se apaga igualmente (queda el último backup horario).'
        }
        Write-Host 'Apagando (Paper guarda el mundo al cerrar)...'
        Invoke-Remoto 'docker compose down'
        if ($LASTEXITCODE -ne 0) { throw 'docker compose down falló. Revisa: apofis logs' }
        Write-Host 'Apofis apagado.' -ForegroundColor Green
        if ($ApagarPC) {
            Write-Host 'Apagando la PC del server (pedirá tu contraseña de sudo)...'
            Invoke-Remoto 'sudo shutdown -h now' -Interactivo
        }
    }
    'status' { Show-Estado }
    'console' { Invoke-Remoto 'docker compose exec mc rcon-cli' -Interactivo }
    'logs' { Invoke-Remoto 'docker compose logs -f --tail 100 mc' -Interactivo }
    'backup' {
        Invoke-Remoto 'docker compose exec -T backup backup now'
        if ($LASTEXITCODE -ne 0) { throw 'El backup falló. ¿Está encendido el server?' }
        Write-Host 'Backup hecho.' -ForegroundColor Green
    }
}
