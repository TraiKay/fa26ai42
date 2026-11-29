param([switch]$SkipBrowser,[switch]$BrowserOnly)
$ErrorActionPreference = 'Stop'
if ($SkipBrowser -and $BrowserOnly) { throw 'Choose SkipBrowser or BrowserOnly, not both.' }
& (Join-Path $PSScriptRoot 'validate_task03_alert_ui.ps1') -DistDir '.runtime/task06-dist' -SkipBrowser:$SkipBrowser -BrowserOnly:$BrowserOnly
Write-Output 'Task 6 frontend validation passed.'
