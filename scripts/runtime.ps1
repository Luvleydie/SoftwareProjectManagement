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
