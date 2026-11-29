param([switch]$Browser, [switch]$Coverage)
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $reuseRoot 'frontend'
$saved = @{}
foreach ($name in @('TEST_DATABASE_URL','TEST_REDIS_URL','PGOPTIONS','VITE_ENABLE_BEHAVIORS','E2E_BEHAVIORS','E2E_DIST_DIR','E2E_BROWSER_API_PORT','E2E_BROWSER_UI_PORT')) {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name)
}
function Checked { param([scriptblock]$Action) & $Action; if ($LASTEXITCODE -ne 0) { throw 'Individual alerts UI validation failed.' } }
try {
    $env:VITE_ENABLE_BEHAVIORS = '0'
    Push-Location $frontendRoot
    try {
        Checked { npm.cmd run typecheck }
        if ($Coverage) { Checked { npm.cmd run test:coverage -- --maxWorkers=2 } }
        else { Checked { npm.cmd test -- --maxWorkers=2 } }
        $env:VITE_ENABLE_BEHAVIORS = '1'
        Checked { npm.cmd run build -- --outDir .runtime/individual-alerts-20261129 --emptyOutDir false }
        if ($Browser) {
            Checked { docker start fa26ai42-task65a-postgres fa26ai42-task65a-redis }
            $password = docker exec fa26ai42-task65a-postgres printenv POSTGRES_PASSWORD
            if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($password)) { throw 'Test database secret unavailable.' }
            $encoded = [Uri]::EscapeDataString($password.Trim())
            $env:TEST_DATABASE_URL = "postgresql+psycopg://fa26ai42_test:${encoded}@127.0.0.1:55432/fa26ai42_migration_test"
            $env:TEST_REDIS_URL = 'redis://127.0.0.1:56379/13'
            $env:PGOPTIONS = ''
            $env:E2E_BEHAVIORS = '1'
            $env:E2E_DIST_DIR = '.runtime/individual-alerts-20261129'
            $env:E2E_BROWSER_API_PORT = '18009'
            $env:E2E_BROWSER_UI_PORT = '15189'
            Checked { npx.cmd playwright test e2e/individual-alerts.pw.mjs }
        }
    } finally { Pop-Location }
    Checked { node (Join-Path $reuseRoot 'tools/validate_contracts.mjs') }
} finally {
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name,$saved[$name]) }
}
