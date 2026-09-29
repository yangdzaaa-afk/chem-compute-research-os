param(
    [string]$CodexMcpRoot = (Join-Path -Path $env:USERPROFILE -ChildPath ".codex\mcp"),
    [string]$RepoRoot = "",
    [string]$ConfigPath = (Join-Path -Path $env:USERPROFILE -ChildPath ".codex\config.toml"),
    [string]$ProtocolPython = "",
    [string]$EvidenceRoot = "",
    [string]$AuthorizationTicketRoot = "",
    [string]$ExpectedConfigSha256 = "",
    [ValidateSet("full", "router", "hybrid")]
    [string]$ConfigProfile = "router",
    [switch]$UpdateConfig
)

$ErrorActionPreference = "Stop"
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false, $true)
$EmptySha256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path -LiteralPath (Join-Path -Path $PSScriptRoot -ChildPath "..\..")).Path
}
$RepoRoot = [System.IO.Path]::GetFullPath($RepoRoot)
$CodexMcpRoot = [System.IO.Path]::GetFullPath($CodexMcpRoot)
$RuntimeRoot = Join-Path -Path $CodexMcpRoot -ChildPath "chem-compute-project-mcp"
$RuntimeWrappers = Join-Path -Path $RuntimeRoot -ChildPath "wrappers"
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

function Assert-PathInsideRoot {
    param(
        [string]$Path,
        [string]$Root
    )
    $pathFull = [System.IO.Path]::GetFullPath($Path)
    $rootFull = [System.IO.Path]::GetFullPath($Root).TrimEnd('\') + '\'
    if (-not $pathFull.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Path escapes installation root: $pathFull"
    }
}

function Reset-InstalledDirectory {
    param(
        [string]$Path,
        [string]$Root
    )
    Assert-PathInsideRoot -Path $Path -Root $Root
    if (Test-Path -LiteralPath $Path) {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
    [System.IO.Directory]::CreateDirectory($Path) | Out-Null
}

function Remove-LegacyBridgeLayout {
    param([string]$Root)
    $legacyEntries = @(
        "chem_mcp_server.py",
        "chem_mcp_shared.py",
        "design_kb.py",
        "structure_review_factory.py",
        "structure_review_runtime_acceptance.py",
        "structure_review_runtime_deployment.py",
        "structure_review_runtime_probe.py",
        "repo-root.txt",
        "servers",
        "tmp_collect_smoke",
        "__pycache__",
        "wrappers"
    )
    foreach ($relativePath in $legacyEntries) {
        $legacyPath = Join-Path -Path $Root -ChildPath $relativePath
        Assert-PathInsideRoot -Path $legacyPath -Root $Root
        if (Test-Path -LiteralPath $legacyPath) {
            Remove-Item -LiteralPath $legacyPath -Recurse -Force
        }
    }
}

function Copy-InstalledDirectory {
    param(
        [string]$Source,
        [string]$Destination,
        [string]$Root
    )
    if (-not (Test-Path -LiteralPath $Source -PathType Container)) {
        return
    }
    Reset-InstalledDirectory -Path $Destination -Root $Root
    & robocopy.exe $Source $Destination /E /XJ /R:1 /W:1 /COPY:DAT /DCOPY:DAT /XD __pycache__ /XF *.pyc *.pyo /NFL /NDL /NJH /NJS /NP /NC /NS | Out-Null
    $copyExitCode = $LASTEXITCODE
    if ($copyExitCode -gt 7) {
        throw "Failed to copy independent MCP runtime directory: $Source"
    }
}

function Get-InstalledPackageSourceRoots {
    param([string]$Root)
    $packageRoot = Join-Path -Path $Root -ChildPath "packages"
    if (-not (Test-Path -LiteralPath $packageRoot -PathType Container)) {
        return @()
    }
    return @(Get-ChildItem -LiteralPath $packageRoot -Directory | Sort-Object -Property Name | ForEach-Object {
        $sourceRoot = Join-Path -Path $_.FullName -ChildPath "src"
        if (Test-Path -LiteralPath $sourceRoot -PathType Container) {
            [System.IO.Path]::GetFullPath($sourceRoot)
        }
    })
}

function Resolve-LocalProtocolPython {
    param([string]$ExplicitPath = "")
    if ($ExplicitPath) {
        if (-not (Test-Path -LiteralPath $ExplicitPath -PathType Leaf)) {
            throw "MCP protocol Python not found: $ExplicitPath"
        }
        return [System.IO.Path]::GetFullPath($ExplicitPath)
    }
    if ($env:CHEM_COMPUTE_PROTOCOL_PYTHON) {
        if (-not (Test-Path -LiteralPath $env:CHEM_COMPUTE_PROTOCOL_PYTHON -PathType Leaf)) {
            throw "CHEM_COMPUTE_PROTOCOL_PYTHON does not exist"
        }
        return [System.IO.Path]::GetFullPath($env:CHEM_COMPUTE_PROTOCOL_PYTHON)
    }
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($pythonCommand -and $pythonCommand.Source -and (Test-Path -LiteralPath $pythonCommand.Source -PathType Leaf)) {
        $candidate = [System.IO.Path]::GetFullPath($pythonCommand.Source)
        if ([System.IO.Path]::GetExtension($candidate).ToLowerInvariant() -in @(".cmd", ".bat")) {
            $launcherText = Get-Content -LiteralPath $candidate -Raw
            $match = [regex]::Match($launcherText, '(?m)^\s*"(?<path>[^"\r\n]*python(?:\.exe)?)"\s+%\*\s*$')
            if (-not $match.Success) {
                throw "Local Python launcher does not expose a real interpreter path: $candidate"
            }
            $candidate = $match.Groups["path"].Value
            if (-not [System.IO.Path]::IsPathRooted($candidate)) {
                $candidate = Join-Path -Path (Split-Path -Parent $candidate) -ChildPath (Split-Path -Leaf $candidate)
            }
            $candidate = [System.IO.Path]::GetFullPath($candidate)
        }
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            throw "Local Python launcher points to a missing interpreter: $candidate"
        }
        $versionOutput = & $candidate --version 2>&1
        if ($LASTEXITCODE -ne 0) {
            throw "Local Python found in PATH but it could not start: $candidate"
        }
        return $candidate
    }
    throw "No local Python was found. Configure CHEM_COMPUTE_PROTOCOL_PYTHON or pass -ProtocolPython."
}

function New-ChemMcpWrapperContent {
    param(
        [string]$ServerArgument,
        [string]$ProtocolPythonExe,
        [string]$ConfiguredEvidenceRoot = "",
        [string]$ConfiguredAuthorizationTicketRoot = ""
    )
    $configuredProtocolPython = $ProtocolPythonExe.Replace("'", "''")
    $configuredEvidenceRoot = $ConfiguredEvidenceRoot.Replace("'", "''")
    $configuredAuthorizationTicketRoot = $ConfiguredAuthorizationTicketRoot.Replace("'", "''")
    return @"
`$ErrorActionPreference = "Stop"

`$RuntimeRoot = Join-Path -Path `$PSScriptRoot -ChildPath "chem-compute-project-mcp"
if (-not (Test-Path -LiteralPath `$RuntimeRoot -PathType Container)) {
    `$RuntimeRoot = Split-Path -Parent `$PSScriptRoot
}
`$Server = Join-Path -Path `$RuntimeRoot -ChildPath "tools\mcp\chem_mcp_server.py"
if (-not (Test-Path -LiteralPath `$Server -PathType Leaf)) {
    throw "Installed Chem MCP server is missing: `$Server"
}

`$InstalledPackageRoot = Join-Path -Path `$RuntimeRoot -ChildPath "packages"
`$InstalledPackageRoots = @(Get-ChildItem -LiteralPath `$InstalledPackageRoot -Directory | Sort-Object -Property Name | ForEach-Object {
    `$sourceRoot = Join-Path -Path `$_.FullName -ChildPath "src"
    if (Test-Path -LiteralPath `$sourceRoot -PathType Container) {
        `$sourceRoot
    }
})
if (`$InstalledPackageRoots.Count -eq 0) {
    throw "Installed Chem MCP package sources are missing: `$InstalledPackageRoot"
}
`$env:CHEM_COMPUTE_INSTALL_ROOT = `$RuntimeRoot
`$env:PYTHONPATH = (@(`$InstalledPackageRoots) + `$RuntimeRoot) -join [System.IO.Path]::PathSeparator
if ('$configuredEvidenceRoot') {
    `$env:CHEM_COMPUTE_EVIDENCE_ROOT = '$configuredEvidenceRoot'
}
if ('$configuredAuthorizationTicketRoot') {
    `$env:CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT = '$configuredAuthorizationTicketRoot'
}

`$ConfiguredProtocolPython = '$configuredProtocolPython'
`$PythonCandidates = @()
if (`$env:CHEM_COMPUTE_PROTOCOL_PYTHON) {
    `$PythonCandidates += `$env:CHEM_COMPUTE_PROTOCOL_PYTHON
}
if (`$ConfiguredProtocolPython) {
    `$PythonCandidates += `$ConfiguredProtocolPython
}
`$PythonExe = `$PythonCandidates | Where-Object { `$_ -and (Test-Path -LiteralPath `$_ -PathType Leaf) } | Select-Object -First 1
if (-not `$PythonExe) {
    throw "Chem MCP protocol Python is not configured or does not exist"
}
& `$PythonExe `$Server --server $ServerArgument
"@
}

function Remove-ManagedChemMcpConfigBlocks {
    param(
        [string]$ConfigText,
        [object[]]$ManagedServers
    )
    $managedNames = @{}
    foreach ($server in $ManagedServers) {
        $managedNames[$server.Name] = $true
    }
    $matches = [regex]::Matches($ConfigText, '.*?(?:\r\n|\n|\r|$)')
    $kept = New-Object System.Text.StringBuilder
    $skip = $false
    foreach ($match in $matches) {
        if (-not $match.Value) {
            continue
        }
        $line = $match.Value.TrimEnd("`r", "`n")
        if ($line -match '^\[mcp_servers\.([^\].]+)(?:\.env)?\]\s*$') {
            $skip = $managedNames.ContainsKey($Matches[1])
        } elseif ($line -match '^\[') {
            $skip = $false
        }
        if (-not $skip) {
            [void]$kept.Append($match.Value)
        }
    }
    return $kept.ToString()
}

function Read-Utf8Document {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        return [pscustomobject]@{ Text = ""; HasBom = $false }
    }
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    $hasBom = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
    try {
        if ($hasBom) {
            $text = $Utf8NoBom.GetString($bytes, 3, $bytes.Length - 3)
        } else {
            $text = $Utf8NoBom.GetString($bytes)
        }
    } catch {
        throw "Codex config must be valid UTF-8 before Chem MCP installation: $Path"
    }
    return [pscustomobject]@{ Text = $text; HasBom = $hasBom }
}

function Write-Utf8Document {
    param(
        [string]$Path,
        [string]$Text,
        [bool]$WithBom = $false
    )
    $bytes = $Utf8NoBom.GetBytes($Text)
    if ($WithBom) {
        $combined = New-Object byte[] ($bytes.Length + 3)
        $combined[0] = 0xEF
        $combined[1] = 0xBB
        $combined[2] = 0xBF
        [System.Array]::Copy($bytes, 0, $combined, 3, $bytes.Length)
        $bytes = $combined
    }
    [System.IO.File]::WriteAllBytes($Path, $bytes)
}

function Get-Sha256Hex {
    param([string]$Path)
    $stream = [System.IO.File]::OpenRead($Path)
    $hasher = [System.Security.Cryptography.SHA256]::Create()
    try {
        $digest = $hasher.ComputeHash($stream)
    } finally {
        $hasher.Dispose()
        $stream.Dispose()
    }
    return -join @($digest | ForEach-Object { $_.ToString("x2") })
}

function Get-ConfigSha256Hex {
    param([string]$Path)
    if (Test-Path -LiteralPath $Path -PathType Leaf) {
        return Get-Sha256Hex -Path $Path
    }
    if (Test-Path -LiteralPath $Path) {
        throw "Codex config path is not a file: $Path"
    }
    return $EmptySha256
}

function Write-InstallManifest {
    param([string]$Root)
    $manifestPath = Join-Path -Path $Root -ChildPath "install-manifest.json"
    $persistentRoots = @{
        "config" = $true
        "examples" = $true
        "identity" = $true
        "installation-records" = $true
    }
    $installedFiles = @(Get-ChildItem -LiteralPath $Root -Recurse -File | Sort-Object -Property FullName)
    $files = @(foreach ($file in $installedFiles) {
        if ($file.FullName -eq $manifestPath) {
            continue
        }
        $relativePath = $file.FullName.Substring($Root.Length).TrimStart('\').Replace('\', '/')
        $topLevel = $relativePath.Split('/')[0]
        if ($persistentRoots.ContainsKey($topLevel)) {
            continue
        }
        [pscustomobject]@{
            relative_path = $relativePath
            sha256 = Get-Sha256Hex -Path $file.FullName
            byte_size = $file.Length
        }
    })
    $manifest = [ordered]@{
        schema_version = "chem_compute_mcp.independent_install_manifest.v1"
        layout = "self_contained_source_snapshot"
        file_count = $files.Count
        files = $files
    }
    $json = ConvertTo-Json -InputObject $manifest -Depth 6 -Compress
    Write-Utf8Document -Path $manifestPath -Text ($json + "`n")
    return $manifestPath
}

$ObservedConfigSha256 = $null
if ($ExpectedConfigSha256) {
    if ($ExpectedConfigSha256 -notmatch '^[0-9a-fA-F]{64}$') {
        throw "Expected config SHA-256 must be 64 hexadecimal characters"
    }
    $ObservedConfigSha256 = Get-ConfigSha256Hex -Path $ConfigPath
    if ($ObservedConfigSha256 -ne $ExpectedConfigSha256.ToLowerInvariant()) {
        throw "Codex config hash changed before install"
    }
}

$ConfiguredAuthorizationTicketRoot = ""
$ConfiguredEvidenceRoot = ""
if ($EvidenceRoot) {
    $ConfiguredEvidenceRoot = [System.IO.Path]::GetFullPath($EvidenceRoot)
    if (-not (Test-Path -LiteralPath $ConfiguredEvidenceRoot -PathType Container)) {
        throw "Evidence root must be an existing directory: $ConfiguredEvidenceRoot"
    }
    $evidenceRootItem = Get-Item -LiteralPath $ConfiguredEvidenceRoot -Force
    if ($evidenceRootItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Evidence root must not be a reparse point: $ConfiguredEvidenceRoot"
    }
}
if ($AuthorizationTicketRoot) {
    if (-not $EvidenceRoot) {
        throw "Authorization ticket root requires an explicit EvidenceRoot so project roots cannot be shared accidentally"
    }
    $ConfiguredAuthorizationTicketRoot = [System.IO.Path]::GetFullPath($AuthorizationTicketRoot)
    if (-not (Test-Path -LiteralPath $ConfiguredAuthorizationTicketRoot -PathType Container)) {
        throw "Authorization ticket root must be an existing directory: $ConfiguredAuthorizationTicketRoot"
    }
    $authorizationRootItem = Get-Item -LiteralPath $ConfiguredAuthorizationTicketRoot -Force
    if ($authorizationRootItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        throw "Authorization ticket root must not be a reparse point: $ConfiguredAuthorizationTicketRoot"
    }
    $evidenceRootPrefix = $ConfiguredEvidenceRoot.TrimEnd('\') + '\'
    if (-not $ConfiguredAuthorizationTicketRoot.StartsWith($evidenceRootPrefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Authorization ticket root must be inside EvidenceRoot: $ConfiguredAuthorizationTicketRoot"
    }
}

[System.IO.Directory]::CreateDirectory($CodexMcpRoot) | Out-Null
[System.IO.Directory]::CreateDirectory($RuntimeRoot) | Out-Null
Remove-LegacyBridgeLayout -Root $RuntimeRoot

$runtimePackages = Join-Path -Path $RuntimeRoot -ChildPath "packages"
Reset-InstalledDirectory -Path $runtimePackages -Root $RuntimeRoot
$sourcePackages = Join-Path -Path $RepoRoot -ChildPath "packages"
$packageDirectories = @(Get-ChildItem -LiteralPath $sourcePackages -Directory | Sort-Object -Property Name)
foreach ($packageDirectory in $packageDirectories) {
    $sourceRoot = Join-Path -Path $packageDirectory.FullName -ChildPath "src"
    if (-not (Test-Path -LiteralPath $sourceRoot -PathType Container)) {
        continue
    }
    $installedPackage = Join-Path -Path $runtimePackages -ChildPath $packageDirectory.Name
    [System.IO.Directory]::CreateDirectory($installedPackage) | Out-Null
    Copy-InstalledDirectory -Source $sourceRoot -Destination (Join-Path -Path $installedPackage -ChildPath "src") -Root $RuntimeRoot
    $packageMetadata = Join-Path -Path $packageDirectory.FullName -ChildPath "pyproject.toml"
    if (Test-Path -LiteralPath $packageMetadata -PathType Leaf) {
        Copy-Item -LiteralPath $packageMetadata -Destination $installedPackage -Force
    }
}

$runtimeTools = Join-Path -Path $RuntimeRoot -ChildPath "tools"
Reset-InstalledDirectory -Path $runtimeTools -Root $RuntimeRoot
$sourceMcp = Join-Path -Path $RepoRoot -ChildPath "tools\mcp"
Copy-InstalledDirectory -Source $sourceMcp -Destination (Join-Path -Path $runtimeTools -ChildPath "mcp") -Root $RuntimeRoot
Copy-Item -LiteralPath (Join-Path -Path $RepoRoot -ChildPath "tools\design_kb.py") -Destination $runtimeTools -Force
foreach ($assetDirectory in @("schemas", "fixtures", "prompts")) {
    $sourceAsset = Join-Path -Path $RepoRoot -ChildPath $assetDirectory
    $destinationAsset = Join-Path -Path $RuntimeRoot -ChildPath $assetDirectory
    Copy-InstalledDirectory -Source $sourceAsset -Destination $destinationAsset -Root $RuntimeRoot
}
foreach ($metadataFile in @("pyproject.toml", "uv.lock")) {
    $sourceMetadata = Join-Path -Path $RepoRoot -ChildPath $metadataFile
    if (Test-Path -LiteralPath $sourceMetadata -PathType Leaf) {
        Copy-Item -LiteralPath $sourceMetadata -Destination $RuntimeRoot -Force
    }
}
Reset-InstalledDirectory -Path $RuntimeWrappers -Root $RuntimeRoot

$WrapperProtocolPythonExe = Resolve-LocalProtocolPython -ExplicitPath $ProtocolPython

foreach ($server in $AllServers) {
    $serverArgument = Get-ChemMcpServerArgument -ServerName $server.Name -ExplicitArgument $server.Argument
    $wrapperContent = New-ChemMcpWrapperContent -ServerArgument $serverArgument -ProtocolPythonExe $WrapperProtocolPythonExe -ConfiguredEvidenceRoot $ConfiguredEvidenceRoot -ConfiguredAuthorizationTicketRoot $ConfiguredAuthorizationTicketRoot
    Write-Utf8Document -Path (Join-Path -Path $CodexMcpRoot -ChildPath $server.Script) -Text $wrapperContent
    Write-Utf8Document -Path (Join-Path -Path $RuntimeWrappers -ChildPath $server.Script) -Text $wrapperContent
}

$installManifestPath = Write-InstallManifest -Root $RuntimeRoot
$installedPackageSourceRoots = @(Get-InstalledPackageSourceRoots -Root $RuntimeRoot)
if ($installedPackageSourceRoots.Count -eq 0) {
    throw "Independent Chem MCP install contains no package source roots"
}
$configPythonPath = (@($installedPackageSourceRoots) + $RuntimeRoot) -join [System.IO.Path]::PathSeparator

$ProtocolPythonExe = $WrapperProtocolPythonExe
if ($UpdateConfig) {
    if ($ExpectedConfigSha256) {
        $CurrentConfigSha256 = Get-ConfigSha256Hex -Path $ConfigPath
        if ($CurrentConfigSha256 -ne $ObservedConfigSha256) {
            throw "Codex config changed during install"
        }
    }
    $serverScriptPath = Join-Path -Path $RuntimeRoot -ChildPath "tools\mcp\chem_mcp_server.py"
    $configDirectory = Split-Path -Parent ([System.IO.Path]::GetFullPath($ConfigPath))
    [System.IO.Directory]::CreateDirectory($configDirectory) | Out-Null
    $document = Read-Utf8Document -Path $ConfigPath
    $configText = Remove-ManagedChemMcpConfigBlocks -ConfigText $document.Text -ManagedServers $AllServers
    if ($configText -and -not ($configText.EndsWith("`n") -or $configText.EndsWith("`r"))) {
        $configText += [Environment]::NewLine
    }
    $configuredServers = switch ($ConfigProfile) {
        "router" { @($RouterServer) }
        "hybrid" { $AllServers }
        default { $Servers }
    }
    foreach ($server in $configuredServers) {
        $name = $server.Name
        $serverArgument = Get-ChemMcpServerArgument -ServerName $server.Name -ExplicitArgument $server.Argument
        $escapedPython = $ProtocolPythonExe.Replace("'", "''")
        $escapedServer = $serverScriptPath.Replace("'", "''")
        $escapedPythonPath = $configPythonPath.Replace("'", "''")
        $authorizationTicketRootLine = ""
        $evidenceRootLine = ""
        if ($ConfiguredEvidenceRoot) {
            $escapedEvidenceRoot = $ConfiguredEvidenceRoot.Replace("'", "''")
            $evidenceRootLine = "CHEM_COMPUTE_EVIDENCE_ROOT = '$escapedEvidenceRoot'`n"
        }
        if ($ConfiguredAuthorizationTicketRoot) {
            $escapedAuthorizationTicketRoot = $ConfiguredAuthorizationTicketRoot.Replace("'", "''")
            $authorizationTicketRootLine = "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT = '$escapedAuthorizationTicketRoot'`n"
        }
        $block = @"

[mcp_servers.$name]
type = "stdio"
command = '$escapedPython'
args = ['$escapedServer', '--server', '$serverArgument']
startup_timeout_sec = 120
tool_timeout_sec = 300

[mcp_servers.$name.env]
CHEM_COMPUTE_INSTALL_ROOT = '$RuntimeRoot'
PYTHONPATH = '$escapedPythonPath'
$evidenceRootLine
$authorizationTicketRootLine
"@
        $configText += $block
    }
    Write-Utf8Document -Path $ConfigPath -Text $configText -WithBom $document.HasBom
}

$FinalConfigSha256 = Get-ConfigSha256Hex -Path $ConfigPath
if (-not $UpdateConfig -and $ExpectedConfigSha256 -and $FinalConfigSha256 -ne $ObservedConfigSha256) {
    throw "Codex config changed during independent MCP install"
}

$installSummary = [pscustomobject]@{
    status = "installed"
    codex_mcp_root = $CodexMcpRoot
    runtime_root = $RuntimeRoot
    install_manifest_path = $installManifestPath
    config_path = $ConfigPath
    protocol_python = $(if ($UpdateConfig) { $ProtocolPythonExe } else { $null })
    wrapper_protocol_python = $(if ($WrapperProtocolPythonExe) { $WrapperProtocolPythonExe } else { $null })
    server_count = $Servers.Count
    installed_wrapper_count = $AllServers.Count
    config_profile = $ConfigProfile
    configured_server_count = $(if (-not $UpdateConfig) {
        0
    } else {
        switch ($ConfigProfile) {
            "router" { 1 }
            "hybrid" { $AllServers.Count }
            default { $Servers.Count }
        }
    })
    config_updated = [bool]$UpdateConfig
    config_preinstall_sha256 = $ObservedConfigSha256
    config_postinstall_sha256 = $FinalConfigSha256
}
ConvertTo-Json -InputObject $installSummary -Depth 4
