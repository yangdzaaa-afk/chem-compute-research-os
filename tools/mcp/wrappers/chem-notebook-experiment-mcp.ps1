$ErrorActionPreference = "Stop"

$RuntimeRoot = Join-Path -Path $PSScriptRoot -ChildPath "chem-compute-project-mcp"
if (-not (Test-Path -LiteralPath (Join-Path -Path $RuntimeRoot -ChildPath "chem_mcp_server.py"))) {
    $RuntimeRoot = Split-Path -Parent $PSScriptRoot
}

$RepoRoot = $env:CHEM_COMPUTE_REPO_ROOT
if (-not $RepoRoot) {
    $RepoRootFile = Join-Path -Path $RuntimeRoot -ChildPath "repo-root.txt"
    if (Test-Path -LiteralPath $RepoRootFile) {
        $RepoRoot = (Get-Content -LiteralPath $RepoRootFile -Raw).Trim()
    }
}
if (-not $RepoRoot) {
    $RepoRoot = Split-Path -Parent (Split-Path -Parent $RuntimeRoot)
}
$env:CHEM_COMPUTE_REPO_ROOT = $RepoRoot

$Server = Join-Path -Path $RuntimeRoot -ChildPath "chem_mcp_server.py"
& uv run --project $RepoRoot python $Server --server notebook-experiment
