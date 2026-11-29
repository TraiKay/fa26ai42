$ErrorActionPreference = 'Stop'
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [scriptblock]$Command,
        [Parameter(Mandatory = $true)]
        [string]$Label
    )

    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Label thất bại với exit code $LASTEXITCODE"
    }
}

$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$backendRoot = Join-Path $reuseRoot 'backend'
$python = Join-Path $backendRoot '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    throw "Chưa có backend/.venv. Chạy 'uv sync --group dev' trong reuse_project/backend trước."
}
if ([string]::IsNullOrWhiteSpace($env:TEST_DATABASE_URL)) {
    throw 'Thiếu TEST_DATABASE_URL của PostgreSQL test.'
}
if ([string]::IsNullOrWhiteSpace($env:TEST_REDIS_URL)) {
    throw 'Thiếu TEST_REDIS_URL của Redis test.'
}

$previousDatabaseUrl = $env:DATABASE_URL
$env:DATABASE_URL = $env:TEST_DATABASE_URL
$env:UV_CACHE_DIR = Join-Path $reuseRoot '.uv-cache\backend'

Push-Location $backendRoot
try {
    Invoke-Checked { uv lock --check } 'uv lock check'
    Invoke-Checked { & $python -m compileall -q src scripts } 'Python compile'
    Invoke-Checked { & $python '.\scripts\export_openapi.py' } 'OpenAPI export'
    Invoke-Checked { & $python '.\scripts\wait_for_test_services.py' } 'Service readiness check'
    Invoke-Checked { & $python -m alembic -c alembic.ini downgrade base } 'Alembic downgrade'
    Invoke-Checked { & $python -m alembic -c alembic.ini upgrade head } 'Alembic upgrade'
    Invoke-Checked { & $python -m alembic -c alembic.ini check } 'Alembic schema check'
    Invoke-Checked {
        & $python -m pytest -q --cov=fa26ai42_backend --cov-report=term-missing --cov-fail-under=100
    } 'Backend tests'
}
finally {
    Pop-Location
    $env:DATABASE_URL = $previousDatabaseUrl
}

Write-Host 'Task 05 validation passed.' -ForegroundColor Green
