param([switch]$Full)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backend = Join-Path $root 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$schema = 'behavior_test_' + [Guid]::NewGuid().ToString('N')
$saved = @{}
foreach ($key in @('DATABASE_URL','TEST_DATABASE_URL','TEST_REDIS_URL','PGOPTIONS','BEHAVIOR_TEST_SCHEMA')) {
    $saved[$key] = [Environment]::GetEnvironmentVariable($key)
}
function Run-Python {
    & $python @args
    if ($LASTEXITCODE -ne 0) { throw 'Behavior backend validation failed. Test artifacts are retained.' }
}
try {
    docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Test containers unavailable.' }
    $password = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
    if ($LASTEXITCODE -ne 0 -or -not $password) { throw 'Test database password unavailable.' }
    $encoded = [Uri]::EscapeDataString($password.Trim())
    $env:DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${encoded}@127.0.0.1:55432/fa26ai42_migration_test"
    $env:TEST_DATABASE_URL = $env:DATABASE_URL
    $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/15'
    $env:BEHAVIOR_TEST_SCHEMA = $schema
    $env:PGOPTIONS = ''
    $schemaScript = @'
import os,re
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema
url=make_url(os.environ['TEST_DATABASE_URL'])
assert (url.host,url.port,url.database,url.username)==('127.0.0.1',55432,'fa26ai42_migration_test','fa26ai42_test')
name=os.environ['BEHAVIOR_TEST_SCHEMA']
assert re.fullmatch(r'behavior_test_[a-f0-9]{32}',name)
with create_engine(url).begin() as conn:
    conn.execute(CreateSchema(name))
'@
    $schemaScript | & $python -
    if ($LASTEXITCODE -ne 0) { throw 'Isolated test schema creation failed.' }
    $env:PGOPTIONS = "-c search_path=$schema"
    Push-Location $backend
    try {
        Run-Python -m alembic upgrade head
        Run-Python -m alembic check
        Run-Python -m alembic downgrade d14e20261126
        Run-Python -m alembic upgrade head
        Run-Python -m alembic check
        if ($Full) { Run-Python -m pytest -q } else { Run-Python -m pytest -q tests/integration/test_behaviors.py }
    } finally { Pop-Location }
    Write-Output "PASS isolated behavior schema: $schema"
} finally {
    foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key,$saved[$key]) }
}
