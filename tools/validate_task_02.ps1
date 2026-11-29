$ErrorActionPreference = 'Stop'

$task02ToolsRoot = $PSScriptRoot
$task02ReuseRoot = Split-Path -Parent $task02ToolsRoot
$task02AiWorkerRoot = Join-Path $task02ReuseRoot 'ai-worker'
$task02Node = 'C:\Users\LECOO\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
$task02Python = Join-Path $task02AiWorkerRoot '.venv\Scripts\python.exe'

foreach ($task02RequiredPath in @($task02Node, $task02Python, $task02AiWorkerRoot)) {
    if (-not (Test-Path -LiteralPath $task02RequiredPath)) {
        throw "Task 02 validation dependency not found: $task02RequiredPath"
    }
}

function Invoke-Task02Native {
    param(
        [Parameter(Mandatory)]
        [string]$Executable,

        [Parameter(Mandatory)]
        [string[]]$Arguments
    )

    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Task 02 validation command failed with exit code ${LASTEXITCODE}: $Executable"
    }
}

Write-Output "Task 02 validation root: $task02ReuseRoot"

Invoke-Task02Native -Executable $task02Node -Arguments @(
    (Join-Path $task02ToolsRoot 'validate_contracts.mjs')
)
Invoke-Task02Native -Executable $task02Node -Arguments @(
    (Join-Path $task02ToolsRoot 'validate_reuse_manifest.mjs')
)
Invoke-Task02Native -Executable $task02Python -Arguments @(
    '-m',
    'compileall',
    '-q',
    (Join-Path $task02AiWorkerRoot 'app'),
    (Join-Path $task02ReuseRoot 'tools\calibration'),
    (Join-Path $task02AiWorkerRoot 'tests')
)

Push-Location -LiteralPath $task02AiWorkerRoot
try {
    $task02TestPaths = @('tests/unit/test_geometry.py', 'tests/unit/test_zone_manager.py')
    Invoke-Task02Native -Executable $task02Python -Arguments (
        @('-m', 'pytest', '--collect-only', '-q') + $task02TestPaths
    )
    Invoke-Task02Native -Executable $task02Python -Arguments (
        @('-m', 'pytest', '-q') + $task02TestPaths
    )
} finally {
    Pop-Location
}

Write-Output 'PASS complete Task 02 validation'
