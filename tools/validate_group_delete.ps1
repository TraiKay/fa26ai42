param(
    [string[]]$TestArguments = @('-q', 'tests/integration/test_event_group_delete.py', 'tests/integration/test_event_groups.py'),
    [switch]$FullValidation,
    [switch]$MigrationRoundTrip
)
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $reuseRoot 'backend'
$python = Join-Path $backendRoot '.venv\Scripts\python.exe'
$runId = [DateTime]::UtcNow.ToString('yyyyMMddHHmmss') + '_' + [Guid]::NewGuid().ToString('N').Substring(0,8)
$testSchema = 'group_delete_' + $runId
$runtime = Join-Path $backendRoot ('.runtime\' + $testSchema)
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$keys = @('DATABASE_URL','TEST_DATABASE_URL','TEST_REDIS_URL','PGOPTIONS','GROUP_DELETE_TEST_SCHEMA')
$saved = @{}
foreach ($key in $keys) { $saved[$key] = [Environment]::GetEnvironmentVariable($key) }
if ($FullValidation) {
    $TestArguments = @('-q','--cov=fa26ai42_backend','--cov-report=term-missing','--cov-fail-under=100')
    $MigrationRoundTrip = $true
}
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Test containers unavailable.' }
    $testPassword = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($testPassword)) { throw 'Test secret unavailable.' }
    $encodedPassword = [Uri]::EscapeDataString($testPassword.Trim())
    $env:TEST_DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${encodedPassword}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:DATABASE_URL = $env:TEST_DATABASE_URL
    $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/12'
    $env:GROUP_DELETE_TEST_SCHEMA = $testSchema
    @'
import os,re
from sqlalchemy import create_engine,text
from sqlalchemy.engine import make_url
url=make_url(os.environ['TEST_DATABASE_URL'])
assert (url.host,url.port,url.database,url.username)==('127.0.0.1',55432,'fa26ai42_migration_test','fa26ai42_test')
name=os.environ['GROUP_DELETE_TEST_SCHEMA']
assert re.fullmatch(r'group_delete_[0-9]{14}_[a-f0-9]{8}',name)
engine=create_engine(url)
with engine.begin() as connection:
    connection.execute(text('CREATE SCHEMA '+name))
engine.dispose()
'@ | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Isolated test schema creation failed.' }
    $env:PGOPTIONS = "-c search_path=$testSchema"
    Push-Location $backendRoot
    try {
        & $python -m alembic -c alembic.ini upgrade head
        if ($LASTEXITCODE -ne 0) { throw 'Migration failed on new test schema.' }
        & $python -m alembic -c alembic.ini check
        if ($LASTEXITCODE -ne 0) { throw 'Migration/model drift.' }
        & $python -m pytest @TestArguments
        if ($LASTEXITCODE -ne 0) { throw 'Backend tests failed; test schema and artifacts retained.' }
        if ($MigrationRoundTrip) {
            & $python -m alembic -c alembic.ini downgrade a13e20261125
            if ($LASTEXITCODE -ne 0) { throw 'Empty test schema downgrade failed.' }
            & $python -m alembic -c alembic.ini upgrade head
            if ($LASTEXITCODE -ne 0) { throw 'Test schema re-upgrade failed.' }
            & $python -m alembic -c alembic.ini check
            if ($LASTEXITCODE -ne 0) { throw 'Schema drift after round-trip.' }
        }
    } finally { Pop-Location }
    [ordered]@{run_id=$runId;schema=$testSchema;full_validation=[bool]$FullValidation;round_trip=[bool]$MigrationRoundTrip;passed=$true;production_touched=$false} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $runtime 'result.json') -Encoding UTF8
    $runtime | Set-Content -LiteralPath (Join-Path $backendRoot '.runtime\group-delete-current.txt') -Encoding UTF8
    Write-Output "PASS group-delete backend validation: $testSchema (artifacts retained)"
} finally {
    foreach ($key in $keys) { [Environment]::SetEnvironmentVariable($key,$saved[$key]) }
}
