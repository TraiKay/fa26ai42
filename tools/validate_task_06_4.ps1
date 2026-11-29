$ErrorActionPreference = 'Stop'
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom

function Invoke-Task064Checked {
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

$task064ReuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$task064FrontendRoot = Join-Path $task064ReuseRoot 'frontend'
$task064PackagePath = Join-Path $task064FrontendRoot 'package.json'
$task064LockPath = Join-Path $task064FrontendRoot 'package-lock.json'

foreach ($task064RequiredPath in @($task064PackagePath, $task064LockPath)) {
    if (-not (Test-Path -LiteralPath $task064RequiredPath)) {
        throw "Task 6.4 validation dependency not found: $task064RequiredPath"
    }
}
if ($null -eq (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw 'Không tìm thấy npm trong PATH.'
}
if ($null -eq (Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Không tìm thấy node trong PATH.'
}

Invoke-Task064Checked {
    node (Join-Path $PSScriptRoot 'validate_frontend_lock.mjs') $task064FrontendRoot
} 'Frontend package lock'

Push-Location -LiteralPath $task064FrontendRoot
try {
    Invoke-Task064Checked { npm ls --depth=0 } 'Frontend dependency tree'
    Invoke-Task064Checked { npm run typecheck } 'Frontend typecheck'
    Invoke-Task064Checked { npm run test:coverage -- --maxWorkers=2 } 'Frontend tests and coverage'
    Invoke-Task064Checked { npm run build } 'Frontend production build'
} finally {
    Pop-Location
}

Write-Host 'Task 6.4 validation passed.' -ForegroundColor Green
