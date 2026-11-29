$ErrorActionPreference = 'Stop'
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom

function Invoke-Task063Checked {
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

$task063ReuseRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$task063AiWorkerRoot = Join-Path $task063ReuseRoot 'ai-worker'
$task063Python = Join-Path $task063AiWorkerRoot '.venv\Scripts\python.exe'
$task063Uv = 'C:\Users\LECOO\.local\bin\uv.exe'
$task063Node = 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
$task063RuntimeRoot = Join-Path $task063AiWorkerRoot (
    '.runtime\task06-3-validation-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmssfff')
)

foreach ($task063RequiredPath in @($task063Python, $task063Uv, $task063Node)) {
    if (-not (Test-Path -LiteralPath $task063RequiredPath)) {
        throw "Task 6.3 validation dependency not found: $task063RequiredPath"
    }
}
if ([string]::IsNullOrWhiteSpace($env:TEST_REDIS_URL)) {
    throw 'Thiếu TEST_REDIS_URL của Redis test.'
}

$task063PreviousUvCache = $env:UV_CACHE_DIR
$task063PreviousFixture = $env:FA26AI42_LIVE_FRAME_FIXTURE
$env:UV_CACHE_DIR = Join-Path $task063ReuseRoot '.uv-cache'
New-Item -ItemType Directory -Force -Path $task063RuntimeRoot | Out-Null

Push-Location -LiteralPath $task063AiWorkerRoot
try {
    Invoke-Task063Checked { & $task063Uv lock --check } 'uv lock check'
    Invoke-Task063Checked {
        & $task063Python -m compileall -q app scripts tests
    } 'Python compile'
    Invoke-Task063Checked {
        & $task063Python -m pytest `
            --basetemp (Join-Path $task063RuntimeRoot 'pytest-full') `
            -q
    } 'AI worker regression tests'
    Invoke-Task063Checked {
        & $task063Python -m pytest `
            --basetemp (Join-Path $task063RuntimeRoot 'pytest-live-coverage') `
            -q `
            tests/unit/test_live_frame_publisher.py `
            tests/integration/test_live_frame_pipeline_integration.py `
            --cov=app.live `
            --cov-branch `
            --cov-report=term-missing `
            --cov-fail-under=100
    } 'Live-frame publisher coverage'
    Invoke-Task063Checked {
        & $task063Python '.\scripts\smoke_live_frame.py' `
            '--output-root' (Join-Path $task063RuntimeRoot 'smoke')
    } 'Live-frame Redis smoke'
} finally {
    Pop-Location
}

try {
    $env:FA26AI42_LIVE_FRAME_FIXTURE = Join-Path $task063RuntimeRoot 'smoke\live-frame-v1.json'
    Invoke-Task063Checked {
        & $task063Node (Join-Path $PSScriptRoot 'validate_contracts.mjs')
    } 'Live-frame contract validation'
} finally {
    $env:FA26AI42_LIVE_FRAME_FIXTURE = $task063PreviousFixture
    $env:UV_CACHE_DIR = $task063PreviousUvCache
}

Write-Host "Task 6.3 artifacts: $task063RuntimeRoot" -ForegroundColor Cyan
Write-Host 'Task 6.3 validation passed.' -ForegroundColor Green
