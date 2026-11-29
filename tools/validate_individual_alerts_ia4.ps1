param(
    [switch]$Full,
    [string[]]$TestArguments = @('tests/integration/test_alert_feed_v3.py', 'tests/integration/test_event_actions_v3.py', 'tests/integration/test_alert_visibility_v3.py', 'tests/integration/test_behavior_history_v3.py', 'tests/integration/test_behavior_realtime_v3.py', 'tests/integration/test_delivery_v3.py', 'tests/integration/test_delivery_preflight_v3.py', 'tests/integration/test_alert_api_edges_v3.py', 'tests/unit/test_notifications_v3.py', 'tests/unit/test_realtime_v3.py')
)
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $reuseRoot 'backend'
$pythonPath = Join-Path $backendRoot '.venv\Scripts\python.exe'
$testSchema = 'individual_alerts_ia4_' + [Guid]::NewGuid().ToString('N')
$savedEnvironment = @{}
foreach ($key in @('DATABASE_URL','TEST_DATABASE_URL','TEST_REDIS_URL','PGOPTIONS','IA4_TEST_SCHEMA')) {
    $savedEnvironment[$key] = [Environment]::GetEnvironmentVariable($key)
}
function Invoke-TestPython {
    & $pythonPath @args
    if ($LASTEXITCODE -ne 0) { throw 'IA4 validation failed. The isolated schema is retained.' }
}
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'The two dedicated test containers could not start.' }
    $testPassword = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($testPassword)) { throw 'Test database secret unavailable.' }
    $encodedPassword = [Uri]::EscapeDataString($testPassword.Trim())
    $env:DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${encodedPassword}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:TEST_DATABASE_URL = $env:DATABASE_URL
    $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/13'
    $env:IA4_TEST_SCHEMA = $testSchema
    $env:PGOPTIONS = ''
    $schemaSetup = @'
import os, re, time
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema
url = make_url(os.environ['TEST_DATABASE_URL'])
assert (url.host, url.port, url.database, url.username) == ('127.0.0.1', 55432, 'fa26ai42_migration_test', 'fa26ai42_test')
name = os.environ['IA4_TEST_SCHEMA']
assert re.fullmatch(r'individual_alerts_ia4_[a-f0-9]{32}', name)
for attempt in range(30):
    try:
        with create_engine(url).begin() as connection:
            connection.execute(CreateSchema(name))
        break
    except Exception:
        if attempt == 29:
            raise RuntimeError('The isolated test schema could not be created') from None
        time.sleep(1)
'@
    $schemaSetup | & $pythonPath -
    if ($LASTEXITCODE -ne 0) { throw 'Isolated schema guard/setup failed.' }
    $env:PGOPTIONS = "-c search_path=$testSchema"
    Write-Output "IA4 isolated schema: $testSchema"
    Push-Location $backendRoot
    try {
        Invoke-TestPython -m alembic upgrade head
        if ($Full) {
            Invoke-TestPython -m pytest -q --tb=short --cov=fa26ai42_backend --cov-report=term-missing --cov-report=json:.runtime/individual-alerts-ia4-coverage.json
        } else {
            Invoke-TestPython -m pytest -q --tb=short @TestArguments
        }
        Invoke-TestPython -m alembic check
    } finally { Pop-Location }
    node (Join-Path $reuseRoot 'tools\validate_contracts.mjs')
    if ($LASTEXITCODE -ne 0) { throw 'Contract validation failed.' }
    Write-Output "PASS IA4 isolated schema retained: $testSchema"
} finally {
    foreach ($key in $savedEnvironment.Keys) { [Environment]::SetEnvironmentVariable($key, $savedEnvironment[$key]) }
}
