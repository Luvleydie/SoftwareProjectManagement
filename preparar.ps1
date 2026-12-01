[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$projectDirectory = $PSScriptRoot
$backendDirectory = Join-Path $projectDirectory 'backend'
$frontendDirectory = Join-Path $projectDirectory 'frontend'
$pythonExecutable = Join-Path $backendDirectory '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonExecutable)) {
    python -m venv (Join-Path $backendDirectory '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno Python.' }
}
& $pythonExecutable -m pip install -r (Join-Path $backendDirectory 'requirements.lock.txt')
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias de Python.' }
Push-Location $frontendDirectory
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias web.' }
} finally { Pop-Location }
$localConfiguration = Join-Path $backendDirectory '.env'
if (-not (Test-Path -LiteralPath $localConfiguration)) {
    Copy-Item -LiteralPath (Join-Path $backendDirectory '.env.example') -Destination $localConfiguration
    Write-Host 'Configuración creada en backend/.env. Prepara MySQL con backend/scripts/init_mysql.py. Configura Gemini u OpenAI según README.md.'
}
Write-Host 'Dependencias listas. Ejecuta .\iniciar.cmd desde esta carpeta.'
