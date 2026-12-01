function Stop-juridIAProcessTree([System.Diagnostics.Process]$Process) {
    if ($Process.HasExited) { return }
    $startedAt = $Process.StartTime
    foreach ($childRow in @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($Process.Id)")) {
        $child = Get-Process -Id $childRow.ProcessId -ErrorAction SilentlyContinue
        if ($child -and $child.StartTime -ge $startedAt) { Stop-juridIAProcessTree $child }
    }
    if (-not $Process.HasExited) {
        Stop-Process -Id $Process.Id -ErrorAction SilentlyContinue
        # Wait for this owned process to release its port before a new start.
        if (-not $Process.WaitForExit(5000)) { throw "El proceso $($Process.Id) sigue cerrandose. Espera antes de reiniciar." }
    }
}
