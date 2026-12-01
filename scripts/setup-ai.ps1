[CmdletBinding()]
param([switch]$Verificar)
$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path -Parent $PSScriptRoot
$backendDirectory = Join-Path $projectDirectory 'backend'
$pythonExecutable = Join-Path $backendDirectory '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExecutable)) { throw 'Ejecuta preparar.ps1 desde la raiz del proyecto.' }
Write-Host "Proyecto: $projectDirectory"
Write-Host 'Configura JURIDIA_AI_PROVIDER=gemini u openai y su clave privada en backend/.env.'
Write-Host 'Configura JURIDIA_EMBED_PROVIDER con el mismo proveedor. No se instalan modelos locales.'
if ($Verificar) {
    # Explicit flag: a small synthetic request may consume API quota.
    & $pythonExecutable (Join-Path $backendDirectory 'scripts\verify_openai.py')
    if ($LASTEXITCODE -ne 0) { throw 'El proveedor no completo la prueba. Revisa el error anterior.' }
} else {
    Write-Host 'Para comprobar la conexion con una solicitud sintetica: .\scripts\setup-ai.ps1 -Verificar'
}
