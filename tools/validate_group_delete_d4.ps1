param([switch]$SkipBackend,[switch]$BrowserOnly,[string[]]$BrowserArguments=@())
$ErrorActionPreference = 'Stop'
$reuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$frontendRoot = Join-Path $reuseRoot 'frontend'
$runId = [Guid]::NewGuid().ToString('N')
$runtime = Join-Path $frontendRoot ".runtime\group-delete-d4-validation\$runId"
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$keys = @('E2E_RUN_ID','PLAYWRIGHT_JSON_OUTPUT_NAME')
$saved = @{}
foreach ($key in $keys) { $saved[$key] = [Environment]::GetEnvironmentVariable($key) }
$result = [ordered]@{run_id=$runId;backend_passed=$false;frontend_passed=$false;passed=$false;browser_only=[bool]$BrowserOnly;skip_backend=[bool]$SkipBackend;production_touched=$false;dist='frontend/.runtime/group-delete-d4-dist-20261126'}
try {
    if ($BrowserOnly -and -not (Test-Path (Join-Path $frontendRoot '.runtime\group-delete-d4-dist-20261126\index.html'))) { throw 'Build D4 first before BrowserOnly.' }
    $currentRelease = Join-Path $reuseRoot 'infra\.runtime\frontend-release-current.json'
    if (-not $BrowserOnly -and (Test-Path $currentRelease)) {
        $release = Get-Content -LiteralPath $currentRelease -Raw | ConvertFrom-Json
        if ($release.bundle -eq $result.dist) { throw 'D4 directory is the running release; do not build over it.' }
    }
    if (-not $SkipBackend -and -not $BrowserOnly) {
        & (Join-Path $PSScriptRoot 'validate_group_delete.ps1') -FullValidation *> (Join-Path $runtime 'backend.log')
        $result.backend_passed = $true
        $result.backend_artifacts = (Get-Content -LiteralPath (Join-Path $reuseRoot 'backend\.runtime\group-delete-current.txt') -Raw).Trim()
        Write-Output 'PASS D4 backend coverage and migration checks.'
    }
    $env:E2E_RUN_ID = $runId
    $env:PLAYWRIGHT_JSON_OUTPUT_NAME = Join-Path $runtime 'browser-results.json'
    $arguments = @('--reporter=list,json') + $BrowserArguments
    & (Join-Path $PSScriptRoot 'validate_task03_alert_ui.ps1') -DistDir '.runtime/group-delete-d4-dist-20261126' -BrowserOnly:$BrowserOnly -BrowserArguments $arguments *> (Join-Path $runtime 'frontend.log')
    $result.frontend_passed = $true
    $result.passed = $true
    $result.frontend_index_sha256 = (Get-FileHash -LiteralPath (Join-Path $frontendRoot '.runtime\group-delete-d4-dist-20261126\index.html') -Algorithm SHA256).Hash.ToLowerInvariant()
    Write-Output 'PASS D4 frontend, contracts and Chrome checks.'
} finally {
    $result | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $runtime 'result.json') -Encoding UTF8
    $runtime | Set-Content -LiteralPath (Join-Path $frontendRoot '.runtime\group-delete-d4-current.txt') -Encoding UTF8
    foreach ($key in $keys) { [Environment]::SetEnvironmentVariable($key,$saved[$key]) }
    Write-Output "D4 artifacts retained: $runtime"
}
