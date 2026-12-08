$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'scripts\runtime.ps1')
$record = Join-Path $PSScriptRoot 'tmp\runtime\processes.json'
if (-not (Test-Path -LiteralPath $record)) { Write-Host 'No hay una ejecución registrada.'; return }
$processEntries = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json
# Assign first: Windows PowerShell 5 can emit the JSON array as one pipeline
# item. Wrapping that pipeline in @() creates an extra array layer.
foreach ($entry in $processEntries) {
    $process = Get-Process -Id $entry.id -ErrorAction SilentlyContinue
    # A string preserves the complete 64-bit process start timestamp in JSON.
    $expectedTicks = if ($entry.started_ticks) { [long]$entry.started_ticks } else { ([datetime]$entry.started).ToUniversalTime().Ticks }
    # Avoid stopping an unrelated process if Windows has reused a recorded PID.
    if ($process -and $process.Path -eq $entry.path -and $process.StartTime.ToUniversalTime().Ticks -eq $expectedTicks) {
        Stop-ProjectProcessTree $process
    }
}
Remove-Item -LiteralPath $record
Write-Host 'Servicios de esta ejecución detenidos.'
