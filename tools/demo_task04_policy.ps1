$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $reuseRoot 'frontend'
$runtime = (Get-Content -LiteralPath (Join-Path $frontendRoot '.runtime\task04-preview-current.txt') -Raw).Trim()
if (-not $runtime.StartsWith($frontendRoot + [IO.Path]::DirectorySeparatorChar)) { throw 'Invalid preview runtime path.' }
$manifest = Get-Content -LiteralPath (Join-Path $runtime 'preview.json') -Raw | ConvertFrom-Json
if ($manifest.api_url -ne 'http://127.0.0.1:18004') { throw 'Only the Task 4 isolated test API is allowed.' }
$savedApi = $env:POLICY_TEST_API
$savedRun = $env:E2E_RUN_ID
try {
    $env:POLICY_TEST_API = $manifest.api_url
    $env:E2E_RUN_ID = $manifest.run_id
    Push-Location (Join-Path $reuseRoot 'ai-worker')
    try {
        & '.\.venv\Scripts\python.exe' -m scripts.smoke_policy_v2
        if ($LASTEXITCODE -ne 0) { throw 'Real-engine policy smoke failed.' }
    } finally { Pop-Location }
} finally {
    $env:POLICY_TEST_API = $savedApi
    $env:E2E_RUN_ID = $savedRun
}
