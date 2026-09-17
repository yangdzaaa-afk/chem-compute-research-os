$ErrorActionPreference = "Stop"

$managedEnv = $env:CHEM_COMPUTE_UV_PROJECT_ENVIRONMENT
if (-not $managedEnv) {
    $defaultManagedEnv = "B:\Chem_Compute\.venv-main"
    if (Test-Path -LiteralPath $defaultManagedEnv) {
        $managedEnv = $defaultManagedEnv
    }
}
if ($managedEnv) {
    $env:UV_PROJECT_ENVIRONMENT = $managedEnv
}

Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue

$uv = $env:CHEM_COMPUTE_UV
if (-not $uv) {
    $defaultUv = "B:\Chem_Compute\.tools\bin\uv.cmd"
    if (Test-Path -LiteralPath $defaultUv) {
        $uv = $defaultUv
    } else {
        $uv = "uv"
    }
}

& $uv run --no-sync @args
exit $LASTEXITCODE
