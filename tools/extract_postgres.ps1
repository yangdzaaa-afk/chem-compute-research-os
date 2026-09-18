$zipPath = "$env:TEMP\postgresql-16.6-1-windows-x64-binaries.zip"
$destPath = "B:\Chem_Compute\tools\postgresql-16"

"Checking ZIP: $zipPath"
if (Test-Path $zipPath) {
    $size = (Get-Item $zipPath).Length / 1MB
    "ZIP found: {0:N2} MB" -f $size
} else {
    "ERROR: ZIP not found"
    exit 1
}

"Creating destination: $destPath"
New-Item -ItemType Directory -Path $destPath -Force | Out-Null

"Extracting (please wait)..."
Expand-Archive -Path $zipPath -DestinationPath $destPath -Force

"Checking result..."
$pgExe = "$destPath\pgsql\bin\postgres.exe"
if (Test-Path $pgExe) {
    "SUCCESS: PostgreSQL extracted"
    "Location: $pgExe"
} else {
    "ERROR: postgres.exe not found"
    "Contents of ${destPath}:"
    Get-ChildItem $destPath
}
