param(
    [Parameter(Mandatory = $true)]
    [string]$RuntimeRoot
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $RuntimeRoot -PathType Container)) {
    throw "Installed Chem MCP runtime root not found: $RuntimeRoot"
}
$runtimeRootFull = [System.IO.Path]::GetFullPath($RuntimeRoot)
$serverPath = [System.IO.Path]::GetFullPath(
    (Join-Path -Path $runtimeRootFull -ChildPath "tools\mcp\chem_mcp_server.py")
)
if (-not (Test-Path -LiteralPath $serverPath -PathType Leaf)) {
    throw "Installed Chem MCP server not found: $serverPath"
}
$legacyServerPath = [System.IO.Path]::GetFullPath(
    (Join-Path -Path $runtimeRootFull -ChildPath "chem_mcp_server.py")
)
$serverPaths = @($serverPath, $legacyServerPath)

$matching = @(Get-CimInstance -ClassName Win32_Process | Where-Object {
    if ($_.Name -notin @("python.exe", "pythonw.exe") -or -not $_.CommandLine) {
        return $false
    }
    foreach ($candidatePath in $serverPaths) {
        if ($_.CommandLine.IndexOf($candidatePath, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
            return $true
        }
    }
    return $false
} | Sort-Object -Property ProcessId)
$stopped = @()
foreach ($process in $matching) {
    $processId = [int]$process.ProcessId
    Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
    if (-not (Get-Process -Id $processId -ErrorAction SilentlyContinue)) {
        $stopped += $processId
    }
}
$remaining = @($matching | Where-Object {
    Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
})
if ($remaining.Count -ne 0) {
    throw "Installed Chem MCP processes remain after restart boundary cleanup"
}

[pscustomobject]@{
    status = "restarted_boundary_cleared"
    runtime_root = $runtimeRootFull
    server_path = $serverPath
    legacy_server_path = $legacyServerPath
    matched_process_ids = @($matching | ForEach-Object { [int]$_.ProcessId })
    stopped_process_ids = $stopped
    stopped_process_count = $stopped.Count
} | ConvertTo-Json -Depth 3
