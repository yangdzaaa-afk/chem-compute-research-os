$url = "https://get.enterprisedb.com/postgresql/postgresql-16.6-1-windows-x64-binaries.zip"
$zipPath = "$env:TEMP\postgresql-16.6-1-windows-x64-binaries.zip"
$destPath = "B:\Chem_Compute\tools\postgresql-16"

"Downloading PostgreSQL from EnterpriseDB..."
"URL: $url"
"Destination: $zipPath"
""

try {
    # Enable TLS 1.2
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    
    # Use Invoke-WebRequest for download
    Invoke-WebRequest -Uri $url -OutFile $zipPath -UseBasicParsing
    
    "Download complete!"
    $size = (Get-Item $zipPath).Length / 1MB
    "File size: {0:N2} MB" -f $size
    
    # Verify ZIP integrity
    "Verifying ZIP integrity..."
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    try {
        $zip = [System.IO.Compression.ZipFile]::OpenRead($zipPath)
        $entryCount = $zip.Entries.Count
        $zip.Dispose()
        "ZIP is valid: $entryCount entries"
    } catch {
        "ERROR: ZIP file is corrupted"
        exit 1
    }
    
    # Extract
    "Creating destination directory..."
    New-Item -ItemType Directory -Path $destPath -Force | Out-Null
    
    "Extracting PostgreSQL (this may take 2-3 minutes)..."
    [System.IO.Compression.ZipFile]::ExtractToDirectory($zipPath, $destPath)
    
    "Extraction complete!"
    
    # Verify
    $pgExe = "$destPath\pgsql\bin\postgres.exe"
    if (Test-Path $pgExe) {
        "SUCCESS: PostgreSQL extracted successfully"
        $exeSize = (Get-Item $pgExe).Length / 1MB
        "postgres.exe: {0:N2} MB" -f $exeSize
    } else {
        "ERROR: postgres.exe not found"
        exit 1
    }
    
} catch {
    "ERROR: $($_.Exception.Message)"
    exit 1
}
