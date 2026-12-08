$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts\runtime.ps1')
$record = Join-Path $PSScriptRoot 'tmp\runtime\processes.json'
if (-not (Test-Path -LiteralPath (Split-Path -Parent $record))) { Write-Host 'No hay una ejecución registrada.'; return }
$runLock = Open-ProjectRunLock (Split-Path -Parent $record)
try {
    if (-not (Test-Path -LiteralPath $record)) { Write-Host 'No hay una ejecución registrada.'; return }
    $processEntries = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
    foreach ($entry in $processEntries) {
        $process = Get-RecordedProjectProcess $entry
        if ($process) { Stop-ProjectProcessTree $process }
    }
    Remove-Item -LiteralPath $record
} finally { $runLock.Dispose() }
Write-Host 'Servicios de esta ejecución detenidos.'
