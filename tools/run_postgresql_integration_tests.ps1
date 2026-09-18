# PostgreSQL Integration Test Runner
# Sets up environment and runs PostgreSQL-backed queue and runner tests

$env:CHEM_COMPUTE_TEST_POSTGRES_HOST = "localhost"
$env:CHEM_COMPUTE_TEST_POSTGRES_PORT = "5432"
$env:CHEM_COMPUTE_TEST_POSTGRES_USER = "postgres"
$env:CHEM_COMPUTE_TEST_POSTGRES_PASSWORD = ""
$env:CHEM_COMPUTE_TEST_POSTGRES_DB = "chem_compute"

# Create test schema for isolation
$testSchema = "test_queue_" + (Get-Date -Format "yyyyMMdd_HHmmss")
Write-Host "Test schema: $testSchema"

# Run integration tests
Write-Host "`n=== Running PostgreSQL Queue Integration Tests ===`n"

& B:\Chem_Compute\.venv-main\Scripts\python.exe `
    D:\SYSTEM\Desktop\chem_compute_codex_workspace\tools\run_focused_tests.py `
    packages/chem_compute_core/tests/test_postgresql_queue_and_runner_integration.py `
    -v -s

$exitCode = $LASTEXITCODE

Write-Host "`n=== Test Results ===`n"
if ($exitCode -eq 0) {
    Write-Host "SUCCESS: All PostgreSQL integration tests passed!" -ForegroundColor Green
} else {
    Write-Host "FAILED: Some tests failed (exit code: $exitCode)" -ForegroundColor Red
}

exit $exitCode
