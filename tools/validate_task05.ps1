param([switch]$SkipBrowser,[switch]$BrowserOnly)
$ErrorActionPreference = 'Stop'
& (Join-Path $PSScriptRoot 'validate_task03_alert_ui.ps1') -DistDir '.runtime/task05-dist' -SkipBrowser:$SkipBrowser -BrowserOnly:$BrowserOnly
Write-Output 'Task 5 frontend validation passed.'
