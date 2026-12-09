[CmdletBinding()]
param([switch]$Demo, [switch]$ConCuenta, [switch]$SegundoPlano, [switch]$AbrirNavegador)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts\runtime.ps1')
if ($Demo -and $ConCuenta) { throw 'Elige -Demo o -ConCuenta, no ambos.' }
$projectDirectory = $PSScriptRoot
Write-Host "Carpeta del proyecto: $projectDirectory"
$frontendDirectory = Join-Path $projectDirectory 'frontend'
$backendDirectory = Join-Path $projectDirectory 'backend'
$pythonExecutable = Join-Path $backendDirectory '.venv\Scripts\python.exe'
$viteExecutable = Join-Path $frontendDirectory 'node_modules\vite\bin\vite.js'
$aiProvider = [Environment]::GetEnvironmentVariable('JURIDIA_AI_PROVIDER', 'Process')
if (-not $aiProvider -and (Test-Path -LiteralPath (Join-Path $backendDirectory '.env'))) {
    $providerLine = Get-Content -LiteralPath (Join-Path $backendDirectory '.env') | Where-Object { $_ -match '^\s*JURIDIA_AI_PROVIDER\s*=' } | Select-Object -Last 1
    if ($providerLine) { $aiProvider = ($providerLine -split '=', 2)[1].Trim().Trim('"').Trim("'") }
}
if (-not $aiProvider) { $aiProvider = 'gemini' }
if (-not $Demo -and $aiProvider -notin @('gemini', 'openai')) {
    throw 'Configura JURIDIA_AI_PROVIDER=gemini u openai en backend/.env. Este inicio no utiliza Ollama.'
}
$logDirectory = Join-Path $projectDirectory 'tmp\runtime'
New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
if (-not (Test-Path -LiteralPath $viteExecutable)) {
    throw 'Primero instala las dependencias: cd frontend; npm ci'
}
if (-not $Demo -and -not (Test-Path -LiteralPath $pythonExecutable)) { throw 'Prepara el entorno Python siguiendo README.md.' }
$nodeExecutable = (Get-Command node -ErrorAction Stop).Source
$started = [System.Collections.Generic.List[System.Diagnostics.Process]]::new()
$variables = @('VITE_DATA_MODE', 'JURIDIA_DEV_PORT_OFFSET')
$previous = @{}
foreach ($name in $variables) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$ready = $false
$recordPath = Join-Path $logDirectory 'processes.json'
$runLock = Open-ProjectRunLock $logDirectory

function Show-ProjectUrl([string]$Url) {
    Write-Host "Better Call Saul disponible en $Url/"
    if ($AbrirNavegador) {
        try { Start-Process -FilePath "$Url/" -ErrorAction Stop }
        catch { Write-Warning 'Puedes abrir la dirección anterior en tu navegador.' }
    }
}
function Wait-Service([string]$Uri, [System.Diagnostics.Process]$Process) {
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        if ($Process.HasExited) { throw "El servicio se cerró. Revisa los registros en $logDirectory" }
        try { return Invoke-RestMethod -Uri $Uri -TimeoutSec 5 } catch { Start-Sleep -Milliseconds 500 }
    }
    throw "No respondió $Uri. Revisa los registros en $logDirectory"
}
try {
    $apiRevision = if (-not $Demo) { Get-ApiRevision $projectDirectory }
    $preferredOffset = 0
    if (Test-Path -LiteralPath $recordPath) {
        [array]$entries = Get-Content -LiteralPath $recordPath -Raw | ConvertFrom-Json
        $owned = @(foreach ($entry in $entries) { Get-RecordedProjectProcess $entry })
        $sameMode = ($entries.Count -eq 1) -eq [bool]$Demo
        if ($owned.Count -gt 0 -and $entries[0].web_port -in (5173..5192)) {
            $preferredOffset = [int]$entries[0].web_port - 5173
        }
        $sameCode = $Demo -or ($entries.Count -gt 0 -and $entries[0].api_revision -eq $apiRevision)
        if ($owned.Count -gt 0 -and $owned.Count -eq $entries.Count -and $sameMode -and $sameCode) {
            $previousPort = if ($entries[0].web_port) { $entries[0].web_port } else { 5173 }
            $previousUrl = "http://127.0.0.1:$previousPort"
            try {
                $page = Invoke-RestMethod -Uri "$previousUrl/" -TimeoutSec 5
                if ($page -match '<title>Better Call Saul</title>' -and ($Demo -or (Invoke-RestMethod -Uri "$previousUrl/api/health" -TimeoutSec 5).database.connected)) {
                    Show-ProjectUrl $previousUrl
                    return
                }
            } catch { Write-Verbose "La ejecución anterior dejó de responder." }
        }
        foreach ($process in $owned) { Stop-ProjectProcessTree $process }
        Remove-Item -LiteralPath $recordPath
    }

    # Keep the web and API together. A different web app on 5173 may also expect its API on 8000.
    $offsets = @($preferredOffset) + @(0..19 | Where-Object { $_ -ne $preferredOffset })
    $foundPort = $false
    foreach ($offset in $offsets) {
        $webPort = 5173 + $offset
        $apiPort = 8000 + $offset
        if ((Test-AvailableLoopbackPort $webPort) -and ($Demo -or (Test-AvailableLoopbackPort $apiPort))) { $foundPort = $true; break }
    }
    if (-not $foundPort) { throw 'No hay un par de puertos locales disponible en los veinte pares del iniciador.' }
    $env:JURIDIA_DEV_PORT_OFFSET = [string]$offset
    $webUrl = "http://127.0.0.1:$webPort"
    if (-not $Demo) {
        $backend = Start-Process -FilePath $pythonExecutable -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port',"$apiPort" -WorkingDirectory $backendDirectory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDirectory 'api.out.log') -RedirectStandardError (Join-Path $logDirectory 'api.err.log')
        $started.Add($backend)
        $health = Wait-Service "http://127.0.0.1:$apiPort/api/health" $backend
        if (-not $health.database.connected) { throw 'La base de datos no está conectada. Revisa backend/.env.' }
        Write-Host "Base de datos: $($health.database.engine). Proveedor IA: $($health.ai.provider). Configurado: $($health.ai.configured). Verificado: $($health.ai.verified)."
        $env:VITE_DATA_MODE = 'api'
    } else {
        $env:VITE_DATA_MODE = 'demo'
    }
    $frontend = Start-Process -FilePath $nodeExecutable -ArgumentList ('"{0}" --host 127.0.0.1' -f $viteExecutable) -WorkingDirectory $frontendDirectory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDirectory 'web.out.log') -RedirectStandardError (Join-Path $logDirectory 'web.err.log')
    $started.Add($frontend)
    $page = Wait-Service "$webUrl/" $frontend
    if ($page -notmatch '<title>Better Call Saul</title>') { throw 'La página recibida no corresponde a Better Call Saul.' }
    if (-not $Demo) {
        $webHealth = Wait-Service "$webUrl/api/health" $frontend
        if (-not $webHealth.database.connected) { throw 'La web no pudo conectar con la API del proyecto.' }
        Write-Host "API disponible en http://127.0.0.1:$apiPort/docs"
    }
    $records = @(
        foreach ($process in $started) {
            [PSCustomObject]@{
                id = $process.Id
                path = $process.Path
                started = $process.StartTime.ToUniversalTime().ToString('o')
                started_ticks = $process.StartTime.ToUniversalTime().Ticks.ToString()
                web_port = $webPort
                api_port = if ($Demo) { $null } else { $apiPort }
                api_revision = $apiRevision
            }
        }
    )
    ConvertTo-Json -InputObject $records | Set-Content -LiteralPath $recordPath -Encoding utf8
    $ready = $true
    $runLock.Dispose()
    $runLock = $null
    Show-ProjectUrl $webUrl
    if ($SegundoPlano) { Write-Host 'Ejecutándose en segundo plano. Para detenerlo: ./detener.ps1' }
    else { Write-Host 'Ctrl+C para detener los servicios iniciados aquí.'; while (-not $frontend.HasExited) { Start-Sleep -Seconds 1 } }
} finally {
    foreach ($name in $variables) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
    try {
        if (-not $SegundoPlano -or -not $ready) {
            foreach ($process in $started) { Stop-ProjectProcessTree $process }
        }
    } finally { if ($runLock) { $runLock.Dispose() } }
}
