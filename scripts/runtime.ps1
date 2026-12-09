function Open-ProjectRunLock([string]$Directory) {
    $lockPath = Join-Path $Directory 'startup.lock'
    try {
        return [IO.File]::Open($lockPath, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::None)
    } catch [IO.IOException] {
        throw 'Hay otro inicio o cierre en curso para esta carpeta. Espera a que termine.'
    }
}

function Get-RecordedProjectProcess($Entry) {
    $candidate = Get-Process -Id $Entry.id -ErrorAction SilentlyContinue
    if (-not $candidate) { return }
    # Older records only stored the timestamp. Newer ones preserve all 64 bits.
    $expected = if ($Entry.started_ticks) { [long]$Entry.started_ticks } else { ([datetime]$Entry.started).ToUniversalTime().Ticks }
    if ($candidate.Path -eq $Entry.path -and $candidate.StartTime.ToUniversalTime().Ticks -eq $expected) {
        return $candidate
    }
}

function Get-ApiRevision([string]$ProjectDirectory) {
    # Uvicorn loads these modules once at startup.
    $backend = Join-Path $ProjectDirectory 'backend'
    $files = @(
        Get-ChildItem -LiteralPath (Join-Path $backend 'app'), (Join-Path $ProjectDirectory 'rag') -Recurse -File -Filter '*.py'
        Get-Item -LiteralPath (Join-Path $backend 'requirements.lock.txt')
    )
    $parts = @(foreach ($file in ($files | Sort-Object FullName)) {
        $file.FullName.Substring($ProjectDirectory.Length) + '=' + (Get-FileHash -Algorithm SHA256 -LiteralPath $file.FullName).Hash
    })
    # Do not open credentials or files that may already be open in Word.
    $inputs = @(
        Get-Item -LiteralPath (Join-Path $backend '.env') -ErrorAction SilentlyContinue
        Get-ChildItem -LiteralPath (Join-Path $backend 'app/sample_files') -File | Where-Object {
            $_.Extension -in '.txt','.pdf','.docx' -and -not $_.Name.StartsWith('~$')
        }
    )
    foreach ($file in ($inputs | Sort-Object FullName)) {
        $parts += "$($file.Name)=$($file.LastWriteTimeUtc.Ticks),$($file.Length)"
    }
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes(($parts -join "`n")))) }
    finally { $sha.Dispose() }
}

function Test-AvailableLoopbackPort([int]$Port) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
    try {
        $listener.Server.ExclusiveAddressUse = $true
        $listener.Start()
        return $true
    } catch [Net.Sockets.SocketException] {
        return $false
    } finally {
        $listener.Stop()
    }
}

function Stop-ProjectProcessTree([System.Diagnostics.Process]$Process) {
    if ($Process.HasExited) { return }
    $startedAt = $Process.StartTime
    foreach ($childRow in @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($Process.Id)")) {
        $child = Get-Process -Id $childRow.ProcessId -ErrorAction SilentlyContinue
        if ($child -and $child.StartTime -ge $startedAt) { Stop-ProjectProcessTree $child }
    }
    if (-not $Process.HasExited) {
        Stop-Process -Id $Process.Id -ErrorAction SilentlyContinue
        # Wait for this owned process to release its port before a new start.
        if (-not $Process.WaitForExit(5000)) { throw "El proceso $($Process.Id) sigue cerrandose. Espera antes de reiniciar." }
    }
}
