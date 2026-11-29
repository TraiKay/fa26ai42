$ErrorActionPreference = 'Stop'

$task04ToolsRoot = $PSScriptRoot
$task04ReuseRoot = Split-Path -Parent $task04ToolsRoot
$task04AiWorkerRoot = Join-Path $task04ReuseRoot 'ai-worker'
$task04Python = Join-Path $task04AiWorkerRoot '.venv\Scripts\python.exe'
$task04Node = 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
$task04RunRoot = Join-Path (
    Join-Path $task04AiWorkerRoot '.runtime'
) ('task04-validation-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmssfff'))

foreach ($task04RequiredPath in @($task04Python, $task04Node, $task04AiWorkerRoot)) {
    if (-not (Test-Path -LiteralPath $task04RequiredPath)) {
        throw "Task 04 validation dependency not found: $task04RequiredPath"
    }
}

function Invoke-Task04Native {
    param(
        [Parameter(Mandatory)]
        [string]$Executable,

        [Parameter(Mandatory)]
        [string[]]$Arguments
    )

    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Task 04 validation command failed with exit code ${LASTEXITCODE}: $Executable"
    }
}

Write-Output "Task 04 validation root: $task04ReuseRoot"
& (Join-Path $task04ToolsRoot 'validate_task_03.ps1')

Push-Location -LiteralPath $task04AiWorkerRoot
try {
    Invoke-Task04Native -Executable $task04Python -Arguments @(
        '.\scripts\smoke_event_engine.py',
        '--output-root', $task04RunRoot
    )
} finally {
    Pop-Location
}

$task04PreviousFixture = $env:FA26AI42_EVENT_FIXTURE
try {
    foreach ($task04Lifecycle in @('start', 'end')) {
        $env:FA26AI42_EVENT_FIXTURE = Join-Path $task04RunRoot "event-${task04Lifecycle}.json"
        Invoke-Task04Native -Executable $task04Node -Arguments @(
            (Join-Path $task04ToolsRoot 'validate_contracts.mjs')
        )
    }
} finally {
    $env:FA26AI42_EVENT_FIXTURE = $task04PreviousFixture
}

Write-Output "Task 04 smoke artifacts: $task04RunRoot"
Write-Output 'PASS complete Task 04 validation'
