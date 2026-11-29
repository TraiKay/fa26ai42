$ErrorActionPreference = 'Stop'

$task03ToolsRoot = $PSScriptRoot
$task03ReuseRoot = Split-Path -Parent $task03ToolsRoot
$task03AiWorkerRoot = Join-Path $task03ReuseRoot 'ai-worker'
$task03Python = Join-Path $task03AiWorkerRoot '.venv\Scripts\python.exe'
$task03Uv = 'C:\Users\LECOO\.local\bin\uv.exe'
$task03RuntimeRoot = Join-Path $task03AiWorkerRoot '.runtime'
$task03Video = Join-Path $task03ReuseRoot 'media\samples\BEN DINH CAM 102_2026_01_15_6AM_46_27.mp4'

foreach ($task03RequiredPath in @($task03Python, $task03Uv, $task03Video)) {
    if (-not (Test-Path -LiteralPath $task03RequiredPath)) {
        throw "Task 03 validation dependency not found: $task03RequiredPath"
    }
}

function Invoke-Task03Native {
    param(
        [Parameter(Mandatory)]
        [string]$Executable,

        [Parameter(Mandatory)]
        [string[]]$Arguments
    )

    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Task 03 validation command failed with exit code ${LASTEXITCODE}: $Executable"
    }
}

Write-Output "Task 03 validation root: $task03ReuseRoot"
& (Join-Path $task03ToolsRoot 'validate_task_02.ps1')

New-Item -ItemType Directory -Force -Path $task03RuntimeRoot | Out-Null
$task03PreviousUvCache = $env:UV_CACHE_DIR
$task03PreviousYoloConfig = $env:YOLO_CONFIG_DIR
try {
    $env:UV_CACHE_DIR = Join-Path $task03ReuseRoot '.uv-cache'
    $env:YOLO_CONFIG_DIR = Join-Path $task03RuntimeRoot 'ultralytics'
    Push-Location -LiteralPath $task03AiWorkerRoot
    try {
        Invoke-Task03Native -Executable $task03Uv -Arguments @('lock', '--check')
        Invoke-Task03Native -Executable $task03Python -Arguments @(
            '-m', 'compileall', '-q', 'app', 'scripts', 'tests'
        )
        $task03PytestRoot = Join-Path $task03RuntimeRoot (
            'pytest-task03-' + [DateTime]::UtcNow.ToString('yyyyMMddHHmmssfff')
        )
        Invoke-Task03Native -Executable $task03Python -Arguments @(
            '-m', 'pytest', '--basetemp', $task03PytestRoot, '-q'
        )
        Invoke-Task03Native -Executable $task03Python -Arguments @(
            '.\scripts\verify_model.py'
        )
        Invoke-Task03Native -Executable $task03Python -Arguments @(
            '.\scripts\smoke_pipeline.py',
            '--video', $task03Video,
            '--max-frames', '30',
            '--sample-limit', '0'
        )
    } finally {
        Pop-Location
    }
} finally {
    $env:UV_CACHE_DIR = $task03PreviousUvCache
    $env:YOLO_CONFIG_DIR = $task03PreviousYoloConfig
}

Write-Output 'PASS complete Task 03 validation'
