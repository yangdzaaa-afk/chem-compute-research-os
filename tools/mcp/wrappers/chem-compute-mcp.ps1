$ErrorActionPreference = "Stop"
$RuntimeRoot = Join-Path -Path $PSScriptRoot -ChildPath ".."
$Server = Join-Path -Path $RuntimeRoot -ChildPath "chem_mcp_server.py"
$Python = $env:CHEM_COMPUTE_PROTOCOL_PYTHON
if (-not $Python) { $Python = "python" }
& $Python $Server --server compute
