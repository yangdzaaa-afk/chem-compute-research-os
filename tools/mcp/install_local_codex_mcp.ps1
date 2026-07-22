param(
    [string]$CodexMcpRoot = (Join-Path -Path $env:USERPROFILE -ChildPath ".codex\mcp"),
    [string]$RepoRoot = "",
    [string]$ConfigPath = (Join-Path -Path $env:USERPROFILE -ChildPath ".codex\config.toml"),
    [string]$ProtocolPython = "",
    [ValidateSet("full", "router", "hybrid")]
    [string]$ConfigProfile = "router",
    [switch]$UpdateConfig
)

$ErrorActionPreference = "Stop"

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path -LiteralPath (Join-Path -Path $PSScriptRoot -ChildPath "..\..")).Path
}

$RuntimeRoot = Join-Path -Path $CodexMcpRoot -ChildPath "chem-compute-project-mcp"
$RuntimeWrappers = Join-Path -Path $RuntimeRoot -ChildPath "wrappers"
$PowerShellExe = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$DefaultProtocolPython = "B:\Chem_Compute\.venv-main\Scripts\python.exe"
$RouterServer = @{ Name = "chem-compute"; Script = "chem-compute-mcp.ps1"; Argument = "compute" }
$Servers = @(
    @{ Name = "chem-design-kb"; Script = "chem-design-kb-mcp.ps1" },
    @{ Name = "chem-legacy-reuse"; Script = "chem-legacy-reuse-mcp.ps1" },
    @{ Name = "chem-local-runtime"; Script = "chem-local-runtime-mcp.ps1" },
    @{ Name = "chem-wsl-runtime"; Script = "chem-wsl-runtime-mcp.ps1" },
    @{ Name = "chem-remote-cluster"; Script = "chem-remote-cluster-mcp.ps1" },
    @{ Name = "chem-remote-transfer"; Script = "chem-remote-transfer-mcp.ps1" },
    @{ Name = "chem-vaspkit-vtst"; Script = "chem-vaspkit-vtst-mcp.ps1" },
    @{ Name = "chem-authorization"; Script = "chem-authorization-mcp.ps1" },
    @{ Name = "chem-repair-verify"; Script = "chem-repair-verify-mcp.ps1" },
    @{ Name = "chem-vasp"; Script = "chem-vasp-mcp.ps1" },
    @{ Name = "chem-structure"; Script = "chem-structure-mcp.ps1" },
    @{ Name = "chem-defect"; Script = "chem-defect-mcp.ps1" },
    @{ Name = "chem-electronic-post"; Script = "chem-electronic-post-mcp.ps1" },
    @{ Name = "chem-visualization"; Script = "chem-visualization-mcp.ps1" },
    @{ Name = "chem-gaussian"; Script = "chem-gaussian-mcp.ps1" },
    @{ Name = "chem-md-engine"; Script = "chem-md-engine-mcp.ps1" },
    @{ Name = "chem-md-analysis"; Script = "chem-md-analysis-mcp.ps1" },
    @{ Name = "chem-ml-data"; Script = "chem-ml-data-mcp.ps1" },
    @{ Name = "chem-mlip"; Script = "chem-mlip-mcp.ps1" },
    @{ Name = "chem-literature-source"; Script = "chem-literature-source-mcp.ps1" },
    @{ Name = "chem-codex-ops"; Script = "chem-codex-ops-mcp.ps1" },
    @{ Name = "chem-ml-train"; Script = "chem-ml-train-mcp.ps1" },
    @{ Name = "chem-knowledge-claim"; Script = "chem-knowledge-claim-mcp.ps1" },
    @{ Name = "chem-report-render"; Script = "chem-report-render-mcp.ps1" },
    @{ Name = "chem-notebook-experiment"; Script = "chem-notebook-experiment-mcp.ps1" },
    @{ Name = "chem-qc-workflow"; Script = "chem-qc-workflow-mcp.ps1" },
    @{ Name = "chem-reaction-profile"; Script = "chem-reaction-profile-mcp.ps1" },
    @{ Name = "chem-spectroscopy"; Script = "chem-spectroscopy-mcp.ps1" },
    @{ Name = "chem-method-advisor"; Script = "chem-method-advisor-mcp.ps1" }
)
$AllServers = @($RouterServer) + $Servers

function Get-ChemMcpServerArgument {
    param(
        [string]$ServerName,
        [string]$ExplicitArgument = ""
    )
    if ($ExplicitArgument) {
        return $ExplicitArgument
    }
    return $ServerName.Substring("chem-".Length)
}

function New-ChemMcpWrapperContent {
    param(
        [string]$ServerArgument,
        [string]$ProtocolPythonExe = ""
    )

    $configuredProtocolPython = $ProtocolPythonExe.Replace("'", "''")

    return @"
`$ErrorActionPreference = "Stop"

`$RuntimeRoot = Join-Path -Path `$PSScriptRoot -ChildPath "chem-compute-project-mcp"
if (-not (Test-Path -LiteralPath (Join-Path -Path `$RuntimeRoot -ChildPath "chem_mcp_server.py"))) {
    `$RuntimeRoot = Split-Path -Parent `$PSScriptRoot
}

`$RepoRoot = `$env:CHEM_COMPUTE_REPO_ROOT
if (-not `$RepoRoot) {
    `$RepoRootFile = Join-Path -Path `$RuntimeRoot -ChildPath "repo-root.txt"
    if (Test-Path -LiteralPath `$RepoRootFile) {
        `$RepoRoot = (Get-Content -LiteralPath `$RepoRootFile -Raw).Trim()
    }
}
if (-not `$RepoRoot) {
    `$RepoRoot = Split-Path -Parent (Split-Path -Parent `$RuntimeRoot)
}
`$env:CHEM_COMPUTE_REPO_ROOT = `$RepoRoot

`$PackageRoot = Join-Path -Path `$RepoRoot -ChildPath "packages"
`$PackageRoots = @()
if (Test-Path -LiteralPath `$PackageRoot) {
    `$PackageRoots = @(Get-ChildItem -LiteralPath `$PackageRoot -Directory | ForEach-Object {
        `$src = Join-Path -Path `$_.FullName -ChildPath "src"
        if (Test-Path -LiteralPath `$src) {
            `$src
        }
    })
}
`$PythonPathEntries = @(`$PackageRoots + `$RepoRoot)
if (`$env:PYTHONPATH) {
    `$PythonPathEntries += `$env:PYTHONPATH -split [regex]::Escape([System.IO.Path]::PathSeparator)
}
`$env:PYTHONPATH = (`$PythonPathEntries | Where-Object { `$_ } | Select-Object -Unique) -join [System.IO.Path]::PathSeparator

`$Server = Join-Path -Path `$RuntimeRoot -ChildPath "chem_mcp_server.py"
`$ConfiguredProtocolPython = '$configuredProtocolPython'
`$PythonCandidates = @()
if (`$env:CHEM_COMPUTE_PROTOCOL_PYTHON) {
    `$PythonCandidates += `$env:CHEM_COMPUTE_PROTOCOL_PYTHON
}
if (`$ConfiguredProtocolPython) {
    `$PythonCandidates += `$ConfiguredProtocolPython
}
`$PythonCandidates += "B:\Chem_Compute\.venv-main\Scripts\python.exe"
`$PythonExe = `$PythonCandidates | Where-Object { `$_ -and (Test-Path -LiteralPath `$_) } | Select-Object -First 1
if (`$PythonExe) {
    & `$PythonExe `$Server --server $ServerArgument
} else {
    & uv run --project `$RepoRoot python `$Server --server $ServerArgument
}
"@
}

function Remove-ManagedChemMcpConfigBlocks {
    param(
        [string]$ConfigText,
        [object[]]$ManagedServers
    )

    $managedNames = @{}
    foreach ($Server in $ManagedServers) {
        $managedNames[$Server.Name] = $true
    }
    $lines = $ConfigText -split "\r?\n"
    $kept = New-Object System.Collections.Generic.List[string]
    $skip = $false
    foreach ($line in $lines) {
        if ($line -match '^\[mcp_servers\.([^\].]+)(?:\.env)?\]\s*$') {
            $serverName = $Matches[1]
            $skip = $managedNames.ContainsKey($serverName)
        }
        if (-not $skip) {
            $kept.Add($line)
        }
    }
    return ($kept -join [Environment]::NewLine).TrimEnd() + [Environment]::NewLine
}

New-Item -ItemType Directory -Force -Path $CodexMcpRoot | Out-Null
New-Item -ItemType Directory -Force -Path $RuntimeRoot | Out-Null
New-Item -ItemType Directory -Force -Path $RuntimeWrappers | Out-Null

Copy-Item -LiteralPath (Join-Path -Path $PSScriptRoot -ChildPath "chem_mcp_server.py") -Destination (Join-Path -Path $RuntimeRoot -ChildPath "chem_mcp_server.py") -Force
Copy-Item -LiteralPath (Join-Path -Path $PSScriptRoot -ChildPath "chem_mcp_shared.py") -Destination (Join-Path -Path $RuntimeRoot -ChildPath "chem_mcp_shared.py") -Force
Copy-Item -LiteralPath (Join-Path -Path $RepoRoot -ChildPath "tools\design_kb.py") -Destination (Join-Path -Path $RuntimeRoot -ChildPath "design_kb.py") -Force
$ServerSource = Join-Path -Path $PSScriptRoot -ChildPath "servers"
$ServerDestination = Join-Path -Path $RuntimeRoot -ChildPath "servers"
if (Test-Path -LiteralPath $ServerDestination) {
    $runtimeFull = [System.IO.Path]::GetFullPath($RuntimeRoot)
    $destinationFull = [System.IO.Path]::GetFullPath($ServerDestination)
    if (-not $destinationFull.StartsWith($runtimeFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove MCP server destination outside runtime root: $destinationFull"
    }
    Remove-Item -LiteralPath $ServerDestination -Recurse -Force
}
Copy-Item -LiteralPath $ServerSource -Destination $RuntimeRoot -Recurse -Force

$WrapperProtocolPythonExe = ""
if ($ProtocolPython) {
    if (-not (Test-Path -LiteralPath $ProtocolPython)) {
        throw "MCP protocol Python not found: $ProtocolPython. Run uv sync first or pass a valid -ProtocolPython."
    }
    $WrapperProtocolPythonExe = [System.IO.Path]::GetFullPath($ProtocolPython)
}

foreach ($Server in $AllServers) {
    $serverArgument = Get-ChemMcpServerArgument -ServerName $Server.Name -ExplicitArgument $Server.Argument
    $wrapperContent = New-ChemMcpWrapperContent -ServerArgument $serverArgument -ProtocolPythonExe $WrapperProtocolPythonExe
    Set-Content -LiteralPath (Join-Path -Path $CodexMcpRoot -ChildPath $Server.Script) -Value $wrapperContent -Encoding UTF8
    Set-Content -LiteralPath (Join-Path -Path $RuntimeWrappers -ChildPath $Server.Script) -Value $wrapperContent -Encoding UTF8
}

Set-Content -LiteralPath (Join-Path -Path $RuntimeRoot -ChildPath "repo-root.txt") -Value $RepoRoot -Encoding UTF8

if ($UpdateConfig) {
    $ProtocolPythonExe = $WrapperProtocolPythonExe
    if (-not $ProtocolPythonExe) {
        $ProtocolPythonExe = $DefaultProtocolPython
    }
    if (-not (Test-Path -LiteralPath $ProtocolPythonExe)) {
        throw "MCP protocol Python not found: $ProtocolPythonExe. Run uv sync first or pass -ProtocolPython."
    }
    $ProtocolPythonExe = [System.IO.Path]::GetFullPath($ProtocolPythonExe)
    $ServerScriptPath = [System.IO.Path]::GetFullPath((Join-Path -Path $RuntimeRoot -ChildPath "chem_mcp_server.py"))

    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        New-Item -ItemType File -Force -Path $ConfigPath | Out-Null
    }
    $configText = Get-Content -LiteralPath $ConfigPath -Raw
    $configText = Remove-ManagedChemMcpConfigBlocks -ConfigText $configText -ManagedServers $AllServers
    Set-Content -LiteralPath $ConfigPath -Value $configText -Encoding UTF8
    $configuredServers = switch ($ConfigProfile) {
        "router" { @($RouterServer) }
        "hybrid" { $AllServers }
        default { $Servers }
    }
    foreach ($Server in $configuredServers) {
        $name = $Server.Name
        $serverArgument = Get-ChemMcpServerArgument -ServerName $Server.Name -ExplicitArgument $Server.Argument
        $block = @"

[mcp_servers.$name]
type = "stdio"
command = '$ProtocolPythonExe'
args = ['$ServerScriptPath', '--server', '$serverArgument']
startup_timeout_sec = 120

[mcp_servers.$name.env]
CHEM_COMPUTE_REPO_ROOT = '$RepoRoot'
"@
        Add-Content -LiteralPath $ConfigPath -Value $block -Encoding UTF8
        $configText += $block
    }
}

$installSummary = [pscustomobject]@{
    status = "installed"
    codex_mcp_root = $CodexMcpRoot
    runtime_root = $RuntimeRoot
    repo_root = $RepoRoot
    config_path = $ConfigPath
    protocol_python = $(if ($UpdateConfig) { $ProtocolPythonExe } else { $null })
    wrapper_protocol_python = $(if ($WrapperProtocolPythonExe) { $WrapperProtocolPythonExe } else { $null })
    server_count = $Servers.Count
    installed_wrapper_count = $AllServers.Count
    config_profile = $ConfigProfile
    configured_server_count = $(switch ($ConfigProfile) {
        "router" { 1 }
        "hybrid" { $AllServers.Count }
        default { $Servers.Count }
    })
    config_updated = [bool]$UpdateConfig
}
ConvertTo-Json -InputObject $installSummary -Depth 4
