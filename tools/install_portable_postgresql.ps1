# Install Portable PostgreSQL for Chem Compute Testing
# Target: B:\Chem_Compute\tools\postgresql

$ErrorActionPreference = "Stop"

$INSTALL_ROOT = "B:\Chem_Compute\tools"
$PG_VERSION = "16.6-1"
$PG_BASE_URL = "https://get.enterprisedb.com/postgresql"
$PG_ZIP_NAME = "postgresql-$PG_VERSION-windows-x64-binaries.zip"
$PG_URL = "$PG_BASE_URL/$PG_ZIP_NAME"
$PG_INSTALL_DIR = "$INSTALL_ROOT\postgresql-16"
$PG_DATA_DIR = "$INSTALL_ROOT\pgdata"
$PG_TEMP_ZIP = "$env:TEMP\$PG_ZIP_NAME"

Write-Host "=== Portable PostgreSQL Installation ===" -ForegroundColor Cyan
Write-Host "Version: $PG_VERSION"
Write-Host "Install Directory: $PG_INSTALL_DIR"
Write-Host "Data Directory: $PG_DATA_DIR"
Write-Host ""

# Check if already installed
if (Test-Path "$PG_INSTALL_DIR\pgsql\bin\postgres.exe") {
    Write-Host "PostgreSQL already installed at $PG_INSTALL_DIR" -ForegroundColor Yellow
    Write-Host "Skipping download and extraction"
    $SKIP_INSTALL = $true
} else {
    $SKIP_INSTALL = $false
    
    # Create installation directory
    Write-Host "Creating installation directory..." -ForegroundColor Green
    New-Item -ItemType Directory -Path $INSTALL_ROOT -Force | Out-Null
    
    # Download PostgreSQL binaries
    Write-Host "Downloading PostgreSQL $PG_VERSION binaries..." -ForegroundColor Green
    Write-Host "URL: $PG_URL"
    Write-Host "This may take a few minutes (approx 200 MB)..."
    
    try {
        Invoke-WebRequest -Uri $PG_URL -OutFile $PG_TEMP_ZIP -UseBasicParsing
        Write-Host "Download complete: $PG_TEMP_ZIP" -ForegroundColor Green
    } catch {
        Write-Host "ERROR: Failed to download PostgreSQL" -ForegroundColor Red
        Write-Host $_.Exception.Message
        exit 1
    }
    
    # Extract binaries
    Write-Host "Extracting PostgreSQL binaries..." -ForegroundColor Green
    try {
        Expand-Archive -Path $PG_TEMP_ZIP -DestinationPath $PG_INSTALL_DIR -Force
        Write-Host "Extraction complete" -ForegroundColor Green
    } catch {
        Write-Host "ERROR: Failed to extract PostgreSQL" -ForegroundColor Red
        Write-Host $_.Exception.Message
        exit 1
    }
    
    # Cleanup
    Remove-Item $PG_TEMP_ZIP -Force -ErrorAction SilentlyContinue
}

# Initialize database cluster if not exists
if (-not (Test-Path "$PG_DATA_DIR\postgresql.conf")) {
    Write-Host "Initializing PostgreSQL database cluster..." -ForegroundColor Green
    
    New-Item -ItemType Directory -Path $PG_DATA_DIR -Force | Out-Null
    
    $initdb = "$PG_INSTALL_DIR\pgsql\bin\initdb.exe"
    & $initdb -D $PG_DATA_DIR -U postgres -E UTF8 --locale=C --auth=trust
    
    if ($LASTEXITCODE -ne 0) {
        Write-Host "ERROR: Failed to initialize database cluster" -ForegroundColor Red
        exit 1
    }
    
    Write-Host "Database cluster initialized" -ForegroundColor Green
} else {
    Write-Host "Database cluster already exists at $PG_DATA_DIR" -ForegroundColor Yellow
}

# Configure PostgreSQL
Write-Host "Configuring PostgreSQL..." -ForegroundColor Green

$pgconf = "$PG_DATA_DIR\postgresql.conf"
$pghba = "$PG_DATA_DIR\pg_hba.conf"

# Update postgresql.conf
$config = @"

# Chem Compute Test Configuration
port = 5432
max_connections = 100
shared_buffers = 128MB
"@

Add-Content -Path $pgconf -Value $config

# Update pg_hba.conf for local trust auth
$hba = @"

# Chem Compute Test Auth
host    all    all    127.0.0.1/32    trust
host    all    all    ::1/128         trust
"@

Add-Content -Path $pghba -Value $hba

Write-Host "Configuration complete" -ForegroundColor Green
Write-Host ""

# Create startup script
$startScript = @"
@echo off
echo Starting PostgreSQL...
`"$PG_INSTALL_DIR\pgsql\bin\pg_ctl.exe`" -D `"$PG_DATA_DIR`" -l `"$PG_DATA_DIR\logfile`" start
echo PostgreSQL started on port 5432
pause
"@

$startScriptPath = "$INSTALL_ROOT\start_postgresql.bat"
Set-Content -Path $startScriptPath -Value $startScript

# Create stop script
$stopScript = @"
@echo off
echo Stopping PostgreSQL...
`"$PG_INSTALL_DIR\pgsql\bin\pg_ctl.exe`" -D `"$PG_DATA_DIR`" stop
echo PostgreSQL stopped
pause
"@

$stopScriptPath = "$INSTALL_ROOT\stop_postgresql.bat"
Set-Content -Path $stopScriptPath -Value $stopScript

# Create status script
$statusScript = @"
@echo off
`"$PG_INSTALL_DIR\pgsql\bin\pg_ctl.exe`" -D `"$PG_DATA_DIR`" status
pause
"@

$statusScriptPath = "$INSTALL_ROOT\status_postgresql.bat"
Set-Content -Path $statusScriptPath -Value $statusScript

Write-Host "=== Installation Complete ===" -ForegroundColor Cyan
Write-Host ""
Write-Host "PostgreSQL Location: $PG_INSTALL_DIR\pgsql"
Write-Host "Data Directory: $PG_DATA_DIR"
Write-Host ""
Write-Host "Management Scripts:" -ForegroundColor Green
Write-Host "  Start:  $startScriptPath"
Write-Host "  Stop:   $stopScriptPath"
Write-Host "  Status: $statusScriptPath"
Write-Host ""
Write-Host "To start PostgreSQL now, run:" -ForegroundColor Yellow
Write-Host "  & `"$startScriptPath`""
Write-Host ""
Write-Host "Connection details:" -ForegroundColor Green
Write-Host "  Host: localhost"
Write-Host "  Port: 5432"
Write-Host "  User: postgres"
Write-Host "  Password: (none - trust authentication)"
Write-Host "  Database: postgres (default)"
